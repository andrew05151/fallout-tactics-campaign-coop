"""M16-M20 preparation (stream C): the two original conditions that read the single-player main character, answered for the co-op Warrior.

Both are decided by the launcher's party adapter once the World's Warrior selector is known (``campaign_warrior.condition_selector``: the
``COOP_Warrior`` tag or the ``FOTCoopWarrior:<id>`` form), exactly as the shared Warrior-defeat rule is (``mission_campaign_failure``).  Both are
plain functions over a parsed saved or original World returning finite edits (``mission_freeport_continuation.replace``), and both are idempotent:
the replaced condition is gone from a corrected World, so a second application finds nothing.

``Main Actor Alive`` (``mission24`` [4], the 45,950 XP "everybody alive" bonus).  The stock condition (``0x695460``) finds the main character as controller 1,
unit 0, only while the World's multiplayer flag is clear; in a co-op World the lookup yields the null entity and the condition is false on both games, so
the bonus never fires.  The condition is REMOVED (native finding, see ``main_actor_edits``): the replacement by the Warrior's life with ``> 0`` was never true
for a living unit, ``Team BOS Deaths == 0`` and the Warrior-loss defeat already say the same.

Reputation quantity (``mission26`` [35] "good player", more than 0, and [36] "bad player", the stock default "less than 1"; they choose the film ``end_A`` or
``end_B``).  ``Quantity - Player(Player 1, type Reputation/smallGuns)`` sums controller 1's units only (``Player::getQuantity``, ``0x4e0e20``).  The co-op
build keeps the campaign reputation on the **protagonist** (``campaign_coop_reputation``: ``Add Reputation`` and the kill penalty write the Warrior's own field
``unit+0xfed``, whoever owns the Warrior), so with a Guest-owned Warrior the sum would be zero and the bad film would always be chosen.  The condition becomes
``Quantity - Team(Bos, <same has>, <same type>)``: ``Team::getQuantity`` (``0x4ddf10``) adds ``Player::getQuantity`` of every controller of the team, which in this
mission is the two humans.  Every other soldier carries no reputation, so the answer is the original's for a Host-owned Warrior and right for a Guest-owned one.
(An earlier form, ``Quantity - Unit(<Warrior selector>)``, could never be true: ``campaign_warrior_condition`` answers that selector only for "Alive equals 0" and
returns false for every other question.  Found natively; the same cause as the ``Main Actor Alive`` finding.)

The five endings (conversation, film, Win Screen) and the Brain Extractor keep their original script.  The film waits for the conversation's close protocol in
the game (``campaign_finale_gate``).  The extractor kills whoever used it last (``0x68ab50``), and the original ``alive`` test (``0x56df50``), which the shared
Warrior-loss rule asks too, calls exactly that user alive: the Warrior's sacrifice is no defeat, any other death of the Warrior is.
"""
import struct

from tools import mission_freeport_continuation as f
from tools import mission_campaign_failure as failure
from tools import mission_freeport_quests as q

END = ('esbin', 11, bytes(4))
ALIVE = f.coop.spawn._string('Alive') + f.coop.spawn._string('awareness')
MORE_THAN_ZERO = b'\x01' + bytes(4)
MAIN_ACTOR_TRIGGERS = ('EVENT - nuke detonated, all BOS alive - EXP',)
REPUTATION_TRIGGERS = ('VICTORY - Player Gives Brain - Good Player', 'VICTORY - Player Gives Brain - Bad Player')
REPUTATION = f.coop.spawn._string('Reputation') + f.coop.spawn._string('smallGuns')
TEAM = 'Bos'                                     # the humans' team in ``mission26`` (controllers 1 and 38, nobody else)


def _condition(name, properties, wide):
    return f.string(name, wide=wide) + f.coop.spawn._serialize(list(properties))


def _wide(payload, operation):
    return bool(struct.unpack_from('<I', payload, operation.start)[0] & 0x80000000)


def main_actor_edits(world, selector=None):
    """Edits that REMOVE every ``Main Actor Alive`` condition (``selector`` is accepted for the shared adapter's signature and unused).

    Found natively (M19 stream, ``M19_CHEYENNE_MOUNTAIN.md`` section 4a): the unit-level quantity of a LIVING Warrior answers neither ``> 0`` nor ``== 1``
    (only ``== 0``), so a replacement ``Quantity - Unit(Warrior, has >0, Alive)`` never fires and the bonus is never paid; with the condition removed the
    bonus pays every soldier once.  The Warrior's death is already covered twice: ``Team BOS Deaths == 0`` in the same trigger and the shared
    ``COOP - Warrior lost`` defeat.  A trigger that would be left without any condition keeps its first one (not the case for the shipped map).
    """
    edits = []
    for trigger in q.triggers(world, remaining=True):
        kept = [op for op in trigger.conditions if op.name != 'Main Actor Alive']
        if len(kept) == len(trigger.conditions):
            continue
        if not kept:
            raise ValueError('A trigger with only Main Actor Alive cannot be corrected: ' + trigger.name)
        edits.append((trigger.conditions[0].start, trigger.conditions[-1].table.end, b''.join(world.payload[op.start:op.table.end] for op in kept)))
        edits.append((trigger.condition_count_at, trigger.condition_count_at + 4, struct.pack('<I', len(kept))))
    return edits


def reputation_edits(world, selector=None):
    """Edits asking the Reputation ``Quantity - Player`` of Calculator endings [35]/[36] of the whole team (``has`` and ``type`` kept as stored;
    ``selector`` is accepted for the shared adapter's signature and unused)."""
    edits = []
    for trigger in q.triggers(world, remaining=True):
        if trigger.name not in REPUTATION_TRIGGERS:
            continue
        for operation in trigger.conditions:
            fields = operation.table.fields
            if operation.name == 'Quantity - Player' and 'type' in fields and fields['type'].raw == REPUTATION:
                if fields['Player'].raw != b'\x01\x01':
                    raise ValueError('Shipped reputation condition required: ' + trigger.name)
                properties = [('Team', 9, f.coop.spawn._string(TEAM))]
                properties += [(key, field.kind, field.raw) for key, field in fields.items() if key == 'has']
                properties += [('type', 20, REPUTATION), END]
                edits.append((operation.start, operation.table.end, _condition('Quantity - Team', properties, _wide(world.payload, operation))))
    return edits


def extras_mission24(world, selector):
    """Cheyenne Mountain: ``Main Actor Alive`` (needs the bound Warrior; none before it)."""
    return main_actor_edits(world, selector) if selector is not None else []


def extras_mission26(world, selector):
    """The Calculator: the reputation of the whole team."""
    return reputation_edits(world)


def register():
    """Make the shared failure adapter apply this stream's story edits (called by the story registration; idempotent)."""
    failure.register_extra('mission24', extras_mission24)
    failure.register_extra('mission26', extras_mission26)
