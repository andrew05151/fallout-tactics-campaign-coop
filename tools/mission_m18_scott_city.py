"""Mission 23 (M18 Scott City): pinned script facts, party rows, forced speech and the Unofficial Patch corrections.

Plain data only (imports ``mission_fix_rows`` at most): ``mission_story_quests`` builds the ``Script`` rows from ``SCRIPTS``, the story
speech layer reads ``SPEECH`` (every authored forced-speech pair of the original map; the tests compare them with the original file)
and the two authoring engines merge ``FIXES`` into their own tables through ``mission_m1620_rows`` (nothing here is applied by this
file).  ``FIXES`` is {stem: {engine: {table name: rows}}} with the engines ``'m1015'`` (``mission_m1015_fixes``) and
``'authoring'`` (``mission_authoring_fixes``) and the table names and row shapes of those modules (see ``poc/missions16-20/FOUNDATION.md``
section "Correction interface").  Full account: ``poc/missions16-20/M18_SCOTT_CITY.md`` (trigger table, results).

Party rows (``SCRIPTS``): the original asks Player 1 where the party is meant.  ``party_presence`` turns a ``Quantity - Player`` (Player 1) zone
query into the same ``Quantity - Team BOS`` query (team 1 holds only the two human controllers in this map); "has any" is then either player,
"has none" both, "exactly one" one soldier of the party.  ``guarded`` gives the two sight-and-presence speech triggers a Guest twin (and the mixed
twins) under one flag per party.

Unofficial Patch rows of this mission: UP-18a (patrol route), UP-18b (overfull crate), UP-18c (Kerr), UR-18 (freed villagers' lines).
"""
import struct

from tools import mission_fix_rows as rows        # noqa: F401  (text, END, tagged, change)

TEAM = 'BOS'

# {trigger: the original's Player 1 zone queries}: every one of these triggers asks Player 1 only for presence in a zone (its XP award is
# copied for the Guest by ``awards``).  [31] asks twice (the barracks and "nobody in Derry_Zone"), so it is listed once per query.
PARTY_PRESENCE = (
    'OBJECTIVE - General encountered - EXP',          # [6]  exactly one in General_Encountered_Zone
    'SPEECH - Elaine Freed',                          # [17]
    'SPEECH - Sebastion Freed, spoken to',            # [23]
    'SPEECH - Sebastion attacks - EXP',               # [24]
    'SPEECH - Derry Freed',                           # [28]
    'SPEECH - Derry Freed, door still open',          # [29] preserve
    'SPEECH - Derry Freed, door closed',              # [30] preserve
    'SPEECH - Derry Freed, door closed -2',           # [31] the barracks ...
    'SPEECH - Derry Freed, door closed -2',           # [31] ... and "none of either player in Derry_Zone" (the second query)
    'SPEECH - Fodder freed',                          # [34] preserve
    'SPEECH - Fodder inprisoned',                     # [35] preserve
    'CVAR_M23_BARNAKYS_BODY',                         # [44]
    'EVENT - Tower 4 ambush',                         # [51] no count = none of the party in Scurry Hide Zone1
)

SCRIPTS = {
    'mission23': dict(
        awards={
            'OBJECTIVE - Kerr encountered & Eliminated - EXP - EXIT GRIDS ON': 33235,
            'OBJECTIVE - General encountered - EXP': 19935,
            'EVENT - All Jamming Towers Destroyed - EXP': 6645,
            'EVENT - Ela in Kill_Zone - EXP': 6645,
            'SPEECH - Sebastion attacks - EXP': 6645,
            'EVENT - Seb in Kill_Zone - EXP (DISABLED)': 6645,
            'EVENT - Der in Kill_Zone - EXP - Add Reputation': 6645,
        },
        exits=('CVAR_M23_COMPLETE', 'CVAR_M23_NPC_SEBASTIAN', 'DEBRIEF - Kerr Eliminated, General Found', 'DEBRIEF - Kerr Eliminated, General NOT Found', 'DEBRIEF - Kerr NOT Eliminated, General Found', "LOSE REPUTATION - Derry isn't freed", 'MISSION - Mission Complete'),
        party_presence=tuple((name, TEAM) for name in PARTY_PRESENCE),
        # Sebastion and Derry speak when they SEE the party while one soldier is in their room: a Guest sighting or presence starts it too
        # (Guest twin and the two mixed twins, one flag per party)
        guarded=(('SPEECH - Sebastion sees the player', 'COOP_ScottCity_Sebastion_Seen'),
                 ('SPEECH - Derry sees the player', 'COOP_ScottCity_Derry_Seen')),
    ),
}

SPEECH = {
    'mission23': (('Derry', 'Derry_CW_A00', 1), ('Sebastion', 'Seb_CW_A00', 1)),
}


def _int(value):
    return struct.pack('<i', value)


# Unofficial Patch 1.9.25 corrections (bug fixes only; the patch's map is never used, see the report).
FIXES = {'mission23': {
    'authoring': {
        # UP-18a: the front patrol's two points are both numbered 0 and both lead to a point 1 that does not exist, so the patrol stands still
        'ROUTES': (('HumanoidSquad_WP', 'loop', 2),),
        # UR-18: the freed villagers' lines.  B01 and B02 repeat their second line in the third slot (the third line is written); B03-B06 hold
        # no line at all although three lines each are written (``M23_Fodder0N_B00..B02``), so the freed villagers 3-6 were silent.
        'SPEECH_SWAPS': (
            ('Fooder-B01_F', ((2, 'M23_Fodder01_B01', 'M23_Fodder01_B02'),)),
            ('Fooder-B02_F', ((2, 'M23_Fodder02_B01', 'M23_Fodder02_B02'),)),
        ) + tuple(('Fooder-B0%d_F' % n, tuple((slot, 'None', 'M23_Fodder0%d_B0%d' % (n, slot)) for slot in range(3))) for n in (3, 4, 5, 6)),
    },
    'm1015': {
        # UP-18b: the crate (entity 496) holds 20 rocket rounds of weight 3.0 = 60 and its Maximum Weight is 50: what is taken out cannot go back
        'FIELD_VALUES': (((496, 'bos_crate2se.ent'), 'Maximum Weight', _int(50), _int(60)),),
        # UP-18c (1.9.25 form): Kerr asks to be killed and the mission counts his death as its objective, yet the kill costs reputation.  Once his
        # first plea has been heard his team turns hostile towards the party's team, so the kill costs nothing (the engine penalises only the
        # death of a unit whose team is not hostile to the killer's team).  Before the plea he is unchanged, so he can still be spoken to.
        'APPENDED': (('SPEECH - Kerr spoken to',
                      ('Set Team Alignment Matrix', (('Change', 9, rows.text('Kerr')), ('Alignment towards', 9, rows.text(TEAM)),
                                                     ('to (-10enemy..0neutral..10friend)', 3, _int(-1)), rows.END)),
                      ('Set Random Speech', (('Set Random Speech for Unit', rows.text('Kerr')), ('to', rows.text('Kerr_RF_C'))))),),
    },
}}
