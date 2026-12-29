"""V1.3 ``campaign_gamble_talk``: the Gamble button of the conversation window works in co-op.

In the original the button is enabled when the person gambles (vtable ``+0x400``) and its handler (``0x4d0090``) replaces the conversation
window with the gambling window (``setMode(7)``).  In every multiplayer World the window greys it (``0x4cfe21``).  It is the only original way
to gamble with a person who has a conversation: most gamblers, and every one who also trades.

Here:

* **Enable** (``0x4cfe21``): co-op, contexts 1 to 3 (the ones with a shared conversation): the original test.  Ordinary multiplayer stays grey.
* **Press** (``0x4d0090``): only the player who leads the shared conversation, in the phase in which DONE is accepted, does anything.  The
  press is that DONE (``0x4cffd0``, the conversation's own shared close, so everything a talk does happens exactly as with DONE); when the
  close was accepted, this game remembers the wish (World, soldier, person, record).  The other player's button does nothing.
* **Order** (World update head, only on the game that pressed): when the conversation is over and two World ticks have passed, this game appends
  ONE order of type ``0x7d`` (+1 the soldier's entity index, +3 the person's handle), the engine's own way of having both games do the same in
  the same tick.  The wish is used up by that.  It is dropped instead, and nothing is sent, when the World changes, the conversation ends
  because the partner is lost, the record is no longer this conversation's, this player gives that soldier another order first, or
  ``LIMIT_MS`` pass.
* **Execution** (the order loop, ``0x636118``, both games, same tick): the order never reaches an actor.  Co-op, contexts 1 to 4, no trade or
  gambling open, soldier and person alive, the person gambles and neither side is hostile to the other (``World::relation``, ``0x505880``):
  the gambling mark of ``campaign_gamble_session`` is set and ``Player::barter`` is called with both handles, the call a direct click ends in,
  so the admission, hold, windows, Done, watchdog and abort are those of every shared trade.  Nothing bound: the mark is dropped on both.

Nothing of the wish is left after the order: a later click is an ordinary click.

State ``V13_TALK`` (not saved): +0 wish World (0 none), +4 soldier handle, +8 person handle, +12 record, +16 time of the press, +20 the count
of conversations ended for a lost partner at the press, +24 tick at which the conversation was seen over (+1), counters +28 wishes, +32 orders
sent, +36 wishes dropped, +40 orders executed here, +44 sessions they opened, +48 orders refused.
"""
from tools import campaign_alpha5_state as alpha5
from tools import campaign_field_barter as field
from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_gamble_session as session
from tools import campaign_hotfix_layer as hotfix
from tools import campaign_v12_shield as shield
from tools.campaign_session_lifecycle import offset

COOP, CONTEXT, WORLD, MULTIPLAYER = field.COOP, field.CONTEXT, field.WORLD, field.MULTIPLAYER
GAME, F = field.GAME, field.F
W, STATE_BYTES = alpha5.V13_TALK, 0x40
(WISH_WORLD, WISH_SOLDIER, WISH_PERSON, WISH_RECORD, WISH_AT, WISH_LOST, WISH_TICK, WISHES, SENT, DROPPED, ORDERS, OPENED,
 REFUSED) = (W + 4 * n for n in range(13))
LOST = alpha5.V1_CONVERSATION + 4                       # conversations ended because the partner was gone
RECORDS = (0x945000, 0xa45000, 0xb45000, 0xc45000)      # the shared conversation record of contexts 0..3
TICK, HANDLE, HITPOINTS, OWNER, ENTITIES, ENTITIES_END, PLAYER_AT = 0x2eb, session.HANDLE, 0x281, 0x163, 0x743, 0x747, 0x2b9
ACTOR_VTABLE, RELATION, GET_TIME = 0x80c1d0, 0x505880, 0x7fc14c
ENABLE, ENABLE_STOCK, ENABLE_GREY = 0x4cfe21, 0x4cfe2b, 0x4cfe89
ENABLE_OLD = bytes.fromhex('8a88c9070000' '84c9' '755e')       # mov cl,[eax+0x7c9] ; test cl,cl ; jne 0x4cfe89
PRESS, PRESS_NEXT = 0x4d0090, 0x4d0095
PRESS_OLD = bytes.fromhex('568bf16a07')                        # push esi ; mov esi,ecx ; push 7
SPEECH_DONE = 0x4cffd0
APPEND, APPEND_OLD_TAIL = 0x634880, b'\x90'
DISPATCH, DISPATCH_NEXT = 0x636118, 0x636121
HEAD = 0x4fbf76
CLIENT_VTABLE, QUEUES = 0x824ec0, 0x24d
ORDER_TYPE, ORDER_BYTES = 0x7d, 27
TICKS_AFTER, LIMIT_MS = 2, 5000
CALLS = session.CALLS
HOOK_SPANS = ((ENABLE, 8), (PRESS, 5), (APPEND, 5), (DISPATCH, 5), (HEAD, 6)) + tuple((site, 5) for site in CALLS)


