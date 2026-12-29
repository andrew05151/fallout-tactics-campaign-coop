"""Bounded entity-file inspection for the original campaign-squad integration.

World records use a class dictionary, a three-ushort header (slot limit, live
count, free-list head), and slots 1..limit-1. Each slot stores next-free,
generation, and class index; live slots then contain one property table.
These are serialized IDs (slot low half, generation high half), distinct from
the observer's native full-ID display order.
"""
from dataclasses import dataclass
import argparse
import json
from pathlib import Path
import struct

from tools import mission_preservation as m
from tools import mission_squad_guard as previous

MARKER = b'<entity_file>\x003\0'
SOURCE_SHA = 'f513b83cdcbabb29b94114811d2ab50f73c07fead7aebd4b1eefecfcf545bb18'
NATIVE_SAVE_SHA = '90275461e0fb139186e6920cc91645f5d54dbbe73c519dca6c5521a4f0b45dfc'
NAME = 'BrahminWood-MP19-OriginalStartingSquad.mis'
ROOT_KEY = 'CORE_prefab1'
GRAPH_SLOTS = frozenset((1307, *range(1311, 1327), 1403))


@dataclass(frozen=True)
class Slot:
    index: int
    link: int
    generation: int
    kind: int
    table: object
    start: int
    end: int


@dataclass(frozen=True)
class EntityFile:
    classes: tuple
    header: int
    limit: int
    live: int
    free: tuple
    slots: dict
    end: int


def slot_table(parsed):
    """The entity table as written: (classes, header offset, limit, live, free head, {index: Slot}, end).  The free chain is not judged here."""
    payload = parsed.payload
    if payload.count(MARKER) != 1:
        raise ValueError('Exactly one version-3 entity file required')
    reader = m.Reader(payload, payload.index(MARKER) + len(MARKER))
    count = reader.uint()
    if not 1 <= count <= 128:
        raise ValueError('Invalid class dictionary size')
    classes = []
    for _ in range(count):
        encoded = reader.uint()
        size, wide = encoded & 0x7fffffff, bool(encoded >> 31)
        if not 1 <= size <= 128:
            raise ValueError('Invalid class name size')
        classes.append(reader.take(size * (2 if wide else 1)).decode(
            'utf-16-le' if wide else 'utf-8'))
    if len(set(classes)) != count:
        raise ValueError('Duplicate entity class')
    header = reader.offset
    limit, live, head = struct.unpack('<HHH', reader.take(6))
    if not 1 < limit <= 65535 or not 0 <= live < limit:
        raise ValueError('Invalid entity slot bounds')
    tables = {t.offset: t for t in parsed.tables}
    slots = {}
    for index in range(1, limit):
        start = reader.offset
        link, generation, kind = struct.unpack('<HHH', reader.take(6))
        table = None
        if kind != 65535:
            if kind >= count or link != 0 or reader.offset not in tables:
                raise ValueError('Invalid live entity slot')
            table = tables[reader.offset]
            reader.offset = table.end
        slots[index] = Slot(index, link, generation, kind, table, start, reader.offset)
    return tuple(classes), header, limit, live, head, slots, reader.offset


def entity_file(parsed):
    classes, header, limit, live, head, slots, end = slot_table(parsed)
    free, seen = [], set()
    while head:
        if head not in slots or head in seen or slots[head].kind != 65535:
            raise ValueError('Invalid or cyclic entity free list')
        free.append(head)
        seen.add(head)
        head = slots[head].link
    empty = {i for i, s in slots.items() if s.kind == 65535}
    if set(free) != empty or len(slots) - len(empty) != live:
        raise ValueError('Entity counts/free list disagree')
    return EntityFile(classes, header, limit, live, tuple(free), slots, end)


def saved_world(raw):
    """Read the single native current-mission save; never accept a full archive."""
    if len(raw) > m.LIMIT or not raw.startswith(b'<saveh>\x002\0'):
        raise ValueError('Native version-2 mission save required')
    if raw.count(b'<world>\0') != 1:
        raise ValueError('Exactly one embedded world required')
    return m.parse(raw[raw.index(b'<world>\0'):])


def native_warrior_root(entities):
    """Resolve the original Player 1 roster head in a stock campaign entry."""
    ranked = []
    for node in entities.slots.values():
        if node.table is None or entities.classes[node.kind] != 'Actor':
            continue
        fields = node.table.fields
        if fields['Player Index'].integer() != 1 or 'GuiSlot' not in fields:
            continue
        slot = fields['GuiSlot'].integer()
        if slot > 0:
            ranked.append((slot, node))
    if not ranked:
        raise ValueError('Stock campaign entry has no ordered Player 1 roster')
    first = min(slot for slot, _ in ranked)
    roots = [node for slot, node in ranked if slot == first]
    if len(roots) != 1:
        raise ValueError('Stock campaign entry has an ambiguous Warrior')
    return roots[0]


