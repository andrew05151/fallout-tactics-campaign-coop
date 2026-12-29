"""PREPARATION ONLY: Coldwater's disabled controller 17 holds units (three authored civilians).

The story roster validator refuses a non-AI controller that owns units; ``campaign_story_scenery`` exempts only controller
0.  Found natively (M10-M15 preparation): both games stopped at controller 17 and crashed at mission start.  One more page
in front of the accepted exemption: Coldwater's controller 17, of kind 0 and holding units, is skipped; every other story,
controller, kind and an empty record continue to the accepted page with every register as found (only flags change, which
the displaced pair also set).
"""
from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_hotfix_layer as hotfix
from tools import campaign_story_lobby as lobby
from tools import campaign_story_scenery as accepted
from tools.campaign_session_lifecycle import offset

SITE = accepted.SITE
HOOK_SPANS = accepted.HOOK_SPANS
STORY, CONTROLLER = 17, 17              # mission17 (Coldwater), 'Tier4_Civ_F'
KIND = 0x159                            # the controller record's kind word


def entry(raw):
    """The accepted Scenery exemption page the site currently enters."""
    at = offset(raw, SITE, 5)
    if raw[at] != 0xe9:
        raise ValueError('Exact story roster validator exemption required')
    return hotfix.jump_target(raw, SITE)


def verify(raw):
    page = entry(raw)
    expected, labels = emitter.assemble(accepted.source(), page, 'exempt')      # later layers share the page's tail
    at = offset(raw, page, len(expected))
    if labels['exempt'] != page or raw[at:at + len(expected)] != expected:
        raise ValueError('Exact accepted Scenery exemption page required')       # refuses a second application


def source(following):
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global exempt
# EBX = controller index, ESI = its record.
exempt:
 cmp ebx,{CONTROLLER}
 jne following
 cmp dword ptr [{lobby.STORY:#x}],{STORY}
 jne following
 cmp dword ptr [esi+{KIND:#x}],0
 jne following
 cmp dword ptr [esi+{accepted.UNIT_COUNT:#x}],0
 jne {accepted.NEXT_CONTROLLER:#x}
following:
 jmp {following:#x}
'''


def build(address, following):
    machine, labels = emitter.assemble(source(following), address, 'exempt')
    if len(machine) > hotfix.PAGE:
        raise ValueError('Bounded story exemption page exceeded')
    return machine + bytes(hotfix.PAGE - len(machine)), labels['exempt']


def plan(raw):
    verify(raw)
    machine, start = build(hotfix.next_page_address(raw), entry(raw))
    return machine, [(SITE, b'\xe9' + hotfix.rel32(SITE, start))]


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)
