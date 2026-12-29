"""Alpha 3.2: keep the original Mission 1 story semantics now that the Guest owns Stitch (and Farsight).

The original single-player script owns all three soldiers as Player 1.  The shipped co-op map already mirrors the owner-qualified XP awards, the exit-grid conditions and the casualty events for
Player 38.  One owner-qualified story trigger had no mirror: ``CVAR_M01_INITIATES_DEAD`` sets the CAMPAIGN variable TRUE when ``Quantity - Player: Player 1 has Deaths smallGuns`` (the dead
initiates), so a dead Stitch no longer set it once he moved to Player 38.  This module adds ONE trigger, a byte-for-byte clone of that trigger with the Player selector 38 (the same pattern the map
uses for ``COOP - Guest takes Casualties``): the campaign variable now means "an initiate died" whichever human owns the initiate.  Setting the variable TRUE twice is idempotent.

**The mixed greeting** (review N2).  The greeting asks two things of Player 1: that the leader sees one of its soldiers and that one of
its soldiers is in ``Leader_Domain``.  In the original single squad two different soldiers may satisfy them, so with two humans each mix
needs its own record: sight of the Guest with the Host inside the domain, and sight of the Host with the Guest inside it
(``[split 1]``, ``[split 2]``), under the same one-shot variable.

**The raider leader's two speeches** (``Can See`` raider player 36 -> Player 1) and **the Elder's death camera** (``Center View``, Player 1) were Player-1-only too, so a Guest-only approach got no speech.  ``apply``:

* adds a Guest mirror of each speech trigger (the same operations with the Player selector 38) and one mission variable per speech event, initialised ``F`` in ``MISSION - Variables``: both the original and its mirror require it ``F`` and
  set it ``T`` as their FIRST action, so whichever human is perceived first the leader speaks once.  A single trigger with the engine's "enemies of player 36" selector was rejected: the Tribals are the raiders' enemies too and would trigger
  the leader's greeting;
* centres the Guest's view on the fallen Elder as well (the original failure sequence showed it to the only player): a non-blocking copy placed before the original blocking action, whose timing is unchanged.

**The protagonist's death** (consistency audit of build32).  In the original game the death of the main character ends the game (an engine rule that multiplayer Worlds skip), and
the co-op Freeport, Rock Falls and encounter Worlds restore it with ``COOP - Warrior lost`` (``mission_campaign_failure``).  Mission 1 only had ``COOP - Both original soldiers dead``
(Player 1 AND Player 38 without a living soldier), so a dead protagonist did not end the mission; a campaign that then finished Mission 1 could never leave the Bunker, because every later
admission requires one living Warrior (``campaign_warrior.bind_role``).  In a New Campaign map Player 1 owns the protagonist and nobody else (Stitch is handed back only by the completion
handoff), so ``add_protagonist_defeat`` narrows that one trigger to its own first condition, ``Quantity - Player: Player 1 has no Alive``, and names it ``COOP - Protagonist dead``: the same
predicate, the same single ``MP - Team Victory`` action, one trigger (a total wipe still fires exactly once).  The Guest losing both soldiers while the protagonist lives no longer ends the
mission, as in the later missions.  The shipped Unified map (Host owns Mick and Stitch) is not a New Campaign map and is unchanged.

Maps are generated at installation; a Mission 1 save made by an earlier build keeps the triggers it was saved with.
"""
import struct

from tools import mission_two_player as two

TRIGGER = 'CVAR_M01_INITIATES_DEAD'
MIRROR = 'COOP - Guest initiates dead'
VARIABLES = 'MISSION - Variables'
SPEECHES = (('SPEECH - Raider Leader Perceives Player', 'COOP - Guest perceived by Raider Leader', 'M01_COOP_Leader_Greeted'),
            ('SPEECH - Raider Leader Dying', 'COOP - Guest sees Raider Leader dying', 'M01_COOP_Leader_Dying'))