def verify(raw):
    """Exact sites; returns the routes this layer chains."""
    for address, expected in ((ENABLE, ENABLE_OLD), (PRESS, PRESS_OLD), (RELATION, bytes.fromhex('53558b6c240c56')),
                              (session.CAN_GAMBLE, bytes.fromhex('8a8158100000'))):
        at = offset(raw, address, len(expected))
        if raw[at:at + len(expected)] != expected:
            raise ValueError(f'Exact stock bytes required at {address:#x}')
    at = offset(raw, SPEECH_DONE, 5)
    if raw[at] != 0xe9:
        raise ValueError('Exact shared conversation DONE route required')
    prior = {}
    for key, site, length, opcode in (('append', APPEND, 6, 0xe9), ('dispatch', DISPATCH, 9, 0xe9), ('head', HEAD, 6, 0xe9),
                                      *((site, site, 5, 0xe8) for site in CALLS)):
        at = offset(raw, site, length)
        if raw[at] != opcode or raw[at + 5:at + length] != b'\x90' * (length - 5) or hotfix.jump_target(raw, site) < 0x1000000:
            raise ValueError(f'Exact earlier route required at {site:#x}')
        prior[key] = hotfix.jump_target(raw, site)
    alpha5.verify_free(raw, W, STATE_BYTES)
    return prior


def source(prior):
    records = ','.join(f'{record:#x}' for record in RECORDS)
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global enable, press, append, dispatch, head, new_world, new_world_2, reset

