"""Mission 22 (M17 Buena Vista): pinned script facts, forced speech and authoring corrections.

Plain data only (imports ``mission_fix_rows`` at most): ``mission_story_quests`` builds the ``Script`` rows from ``SCRIPTS``, the story
speech layer reads ``SPEECH`` (every authored forced-speech pair of the original map; the tests compare them with the original file)
and the two authoring engines merge ``FIXES`` into their own tables through ``mission_m1620_rows`` (nothing here is applied by this
file).  ``FIXES`` is {stem: {engine: {table name: rows}}} with the engines ``'m1015'`` (``mission_m1015_fixes``) and
``'authoring'`` (``mission_authoring_fixes``) and the table names and row shapes of those modules (see ``poc/missions16-20/FOUNDATION.md``
section "Correction interface").  Unofficial Patch ledger rows of this mission: UP-17a (debrief split), UP-17b (objective), UP-6a (shared rows), UR-17a/UR-17b (excluded).

Example (UP-17b, a bonus objective completed but never added; the engine appends the action after the anchor action that is already there):
    FIXES = {'mission22': {'m1015': {'APPENDED': (('<trigger name>', ('Add Objective', (('Objective', 4, rows.text('M22_OBJ_03')), rows.END)),
                                                   ('<an action the trigger holds>', (('<key>', rows.text('<raw>')),))),)}}}
"""
from tools import mission_fix_rows as rows        # noqa: F401  (text, END, tagged, change)

# Buena Vista's team 1 also holds three AI controllers (Grail_Squad 10, Grail_Squad_Lancelot 11, Ind_Percy 19): the Grail squad charges
# through ``Entrance_Zone`` in the opening scene and Percy stands in ``Percy_Zone``, so the team query of ``party_presence`` would start
# their ambushes by itself.  Every presence trigger below therefore stays a ``Quantity - Player`` query and gets a Guest twin
# (controller 38) under one flag per trigger: whichever squad arrives first fires the original or its twin, once for the party.
# All sixteen only wake AI controllers (``Player Move State - Stationary``) or toggle scenery (the Behemoth pen), so they must not run twice.
PRESENCE = (('Bridge1_Troops_Activate', 'Bridge1'), ('Trench2_Troops_Activate', 'Trench2'), ('Trench4_Troops_Activate', 'Trench4'),
            ('Entrance_Rob_Activate', 'Entrance'), ('Storage_Rob_Activate', 'Storage'), ('Vent1_Critter_Activate', 'Vent1'),
            ('Corridor_Rob_Activate', 'CorridorRobots'), ('Corridor_Percy_Activate', 'Percy'), ('RoofEnclosure_Rob_Activate', 'Enclosure'),
            ('Factory1_Rob_Activate', 'Factory1'), ('Factory2_Rob_Activate', 'Factory2'), ('Factory4_Rob_Activate', 'Factory4'),
            ('StorageSG_Rob_Activate', 'StorageSG'), ('TowerSG_Rob_Activate', 'TowerSG'), ('Factory3_SG_Activate', 'Factory3SG'),
            ('Pen_Behemoth_Activate', 'Behemoth'))

SCRIPTS = {
    'mission22': dict(
        awards={
            'Terminal_Alpha_CO': 31900,
            'Terminal_Sigma_CO': 31900,
            'OBJECTIVE 2 COMPLETE - All power nodes destroyed': 15000,
            'OBJECTIVE 1 COMPLETE - Reactor Shut Down': 30000,
            'SUCCESS - BOTH objectives complete - EXIT GRIDS ON': 35000,
        },
        exits=('CVAR_M22_COMPLETE', 'Mission_Complete'),
        guarded=tuple((trigger, 'COOP_BuenaVista_' + flag) for trigger, flag in PRESENCE),
        # ``Center View`` (Player 1) moves only the Host's camera: the opening scene and the reactor door are shown to the Guest too
        views=('CUT_SCENE', 'Terminal_Sigma_CO', 'Terminal_Sigma_Explode')),
}

SPEECH = {
    'mission22': (('GrailSquad_Lancelot', 'Bosleader_A_01_CO', 1),),
}

# Unofficial Patch bug fixes (our own rules; the patch's map is never used).
FIXES = {'mission22': {
    # UP-17a: the debrief is split on the robots' deaths, "fewer than 30" (comparison 0) and "more than 30" (comparison 1, 30..30); with exactly
    # 30 neither fires, the debrief never shows and the mission cannot end.  The second becomes "more than 29" (the patch's own value).  The
    # two triggers share one name, so the row says so (``Shared``): the one that holds the shipped value is changed.
    'm1015': {'CHANGES': (rows.change(rows.Shared('ADD_DEBRIEF_TOPIC_01'), 'Quantity - Team', 'has',
                                      bytes((1, 30, 0, 30, 0)), bytes((1, 29, 0, 29, 0)), group='conditions'),)},
    # UP-17b: "Destroy as many robots as possible" (M22_OBJ_03) is completed by a trigger but never added to the list.
    'authoring': {'AT_START': ('M22_OBJ_03',)},
}}
