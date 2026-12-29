"""Offline inventory of the host-player-literal script operations of an original story mission.

For every trigger it records the operations that name Player 1 literally (selector type 17 with the two-byte form
``01 01``): experience awards, exit-grid conditions, casualty/quantity queries.  These are exactly the places a
second human (Guest, player 38) must be reflected so rewards are neither lost nor duplicated and so that "all
soldiers at the exit" / "all dead" semantics include the Guest's soldiers.  The inventory does not edit anything.
"""
import itertools
import json
import sys
from collections import Counter

from tools import mission_story_audit as audit
from tools import mission_freeport_continuation as f

m, coop = f.m, f.coop

AWARD_PREFIX = 'Add Experience'
EXIT_OPS = ('All Alive at Exit Grid',)


def _player_literals(table):
    """{field: raw bytes} for every Player selector (type 17) of one operation table."""
    return {k: v.raw.hex() for k, v in table.fields.items() if v.kind == 17}


def inventory(stem):
    raw, _ = audit.original_bytes(stem)
    parsed = m.parse(raw)
    rows = []
    for t in coop.audit.triggers(parsed):
        entry = dict(trigger=t['name'], awards=[], player_ops=[], exit_conditions=[], other=Counter())
        for kind, group in (('action', t['actions']), ('condition', t['conditions'])):
            for op, table in group:
                lits = _player_literals(table)
                if op.startswith(AWARD_PREFIX):
                    amount = None
                    for key, field in table.fields.items():
                        if field.kind == 3 and len(field.raw) == 4 and key == 'XP amount':
                            amount = field.integer()
                    entry['awards'].append(dict(amount=amount, selectors=lits, fields=sorted(table.fields)))
                elif op in EXIT_OPS:
                    entry['exit_conditions'].append(dict(selectors=lits, kind=kind))
                elif lits:
                    entry['player_ops'].append((kind, op, lits))
                else:
                    entry['other'][op] += 1
        entry['other'] = dict(entry['other'])
        if entry['awards'] or entry['exit_conditions'] or entry['player_ops']:
            rows.append(entry)
    return rows


def summary(stem):
    rows = inventory(stem)
    return dict(mission=stem, triggers_with_player_literals=len(rows),
                award_triggers=[(r['trigger'], [a['amount'] for a in r['awards']]) for r in rows if r['awards']],
                exit_grid_triggers=[r['trigger'] for r in rows if r['exit_conditions']],
                player_query_ops=Counter(op for r in rows for _, op, _ in r['player_ops']))


if __name__ == '__main__':
    for stem in sys.argv[1:] or audit.STORY:
        print(json.dumps(summary(stem), indent=1, default=dict))


# ---------------------------------------------------------------------------------------------------------------
# Guest reflection (reuses the Freeport/Rock Falls selector machinery; edits only the declared selectors)
# ---------------------------------------------------------------------------------------------------------------
from dataclasses import dataclass
import struct

from tools import mission_freeport_quests as q


@dataclass(frozen=True)
class Script:
    """Pinned player-literal script facts of one mission (from ``inventory``; any difference fails closed)."""
    awards: dict          # trigger name -> XP amount of its original Player 1 award
    exits: frozenset      # triggers whose ``All Alive at Exit Grid`` names Player 1
    quantities: frozenset  # triggers whose ``Quantity - Player`` (Player 1) is a shared-party query
    guest_copies: frozenset = frozenset()   # idempotent one-condition kill triggers that also get a Guest (38) twin
    guarded: tuple = ()     # ((trigger name, 'Variable'), ...): trigger (and its Guest twin) that is one-shot per party through `Variable`:
                            # it requires `Variable == False` and sets it True (an existing flip is kept, otherwise one is appended)
    party_presence: tuple = ()  # ((trigger name, host team name), ...); a trigger with several Player 1 zone queries is listed once per query: shared-team missions only, see ``PARTY_PRESENCE``
    handovers: tuple = ()  # ITEM_HANDOVERS rows of this mission
    adjacent: frozenset = frozenset()   # guarded triggers whose Guest twin is inserted right after the original (authored evaluation order)
    corrections: tuple = ()  # TAG_CORRECTIONS rows of this mission
    party_lost: frozenset = frozenset()  # "Player 1 has nobody alive" triggers that must also ask the same of the Guest
    party_counts: tuple = ()  # ((guarded trigger name, items), ...): further copies for each split of a counted item between players
    party_items: tuple = ()  # ((trigger name, host team name), ...): the one Player 1 item query asks the whole team, see ``PARTY_ITEMS``
    views: tuple = ()       # trigger names whose ``Center View`` (Player 1) action also centres the Guest's own view: see ``view_edits``


SCRIPTS = {
    'mission04': Script(
        awards={'OBJECTIVE 3 COMPLETE - Glasses given to Phillip - EXP': 450,
                'DEBRIEF - All BOS at exit grid - EXP': 2200},
        exits=frozenset({'DEBRIEF - All BOS at exit grid - EXP', 'CVAR_M04_COMPLETE', 'CVAR_M04_NPC_LIBRARIAN'}),
        # The two optional-speech `Quantity - Player` (Player 1) queries stay Host-literal: converting them to the
        # party-tag query needs `Tag Name = player` on the squad, and the native M4 start World has no tagged
        # actor (Rock Falls does). See PENDING_QUANTITIES.
        quantities=frozenset()),
    'mission05': Script(
        awards={
            'OBJECTIVE 1 COMPLETE - Victory Conditions (Get 3 Powercells) - EXIT GRIDS ON': 450,
            'Surpass Victory Conditions (4 Powercells)': 150,
            'Add Debrief Topic 1 - No Tribals Died': 150,
},
        exits=frozenset({
            'CVAR_M05_COMPLETE',
            'CVAR_M05_NPC_CHEVRON',
            'Complete Mission (BOS at Exit Grid)',
}),
        quantities=frozenset(),
        # Peoria: a Guest kill of the Tribal Elder must also turn the tribals hostile (Host-only `Quantity - Player Kills` otherwise).
        # Peoria's two kill rules each fire once for the party (Sol reviews of caebac1e and 53464a0c).  Both Host originals and both Guest twins
        # carry one shared flag per kill category: a `flag == False` condition and a `flag = True` action that is the FIRST action (claimed
        # before any action that may span updates).  The flags are seeded as saved variables with the value "False" on the original import
        # (an absent variable evaluates false for every comparison, so an unseeded flag would block both rules) and keep their saved values on
        # reload.  Each twin sits right beside its original, so the engine's record order stays Elder, Elder twin, ordinary, ordinary twin:
        # whoever gets the credit, kills that become true in the same pass write in the authored category order, and the original order between
        # the categories decides the value exactly as in single player (Elder after ordinary -10; ordinary after Elder -5).
        guest_copies=frozenset({'EVENT - BOS kill Tribal Elder', 'EVENT - BOS kill Tribals'}),
        adjacent=frozenset({'EVENT - BOS kill Tribal Elder', 'EVENT - BOS kill Tribals'}),
        guarded=(('EVENT - BOS kill Tribal Elder', 'COOP_Peoria_Elder_Kill_Counted'),
                 ('EVENT - BOS kill Tribals', 'COOP_Peoria_Ordinary_Kill_Counted'))),
    'mission06': Script(
        awards={
            'EVENT - Both bombs disarmed': 100,
            'OBJECTIVE - Siren Disabled': 800,
            'OBJECTIVE 1 COMPLETE - Hillary is rescued': 1000,
            'OBJECTIVE 2 COMPLETE - Evita is rescued': 1500,
            'OBJECTIVE - Generator is rescued': 400,
            'OBJECTIVE - Felix is rescued': 400,
            'OBJECTIVE - Gorgi is rescued': 250,
            'OBJECTIVE - Ghouls Rescued': 500,
            'QA CHEAT - Superhappy victory': 4600,
            'SPEECH - All whore captors are dead, whores are rescued, >2 alive': 200,
            'SPEECH - All whore captors are dead, whores are rescued, <3 alive': 100,
},
        exits=frozenset({
            'ALL AT EXIT GRIDS - Start debrief',
            'CVAR_M06_COMPLETE',
            'CVAR_M06_HOSTAGES_ALIVE',
            'CVAR_M06_NPC_ARLENE',
            'CVAR_M06_NPC_ELLIOT',
            'CVAR_M06_NPC_EVITA',
            'CVAR_M06_NPC_FELIX',
            'CVAR_M06_NPC_GORGI',
}),
        quantities=frozenset()),
    'mission07': Script(
        awards={
            'OBJECTIVE 2 COMPLETE - Mother is freed, Friends with BOS': 950,
            'OBJECTIVE 2 COMPLETE - Mother is killed and never BOS friend': 450,
            'OBJECTIVE 1 COMPLETE - Killed Leader ': 3800,
},
        exits=frozenset({
            'CVAR_M07_COMPLETE',
            'CVAR_M07_MATRIARCH_FREE',
            'END GAME - Mission Debrief - Matriarch Alive and Friendly',
            'END GAME - Mission Debrief - Matriarch Dead',
}),
        quantities=frozenset()),
    # Springfield (optional).  Its own squad-lost trigger may end the mission only when both squads are down.
    'mission08': Script(
        awards={
            'Bonus_XP_1': 1000,
            'Bonus_XP_2': 1000,
            'Bonus_XP_3': 1000,
            'Bonus_XP_4': 800,
            'Mission_Objective_01_Complete': 3000,
            'Mission_Objective_02_Complete': 1750,
},
        exits=frozenset({'CHECK- Mission complete'}),
        quantities=frozenset(),
        party_lost=frozenset({'Mission_Fail_A'})),
    'mission09': Script(
        awards={
            'Burke Disarmed': 950,
            'CHECK - BOS Reach Fang Squad': 2000,
            'CHECK - BOS have contacted Burke?': 4800,
            'OBJECTIVE 1 COMPLETE - BOS Get Into APC': 2000,
            'OBJECTIVE 2 COMPLETE - Mission_Success - Exit Grids On': 5000,
},
        exits=frozenset({
            'CVAR_M09_COMPLETE',
            'DISPLAY DEBRIEF - End_Mission',
}),
        quantities=frozenset()),
    'mission10': Script(
        awards={
            'OBJECTIVE 1 COMPLETE - Generator 1 destroyed - 2000 XP': 2000,
            'OBJECTIVE 2 COMPLETE - Generator 2 destroyed - 2000 XP': 2000,
            'OBJECTIVE 3 COMPLETE - Generator 3 destroyed - 2000 XP': 2000,
            'OBJECTIVE 4 COMPLETE - Generator 4 destroyed - 2000 XP': 2000,
            'OBJECTIVE 5 COMPLETE - All generators destroyed - 2000 XP': 2000,
            'EVENT - Thelma killed': 10000,
},
        exits=frozenset({
            'CVAR COMPLETE',
            'CVAR_COMPLETE_MUTANTLAB',
            'CVAR_M10_NPC_ERKAL',
            'SUCCESS - BOS alive at exit grids',
}),
        quantities=frozenset()),
}


