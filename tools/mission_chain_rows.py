"""M16-M20 preparation (stream C): the data rows of the two direct mission changes, in the shape of ``mission_m1015_fixes``.

The original Cheyenne Mountain (``mission24``, trigger [7]) and Vault 0 (``mission25``, trigger [5]) end with ``Goto Mission``.  The stock
action runs the mission ending (the export, ``0x6a2410``) straight from the script step, with no multiplayer test, and then closes the game a
second time (``CHAIN.md``).  The co-op copy replaces it by the two stock actions that make the same change through the accepted paths:

1. ``Set Mission State(<destination>, Visited)``: the first half of ``Goto`` (location state 2, which makes the marker selectable, and the entry in
   the known list).  The save keeps it as the location's ``State`` field, so the destination stays open after a quit and a Load.  The mission
   is not marked completed: that happens at its own end (a completed mission is entered in another mode, 3, by the stock marker entry).
2. ``End Mission(World Map)``, appended after it: the ordinary mission ending of every accepted story mission.

``campaign_direct_departure`` then moves the Host's party onto the destination marker and enters it.  The destination keys are the original ones
(``MISSION_NAME_20`` is Vault 0, ``mission25``; ``MISSION_NAME_21`` is the Calculator, ``mission26``).

Applied by the same applier as the M10-M15 table (``mission_m1015_fixes._script_edits``: the shipped value required, an already fired one-shot left
alone, a second application changes nothing).  These two rows are the stream's whole contribution to the per-mission files of the foundation.
"""
import struct


def _text(value):
    return struct.pack('<I', len(value)) + value.encode('latin1')


END = ('esbin', 11, bytes(4))
DESTINATIONS = {'mission24': 'MISSION_NAME_20', 'mission25': 'MISSION_NAME_21'}
TRIGGERS = {'mission24': 'MISSION_SUCESS - nuke detonated - EXP', 'mission25': 'MISSION END - All alive at exit grid (elevator)'}
# the action each trigger keeps in front of the appended ending, in the original and the corrected trigger (the applier's anchor)
ANCHORS = {'mission24': ('Complete Objective', (('Complete Objective', _text('M24_OBJ_02')),)),
           'mission25': ('Wait', (('blocking', b'\x01'), ('Duration (secs)', b'\x03\x00\x00\x00')))}


def _goto(stem):
    return ('Goto Mission', (('mission key', _text(DESTINATIONS[stem])),))


def _state(stem):
    return ('Set Mission State', (('Set Mission', 4, _text(DESTINATIONS[stem])), ('State', 9, _text('Visited')), END))


REPLACED_ACTIONS = {stem: ((TRIGGERS[stem],) + _goto(stem) + (_state(stem),),) for stem in DESTINATIONS}
APPENDED = {stem: ((TRIGGERS[stem], ('End Mission', (('Exit to', 9, _text('World Map')), END)), ANCHORS[stem]),) for stem in DESTINATIONS}


def _fixes(stem):
    return {'m1015': {'REPLACED_ACTIONS': REPLACED_ACTIONS[stem], 'APPENDED': APPENDED[stem]}}


# the rows in the shape of the foundation's per-mission files (``FIXES = {stem: {engine: {table: rows}}}``)
FIXES = {stem: _fixes(stem) for stem in DESTINATIONS}
