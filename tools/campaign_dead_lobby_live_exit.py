"""Alpha 3.2 layer 36: the dead post-defeat lobby's Start / Ready really leaves to the Main Menu (layer 19 was attached to code that no longer runs).

Layer 19 (``campaign_dead_lobby_leave``) re-routes ``button_blocked`` at ``0xd1efd5``, the swallow exit of the Start (``0x484850``) and Ready (``0x484ae0``) stubs of
``campaign_load_delivery``.  In the unified image that page has a relocated twin at ``0x15be000`` (95 % identical): ``0xd1efa0`` and ``0xd1efb8`` are only ``jmp 0x15befa8`` /
``jmp 0x15befc0``, and the stubs that actually run end in their own swallow exit at ``0x15befdd`` (``popad; popfd; ret 4``).  The original exit at ``0xd1efd5`` is unreachable, so
layer 19 never executed.  Native confirmation on the installed build34 (2026-11-25, two Wine clients, ``~/claude/alpha32-native/evidence/b34/``): after a defeat both players are in the
stock lobby, the Host's Start and the Guest's Ready are swallowed (``button_blocks`` 0 -> 1 on each) and nothing happens: the lobby of the Nov 24 report, unchanged.  (Layer 31, which
needed the same page, patched both copies.)

This layer re-points the five bytes of the LIVE exit to a page that holds layer 19's own stub, assembled from the same source: co-op mode word 1, ``ECX`` a WGameSetup (vtable
``0x802e78``), campaign mode non-zero and reconnect state ``J <= 1`` run the native Leave Game body (``0x4849f0``); every other swallowed press is the original ``popad; popfd; ret 4``.
The frame is the same as at the original exit (``pushfd; pushad``, ``[esp+24]`` = the lobby object).  Layer 19's page and site stay byte for byte.
"""
from tools import campaign_dead_lobby_leave as leave
from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_hotfix_layer as hotfix
from tools.campaign_session_lifecycle import offset

SITE, OLD = 0x15befdd, bytes.fromhex('619dc20400')                  # the live button_blocked: popad ; popfd ; ret 4
START_STUB, READY_STUB, PERMIT = 0x15befa8, 0x15befc0, 0x15bef37
CONTEXT = {
    0x484850: bytes.fromhex('e94ba78900'),                          # Start: jmp 0xd1efa0
    0x484ae0: bytes.fromhex('e9d3a48900'),                          # Ready: jmp 0xd1efb8
    0xd1efa0: bytes.fromhex('e903008a00'),                          # ... which is only: jmp 0x15befa8
    0xd1efb8: bytes.fromhex('e903008a00'),                          # ... and: jmp 0x15befc0
    START_STUB: bytes.fromhex('9c60fce887ffffff85c07429'),          # pushfd ; pushad ; cld ; call permit ; test eax,eax ; je button_blocked
    READY_STUB: bytes.fromhex('9c60fce86fffffff85c07411619d'),      # pushfd ; pushad ; cld ; call permit ; test eax,eax ; je button_blocked ; popad ; popfd
    leave.LEAVE_GAME: bytes.fromhex('8b016a10ff5034c20400'),        # mov eax,[ecx] ; push 0x10 ; call [eax+0x34] ; ret 4
}
HOOK_SPANS = ((SITE, 5),)


def verify(raw):
    for address, expected in ((SITE, OLD), *CONTEXT.items()):
        at = offset(raw, address, len(expected))
        if raw[at:at + len(expected)] != expected:
            raise ValueError(f'Exact live Start/Ready stub bytes required at {address:#x}')


def build(address):
    machine, labels = emitter.assemble(leave.source(), address, 'blocked')
    if len(machine) > hotfix.PAGE:
        raise ValueError('Bounded dead-lobby page exceeded')
    return machine + bytes(hotfix.PAGE - len(machine)), labels


def plan(raw):
    verify(raw)
    machine, labels = build(hotfix.next_page_address(raw))
    return machine, [(SITE, b'\xe9' + hotfix.rel32(SITE, labels['blocked']))]


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)
