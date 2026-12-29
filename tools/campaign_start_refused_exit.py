"""Release V1: a co-op mission that cannot start leaves to the main menu in the ordinary way and says why.

Both players' games load a mission on their own; the first one waits in the CONNECTING list.  When the partner's game is lost meanwhile,
DirectPlay reports it after about 28 s and the original starts the mission with the players who are left.  Our roster check refuses that: a co-op
World belongs to both squads.  The original then throws "Failed to start mission" (``0x63762d``).  The throw unwinds the running game screen
(GameMain) without ending it; the shell's handler builds the main menu and shows the text in a box, and inside the box the timers of the
abandoned game screen read the World that the menu deleted: page faults at ``0x4e0848`` and, behind that, ``0x640b40`` (native Wine, 2026-12-24,
every time).

Now, in co-op while the game screen runs, the refused start throws nothing:

1. ``failed`` (``0x637622``) notes it and returns from the start routine as after a start;
2. ``update`` (front of the ``0x4fbf8e`` chain) keeps the World from running until this game screen has ended, through the stock early exit;
3. ``screen``: two timers of that game screen find none meanwhile, their own first question: the one the start's caller arms to centre the view on the
   first soldier (``0x632b90``, after 1 ms) and the CONNECTING list's (``0x640ad0``, every second).  Both read what the menu has deleted
   (``0x632bc8``, ``0x640b40``) when they come between 4 and the screen's end, about 70 ms;
4. ``pump`` (main pump) ends a pending co-op transition (``J`` 2..10 -> 0, as ``campaign_world_map_quit_disarm`` does: a safeguard, the loading
   curtain would stay over the main menu and swallow every click; in every native run ``J`` was 1 by then; the next New, Load or Join clears the
   rest) and builds the main menu as the stock EXIT TO MAIN does, with nothing of the network code on the stack; the game screen ends by itself,
   as after ``campaign_seamless_load``'s exit;
5. once the screen is gone and the new main menu stands untouched (no button of it pressed), its own message box gives the reason.

Before a game screen exists, outside co-op, and for every other error of the start routine the original's handling stays.

State (``campaign_alpha5_state.V1_START``): ``+0`` 0 idle, 1 refused, 2 menu built; ``+4`` tick; ``+8`` main menus built before; ``+0xc`` the game
screen; ``+0x10`` 1 = the partner is gone; ``+0x14`` starts refused this way; ``+0x18`` messages shown; ``+0x1c`` main menu presses when the menu was built.
"""
from tools import campaign_alpha5_state as state
from tools import campaign_blocking_message_ack as message
from tools import campaign_coop_flow as flow
from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_hotfix_layer as hotfix
from tools.campaign_session_lifecycle import offset

COOP, WORLD, GAME, TICK = 0x948000, 0x8bc564, 0x8bc384, 0x7fc14c
M = COOP                                         # campaign_coop_flow: +0 the co-op menu is in use, +4 main menus built, +24 the newest
S, STATE_BYTES = state.V1_START, 0x20
J = 0x1581dc0                                    # campaign_entry_reconnect.DATA: 2..10 = a co-op transition is running
FAILED_SITE, FAILED_OLD = 0x637622, bytes.fromhex('8b1544ea8200')     # mov edx,[LOCALE] ; the throw of "mission_start" follows
FAILED_NEXT, STARTED = 0x637628, 0x637662        # the throw ; the routine's normal end
CONTEXT = ((0x63761e, bytes.fromhex('84c07540')), (FAILED_NEXT, bytes.fromhex('8d4c24205268')),
           (STARTED, bytes.fromhex('8b4c2440c686f401000001')))