# Campaign M10-M15 (original files 11, 12, 15, 16, 17, 19): preparation only; the rows are inert until a story is admitted.
def _story(awards, exits):
    return Script(awards=awards, exits=frozenset(exits), quantities=frozenset())


SCRIPTS.update({
    'mission11': _story(
        {'CHECK - First wave dwindles, launch second assault': 2800,
         'CHECK- Second wave dwindles, launch third assault': 3500,
         'COMMANDERS DEAD - Ghoul Losses Acceptable, Already Talked to Bishop': 5950,
         'COMMANDERS DEAD - Ghoul Losses Heavy, Already Talked to Bishop': 3000,
         'COMMANDERS DEAD - Ghoul Losses Acceptable, Never Approached Bishop': 5950,
         'COMMANDERS DEAD - Ghoul Losses Heavy, Never Talked to Bishop': 3000,
         'EVENT - Commander1 Down - XP': 2000, 'EVENT - Commander2 Down - XP': 2000,
         'OBJECTIVE 2 COMPLETE - Invasion repelled, + OBJECTIVE 4': 3500},
        ('CVAR_M11_COMPLETE', 'DEBRIEF AND END MISSION - Low Ghoul Losses', 'DEBRIEF AND END MISSSION - High ghoul losses')),
    'mission12': _story(
        {'OBJECTIVE 1 COMPLETE - Gamorin killed, pt 2 - EXP': 12000, 'EVENT - interrogator_speech occured - XP': 4000,
         "ADD DEBRIEF TOPIC 1: BOS at exit grid with 'Detonator' Briefcase - EXP": 2632,
         "ADD DEBRIEF TOPIC 2: BOS all at exit grid, with 'holodisk' - EXP": 1318},
        ('CHECK - BOS all at exit grids, Gammorin Eliminated', 'CVAR_M12_BRIEFCASE', 'CVAR_M12_COMPLETE',
         'CVAR_M12_JOURNALS', 'DEBRIEF - Compose and show debrief, END GAME')),
    'mission15': _story(
        {'Casey Joins Brotherhood (Heal Stephen) XP-7750': 7750,
         'Reavers Attack (Player gets 2 Robot parts) XP-16k': 16000,
         'OBJECTIVE 1 COMPLETE (SUCCESS) - Have All Robot Parts XP-16k': 16000},
        ('All Players on Exit Grid', 'CVAR_M15_COMPLETE', 'CVAR_M15_NPC_MAYOR')),
    'mission16': _story(
        {'OBJECTIVE 1 COMPLETE - Victory Conditions (Kill All Robots)': 49750},
        ('CVAR_M16_COMPLETE', 'Complete Mission (Exit Grid)')),
    'mission17': _story(
        {'Adele Saved': 10000, 'EVENT - Ma Baker Dead - XP': 3950, 'Guldo_Death': 5800,
         'EVENT - Have 3 suits of broken Power Armour + OBJECTIVE 2': 15000,
         'OBJECTIVE 2 COMPLETE - Player in Auditor Zone': 30000, 'SHOW DEBRIEF AND END GAME - Ma Alive': 5000},
        ('CVAR_M17_COMPLETE', 'GAIN REPUTATION - MA BAKER ALIVE', 'LOSE REPUTATION - MA BAKER DEAD',
         'SHOW DEBRIEF AND END GAME - Ma Alive', 'SHOW DEBRIEF AND END GAME - Ma Dead')),
    'mission19': _story(
        {'OBJECTIVE 1 COMPLETE - MissionComplete, EXIT GRIDS ON': 9950,
         'OBJECTIVE 2 COMPLETE - BOS has EMP weapon in inventory': 39800,
         'ElderA_ExitZone': 9950, 'ElderB_ExitZone': 9950, 'ElderC_ExitZone': 9950, 'ElderD_ExitZone': 9950},
        ('CVAR_M19_COMPLETE', 'CVAR_M19_EMP_GUN', 'Mission_Complete_Check')),
})


# Campaign M16-M20 and the Calculator (original files 21-26): the plain-data rows of ``tools/mission_m16_*.py`` ... ``mission_m20_*.py``
# (a leaf import: those files import nothing from here).  The tests compare each with ``derive_script`` of its original map.
from tools import mission_m1620_rows as _m1620
def _from_row(row):
    """A ``Script`` from a mission file's plain dict: ``awards``, ``exits`` and optionally any other ``Script`` field (set-valued
    fields may be given as tuples)."""
    row = dict(row)
    for field in ('exits', 'quantities', 'guest_copies', 'adjacent', 'party_lost'):
        if field in row:
            row[field] = frozenset(row[field])
    row.setdefault('quantities', frozenset())
    return Script(**row)


SCRIPTS.update({_stem: _from_row(_row) for _stem, _row in _m1620.scripts().items()})


def derive_script(stem):
    """The Host-literal awards/exits of an original mission (the pinned ``SCRIPTS`` must equal this)."""
    awards, exits = {}, set()
    for row in inventory(stem):
        for award in row['awards']:
            if set(award['selectors'].values()) == {'0101'}:
                awards[row['trigger']] = award['amount']
        if row['exit_conditions']:
            exits.add(row['trigger'])
    return Script(awards=awards, exits=frozenset(exits), quantities=frozenset())


