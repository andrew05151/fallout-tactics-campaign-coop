"""Missions 25 and 26 (M20 Vault 0 and the Calculator): pinned script facts, forced speech and authoring corrections.

Plain data only (imports ``mission_fix_rows`` at most): ``mission_story_quests`` builds the ``Script`` rows from ``SCRIPTS``, the story
speech layer reads ``SPEECH`` (every authored forced-speech pair of the original map; the tests compare them with the original file)
and the two authoring engines merge ``FIXES`` into their own tables through ``mission_m1620_rows`` (nothing here is applied by this
file).  ``FIXES`` is {stem: {engine: {table name: rows}}} with the engines ``'m1015'`` (``mission_m1015_fixes``) and
``'authoring'`` (``mission_authoring_fixes``) and the table names and row shapes of those modules (see ``poc/missions16-20/FOUNDATION.md``
section "Correction interface").  Unofficial Patch ledger rows of this mission: UP-20a (objective), UP-20b (Maximus), UR-20, UR-26.  Left empty by the foundation stream.

Example (UP-20a, an objective that is never completed; the engine appends the action after an anchor action of the trigger):
    FIXES = {'mission25': {'m1015': {'APPENDED': (('<trigger name>', ('Complete Objective', (('Complete Objective', 9, rows.text('M25_OBJ_01')), rows.END)),
                                                   ('<an action the trigger holds>', (('<key>', rows.text('<raw>')),))),)}}}
Unresolvable in the original: mission25 ``humanoid_broken`` forces the speech node ``Heroy_B``, which the map does not contain (the engine
speaks nothing); it is listed in ``UNRESOLVED_SPEECH``, not in ``SPEECH``.
"""
from tools import mission_fix_rows as rows        # noqa: F401  (text, END, tagged, change)
from tools import mission_chain_rows as chain     # stream C's rows of the direct mission change (stdlib only)

SCRIPTS = {
    'mission25': dict(
        awards={
            'Terminal 03 accessed': 23975,
            'Head Terminal - Has Head': 23975,
            'EVENT - Activate All Generators': 191800,
        },
        exits=('CVAR_M25_COMPLETE', 'MISSION END - All alive at exit grid (elevator)'),
        # The three zone-arrival one-shots ask Player 1 alone.  Team 'BOS' holds only the two humans in this map (the only
        # ``Change Team ... BOS`` moves controller 2, which owns no unit), so the team query is the party.
        party_presence=(('Enter Corridor', 'BOS'), ('Enter Security Zone', 'BOS'), ('EVENT - Enter Powerplant', 'BOS')),
        # The dental terminal's "no head" refusal asks whether Player 1's soldiers at the terminal hold the head; with the head in the
        # Guest's hand it would refuse the Host.  It must ask the Guest too (both none); the "has head" trigger relies on this one
        # having reset the terminal first, so it needs no change.
        party_lost=('Head Terminal - No Head',),
        views=('EXTRA_DENT SWITCH OPEN DOOR',)),        # ``Center View`` (Player 1): the opened door is shown to the Guest too
    'mission26': dict(
        awards={
        },
        exits=(),
        # "Enter first/second time" are one-shots on Player 1's presence; team 'Bos' holds only the two humans (the General is
        # moved to 'Converted General').  The second one also asks that no Brains remain: a team query of its own, left alone.
        party_presence=(('CALCULATOR - Enter First Time', 'Bos'), ('CALCULATOR - Enter Second Time', 'Bos')),
        # The party sees the General: a Guest copy under one shared flag, so the first sighting by either squad speaks once.
        guarded=(('GENERAL - Sees Players', 'COOP_Calculator_General_Seen'),),
        # ``Center View`` (Player 1): the opened doors, the Brain Extractor and the Calculator's end are shown to the Guest too
        views=('BRAIN DEATH - ALL MINOR BRAINS', 'BRAIN DEATH - A - Artist', 'BRAIN DEATH - B - Scientist', 'BRAIN DEATH - ALL MAJOR BRAINS',
               'BRAIN EXTRACTOR - Activated by Player', 'BRAIN EXTRACTOR - Activated by General',
               'VICTORY - CALCULATOR DIES (Killed By Player)', 'VICTORY - CALCULATOR DIES (Timer Expires)')),
}

