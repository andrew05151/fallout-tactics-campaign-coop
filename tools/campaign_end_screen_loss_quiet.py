"""Release V1: no "Connection to server was lost" box over a co-op end screen.

After a co-op defeat or victory both games show their own end screen with CLOSE.  Release V1's CLOSE leaves to the Main Menu
(``campaign_lobby_close_leaves``), so the Host's press ends the session while the Guest may still be looking at its own end
screen.  The Guest's stock connection-lost handler (``0x632080``) then opens "Connection to server was lost" over it, which
reads like a fault although the game is over.

The box is not the only thing to hold back: after it the handler closes the game or Client window (``vt+0x38(0x10)``),
and on an end screen that closes the end screen too.  So while this game shows a co-op end screen the handler does its
detach and returns: no box and no close.  The end screen stays until its own CLOSE, which then leaves to the Main Menu as
for a player who pressed first (``campaign_lobby_close_leaves``).

* ``0x6320a0`` (the handler's first instruction after its detach, before it builds the message): when the co-op end screen
  record (``campaign_coop_end_screen``: ``GAMEOVER+8``, the window it built, defeat or victory) names a window that still is
  a ``WMultiEndScreen``, go to the handler's own return (``0x632146``).  Otherwise the displaced load and on as before.
* ``0x637a40`` (the point every end screen of the Client's loop passes once its window has closed, chained in front of
  ``campaign_lobby_close_leaves``): the record is cleared, so it names a window only while that window is shown.

No new state: the record is the existing word, which until now kept the last window's address after it closed.  Sessions
lost before the end screen is up, in a film, a debrief or a Load, ordinary multiplayer and single player are unchanged.
"""
from tools import campaign_coop_end_screen as go
from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_hotfix_layer as hotfix
from tools import campaign_lobby_close_leaves as leaves
from tools.campaign_session_lifecycle import offset

RECORD = go.GAMEOVER + 8                        # the co-op end window being shown (0 otherwise)
WINDOW_VTABLE = 0x824ee0                        # WMultiEndScreen
GATE_SITE, GATE_BYTES, GATE_NEXT = 0x6320a0, bytes.fromhex('a144ea8200'), 0x6320a5     # mov eax,[0x82ea44]
HANDLER_RETURN = 0x632146                       # pop edi ; restore the exception chain ; add esp,0x18 ; ret
CLOSE_SITE, CLOSE_BYTES = leaves.SITE, len(leaves.OLD)
HOOK_SPANS = ((GATE_SITE, len(GATE_BYTES)), (CLOSE_SITE, CLOSE_BYTES))
CONTEXT = {
    0x632080: bytes.fromhex('6aff' '6870387e00' '64a100000000' '50' '64892500000000' '83ec0c' '57' '8bf9'),   # the frame the return undoes
    0x6320a5: bytes.fromhex('8d4c2404' '50' '68dc968a00'),                             # ... the message name "net_lostSession"
    0x632135: bytes.fromhex('8b0d84c38b00' '85c9' '7417' '8b11' '6a10' 'ff5238'),      # after the box: the close
    HANDLER_RETURN: bytes.fromhex('5f' '8b4c240c' '64890d00000000' '83c418' 'c3'),
    0x637a20: bytes.fromhex('8b10' '8bc8' '885c2430' 'ff522c'                          # the end window's modal run returns ...
                            '8b44240c' 'c605bcdd8b0000' '83c0f4' 'c605bedd8b0000'),    # ... then the flags, then CLOSE_SITE
    0x639c3f: bytes.fromhex('c74500') + WINDOW_VTABLE.to_bytes(4, 'little'),           # the constructor: mov [ebp],vtable
}


def entered(raw):
    """The end screen close page's entry, with every byte this layer relies on proved."""
    for site, expected in ((GATE_SITE, GATE_BYTES), *CONTEXT.items()):     # GATE_BYTES: a second application fails here
        at = offset(raw, site, len(expected))
        if raw[at:at + len(expected)] != expected:
            raise ValueError(f'Exact stock bytes required at {site:#x}')
    close_at = offset(raw, CLOSE_SITE, CLOSE_BYTES)
    if raw[close_at] != 0xe9 or raw[close_at + 5:close_at + CLOSE_BYTES] != b'\x90' * (CLOSE_BYTES - 5):
        raise ValueError(f'Exact end screen close jump required at {CLOSE_SITE:#x}')
    closed = hotfix.jump_target(raw, CLOSE_SITE)
    machine, labels = leaves.build(closed)
    at = offset(raw, closed, hotfix.PAGE)
    if labels['closed'] != closed or raw[at:at + hotfix.PAGE] != machine:
        raise ValueError('The exact end screen close page is required')
    # the record this layer reads is the one the end screen's page writes and compares
    screen = hotfix.jump_target(raw, go.ACTOR_SITE)
    _, labels = emitter.assemble(go.source(), 0x1000000, 'screen')
    page = screen - (labels['warrior_seen'] - labels['screen'])
    machine, _ = go.build(page)
    at = offset(raw, page, hotfix.PAGE)
    if raw[at:at + hotfix.PAGE] != machine:
        raise ValueError('Exact co-op end screen page required')
    return closed


def source(closed):
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global lost,end_closed
# 0x6320a0, after the handler's detach (EDI = the Client; EAX is free: the displaced instruction loads it).
lost:
 mov eax,ds:[{RECORD:#x}]
 test eax,eax
 jz stock
 cmp dword ptr [eax],{WINDOW_VTABLE:#x}
 jne stock
 jmp {HANDLER_RETURN:#x}
stock:
 mov eax,ds:[0x82ea44]
 jmp {GATE_NEXT:#x}

# 0x637a40: the end window has closed.  EAX is the caller's and stays.
end_closed:
 mov dword ptr ds:[{RECORD:#x}],0
 jmp {closed:#x}
'''


def build(address, closed):
    machine, labels = emitter.assemble(source(closed), address, 'lost')
    if len(machine) > hotfix.PAGE:
        raise ValueError('Bounded quiet page exceeded')
    return machine + bytes(hotfix.PAGE - len(machine)), labels


def plan(raw):
    closed = entered(raw)
    machine, labels = build(hotfix.next_page_address(raw), closed)
    return machine, [(GATE_SITE, b'\xe9' + hotfix.rel32(GATE_SITE, labels['lost'])),
                     (CLOSE_SITE, b'\xe9' + hotfix.rel32(CLOSE_SITE, labels['end_closed']) + b'\x90' * (CLOSE_BYTES - 5))]


def verify(raw):
    entered(raw)


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)
