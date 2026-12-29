"""Authoring defects of the shipped M10-M15 missions and Bunker Delta, corrected in the co-op copy of a World (preparation, Track B).

Applied by the launcher after the existing co-op adapters, to an original import and to a canonical co-op reload alike; the original game files
are never touched.  Every rule names its trigger, entity or speech node and the exact original value: an absent one is skipped (a completed
mission keeps no triggers, a killed actor is gone), one that holds something else is refused, and a corrected World is left byte-identical by a
second application.  A one-shot that already fired stays in a co-op save with its latch set and keeps its saved action list: nothing is
appended to it and none of its actions is replaced (a replaced action would have no ``started`` flag and run again at Load).  A value change
keeps every saved progress field of its operation.

A rule that names a trigger also corrects the Guest copies the party adapter made of it (``COOP - Guest copy - <name>``).

The defects were found by an independent review (``poc/missions10-15/NEON_PREPARATION_REVIEW.md``) and verified here against the original files
(``poc/missions10-15/CORRECTIONS.md``); this implementation is our own.  The same module shape as Track A's ``mission_authoring_fixes`` so the
two merge into one table later: the rules are different, nothing is shared.
"""
import struct

from tools import mission_freeport_continuation as f
from tools import mission_freeport_quests as q
from tools import mission_original_squad as native
from tools import mission_placements
from tools import mission_fix_rows as fix_rows
from tools import mission_story_quests as sq


def _text(value):
    return struct.pack('<I', len(value)) + value.encode('latin1')


END = ('esbin', 11, bytes(4))
TYPE = 20              # the stored kind of a ``type`` selector: a kind word and its argument, both length-prefixed strings


def _tagged(tag):
    return _text('ItemsTagged') + _text(tag)


# --- changed values: (trigger, group, operation, key, old raw, new raw) -------------------------------------------------------------
def _change(trigger, operation, key, old, new, group='actions'):
    return (trigger, group, operation, key, old, new)


CHANGES = {
    # Kansas City: "acceptable ghoul losses" records the ghouls DIED, which takes Hazmat out of Bunker Gamma (it waits for FALSE).  And the
    # mutants-reach-the-nuke failure names a text key that does not exist.  Its sibling ``_W`` key would say the Bishop perished, which this
    # trigger does not test; the squad's death text (``M11_FAILUREA_W``, also this mission's default death text) says the mutants broke
    # through the ghoul defences, which is what the trigger tests.
    'mission11': (_change('GAIN REPUTATION - Ghouls have acceptable losses', 'Set Variable', 'Value', _text('TRUE'), _text('FALSE')),
                  # (the second old value is what an earlier preparation build wrote: a test World of that build is migrated, progress kept)
                  _change('Mutants Success', 'Display World Text', 'Text Label', (_text('M11_FAILUREB'), _text('M11_FAILUREB_W')),
                          _text('M11_FAILUREA_W'))),
    # Osceola: the two campaign records of what the party carried out ask for tags no item has (the debrief topics beside them use the
    # right ones).  The party adapter makes each ask the whole team (``PARTY_ITEMS``), so a Guest's briefcase counts too.
    'mission12': (_change('CVAR_M12_BRIEFCASE', ('Quantity - Team', 'Quantity - Player'), 'type', _tagged('detonator_briefcase'),
                          _tagged('M12_Dbriefcase'), 'conditions'),
                  _change('CVAR_M12_JOURNALS', ('Quantity - Team', 'Quantity - Player'), 'type', _tagged('holodisk'),
                          _tagged('M12_Hdisk_Gammorin'), 'conditions')),
    # Junction City: the debrief for a bought fake part names a text key that does not exist (the written one ends in 01).
    'mission15': (_change('Debrief (Bought Fake Robot Part)', 'Add text to Debrief text list', 'Keyname',
                          _text('MISSION_15_DEBRIEF_C00'), _text('MISSION_15_DEBRIEF_C01')),),
    # Coldwater: the auditor's third talk listens for the event of her second (the same as the trigger before it) and so clears the
    # line that trigger has just set.  Her line gets an event of its own, and the third-talk trigger waits for it.
    'mission17': (_change('SPEECH - Players talk to auditor 3rd time, before getting armour', 'Speech Occured', 'Speech Event was',
                          _text('evCaldriss_A01_W'), _text('evCaldriss_A02'), 'conditions'),),
}

