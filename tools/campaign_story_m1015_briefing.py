"""M10-M15 preparation layer: the Guest arms the shared briefing again after its automatic reconnect.

The accepted briefing layer announces a new story World to the Host only when its address differs from the last one it
armed (``B+0x190``).  Nothing clears that word between missions, and Wine allocates the next World at the old address, so
travelling straight from one story mission to the next showed no briefing: the Host waited for a READY that never came and
dropped its token (found natively, Great Bend -> Coldwater; Sol High review).  That breaks the shared-blocking requirement.

The automatic Join (``campaign_guest_transition_reset``) runs after the Guest's previous session is retired, so no briefing
can be live there.  This layer re-points that stub's call of the reset chain to a page that clears the one word and
continues into the same chain (``campaign_transition_reset_chain``; a later layer on the global reset must keep both).  A player's own Join, the Host and every other reset are unchanged.
"""
from tools import campaign_briefing_present as briefing
from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_guest_transition_reset as guest
from tools import campaign_hotfix_layer as hotfix
from tools import campaign_transition_reset_chain as transition
from tools.campaign_session_lifecycle import offset

ARMED_WORLD = briefing.B + 0x190
SITE = transition.GUEST_CALL                    # the Guest automatic-Join stub's call of the reset chain
HOOK_SPANS = ((SITE, 5),)


def _page(raw, address, expected, message):
    at = offset(raw, address, hotfix.PAGE)
    if raw[at:at + hotfix.PAGE] != expected:
        raise ValueError(message)


def verify(raw):
    """The reset chain the Guest's stub calls today; both pages byte-verified (which also refuses a second application)."""
    chain = hotfix.jump_target(raw, SITE)
    page = chain & ~0xfff
    at = offset(raw, page, hotfix.PAGE)
    leave = raw[at:at + hotfix.PAGE].find(b'\x58\xe9') + 1              # pop eax ; jmp: later layers re-point this jump
    if leave < 1:
        raise ValueError('Exact current transition reset chain required behind the Guest stub')
    machine, labels = transition.build(page, hotfix.jump_target(raw, page + leave))
    if labels['transition'] != chain:
        raise ValueError('Exact current transition reset chain required behind the Guest stub')
    _page(raw, page, machine, 'Exact unchanged transition reset page required')
    stub = hotfix.jump_target(raw, guest.SITE)
    machine, labels = guest.build(stub & ~0xfff, chain)
    if labels['automatic'] != stub:
        raise ValueError('Exact Guest automatic-Join stub required')
    _page(raw, stub & ~0xfff, machine, 'Exact unchanged Guest automatic-Join page required')
    return chain


def source(chain):
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global forget
forget:
 mov dword ptr [{ARMED_WORLD:#x}],0
 jmp {chain:#x}
'''


def build(address, chain):
    machine, labels = emitter.assemble(source(chain), address, 'forget')
    if len(machine) > hotfix.PAGE:
        raise ValueError('Bounded page exceeded')
    return machine + bytes(hotfix.PAGE - len(machine)), labels


def plan(raw):
    chain = verify(raw)
    machine, labels = build(hotfix.next_page_address(raw), chain)
    return machine, [(SITE, b'\xe8' + hotfix.rel32(SITE, labels['forget']))]


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)
