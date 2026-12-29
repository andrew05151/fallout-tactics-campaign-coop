"""Authoring defects of the shipped mission and Bunker scripts, corrected in the co-op copy of a World (Alpha 04 Track A).

Applied by the launcher after the existing co-op adapters, to an original import and to a canonical co-op reload alike.  The original game
files are never touched.  Every rule names its trigger and the exact original value: an absent trigger is skipped (a completed mission keeps
none), a trigger that holds something else is refused, and a corrected World is left byte-identical by a second application.  A one-shot
that already fired stays in a co-op save with its latch set and keeps its saved action list: nothing is appended to it.

The defects were identified with the Fallout Tactics Unofficial Patch as a reference and verified here against the original files
(``poc/alpha4/ALPHA4_TRACKA_FIDELITY_REPORT.md``); this implementation is our own.
"""
import struct

from tools import mission_freeport_continuation as f
from tools import mission_freeport_quests as q
from tools import mission_original_squad as native
from tools import mission_story_quests as sq


def _text(value):
    return struct.pack('<I', len(value)) + value.encode('latin1')


END = ('esbin', 11, bytes(4))


def _set_variable(variable, value, *, campaign=False):
    return ('Set Variable', (*((('Campaign', 1, b'\x01'),) if campaign else ()),
                             ('Variable', 4, _text(variable)), ('Value', 4, _text(value)), END))


def _is_variable(variable, value):
    return ('Variable', (('Variable', 4, _text(variable)), ('is Value', 4, _text(value)), END))


# --- changed values: (trigger, group, operation, key that identifies it, old raw, ((key, kind, new raw), ...)) ----------------------
def _change(trigger, operation, key, kind, old, new, group='actions'):
    return (trigger, group, operation, key, _text(old), ((key, kind, _text(new)),))


CHANGES = {
    # Brahmin Wood (V1.2, Mission 1 opened from New Campaign's own World; the old co-op maps are corrected by
    # ``mission_m1_fixes``): both "Tribals lost" debriefs name a text that does not exist.
    'mission01': tuple(_change('DEBRIEF - %s BOS survived, Tribals lost - %s Reputation' % (who, lose), 'Add text to Debrief text list',
                               'Keyname', 4, 'MISSION_01_DEBREIF_B02', 'MISSION_01_DEBRIEF_B02')
                       for who, lose in (('All', 'lose'), ('some', 'Lose'))),
    # Freeport: the freed Ripley's team change names no player and a team the map lacks; Charon, freed the same way, joins the escapees.
    'mission02': (('SPEECH - PCs Talk To Ripley First Time <Prisoner Freed>', 'actions', 'Change Team', 'Team', _text('PCs'),
                   (('Player', 17, b'\x01\x13'), ('Team', 9, _text('Escapees_Team')))),),
    # Rock Falls: the trigger recording that Dyson escaped writes FALSE; Bunker Beta waits for TRUE.
    'mission03': (_change('CVAR_M03_NPC_DYSON_FREE', 'Set Variable', 'Value', 4, 'FALSE', 'TRUE'),),
    # Peoria: the internal turrets are moved to a team that does not exist, so they stay hostile after the lockdown is lifted.
    'mission05': tuple(_change(trigger, 'Change Team', 'Team', 9, 'Sleeping Turrets', '8 Sleeping Turrets')
                       for trigger in ("Poppin'Up'n'Down", 'Shut Down Internal Turrets', 'Lockdown switch up again')),
    # Quincy: Hotfix 3 respelled the siren trigger's bomb tags and so made the siren destroy the generators, which the shipped game never
    # does.  A save made by that build gets the shipped spelling back.
    'mission06': tuple(_change('CRITICAL - BL Kill Gen', 'Set object script state', 'Set Unit', 19, old, new)
                       for old, new in (('gen_bomb', 'Gen_Bomb'), ('gen_bomb2', 'Gen_Bomb2'))),
    # Springfield: killing Withers completes the Mayor's objective again; objective 2 is the one about Withers.
    'mission08': (_change('Mission_Objective_02_Complete', 'Complete Objective', 'Complete Objective', 9,
                          'M08_OBJ_01', 'M08_OBJ_02'),),
}

