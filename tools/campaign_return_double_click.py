"""V1.2: the second click of a double click on CLOSE does not end the automatic return after a co-op game over.

``campaign_game_over_reload_screens`` marks every mouse button press after the CLOSE (``screens.CLICK``), and both its own steps and
``campaign_game_over_return`` then leave the screens to the player.  A double click on CLOSE presses a second time after the end screen
is gone: it lands on the same empty spot and ended the return (measured natively with 0.2 s and 1 s between the presses).

This layer chains in front of that mark at the GUI's button press (``0x726991``).  A press within ``REPEAT_PX`` of the noted press
stores the button as pressed, as the game does, but leaves no mark when either

* it comes within ``REPEAT_MS`` of the noted press, or
* the noted press was the CLOSE (at most ``CLOSE_MS`` before the end window closed, ``screens.AT``) and the window closed at most
  ``QUEUED_MS`` ago: while the game is taken down it reads no input, so the second press of a double click on CLOSE is only handled
  when the menu is there, 3 s and more later (measured natively).  Nothing stands at CLOSE's place on the screens that follow.

Every other press is noted and goes on unchanged, so a click anywhere else still ends the return.  A player who double-clicks a button
to take over does so with the first press.  The press event (ESI) holds the mouse position at +0xf and +0x13.

State ``campaign_alpha5_state.V12_SMALL`` (not saved), offsets below.
"""
from tools import campaign_alpha5_state as alpha5
from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_game_over_reload_screens as screens
from tools import campaign_hotfix_layer as hotfix
from tools.campaign_session_lifecycle import offset

B, STATE_BYTES = alpha5.V12_SMALL, 0x10
LAST_X, LAST_Y, LAST_TICK, SWALLOWED = 0, 4, 8, 12
REPEAT_MS, REPEAT_PX = 2000, 32
CLOSE_MS, QUEUED_MS = 5000, 10000
CLOSED_AT = screens.S + screens.AT
EVENT_X, EVENT_Y = 0xf, 0x13
SITE, SITE_BYTES = screens.PRESS_SITE, len(screens.PRESS_OLD)
TICK = screens.TICK
HOOK_SPANS = ((SITE, SITE_BYTES),)
CONTEXT = {
    0x727850: bytes.fromhex('8b542414' '8bc1' '8b4c2410'),                  # the press event's constructor ...
    0x727872: bytes.fromhex('8b4c2404' '6689500d'),                         # ... its position argument ...
    0x72787a: bytes.fromhex('8b11' '89500f' '8b4904' '894813'),             # ... stored at +0xf and +0x13
    screens.PRESS_NEXT: bytes.fromhex('8b8742010000'),
}


def previous(raw):
    """The mark's own hook (``campaign_game_over_reload_screens``), with every byte relied on proved."""
    for site, expected in CONTEXT.items():
        at = offset(raw, site, len(expected))
        if raw[at:at + len(expected)] != expected:
            raise ValueError(f'Exact stock bytes required at {site:#x}')
    at = offset(raw, SITE, SITE_BYTES)
    if raw[at] != 0xe9 or raw[at + 5:at + SITE_BYTES] != b'\x90' * (SITE_BYTES - 5):
        raise ValueError(f'Exact chained jump required at {SITE:#x}')
    target = hotfix.jump_target(raw, SITE)
    # the screens layer's press: the displaced store, its mark, back
    mark = (bytes.fromhex('c68090df8b0001' 'c605') + (screens.S + screens.CLICK).to_bytes(4, 'little') + b'\x01')
    at = offset(raw, target, len(mark))
    if raw[at:at + len(mark)] != mark:
        raise ValueError("The game over screens layer's button press is required in front")
    return target


def verify(raw):
    previous(raw)
    alpha5.verify_free(raw, B, STATE_BYTES)


def source(chained):
    w = lambda at: f'{B + at:#x}'
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global press
# the GUI's mouse button press: EAX = the button, ESI = the event.  No register and no flag changes.
press:
 pushfd
 pushad
 call dword ptr [{TICK:#x}]
 mov ebx,[esi+{EVENT_X:#x}]
 mov edi,[esi+{EVENT_Y:#x}]
 mov ecx,ebx
 sub ecx,[{w(LAST_X)}]
 add ecx,{REPEAT_PX}
 cmp ecx,{2 * REPEAT_PX}
 ja note
 mov ecx,edi
 sub ecx,[{w(LAST_Y)}]
 add ecx,{REPEAT_PX}
 cmp ecx,{2 * REPEAT_PX}
 ja note
 mov ecx,eax
 sub ecx,[{w(LAST_TICK)}]
 cmp ecx,{REPEAT_MS}
 jbe again
 mov ecx,[{CLOSED_AT:#x}]                    # was the noted press the CLOSE, and is its second press still queued?
 sub ecx,[{w(LAST_TICK)}]
 cmp ecx,{CLOSE_MS}
 ja note
 mov ecx,eax
 sub ecx,[{CLOSED_AT:#x}]
 cmp ecx,{QUEUED_MS}
 ja note
again:
 xor ecx,ecx                                 # ZF: no mark, and the noted press stays
 popad                                       # (keeps the flags)
 jz repeat
note:
 mov [{w(LAST_TICK)}],eax
 mov [{w(LAST_X)}],ebx
 mov [{w(LAST_Y)}],edi
 popad
 popfd
 jmp {chained:#x}
repeat:
 popfd
 mov byte ptr [eax+0x8bdf90],1
 pushfd
 inc dword ptr [{w(SWALLOWED)}]
 popfd
 jmp {screens.PRESS_NEXT:#x}
'''


def build(address, chained):
    machine, labels = emitter.assemble(source(chained), address, 'press')
    if len(machine) > hotfix.PAGE:
        raise ValueError('Bounded return double click page exceeded')
    return machine + bytes(hotfix.PAGE - len(machine)), labels


def plan(raw):
    verify(raw)
    machine, labels = build(hotfix.next_page_address(raw), previous(raw))
    return machine, [(SITE, b'\xe9' + hotfix.rel32(SITE, labels['press']) + b'\x90' * (SITE_BYTES - 5))]


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)
