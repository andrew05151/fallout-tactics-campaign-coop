"""Alpha 04 Hotfix 4 (A): a shared conversation releases when the pause it was admitted under has already ended.

The observer of a shared conversation is released only when ``cleanup_check`` passes.  It required the World pause counter
``[World+0x2db]`` and pause byte ``[World+0x2da]`` to be EXACTLY the values saved at admission (``D+28``, ``D+24``).  Those
saved values include any pausing screen that player had open (Character, Pip-Boy, game menu / Save: one level each), and
the conversation window replaces that screen.  After the close the counter is one LOWER than saved, the equality can never
hold, and 20 seconds later ``story_deadline`` ends both Games ("Shared dialogue could not recover safely").  Reproduced on
the exact Hotfix 3 image, both initiator directions (``poc/alpha4/ALPHA4_RELIABILITY_INVESTIGATION.md``).

Each copy of the check now waits only while this Game is MORE paused than at admission: the counter branch ``jne`` becomes
the signed ``jg``, the pause-byte branch ``jne`` becomes the unsigned ``ja``.  A conversation window that is still pausing,
or a pausing screen opened after admission, still holds the release.  Every other condition (no speech window, NPC
resolved, NPC in-speech bit restored, peer phase) is unchanged.

Seven copies: the Bunker record ``0xa45000`` and mission records ``0xb45000`` / ``0xc45000``, each in its live page and its
older page, and the Mission 1 record ``0x945000``.  In that last copy ``campaign_scripted_close`` had replaced the counter
compare with a jump to its own page, which picks the saved value (admission, or one below the depth at a scripted Done) and
returns to the same ``jne``; both choices keep their meaning under ``jg``.
"""
import struct

from tools import campaign_hotfix_layer as hotfix
from tools.campaign_session_lifecycle import offset

JNE, JG, JA = 0x75, 0x7f, 0x77
# (VA of ``mov eax,[ebp+0x2db]``, record base) of the six whole copies of the cleanup_check template.
COPIES = ((0xa4467c, 0xa45000), (0xb44575, 0xb45000), (0xc445c7, 0xc45000),
          (0x15565f2, 0xa45000), (0x15bc508, 0xb45000), (0x15d9508, 0xc45000))
SPLIT_ENTRY, SPLIT_HELPER = 0x94465c, 0x15700fb          # Mission 1 copy: jmp into campaign_scripted_close
SPLIT_COUNTER, SPLIT_BYTE = 0x944668, 0x944677           # its two branches
# The helper's two exits: ``mov eax,[ebp+0x2db]; cmp eax,[saved]; pop edx; jmp SPLIT_COUNTER``.
HELPER_EXITS = ((0x157019e, 0x1571018), (0x15701b0, 0x94501c))


def _expect(raw, address, expected):
    at = offset(raw, address, len(expected))
    if raw[at:at + len(expected)] != expected:
        raise ValueError(f'Exact cleanup_check instructions required at {address:#x}')


def sites(raw):
    """[(address, new opcode)] after verifying every copy byte for byte."""
    out = []
    for at, record in COPIES:
        head = b'\x8b\x85' + struct.pack('<I', 0x2db) + b'\x3b\x05' + struct.pack('<I', record + 28)
        tail = b'\x0f\xb6\x85' + struct.pack('<I', 0x2da) + b'\x3b\x05' + struct.pack('<I', record + 24)
        _expect(raw, at, head)
        _expect(raw, at + 12, bytes((JNE,)))
        _expect(raw, at + 14, tail)
        _expect(raw, at + 27, bytes((JNE,)))
        out += [(at + 12, JG), (at + 27, JA)]
    if hotfix.jump_target(raw, SPLIT_ENTRY) != SPLIT_HELPER:
        raise ValueError('Exact Mission 1 scripted-close entry required')
    _expect(raw, SPLIT_COUNTER, bytes((JNE,)))
    _expect(raw, SPLIT_COUNTER + 2, b'\x0f\xb6\x85' + struct.pack('<I', 0x2da) + b'\x3b\x05' + struct.pack('<I', 0x945018))
    _expect(raw, SPLIT_BYTE, bytes((JNE,)))
    for at, saved in HELPER_EXITS:
        _expect(raw, at, b'\x8b\x85' + struct.pack('<I', 0x2db) + b'\x3b\x05' + struct.pack('<I', saved) + b'\x5a')
        if hotfix.jump_target(raw, at + 13) != SPLIT_COUNTER:
            raise ValueError('Exact Mission 1 scripted-close return required')
    out += [(SPLIT_COUNTER, JG), (SPLIT_BYTE, JA)]
    return out


def _append(raw):
    out = bytearray(raw)
    for address, opcode in sites(raw):
        out[offset(raw, address, 1)] = opcode
    return bytes(out)


# Literal constants (the launcher has no assembler); verified against the layer in the tests.
HOOK_SPANS = tuple((at + d, 1) for at, _ in COPIES for d in (12, 27)) + ((SPLIT_COUNTER, 1), (SPLIT_BYTE, 1))