GREETING = SPEECHES[0]
# the greeting's other two combinations: (record name, the one condition that asks the Guest; the other keeps asking the Host)
MIXES = ((GREETING[1] + ' [split 1]', 'Can See'), (GREETING[1] + ' [split 2]', 'Quantity - Player'))
FAILURE = 'MISSION_FAILED - Elder dead'
GUEST = 38
SHARED_LOSS = 'COOP - Both original soldiers dead'
PROTAGONIST_LOSS = 'COOP - Protagonist dead'
PROTAGONIST_SLOT = 1307                     # the protagonist root of every New Campaign map (mission_preset_m1.ROOT_SLOT)


def _predicate(table):
    from tools import mission_squad_assignment as squad
    spawn = squad.campaign.spawn
    return (table.fields['Player'].kind == 17 and table.fields['Player'].raw == b'\x01\x01'
            and table.fields['has'].kind == 18 and table.fields['has'].raw == b'\x01' + bytes(4)
            and table.fields['type'].kind == 20 and table.fields['type'].raw == spawn._string('Deaths') + spawn._string('smallGuns'))


def add_guest_initiates_mirror(raw):
    from tools import mission_preservation as pres
    before = pres.parse(raw)
    triggers = two.audit.triggers(before)
    by_name = {t['name']: t for t in triggers}
    if MIRROR in by_name or TRIGGER not in by_name:
        raise ValueError('Exactly one original initiates-dead trigger and no mirror required')
    trigger = by_name[TRIGGER]
    if [op for op, _ in trigger['conditions']] != ['Quantity - Player'] or [op for op, _ in trigger['actions']] != ['Set Variable']:
        raise ValueError('Original initiates-dead trigger shape differs')
    op, table = trigger['conditions'][0]
    if not _predicate(table):
        raise ValueError('Exact native Player 1 Deaths smallGuns predicate required')
    action_op, action_table = trigger['actions'][0]
    if action_table.fields['Variable'].string() != TRIGGER or action_table.fields['Value'].string() != 'TRUE':
        raise ValueError('Original initiates-dead action differs')
    extra = two.trigger_bytes(MIRROR, trigger['flags'], [two.operation(before.payload, action_op, action_table)],
                              [two.guest_operation(before.payload, op, table, 'Player')])
    marker = b'<TriggerManager>\x001\0'
    manager = before.payload.index(marker) + len(marker)
    end = triggers[-1]['end']
    count = struct.unpack_from('<I', before.payload, manager)[0]
    if count != len(triggers) or manager + 4 > triggers[0]['start']:
        raise ValueError('Original trigger manager count differs')
    payload = bytearray(before.payload[:end] + extra + before.payload[end:])
    struct.pack_into('<I', payload, manager, count + 1)
    result = before.header[:-8] + struct.pack('<II', len(payload), len(payload)) + two.team.mode._stored_zlib(bytes(payload))
    after = pres.parse(result)
    revised = two.audit.triggers(after)
    if len(revised) != count + 1 or revised[-1]['name'] != MIRROR:
        raise ValueError('Initiates-dead mirror roundtrip differs')
    for old, new in zip(triggers, revised):
        if before.payload[old['start']:old['end']] != after.payload[new['start']:new['end']]:
            raise ValueError('Existing trigger changed')
    restored = bytearray(after.payload[:end] + after.payload[end + len(extra):])
    struct.pack_into('<I', restored, manager, count)
    if bytes(restored) != before.payload:
        raise ValueError('Non-trigger mission payload changed')
    return result


def _operation(name, fields):
    from tools import mission_squad_assignment as squad
    spawn = squad.campaign.spawn
    return spawn._string(name) + spawn._serialize([(key, kind, raw) for key, kind, raw in fields])


def _text(value):
    return struct.pack('<I', len(value)) + value.encode('ascii')


def _set_variable(name, value):
    return _operation('Set Variable', (('Variable', 4, _text(name)), ('Value', 4, _text(value)), ('esbin', 11, bytes(4))))


def _is_variable(name, value):
    return _operation('Variable', (('Variable', 4, _text(name)), ('is Value', 4, _text(value)), ('esbin', 11, bytes(4))))