# ---- the conversation window's Gamble button (EAX = the World): the original test in co-op too ----
enable:
 mov cl,[eax+{MULTIPLAYER:#x}]
 test cl,cl
 jz enable_stock
 cmp dword ptr [{COOP:#x}],1
 jne enable_grey
 mov ecx,[{CONTEXT:#x}]
 dec ecx
 cmp ecx,2
 ja enable_grey
enable_stock:
 jmp {ENABLE_STOCK:#x}
enable_grey:
 jmp {ENABLE_GREY:#x}

# ---- the button's handler (thiscall, ECX = the window, one argument) ----
press:
 pushfd
 cmp dword ptr [{COOP:#x}],1
 jne press_stock
 push eax
 mov eax,[{WORLD:#x}]
 test eax,eax
 jz press_stock_eax
 cmp byte ptr [eax+{MULTIPLAYER:#x}],0
 je press_stock_eax
 pop eax
 pushad
 cld
 mov ebx,ecx
 call record
 test edi,edi
 jz press_out
 cmp dword ptr [edi],2
 jne press_out
 cmp [edi+0x24],ebx
 jne press_out
 mov eax,[{WORLD:#x}]
 cmp [edi+4],eax
 jne press_out
 cmp dword ptr [edi+0x58],1
 jne press_out
 cmp dword ptr [edi+0xac],1
 jne press_out
 cmp dword ptr [edi+0xb4],0
 jne press_out
 cmp dword ptr [{session.PERSON:#x}],0
 jne press_out
 push dword ptr [esp+40]
 mov ecx,ebx
 call {SPEECH_DONE:#x}
 call record
 test edi,edi
 jz press_out
 cmp dword ptr [edi+0xb4],1
 jne press_out
 mov [{WISH_RECORD:#x}],edi
 mov eax,[edi+0xc]
 mov [{WISH_SOLDIER:#x}],eax
 mov eax,[edi+0x10]
 mov [{WISH_PERSON:#x}],eax
 mov eax,[{LOST:#x}]
 mov [{WISH_LOST:#x}],eax
 mov dword ptr [{WISH_TICK:#x}],0
 call dword ptr [{GET_TIME:#x}]
 mov [{WISH_AT:#x}],eax
 mov eax,[{WORLD:#x}]
 mov [{WISH_WORLD:#x}],eax
 inc dword ptr [{WISHES:#x}]
press_out:
 popad
 popfd
 ret 4
press_stock_eax:
 pop eax
press_stock:
 popfd
 push esi
 mov esi,ecx
 push 7
 jmp {PRESS_NEXT:#x}

# EDI = the shared conversation record of the current context, 0 without one; EAX is used
record:
 xor edi,edi
 mov eax,[{CONTEXT:#x}]
 cmp eax,3
 ja record_out
 mov edi,[eax*4+record_table]
record_out:
 ret
record_table: .long {records}

# ---- the Client's order append (ECX = the Client ; handle pointer, record): another order for that soldier cancels the wish ----
append:
 pushfd
 pushad
 cld
 cmp dword ptr [{WISH_WORLD:#x}],0
 je append_out
 mov esi,[esp+44]
 cmp byte ptr [esi],{ORDER_TYPE:#x}
 je append_out
 mov esi,[esp+40]
 movzx eax,word ptr [esi+2]
 cmp ax,word ptr [{WISH_SOLDIER + 2:#x}]
 jne append_out
 mov dword ptr [{WISH_WORLD:#x}],0
 inc dword ptr [{DROPPED:#x}]
append_out:
 popad
 popfd
 jmp {prior['append']:#x}

# ---- World update head (ESI = the World), every frame, also of a held World: send the order of a wish ----
head:
 pushfd
 pushad
 cld
 cmp dword ptr [{WISH_WORLD:#x}],0
 je head_out
 cmp [{WISH_WORLD:#x}],esi
 jne head_drop
 mov eax,[{LOST:#x}]
 cmp eax,[{WISH_LOST:#x}]
 jne head_drop
 call dword ptr [{GET_TIME:#x}]
 sub eax,[{WISH_AT:#x}]
 cmp eax,{LIMIT_MS}
 ja head_drop
 mov edi,[{WISH_RECORD:#x}]
 cmp dword ptr [edi],0
 je head_over
 mov eax,[edi+0xc]
 cmp eax,[{WISH_SOLDIER:#x}]
 jne head_drop
 mov eax,[edi+0x10]
 cmp eax,[{WISH_PERSON:#x}]
 jne head_drop
 cmp dword ptr [edi+0x58],0
 jne head_out
 cmp dword ptr [edi+0xd4],1
 jne head_out
head_over:
 mov eax,[esi+{TICK:#x}]
 cmp dword ptr [{WISH_TICK:#x}],0
 jne head_wait
 inc eax
 mov [{WISH_TICK:#x}],eax
 jmp head_out
head_wait:
 inc eax
 sub eax,[{WISH_TICK:#x}]
 cmp eax,{TICKS_AFTER}
 jl head_out
 mov ecx,[{GAME:#x}]
 test ecx,ecx
 jz head_out
 mov ecx,[ecx+0xfe]
 test ecx,ecx
 jz head_out
 cmp dword ptr [ecx],{CLIENT_VTABLE:#x}
 jne head_out
 cmp byte ptr [ecx+{QUEUES:#x}],0
 je head_out
 # used up whatever the append does (the order gate of a blocking message may refuse it, as it refuses a click)
 mov dword ptr [{WISH_WORLD:#x}],0
 inc dword ptr [{SENT:#x}]
 sub esp,32
 xor eax,eax
 mov edi,esp
 push ecx
 mov ecx,8
 rep stosd
 pop ecx
 mov byte ptr [esp],{ORDER_TYPE:#x}
 mov eax,[{WISH_PERSON:#x}]
 mov [esp+3],eax
 mov edx,esp
 push dword ptr [{WISH_SOLDIER:#x}]
 mov ebx,esp
 push edx
 push ebx
 call {APPEND:#x}
 add esp,36
 jmp head_out
head_drop:
 mov dword ptr [{WISH_WORLD:#x}],0
 inc dword ptr [{DROPPED:#x}]
head_out:
 popad
 popfd
 jmp {prior['head']:#x}

# ---- the order loop's dispatch (ECX = the actor, EDX = the 27-byte record).  Both games run it for the same record in the same tick ----
dispatch:
 pushfd
 cmp byte ptr [edx],{ORDER_TYPE:#x}
 je dispatch_ours
 popfd
 jmp {prior['dispatch']:#x}
dispatch_ours:
 pushad
 cld
 inc dword ptr [{ORDERS:#x}]
 mov esi,ecx
 mov ebx,edx
 cmp dword ptr [{COOP:#x}],1
 jne refuse
 mov eax,[{CONTEXT:#x}]
 dec eax
 cmp eax,3
 ja refuse
 mov ebp,[{WORLD:#x}]
 test ebp,ebp
 jz refuse
 cmp byte ptr [ebp+{MULTIPLAYER:#x}],0
 je refuse
 cmp dword ptr [{session.PERSON:#x}],0
 jne refuse
 cmp dword ptr [{F:#x}],1
 je refuse
 cmp dword ptr [esi],{ACTOR_VTABLE:#x}
 jne refuse
 cmp dword ptr [esi+{HITPOINTS:#x}],0
 jle refuse
 # the person, by his full handle
 mov eax,[ebx+3]
 mov ecx,eax
 shr ecx,16
 mov edi,[ebp+{ENTITIES_END:#x}]
 sub edi,[ebp+{ENTITIES:#x}]
 sar edi,3
 cmp ecx,edi
 jae refuse
 mov edi,[ebp+{ENTITIES:#x}]
 cmp word ptr [edi+ecx*8+6],ax
 jne refuse
 mov edi,[edi+ecx*8]
 test edi,edi
 jz refuse
 cmp dword ptr [edi],{ACTOR_VTABLE:#x}
 jne refuse
 cmp [edi+{HANDLE:#x}],eax
 jne refuse
 cmp dword ptr [edi+{HITPOINTS:#x}],0
 jle refuse
 mov ecx,edi
 mov eax,[edi]
 call dword ptr [eax+0x400]
 test al,al
 jz refuse
 push dword ptr [esi+{OWNER:#x}]
 push dword ptr [edi+{OWNER:#x}]
 call {RELATION:#x}
 test al,al
 js refuse
 push dword ptr [edi+{OWNER:#x}]
 push dword ptr [esi+{OWNER:#x}]
 call {RELATION:#x}
 test al,al
 js refuse
 # the gambling mark, then the call a direct click ends in: Player::barter(soldier, person)
 mov ecx,[ebp+{PLAYER_AT:#x}]
 test ecx,ecx
 jz refuse
 mov eax,[esi+{HANDLE:#x}]
 mov [{session.SOLDIER:#x}],eax
 mov dword ptr [{session.PLAYER:#x}],0
 mov [{session.AT_WORLD:#x}],ebp
 mov eax,[edi+{HANDLE:#x}]
 mov [{session.PERSON:#x}],eax
 mov dword ptr [{session.ARMED:#x}],1
 push eax
 push dword ptr [{session.SOLDIER:#x}]
 mov eax,[ecx]
 call dword ptr [eax+0x28]
 mov dword ptr [{session.ARMED:#x}],0
 call active
 jz unbound
 mov eax,[{session.OWN_ID:#x}]
 cmp dword ptr [{session.IS_INITIATOR:#x}],1
 je bound_player
 mov eax,[{session.OTHER_ID:#x}]
bound_player:
 mov [{session.PLAYER:#x}],eax
 inc dword ptr [{session.OPENED:#x}]
 inc dword ptr [{OPENED:#x}]
 jmp dispatch_done
unbound:
 mov dword ptr [{session.PERSON:#x}],0
 mov dword ptr [{session.AT_WORLD:#x}],0
 mov dword ptr [{session.SOLDIER:#x}],0
 inc dword ptr [{session.DROPPED:#x}]
refuse:
 inc dword ptr [{REFUSED:#x}]
dispatch_done:
 popad
 popfd
 jmp {DISPATCH_NEXT:#x}
{session.active_source()}
clear:
 pushfd
 pushad
 cld
 mov edi,{W:#x}
 mov ecx,{STATE_BYTES // 4}
 xor eax,eax
 rep stosd
 popad
 popfd
 ret
new_world:
 call clear
 jmp {prior[shield.NEW_WORLD]:#x}
new_world_2:
 call clear
 jmp {prior[shield.NEW_WORLD_2]:#x}
reset:
 call clear
 jmp {prior[shield.RESET]:#x}
'''


def build(address, prior):
    machine, labels = emitter.assemble(source(prior), address, 'enable')
    if len(machine) > hotfix.PAGE:
        raise ValueError('Bounded conversation gambling page exceeded')
    return machine + bytes(hotfix.PAGE - len(machine)), labels


def plan(raw):
    prior = verify(raw)
    machine, labels = build(hotfix.next_page_address(raw), prior)

    def route(site, label, length, opcode=b'\xe9'):
        return site, opcode + hotfix.rel32(site, labels[label]) + b'\x90' * (length - 5)

    return machine, [route(ENABLE, 'enable', 8), route(PRESS, 'press', 5), route(APPEND, 'append', 5), route(DISPATCH, 'dispatch', 5),
                     route(HEAD, 'head', 6), route(shield.NEW_WORLD, 'new_world', 5, b'\xe8'),
                     route(shield.NEW_WORLD_2, 'new_world_2', 5, b'\xe8'), route(shield.RESET, 'reset', 5, b'\xe8')]


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)