# --- replaced actions: (trigger, old operation, the (key, raw) pairs that identify it, replacement operation) ----------------------------
REPLACED_ACTIONS = {
    # Bunker Delta: the end-of-stage trigger sets Blythe's click line and then sets it again (to a line of random barks), so his greeting
    # is never heard.  The second action is the random speech it was meant to be.
    'bunker04': (('CVAR_M19_COMPLETE - END OF STAGE 4', 'Set Click Speech', (('Set Click Speech for Unit', _text('MedBlythe')), ('to', _text('Blythe_E00_F'))),
                  ('Set Random Speech', (('Set Random Speech for Unit', 19, _text('MedBlythe')), ('to', 9, _text('Blythe_E00_F')), END))),),
}

# --- appended actions: (trigger, operation) ------------------------------------------------------------------------------------------
APPENDED = {
    # Newton: retrieving the EMP rifle is meant to add the two bonus Reaver recruits the recruit table already tags for it
    # (``mission19a``: rv03, rv04); no trigger names the list.
    # (trigger, operation, the action already in it that the new one belongs beside: the trigger must still be exactly the shipped one)
    'mission19': (('CVAR_M19_EMP_GUN', ('Modify RecruitPool list', (('Tagname', 4, _text('mission19a')), END)),
                   ('Set Variable', (('Campaign', b'\x01'), ('Variable', _text('CVAR_M19_EMP_GUN')), ('Value', _text('TRUE'))))),),
    # Junction City: when Stephen was healed Casey joins the Brotherhood (she stands in Bunker Delta), but the Casey of the town stays and is there
    # again on a revisit.  The record of the recruitment also takes her controller out of the mission (the way Delta retires Doctor Hyland), once, at
    # completion.  Nothing happens when she was not recruited.  (A flag on the actor, ``Remove on Exit``, cannot tell the two cases apart.)
    'mission15': (('CVAR_M15_NPC_CASEY', ('Player Move State - Deactivate', (('Player', 17, b'\x01\x02'), END)),
                   ('Set Variable', (('Campaign', b'\x01'), ('Variable', _text('CVAR_M15_NPC_CASEY')), ('Value', _text('TRUE'))))),),
}

# --- entity properties: (selector, key, kind, raw, ``before``: the key it is stored in front of, None = replace the value) --------------
# selector: (index or None, template file, tag or None, Player Index or None).  A missing entity is skipped.
ENTITIES = {
    # (Junction City's Casey, who stays in the town after being recruited, is NOT corrected: ``Remove on Exit`` is a property of the actor
    # and applies whether or not she was recruited, so it would take her out of a town she was meant to stay in.  See CORRECTIONS.md.)
    # Coldwater: one citizen of a group of traders carries a merchant stock but no trading flag.
    # (a World that has run holds ``startIndex`` and ``CurrentAction`` between Race Type and ImageRect, an unrun one does not: every barterer
    # of these maps stores the flag in front of CurrentAction, else ImageRect, straight after startIndex, else Race Type)
    'mission17': (((430, 'citizen_08_pistol.ent'), 'Can Barter', 1, b'\x01', ('CurrentAction', 'ImageRect'), ('startIndex', 'Race Type')),),
}
# Newton: the three Elders of the Reavers who are not scientists use the plain Reaver sprites but a Huge race (the Scientist has both
# plain), so they could not re-equip their own armour.  (tag, template, old race, new race)
# ``Race Type`` and ``Item Type`` are read into the SAME member of the actor (BOS.exe: ``Actor::serialize`` and ``Entity::serialize`` both bind
# ``[edi+0x14]``, the item one second), so a changed race alone is overwritten with the old value at every load: both fields are corrected.
RACE_FIELDS = ('Race Type', 'Item Type')
RACES = {'mission19': (('Elder B', 'mis19_warrior.ent', 'ReaverHuge', 'Reaver'), ('Elder C', 'mis19_healer.ent', 'ReaverHuge', 'Reaver'),
                       ('Elder D', 'mis19_ambassador.ent', 'ReaverHuge', 'Reaver'))}