# Guest twins of idempotent Host-only triggers (one condition; actions only set state; unique trigger name). Everything else that is
# Host-literal (speech, timers, team changes, movement priorities, XP) needs its own one-shot design and a played test.
_TWINS = {
    # M4 Glasses twin dropped (Sol): after the turn-in it could overwrite Phillip's click speech.
    'mission06': ('CHECK - When BOS enter Ghoul area, assault luanched 30 seconds later',
                  # self-guarded dialogue: each flips its own `Hillary_* == False` guard, so a twin is one-shot as well
                  'SPEECH - Hillary Gen Rescue', 'SPEECH - Hillary Evita Rescue', 'SPEECH - Hillary Felix Rescue',
                  'SPEECH - Hillary Gen Fail', 'SPEECH - Hillary Evita Fail (disabled)', 'SPEECH - Hillary Felix Fail'),
    'mission09': ('ZONE OF DEATH!!!',),      # kills units in the zone: the Guest's must die there too
    'mission10': ('EVENT - Ground Troop Ambush', 'EVENT - Second Road Block'),
    # Newton: while an Elder is in a squad, whoever meets another Elder gets the "busy" click line (idempotent, repeating)
    'mission19': tuple('Elder%s_%s' % (elder, state) for elder in 'ABCD' for state in ('Busy', 'NotBusy')),
}
import dataclasses as _dc
SCRIPTS['mission09'] = _dc.replace(SCRIPTS['mission09'], guarded=(('CHECK - BOS Reach Fang Squad', 'Reached_Fang'),))
for _stem, _names in _TWINS.items():
    SCRIPTS[_stem] = _dc.replace(SCRIPTS[_stem], guest_copies=SCRIPTS[_stem].guest_copies | frozenset(_names))


# Party presence (Astra review; shared-team missions M7/M9 only).  A non-idempotent, unguarded trigger whose ONLY Host-literal operation
# is a zone-presence query (`Quantity - Player` Player 1 ... at <zone>) cannot be twinned without firing its speech/hostility/waypoint
# actions twice when both players arrive.  With the Guest on the Host's team 1 the same single trigger can ask for the whole party
# instead: `Quantity - Team <host team> ... at <zone>`, the form the original authors used for the neighbouring prison and chamber
# entrances (Mardin ActivatePrison-North ... ).  Team 1 holds only the human controllers in these maps (verified on the originals:
# the only other team-1 controller is St. Louis' / Jefferson's actionless `test` AI), so a single-player run behaves exactly as before.
# (The M4 query is `Alive` + `Mystery Bandit Zone`, identical in form; the M4 Glasses ItemsTagged-at-zone query is NOT converted: no original
# `Quantity - Team` item-at-zone use exists to show the engine accepts it, and it gates the Host's own turn-in path.)
# Only the operation name and its first property change; `has`, `type` and `at` are carried byte for byte.
PARTY_PRESENCE = {
    'mission04': (('SPEECH - PCs near mystery bandit (location of key will be revealed)', 'BOS'),),
    'mission07': (('SPEECH - BOS enter Matriarch zone, Matriarch is alive', 'BOS (B)'),),
    'mission10': (('SPEECH - Thelma sees players', 'BOS'),),
    # Springfield: team 'Bos' holds only the human squad, so these four Host-only zone checks ask the whole party.
    'mission08': tuple((name, 'Bos') for name in ('Gang_leader_Activate', 'Mayor_Address_Crowd',
                                                  'Box_Factory_Roof_Front_Troops', 'Box_Factory_Roof_Rear_Troops')),
    # M10-M15 maps whose team 1 holds only the human controllers (Coldwater's BOS_Auditor is also team 1: twins there).
    # Osceola's two talk triggers each exist twice (one per zone) under the same name; every copy of a name is converted.
    'mission12': (('gammorin_talk', 'BOS'), ('smguards_barroom_talk', 'BOS')),
    'mission15': (("Enter Casey's House (First contact with Casey)", '(B) BOS'),),
    'mission19': (('ColaScurryAmbush', 'Bos'), ('ScurryAmbush', 'Bos')),
}
for _stem, _rows in PARTY_PRESENCE.items():
    SCRIPTS[_stem] = _dc.replace(SCRIPTS[_stem], party_presence=_rows)

# Party items (preparation, Track B): a Player 1 ``Quantity - Player ... ItemsTagged`` with no zone that only asks whether the party carries
# an item out.  The original authors ask the same of a whole team where they mean the party (Junction City: ``Quantity - Team ... ItemsTagged``
# for the robot parts; native evidence that two players' inventories add up).  Osceola's team 1 holds only the human controllers.  Only the
# operation name and its first property change; ``has`` and ``type`` are carried byte for byte.
PARTY_ITEMS = {
    'mission12': (('CVAR_M12_BRIEFCASE', 'BOS'), ('CVAR_M12_JOURNALS', 'BOS')),
}
for _stem, _rows in PARTY_ITEMS.items():
    SCRIPTS[_stem] = _dc.replace(SCRIPTS[_stem], party_items=_rows)


# Party approach (Sol review of cf334f67; Quincy, Mardin, St. Louis; Macomb added 2026-12-01): scripted events that only a Host sighting or presence could
# start, so a Guest arriving first got no countdown, execution order, captor team change, boss attack or rescue greeting.  Each Host
# trigger and its copies share one flag (the Peoria / Fang guard), so the event happens once for the party.  The Guest twin asks every
# Player 1 condition of the Guest (38) and directs a scripted attack at the Guest who approached; the Host original is unchanged
# apart from the flag.  Where two conditions ask about the party (sighting and presence), ``split_twins`` adds the mixed cases.  M9 `SM_Base_Breach` is left alone: its conditions include `Never()`.  A mid-mission save made before
# these rows existed keeps its Host-only records (see ``_saved_script``).
PARTY_APPROACH = {
    # Macomb: the Guest alone can start the bandit's first timer (shared team query), but both later steps asked for sight of
    # the Host (integrated review 2026-12-01, finding 4).  Each gets one flag and a Guest copy, so either squad advances it once.
    'mission04': (('SPEECH - BanditTimer1 Done', 'COOP_Macomb_Bandit_Location'),
                  ('SPEECH - BanditTimer2 Done', 'COOP_Macomb_Bandit_Hostile'),
                  # the Glasses (final fidelity, FB3): trigger 12 clears Phillip's click line when a player has them in the library zone;
                  # one flag clears it once for the party, and either player then trades the Glasses over in the original barter
                  ('SPEECH - Glasses Brought To Library Zone', 'COOP_Macomb_Glasses_Seen')),
    'mission06': (('EVENT - Players spotted near Gen by Commander', 'COOP_Quincy_Commander_Seen'),
                  ('EVENT - Players spotted near Gen', 'COOP_Quincy_Generator_Seen'),
                  ("EVENT - Players spotted near Hillary's Guards", 'COOP_Quincy_Hillary_Guards_Seen'),
                  ('EVENT - Players spotted near Gorgi', 'COOP_Quincy_Gorgi_Seen'),
                  ('SPEECH - Evita sees players before rescue, gives advice on how to save her.', 'COOP_Quincy_Evita_Advice'),
                  ('SPEECH - Hillary All Rescue', 'COOP_Quincy_All_Rescued_Speech'),
                  ('SPEECH - Duff spots player', 'COOP_Quincy_Duff_Seen'),
                  ('EVENT - Whore Captors spot BOS', 'COOP_Quincy_Captors_Seen')),
    'mission07': (('SPEECH - Beast Lord Master sees Matriarch', 'COOP_Mardin_Master_Matriarch'),
                  ('SPEECH - Beast Lord Master sees BOS - Matriach dead', 'COOP_Mardin_Master_Seen_Dead'),
                  ('SPEECH - Beast Lord Master sees BOS - Matriach alive but not visible', 'COOP_Mardin_Master_Seen_Alive')),
    'mission09': (('Solo_Rescue', 'COOP_StLouis_Solo_Met'),),
}
for _stem, _rows in PARTY_APPROACH.items():
    SCRIPTS[_stem] = _dc.replace(SCRIPTS[_stem], guarded=SCRIPTS[_stem].guarded + _rows)


