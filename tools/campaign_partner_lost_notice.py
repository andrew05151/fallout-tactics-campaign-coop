"""V1.1: a game that a shared window's recovery ends says why, at the main menu.

A Recruits window, a trade and a conversation hold both Worlds.  When the partner's game is lost meanwhile, or the two games cannot finish the
window together, the recovery of that window ends the game screen with ``GameMain::End(16)``: the Recruits watch (``campaign_recruits_peer_loss``)
and the dialogue and merchant timer (``campaign_bunker_dialogue_recovery``, also armed by ``campaign_barter_watchdog``).  The player then stood in
the main menu without a word, 40 to 80 seconds after the partner was gone (native Wine, V1: 76.5 s for a killed Guest during Recruits).

These are the only two direct calls of ``End`` in the whole image (``0x160dc83`` and ``0x165b315``; the other references are the class tables).
This layer stands in front of both: it notes the ending, whether the Host's member list still holds the partner, and the main menu that was
there, and continues with the stock ``End``.  Once that game screen has gone and a new main menu stands untouched, the menu's own message box gives
the reason, as ``campaign_start_refused_exit`` does.  What is ended, saved or applied is unchanged.  A Guest that loses its Host usually gets the
original "Connection to server was lost" box instead; this message covers the case in which a recovery timer ends its game first.

State (``campaign_alpha5_state.V11_WAIT``): ``+0`` 1 = a message is waiting; ``+4`` tick; ``+8`` main menus built before; ``+0xc`` the game screen;
``+0x10`` 1 = the partner is gone; ``+0x14`` endings noted; ``+0x18`` messages shown; ``+0x1c`` main menu presses at the ending.
"""
from tools import campaign_alpha5_state as state
from tools import campaign_blocking_message_ack as message
from tools import campaign_coop_flow as flow
from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_hotfix_layer as hotfix
from tools.campaign_session_lifecycle import offset

COOP, GAME, TICK = 0x948000, 0x8bc384, 0x7fc14c
M = COOP                                         # campaign_coop_flow: +0 the co-op menu is in use, +4 main menus built, +24 the newest
S, STATE_BYTES = state.V11_WAIT, 0x20
END = 0x6c6260                                   # GameMain::End(reason), thiscall
SITES = (0x160dc83, 0x165b315)                   # the two "push 16 ; call End" of the window recoveries
MENU_BYTES, MENU_VTABLE = 0x124, 0x82e060
PUMP_SITE = 0x705370
STRING_NEW, MESSAGE_BOX, LOCALE, READABLE = 0x6c8bf0, 0x65f900, 0x82ea44, message.READABLE
WAIT_MS = 15000                                  # for the new main menu; later only the message is dropped
TEXT = {'gone': 'The game has ended: the other player is no longer in the game. Your saves are unchanged. '
                'Load your campaign again and let your partner join.',
        'other': 'The game has ended: the other player did not answer. Your saves are unchanged. The Host can load the campaign again, and '
                 'the Guest can join again.'}
HOOK_SPANS = (*((site, 5) for site in SITES), (PUMP_SITE, 5))


def verify(raw):
    for site in SITES:
        at = offset(raw, site - 2, 7)
        if raw[at:at + 3] != b'\x6a\x10\xe8' or hotfix.jump_target(raw, site) != END:
            raise ValueError(f'Exact recovery ending required at {site:#x}')
    if raw[offset(raw, PUMP_SITE, 1)] != 0xe9 or hotfix.jump_target(raw, PUMP_SITE) < 0x1000000:
        raise ValueError(f'Exact earlier route required at {PUMP_SITE:#x}')
    state.verify_free(raw, S, STATE_BYTES)
    return hotfix.jump_target(raw, PUMP_SITE)


def source(pumped):
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global ended,pump
# In place of the recovery's "call End": ECX = the game screen, [ESP+4] = 16.  End runs as before.
ended:
 pushfd
 pushad
 cld
 cmp dword ptr [{COOP:#x}],1
 jne go
 cmp [{GAME:#x}],ecx
 jne go
 xor eax,eax                             # the partner is not known to be gone (always so on the Guest, which has no member list)
 mov ecx,[ecx+0xfe]                      # the game screen's Client
 test ecx,ecx
 jz note
 mov esi,ecx
 mov eax,ecx
 mov edx,{message.SERVER + 4:#x}
 call {READABLE:#x}
 test eax,eax
 jz note
 xor eax,eax
 mov ecx,esi
 cmp dword ptr [ecx],{message.CLIENT_VTABLE:#x}
 jne note
 cmp dword ptr [ecx+{message.SERVER:#x}],0
 je note
 call census                             # clobbers every register but ECX
note:
 mov [{S + 0x10:#x}],eax
 mov eax,[{GAME:#x}]
 mov [{S + 0xc:#x}],eax
 mov eax,[{M + 4:#x}]
 mov [{S + 8:#x}],eax
 call presses
 mov [{S + 0x1c:#x}],edx
 call dword ptr [{TICK:#x}]
 mov [{S + 4:#x}],eax
 inc dword ptr [{S + 0x14:#x}]
 mov dword ptr [{S:#x}],1
go:
 popad
 popfd
 jmp {END:#x}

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


def build(address, pumped):
    machine, labels = emitter.assemble(source(pumped), address, 'ended')
    if len(machine) > hotfix.PAGE:
        raise ValueError('Bounded partner notice page exceeded')
    return machine + bytes(hotfix.PAGE - len(machine)), labels


def plan(raw):
    machine, labels = build(hotfix.next_page_address(raw), verify(raw))
    return machine, [*((site, b'\xe8' + hotfix.rel32(site, labels['ended'])) for site in SITES),
                     (PUMP_SITE, b'\xe9' + hotfix.rel32(PUMP_SITE, labels['pump']))]


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)