def leader_graph(parsed, entities):
    """Follow the native leader's typed entity references, including inventory.

    All 18 objects are newly created by original campaign entry. No original
    mission actor, combat outcome, mission variable or enemy state is imported.
    This finite graph has no opaque entity-reference-bearing object payloads
    except the original Actor state; all live links are explicit type-12 fields.
    """
    root = native_warrior_root(entities)
    if root.index != 1307:
        raise ValueError('Exact frozen startup leader slot required')
    graph = warrior_graph(entities, root)
    if set(graph) != GRAPH_SLOTS:
        raise ValueError('Native starting leader graph differs')
    return graph


def warrior_graph(entities, root):
    """Follow the supported native Actor and equipment graph by typed handles."""
    found, pending = set(), [root.index]
    while pending:
        index = pending.pop()
        if index in found:
            continue
        if index not in entities.slots or len(found) >= 32:
            raise ValueError('Leader graph outside finite bounds')
        node = entities.slots[index]
        if node.table is None:
            raise ValueError('Leader graph points to empty slot')
        found.add(index)
        for field in node.table.fields.values():
            if field.kind != 12:
                continue
            if len(field.raw) != 4:
                raise ValueError('Entity reference size differs')
            target, generation = struct.unpack('<HH', field.raw)
            if not target:
                if generation:
                    raise ValueError('Invalid null entity reference')
                continue
            other = entities.slots.get(target)
            if other is None or other.table is None or other.generation != generation:
                raise ValueError('Leader reference generation differs')
            pending.append(target)
    return {i: entities.slots[i] for i in sorted(found)}


def build_bytes(raw, native_save):
    if m.sha256(raw) != SOURCE_SHA or m.sha256(native_save) != NATIVE_SAVE_SHA:
        raise ValueError('Exact accepted MP18 and captured original campaign start required')
    before, native = m.parse(raw), saved_world(native_save)
    entities, reference = entity_file(before), entity_file(native)
    graph = leader_graph(native, reference)
    if entities.classes != reference.classes or entities.limit != reference.limit:
        raise ValueError('Native and mission entity dictionaries differ')
    if any(i not in entities.free for i in graph):
        raise ValueError('Native leader graph collides with existing mission objects')
    free = [i for i in entities.free if i not in graph]
    links = dict(zip(free, free[1:]+[0]))
    edits = [(entities.header, entities.header+6,
              struct.pack('<HHH', entities.limit, entities.live+len(graph), free[0]))]
    records = []
    for index, slot in entities.slots.items():
        if index in graph:
            source = graph[index]
            data = native.payload[source.start:source.end]
            edits.append((slot.start, slot.end, data))
            records.append(dict(slot=index, generation=source.generation,
                                kind=reference.classes[source.kind], sha256=m.sha256(data)))
        elif slot.table is None:
            link = links[index]
            if link != slot.link:
                edits.append((slot.start, slot.start+2, struct.pack('<H', link)))
    output, cursor = bytearray(), 0
    for start, stop, data in sorted(edits):
        if start < cursor or stop < start:
            raise ValueError('Overlapping leader insertions')
        output += before.payload[cursor:start] + data
        cursor = stop
    output += before.payload[cursor:]
    result = (before.header[:-8] + struct.pack('<II', len(output), len(output))
              + previous.c.team.mode._stored_zlib(output))
    after = m.parse(result)
    revised = entity_file(after)
    if revised.live != entities.live+18 or len(revised.free) != len(entities.free)-18:
        raise ValueError('Leader entity counts differ')
    # Every pre-existing live record is preserved in full, not just named actors.
    for index, old in entities.slots.items():
        new = revised.slots[index]
        if old.table and before.payload[old.start:old.end] != after.payload[new.start:new.end]:
            raise ValueError('Existing mission entity changed')
        if index in graph:
            source = graph[index]
            if native.payload[source.start:source.end] != after.payload[new.start:new.end]:
                raise ValueError('Native leader object changed')
    if (before.payload[:entities.header] != after.payload[:revised.header]
            or before.payload[entities.end:] != after.payload[revised.end:]):
        raise ValueError('Non-entity mission content changed')
    return result, dict(source_sha256=SOURCE_SHA, native_save_sha256=NATIVE_SAVE_SHA,
                        output_sha256=m.sha256(result), added_actors=1,
                        leader='Original native campaign premade Mick, level 1 starting state',
                        assignments={'Mick': 1, 'Stitch': 1, 'Farsight': 38},
                        graph=records, existing_live_records_preserved=entities.live,
                        non_entity_content_identical=True,
                        limits='Private first-mission candidate, not campaign save/load. '
                               'Native campaign-start capture required; no gameplay claim. '
                               'MP18 region transfer proxy and MP12 per-owner rewards retained.')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', type=Path, required=True)
    parser.add_argument('--native-save', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    files = previous.squad.previous.team.delta
    raw = files.bounded_read(files.no_reparse(args.source), m.LIMIT)
    native = files.bounded_read(files.no_reparse(args.native_save), m.LIMIT)
    result, report = build_bytes(raw, native)
    if args.output.name != NAME:
        raise ValueError('Exact MP19 output filename required')
    target = m.write_new_output(args.output, result,
                               output_root=m.ROOT/'poc/integrated-coop-20261108/work')
    if target.read_bytes() != result:
        raise ValueError('MP19 output readback differs')
    print(json.dumps(report, indent=2))


if __name__ == '__main__':
    main()
