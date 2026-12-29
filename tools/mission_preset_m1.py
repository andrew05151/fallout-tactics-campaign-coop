"""Alpha 3.2: the five original premade protagonists as one deterministic substitution of the co-op M1 map.

Owner decision 2026-11-24 (Astra Pro assessment, ``poc/alpha32/ASTRA_CHARACTER_ASSESSMENT.md``): the Host chooses Mick, Snake, Peter, Betty or Wilma; the Host owns only that protagonist.  The
working M1 map already contains Mick as a saved character graph grafted from a real single-player start (MP19, ``mission_original_squad``: the Actor and the typed-reference closure of its
inventory, root at registry slot 1307 generation 0 = native full ID ``0x051b0000``, adapted by MP20/MP21: the equipped items move into the carried inventory and their ``BeenApplied``
bookkeeping is cleared).  This module generalises exactly that graft:

* ``extract(save)``: parse a stock single-player start save (the CHARACTER SELECTION -> TAKE -> first mission state, captured natively once per preset), walk the first ordered Player 1 Actor's
  typed-reference closure with the proven MP19 walker and apply the MP20/MP21 adaptation to the closure.  The result (``Graph``) is the adapted record set.
* ``substitute(base, graph)``: replace the protagonist closure of a map that already has one (Mick's, found by the same walker from slot 1307) with ``graph``, keeping every other record of the
  map byte for byte.  Slots only the old closure used become free again (appended to the free list in ascending order), slots only the new closure uses leave the free list in place.
* The Mick control: ``substitute(map, extract(mick_save)) == map`` byte for byte (tests).

Nothing about ownership, placement, briefing or the other squad members changes: the root keeps slot 1307 / generation 0, Player Index 1, GuiSlot 1 and the Selected flag it has in the stock start.
"""
from dataclasses import dataclass
import struct

from tools import mission_original_squad as o

m = o.m
c = o.previous.c
ROOT_SLOT, ROOT_GENERATION, ROOT_OWNER, ROOT_GUI = 1307, 0, 1, 1
EQUIPPED = (('Hand1', 'BeenApplied'), ('Hand2', 'BeenApplied'), ('Armour', 'BeenApplied'))
# The five original single-player premades in CHARACTER SELECTION order (native evidence: the arrow cycles Mick, Snake, Peter, Betty, Wilma).
from tools.mission_preset_registry import PRESETS  # noqa: E402
TEMPLATES = {key: template for key, _, template in PRESETS}
FREE = 65535


@dataclass(frozen=True)
class Graph:
    template: str
    classes: tuple
    records: tuple          # ((slot, generation, kind_index, record_bytes), ...) ascending by slot; record = link(2) generation(2) kind(2) + table bytes (adapted)


def _entity_world(raw_world):
    parsed = m.parse(raw_world)
    return parsed, o.entity_file(parsed)


def _closure(parsed, entities, root_slot=ROOT_SLOT):
    root = entities.slots.get(root_slot)
    if root is None or root.table is None:
        raise ValueError('The protagonist root slot is not a live record')
    return o.warrior_graph(entities, root)


def _inventory(entities, graph):
    found = [s for s in graph.values() if entities.classes[s.kind] == 'Inventory']
    if len(found) != 1:
        raise ValueError('Exactly one inventory in the protagonist closure required')
    return found[0]


def _adapt(parsed, entities, graph):
    """MP20/MP21 for any premade: equipped items become carried, BeenApplied cleared.  Returns {slot: record_bytes}."""
    payload = parsed.payload
    root = graph[ROOT_SLOT]
    inventory = _inventory(entities, graph)
    edits = {}        # slot -> bytearray of the record
    for slot, node in graph.items():
        edits[slot] = bytearray(payload[node.start:node.end])
    refs = []
    for field_name, flag_name in EQUIPPED:
        field = root.table.fields.get(field_name)
        if field is None or field.raw == bytes(4):
            continue
        if field.kind != 12 or len(field.raw) != 4:
            raise ValueError('Equipped reference is not a typed entity handle')
        index, generation = struct.unpack('<HH', field.raw)
        item = graph.get(index)
        if item is None or generation != item.generation:
            raise ValueError('Equipped item is outside the protagonist closure')
        flag = item.table.fields.get(flag_name)
        if flag is None or flag.kind != 1 or flag.raw != b'\x01':
            raise ValueError('Exact native equipped state required')
        refs.append(field.raw)
        record = edits[ROOT_SLOT]
        at = field.offset - root.start
        record[at:at + 4] = bytes(4)
        item_record = edits[index]
        at = flag.offset - item.start
        item_record[at:at + 1] = b'\0'
    if len(set(refs)) != len(refs):
        raise ValueError('Duplicate equipped item references')
    fields = inventory.table.fields
    carried = [v.raw for k, v in fields.items() if k.startswith('ILink') and v.kind == 12]
    size = fields['IListSz'].integer()
    if len(carried) != size or len(set(carried + refs)) != size + len(refs):
        raise ValueError('Duplicate or incomplete starting item references')
    props = []
    for name, kind, value in inventory.table.properties():
        if name == 'IListSz':
            value = struct.pack('<i', size + len(refs))
        if name == 'esbin':
            props.extend((f'ILink{i}', 12, ref) for i, ref in enumerate(refs, size))
        props.append((name, kind, value))
    data = c.spawn._serialize(props)
    # The inventory record is rebuilt from the untouched original bytes around the table (it holds no other edit).
    record = payload[inventory.start:inventory.table.offset] + data + payload[inventory.table.end:inventory.end]
    edits[inventory.index] = bytearray(record)
    return {slot: bytes(record) for slot, record in edits.items()}


