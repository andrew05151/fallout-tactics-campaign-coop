"""Release V1: after CLOSE on a co-op game over, the Host's Load Campaign chooser and the Guest's Join Campaign screen open by themselves.

CLOSE leaves to the Main Menu (``campaign_lobby_close_leaves``).  To play again both players then press CO-OP CAMPAIGN and their submenu button;
this layer presses them.  It calls the menu's own handlers, so each does what a player's press does: the lifecycle reset, the Host's chooser and
the Guest's Join screen.  No save is chosen, no room is joined, and Back / Cancel lead where they lead today.

* **Arm** (``0x637a40``, the point every end screen of the Client's loop passes once its window has closed, chained in front of
  ``campaign_end_screen_loss_quiet``, which clears the record there).  Armed only in co-op, when the end screen record (``GAMEOVER+8``) names the
  window shown and its kind (``GAMEOVER+4``) is 1 (death) or 2 (authored failure).  A victory (3), a partner who left, a lost connection (no
  such window) and Solo or ordinary multiplayer arm nothing.  The role is the Client's own: Host when it owns a Server (``Client+0x248``).
* **Open** (``0x705370``, the main pump, chained).  Once the Main Menu that follows is up (``hs_wait_menu``'s test of
  ``campaign_seamless_load``: no game, no co-op mode, a Main Menu built since the CLOSE, no menu button pressed), the co-op submenu is opened
  (``open_menu``); on a later pass, with the submenu ready, the Host presses LOAD CAMPAIGN and the Guest JOIN CAMPAIGN.  The arm is spent before
  the press.
* **Cancel** (``0x726991``, the GUI's mouse button press).  Any button press after the CLOSE cancels, as does ``WAIT_MS`` without the screens
  and the player leaving the submenu.

State ``+0x84c..0x85f`` of the reserved block (not saved): +0 stage (0 idle, 1 waiting for the Main Menu, 2 for the submenu), +1 role (1 Host),
+2 a button was pressed, +3 screens opened, +4 the tick of the CLOSE, +8 Main Menus built by then, +12 menu buttons pressed by then, +16 arms.
"""
from tools import campaign_alpha5_state as alpha5
from tools import campaign_coop_end_screen as go
from tools import campaign_end_screen_loss_quiet as quiet
from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_hotfix_layer as hotfix
from tools.campaign_session_lifecycle import offset

S, STATE_BYTES = alpha5.BLOCK + 0x84c, 20
STAGE, ROLE, CLICK, OPENED, AT, MENUS, PRESSED, ARMS = 0, 1, 2, 3, 4, 8, 12, 16
WAIT_MS = 15000
# co-op menu words (campaign_coop_menu): +0 mode, +4 Main Menu entries built, +8 / +12 / +16 main menu buttons pressed, +24 the Main Menu
M = 0x948000
D = 0xd0e000                                # co-op submenu (campaign_coop_flow): +0 state (5 ready), +4 flow chosen, +8 the window
GAME, TICK, READABLE = 0x8bc384, 0x7fc14c, 0x15a286e
MAIN_MENU_VTABLE, SUBMENU_VTABLE = 0x82e060, 0x807868
OPEN_MENU, LOAD, JOIN = 0xd0d000, 0xd0d362, 0xd0d30c

