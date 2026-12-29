"""Alpha 3.2 layer 15: the curtain's refusal latch releases when the world-map modal returns, so a LATER successful departure is covered.

Nov 24 playtest (Opus report F, ``poc/alpha32/opus/F_REPORT.md`` and its F6 follow-up): the Host's click at 03:45:11Z was refused (recorder
``reason 4, requested_mode 2``, which Opus report G identified as the click on the party's own marker at an empty map point, NOT Bunker Beta: a Bunker marker is mode 1; the latch
mechanism is the same for any refusal) and the Host then chose Bunker Alpha.  The curtain's ``evaluate`` remembers a refusal in ``D+0x8c`` so it is never raised over the native
refusal dialog (that dialog needs a click) and clears it only when the reconnect state ``J`` leaves 2.  The next, successful departure keeps ``J`` at 2 through
the Host's Bunker load, ``Game::End`` and the co-op menu/Host-dialog construction, so for those ~6 s the latch kept the curtain DOWN and the Host saw the menu
and the lobby (03:45:27-03:45:33Z).  Without a previous refusal the curtain raised at ``J==2`` (``World+0x7c9 == 0``) as designed.

The refusal dialog is created INSIDE the world-map modal (``campaign_recoverable_map.show_refusal`` parents it to the map window and consumes the click, so the modal
keeps running), and the map record ``A = 0x1561000`` is 2 exactly while that modal runs (``campaign_map_transition.admit`` writes 2 before the modal and 3 after it
returns; the cold-map copies do the same).  So the modal can only return after the dialog was dismissed and another selection was admitted.  This layer therefore
replaces the 20-byte block ``mov eax,[J]; cmp eax,2; je keep; mov [D+0x8c],0`` with a version that keeps the latch while ``[A] == 2`` (value 1 -> 2: "seen open after
this refusal"), releases it on the first evaluation after ``[A]`` leaves 2 (2 -> 0), and otherwise behaves exactly as before (a refusal that was never seen open still
releases when ``J`` leaves 2; a second refusal resets the latch to 1 through the unchanged counter test).  ``J==13``, the failure card and both watchdogs are outside the
block and unchanged; there is no timer and no new data word (``D+0x8c`` now takes the values 0, 1, 2 and is only ever compared with 0).
A refusal first sampled AFTER the modal has already returned (``[A] != 2`` at that evaluation) leaves the latch at 1 and keeps the previous behaviour (released only when ``J`` leaves 2):
no new behaviour, no worse than before.
"""
from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_hotfix_layer as hotfix
from tools import campaign_loading_curtain as curtain
from tools import campaign_map_transition as maps
from tools.campaign_session_lifecycle import offset

CURTAIN_BASE = 0x1632000
A = maps.DATA                                   # 0x1561000: 2 while the world-map modal runs, 3 after it returns
LATCH = curtain.DATA + 0x8c
J = curtain.J
# Literal constants: the launcher has no assembler, so nothing here may assemble the curtain page at import.  ``tests/test_curtain_refusal_release_layer.py``
# derives SITE / KEEP / OLD from the curtain page symbols and compares.
SITE = 0x16323ed                                # label ev_refusal_seen
KEEP = 0x1632401                                # label ev_refusal_keep
OLD = bytes.fromhex('a1c01d580183f802740ac7058c00540100000000')     # mov eax,[J] ; cmp eax,2 ; je keep ; mov dword ptr [D+0x8c],0
assert A == 0x1561000 and KEEP - SITE == len(OLD) == 20


def verify(raw):
    at = offset(raw, SITE, len(OLD))
    if raw[at:at + len(OLD)] != OLD:
        raise ValueError(f'Exact curtain refusal-latch block required at {SITE:#x}')
    at = offset(raw, KEEP, 5)
    if raw[at:at + 5] != bytes.fromhex('83f80d0f84'):           # cmp eax,13 ; je ev_native_fail
        raise ValueError('Exact curtain J==13 check required after the latch block')


def source():
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global release
release:
 cmp dword ptr [{LATCH:#x}],0
 je settled
 cmp dword ptr [{A:#x}],2
 jne map_closed
 mov dword ptr [{LATCH:#x}],2
 jmp settled
map_closed:
 cmp dword ptr [{LATCH:#x}],2
 jne settled
 mov dword ptr [{LATCH:#x}],0
settled:
 mov eax,[{J:#x}]
 cmp eax,2
 je back
 mov dword ptr [{LATCH:#x}],0
back:
 jmp {KEEP:#x}
'''


def build(address):
    machine, labels = emitter.assemble(source(), address, 'release')
    if len(machine) > hotfix.PAGE:
        raise ValueError('Bounded refusal-release page exceeded')
    return machine + bytes(hotfix.PAGE - len(machine)), labels


def plan(raw):
    verify(raw)
    machine, labels = build(hotfix.next_page_address(raw))
    return machine, [(SITE, b'\xe9' + hotfix.rel32(SITE, labels['release']) + b'\x90' * (len(OLD) - 5))]


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)


# Literal constant (the launcher has no assembler); verified against the layer in the tests.
HOOK_SPANS = ((0x16323ed, 20),)