# M10-M15: sightings, arrivals and item checks that name Player 1, each once for the party (same mechanism as PARTY_APPROACH; a
# separate table because no earlier build has ever saved these missions, so a reload is held to the flags).
PARTY_APPROACH_M10_M15 = {
    'mission11': (('EVENT - Juggo spots BOS', 'COOP_KansasCity_Juggo_Seen'),),
    'mission12': (('EVENT - gammorin_cansee_player1', 'COOP_Osceola_Gammorin_Seen'),
                  ("ADD DEBRIEF TOPIC 1: BOS at exit grid with 'Detonator' Briefcase - EXP", 'COOP_Osceola_Briefcase'),
                  ("ADD DEBRIEF TOPIC 2: BOS all at exit grid, with 'holodisk' - EXP", 'COOP_Osceola_Holodisk')),
    'mission15': (('Fake Part Bought From Chuck', 'COOP_Junction_Fake_Part'),
                  ('XTRA - Has player gotten robot piece from Rick without scaring him?', 'COOP_Junction_Rick_Part')),
    'mission17': (('Simon_ask_for_help', 'COOP_Coldwater_Simon_Asked'),
                  ('MiscreantCasino_Spots_BOS', 'COOP_Coldwater_Casino_Seen'),
                  ('MiscreantBBQ_Spots_BOS', 'COOP_Coldwater_BBQ_Seen'),
                  ('EliteGenRoom_Spots_BOS', 'COOP_Coldwater_GenRoom_Seen'),
                  ('Guldo_Spots_BOS', 'COOP_Coldwater_Guldo_Seen'),
                  ('Jeff_Spots_BOS', 'COOP_Coldwater_Jeff_Seen'),
                  ('EVENT - Have 3 suits of broken Power Armour + OBJECTIVE 2', 'COOP_Coldwater_Suits_Held'),
                  ('OBJECTIVE 2 COMPLETE - Player in Auditor Zone', 'COOP_Coldwater_Suits_Delivered')),
    'mission19': (('OBJECTIVE 2 COMPLETE - BOS has EMP weapon in inventory', 'COOP_Newton_EMP_Held'),),
}
for _stem, _rows in PARTY_APPROACH_M10_M15.items():
    SCRIPTS[_stem] = _dc.replace(SCRIPTS[_stem], guarded=SCRIPTS[_stem].guarded + _rows)
# Coldwater's three broken suits can be picked up by either player: besides "all three with one player" (original and Guest
# twin), a copy for each way of splitting them.
SCRIPTS['mission17'] = _dc.replace(SCRIPTS['mission17'], party_counts=(
    ('EVENT - Have 3 suits of broken Power Armour + OBJECTIVE 2', 3), ('OBJECTIVE 2 COMPLETE - Player in Auditor Zone', 3)))


# Authoring defects of the shipped scripts corrected in the co-op copy only (owner decision 2026-12-07; Alpha 04 hotfix 3).  Quincy's siren
# path names the generator bombs ``Gen_Bomb``/``Gen_Bomb2``; the traps are tagged ``gen_bomb``/``gen_bomb2`` (as the countdown triggers spell
# them) and the script tag lookup is case sensitive, so both actions aborted (``ALPHA4_PLAYTEST2_INVESTIGATION.md``).  Only these actions of
# these triggers change, by the same number of bytes; the game's tag lookup and the original files are untouched.  It is applied to an original
# import and to a canonical reload alike (a mid-mission save still carries the wrong spelling) and is idempotent.
# The siren trigger ``CRITICAL - BL Kill Gen`` is no longer corrected (Track A): respelling it made the siren destroy the generators, which
# the shipped game never does; ``mission_authoring_fixes`` gives Hotfix 3 saves the shipped spelling back.
# {mission: ((trigger, wrong tag, entity tag), ...)}
TAG_CORRECTIONS = {
    'mission06': tuple((trigger, wrong, wrong.lower())
                       for trigger in ('FAIL - Generators are Killed',) for wrong in ('Gen_Bomb', 'Gen_Bomb2')),
}
for _stem, _rows in TAG_CORRECTIONS.items():
    SCRIPTS[_stem] = _dc.replace(SCRIPTS[_stem], corrections=_rows)
TAG_ACTION, TAG_FIELD = 'Set object script state', 'Set Unit'


def tag_corrections(payload, ts, script):
    """``(edits, corrected rows)`` for the declared wrong tags; a fired one-shot trigger is absent from a mid-mission save."""
    edits, rows = [], []
    for name in dict.fromkeys(trigger for trigger, _, _ in script.corrections):
        tags = {wrong: right for trigger, wrong, right in script.corrections if trigger == name}
        found = [t for t in ts if t.name == name]
        if len(found) > 1:
            raise ValueError('Unique original trigger required: ' + name)
        for trigger in found:
            seen = []
            for op in (op for op in trigger.actions if op.name == TAG_ACTION):
                field = op.table.fields.get(TAG_FIELD)
                if field is None or field.kind != 19:
                    raise ValueError('Original object script action required: ' + name)
                tag = field.raw[4:].decode('ascii')
                if field.raw != struct.pack('<I', len(tag)) + tag.encode('ascii') or tag not in set(tags) | set(tags.values()):
                    raise ValueError('Unexpected object tag in ' + name + ': ' + tag)
                seen.append(tags.get(tag, tag))
                if tag in tags:
                    raw = payload[op.start:op.table.end]
                    if raw.count(field.raw) != 1:
                        raise ValueError('One tag property required: ' + name)
                    edits.append((op.start, op.table.end, raw.replace(field.raw, struct.pack('<I', len(tag)) + tags[tag].encode('ascii'))))
                    rows.append((name, tag, tags[tag]))
            if sorted(seen) != sorted(tags.values()):
                raise ValueError('Both generator bomb actions required: ' + name)
    return edits, rows


def party_presence_operation(payload, operation, team):
    """``Quantity - Team`` bytes replacing the original ``Quantity - Player`` (Player 1) zone-presence operation."""
    fields = operation.table.fields
    if (operation.name != 'Quantity - Player' or 'Player' not in fields or fields['Player'].kind != 17
            or fields['Player'].raw != b'\1\1' or 'at' not in fields or list(fields)[0] != 'Player'):
        raise ValueError('Original Player 1 zone-presence quantity required')
    wide = bool(struct.unpack_from('<I', payload, operation.start)[0] & 0x80000000)
    props = [('Team', 9, f.string(team))] + [(key, value.kind, value.raw) for key, value in list(fields.items())[1:]]
    return f.string('Quantity - Team', wide=wide) + f.coop.spawn._serialize(props)


ITEM_AT_LEAST_ONE = b'\x01\x00\x00\x00\x00'  # the shipped ``has`` threshold of both item records: one item


def party_items_operation(payload, operation, team):
    """``Quantity - Team`` bytes replacing the original ``Quantity - Player`` (Player 1) item-count operation."""
    fields = operation.table.fields
    if (operation.name != 'Quantity - Player' or 'Player' not in fields or fields['Player'].kind != 17
            or fields['Player'].raw != b'\1\1' or 'at' in fields or list(fields)[0] != 'Player'
            or 'type' not in fields or fields['type'].kind != 20
            or not fields['type'].raw.startswith(struct.pack('<I', len('ItemsTagged')) + b'ItemsTagged')
            or 'has' not in fields or fields['has'].raw != ITEM_AT_LEAST_ONE):
        raise ValueError('Original Player 1 item-count quantity required')
    wide = bool(struct.unpack_from('<I', payload, operation.start)[0] & 0x80000000)
    props = [('Team', 9, f.string(team))] + [(key, value.kind, value.raw) for key, value in list(fields.items())[1:]]
    return f.string('Quantity - Team', wide=wide) + f.coop.spawn._serialize(props)


# Item handovers: none.  The Glasses turn-in was a stop-gap while a click on a merchant opened no co-op barter (integrated review
# finding 4: trigger 12 ran the stock ``Give Item to NPC``); with field barter (``campaign_field_barter``) it is the original
# player barter with Phillip again, so no mission carries a handover.  The machinery stays for a saved mission that already has
# the action (a canonical reload keeps its record as it was saved).
# {mission: ((trigger, NPC tag, item tag), ...)}.
ITEM_HANDOVERS = {}
HANDOVER_ACTION = 'Give Item to NPC'
for _stem, _rows in ITEM_HANDOVERS.items():
    SCRIPTS[_stem] = _dc.replace(SCRIPTS[_stem], handovers=_rows)


def item_handover_operation(payload, ts, unit, item):
    """``Give Item to NPC`` bytes: the two tag fields and the empty ``esbin`` of the original ``Give Item from NPC to Human``
    (fixed serialization; a saved World may have no such action left to copy)."""
    first = next(op for t in ts for op in t.actions)
    wide = bool(struct.unpack_from('<I', payload, first.start)[0] & 0x80000000)

    def text(value):
        return struct.pack('<I', len(value)) + value.encode()
    return f.string(HANDOVER_ACTION, wide=wide) + f.coop.spawn._serialize(
        [('Unit', 19, text(unit)), ('Item', 19, text(item)), ('esbin', 11, bytes(4))])


PENDING_QUANTITIES = {'mission04': ('SPEECH - Glasses Brought To Library Zone',
                                     'SPEECH - PCs near mystery bandit (location of key will be revealed)')}

COPY_PREFIX = 'COOP - Guest copy - '


IDEMPOTENT_ACTIONS = ('Set Variable', 'Set Team Alignment Matrix', 'Player Move State - Stationary', 'Zone of death',
                      'Set Click Speech', 'Wait')
