"""Apply original M1-M3 non-squad equipment overrides to fresh mission assets.

Offline source preparation only. Native equipment, ammunition and peer loot
acceptance remains required. No item statistics, inventories or AI are changed.
"""
from collections import defaultdict
from dataclasses import dataclass
import struct

from tools import mission_preservation as m
from tools import mission_original_squad as original

SOURCES = {
    'mission01.mis': ('c34677c79b8eed2585bf94bcd78d7e36256bc832d85895a285d185348cffdc57', 45, 89, 67),
    'mission02.mis': ('b4b5b20b80ad66a015e4271a0c1ca3456cfd90ced8327fe2e6435d714c9a4761', 5, 8, 8),
    'mission03.mis': ('6b365585e32e16ecee459093530c5d964c17b559a342e3f343b726d619f231cf', 2, 3, 2),
}
PROTECTED_PLAYERS = frozenset((1, 38))
EQUIPMENT = ('Hand1', 'Hand2', 'Armour')
NULL = bytes(4)


@dataclass(frozen=True)
class Change:
    actor: int
    field: str
    old: bytes
    new: bytes


def _reference(field):
    if field is None or field.kind != 12 or len(field.raw) != 4:
        raise ValueError('Explicit typed equipment reference required')
    index, generation = struct.unpack('<HH', field.raw)
    if not index and generation:
        raise ValueError('Malformed null equipment reference')
    return field.raw


def _resolve(entities, reference, kind):
    index, generation = struct.unpack('<HH', reference)
    if not index:
        return None
    slot = entities.slots.get(index)
    if (slot is None or slot.table is None or slot.generation != generation
            or entities.classes[slot.kind] != kind):
        raise ValueError('Equipment class, slot or generation differs')
    return slot


def _plan(reference):
    entities = original.entity_file(reference)
    changes = []
    for index, slot in entities.slots.items():
        if (not slot.table or entities.classes[slot.kind] != 'Actor'
                or slot.table.fields['Player Index'].integer() in PROTECTED_PLAYERS):
            continue
        fields = slot.table.fields
        for name in EQUIPMENT:
            flag = fields.get(name + '_override')
            if flag is None:
                continue
            if flag.kind != 1 or flag.raw not in (b'\0', b'\1'):
                raise ValueError('Original equipment override flag malformed')
            if flag.raw == b'\1':
                before, after = _reference(fields.get(name)), _reference(fields.get(name + '_'))
                if before != after:
                    changes.append(Change(index, name, before, after))
    return entities, tuple(changes)


def _rewrite(parsed, edits):
    output, cursor = bytearray(), 0
    for start, end, replacement in sorted(edits):
        if start < cursor or end < start:
            raise ValueError('Overlapping equipment edits')
        output += parsed.payload[cursor:start] + replacement
        cursor = end
    output += parsed.payload[cursor:]
    return (parsed.header[:-8] + struct.pack('<II', len(output), len(output))
            + original.previous.c.team.mode._stored_zlib(output))


