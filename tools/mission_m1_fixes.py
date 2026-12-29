"""Two authoring defects of Brahmin Wood (Mission 1), corrected in the co-op New Campaign maps (Alpha 04 Track A).

Mission 1's World does not pass through the launcher's script corrections: the game opens the installed co-op map directly.  The installer
therefore applies this module last, to the maps the existing builders produce (those builders and their pins are unchanged).

* The two "Tribals Spoken To After" triggers (Elder, Tribal and Junkie speech once the raider leader is dead; with no tribals lost the
  Elder also hands over a detonator) test ``M01_Prisoners_All_Alive``, which nothing sets.  The map records a lost prisoner as
  ``M01_Tribals_Attacked = T``, which its other speech and debrief triggers read.
* Both "Tribals lost" debriefs name ``MISSION_01_DEBREIF_B02``; the text is ``MISSION_01_DEBRIEF_B02``.

Not applied to the Co-op Load alias map (it only supplies terrain; a saved World owns its scripts), so a Mission 1 already in progress keeps
its saved triggers.  Defects identified with the Unofficial Patch as a reference and verified against the original files; the
implementation is our own.
"""
import struct

from tools import mission_authoring_fixes as authoring
from tools import mission_freeport_continuation as f
from tools import mission_freeport_quests as q
from tools import mission_mode_probe as mode
from tools import mission_preservation as m
from tools import mission_story_quests as sq

UNSET, LOST = 'M01_Prisoners_All_Alive', 'M01_Tribals_Attacked'
# trigger -> (shipped value of the unset variable, value of the lost-prisoner variable that means the same)
SPEECH = (('SPEECH - Tribals Spoken To After, Prisoners All Alive', 'T', 'F'),
          ('SPEECH - Tribals Spoken To After, Prisoners Lost', 'F', 'T'))
KEY_OPERATION, WRONG_KEY, KEY = 'Add text to Debrief text list', 'MISSION_01_DEBREIF_B02', 'MISSION_01_DEBRIEF_B02'
KEY_USES = 2


def _raw(value):
    return struct.pack('<I', len(value)) + value.encode('latin1')


def apply(raw):
    """The corrected ``.mis`` bytes.  A map that does not hold exactly the shipped operations is refused."""
    before = m.parse(raw)
    payload = before.payload
    triggers = q.triggers(before, remaining=True)
    edits = []
    for name, shipped, value in SPEECH:
        found = [t for t in triggers if t.name == name]
        wrong = [op for t in found for op in t.conditions
                 if op.name == 'Variable' and op.table.fields['Variable'].raw == _raw(UNSET)
                 and op.table.fields['is Value'].raw == _raw(shipped)]
        if len(found) != 1 or len(wrong) != 1:
            raise ValueError('Shipped Brahmin Wood speech condition required: ' + name)
        kinds = wrong[0].table.fields
        new = (('Variable', kinds['Variable'].kind, _raw(LOST)), ('is Value', kinds['is Value'].kind, _raw(value)))
        edits.append((wrong[0].start, wrong[0].table.end, authoring._changed_operation(payload, wrong[0], new)))
    keys = [op for t in triggers for op in t.actions
            if op.name == KEY_OPERATION and op.table.fields['Keyname'].raw == _raw(WRONG_KEY)]
    if len(keys) != KEY_USES:
        raise ValueError('Shipped Brahmin Wood debrief key required')
    for op in keys:
        new = (('Keyname', op.table.fields['Keyname'].kind, _raw(KEY)),)
        edits.append((op.start, op.table.end, authoring._changed_operation(payload, op, new)))
    payload = f.replace(payload, edits)
    result = before.header[:-8] + struct.pack('<II', len(payload), len(payload)) + mode._stored_zlib(payload)
    after = m.parse(result)
    if after.payload != payload or len(q.triggers(after, remaining=True)) != len(triggers):
        raise ValueError('Corrected Brahmin Wood map does not parse back')
    return result
