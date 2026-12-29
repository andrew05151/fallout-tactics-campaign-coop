"""Release V1: ammunition modifiers are shown rounded to the nearest percent.

The item description turns each ammunition multiplier into a percentage with the C truncation routine ``0x7a2f18``, so the float
0.9 (89.999998 %) reads as "-11 %" where the item says -10 %.  The two display calls go to a routine that rounds to nearest (the
FPU's default mode) instead.  Display only: no game value changes.  One page.
"""
from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_hotfix_layer as hotfix
from tools.campaign_session_lifecycle import offset

TRUNCATE = 0x7a2f18
SITES = (0x46e415, 0x46e434)
HOOK_SPANS = tuple((site, 5) for site in SITES)

SOURCE = '''.intel_syntax noprefix
.section .text,"ax"
.global nearest
# As 0x7a2f18: pops ST0 into EDX:EAX.
nearest:
 sub esp,8
 fistp qword ptr [esp]
 pop eax
 pop edx
 ret
'''


def verify(raw):
    for site in SITES:
        if hotfix.jump_target(raw, site) != TRUNCATE:
            raise ValueError(f'The stock conversion call is required at {site:#x}')


def build(address):
    machine, labels = emitter.assemble(SOURCE, address, 'nearest')
    return machine + bytes(hotfix.PAGE - len(machine)), labels


def plan(raw):
    verify(raw)
    machine, labels = build(hotfix.next_page_address(raw))
    return machine, [(site, b'\xe8' + hotfix.rel32(site, labels['nearest'])) for site in SITES]


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)