# --- speech nodes: (node name, index of the string, old, new) ----------------------------------------------------------------------
# a node is its name, its text key, its event name and further lines; strings 0, 1, 2
SPEECH_NODES = {
    # Coldwater: Guldo's near-death speech names a text key that was never written, and blocks both players on an error text.  It uses the
    # line he calls out on sight (the only one written for him).
    'mission17': (('Guldo_CO02', 1, 'M17_Guldo_B01_W', 'M17_Guldo_B00_W'),
                  # the auditor's second click line gets the event that her third-talk trigger waits for
                  ('Caldriss_A02', 2, '', 'evCaldriss_A02')),
}

# --- entity property values (M16-M20 preparation): (selector, key, shipped raw, corrected raw) ----------------------------------------
# Changes the value of a property an entity already stores (a container's ``Maximum Weight``, an entity's position): the property keeps
# its stored kind, its place in the table and every other property.  The selector is ENTITIES': (index, template file, tag) with any
# leading part optional; EVERY entity it selects must hold the shipped raw (changed) or the corrected raw (kept); one holding anything
# else is refused, except a ``MOVABLE`` key (``frame``) in a World that has been saved (``fresh=False``): play moves and turns actors, so a frame
# holding neither value is kept exactly as it is and reported in ``kept``.  An entity's position is the ``frame`` property (48 bytes: a 3x3 rotation matrix of floats, then x, y, z as floats; the
# Unofficial Patch's ``e.pos``), so a move is one row with key ``frame`` and both raws given whole.  An empty selection is skipped (a completed mission keeps no such entity).  Rows come from the five M16-M20 mission
# files (``tools/mission_m16_*.py`` ... ``mission_m20_*.py``, engine ``'m1015'``).
FIELD_VALUES = {}
MOVABLE = frozenset(('frame',))

# --- nested property values (M16-M20 preparation, UP-6b): ((slot, generation, template file), key, nested key, shipped raw, corrected raw) ----
# Changes one property INSIDE a property that holds a table (a weapon's ``Mode[n]``: its ``Impact Sound FX``); the table keeps every other nested
# property in its place and the entity keeps every other property.  The row names ONE placed entity by slot AND generation (a slot that was freed
# and reused holds another item), so the placed item and nothing that merely has the same template is touched.  An entity that is not there (gone,
# its slot reused, another template) is skipped.  An original import (``fresh`` not ``False``) refuses anything but the shipped or the corrected
# value; in a saved World a value that holds neither (or a table that does not read) is kept as it is and reported in ``kept``: a Load is never
# refused for an item that play has changed.  Rows come from ``tools/mission_m1620_shared_rows.py`` and ``tools/mission_bunker_epsilon_rows.py``.
NESTED_VALUES = {}

# --- tile placement flags (M16-M20 preparation): (tile-name part, minimum corner or None, shipped flags, corrected flags, count) -----------
# Changes the flags byte of tile placements (``tools/mission_placements.py``: the 56-byte records of the map regions; no length change).  A row
# selects the placements whose tile path contains the name part (case-insensitive), at the given minimum corner ``(x, y, z)`` when one is
# given, and holding the shipped or the corrected flags (other placements of the same tile are left alone, as the patch's own filter does).
# The selection must hold exactly ``count`` placements, else the row is refused (fail-closed on a fresh import); placements already holding
# the corrected flags are kept (a second application changes nothing).  A saved World holds no tile table: the rule is skipped there.  The map
# geometry is loaded from the derived lobby base, so ``corrected_base`` applies the rows to that file (called by the Bunkers' ``base_bytes``; a story
# mission with such a row would need the same call in ``mission_story_continuation.base_bytes``: none has one).  One placement is hidden by naming its tile and corner and the count 1.
PLACEMENT_FLAGS = {}

# --- the rows of the five M16-M20 mission files (plain data; the files import nothing from here) --------------------------------------
from tools import mission_m1620_rows as _m1620        # noqa: E402  (a leaf module: no cycle)
for _name, _table in (('CHANGES', CHANGES), ('REPLACED_ACTIONS', REPLACED_ACTIONS), ('APPENDED', APPENDED), ('ENTITIES', ENTITIES),
                      ('RACES', RACES), ('SPEECH_NODES', SPEECH_NODES), ('FIELD_VALUES', FIELD_VALUES),
                      ('NESTED_VALUES', NESTED_VALUES), ('PLACEMENT_FLAGS', PLACEMENT_FLAGS)):
    for _stem, _rows in _m1620.fixes('m1015', _name).items():
        if _stem in _table:
            raise ValueError('M16-M20 rows must not name an earlier stem: ' + _stem)
        _table[_stem] = _rows