CLOSE_SITE, CLOSE_BYTES = quiet.CLOSE_SITE, quiet.CLOSE_BYTES
PUMP_SITE, PUMP_BYTES = 0x705370, 8
PRESS_SITE, PRESS_OLD = 0x726991, bytes.fromhex('c68090df8b0001')   # mov byte [eax+0x8bdf90],1 (EAX = the button)
PRESS_NEXT = 0x726998
HOOK_SPANS = ((CLOSE_SITE, CLOSE_BYTES), (PUMP_SITE, PUMP_BYTES), (PRESS_SITE, len(PRESS_OLD)))
CONTEXT = {
    0x726980: bytes.fromhex('83ec2c' '33c0' '55' '56' '8b742438' '57' '8bf9' '8a460c'),   # the press handler: AL = the event's button
    PRESS_NEXT: bytes.fromhex('8b8742010000'),                                           # mov eax,[edi+0x142]
    0x637a20: bytes.fromhex('8b10' '8bc8' '885c2430' 'ff522c'                            # the end window's modal run returns, then
                            '8b44240c' 'c605bcdd8b0000' '83c0f4' 'c605bedd8b0000'),      # the flags, then CLOSE_SITE
    0x9470d8: bytes.fromhex('ff0504809400'),                  # a Main Menu's co-op entry built: inc dword [M+4]
    OPEN_MENU: bytes.fromhex('5589e583ec40'),                 # open_menu
    0xd0d00a: bytes.fromhex('c7050080940001000000' 'ff0508809400'),   # ... M = 1, inc [M+8]
    0xd0d1a8: bytes.fromhex('c70500e0d00005000000'),          # ... D+0 = 5
    LOAD: bytes.fromhex('e9fbbc8f00'),                        # the submenu's LOAD CAMPAIGN and JOIN CAMPAIGN handlers
    JOIN: bytes.fromhex('e937bd8f00'),
    READABLE: bytes.fromhex('51523d00000100'),
}


def previous(raw):
    """(the end screen close page's entry, the pump's next hook), with every byte this layer relies on proved."""
    for site, expected in ((PRESS_SITE, PRESS_OLD), *CONTEXT.items()):      # PRESS_OLD: a second application fails here
        at = offset(raw, site, len(expected))
        if raw[at:at + len(expected)] != expected:
            raise ValueError(f'Exact stock bytes required at {site:#x}')
    for site, size in ((CLOSE_SITE, CLOSE_BYTES), (PUMP_SITE, PUMP_BYTES)):
        at = offset(raw, site, size)
        if raw[at] != 0xe9 or raw[at + 5:at + size] != b'\x90' * (size - 5):
            raise ValueError(f'Exact chained jump required at {site:#x}')
    closed = hotfix.jump_target(raw, CLOSE_SITE)
    # campaign_end_screen_loss_quiet's page: the record is this layer's kind test, and it is cleared behind our arm
    page = closed & -hotfix.PAGE
    machine, labels = quiet.build(page, hotfix.jump_target(raw, closed + 10))
    at = offset(raw, page, hotfix.PAGE)
    if labels['end_closed'] != closed or raw[at:at + hotfix.PAGE] != machine:
        raise ValueError('The exact end screen close page is required')
    return closed, hotfix.jump_target(raw, PUMP_SITE)


def verify(raw):
    previous(raw)
    alpha5.verify_free(raw, S, STATE_BYTES)


