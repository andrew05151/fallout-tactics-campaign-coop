"""Alpha 4 layer: a new session starts with idle Mission 1-3 dialogue pages.

Human Beta 5 playtest 2026-11-29 (session 04:15Z): after the Host's protagonist died, a second New Campaign in the same
processes showed no briefing and left both maps held until the games were closed.  The shared-dialogue presentation of
Missions 1, 2 and 3 keeps its state in ``S = 0x945000 / 0xb45000 / 0xc45000``: after any conversation the page stays in
state 2, bound to that World and Game (``S+4``, ``S+8``), with the closing phase in ``S+0xb0`` (1 after a normal close).
The global runtime reset (the call at ``0x16063b8``) clears the Bunker page ``0xa45000`` but none of these.  Consequences
in a later campaign of the same process:

* the briefing readiness test (``campaign_briefing_present.ready``) requires ``S+0xb0 == 0`` while ``S == 2``: the client
  never reports ready, the Host never presents and both Worlds stay held until the 90 s cap (observed: the Guest sent
  READY with the flag clear for the whole second campaign);
* every dialogue admission requires ``S+4`` and ``S+8`` to be the current World and Game, so the shared conversation never
  opens again (observed on the Wine pair: the Elder answers with floating text only).

Under Wine the next World is allocated at the old address and the old page is partly retired by its tick, which hides the
briefing symptom; Windows allocates a different address (the same difference as the Guest's Bunker page,
``campaign_guest_transition_reset``).

This layer re-points the reset call to a stub that zeroes the first 0x400 bytes of the three pages (the presentation and
close-protocol words, including the conversation epoch both peers must agree on; the pages are zero-filled in the image, so
this is the state of a fresh process) and continues into the previous reset chain.  The words above 0x400 on those pages
(gate counters, friendly-transfer state) are not touched.  Composed before ``campaign_guest_transition_reset``, whose
automatic-Join call therefore runs the same chain on the Guest, keeping both games' pages and epochs in step.
"""
from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_hotfix_layer as hotfix
from tools.campaign_session_lifecycle import offset

SITE = 0x16063b8                                  # the global runtime reset's call of the interaction-reset chain
PAGES = (0x945000, 0xb45000, 0xc45000)
LENGTH = 0x400
HOOK_SPANS = ((SITE, 5),)


def verify(raw):
    at = offset(raw, SITE, 5)
    if raw[at] != 0xe8:
        raise ValueError(f'Exact reset-chain call required at {SITE:#x}')
    for page in PAGES:
        at = offset(raw, page, LENGTH)
        if raw[at:at + LENGTH] != bytes(LENGTH):
            raise ValueError(f'Zero-filled dialogue page required at {page:#x}')
    return hotfix.jump_target(raw, SITE)


def source(previous):
    clears = ''.join(f' mov edi,{page:#x}\n mov ecx,{LENGTH // 4}\n rep stosd\n' for page in PAGES)
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global reset
reset:
 pushfd
 pushad
 cld
 xor eax,eax
{clears} popad
 popfd
 jmp {previous:#x}
'''


def build(address, previous):
    machine, labels = emitter.assemble(source(previous), address, 'reset')
    if len(machine) > hotfix.PAGE:
        raise ValueError('Bounded page exceeded')
    return machine + bytes(hotfix.PAGE - len(machine)), labels


def plan(raw):
    previous = verify(raw)
    machine, labels = build(hotfix.next_page_address(raw), previous)
    return machine, [(SITE, b'\xe8' + hotfix.rel32(SITE, labels['reset']))]


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)