# ``Can See`` names Player 1 as the seen unit (``Player2``: a guard sees the party) or, in the Calculator's General trigger, as the seer
# (``Player1``: the party sees the General).  Only a selector that is literally Player 1 is ever matched, so the second form adds no
# trigger to any earlier map (the earlier maps' ``Can See`` conditions name Player 1 only in ``Player2``).
HOST_CONDITIONS = (('Quantity - Player Kills', 'Player'), ('Quantity - Player', 'Player'), ('Can See', 'Player2'), ('Can See', 'Player1'))


def _text(field):
    raw = field.raw
    if field.kind != 4 or len(raw) < 4:
        return None
    return raw[4:4 + struct.unpack_from('<I', raw)[0]].decode('latin1')


def _host_condition(trigger):
    """The trigger's single Host-literal (Player 1) condition and field, or None."""
    found = [(op, key) for op in trigger.conditions for name, key in HOST_CONDITIONS
             if op.name == name and key in op.table.fields
             and op.table.fields[key].kind == 17 and op.table.fields[key].raw == b'\1\1']
    return found[0] if len(found) == 1 else None


def _self_guarded(trigger):
    """True when a ``Variable == False`` condition is flipped to True by the trigger's own actions before any blocking Wait.

    Such a trigger can fire only once whichever player satisfies it first, so a Guest twin with the same guard is one-shot too."""
    guards = {_text(op.table.fields['Variable']) for op in trigger.conditions
              if op.name == 'Variable' and (_text(op.table.fields['is Value']) or '').lower() == 'false'}
    guards.discard(None)
    for op in trigger.actions:
        if op.name == 'Wait':
            return False
        if (op.name == 'Set Variable' and 'Variable' in op.table.fields and 'Value' in op.table.fields
                and (_text(op.table.fields['Value']) or '').lower() == 'true'
                and _text(op.table.fields['Variable']) in guards):
            return True
    return False


def _host_selectors(trigger):
    """Every Player 1 selector a guarded twin asks of the Guest: each Host-literal condition, and a scripted attack's target."""
    wanted = [(trigger.conditions, name, key) for name, key in HOST_CONDITIONS]
    wanted.append((trigger.actions, 'Player Priority - Kill Player', 'Kill Player'))
    return [(op, key) for operations, name, key in wanted for op in operations
            if op.name == name and key in op.table.fields
            and op.table.fields[key].kind == 17 and op.table.fields[key].raw == b'\1\1']


def guest_twin(payload, trigger, local_edits=(), guarded=False):
    """Bytes of ``trigger`` renamed ``COOP - Guest copy - <name>`` with its Host-literal selectors selecting the Guest (38).

    A guarded twin (one flag shared with its original) may ask several Host-literal conditions; every one selects the Guest.
    Allowed for (a) a one-condition trigger whose actions merely set state (a repeated firing changes nothing) or (b) a trigger that
    flips its own ``Variable == False`` guard before any blocking Wait (it can fire only once). Timer, unguarded speech,
    team-change, movement-priority and XP triggers need their own one-shot design and are refused.
    """
    if guarded:
        selectors = _host_selectors(trigger)
        if not any(op in trigger.conditions for op, _ in selectors):
            raise ValueError('An original Host-literal condition required for a Guest twin: ' + trigger.name)
        return _clone(payload, trigger, selectors, local_edits)
    picked = _host_condition(trigger)
    if picked is None:
        raise ValueError('Exactly one original Host-literal condition required for a Guest twin: ' + trigger.name)
    simple = (all(op is picked[0] or op.name == 'Variable' for op in trigger.conditions)
              and all(op.name in IDEMPOTENT_ACTIONS for op in trigger.actions))
    if not simple and not _self_guarded(trigger):
        raise ValueError('Only idempotent or self-guarded triggers may be twinned: ' + trigger.name)
    return _clone(payload, trigger, [picked], local_edits)


def split_twins(payload, trigger, local_edits=()):
    """The further copies of a guarded trigger with several Host-literal conditions: one for each proper mix of players.

    The original asks its conditions of one player's whole squad, so any soldier could satisfy any of them.  With two players the
    sighting and the presence may come from different squads (Sol review of 12868286); each mix gets a copy under the same flag."""
    asked = [pair for pair in _host_selectors(trigger) if pair[0] in trigger.conditions]
    mixes = [mix for size in range(1, len(asked)) for mix in itertools.combinations(asked, size)]
    return [_clone(payload, trigger, list(mix), local_edits, ' [split %d]' % number)[0] for number, mix in enumerate(mixes, 1)]


def count_splits(payload, trigger, total, local_edits=(), first=1):
    """Copies of a guarded trigger for every split of ``total`` counted items between the Host and the Guest.

    The original's one Player 1 ``Quantity - Player`` asks for exactly ``total`` (``==``) or at least ``total`` (``> total-1``).
    A copy asks the Host for ``a`` and, with a second condition, the Guest for ``total - a``, in the same form."""
    asked = [op for op, _ in _host_selectors(trigger) if op in trigger.conditions]
    if len(asked) != 1 or asked[0].name != 'Quantity - Player':
        raise ValueError('One counted Player 1 query required: ' + trigger.name)
    operation, has = asked[0], asked[0].table.fields['has']
    comparison, value, again = struct.unpack('<BHH', has.raw)
    if value != again or {1: value + 1, 2: value}.get(comparison) != total:
        raise ValueError('Original item count differs: ' + trigger.name)

    def counted(share, guest):
        raw = bytearray(payload[operation.start:operation.table.end])
        limit = share - 1 if comparison == 1 else share
        at = has.offset - operation.start
        raw[at:at + 5] = struct.pack('<BHH', comparison, limit, limit)
        if guest:
            raw[operation.table.fields['Player'].offset - operation.start + 1] = 38
        return bytes(raw)

    count_at = trigger.condition_count_at
    counts = [struct.unpack('<I', new)[0] for x, y, new in local_edits if x == count_at]
    conditions = (counts[0] if counts else len(trigger.conditions)) + 1
    others = [e for e in local_edits if e[0] != count_at]
    copies = []
    for number, share in enumerate(range(1, total), first):
        edits = others + [(count_at, count_at + 4, struct.pack('<I', conditions)),
                          (operation.start, operation.table.end, counted(share, False) + counted(total - share, True))]
        copies.append(_clone(payload, trigger, [], sorted(edits, key=lambda e: (e[0], e[1])), ' [split %d]' % number)[0])
    return copies


def copy_source(name):
    """The original trigger a co-op copy was made from, or None."""
    return name[len(COPY_PREFIX):].partition(' [split ')[0] if name.startswith(COPY_PREFIX) else None


def _clone(payload, trigger, selectors, local_edits=(), suffix=''):
    """Twin bytes: the trigger (with the ``local_edits`` the original also receives) renamed, the given selectors -> Guest (38)."""
    shifted = [(x - trigger.start, y - trigger.start, new) for x, y, new in local_edits]
    raw = f.replace(payload[trigger.start:trigger.end], shifted)
    places = []
    for operation, key in selectors:
        offset = operation.table.fields[key].offset - trigger.start
        at = offset + sum(len(new) - (y - x) for x, y, new in shifted if y <= offset)
        if raw[at:at + 2] != b'\1\1':
            raise ValueError('Original Player 1 selector required: ' + trigger.name)
        places.append(at)
    start_name = len(f.coop.audit.TRIGGER)
    reader = m.Reader(raw, start_name)
    wide = bool(struct.unpack_from('<I', raw, start_name)[0] & 0x80000000)
    name = f.text(reader)
    after_name = reader.offset
    body = bytearray(raw[after_name:])
    for at in places:
        body[at + 1 - after_name] = 38
    return (raw[:start_name] + f.string(COPY_PREFIX + name + suffix, wide=wide) + bytes(body)), name


# The serialization around a ``Variable`` condition's two string fields, byte-identical in every original map that has one
# (``<esh>`` header with three fields; the empty ``esbin`` field).  Macomb has no such condition of its own.
VARIABLE_HEADER = bytes.fromhex('3c6573683e00310003000000')
VARIABLE_TAIL = bytes.fromhex('05000000657362696e0b0000000400000000000000')


def _wide_operations(payload, ts):
    """Whether this World writes its operation class names as wide strings (saved Worlds) or narrow ones."""
    first = next(op for t in ts for op in t.actions)
    return bool(struct.unpack_from('<I', payload, first.start)[0] & 0x80000000)