# --- replaced conditions: (trigger, operation, key, raw, replacement operation) ---------------------------------------------------
REPLACED_CONDITIONS = {
    # Brahmin Wood: the two speeches after the raider leader's death test a variable nothing sets; a lost prisoner is
    # recorded as M01_Tribals_Attacked, which the map's other speeches and debriefs read (as ``mission_m1_fixes``).
    'mission01': tuple(('SPEECH - Tribals Spoken To After, Prisoners ' + which, 'Variable', 'Variable', _text('M01_Prisoners_All_Alive'),
                        _is_variable('M01_Tribals_Attacked', value))
                       for which, value in (('All Alive', 'F'), ('Lost', 'T'))),
    # Macomb: the reputation for Phillip's glasses waits for a speech event no line raises.  Ask what the objective asks instead.
    'mission04': (('CVAR_M04_NPC_LIBRARIAN', 'Speech Occured', 'Speech Event was', _text('evPhillip_GivenGlassesSpeech'),
                   ('Quantity - Unit', (('Unit', 19, _text('Phillip')), ('has', 18, b'\x01\x00\x00\x00\x00'),
                                        ('type', 20, _text('ItemsTagged') + _text('Glasses')), END))),),
}

# --- replaced on an original import only, same row shape: a co-op save made inside the mission keeps the script it was saved with ---
REPLACED_ON_IMPORT = {
    # Freeport (V1.2): the success trigger asks that Charon has escaped, the completion trigger beside it that the Elder is alive in
    # the Escape Zone.  The completion now asks what the success asks, so a won mission cannot go unrecorded.
    'mission02': (('CVAR_M02_COMPLETE', 'Quantity - Player', 'at', _text('Escape Zone'), _is_variable('Charon_Escaped', 'true')),),
}

# --- appended actions: (trigger, operation) --------------------------------------------------------------------------------------
APPENDED = {
    # Rock Falls: freeing Nanuk adds the two tribal recruits the recruit table already tags for it.
    'mission03': (('CVAR_M03_NPC_NANUK_FREE', ('Modify RecruitPool list', (('Tagname', 4, _text('mission03a')), END))),),
    # Quincy: the rescued ghouls are never written to the campaign, so Bunker Beta never adds its third ghoul recruit.
    'mission06': (('DEBRIEF TOPIC 2 - Ghouls Rescued - Add Reputation',
                   _set_variable('CVAR_M06_GHOULS_SAVED', 'TRUE', campaign=True)),),
    # Bunker Alpha: one of the eleven Beast Lord encounter groups is never switched on.
    'bunker01': (('ENABLE RANDOM ENCS FOR STAGE 2 - BEAST LORDS',
                  ('Set Random Encounter Enable', (('Set Random Encounter', 4, _text('BeastPack01_Easy')), ('Enabled to', 1, b'\x01'), END))),),
}

# --- variables the shipped scripts read but never initialise (an unset variable matches neither True nor False) --------------------
SEEDED = {
    'mission06': {'Hillary_Gen': 'False', 'Hillary_Evita': 'False', 'Hillary_Felix': 'False'},
    'mission07': {'Met_Matriarch': 'False'},        # the opening trigger initialises the misspelt ``Met_Matriach``
}

# --- entity tags: (shipped tag, template folder entry, intended tag) --------------------------------------------------------------
ENTITY_TAGS = {'mission09': (('Mis09_KeySecret', 'mis09_Key_Secret.ent', 'key_Chest'),)}        # St. Louis: the key opens no lock

# --- speakers naming speech nodes by their names from before a rename: {stem: {old: new}} ----------------------------------------
SPEECH_NAMES = {'mission08': {'RightWing_A_01_F': 'RWing_A_01_F', 'RightWing_A_02_F': 'RWing_A_02_F',
                              'NonRacist_A_01_F': 'NRac_A_01_F', 'NonRacist_A_02_F': 'NRac_A_02_F'}}

# --- objectives the shipped opening script never adds, although its text exists and a trigger is about it ------------------------
AT_START = {'mission08': ('M08_OBJ_02',)}

# --- restored objectives (original strings, original triggers; owner decision 2026-12-08) -----------------------------------------
BRIEFED = 'COOP_Quincy_Briefed'
OBJECTIVE_PREFIX = 'COOP - Objective - '
RESTORED = {
    # The mayor's thank-you names three hostage situations; the shipped script lists only the daughter.  Completion follows the
    # variables the original rescue triggers already set, so it does not matter whether the rescue or the conversation comes first.
    'mission06': dict(trigger='SPEECH - Hillary says Hillary_A00_W - ADD OBJECTIVE 2 ',
                      objectives=(('M06_OBJ_03', 'Gen_Rescued'), ('M06_OBJ_04', 'Felix_Rescued'))),
}