STEMS = frozenset(CHANGES) | frozenset(REPLACED_ACTIONS) | frozenset(APPENDED) | frozenset(ENTITIES) | frozenset(RACES)\
    | frozenset(SPEECH_NODES) | frozenset(FIELD_VALUES) | frozenset(NESTED_VALUES) | frozenset(PLACEMENT_FLAGS)
SPEECH_LIST = f.SPEECH_LIST
NODE = f.SPEECH_NODE


def _holds(operation, key, raw):
    field = operation.table.fields.get(key)
    return field is not None and field.raw == raw


def _operation(name, properties, wide):
    return f.string(name, wide=wide) + f.coop.spawn._serialize(list(properties))


def _finished(payload):
    """A completed mission's retained World keeps no triggers at all: there is no script left to correct."""
    if payload.count(f.MANAGER) != 1:
        raise ValueError('One native trigger manager required')
    return struct.unpack_from('<I', payload, payload.index(f.MANAGER) + len(f.MANAGER))[0] == 0


def _fired(payload, trigger):
    """A latched record: it fired, whether or not its actions have all run (see the module note)."""
    return bool(sq.record_flags(payload, trigger)[8])


def _family(ts, name):
    """The original trigger and every Guest copy of it."""
    found = [t for t in ts if t.name == name]
    if len(found) > 1:
        raise ValueError('Unique original trigger required: ' + name)
    return found + [t for t in ts if sq.copy_source(t.name) == name]


def _changed_operation(payload, operation, key, raw):
    """The operation with ``key`` set to ``raw``, kind and every other property (progress fields included) as saved."""
    properties = [(name, kind, raw if name == key else value) for name, kind, value in operation.table.properties()]
    wide = bool(struct.unpack_from('<I', payload, operation.start)[0] & 0x80000000)
    return _operation(operation.name, properties, wide)


def _shared_change(payload, ts, name, group, operation, key, old, new, edits, applied):
    """A ``CHANGES`` row whose trigger name is carried by several triggers (``fix_rows.Shared``): the one operation, among all of them and their
    Guest copies, that holds the shipped or the corrected value is changed.  Two such operations are refused; none is skipped (the one-shot
    that held it has fired and is gone from a saved World, and its namesakes hold other values)."""
    kinds = (operation,) if isinstance(operation, str) else operation
    olds = old if isinstance(old, tuple) else (old,)
    holding = [(trigger, op, any(_holds(op, key, o) for o in olds)) for trigger in ts
               if trigger.name == name or sq.copy_source(trigger.name) == name
               for op in getattr(trigger, group) if op.name in kinds and (_holds(op, key, new) or any(_holds(op, key, o) for o in olds))]
    if len(holding) > 1:
        raise ValueError('One shipped operation required among the namesakes: %s / %s' % (name, operation))
    for trigger, op, shipped in holding:
        if shipped:
            edits.append((op.start, op.table.end, _changed_operation(payload, op, key, new)))
            applied.append('changed %s: %s' % (trigger.name, operation))