def add_guest_presentation(raw):
    """The Guest's raider-leader speech eligibility (one firing per speech event) and the Guest's view of the Elder's death."""
    from tools import mission_preservation as pres
    before = pres.parse(raw)
    payload = before.payload
    triggers = two.audit.triggers(before)
    by_name = {t['name']: t for t in triggers}
    wanted = (VARIABLES, FAILURE, *(name for name, _, _ in SPEECHES))
    added = [mirror for _, mirror, _ in SPEECHES]
    added[1:1] = [name for name, _ in MIXES]
    if any(name not in by_name for name in wanted) or any(name in by_name for name in added):
        raise ValueError('The original speech, variable and failure triggers and no mirror required')

    def rebuilt(trigger, name=None, actions=None, conditions=None):
        return two.trigger_bytes(name or trigger['name'], trigger['flags'],
                                 [two.operation(payload, op, table) for op, table in trigger['actions']] if actions is None else actions,
                                 [two.operation(payload, op, table) for op, table in trigger['conditions']] if conditions is None else conditions)

    replaced, mirrors = {}, []
    for name, mirror, guard in SPEECHES:
        trigger = by_name[name]
        shape = [op for op, _ in trigger['conditions']]
        if shape[0] != 'Can See' or [op for op, _ in trigger['actions']] != ['Force Speech']:
            raise ValueError('Original raider leader speech trigger shape differs')
        actions = [_set_variable(guard, 'T')] + [two.operation(payload, op, table) for op, table in trigger['actions']]
        original, guest = [], []
        for op, table in trigger['conditions']:
            unchanged = two.operation(payload, op, table)
            original.append(unchanged)
            if op == 'Can See':
                guest.append(two.guest_operation(payload, op, table, 'Player2'))
            elif op == 'Quantity - Player':
                guest.append(two.guest_operation(payload, op, table, 'Player'))
            else:
                guest.append(unchanged)
        replaced[name] = rebuilt(trigger, actions=actions, conditions=original + [_is_variable(guard, 'F')])
        mirrors.append(rebuilt(trigger, name=mirror, actions=actions, conditions=guest + [_is_variable(guard, 'F')]))
        if name == GREETING[0]:
            if shape != ['Can See', 'Quantity - Player']:
                raise ValueError('Original raider leader greeting conditions differ')
            for mixed, asked in MIXES:
                conditions = [guest[n] if op == asked else original[n] for n, op in enumerate(shape)]
                mirrors.append(rebuilt(trigger, name=mixed, actions=actions, conditions=conditions + [_is_variable(guard, 'F')]))
    variables = by_name[VARIABLES]
    replaced[VARIABLES] = rebuilt(variables, actions=[two.operation(payload, op, table) for op, table in variables['actions']]
                                  + [_set_variable(guard, 'F') for _, _, guard in SPEECHES])
    failure = by_name[FAILURE]
    actions = []
    centred = 0
    for op, table in failure['actions']:
        if op == 'Center View':
            guest = bytearray(two.guest_operation(payload, op, table, 'Player'))
            blocking = table.fields['blocking']
            if blocking.kind != 1 or blocking.raw != b'\x01':
                raise ValueError('Original blocking Elder camera required')
            guest[blocking.offset - (table.offset - 4 - len(op))] = 0
            actions.append(bytes(guest))
            centred += 1
        actions.append(two.operation(payload, op, table))
    if centred != 1:
        raise ValueError('Exactly one original Elder camera action required')
    replaced[FAILURE] = rebuilt(failure, actions=actions)

    marker = b'<TriggerManager>\x001\0'
    manager = payload.index(marker) + len(marker)
    count = struct.unpack_from('<I', payload, manager)[0]
    if count != len(triggers) or manager + 4 > triggers[0]['start']:
        raise ValueError('Original trigger manager count differs')
    output, cursor = bytearray(), 0
    for trigger in triggers:
        if trigger['name'] in replaced:
            output += payload[cursor:trigger['start']] + replaced[trigger['name']]
            cursor = trigger['end']
    output += payload[cursor:triggers[-1]['end']] + b''.join(mirrors)
    output += payload[triggers[-1]['end']:]
    struct.pack_into('<I', output, manager, count + len(mirrors))
    result = before.header[:-8] + struct.pack('<II', len(output), len(output)) + two.team.mode._stored_zlib(bytes(output))
    after = pres.parse(result)
    revised = two.audit.triggers(after)
    if [t['name'] for t in revised] != [t['name'] for t in triggers] + added:
        raise ValueError('Guest presentation roundtrip differs')
    for old, new in zip(triggers, revised):
        if old['name'] not in replaced and payload[old['start']:old['end']] != after.payload[new['start']:new['end']]:
            raise ValueError('Existing trigger changed')
    if (after.payload[:manager] != payload[:manager] or after.payload[revised[-1]['end']:] != payload[triggers[-1]['end']:]):
        raise ValueError('Non-trigger mission payload changed')
    return result