# --- speech lines whose text was never written (Alpha 5 CP3 FD) -------------------------------------------------------------------
# A line whose text key has no text shows as a red "Locale not found" when the node is spoken.  The shipped map keeps six line slots per
# speech node (key, event) and fills an unused slot with ``None``: the unwritten line becomes an unused slot, so only written lines are spoken.
# {stem: ((node, ((slot, key shipped there, event shipped there), ...)), ...)}.  Every key was checked against the shipped locale files
# (``tests/test_alpha5_authoring_fidelity.py``); a line that holds anything else is refused.
def _mardin_lines():
    nodes = []
    for number, kind in enumerate(('Wasp', 'Wasp', 'Sleeping', 'Sleeping', 'Deathclaw', 'Deathclaw', 'Cemetary', 'Cemetary',
                                   'Patrol', 'Patrol', 'Misc', 'Misc'), 1):
        nodes.append(('Beast_%d_%s' % (number, kind), ((3, 'M07_Beastlord%02d_A03' % number, ''),)))
    for number in range(1, 7):
        nodes.append(('Prisoner_%d_Help' % number, ((3, 'M07_Prisoner%02d_A03' % number, ''),)))
        # the fourth rescue line also raised the event that switched the prisoner to the (wholly unwritten) escape lines
        nodes.append(('Prisoner_%d_Rescue' % number, ((3, 'M07_Prisoner%02d_B03' % number, 'Talk_C%d' % number),)))
    # The Beast Lord master's windowed line when he sees the squad after the Matriarch's death (a script forces it): no text was ever written
    # for it and no written line of his fits (Alpha 5 CP3 CT, PO-04).  His speech file has no such situation.  The node holds no line then,
    # as the shipped game's own forced speech of Freeport's Cypher (``nCypher_Spotted``) already does.
    if EMPTY_DAR_D:
        nodes.append(('Dar_D', ((0, 'M07_Dar_D00_W', ''),)))
    return tuple(nodes)


# Held back by the lead (2026-12-12) until a native run fires that trigger: today the node shows the engine's "Locale not found" window, which
# both games dismiss normally; an emptied forced windowed speech has not yet been seen to release the shared co-op pause on both games.
EMPTY_DAR_D = False


SPEECH_LINES = {'mission07': _mardin_lines()}

# --- speech lines that name a sibling character's or situation's key although their own is written (Alpha 5 CP3 CT, PO-23) ---------------
# {stem: ((node, ((slot, key shipped there, key that belongs there), ...)), ...)}.  Each rule was checked against the shipped data
# (``tests/test_alpha5_ct_content.py``): the shipped key has text and is used by the sibling's node too, the key that belongs there has text
# and is used by no node of the map (so only this slip leaves it unheard).
def _siren_lines():
    return tuple(('Beastlord%02d_K' % number, tuple((slot, 'M06_Beastlord%02d_H%02d' % (number, slot), 'M06_Beastlord%02d_K%02d' % (number, slot))
                                                    for slot in (0, 1))) for number in (1, 2, 3, 4))