def variable_guard(payload, ts, variable):
    """A ``Variable == False`` condition for ``variable``, framed like the first ``Variable`` condition of this World
    (or, in a map without one, like those of the other original maps)."""
    template = next((payload[op.start:op.table.end] for t in ts for op in t.conditions if op.name == 'Variable'), None)
    if template is None:
        head, tail = f.string('Variable', wide=_wide_operations(payload, ts)) + VARIABLE_HEADER, VARIABLE_TAIL
    else:
        esh = template.index(b'<esh>') + len(b'<esh>')
        head = template[:template.index(b'\x08\x00\x00\x00Variable\x04\x00\x00\x00', esh)]
        tail = template[template.index(b'\x05\x00\x00\x00esbin'):]
    def field(name, value):
        text = struct.pack('<I', len(value)) + value.encode()
        return struct.pack('<I', len(name)) + name.encode() + struct.pack('<II', 4, len(text)) + text
    return head + field('Variable', variable) + field('is Value', 'False') + tail


VAR_TABLE = b'varTableHeader'


def variable_table(payload):
    """``(names, values, offsets)`` of the World's saved variable table: ``varTableHeader`` + 3 bytes, a count, that many names, the count
    again and that many values (native strings).  ``offsets`` = (first count, end of names + second count, end of values)."""
    if payload.count(VAR_TABLE) != 1:
        raise ValueError('One native variable table required')
    reader = m.Reader(payload, payload.index(VAR_TABLE) + len(VAR_TABLE))
    reader.take(3)
    first = reader.offset
    count = reader.uint()
    if count > 4096:
        raise ValueError('Bounded native variable table required')
    names = [f.text(reader) for _ in range(count)]
    second = reader.offset
    if reader.uint() != count:
        raise ValueError('Native variable table counts differ')
    values = [f.text(reader) for _ in range(count)]
    return names, values, (first, second, reader.offset)


def seed_variables(payload, wanted):
    """Edits appending ``{name: value}`` to the saved variable table (names that exist must already hold that value)."""
    names, values, (first, second, end) = variable_table(payload)
    present = dict(zip(names, values))
    for name, value in wanted.items():
        if name in present and present[name].lower() != value.lower():
            raise ValueError('Seeded variable already holds another value: ' + name)
    missing = [name for name in wanted if name not in present]
    if not missing:
        return []
    count = len(names) + len(missing)
    return [(first, first + 4, struct.pack('<I', count)),
            (second, second, b''.join(f.string(name, wide=True) for name in missing)),
            (second, second + 4, struct.pack('<I', count)),
            (end, end, b''.join(f.string(wanted[name], wide=True) for name in missing))]


def _flag(operation, key):
    field = operation.table.fields.get(key)
    return bool(field is not None and field.raw and field.raw[0])


def record_flags(payload, trigger):
    """The 10 bytes after a trigger's name: float1 (evaluation interval), float2 (next evaluation time), byte 8 (activation latch), byte 9 (repeat)."""
    reader = m.Reader(payload, trigger.start + len(f.coop.audit.TRIGGER))
    f.text(reader)
    return payload[reader.offset:reader.offset + 10]


def variable_set(payload, ts, variable, value):
    """A ``Set Variable`` action (plain, non-campaign) for ``variable``, serialized like an existing one of this World.  A
    saved Macomb start has none left (its only one is spent before the first tick): the same three fields are written."""
    template = next((op for t in ts for op in t.actions if op.name == 'Set Variable'
                     and list(op.table.fields) == ['Variable', 'Value', 'esbin']), None)

    def text(value):
        return struct.pack('<I', len(value)) + value.encode()
    if template is None:
        wide = _wide_operations(payload, ts)
        props = [('Variable', 4, text(variable)), ('Value', 4, text(value)), ('esbin', 11, bytes(4))]
    else:
        wide = bool(struct.unpack_from('<I', payload, template.start)[0] & 0x80000000)
        props = [(key, field.kind, {'Variable': text(variable), 'Value': text(value)}.get(key, field.raw))
                 for key, field in template.table.fields.items()]
    return f.string('Set Variable', wide=wide) + f.coop.spawn._serialize(props)


def sets_variable(trigger, variable, value='true'):
    return any(op.name == 'Set Variable' and 'Variable' in op.table.fields and 'Value' in op.table.fields
               and _text(op.table.fields['Variable']) == variable and (_text(op.table.fields['Value']) or '').lower() == value
               for op in trigger.actions)


def first_action_sets(trigger, variable, value='true'):
    return bool(trigger.actions) and sets_variable(type('One', (), {'actions': trigger.actions[:1]}), variable, value)


def has_guard(trigger, payload, variable):
    return any(op.name == 'Variable' and _text(op.table.fields['Variable']) == variable
               and (_text(op.table.fields['is Value']) or '').lower() == 'false' for op in trigger.conditions)



# Cheyenne Mountain's pre-tick trigger also sets SLIDESHOW_DONE (a stock Set Variable); it is spent like the other two once started.
OPENING_ACTIONS = frozenset({'Set Death Text', 'Add Objective', 'Set Variable'})


def spent_opening(trigger):
    """The stock pre-tick trigger of a story map, every action of it already started (spent at Load)."""
    return (trigger.name == 'before_first_tick' and bool(trigger.actions)
            and all(op.name in OPENING_ACTIONS and _flag(op, 'started') for op in trigger.actions))


def adapted_trigger(script, trigger):
    """Whether the co-op adaptation edits or copies this trigger."""
    names = (set(script.awards) | script.exits | script.quantities | set(script.guest_copies)
             | {name for name, _ in script.guarded} | {name for name, _ in script.party_presence} | script.party_lost
             | set(script.views))
    return (trigger.name in names or trigger.name.startswith(COPY_PREFIX)
            or any(op.name == 'Add Experience To Player' for op in trigger.actions)
            or any(op.name in ('All Alive at Exit Grid', 'Quantity - Player') for op in trigger.conditions))


def _saved_script(payload, ts, script):
    """The script a canonical World was adapted with.  A save made by an earlier build has no party-approach flag and no twin for a
    ``PARTY_APPROACH`` row: that record stays as saved (it is neither refused nor given new objects on a reload)."""
    added = {row for rows in PARTY_APPROACH.values() for row in rows}
    present = {t.name: t for t in ts}
    copied = {copy_source(name) for name in present}
    earlier = {row for row in script.guarded if row in added and row[0] in present
               and row[0] not in copied and not has_guard(present[row[0]], payload, row[1])}
    return _dc.replace(script, guarded=tuple(row for row in script.guarded if row not in earlier)) if earlier else script


def grow(edits, count_at, original, added):
    """Add ``added`` to a trigger's operation count, on top of an earlier edit of the same count if there is one."""
    for index, (start, end, value) in enumerate(edits):
        if (start, end) == (count_at, count_at + 4):
            edits[index] = (start, end, struct.pack('<I', struct.unpack('<I', value)[0] + added))
            return
    edits.append((count_at, count_at + 4, struct.pack('<I', original + added)))


VIEW_ACTION = 'Center View'


def view_edits(payload, trigger, edits, *, fresh):
    """Edits giving every ``Center View`` (Player 1) action of ``trigger`` a Guest (38) copy placed right before it.

    The action moves only the camera of the game whose local player is the named one (observed on Buena Vista: the Host's view moved, the
    Guest's stayed), so a scene the script directs the camera to would be seen by the Host alone.  The copy names the Guest, is never
    blocking (the original's own blocking action follows at the same tick, so the script's timing is the original's), and keeps the unit.
    ``edits`` is the World's edit list (the action count may already be grown by a Guest award).  Only an original import is given
    copies; a canonical reload must find each one exactly as made or none at all (a World saved before this rule existed, whose trigger
    may be running, keeps its record as saved).  Returns the number of Guest view copies the trigger holds."""
    actions, added, copies = trigger.actions, 0, 0
    for index, op in enumerate(actions):
        if op.name != VIEW_ACTION or op.table.fields['Player'].raw != b'\1\1':
            continue
        before = actions[index - 1] if index else None
        has_copy = (before is not None and before.name == VIEW_ACTION and before.table.fields['Player'].raw == b'\1\x26')
        if has_copy:
            fields, host = before.table.fields, op.table.fields
            if (fields['on Unit'].raw != host['on Unit'].raw or fields['Player'].kind != 17
                    or ('blocking' in fields and fields['blocking'].raw != b'\0')):
                raise ValueError('The Guest view copy must be the exact native copy: ' + trigger.name)
            copies += 1
            continue
        if not fresh:
            continue
        blocking = op.table.fields.get('blocking')            # absent in the original when the action does not block
        if blocking is not None and blocking.kind != 1:
            raise ValueError('Original Center View blocking flag required: ' + trigger.name)
        copy = bytearray(q.guest(payload, op, 'Player'))
        if blocking is not None:
            copy[blocking.offset - op.start] = 0
        edits.append((op.start, op.start, bytes(copy)))
        added += 1
    if added:
        grow(edits, trigger.action_count_at, len(trigger.actions), added)
    return added + copies