def _no_living(table, owner):
    from tools import mission_squad_assignment as squad
    spawn = squad.campaign.spawn
    return (set(table.fields) == {'Player', 'has', 'type', 'esbin'}
            and table.fields['Player'].kind == 17 and table.fields['Player'].raw == bytes((1, owner))
            and table.fields['has'].kind == 18 and table.fields['has'].raw == b'\x02' + bytes(4)
            and table.fields['type'].kind == 20 and table.fields['type'].raw == spawn._string('Alive') + spawn._string('awareness'))


def add_protagonist_defeat(raw):
    """The protagonist's death ends Mission 1: the shared-loss trigger keeps only its Player 1 condition (Player 1 owns the protagonist alone in a New Campaign map)."""
    from tools import mission_original_squad as original
    from tools import mission_preservation as pres
    before = pres.parse(raw)
    payload = before.payload
    entities = original.entity_file(before)
    host_owned = sorted(node.index for node in entities.slots.values()
                        if node.table is not None and entities.classes[node.kind] == 'Actor' and 'Player Index' in node.table.fields
                        and node.table.fields['Player Index'].integer() == 1)
    if host_owned != [PROTAGONIST_SLOT]:
        raise ValueError('The Host must own the protagonist and no other soldier (a New Campaign map)')
    triggers = two.audit.triggers(before)
    by_name = {t['name']: t for t in triggers}
    if PROTAGONIST_LOSS in by_name or SHARED_LOSS not in by_name or len(by_name) != len(triggers):
        raise ValueError('Exactly one shared-loss trigger and no protagonist trigger required')
    trigger = by_name[SHARED_LOSS]
    if ([op for op, _ in trigger['conditions']] != ['Quantity - Player'] * 2 or [op for op, _ in trigger['actions']] != ['MP - Team Victory']
            or not _no_living(trigger['conditions'][0][1], 1) or not _no_living(trigger['conditions'][1][1], GUEST)):
        raise ValueError('Original shared-loss trigger shape differs')
    host_op, host_table = trigger['conditions'][0]
    replacement = two.trigger_bytes(PROTAGONIST_LOSS, trigger['flags'], [two.operation(payload, op, table) for op, table in trigger['actions']],
                                    [two.operation(payload, host_op, host_table)])
    output = payload[:trigger['start']] + replacement + payload[trigger['end']:]
    result = before.header[:-8] + struct.pack('<II', len(output), len(output)) + two.team.mode._stored_zlib(bytes(output))
    after = pres.parse(result)
    revised = two.audit.triggers(after)
    if [t['name'] for t in revised] != [PROTAGONIST_LOSS if t['name'] == SHARED_LOSS else t['name'] for t in triggers]:
        raise ValueError('Protagonist defeat roundtrip differs')
    for old, new in zip(triggers, revised):
        if old['name'] != SHARED_LOSS and payload[old['start']:old['end']] != after.payload[new['start']:new['end']]:
            raise ValueError('Existing trigger changed')
    new = next(t for t in revised if t['name'] == PROTAGONIST_LOSS)
    if (after.payload[:trigger['start']] != payload[:trigger['start']] or after.payload[new['end']:] != payload[trigger['end']:]
            or new['flags'] != trigger['flags'] or len(new['conditions']) != 1 or not _no_living(new['conditions'][0][1], 1)
            or [two.operation(after.payload, op, table) for op, table in new['actions']] != [two.operation(payload, op, table) for op, table in trigger['actions']]):
        raise ValueError('Only the shared-loss trigger may change')
    return result


def apply(raw):
    """Every co-op Mission 1 story change of a New Campaign map."""
    return add_protagonist_defeat(add_guest_presentation(add_guest_initiates_mirror(raw)))