SPEECH_SWAPS = {
    # Quincy: the four Beast Lords' two siren shouts carry their hostage-killing (situation H) lines; the siren (K) lines are written for them.
    # Speech only: what the siren does is unchanged.
    'mission06': _siren_lines(),
    # Bunker Alpha: Smith's click line, a brother's and a guard's last random line are another situation's or character's
    'bunker01': (('Smith_B00_W', ((5, 'B01_Smith_C05', 'B01_Smith_B05'),)),
                 ('Brother03_D00_F', ((5, 'B01_Brother03_D02', 'B01_Brother04_D02'),)),
                 ('Guard02_C00_F', ((5, 'B01_Guard01_C05', 'B01_Guard02_C05'),))),
    # Bunker Gamma: two of the second guard's lines are the first guard's; the first guard's last line is from his situation D set
    'bunker03': (('Guard02_E00_F', ((2, 'B03_Guard01_E02', 'B03_Guard02_E02'), (4, 'B03_Guard01_E04', 'B03_Guard02_E04'))),
                 ('Guard01_B00_F', ((5, 'B03_Guard01_D01', 'B03_Guard01_B05'),))),
    # Release V1 (Unofficial Patch P-06): the other misdirected lines of the shipped maps.  Each shipped key is a sibling's line, used
    # twice, while the right key has text and is used by no node.
    'mission02': (('nRaider_PrisonGuard', ((2, 'M02_Raider_A02', 'M02_Raider_B02'),)),),
    'mission04': (('nBandit_PreAmbush3', ((4, 'M04_Bandit_B16', 'M04_Bandit_A16'),)),
                  ('nBandit_SeePlayer2', ((0, 'M04_Bandit_A06', 'M04_Bandit_B06'),)),
                  ('nJunkie1_Ramble', ((0, 'M04_Junkie02_A00', 'M04_Junkie01_A00'),)),
                  ('nJunkie4_Ramble', ((3, 'M04_Junkie03_A03', 'M04_Junkie04_A03'),)),
                  ('nDest2_Ramble', ((1, 'M04_Destitute04_A01', 'M04_Destitute02_A01'),)),
                  ('nDest1_Angry', ((3, 'M04_Destitute02_B03', 'M04_Destitute01_B03'),)),),
    'mission08': (('RWing_A_02_F', ((0, 'M08_Rightwing_A02', 'M08_Rightwing_A06'),)),),
    'mission10': (('SMGuard03_SitA', ((3, 'M10_Guard01_A03', 'M10_Guard03_A03'),)),),
    'mission15': (('Enforcer03_A', ((1, 'M15_Enforcer01_A01', 'M15_Enforcer03_A01'),)),),
    'mission16': (('Jake_E', ((1, 'M16_Mike_E01', 'M16_Jake_E01'),)),),
    'mission17': (('Preacher_FL', ((3, 'M17_Brad_A03', 'M17_Donald_A03'),)),),
    'bunker04': (('Guard01_B00_F', ((4, 'B04_Guard02_B04', 'B04_Guard01_B04'), (5, 'B04_Guard02_B05', 'B04_Guard01_B05'),)),
                  ('Brother01_C00_F', ((5, 'B04_Brother06_A02', 'B04_Brother06_C02'),)),
                  ('Brother01_D00_F', ((2, 'B04_Brother02_D02', 'B04_Brother01_D02'),)),),
    'missionZ06': (('EQ Merchant 3', ((2, 'MZ06_EQ02_A02', 'MZ06_EQ03_A02'),)),),
}

# --- guards whose patrol names a route that does not exist (Alpha 5 CP3 CT, PO-23) ------------------------------------------------------
# {stem: ((controller's ``Move Target Tag`` as shipped, route it was meant to walk, points of that route), ...)}.  A unit with a waypoint
# controller walks the waypoints sharing its tag; the shipped tag matches none.
RETARGETS = {'mission06': (('Brothel Patrol', 'Brothel Patrol1', 2),),      # the first brothel guard stands on that route's first point
             'mission12': (('smoiltankwalkway_wp', 'smOilTankWalkway_wp', 1),)}      # Release V1 (P-07): the tag's capitals differ
MOVE_TARGET = 'Move Target Tag'

# --- patrol and escape routes whose waypoints are numbered wrongly (Alpha 5 CP3 FD) -----------------------------------------------
# A route is the waypoints sharing a tag, each with a ``Waypoint Index`` (a missing one reads 0) and the list of indices it leads to.
# 'loop': two points both index 0 and both leading to 1, which does not exist: the second becomes point 1 and leads back to 0.
# 'run': the shipped path numbers two points 13 (one leads on to 14, the other is the end): the end becomes point 14.
ROUTES = {'bunker02': (('WP_INC_Ghouls', 'loop', 2),), 'mission07': (('wp_prisonrun', 'run', 15),)}
WAYPOINT_INDEX, WAYPOINT_NEXT = 'Waypoint Index', 'Next Waypoint List'

# --- the rows of the five M16-M20 mission files (plain data; the files import nothing from here) --------------------------------------
from tools import mission_m1620_rows as _m1620        # noqa: E402  (a leaf module: no cycle)
for _name, _table in (('CHANGES', CHANGES), ('REPLACED_CONDITIONS', REPLACED_CONDITIONS), ('APPENDED', APPENDED), ('SEEDED', SEEDED),
                      ('ENTITY_TAGS', ENTITY_TAGS), ('SPEECH_NAMES', SPEECH_NAMES), ('AT_START', AT_START), ('SPEECH_LINES', SPEECH_LINES),
                      ('SPEECH_SWAPS', SPEECH_SWAPS), ('RETARGETS', RETARGETS), ('ROUTES', ROUTES)):
    for _stem, _rows in _m1620.fixes('authoring', _name).items():
        if _stem in _table:
            raise ValueError('M16-M20 rows must not name an earlier stem: ' + _stem)
        _table[_stem] = _rows

