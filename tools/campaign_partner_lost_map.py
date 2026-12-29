"""V1.2: a Host whose partner is lost on the World Map is told so.

On the co-op World Map the Host waits for the Guest in silence once the Guest's game is gone: nothing is shown, a clicked
destination is not travelled to (a journey clicked before the loss was noticed runs to its end and then stands there), and
no new Guest can join until the Host leaves (native Wine, V1 and V1.1, 2026-12-24).

The server notes the loss 10 to 30 s later (at once when the system closes the connection), in one of two ways
(``0x63da00``).  A server that is not running (a cold-loaded map) takes the member out of its list.  A running one
(``+0xa6``; a map reached from a mission, Bunker or encounter in the same session) keeps the member as a slot and writes 0
over its DirectPlay player id at node ``+0x31`` (``0x63da86``), so the list stays at two (native Wine, 2026-12-26: more than
three minutes).  Nothing else in the image writes 0 there: the id is set when the member is added (``0x63f260``) and
rewritten with the sender's id (``0x63e173``); ``0x63f200``, which adds a member without one, has no caller.

This layer looks, in front of the message pump, at the running co-op map modal (``[0x1561000] = 2``, role Host).  When its
server has the Host alone for two seconds (one member, or a running server on which only one member has a player id), no
co-op transition is running, the map is not held and the map window is the top window, it shows one message box on that map.  Nothing else is changed: OK returns to the map, Save and Exit to Main work
as before, and no World, campaign or save byte is written.  The box is shown once for each map window.

``J`` (``campaign_entry_reconnect``), as this layer reads it: 3..10 are the steps of a running transition (3-5, 7, 9 the
Guest's, 6 and 10 the Host's, 8 both).  Everything else rests and can be met on a map: 0 no record (a new or reset
session), 1 retained and not yet qualified on its map (a cold-loaded map before arrival), 2 qualified (every other World
Map, also between a destination click and the new lobby), 11 retained after a mission entry, 13 a transition given up.
The start of a departure or in-game Load and a pending Exit to Main leave ``J`` resting: they hold the map (the window's
busy byte ``+0x102``), and a held map is not told.

State (``campaign_alpha5_state.V12_FIRST + 0x20``): ``+0`` the map window told; ``+4`` tick since the Host is alone, 0 =
not alone; ``+8`` boxes shown.
"""
from tools import campaign_alpha5_state as state
from tools import campaign_blocking_message_ack as message
from tools import campaign_coop_flow as flow
from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_hotfix_layer as hotfix
from tools.campaign_session_lifecycle import offset

COOP, TICK = 0x948000, 0x7fc14c
A = 0x1561000                               # world-map modal record: +0 2 while the modal runs, +4 role, +8 Client, +12 window
J = 0x1581dc0                               # campaign_entry_reconnect.DATA: 3..10 while a co-op transition runs
MAP_VTABLE, WINDOW_MANAGER = 0x82d2a8, 0x832878
S, STATE_BYTES = state.V12_FIRST + 0x20, 0xc
PUMP_SITE = 0x705370
STRING_NEW, MESSAGE_BOX, LOCALE, READABLE = 0x6c8bf0, 0x65f900, 0x82ea44, message.READABLE
ALONE_MS = 2000
TEXT = ('The other player is no longer in the game. Your saves are unchanged. You can save, then choose Exit to Main, load '
        'your campaign again and let your partner join.')
HOOK_SPANS = ((PUMP_SITE, 5),)


def verify(raw):
    if raw[offset(raw, PUMP_SITE, 1)] != 0xe9 or hotfix.jump_target(raw, PUMP_SITE) < 0x1000000:
        raise ValueError(f'Exact earlier route required at {PUMP_SITE:#x}')
    state.verify_free(raw, S, STATE_BYTES)
    return hotfix.jump_target(raw, PUMP_SITE)