def _script_edits(world, stem):
    payload = world.payload
    if not any(stem in table for table in (CHANGES, REPLACED_ACTIONS, APPENDED)) or _finished(payload):
        return [], []
    ts = q.triggers(world, remaining=True)
    edits, applied, appended = [], [], {}

    for name, group, operation, key, old, new in CHANGES.get(stem, ()):
        if isinstance(name, fix_rows.Shared):
            _shared_change(payload, ts, name, group, operation, key, old, new, edits, applied)
            continue
        for trigger in _family(ts, name):
            ops = [op for op in getattr(trigger, group) if op.name in ((operation,) if isinstance(operation, str) else operation)]
            done = [op for op in ops if _holds(op, key, new)]
            wrong = [op for op in ops if any(_holds(op, key, o) for o in (old if isinstance(old, tuple) else (old,)))]
            if len(done) + len(wrong) != 1:
                raise ValueError('Shipped operation required: %s / %s' % (trigger.name, operation))
            if wrong:
                edits.append((wrong[0].start, wrong[0].table.end, _changed_operation(payload, wrong[0], key, new)))
                applied.append('changed %s: %s' % (trigger.name, operation))

    for name, operation, identity, replacement in REPLACED_ACTIONS.get(stem, ()):
        trigger = next(iter(_family(ts, name)), None)
        if trigger is None:
            continue
        old = [op for op in trigger.actions if op.name == operation and all(_holds(op, key, raw) for key, raw in identity)]
        done = [op for op in trigger.actions if op.name == replacement[0]
                and all(op.table.fields.get(k) is not None and op.table.fields[k].raw == v for k, _, v in replacement[1] if k != 'esbin')]
        if len(old) + len(done) != 1:
            raise ValueError('Shipped action required: %s / %s' % (name, operation))
        if old and not _fired(payload, trigger):
            wide = bool(struct.unpack_from('<I', payload, old[0].start)[0] & 0x80000000)
            edits.append((old[0].start, old[0].table.end, _operation(*replacement, wide)))
            applied.append('replaced %s: %s' % (name, operation))

    for name, action, anchor in APPENDED.get(stem, ()):
        trigger = next(iter(_family(ts, name)), None)
        if trigger is not None and not _fired(payload, trigger):
            if not any(op.name == anchor[0] and all(_holds(op, k, v) for k, v in anchor[1]) for op in trigger.actions):
                raise ValueError('Shipped action required: %s / %s' % (name, anchor[0]))
        if (trigger is not None and not _fired(payload, trigger)
                and not any(op.name == action[0] and all(_holds(op, k, v) for k, _, v in action[1] if k != 'esbin')
                            for op in trigger.actions)):
            appended.setdefault(trigger.name, []).append(action)

    for name, actions in appended.items():
        trigger = _family(ts, name)[0]
        wide = bool(struct.unpack_from('<I', payload, trigger.actions[0].start)[0] & 0x80000000)
        end = trigger.actions[-1].table.end
        edits.append((end, end, b''.join(_operation(*action, wide) for action in actions)))
        edits.append((trigger.action_count_at, trigger.action_count_at + 4, struct.pack('<I', len(trigger.actions) + len(actions))))
        applied.append('appended %s: %d' % (name, len(actions)))
    return edits, applied


def _selected(table, template, tag, index_of, wanted):
    return ('EntPath' in table.fields and table.fields['EntPath'].string().lower().endswith('/' + template.lower())
            and (wanted is None or index_of == wanted)
            and (tag is None or ('Tag Name' in table.fields and table.fields['Tag Name'].raw == _text(tag))))


def _entity_edits(world, stem, fresh=None, kept=None):
    """``(edits, applied)``.  ``fresh=False`` (a saved World) keeps a ``MOVABLE`` property holding neither value and appends a note to ``kept``."""
    rules, races, values = ENTITIES.get(stem, ()), RACES.get(stem, ()), FIELD_VALUES.get(stem, ())
    if not rules and not races and not values:
        return [], []
    entities = native.entity_file(world)
    payload = world.payload
    edits, applied = [], []

    def rewrite(table, properties, label):
        if f.coop.spawn._serialize(table.properties()) != payload[table.offset:table.end]:
            raise ValueError('Entity table does not round-trip: ' + label)
        edits.append((table.offset, table.end, f.coop.spawn._serialize(properties)))
        applied.append(label)

    for selector, key, kind, raw, before, after in rules:
        wanted, template, *rest = (None, *selector) if isinstance(selector[0], str) else selector
        tag = rest[0] if rest else None
        for slot in entities.slots.values():
            table = slot.table
            if table is None or not _selected(table, template, tag, slot.index, wanted):
                continue
            properties = table.properties()
            names = [name for name, _, _ in properties]
            if key in names:
                if properties[names.index(key)][2] != raw:
                    raise ValueError('Shipped entity property required: %s %s' % (template, key))
                continue
            fronts = [b for b in ((before,) if isinstance(before, str) else before) if b in names]
            at = names.index(fronts[0]) if fronts else -1
            if at < 1 or names[at - 1] not in ((after,) if isinstance(after, str) else after):
                raise ValueError('Shipped entity layout required: ' + template)
            properties.insert(at, (key, kind, raw))
            rewrite(table, properties, 'entity %s %s' % (template, key))

    for selector, key, old, new in values:
        wanted, template, *rest = (None, *selector) if isinstance(selector[0], str) else selector
        tag = rest[0] if rest else None
        for slot in entities.slots.values():
            table = slot.table
            if table is None or not _selected(table, template, tag, slot.index, wanted):
                continue
            if key not in table.fields:
                raise ValueError('Shipped entity property required: %s %s' % (template, key))
            held = table.fields[key].raw
            if held == new:
                continue
            if held != old:
                if fresh is False and key in MOVABLE:
                    if kept is not None:
                        kept.append('kept %s %s of slot %d: neither the shipped nor the corrected value' % (template, key, slot.index))
                    continue
                raise ValueError('Shipped entity property value required: %s %s' % (template, key))
            properties = [(name, kind, new if name == key else value) for name, kind, value in table.properties()]
            rewrite(table, properties, 'value %s %s' % (template, key))

    for tag, template, old, new in races:
        for slot in entities.slots.values():
            table = slot.table
            if table is None or not _selected(table, template, tag, slot.index, None):
                continue
            if any(key not in table.fields for key in RACE_FIELDS):      # either one missing is refused, never skipped
                raise ValueError('Shipped race fields required: ' + template)
            state = tuple(table.fields[key].raw for key in RACE_FIELDS)
            if state == (_text(new),) * 2:
                continue
            # the shipped pair, or what the earlier correction wrote (the race alone, which the game then reverted on its next save)
            if state not in ((_text(old),) * 2, (_text(new), _text(old))):
                raise ValueError('Shipped race required: ' + template)
            properties = [(name, kind, _text(new) if name in RACE_FIELDS else value) for name, kind, value in table.properties()]
            rewrite(table, properties, 'race %s %s' % (template, new))
    return edits, applied