STEMS = frozenset(CHANGES) | frozenset(REPLACED_CONDITIONS) | frozenset(REPLACED_ON_IMPORT) | frozenset(APPENDED) | frozenset(SEEDED)\
    | frozenset(ENTITY_TAGS) | frozenset(RESTORED) | frozenset(SPEECH_NAMES) | frozenset(AT_START)\
    | frozenset(SPEECH_LINES) | frozenset(ROUTES) | frozenset(SPEECH_SWAPS) | frozenset(RETARGETS)


def _holds(operation, properties):
    """Whether an operation holds every declared property (saved Worlds add progress fields, which are ignored)."""
    fields = operation.table.fields
    return all(key == 'esbin' or key in fields and fields[key].kind == kind and fields[key].raw == raw for key, kind, raw in properties)


def _operation(name, properties, wide):
    return f.string(name, wide=wide) + f.coop.spawn._serialize(list(properties))


def _one(ts, name):
    found = [t for t in ts if t.name == name]
    if len(found) > 1:
        raise ValueError('Unique original trigger required: ' + name)
    return found[0] if found else None


def _fired(payload, trigger):
    """A latched record: it fired, whether or not its actions have all run.  The engine keeps stepping it without rechecking its
    conditions, so an action appended to it would run on the next load: a retroactive change."""
    return bool(sq.record_flags(payload, trigger)[8])


def _changed_operation(payload, operation, new):
    """The operation with ``new`` properties set; a missing key is put in front, as the shipped sibling operations store it."""
    properties = list(operation.table.properties())
    for key, kind, raw in reversed(new):
        for index, (name, _, _) in enumerate(properties):
            if name == key:
                properties[index] = (key, kind, raw)
                break
        else:
            properties.insert(0, (key, kind, raw))
    wide = bool(struct.unpack_from('<I', payload, operation.start)[0] & 0x80000000)
    return _operation(operation.name, properties, wide)


def _finished(payload):
    """A completed mission's retained World keeps no triggers at all: there is no script left to correct."""
    if payload.count(f.MANAGER) != 1:
        raise ValueError('One native trigger manager required')
    return struct.unpack_from('<I', payload, payload.index(f.MANAGER) + len(f.MANAGER))[0] == 0


def _one_shot(payload, ts):
    """``(flags, wide name)`` for a new one-shot record: those of an untouched one-shot of this World."""
    model = next(t for t in ts if sq.record_flags(payload, t)[8:10] == b'\0\0')
    wide = bool(struct.unpack_from('<I', payload, model.start + len(f.coop.audit.TRIGGER))[0] & 0x80000000)
    return sq.record_flags(payload, model), wide