def source(pumped):
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global pump
pump:
 pushfd
 cmp dword ptr [{COOP:#x}],1
 jne quiet
 cmp dword ptr [{A:#x}],2
 jne closed
 cmp dword ptr [{A + 4:#x}],1
 jne quiet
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
 jmp quiet
closed:
 mov dword ptr [{S:#x}],0
 mov dword ptr [{S + 4:#x}],0
quiet:
 popfd
 jmp {pumped:#x}

poll:
 mov eax,[{J:#x}]
 sub eax,3
 cmp eax,7
 jbe present
 mov ebx,[{A + 8:#x}]
 mov eax,ebx
 mov edx,{message.SERVER + 4:#x}
 call {READABLE:#x}
 test eax,eax
 jz present
 cmp dword ptr [ebx],{message.CLIENT_VTABLE:#x}
 jne present
 mov ebx,[ebx+{message.SERVER:#x}]
 mov eax,ebx
 mov edx,0xfb
 call {READABLE:#x}
 test eax,eax
 jz present
 cmp dword ptr [ebx],{message.SERVER_VTABLE:#x}
 jne present
 cmp dword ptr [ebx+0xdf],1
 je alone
 cmp byte ptr [ebx+0xa6],0
 je present                              # not running: a lost member is taken out of the list
 mov edi,[ebx+0xdb]                      # running: he keeps his place in the list, with the player id 0 (0x63da86)
 mov eax,edi
 mov edx,4
 call {READABLE:#x}
 test eax,eax
 jz present
 mov esi,[edi]
 mov ecx,16
 xor ebx,ebx                             # members with a player id
walk:
 cmp esi,edi
 je walked
 dec ecx
 jz present
 mov eax,esi
 mov edx,0x35
 call {READABLE:#x}
 test eax,eax
 jz present
 cmp dword ptr [esi+0x31],0
 je next
 inc ebx
next:
 mov esi,[esi]
 jmp walk
walked:
 cmp ebx,1
 jne present                             # both players still have an id
alone:
 mov esi,[{A + 12:#x}]
 cmp esi,[{S:#x}]
 je done
 mov eax,esi
 mov edx,0x1f5
 call {READABLE:#x}
 test eax,eax
 jz done
 cmp dword ptr [esi],{MAP_VTABLE:#x}
 jne done
 cmp byte ptr [esi+0x102],0
 jne present                             # held: a departure, an in-game Load or Exit to Main is under way
 call dword ptr [{TICK:#x}]
 or eax,1
 cmp dword ptr [{S + 4:#x}],0
 jne counting
 mov [{S + 4:#x}],eax
 ret
counting:
 sub eax,[{S + 4:#x}]
 cmp eax,{ALONE_MS}
 jb done
 mov ebx,[esi+0xb7]
 mov eax,ebx
 mov edx,0x177
 call {READABLE:#x}
 test eax,eax
 jz done
 cmp dword ptr [ebx],{WINDOW_MANAGER:#x}
 jne done
 cmp [ebx+0x173],esi
 jne done                                # a menu, chooser or message is over the map: later
 mov [{S:#x}],esi                        # told before the box: it runs its own pump
 inc dword ptr [{S + 8:#x}]
 sub esp,12
 mov dword ptr [esp],0
 mov dword ptr [esp+4],0
 push dword ptr [{LOCALE:#x}]
 push offset text
 lea ecx,[esp+16]
 call {STRING_NEW:#x}
 mov eax,esp
 push eax
 push 4
 lea eax,[esp+16]
 push eax
 push esi
 call {MESSAGE_BOX:#x}
 add esp,16
 lea ecx,[esp+8]
 call {flow.code()[1]['release_string']:#x}
 add esp,12
 ret
present:
 mov dword ptr [{S + 4:#x}],0
done:
 ret
text:
 .asciz "{TEXT}"
'''


def build(address, pumped):
    machine, labels = emitter.assemble(source(pumped), address, 'pump')
    if len(machine) > hotfix.PAGE:
        raise ValueError('Bounded map partner page exceeded')
    return machine + bytes(hotfix.PAGE - len(machine)), labels


def plan(raw):
    machine, labels = build(hotfix.next_page_address(raw), verify(raw))
    return machine, [(PUMP_SITE, b'\xe9' + hotfix.rel32(PUMP_SITE, labels['pump']))]


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)