def extract(save):
    """Adapted protagonist graph of a native single-player start save."""
    parsed = o.saved_world(save)
    entities = o.entity_file(parsed)
    root = o.native_warrior_root(entities)
    if root.index != ROOT_SLOT or root.generation != ROOT_GENERATION:
        raise ValueError('The native premade must start at slot 1307 generation 0')
    graph = o.warrior_graph(entities, root)
    fields = root.table.fields
    template = fields['EntPath'].string().casefold()
    if template not in set(TEMPLATES.values()):
        raise ValueError('Not an original premade protagonist template: ' + template)
    if fields['Player Index'].integer() != ROOT_OWNER or fields['GuiSlot'].integer() != ROOT_GUI:
        raise ValueError('The native premade must be Player 1, GuiSlot 1')
    records = _adapt(parsed, entities, graph)
    ordered = tuple((slot, graph[slot].generation, graph[slot].kind, records[slot]) for slot in sorted(graph))
    return Graph(template, entities.classes, ordered)


def _free_record(link):
    return struct.pack('<HHH', link, 0, FREE)


def substitute(base, graph):
    """Replace the protagonist closure of the map ``base`` by ``graph``; every other record stays byte for byte."""
    before = m.parse(base)
    entities = o.entity_file(before)
    if entities.classes != graph.classes:
        raise ValueError('Map and premade entity class dictionaries differ')
    old = _closure(before, entities)
    new = {slot: (generation, kind, record) for slot, generation, kind, record in graph.records}
    for slot in new:
        if slot not in old and entities.slots[slot].kind != FREE:
            raise ValueError(f'Premade slot {slot} collides with a live map object')
    freed = [slot for slot in sorted(old) if slot not in new]
    claimed = [slot for slot in new if slot not in old]
    free = [slot for slot in entities.free if slot not in claimed] + freed
    links = dict(zip(free, free[1:] + [0]))
    live = entities.live - len(old) + len(new)
    edits = [(entities.header, entities.header + 6, struct.pack('<HHH', entities.limit, live, free[0] if free else 0))]
    for index, slot in entities.slots.items():
        if index in new:
            edits.append((slot.start, slot.end, new[index][2]))
        elif index in freed:
            edits.append((slot.start, slot.end, _free_record(links[index])))
        elif slot.kind == FREE and links.get(index, 0) != slot.link:
            edits.append((slot.start, slot.start + 2, struct.pack('<H', links.get(index, 0))))
    output, cursor = bytearray(), 0
    for start, stop, data in sorted(edits):
        if start < cursor or stop < start:
            raise ValueError('Overlapping protagonist edits')
        output += before.payload[cursor:start] + data
        cursor = stop
    output += before.payload[cursor:]
    result = before.header[:-8] + struct.pack('<II', len(output), len(output)) + c.team.mode._stored_zlib(bytes(output))
    after = m.parse(result)
    revised = o.entity_file(after)
    if revised.live != live or set(revised.free) != set(free):
        raise ValueError('Protagonist entity counts differ')
    for index, slot in entities.slots.items():
        if index in new or index in old:
            continue
        again = revised.slots[index]
        if slot.kind == FREE:
            continue
        if before.payload[slot.start:slot.end] != after.payload[again.start:again.end]:
            raise ValueError('Existing mission entity changed')
    if (before.payload[:entities.header] != after.payload[:revised.header]
            or before.payload[entities.end:] != after.payload[revised.end:]):
        raise ValueError('Non-entity mission content changed')
    root = revised.slots[ROOT_SLOT]
    fields = root.table.fields
    if (root.generation != ROOT_GENERATION or fields['Player Index'].integer() != ROOT_OWNER
            or fields['GuiSlot'].integer() != ROOT_GUI or set(_closure(after, revised)) != set(new)):
        raise ValueError('Substituted protagonist identity differs')
    return result



from tools.mission_preset_registry import (BASE_DIRECTORY, BY_BASE, BY_KEY, BY_PATH, DIRECTORY, FILE, RECIPE_SHA, SHA, VARIANTS)  # noqa: E402,F401


def variant_bytes(normal, graph):
    """The final co-op New Campaign map for one premade: protagonist substituted, Stitch owned by the Guest."""
    from tools import mission_guest_pair_m1 as pair
    from tools import mission_m1_story as story
    return story.apply(pair.owner_form(substitute(normal, graph)))