def _script_edits(world, stem, fresh):
    payload = world.payload
    tables = (CHANGES, REPLACED_CONDITIONS, REPLACED_ON_IMPORT, APPENDED, RESTORED, AT_START)
    if not any(stem in table for table in tables) or _finished(payload):
        return [], []
    ts = q.triggers(world, remaining=True)
    wide = sq._wide_operations(payload, ts)
    edits, applied, appended = [], [], {}          # appended: trigger name -> new actions

    for name, group, operation, key, old, new in CHANGES.get(stem, ()):
        trigger = _one(ts, name)
        if trigger is None:
            continue
        done = [op for op in getattr(trigger, group) if op.name == operation and _holds(op, new)]
        wrong = [op for op in getattr(trigger, group)
                 if op.name == operation and key in op.table.fields and op.table.fields[key].raw == old and not _holds(op, new)]
        if len(done) + len(wrong) != 1:
            raise ValueError('Shipped operation required: %s / %s' % (name, operation))
        if wrong:
            edits.append((wrong[0].start, wrong[0].table.end, _changed_operation(payload, wrong[0], new)))
            applied.append('changed %s: %s' % (name, operation))

    imported = REPLACED_ON_IMPORT.get(stem, ()) if fresh else ()
    for name, operation, key, raw, replacement in REPLACED_CONDITIONS.get(stem, ()) + imported:
        trigger = _one(ts, name)
        if trigger is None:
            continue
        old = [op for op in trigger.conditions if op.name == operation and op.table.fields[key].raw == raw]
        done = [op for op in trigger.conditions if op.name == replacement[0] and _holds(op, replacement[1])]
        if len(old) + len(done) != 1:
            raise ValueError('Shipped condition required: %s / %s' % (name, operation))
        if old:
            edits.append((old[0].start, old[0].table.end, _operation(*replacement, wide)))
            applied.append('replaced %s: %s' % (name, operation))

    for name, action in APPENDED.get(stem, ()):
        trigger = _one(ts, name)
        if (trigger is not None and not _fired(payload, trigger)
                and not any(op.name == action[0] and _holds(op, action[1]) for op in trigger.actions)):
            appended.setdefault(name, []).append(action)

    restored, added = RESTORED.get(stem), b''
    present = {t.name for t in ts}
    if restored and fresh and not any(name.startswith(OBJECTIVE_PREFIX) for name in present):
        trigger = _one(ts, restored['trigger'])
        if trigger is not None and not _fired(payload, trigger):
            actions = appended.setdefault(trigger.name, [])
            for objective, _ in restored['objectives']:
                actions.append(('Add Objective', (('Add Objective', 9, _text(objective)), ('with popup box', 1, b'\x01'), END)))
            actions.append(_set_variable(BRIEFED, 'True'))
            flags, names_wide = _one_shot(payload, ts)
            for objective, rescued in restored['objectives']:
                conditions = (_is_variable(BRIEFED, 'True'), _is_variable(rescued, 'True'))
                complete = ('Complete Objective', (('Complete Objective', 9, _text(objective)), END))
                # the native record stores the actions before the conditions
                added += (f.coop.audit.TRIGGER + f.string(OBJECTIVE_PREFIX + objective, wide=names_wide) + flags
                          + struct.pack('<I', 1) + _operation(*complete, wide)
                          + struct.pack('<I', len(conditions)) + b''.join(_operation(*c, wide) for c in conditions))
                applied.append('objective ' + objective)

    start = AT_START.get(stem, ()) if fresh and not any(name.startswith(OBJECTIVE_PREFIX) for name in present) else ()
    for objective in start:
        # The opening trigger is already spent when the co-op copy is made: a one-shot of its own adds it on the first tick.
        flags, names_wide = _one_shot(payload, ts)
        add = ('Add Objective', (('Add Objective', 9, _text(objective)), ('with popup box', 1, b'\x01'), END))
        added += (f.coop.audit.TRIGGER + f.string(OBJECTIVE_PREFIX + objective, wide=names_wide) + flags
                  + struct.pack('<I', 1) + _operation(*add, wide) + struct.pack('<I', 1) + _operation('Always', (END,), wide))
        applied.append('objective ' + objective)

    for name, actions in appended.items():
        trigger = _one(ts, name)
        end = trigger.actions[-1].table.end
        edits.append((end, end, b''.join(_operation(*action, wide) for action in actions)))
        edits.append((trigger.action_count_at, trigger.action_count_at + 4, struct.pack('<I', len(trigger.actions) + len(actions))))
        applied.append('appended %s: %d' % (trigger.name, len(actions)))

    if added:
        manager = payload.index(f.MANAGER) + len(f.MANAGER)
        count = len(start) + (len(restored['objectives']) if restored else 0)
        edits.append((manager, manager + 4, struct.pack('<I', len(ts) + count)))
        edits.append((ts[-1].end, ts[-1].end, added))
    return edits, applied


def _variable_edits(payload, stem):
    wanted = SEEDED.get(stem)
    if not wanted or _finished(payload):
        return [], []
    names = set(sq.variable_table(payload)[0])
    missing = {name: value for name, value in wanted.items() if name not in names}
    return (sq.seed_variables(payload, missing) if missing else []), ['variable ' + name for name in missing]


def _speech_edits(world, stem):
    names = SPEECH_NAMES.get(stem)
    if not names:
        return [], []
    edits, applied = [], []
    for slot in native.entity_file(world).slots.values():
        table = slot.table
        if table is None or 'Random Speech' not in table.fields:
            continue
        old = next((name for name in names if table.fields['Random Speech'].raw == _text(name)), None)
        if old is None:
            continue
        if f.coop.spawn._serialize(table.properties()) != world.payload[table.offset:table.end]:
            raise ValueError('Entity table does not round-trip: ' + old)
        properties = [(key, kind, _text(names[old]) if key == 'Random Speech' else raw) for key, kind, raw in table.properties()]
        edits.append((table.offset, table.end, f.coop.spawn._serialize(properties)))
        applied.append('random speech %s -> %s' % (old, names[old]))
    return edits, applied


def _entity_edits(world, stem):
    rules = ENTITY_TAGS.get(stem, ())
    if not rules:
        return [], []
    entities = native.entity_file(world)
    edits, applied = [], []
    for old, template, new in rules:
        for slot in entities.slots.values():
            table = slot.table
            if (table is None or 'Tag Name' not in table.fields or 'EntPath' not in table.fields
                    or table.fields['Tag Name'].raw != _text(old)):
                continue
            if not table.fields['EntPath'].string().lower().endswith('/' + template.lower()):
                raise ValueError('Shipped entity template required for tag ' + old)
            if f.coop.spawn._serialize(table.properties()) != world.payload[table.offset:table.end]:
                raise ValueError('Entity table does not round-trip: ' + old)
            properties = [(key, kind, _text(new) if key == 'Tag Name' else raw) for key, kind, raw in table.properties()]
            edits.append((table.offset, table.end, f.coop.spawn._serialize(properties)))
            applied.append('entity tag %s -> %s' % (old, new))
    return edits, applied