SPEECH = {
    'mission25': (('door_powerplant', 'Dental_A', 1), ('door_powerplant', 'Dental_B', 1), ('terminal_01', 'Terminal_B', 1), ('terminal_02', 'Terminal_C', 1), ('terminal_04', 'Terminal_D', 1)),
    'mission26': (('BRAIN A', 'Brain_Artist_W', 1), ('BRAIN B', 'Brain_Scientist_W', 1), ('BRAIN C', 'Brain_Politician_W', 1), ('Calculator', 'Calculator_A', 1), ('Calculator', 'Calculator_B', 1), ('Calculator', 'Calculator_F', 1), ('Calculator', 'Calculator_G', 1), ('Calculator', 'Calculator_H', 1), ('brain_actor', 'Brain_Actor_W', 1), ('brain_designer', 'Brain_GamesDesigner_W', 1), ('brain_doctor', 'Brain_Doctor_W', 1), ('brain_evangelist', 'Brain_Evangelist_W', 1), ('brain_lawyer', 'Brain_Lawyer_W', 1), ('general', 'General_A00_W', 1), ('general', 'General_B00_W', 1), ('general', 'General_C00_W', 1), ('general', 'General_D00_W', 1)),
}
UNRESOLVED_SPEECH = {'mission25': (('humanoid_broken', 'Heroy_B'),)}

# --- Party item queries of the General's near-death triggers (mission26 [5], [6], [7]) -------------------------------------------------
# They ask whether Player 1 carries the locket / the letter: ``has`` > 0 for "carries", none for "does not".  With the item in the Guest's
# pack the Host alone sees none.  The same query asked of the whole team ``Bos`` (the two humans; the General moves to 'Converted General')
# answers for the party: any soldier carries it / no soldier does.  ``Quantity - Team`` over ``ItemsTagged`` is the form the original
# authors use for the party's parts and papers (Junction City, Osceola).  Every other property of the operation is kept byte for byte.
HAS_ONE = b'\x01\x00\x00\x00\x00'            # the shipped ``has``: more than 0
TEAM = 'Bos'


def _party_item(trigger, item, has):
    props = (('Team', 9, rows.text(TEAM)),) + ((('has', 18, HAS_ONE),) if has else ()) + (('type', rows.TYPE, rows.tagged(item)), rows.END)
    return (trigger, 'Quantity - Player', 'type', rows.tagged(item), ('Quantity - Team', props))


PARTY_ITEMS = (_party_item('GENERAL - Near Death - No items', 'mis23_locket', False),
               _party_item('GENERAL - Near Death - No items', 'm12_generalsLetter', False),
               _party_item('GENERAL - Near Death - Has Locket', 'mis23_locket', True),
               _party_item('GENERAL - Near Death - Has Locket', 'm12_generalsLetter', False),
               _party_item('GENERAL - Near Death - Has Letter', 'm12_generalsLetter', True))

# --- Unofficial Patch rows ------------------------------------------------------------------------------------------------------------
# UP-20a: the only objective is never ticked.  The patch completes it when the exit opens: the trigger that opens the exit grids.  (Never in
# "MISSION END", which ends in ``End Mission``: the engine appends at the end of an action list.)
UP_20A = (('VICTORY CONDITIONS - Use Elevator, Generators On', ('Complete Objective', (('Complete Objective', 9, rows.text('M25_OBJ_01')), rows.END)),
           ('Toggle Exit Grids', (('Exit Grids On', b'\x01'),))),)

# UP-20b: Lord Maximus's six random lines all name ``M25_Maximus_C00`` (the shipped speech file gives seven different lines that one key).  Slots
# 1-5 name ``C01`` .. ``C05``; the install carries the speech file with those keys (``mission_m20_locale``, generated from the user's own archive).
# The seventh line has no slot in a six-line node: written, not used.
UP_20B = (('Maximus_B00_F', tuple((slot, 'M25_Maximus_C00', 'M25_Maximus_C%02d' % slot) for slot in range(1, 6))),)

# Authoring corrections by engine and table.  Stream C's rows (the direct mission change) come first; the tables merge, never replace.
FIXES = {'mission25': {'m1015': {'REPLACED_ACTIONS': chain.FIXES['mission25']['m1015']['REPLACED_ACTIONS'],
                                 'APPENDED': chain.FIXES['mission25']['m1015']['APPENDED'] + UP_20A},
                       'authoring': {'SPEECH_SWAPS': UP_20B}},
         'mission26': {'authoring': {'REPLACED_CONDITIONS': PARTY_ITEMS}}}
