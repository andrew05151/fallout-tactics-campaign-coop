"""Mission 21 (M16 Canyon City): pinned script facts, forced speech and authoring corrections.

Plain data only (imports ``mission_fix_rows`` at most): ``mission_story_quests`` builds the ``Script`` rows from ``SCRIPTS``, the story
speech layer reads ``SPEECH`` (every authored forced-speech pair of the original map; the tests compare them with the original file)
and the two authoring engines merge ``FIXES`` into their own tables through ``mission_m1620_rows`` (nothing here is applied by this
file).  ``FIXES`` is {stem: {engine: {table name: rows}}} with the engines ``'m1015'`` (``mission_m1015_fixes``) and
``'authoring'`` (``mission_authoring_fixes``) and the table names and row shapes of those modules (see ``poc/missions16-20/FOUNDATION.md``
section "Correction interface").  Unofficial Patch ledger rows of this mission: UP-16a (route), UP-16b (container), UP-16c (stray placement: excluded, see below).  Left empty by the foundation stream.

Example (UP-16a, the patrol route whose two points are both numbered 0; a tag as the original map spells it):
    FIXES = {'mission21': {'authoring': {'ROUTES': (('HoverPatrol1_WP', 'loop', 2),)}}}
Example (UP-16b, a container heavier than its Maximum Weight; selector (index, template, tag), key, shipped raw, corrected raw):
    FIXES = {'mission21': {'m1015': {'FIELD_VALUES': (((None, 'chest_01.ent', 'Chest_A'), 'Maximum Weight', struct.pack('<i', 50), struct.pack('<i', 80)),)}}}
"""
import struct

from tools import mission_fix_rows as rows        # noqa: F401  (text, END, tagged, change)

SCRIPTS = {
    'mission21': dict(
        awards={
            'CHECK - Node_All_Destroyed': 69750,
            'CHECK - Terminal_Alpha_Discovered': 13950,
            'CHECK - Terminal_Beta_Discovered': 13950,
            'CHECK - Terminal_Gamma_Discovered': 13950,
            'OBJECTIVE 2 COMPLETE - Terminal_All_Discovered': 13950,
        },
        exits=('CVAR_M21_COMPLETE', 'MISSION COMPLETE'),
        # [9] Node2_DoorTrap: the only Player 1 presence query of the map ("a soldier is alive in the Node 2 trap zone" locks the
        # door).  It is a one-shot (no ``Preserve trigger`` flag), so the single trigger asks the whole BOS team (team 1 holds only the
        # human controller in this map; checked against the original): either player's soldier arms the trap, once.
        party_presence=(('Node2_DoorTrap', 'BOS'),)),
}

SPEECH = {
    'mission21': (),
}

# Unofficial Patch corrections of this map (see ``poc/missions16-20/M16_CANYON_CITY.md``; each verified against the original bytes first).
FIXES = {'mission21': {
    'authoring': {
        # UP-16a: the hover patrol's two waypoints are both numbered 0 and both lead to a point 1 that does not exist, so the
        # patrol never walks; the second becomes point 1 and leads back to 0 (the engine's 'loop' rule, fail-closed on the shipped pair)
        'ROUTES': (('HoverPatrol1_WP', 'loop', 2),),
    },
    'm1015': {
        # UP-16b: the wooden chest of the Node 4 patrol (slot 665) starts with 113.5 of weight in a container that holds 100, so
        # nothing taken out could be put back; its Maximum Weight becomes 114 (the contents rounded up, the patch's own value)
        'FIELD_VALUES': (((665, 'chest_wooden_s.ent', 'Node4_Patrol'), 'Maximum Weight', struct.pack('<i', 100), struct.pack('<i', 114)),),
        # UP-16c (stray ladder rung): NOT shipped, no row.  The shared PLACEMENT_FLAGS rule reaches only a World that carries its tile table; a
        # saved mission World (<sgd>) holds none (the geometry loads from the map file), so a row is inert here (native saved World member,
        # tests/test_mission_m16_canyon_city.py), and with the flag byte set to 0xa1 in the map file itself the native game drew the basement
        # ladder pixel for pixel as before.  See the report, section 4.
    },
}}