def _table_value(raw):
    """The properties of a property value that holds a table (a length word, then the table): refused unless it reads to its end and writes back identically."""
    if len(raw) < 4 or struct.unpack_from('<I', raw)[0] != len(raw) - 4:
        raise ValueError('Table value length differs')
    blob = raw[4:]
    if not blob.startswith(f.m.ESH):
        raise ValueError('Table value required')
    reader = f.m.Reader(blob, len(f.m.ESH))
    properties = []
    for _ in range(reader.uint()):
        name = reader.string()
        kind, size = reader.uint(), reader.uint()
        properties.append((name, kind, reader.take(size)))
    if reader.offset != len(blob) or f.coop.spawn._serialize(properties) != blob:
        raise ValueError('Table value does not round-trip')
    return properties


def _nested_edits(world, stem, fresh=None, kept=None):
    rows = NESTED_VALUES.get(stem, ())
    if not rows:
        return [], []
    entities = native.entity_file(world)
    edits, applied = [], []
    for (index, generation, template), key, nested, old, new in rows:
        slot = entities.slots.get(index)
        table = None if slot is None else slot.table
        if (table is None or slot.generation != generation or 'EntPath' not in table.fields
                or not table.fields['EntPath'].string().lower().endswith('/' + template.lower())):
            continue
        try:
            if key not in table.fields:
                raise ValueError('Shipped entity property required')
            inner = _table_value(table.fields[key].raw)
            names = [name for name, _, _ in inner]
            if names.count(nested) != 1:
                raise ValueError('Shipped nested property required')
            held = inner[names.index(nested)][2]
            if held != old and held != new:
                raise ValueError('Shipped nested property value required')
        except ValueError as error:
            if fresh is False:
                if kept is not None:
                    kept.append('kept %s %s %s of slot %d: %s' % (template, key, nested, index, error))
                continue
            raise ValueError('%s: %s %s %s' % (error, template, key, nested))
        if held == new:
            continue
        body = f.coop.spawn._serialize([(name, kind, new if name == nested else raw) for name, kind, raw in inner])
        properties = [(name, kind, struct.pack('<I', len(body)) + body if name == key else raw) for name, kind, raw in table.properties()]
        if f.coop.spawn._serialize(table.properties()) != world.payload[table.offset:table.end]:
            raise ValueError('Entity table does not round-trip: ' + template)
        edits.append((table.offset, table.end, f.coop.spawn._serialize(properties)))
        applied.append('nested %s %s %s' % (template, key, nested))
    return edits, applied