def build_bytes(raw, original_raw):
    """Adapt a fresh map derived from one pinned original; refuse unsafe disposal.

    `raw` may contain existing co-op squad/quest adaptations. Its affected Actor
    identities, override records and item tables must still match the original.
    Applying the adapter twice is an error, preventing a second generation bump.
    """
    digest = m.sha256(original_raw)
    matches = [(name, pin) for name, pin in SOURCES.items() if pin[0] == digest]
    if len(matches) != 1:
        raise ValueError('Exact original M1, M2 or M3 mission required')
    name, pin = matches[0]
    reference, before = m.parse(original_raw), m.parse(raw)
    stock, changes = _plan(reference)
    entities = original.entity_file(before)
    if (entities.classes != stock.classes or entities.limit != stock.limit
            or before.version not in ('69', '70')):
        raise ValueError('Fresh original/co-op mission entity dictionary required')
    if (len({c.actor for c in changes}), len(changes)) != pin[1:3]:
        raise ValueError('Pinned original override census differs')

    edits, allowed_offsets, disposed = [], set(), []
    replaced = defaultdict(set)
    for change in changes:
        actor, baseline = entities.slots[change.actor], stock.slots[change.actor]
        if (actor.table is None or entities.classes[actor.kind] != 'Actor'
                or actor.generation != baseline.generation
                or actor.table.fields['Player Index'].integer() in PROTECTED_PLAYERS):
            raise ValueError('Affected original non-squad Actor identity differs')
        fields, expected = actor.table.fields, baseline.table.fields
        for key in ('EntPath', 'Display Name', change.field + '_override', change.field + '_'):
            if key not in fields or fields[key].kind != expected[key].kind or fields[key].raw != expected[key].raw:
                raise ValueError('Original Actor/override record differs')
        field = fields.get(change.field)
        if _reference(field) != change.old:
            raise ValueError('Original equipment already adapted or changed')
        item_kind = 'Armour' if change.field == 'Armour' else 'Weapon'
        for ref in (change.old, change.new):
            item, expected_item = _resolve(entities, ref, item_kind), _resolve(stock, ref, item_kind)
            if item and before.payload[item.start:item.end] != reference.payload[expected_item.start:expected_item.end]:
                raise ValueError('Original equipment item data differs')
        edits.append((field.offset, field.offset + 4, change.new))
        allowed_offsets.add(field.offset)
        replaced[change.actor].add(change.field)
        if change.old != NULL:
            if change.old in disposed:
                raise ValueError('Displaced item is shared between equipment slots')
            disposed.append(change.old)
    if len(disposed) != pin[3]:
        raise ValueError('Pinned displaced-item census differs')

    # Read every typed reference in every parsed property table, including nested
    # tables, inventories, containers, scripts and non-entity tables. A different
    # generation targeting the same index also prevents freeing that index.
    incoming = defaultdict(list)
    for table in before.tables:
        for key, field in table.fields.items():
            if field.kind == 12:
                ref = _reference(field)
                index, generation = struct.unpack('<HH', ref)
                if index:
                    incoming[index].append((generation, field.offset, key))
    freed = []
    for ref in disposed:
        slot = _resolve(entities, ref, 'Armour' if any(c.old == ref and c.field == 'Armour' for c in changes) else 'Weapon')
        refs = incoming[slot.index]
        if len(refs) != 1 or refs[0][0] != slot.generation or refs[0][1] not in allowed_offsets:
            raise ValueError('Displaced item has another or stale typed incoming reference')
        # Original displaced defaults have no dependent entities or opaque esbin
        # state. Refuse a graph disposal rather than guess native destructors.
        outgoing = [field for table in before.tables
                    if slot.table.offset <= table.offset and table.end <= slot.table.end
                    for field in table.fields.values() if field.kind == 12]
        if (slot.table.fields.get('esbin') is None or slot.table.fields['esbin'].raw != NULL
                or any(_reference(field) != NULL for field in outgoing)
                or slot.generation > 65533):
            raise ValueError('Displaced item has dependent/opaque state or unsupported generation')
        freed.append(slot.index)

    # Stock SP evidence: all 67 original M1 displaced slots become free at gen+2;
    # filtering its free chain to these slots gives exactly reversed delete order.
    # Preserve the existing chain and prepend each deletion in native Actor/slot order.
    head = entities.free[0] if entities.free else 0
    for index in freed:
        slot = entities.slots[index]
        edits.append((slot.start, slot.end, struct.pack('<HHH', head, slot.generation + 2, 65535)))
        head = index
    edits.append((entities.header, entities.header + 6,
                  struct.pack('<HHH', entities.limit, entities.live - len(freed), head)))
    output = _rewrite(before, edits)
    after = m.parse(output)
    revised = original.entity_file(after)
    if (revised.live != entities.live - len(freed)
            or revised.free != tuple(reversed(freed)) + entities.free):
        raise ValueError('Equipment free-list/count postcondition failed')
    for index, slot in entities.slots.items():
        current = revised.slots[index]
        if index in freed:
            if current.table is not None or current.generation != slot.generation + 2:
                raise ValueError('Freed native generation differs')
        elif index in replaced:
            expected = [(key, kind, next((c.new for c in changes if c.actor == index and c.field == key), value))
                        for key, kind, value in slot.table.properties()]
            if current.table.properties() != expected or current.generation != slot.generation:
                raise ValueError('Unrelated Actor state changed')
        elif before.payload[slot.start:slot.end] != after.payload[current.start:current.end]:
            raise ValueError('Unrelated entity, squad, inventory or item changed')
    if (before.payload[:entities.header] != after.payload[:revised.header]
            or before.payload[entities.end:] != after.payload[revised.end:]):
        raise ValueError('Non-entity mission content changed')
    return output, dict(original_mission=name, original_sha256=digest,
                        source_sha256=m.sha256(raw), output_sha256=m.sha256(output),
                        changed_actors=sorted(replaced), changed_equipment_slots=len(changes),
                        freed_slots=freed, freed_count=len(freed), freed_generation_delta=2,
                        added_items=0, added_actors=0, all_other_entity_bytes_preserved=True,
                        scripts_terrain_and_encounters_preserved=True,
                        limits='Offline serialization only; M1-M3 native equipment/ammunition/loot '
                               'and peer synchronization acceptance remains required.')
