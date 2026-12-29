"""TEST BRANCH layer (story missions).  The Scenery exemption of step 3 as a tail layer (preparation branch,
``tools/campaign_story_scenery_gate``, native finding): every native story start has map units without a ``Player Index``
filed under controller 0, and the story-context roster validator refuses a non-AI controller that owns units, which
crashed both clients at mission start.  A controller 0 of kind 0 (disabled Scenery) **that holds units** is skipped; an
empty one, a kind-1 controller 0 and every other controller take the original path, so every existing check of an empty
record is kept (Sol, story port round 2).  Missions 2 and 3 own no such units, so their behaviour is unchanged.

The preparation wrote its trampoline into the validator page's zero tail; here the same instructions live in a new page.
"""
from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_hotfix_layer as hotfix
from tools.campaign_session_lifecycle import offset

SITE, DISPLACED = 0x15d32f6, bytes.fromhex('83fb017419')       # cmp ebx,1 ; je human
NEXT_CONTROLLER, HUMAN, CONTINUE = 0x15d35c9, 0x15d3314, 0x15d32fb
UNIT_COUNT = 0x4f                                              # the controller record's unit-list count
HOOK_SPANS = ((SITE, len(DISPLACED)),)


def verify(raw):
    at = offset(raw, SITE, len(DISPLACED))
    if raw[at:at + len(DISPLACED)] != DISPLACED:
        raise ValueError('Exact story roster validator player loop required')     # refuses a second application
    at = offset(raw, CONTINUE, 3)
    if raw[at:at + 3] != bytes.fromhex('83fb26'):                                # cmp ebx,38
        raise ValueError('Exact story roster validator continuation required')


def source():
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global exempt
# EBX = controller index, ESI = its record.  Only the flags are changed, which the displaced pair also set.
exempt:
 test ebx,ebx
 jnz original
 cmp dword ptr [esi+0x159],0
 jne original
 cmp dword ptr [esi+{UNIT_COUNT:#x}],0
 jne {NEXT_CONTROLLER:#x}
original:
 cmp ebx,1
 je {HUMAN:#x}
 jmp {CONTINUE:#x}
'''


def build(address):
    machine, labels = emitter.assemble(source(), address, 'exempt')
    if len(machine) > hotfix.PAGE:
        raise ValueError('Bounded Scenery exemption page exceeded')
    return machine + bytes(hotfix.PAGE - len(machine)), labels['exempt']


def plan(raw):
    verify(raw)
    machine, entry = build(hotfix.next_page_address(raw))
    return machine, [(SITE, b'\xe9' + hotfix.rel32(SITE, entry))]


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)