def _placement_edits(world, stem):
    rows = PLACEMENT_FLAGS.get(stem, ())
    if not rows:
        return [], []
    names, found = mission_placements.placements(world.payload)
    if not found:                                       # a saved World: the geometry comes from the map file
        return [], []
    edits, applied = [], []
    for part, corner, old, new, count in rows:
        if old == new:
            raise ValueError('Distinct placement flags required')
        selected = [p for p in found if part.lower() in names[p.tile].lower() and p.flags in (old, new)
                    and (corner is None or tuple(p.minimum) == tuple(corner))]
        if len(selected) != count:
            raise ValueError('Shipped placements required: %s x%d, found %d' % (part, count, len(selected)))
        changed = [p for p in selected if p.flags == old]
        edits += [(p.offset + mission_placements.FLAGS_AT, p.offset + mission_placements.FLAGS_AT + 1, bytes([new])) for p in changed]
        if changed:
            applied.append('placement flags %s: %d' % (part, len(changed)))
    return edits, applied


def corrected_base(raw, stem):
    """The derived base map ``raw`` of ``stem`` with its ``PLACEMENT_FLAGS`` rows; the same bytes for a map without such rows, refused when the rows
    find no tile table to act on."""
    if stem not in PLACEMENT_FLAGS:
        return raw
    world = f.m.parse(raw)
    if not mission_placements.placements(world.payload)[1]:
        raise ValueError('A map file with its tile table is required: ' + stem)
    edits, _ = _placement_edits(world, stem)
    return f.pack(world, f.replace(world.payload, edits)) if edits else raw


def _speech_edits(world, stem):
    rules = SPEECH_NODES.get(stem)
    if not rules:
        return [], []
    payload = world.payload
    if payload.count(SPEECH_LIST) != 1:
        raise ValueError('One native speech list required')
    at = payload.index(SPEECH_LIST) + len(SPEECH_LIST)
    count = struct.unpack_from('<I', payload, at)[0]
    reader = f.m.Reader(payload, at + 4)
    edits, applied, seen = [], [], set()
    for _ in range(count):
        if reader.take(len(NODE)) != NODE:
            raise ValueError('Native speech node tag differs')
        reader.take(1)
        strings = []
        for _ in range(14):
            start = reader.offset
            value = f.text(reader)
            strings.append((start, reader.offset, value))
        for name, index, old, new in rules:
            if strings[0][2] != name:
                continue
            if name in seen:
                raise ValueError('Unique speech node required: ' + name)
            seen.add(name)
            start, end, value = strings[index]
            wide = bool(struct.unpack_from('<I', payload, start)[0] & 0x80000000)      # a saved World may store its strings wide
            if value == new:
                continue
            if value != old or payload[start:end] != f.string(old, wide=wide):
                raise ValueError('Shipped speech node required: ' + name)
            edits.append((start, end, f.string(new, wide=wide)))
            applied.append('speech %s %d -> %s' % (name, index, new))
    return edits, applied


def apply_payload(world, stem, *, fresh=None, kept=None):
    """``(payload, applied)`` for one parsed saved World of mission or Bunker ``stem``.

    ``fresh=False`` says the World has been saved (a canonical co-op reload): an entity position that play has moved (``FIELD_VALUES``) or a
    nested value that holds neither of its two values (``NESTED_VALUES``) is then kept and noted in the list ``kept``.  Anything else (an original
    import, or no statement) requires every shipped value."""
    payload = world.payload
    edits, applied = [], []
    for found in (_script_edits(world, stem), _entity_edits(world, stem, fresh, kept),
                  _nested_edits(world, stem, fresh, kept), _placement_edits(world, stem), _speech_edits(world, stem)):
        edits += found[0]
        applied += found[1]
    return (f.replace(payload, edits) if edits else payload), applied


def apply_saved(save, stem, *, fresh=None):
    """``(saved World member, report)``; a World with nothing to correct is returned unchanged.

    Every rule is idempotent and none creates a one-shot.  ``fresh=False`` (a canonical reload of a saved World) only lets an entity position
    that play has moved stay as it is (``MOVABLE``) and a placed weapon's nested sound that holds neither value (``NESTED_VALUES``): they are
    listed in the report's ``kept`` and nothing else is relaxed."""
    if stem not in STEMS:
        return save, dict(applied=[])
    world = native.saved_world(save)
    kept = []
    payload, applied = apply_payload(world, stem, fresh=fresh, kept=kept)
    note = dict(kept=kept) if kept else {}
    if payload == world.payload:
        return save, dict(applied=[], **note)
    out = q.repack(save, world, payload)
    if apply_payload(native.saved_world(out), stem, fresh=fresh)[0] != payload:
        raise ValueError('Corrected World is not stable')
    return out, dict(applied=applied, source_sha256=f.m.sha256(save), saved_sha256=f.m.sha256(out), **note)
