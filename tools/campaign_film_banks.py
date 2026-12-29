"""M16-M20 preparation: the shared film hold has no film limit per session.

``campaign_cinematic_playback`` (the shared ``Play Bink Movie`` hold with the two skip votes) gives every film a bank of five values of the native ready byte
``Client+0x104``: generation ``g`` (``D+36``, 1..3) uses ``5g-1 .. 5g+3``, so three films use 4..18.  The generation never wrapped: the fourth film of one session is
refused with fault 2 and both Worlds stay held for good.  The count is cleared only when a session is left (New, Join, Load:
``campaign_session_lifecycle.RANGES``).  The stage-end slideshow of every Bunker counts, so one uninterrupted session from Bunker Delta to the Calculator plays
four films (end of stage 4, end of stage 5, the nuke, the victory film) and would stop at the last one.

Change: one compare.  ``cmp [D+36],3 ; jae exhausted`` becomes a call that starts again at generation 0 after the third film; the code that follows counts it up to 1
as for the first film of a session.

Why a bank may be used again.  A film starts only from state 0 with the own byte at native 1.  State 0 is reached only after BOTH games' DONE values of the film
before were seen (``release_ready``), so the latest value this game holds from the peer is of the film before (another bank: there are three), a later
conversation value (19 and more) or 1.  A value of the same bank would have to be three films old, while the peer's record is one that each newer record replaces
and that is sent on the guaranteed, ordered channel.  Two films never follow each other directly (a Bunker exit or a mission lies between them), so the
"a later film retires this one" branch of ``release_ready``, which compares by size, is not needed across the wrap: the peer passes native 1 in between and stays there.
"""
import struct

from tools import campaign_cinematic_playback as film
from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_hotfix_layer as hotfix
from tools.campaign_session_lifecycle import offset

GENERATION, BANKS = film.DATA + 36, 3
SITE = 0x15e9147                                   # cmp dword ptr [D+36],3 ; jae exhausted   (``begin_body``, unanimous-skip page)
COMPARE = b'\x83\x3d' + struct.pack('<I', GENERATION) + bytes([BANKS]) + b'\x0f\x83'
SITE_LENGTH = 13                                   # the compare (7) and its near branch (6)
HOOK_SPANS = ((SITE, SITE_LENGTH),)


def verify(raw):
    page = offset(raw, film.ADDRESS, 4096)
    found = raw[page:page + 4096]
    if found.count(COMPARE) != 1 or raw[offset(raw, SITE, len(COMPARE)):][:len(COMPARE)] != COMPARE:
        raise ValueError('Exact film generation bound required')             # also refuses a second application
    if found.count(b'\xff\x05' + struct.pack('<I', GENERATION)) != 1:
        raise ValueError('Exact film generation count required')


def source():
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global next_bank
# The flags and registers are free here: the original branch was the only reader and the next instruction loads EAX.
next_bank:
 cmp dword ptr [{GENERATION:#x}],{BANKS}
 jb next_bank_return
 mov dword ptr [{GENERATION:#x}],0
next_bank_return:
 ret
'''


def build(address):
    machine, labels = emitter.assemble(source(), address, 'next_bank')
    if len(machine) > hotfix.PAGE:
        raise ValueError('Bounded page exceeded')
    return machine + bytes(hotfix.PAGE - len(machine)), labels


def plan(raw):
    verify(raw)
    machine, labels = build(hotfix.next_page_address(raw))
    return machine, [(SITE, b'\xe8' + hotfix.rel32(SITE, labels['next_bank']) + b'\x90' * (SITE_LENGTH - 5))]


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)