def _speech_line_edits(world, stem):
    drops = dict(SPEECH_LINES.get(stem, ()))
    swaps = dict(SPEECH_SWAPS.get(stem, ()))
    if not drops and not swaps:
        return [], []
    if set(drops) & set(swaps):
        raise ValueError('A speech node is either emptied or swapped')
    payload = world.payload
    if payload.count(f.SPEECH_LIST) != 1:
        raise ValueError('One native speech list required')
    at = payload.index(f.SPEECH_LIST) + len(f.SPEECH_LIST)
    count = struct.unpack_from('<I', payload, at)[0]
    reader = f.m.Reader(payload, at + 4)
    wanted = set(drops) | set(swaps)
    edits, applied, seen = [], [], set()

    def rewrite(span, old, new, label):
        start, end = span
        wide = bool(struct.unpack_from('<I', payload, start)[0] & 0x80000000)     # a saved World may store its strings wide
        if payload[start:end] != f.string(old, wide=wide):
            raise ValueError('Shipped speech line required: ' + label)
        edits.append((start, end, f.string(new, wide=wide)))

    for _ in range(count):
        if reader.take(len(f.SPEECH_NODE)) != f.SPEECH_NODE:
            raise ValueError('Native speech node tag differs')
        reader.take(1)
        strings = []
        for _ in range(14):
            begin = reader.offset
            value = f.text(reader)
            strings.append((begin, reader.offset, value))
        name = strings[0][2]
        if name not in wanted:
            continue
        if name in seen:
            raise ValueError('Unique speech node required: ' + name)
        seen.add(name)
        for slot, key, event in drops.get(name, ()):
            (k_from, k_to, k_value), (e_from, e_to, e_value) = strings[1 + 2 * slot], strings[2 + 2 * slot]
            if (k_value, e_value) == ('None', ''):
                continue                                      # already an unused slot
            if (k_value, e_value) != (key, event):
                raise ValueError('Shipped speech line required: %s[%d]' % (name, slot))
            rewrite((k_from, k_to), key, 'None', '%s[%d]' % (name, slot))
            rewrite((e_from, e_to), event, '', '%s[%d]' % (name, slot))
            applied.append('speech line %s[%d] unused' % (name, slot))
        for slot, key, belongs in swaps.get(name, ()):
            k_from, k_to, k_value = strings[1 + 2 * slot]
            if k_value == belongs:
                continue                                      # already corrected
            if k_value != key:
                raise ValueError('Shipped speech line required: %s[%d]' % (name, slot))
            rewrite((k_from, k_to), key, belongs, '%s[%d]' % (name, slot))
            applied.append('speech line %s[%d] %s' % (name, slot, belongs))
    if seen != wanted:
        raise ValueError('Shipped speech nodes required: ' + ', '.join(sorted(wanted - seen)))
    return edits, applied


def _waypoints(world, tag):
    """{slot index: table} of the waypoints of a route."""
    entities = native.entity_file(world)
    return {slot.index: slot.table for slot in entities.slots.values()
            if slot.table is not None and entities.classes[slot.kind] == 'WayPoint'
            and 'Tag Name' in slot.table.fields and slot.table.fields['Tag Name'].raw == _text(tag)}