SCREEN_OLD = bytes.fromhex('a184c38b00')          # mov eax,[GAME] ; 0 leaves the routine
SCREEN_SITES = {0x632b90: bytes.fromhex('83ec08'), 0x640ae8: bytes.fromhex('53565733f6')}      # timer: the bytes that follow
UPDATE_SITE, UPDATE_LEAVE = 0x4fbf8e, 0x4fc178   # pop edi ; pop esi ; pop ebx ; ret 0x10
PUMP_SITE = 0x705370
NEW, MENU, MENU_BYTES, ROOT, MENU_VTABLE = 0x6c4dd0, 0x6bff50, 0x124, 0x8bddb8, 0x82e060
STRING_NEW, MESSAGE_BOX, LOCALE, READABLE = 0x6c8bf0, 0x65f900, 0x82ea44, message.READABLE
WAIT_MS = 15000                                  # for the game screen's end; later only the message is dropped
TEXT = {'gone': 'The mission did not start: the other player is no longer in the game. Your saves are unchanged. '
                'Load your campaign again and let your partner join.',
        'other': 'The mission could not be started. Your saves are unchanged. The Host can load the campaign again, the Guest can join again.'}
HOOK_SPANS = ((FAILED_SITE, len(FAILED_OLD)), *((site, len(SCREEN_OLD)) for site in SCREEN_SITES), (UPDATE_SITE, 5), (PUMP_SITE, 5))


def verify(raw):
    for address, expected in CONTEXT + ((FAILED_SITE, FAILED_OLD), *((site, SCREEN_OLD + after) for site, after in SCREEN_SITES.items())):
        at = offset(raw, address, len(expected))
        if raw[at:at + len(expected)] != expected:
            raise ValueError(f'Exact native mission start route required at {address:#x}')
    for site in (UPDATE_SITE, PUMP_SITE):
        if raw[offset(raw, site, 1)] != 0xe9 or hotfix.jump_target(raw, site) < 0x1000000:
            raise ValueError(f'Exact earlier route required at {site:#x}')
    state.verify_free(raw, S, STATE_BYTES)
    return hotfix.jump_target(raw, UPDATE_SITE), hotfix.jump_target(raw, PUMP_SITE)


