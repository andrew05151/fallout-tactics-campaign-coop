"""Alpha 4 layer 55: a new Bunker World forgets the previous Bunker's finished Recruits window.

Defect (native, 2026-11-28; the same stale record Alpha 3.1 cleared for Co-op Load, ``campaign_recruits_stale_state``): the
natural Recruits record ``M`` keeps state 4 (window finished) with the story epoch/admission pair of that conversation, and
a new window is refused only when the current pair equals it.  A warm return to a Bunker starts a new World in which the
story counters begin again, so the first recruiter conversation can carry the same pair: the Host refused its own window,
took the poison path and parked its game thread forever (``[0xd13300]==14``, world counter frozen).  The runtime-episode
reset that clears ``M`` does not run on a warm transition.

Rule: at the instruction that records a successfully started saved Bunker World (``0x155e1c5``, state 3 of the World-start
check), ``M+0..M+32`` (state and captured identity) are zeroed.  No Recruits window can be open in a World that is only now
starting.  Counters, rosters and campaign data are untouched.
"""
from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_hotfix_layer as hotfix
from tools.campaign_session_lifecycle import offset

SITE = 0x155e1c5                          # mov dword [0xd08000],3
SITE_SIZE = 10
BACK = SITE + SITE_SIZE                   # jmp (success exit)
STATE = 0xd08000
CAPTURE_STATE = 0xd12400                  # natural M (``campaign_recruits_natural.DATA``)
CLEARED_WORDS = 9                         # M+0 .. M+32, as layer 3
# Literal constants (the launcher has no assembler); verified against the layer in the tests.
HOOK_SPANS = ((SITE, SITE_SIZE),)
CONTEXT = (
    (0x155e1bd, bytes.fromhex('3b90eb020000' '750c' 'c7050080d00003000000' 'eb12')),
)


def verify(raw):
    for address, expected in CONTEXT:
        at = offset(raw, address, len(expected))
        if raw[at:at + len(expected)] != expected:
            raise ValueError(f'Exact Bunker World-start success write required at {address:#x}')   # refuses a second application


def source():
    clear = ''.join(f' mov dword ptr [{CAPTURE_STATE + 4 * i:#x}],0\n' for i in range(CLEARED_WORDS))
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global reset
reset:
{clear} mov dword ptr [{STATE:#x}],3
 jmp {BACK:#x}
'''


def build(address):
    machine, labels = emitter.assemble(source(), address, 'reset')
    if len(machine) > hotfix.PAGE:
        raise ValueError('Bounded Recruits World reset page exceeded')
    return machine + bytes(hotfix.PAGE - len(machine)), labels['reset']


def plan(raw):
    verify(raw)
    machine, entry = build(hotfix.next_page_address(raw))
    return machine, [(SITE, b'\xe9' + hotfix.rel32(SITE, entry) + b'\x90' * (SITE_SIZE - 5))]


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)