def _route_edits(world, stem):
    payload, edits, applied = world.payload, [], []

    def rewrite(table, properties, label):
        if f.coop.spawn._serialize(table.properties()) != payload[table.offset:table.end]:
            raise ValueError('Entity table does not round-trip: ' + label)
        edits.append((table.offset, table.end, f.coop.spawn._serialize(properties)))
        applied.append(label)

    def renumbered(table, index, following):
        """The waypoint's properties with its index set (inserted in front of the successor list, as shipped siblings store it)."""
        properties = [(name, kind, _text(following) if name == WAYPOINT_NEXT else raw) for name, kind, raw in table.properties()]
        names = [name for name, _, _ in properties]
        if WAYPOINT_INDEX in names:
            properties[names.index(WAYPOINT_INDEX)] = (WAYPOINT_INDEX, 3, struct.pack('<i', index))
        else:
            at = names.index(WAYPOINT_NEXT)
            if at < 1 or names[at - 1] != 'Vehicle':
                raise ValueError('Shipped waypoint layout required')
            properties.insert(at, (WAYPOINT_INDEX, 3, struct.pack('<i', index)))
        return properties

    def index_of(table):
        field = table.fields.get(WAYPOINT_INDEX)
        return 0 if field is None else struct.unpack('<i', field.raw)[0]

    def following(table):
        field = table.fields.get(WAYPOINT_NEXT)
        return None if field is None else field.string()

    for tag, kind, count in ROUTES.get(stem, ()):
        points = _waypoints(world, tag)
        if len(points) != count:
            raise ValueError('Shipped route required: ' + tag)
        slots = sorted(points)
        if kind == 'loop':
            shipped = [(index_of(points[i]), following(points[i])) for i in slots]
            if shipped == [(0, '1'), (0, '1')]:
                rewrite(points[slots[1]], renumbered(points[slots[1]], 1, '0'), 'route %s point 1' % tag)
            elif shipped != [(0, '1'), (1, '0')]:
                raise ValueError('Shipped route required: ' + tag)
        else:
            shipped = sorted((index_of(points[i]), following(points[i]), i) for i in slots)
            ends = [row for row in shipped if row[0] == 13 and row[1] == '-1']
            if [row[0] for row in shipped] == list(range(15)) and shipped[14][1] == '-1':
                continue                                      # already corrected
            if len(ends) != 1 or [row[0] for row in shipped] != [0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 13]:
                raise ValueError('Shipped route required: ' + tag)
            rewrite(points[ends[0][2]], renumbered(points[ends[0][2]], 14, '-1'), 'route %s end point 14' % tag)
    return edits, applied


def _retarget_edits(world, stem, fresh=True):
    rules = RETARGETS.get(stem)
    if not rules:
        return [], []
    payload, entities, edits, applied = world.payload, native.entity_file(world), [], []
    for shipped, route, points in rules:
        if len(_waypoints(world, route)) != points:
            raise ValueError('Shipped route required: ' + route)
        walkers = [slot.table for slot in entities.slots.values()
                   if slot.table is not None and entities.classes[slot.kind] == 'Controller' and MOVE_TARGET in slot.table.fields]
        wrong = [t for t in walkers if t.fields[MOVE_TARGET].string() == shipped]
        right = [t for t in walkers if t.fields[MOVE_TARGET].string() == route]
        if (len(wrong), len(right)) == (0, 1):
            continue                                          # already corrected
        if not fresh and not wrong and not right:
            continue                                          # a saved World whose walker is gone: a Load is never refused for it
        if (len(wrong), len(right)) != (1, 0):
            raise ValueError('Shipped patrol controller required: ' + shipped)
        table = wrong[0]
        if f.coop.spawn._serialize(table.properties()) != payload[table.offset:table.end]:
            raise ValueError('Entity table does not round-trip: ' + shipped)
        properties = [(key, kind, _text(route) if key == MOVE_TARGET else raw) for key, kind, raw in table.properties()]
        edits.append((table.offset, table.end, f.coop.spawn._serialize(properties)))
        applied.append('patrol %s -> %s' % (shipped, route))
    return edits, applied


def apply_payload(world, stem, *, fresh):
    """``(payload, applied)`` for one parsed saved World of mission or Bunker ``stem``."""
    if type(fresh) is not bool:
        raise ValueError('Explicit original-import / canonical-reload mode required')
    payload = world.payload
    edits, applied = [], []
    for found in (_script_edits(world, stem, fresh), _variable_edits(payload, stem), _entity_edits(world, stem),
                  _speech_edits(world, stem), _speech_line_edits(world, stem), _route_edits(world, stem),
                  _retarget_edits(world, stem, fresh)):
        edits += found[0]
        applied += found[1]
    return (f.replace(payload, edits) if edits else payload), applied


def apply_saved(save, stem, *, fresh):
    """``(saved World member, report)``; a World with nothing to correct is returned unchanged."""
    if stem not in STEMS:
        return save, dict(applied=[])
    world = native.saved_world(save)
    payload, applied = apply_payload(world, stem, fresh=fresh)
    if payload == world.payload:
        return save, dict(applied=[])
    out = q.repack(save, world, payload)
    if apply_payload(native.saved_world(out), stem, fresh=False)[0] != payload:
        raise ValueError('Corrected World is not stable')
    return out, dict(applied=applied, source_sha256=f.m.sha256(save), saved_sha256=f.m.sha256(out))