def source(closed, pumped):
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global armed,pump,press
# 0x637a40: the end window has closed (ESI = the Client; EAX is the caller's).
armed:
 pushfd
 pushad
 cmp dword ptr [{M:#x}],1
 jne armed_done
 cmp dword ptr [{quiet.RECORD:#x}],0
 je armed_done
 mov eax,[{go.GAMEOVER + 4:#x}]
 dec eax
 cmp eax,1
 ja armed_done                          # only a death (1) and a failure (2)
 cmp dword ptr [esi+0x248],0
 setne byte ptr [{S + ROLE:#x}]
 mov byte ptr [{S + CLICK:#x}],0
 call [{TICK:#x}]
 mov [{S + AT:#x}],eax
 mov eax,[{M + 4:#x}]
 mov [{S + MENUS:#x}],eax
 call buttons
 mov [{S + PRESSED:#x}],eax
 inc dword ptr [{S + ARMS:#x}]
 mov byte ptr [{S + STAGE:#x}],1
armed_done:
 popad
 popfd
 jmp {closed:#x}

# the GUI's mouse button press: nothing but the displaced store and one mark (no register, no flag changes)
press:
 mov byte ptr [eax+0x8bdf90],1
 mov byte ptr [{S + CLICK:#x}],1
 jmp {PRESS_NEXT:#x}

buttons:                                # EAX = the main menu's co-op, single player and multiplayer presses
 mov eax,[{M + 8:#x}]
 add eax,[{M + 12:#x}]
 add eax,[{M + 16:#x}]
 ret

pump:
 pushfd
 cmp byte ptr [{S + STAGE:#x}],0
 jne pump_armed
 popfd
 jmp {pumped:#x}
pump_armed:
 pushad
 mov ebp,esp
 sub esp,544
 and esp,-16
 fxsave [esp]
 fninit
 fldcw [esp]
 cld
 push ebp
 call poll
 pop ebp
 fxrstor [esp]
 mov esp,ebp
 popad
 popfd
 jmp {pumped:#x}

poll:
 cmp byte ptr [{S + CLICK:#x}],0
 jne cancel
 call [{TICK:#x}]
 sub eax,[{S + AT:#x}]
 cmp eax,{WAIT_MS}
 ja cancel
 cmp byte ptr [{S + STAGE:#x}],1
 jne submenu
 cmp dword ptr [{GAME:#x}],0
 jne waiting
 cmp dword ptr [{M:#x}],0
 jne waiting
 mov eax,[{M + 4:#x}]
 cmp eax,[{S + MENUS:#x}]
 jbe waiting
 call buttons
 cmp eax,[{S + PRESSED:#x}]
 jne cancel
 mov eax,[{M + 24:#x}]
 mov edx,0x124
 call {READABLE:#x}
 test eax,eax
 jz waiting
 mov ecx,[{M + 24:#x}]
 cmp dword ptr [ecx],{MAIN_MENU_VTABLE:#x}
 jne waiting
 mov byte ptr [{S + STAGE:#x}],2
 push 0
 call {OPEN_MENU:#x}
waiting:
 ret
submenu:
 cmp dword ptr [{M:#x}],1
 jne cancel                             # left the submenu
 cmp dword ptr [{D:#x}],5
 jne waiting
 cmp dword ptr [{D + 4:#x}],0
 jne cancel
 call buttons
 mov edx,[{S + PRESSED:#x}]
 inc edx                                # our own open_menu counted one
 cmp eax,edx
 jne cancel
 mov eax,[{D + 8:#x}]
 mov edx,0xfa
 call {READABLE:#x}
 test eax,eax
 jz waiting
 mov ecx,[{D + 8:#x}]
 cmp dword ptr [ecx],{SUBMENU_VTABLE:#x}
 jne waiting
 mov byte ptr [{S + STAGE:#x}],0        # spent before the press: the screens run their own pumps
 inc byte ptr [{S + OPENED:#x}]
 mov eax,{LOAD:#x}
 cmp byte ptr [{S + ROLE:#x}],0
 jne opened
 mov eax,{JOIN:#x}
opened:
 push 0
 call eax                               # ECX = the submenu, as its own button calls it (ret 4)
 ret
cancel:
 mov byte ptr [{S + STAGE:#x}],0
 ret
'''


def build(address, closed, pumped):
    machine, labels = emitter.assemble(source(closed, pumped), address, 'armed')
    if len(machine) > hotfix.PAGE:
        raise ValueError('Bounded game over screens page exceeded')
    return machine + bytes(hotfix.PAGE - len(machine)), labels


def plan(raw):
    verify(raw)
    closed, pumped = previous(raw)
    machine, labels = build(hotfix.next_page_address(raw), closed, pumped)

    def jump(site, label, size):
        return site, b'\xe9' + hotfix.rel32(site, labels[label]) + b'\x90' * (size - 5)

    return machine, [jump(CLOSE_SITE, 'armed', CLOSE_BYTES), jump(PUMP_SITE, 'pump', PUMP_BYTES),
                     jump(PRESS_SITE, 'press', len(PRESS_OLD))]


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)