def adapt_payload(world, script, *, fresh):
    """Return ``(edited payload, report)`` extending the original Player 1 script predicates to the Guest (38).

    ``fresh`` is the loader's own distinction (``campaign_freeport_roster.Prepared.build``): True for an original import (the native
    single-player start World), False for a canonical co-op save being loaded again.  Only a fresh import is given new gameplay
    objects (Guest twins and one-shot flags); a canonical reload must never re-create what already fired and was retired (Astra, Sol).

    * every original Player 1 XP award keeps its action and gains one exact Guest copy (``q.reward_edits``);
    * every ``All Alive at Exit Grid`` of Player 1 gains an exact Guest copy appended after the conditions;
    * every listed ``Quantity - Player`` (Player 1) becomes the original party-tag ``Quantity - Unit`` query.
    Nothing else changes: all other operations, trigger order and every non-script byte are verified identical.
    """
    if type(fresh) is not bool:
        raise ValueError('Explicit original-import / canonical-reload mode required')
    payload = world.payload
    ts = q.triggers(world, remaining=True)
    names = [t.name for t in ts]
    if not fresh:
        script = _saved_script(payload, ts, script)
    if fresh and any(t.name.startswith(COPY_PREFIX) for t in ts) or fresh and any(
            (o.name == 'All Alive at Exit Grid' and o.table.fields['Players at Exit Grid'].raw == b'\1\x26')
            or (o.name == 'Add Experience To Player' and o.table.fields['Player'].raw == b'\1\x26')
            for t in ts for o in (*t.conditions, *t.actions) if 'Player' in o.table.fields or 'Players at Exit Grid' in o.table.fields):
        raise ValueError('An original import must not already carry Guest adaptation')
    # Record/action state must agree (Opus trigger-lifecycle report, BOS.exe 0x679050 / 0x68c9a0; native probes, addenda 27-28): a record
    # with the activation byte (byte 8) set runs its actions at Load WITHOUT evaluating conditions, and each action takes effect only if its own
    # saved `started` flag is 0.  The stock writer saves every completed action with `started = finished = 1` (and a `nextTick`), so a completed
    # one-shot is a spent no-op after Load; a mid-execution record keeps its pending actions.  Replays come only from state an offline editor
    # makes inconsistent: byte 8 = 1 with no started action (what an authored action table looks like), or `started`/`finished` on a record
    # whose byte 8 is 0 (its action would be silently skipped when it fires).  float2 is NOT the discriminator.  Both are refused everywhere;
    # an original single-player import carries neither (all six native start Worlds, tested).
    for trigger in ts:
        activated = bool(record_flags(payload, trigger)[8])
        started = [op for op in trigger.actions if _flag(op, 'started') or _flag(op, 'finished')]
        if activated and not any(_flag(op, 'started') for op in trigger.actions):
            raise ValueError('Activated trigger record without a started action would replay at Load: ' + trigger.name)
        if started and not activated:
            raise ValueError('Started action in a record that is not activated: ' + trigger.name)
        # The stock game runs its own pre-tick mission text and objectives before a captured co-op entry.  Only that spent
        # trigger may be activated on an original import; any other activated record would carry pending actions.
        if fresh and (activated or started or any('nextTick' in op.table.fields for op in trigger.actions))\
                and (adapted_trigger(script, trigger) or not spent_opening(trigger)):
            raise ValueError('An original import must not carry activated or started trigger records: ' + trigger.name)
    for name in set(script.awards) | script.exits | script.quantities:
        # A one-shot trigger that already fired is retired from a mid-mission save (Save -> Load): absence is fine,
        # ambiguity is not.  A start World still carries every one (the tests assert that).
        if names.count(name) > 1:
            raise ValueError('Unique original trigger required: ' + name)
    expected_awards = dict(script.awards)
    for name, _variable in script.guarded:          # every Guest copy of a guarded award carries the same award
        if name in expected_awards:
            expected_awards.update({copy: expected_awards[name]
                                    for copy in [COPY_PREFIX + name, *(n for n in names if copy_source(n) == name)]})
    live_awards = {name: amount for name, amount in expected_awards.items() if name in names}
    edits, awards, added = q.reward_edits(payload, ts, expected_awards)
    if awards != live_awards:
        raise ValueError('Every remaining original award required')
    exits, quantities, expected = [], [], []
    presence, converted, views_done = {row[0]: row[1] for row in script.party_presence}, [], []
    presence_count = Counter(row[0] for row in script.party_presence)
    items, items_converted = dict(script.party_items), []
    for trigger in ts:
        conditions, appended = [], 0
        host_exit, guest_seen = None, False
        host_lost, guest_lost = None, False
        presence_seen = 0
        for op in trigger.conditions:
            raw = payload[op.start:op.table.end]
            if (trigger.name in presence and op.name == 'Quantity - Team'
                    and op.table.fields['Team'].raw == f.string(presence[trigger.name])):    # another team's own query is the script's (Calculator [27])
                # an already adapted World: the party predicate must be exactly the declared one
                if 'at' not in op.table.fields or presence_seen >= presence_count[trigger.name]:
                    raise ValueError('Party presence must be the exact declared team query: ' + trigger.name)
                converted.append(trigger.name)
                presence_seen += 1
                conditions.append(raw)
            elif (trigger.name in presence and op.name == 'Quantity - Player'
                    and not (op.table.fields['Player'].kind == 17 and op.table.fields['Player'].raw not in (b'\1\1', b'\1\x26'))):
                # (a query of another controller, e.g. a count of an AI squad's dead, is not a Player 1 query and stays as authored)
                if presence_seen >= presence_count[trigger.name]:
                    raise ValueError('One party presence query per trigger required: ' + trigger.name)
                presence_seen += 1
                replacement = party_presence_operation(payload, op, presence[trigger.name])
                edits.append((op.start, op.table.end, replacement))
                conditions.append(replacement)
                converted.append(trigger.name)
            elif trigger.name in script.party_lost and op.name == 'Quantity - Player':
                prop = op.table.fields['Player']
                if prop.kind != 17 or prop.raw not in (b'\1\1', b'\1\x26'):
                    raise ValueError('Original squad-lost selector required: ' + trigger.name)
                if prop.raw == b'\1\x26':
                    if host_lost is None or guest_lost or raw != q.guest(payload, host_lost, 'Player'):
                        raise ValueError('Guest squad-lost condition must be an exact native copy')
                    guest_lost = True
                else:
                    if host_lost is not None:
                        raise ValueError('One original Player 1 squad-lost condition required')
                    host_lost = op
                conditions.append(raw)
            elif trigger.name in items and op.name == 'Quantity - Team':
                # an already adapted World: the item count must be exactly the declared team query
                if (op.table.fields['Team'].raw != f.string(items[trigger.name]) or 'at' in op.table.fields
                        or 'has' not in op.table.fields or op.table.fields['has'].raw != ITEM_AT_LEAST_ONE
                        or trigger.name in items_converted):
                    raise ValueError('Party item count must be the exact declared team query: ' + trigger.name)
                items_converted.append(trigger.name)
                conditions.append(raw)
            elif trigger.name in items and op.name == 'Quantity - Player':
                if trigger.name in items_converted:
                    raise ValueError('One party item count per trigger required: ' + trigger.name)
                replacement = party_items_operation(payload, op, items[trigger.name])
                edits.append((op.start, op.table.end, replacement))
                conditions.append(replacement)
                items_converted.append(trigger.name)
            elif op.name == 'All Alive at Exit Grid':
                if trigger.name not in script.exits:
                    raise ValueError('Unknown original physical exit predicate: ' + trigger.name)
                prop = op.table.fields['Players at Exit Grid']
                if prop.kind != 17 or prop.raw not in (b'\1\1', b'\1\x26'):
                    raise ValueError('Original native host/guest physical exit selector required')
                if prop.raw == b'\1\x26':
                    # an already adapted World: the Guest copy must be the exact native copy of its Host source
                    if host_exit is None or guest_seen or raw != q.guest(payload, host_exit, 'Players at Exit Grid'):
                        raise ValueError('Guest physical exit must be an exact native copy')
                    guest_seen = True
                else:
                    if host_exit is not None:
                        raise ValueError('One original Player 1 exit selector required')
                    host_exit = op
                conditions.append(raw)
            elif (trigger.name in script.quantities and op.name == 'Quantity - Player'
                    and op.table.fields['Player'].raw == b'\1\1'):
                if trigger.name in quantities:
                    raise ValueError('One shared-party quantity per trigger required')
                from tools import mission_rockfalls_quests as rq  # party-tag query (Rock Falls machinery)
                replacement = rq.tagged_party(op)
                edits.append((op.start, op.table.end, replacement))
                conditions.append(replacement)
                quantities.append(trigger.name)
            else:
                conditions.append(raw)
        if trigger.name in presence and presence_seen != presence_count[trigger.name]:
            raise ValueError('Every declared party presence query required: ' + trigger.name)
        if trigger.name in dict(script.guarded):
            variable = dict(script.guarded)[trigger.name]
            if not fresh and not (has_guard(trigger, payload, variable) and first_action_sets(trigger, variable)):
                raise ValueError('Canonical World lacks its one-shot flag: ' + trigger.name)
            if not has_guard(trigger, payload, variable):
                guard = variable_guard(payload, ts, variable)
                edits.append((trigger.conditions[-1].table.end, trigger.conditions[-1].table.end, guard))
                grow(edits, trigger.condition_count_at, len(trigger.conditions), 1)
                conditions.append(guard)
            if not sets_variable(trigger, variable):
                # the trigger claims its own flag as its FIRST action (Fang already does): nothing that may span updates runs before it
                first = trigger.actions[0].start
                edits.append((first, first, variable_set(payload, ts, variable, 'True')))
                grow(edits, trigger.action_count_at, len(trigger.actions), 1)      # beside a Guest award, if any
            elif not first_action_sets(trigger, variable):
                raise ValueError('The one-shot flag must be set by the first action: ' + trigger.name)
        if trigger.name in script.exits:
            if host_exit is None:
                raise ValueError('Original exit trigger lacks its physical exit')
            if not guest_seen:
                copy = q.guest(payload, host_exit, 'Players at Exit Grid')
                edits.append((trigger.end, trigger.end, copy))
                conditions.append(copy)
                appended = 1
            exits.append(trigger.name)
        if trigger.name in script.party_lost:
            if host_lost is None:
                raise ValueError('Original squad-lost trigger lacks its condition: ' + trigger.name)
            if not guest_lost:
                copy = q.guest(payload, host_lost, 'Player')
                edits.append((trigger.end, trigger.end, copy))
                conditions.append(copy)
                appended += 1
        if appended:
            grow(edits, trigger.condition_count_at, len(trigger.conditions), appended)
        if trigger.name in script.views:
            views_done.append((trigger.name, view_edits(payload, trigger, edits, fresh=fresh)))
        expected.append(conditions)
    if set(exits) != {name for name in script.exits if name in names} or set(quantities) != script.quantities:
        raise ValueError('Every remaining original exit and shared-party predicate required')
    if sorted(converted) != sorted(name for name in names if name in presence for _ in range(presence_count[name])):
        raise ValueError('Every remaining declared party presence predicate required')
    if sorted(items_converted) != sorted(name for name in names if name in items):
        raise ValueError('Every remaining declared party item count required')
    twins, twin_names, adjacent = [], [], []
    manager = payload.index(f.MANAGER) + len(f.MANAGER)
    existing = {t.name for t in ts}
    guarded = dict(script.guarded)
    # the flag variables live in the saved variable table: seeded "False" on an original import (an absent variable evaluates false for
    # every comparison), required on a canonical reload where they carry the saved value
    copied = {copy_source(name) for name in existing}
    flags = {variable: 'False' for name, variable in script.guarded if name in existing or name in copied}
    if fresh:
        edits.extend(seed_variables(payload, flags))
    else:
        names_in_table = variable_table(payload)[0]
        if any(variable not in names_in_table for variable in flags):
            raise ValueError('Canonical World lacks its one-shot flag variable')
    for trigger in ts:                       # an already installed twin of a guarded trigger must carry its guard and flag claim (Sol)
        if copy_source(trigger.name) in guarded:
            variable = guarded[copy_source(trigger.name)]
            if not has_guard(trigger, payload, variable) or not first_action_sets(trigger, variable):
                raise ValueError('Guest twin lacks its one-shot guard: ' + trigger.name)
    for trigger in ts:
        # Only the original import is given twins.  On a canonical reload a twin that fired was retired by the engine while its Host
        # original may still be armed; re-creating it would let it fire a second time (Astra: Peoria).
        if not fresh:
            break
        if trigger.name in guarded and COPY_PREFIX + trigger.name not in existing:
            inside = [e for e in edits if trigger.start < e[0] <= trigger.end]     # an insertion exactly at ``end`` is this trigger's, at ``start`` the previous one's
            copies = [guest_twin(payload, trigger, inside, guarded=True)[0], *split_twins(payload, trigger, inside)]
            if trigger.name in dict(script.party_counts):
                copies += count_splits(payload, trigger, dict(script.party_counts)[trigger.name], inside, len(copies))
        elif trigger.name in script.guest_copies and COPY_PREFIX + trigger.name not in existing:
            copies = [guest_twin(payload, trigger)[0]]
        else:
            continue
        if trigger.name in script.adjacent:
            adjacent.append((trigger, b''.join(copies)))
        else:
            twins.extend(copies)
        twin_names.append(COPY_PREFIX + trigger.name)
        twin_names.extend(COPY_PREFIX + trigger.name + ' [split %d]' % number for number in range(1, len(copies)))
    for trigger, twin in adjacent:
        # beside the original, after everything else that is inserted at the end of that same trigger (one combined, ordered insertion)
        end = trigger.end
        same = sorted(e for e in edits if e[0] == e[1] == end)
        edits[:] = [e for e in edits if not (e[0] == e[1] == end)]
        edits.append((end, end, b''.join(e[2] for e in same) + twin))
    for name in set(script.guest_copies) | set(guarded):           # a copy without its original (retired) must not linger unmatched
        if names.count(name) > 1 or any(names.count(copy) > 1 for copy in names if copy_source(copy) == name):
            raise ValueError('Unique original trigger and Guest twin required: ' + name)
    if twins:
        end = ts[-1].end
        edits.append((end, end, b''.join(twins)))
    for trigger_name, unit, item in script.handovers:
        host_trigger = next((t for t in ts if t.name == trigger_name), None)
        if host_trigger is None:
            continue                       # already retired in a saved mission: nothing to hand over
        present = [op for op in host_trigger.actions if op.name == HANDOVER_ACTION]
        if present or not fresh:
            if fresh or len(present) > 1:
                raise ValueError('One item handover at most: ' + trigger_name)
            continue                       # a canonical reload keeps the record as it was saved
        end = host_trigger.actions[-1].table.end
        edits.append((end, end, item_handover_operation(payload, ts, unit, item)))
        edits.append((host_trigger.action_count_at, host_trigger.action_count_at + 4,
                      struct.pack('<I', len(host_trigger.actions) + 1)))
    if twins or adjacent:
        edits.append((manager, manager + 4, struct.pack('<I', len(ts) + len(twin_names))))
    corrections, corrected = tag_corrections(payload, ts, script)
    edits.extend(corrections)
    output = f.replace(payload, edits)
    return output, dict(guest_views=sorted(views_done), party_items=sorted(items_converted), corrected_tags=corrected, guest_awards=awards, guest_twins=sorted({n for n in existing if n.startswith(COPY_PREFIX)} | set(twin_names)), added_guest_awards=added, shared_exit_checks=sorted(exits),
                        shared_party_quantities=sorted(quantities), party_presence=sorted(converted), expected_conditions=expected,
                        triggers=len(ts))


def adapt_saved(save, script, *, roster, fresh):
    """Apply ``adapt_payload`` to a saved World70 package member of the derived co-op base (current-roster path)."""
    from tools import mission_original_squad as native
    world = native.saved_world(save)
    q.validate_roster(world, roster, ownerless=True)
    payload, report = adapt_payload(world, script, fresh=fresh)
    out = q.repack(save, world, payload) if payload != world.payload else save
    report = dict(report)
    report.pop('expected_conditions', None)
    return out, dict(report, source_sha256=m.sha256(save), saved_sha256=m.sha256(out),
                     limits='Guest copies of the original Player 1 awards and exits only; no quest fired.')