def source(updated, pumped):
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global failed,screen,update,pump
# The World start call returned 0.  ESI = the Client, EBP = 0; the routine's normal end needs both.
failed:
 cmp dword ptr [{COOP:#x}],1
 jne thrown
 cmp dword ptr [{GAME:#x}],0
 je thrown
 cmp dword ptr [{S:#x}],0
 jne {STARTED:#x}                            # asked again before the pump came round
 pushfd
 pushad
 cld
 xor eax,eax
 cmp dword ptr [esi],{message.CLIENT_VTABLE:#x}
 jne counted
 cmp dword ptr [esi+{message.SERVER:#x}],0
 je counted                              # the Guest has no member list
 mov ecx,esi
 call census                             # clobbers every register but ECX
counted:
 mov [{S + 0x10:#x}],eax
 mov eax,[{GAME:#x}]
 mov [{S + 0xc:#x}],eax
 inc dword ptr [{S + 0x14:#x}]
 mov dword ptr [{S:#x}],1
 popad
 popfd
 jmp {STARTED:#x}
thrown:
 mov edx,[{LOCALE:#x}]
 jmp {FAILED_NEXT:#x}

# In place of a timer's "mov eax,[GAME]" (the flags are dead there): EAX = the game screen, none while it is being left.
screen:
 mov eax,[{GAME:#x}]
 cmp dword ptr [{S:#x}],0
 je screen_out
 cmp eax,[{S + 0xc:#x}]
 jne screen_out                          # another game screen
 xor eax,eax
screen_out:
 ret

# World update (ESI = the World): nothing runs between the refused start and the end of its game screen.
update:
 pushfd
 cmp dword ptr [{S:#x}],0
 je running
 push eax
 mov eax,[{GAME:#x}]
 test eax,eax
 jz running_eax
 cmp eax,[{S + 0xc:#x}]
 jne running_eax
 pop eax
 popfd
 mov al,0
 jmp {UPDATE_LEAVE:#x}
running_eax:
 pop eax
running:
 popfd
 jmp {updated:#x}

pump:
 pushfd
 cmp dword ptr [{S:#x}],0
 jne busy
 popfd
 jmp {pumped:#x}
busy:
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
 cmp dword ptr [{S:#x}],1
 jne menu_built
 mov eax,[{J:#x}]
 sub eax,2
 cmp eax,8
 ja transition_ended
 mov dword ptr [{J:#x}],0
transition_ended:
 mov eax,[{GAME:#x}]
 test eax,eax
 jz over                                 # the game screen ended by itself
 cmp eax,[{S + 0xc:#x}]
 jne over
 # the confirmed GameMenu exit 472b44..472b72, as campaign_entry_load and campaign_seamless_load use it
 push {MENU_BYTES:#x}
 call {NEW:#x}
 add esp,4
 test eax,eax
 jz waiting
 mov edx,[{M + 4:#x}]
 mov [{S + 8:#x}],edx
 call presses
 mov [{S + 0x1c:#x}],edx
 mov dword ptr [{S:#x}],2
 push eax
 call dword ptr [{TICK:#x}]
 mov [{S + 4:#x}],eax
 pop ecx
 push dword ptr [{ROOT:#x}]
 call {MENU:#x}
 ret
menu_built:
 call dword ptr [{TICK:#x}]
 sub eax,[{S + 4:#x}]
 cmp eax,{WAIT_MS}
 ja over
 mov eax,[{GAME:#x}]
 test eax,eax
 jz screen_gone
 cmp eax,[{S + 0xc:#x}]
 je waiting
 jmp over                                # another game screen: the player has already gone on
screen_gone:
 call presses
 cmp edx,[{S + 0x1c:#x}]
 jne over                                # single player, multiplayer or co-op was chosen meanwhile
 mov eax,[{M + 4:#x}]
 cmp eax,[{S + 8:#x}]
 jbe waiting
 cmp dword ptr [{M:#x}],0
 jne over                                # the player has already gone on
 mov ebx,[{M + 24:#x}]
 mov eax,ebx
 mov edx,{MENU_BYTES:#x}
 call {READABLE:#x}
 test eax,eax
 jz waiting
 cmp dword ptr [ebx],{MENU_VTABLE:#x}
 jne waiting
 mov dword ptr [{S:#x}],0                # spent before the box: it runs its own pump
 inc dword ptr [{S + 0x18:#x}]
 mov edi,offset text_gone
 cmp dword ptr [{S + 0x10:#x}],0
 jne say
 mov edi,offset text_other
say:                                     # the menu message box, as campaign_wrong_launcher_role shows it
 sub esp,12
 mov dword ptr [esp],0
 mov dword ptr [esp+4],0
 push dword ptr [{LOCALE:#x}]
 push edi
 lea ecx,[esp+16]
 call {STRING_NEW:#x}
 mov eax,esp
 push eax
 push 4
 lea eax,[esp+16]
 push eax
 push ebx
 call {MESSAGE_BOX:#x}
 add esp,16
 lea ecx,[esp+8]
 call {flow.code()[1]['release_string']:#x}
 add esp,12
 ret
over:
 mov dword ptr [{S:#x}],0
waiting:
 ret

presses:                                 # EDX = the main menu's co-op, single player and multiplayer presses
 mov edx,[{M + 8:#x}]
 add edx,[{M + 12:#x}]
 add edx,[{M + 16:#x}]
 ret
{message.census_source()}
text_gone:
 .asciz "{TEXT['gone']}"
text_other:
 .asciz "{TEXT['other']}"
'''


def build(address, updated, pumped):
    machine, labels = emitter.assemble(source(updated, pumped), address, 'failed')
    if len(machine) > hotfix.PAGE:
        raise ValueError('Bounded refused start page exceeded')
    return machine + bytes(hotfix.PAGE - len(machine)), labels


def plan(raw):
    machine, labels = build(hotfix.next_page_address(raw), *verify(raw))
    return machine, [(FAILED_SITE, b'\xe9' + hotfix.rel32(FAILED_SITE, labels['failed']) + b'\x90'),
                     *((site, b'\xe8' + hotfix.rel32(site, labels['screen'])) for site in SCREEN_SITES),
                     (UPDATE_SITE, b'\xe9' + hotfix.rel32(UPDATE_SITE, labels['update'])),
                     (PUMP_SITE, b'\xe9' + hotfix.rel32(PUMP_SITE, labels['pump']))]


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)
