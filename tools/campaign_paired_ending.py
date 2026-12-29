"""Alpha 4 layer: the Guest's mission ending follows the Host's committed ending (resolves Fable Blocker FB4).

Designed and prototyped in the owner-run Fable investigation (``poc/alpha4/fidelity/SONNET_HANDOFF.md`` section 2), integrated here.

Cause (native, rf2 image ``9a838ad6``, Mission 2 ending fixture, 2026-12-01, ``~/claude/alpha4-work/fidelity/evidence/fb4/fb4a-*``):
each game runs ``End Mission`` from its own script.  The script continues on each game only after that game has both its own Done
and the news of the partner's Done, and then waits three seconds of World time, so the two ``End Mission`` actions are one news
delay apart (more when a further message window stops the scripts of one game).  The Host's action exports the campaign and stops
ticking the World; the Guest's World counter then stops (Host 48, Guest 49 in the run) and the Guest's own action is never stepped.
In the other direction a Guest that ends well before the Host fails the Host's member test (the removed grace attempt).  The
working orders are the ones where the gap is under about one World tick.

In the stranded state everything the Guest's handoff tests is still true (debrief barrier state 1, Done 1, consent 4, both
members connected, active and ready 3, the handoff record empty), and the Guest's World update hook still runs every frame.

Rule (co-op, Mission 1 context 0 (its barrier is the original one at ``0x91f000``; V3 native run ``f6-v3``/``f4-v3base``: the same strand,
Guest Done first, on the unfixed image), Freeport and story contexts 2 and 3, multiplayer World):

* **Host:** unchanged, except that when its campaign writer has succeeded for the handed-off World (handoff record state 4) it
  sends ``ENDED(context, World counter)`` on the reliable chat transport the barter and dialogue agreement use.
* **Guest, gate:** its own ``End Mission`` is held while a debrief barrier is admitted for the World and no ``ENDED`` has arrived
  (the action returns through the routine's early epilogue, the existing hold), so the Guest never leaves before the Host has
  merged and exported.
* **Guest, ending:** when ``ENDED`` has arrived from the partner for the admitted World, each World update that finds the handoff
  not started, the Guest's Done recorded and no message window open arms the game's own End Mission timer exactly as the script
  action does (``Game+0x19d``: delay 1, due time now + 1, queued in the timer list ``0x8be1b5``; stock code ``0x680bfb..0x680c44``).
  The timer fires from the main loop's dispatcher (``0x705370`` -> ``0x47a630`` -> ``0x6a2410``), the context every stock ending
  runs in, and the unchanged handoff chain presents the Guest's map.  The consent word is set when the Guest's Done is recorded
  (the Host's export proves both).  At most ``LIMIT`` arms; a pending timer is never armed twice.

Why the timer and not a direct call: the first prototype called ``0x6a2410`` from the World update.  Both games reached the map,
but the Guest's map then received no Host update (0 received, 0 rejected): the World update runs inside the Client's update
``0x638b80``, the Guest map is a nested modal loop, and the Client is not updated again from inside its own update (hardware
watchpoint on ``Client+0x248``: no access in 80 s; evidence ``fb4b-*``, ``fb4c-*``).  The stock ending is entered from the
dispatcher, outside the Client update (live stack of the Host: ``0x47a66f <- 0x705402 <- 0x705204 <- 0x736fc9``).

Native result (Wine pair, disposable images ``fed87794`` and ``a5248310``, 2026-12-02): Guest Done first with two Host windows
(the FB4 order) and Host Done first both end with both games on the world map, the Guest applying every Host map update
(0 rejected), and after the first both entered Bunker Alpha (``fb4e-*``, ``fb4f-*``).

Five sites, each continuing at its previous target: the chat receive head ``0x632ed0``, the campaign writer call ``0x6a2fd7``,
the World update ``0x4fbf8e``, ``End Mission`` ``0x6a243e`` and the session reset call ``0x16063b8``.

``R`` (``0x1551dc0``, unused zero-filled writable ``.bsavdat``, never saved): +4 World and +8 Game bound at receive, +12 received,
+16 timer arms, +24 sends (Host), +28 held script actions (Guest), +32 handoff seen started, +36 send view, +40 length,
+44 payload (Host), +60 last sender seen by the Guest.  Mission 1 (context 0) has no ``B``: its Host announces after its own End Mission handoff
(``T`` at ``0x91f0a0``, state 2/3/4 for this World) and the Guest's "handoff started" is ``T`` nonzero.
"""
from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_hotfix_layer as hotfix
from tools.campaign_session_lifecycle import offset

COOP, WORLD, GAME, POPUP, CONTEXT, MULTIPLAYER = 0x948000, 0x8bc564, 0x8bc384, 0x8bc494, 0xd02000, 0x7c9
J = 0x1581dc0                      # campaign_entry_reconnect.DATA: 3..10 = a co-op transition is running
B = 0x15a3000                      # handoff record: +0 state (4 written, 6 map presented), +4 World, +12 Client, +16 role (1, 38)
BARRIER = {0: 0x91f000, 2: 0x15b8fc0, 3: 0xc46fc0}          # debrief barrier of the context: +0 state, +4 World, +12 Client, +24 partner, +28 Done, +32 consent
SCOPE = {0: 0, 2: 0x15ca65b, 3: 0x15dc65b}           # the context's ending scope (register-preserving wrapper, EAX result)
T = 0x91f0a0                       # Mission 1's End Mission handoff record (campaign_handoff_patch): +0 state (2, 3, 4 = handed off), +4 World
R = 0x1551dc0
MAGIC, UNITS = 0x31444e45, 8                   # 'END1'; 16 payload bytes
READABLE, SERIALIZE_CHAT, END_MISSION = 0xd0f86e, 0x6347f0, 0x6a2410
LIMIT = 2000                                   # timer arms (at most one per World update)
RECEIVE, WRITER, UPDATE, END, RESET = 0x632ed0, 0x6a2fd7, 0x4fbf8e, 0x6a243e, 0x16063b8
SKIP = 0x6a2478
TIMER, TIMERS, NOW, QUEUE = 0x19d, 0x8be1b5, 0x705b60, 0x426940   # Game's End Mission timer, the timer list, clock, list insert
PREVIOUS = {RECEIVE: 0x165c3f7, WRITER: 0x15a03a5, UPDATE: 0x16a4046, END: 0x161a000, RESET: 0x16a4124}
HOOK_SPANS = ((RECEIVE, 7), (WRITER, 5), (UPDATE, 5), (END, 5), (RESET, 5))


def verify(raw):
    for site, opcode in ((RECEIVE, 0xe9), (WRITER, 0xe8), (UPDATE, 0xe9), (END, 0xe9), (RESET, 0xe8)):
        at = offset(raw, site, 5)
        if raw[at] != opcode or hotfix.jump_target(raw, site) != PREVIOUS[site]:
            raise ValueError(f'Exact earlier route required at {site:#x}')     # also refuses a second application
    at = offset(raw, RECEIVE, 7)
    if raw[at + 5:at + 7] != b'\x90\x90':
        raise ValueError('Exact re-pointed chat receive head required')
    at = offset(raw, R, 64)
    if raw[at:at + 64] != bytes(64):
        raise ValueError('Unused paired ending state required')
    for address, expected in ((SKIP, '5d5b8b8c'), (END_MISSION, 'e9'), (0x680bff, '8db29d010000c7460101000000e8'),
                              (0x680c3b, 'b9b5e18b00'), (0x680c44, 'e8f75cdaff'), (0x47a664, '8b0d2cdd8b00e8'), (QUEUE, '53568b742410'),
                              (SCOPE[2], '9c6089e1'), (SCOPE[3], '9c6089e1')):
        at = offset(raw, address, len(expected) // 2)
        if raw[at:at + len(expected) // 2] != bytes.fromhex(expected):
            raise ValueError(f'Exact ending seam required at {address:#x}')


def source(previous):
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global receive, writer, update, gate, reset

# EDI = the debrief barrier of the current context, EBX = its scope routine; both 0 outside contexts 2 and 3.
barrier:
 xor edi,edi
 xor ebx,ebx
 cmp dword ptr [{CONTEXT:#x}],0
 jne barrier_beta
 mov edi,{BARRIER[0]:#x}
 ret
barrier_beta:
 cmp dword ptr [{CONTEXT:#x}],2
 jne barrier_story
 mov edi,{BARRIER[2]:#x}
 mov ebx,{SCOPE[2]:#x}
 ret
barrier_story:
 cmp dword ptr [{CONTEXT:#x}],3
 jne barrier_out
 mov edi,{BARRIER[3]:#x}
 mov ebx,{SCOPE[3]:#x}
barrier_out:
 ret

# The Host's campaign writer (ECX and two arguments passed on, EAX returned).
writer:
 push dword ptr [esp+8]
 push dword ptr [esp+8]
 call {previous[WRITER]:#x}
 pushfd
 pushad
 cld
 test al,al
 jz writer_out
 cmp dword ptr [{COOP:#x}],1
 jne writer_out
 call barrier
 test edi,edi
 jz writer_out
 cmp dword ptr [{CONTEXT:#x}],0
 jne writer_stock
 # Mission 1: the original handoff record says the Host's End Mission has handed the squad off for this World
 mov eax,[{T:#x}]
 sub eax,2
 cmp eax,2
 ja writer_out
 mov eax,[{WORLD:#x}]
 test eax,eax
 jz writer_out
 cmp eax,[{T + 4:#x}]
 jne writer_out
 cmp eax,[edi+4]
 jne writer_out
 mov ecx,[edi+12]
 jmp writer_server
writer_stock:
 cmp dword ptr [{B:#x}],4
 jne writer_out
 cmp dword ptr [{B + 16:#x}],1
 jne writer_out
 mov eax,[{WORLD:#x}]
 test eax,eax
 jz writer_out
 cmp eax,[{B + 4:#x}]
 jne writer_out
 cmp eax,[edi+4]
 jne writer_out
 mov ecx,[{B + 12:#x}]
 cmp ecx,[edi+12]
 jne writer_out
writer_server:
 cmp dword ptr [ecx+0x248],0
 je writer_out
 mov dword ptr [{R + 44:#x}],{MAGIC:#x}
 mov dword ptr [{R + 48:#x}],1
 mov edx,[{CONTEXT:#x}]
 mov [{R + 52:#x}],edx
 mov edx,[eax+0x2eb]
 mov [{R + 56:#x}],edx
 mov dword ptr [{R + 36:#x}],{R + 44:#x}
 mov dword ptr [{R + 40:#x}],{UNITS}
 inc dword ptr [{R + 24:#x}]
 push 0
 push 0
 push {R + 36:#x}
 call {SERIALIZE_CHAT:#x}
writer_out:
 popad
 popfd
 ret 8

# Client chat receive head (ECX = Client, first argument = packet).  Every packet of this protocol is consumed.
receive:
 pushfd
 pushad
 cld
 mov esi,[esp+40]
 mov eax,esi
 mov edx,{16 + 2 * UNITS}
 call {READABLE:#x}
 test eax,eax
 jz receive_prior
 cmp dword ptr [esi],0x12e
 jne receive_prior
 cmp dword ptr [esi+8],{UNITS << 16:#x}
 jne receive_prior
 cmp dword ptr [esi+12],0
 jne receive_prior
 cmp dword ptr [esi+16],{MAGIC:#x}
 jne receive_prior
 cmp dword ptr [{COOP:#x}],1
 jne consumed
 cmp dword ptr [esi+20],1
 jne consumed
 mov eax,[esi+24]
 cmp eax,[{CONTEXT:#x}]
 jne consumed
 call barrier
 test edi,edi
 jz consumed
 cmp dword ptr [edi],1
 jne consumed
 mov eax,[{WORLD:#x}]
 test eax,eax
 jz consumed
 cmp eax,[edi+4]
 jne consumed
 mov ecx,[esp+24]
 cmp ecx,[edi+12]
 jne consumed
 cmp dword ptr [ecx+0x248],0
 jne consumed
 cmp byte ptr [ecx+0x10b],38
 jne consumed
 mov edx,[esi+4]
 mov [{R + 60:#x}],edx
 cmp edx,[edi+24]
 jne consumed
 mov [{R + 4:#x}],eax
 mov eax,[{GAME:#x}]
 mov [{R + 8:#x}],eax
 mov dword ptr [{R + 16:#x}],0
 mov dword ptr [{R + 12:#x}],1
consumed:
 popad
 popfd
 ret 8
receive_prior:
 popad
 popfd
 jmp {previous[RECEIVE]:#x}

# World update.  ESI = the World.  Every register and the flags are passed on.
update:
 pushfd
 pushad
 cmp dword ptr [{R + 12:#x}],1
 jne update_out
 cmp esi,[{R + 4:#x}]
 jne update_out
 cmp esi,[{WORLD:#x}]
 jne drop
 mov eax,[{GAME:#x}]
 cmp eax,[{R + 8:#x}]
 jne drop
 cmp dword ptr [{COOP:#x}],1
 jne drop
 mov eax,[{J:#x}]
 sub eax,3
 cmp eax,7
 jbe drop
 cmp byte ptr [esi+{MULTIPLAYER:#x}],0
 je drop
 call barrier
 test edi,edi
 jz drop
 cmp dword ptr [edi],1
 jne drop
 cmp [edi+4],esi
 jne drop
 cmp dword ptr [edi+28],1
 jne update_out
 # The handoff has started (3 while the Guest map is up, 6 after it): nothing more to do for this World.  Mission 1's is its own record.
 cmp dword ptr [{CONTEXT:#x}],0
 jne update_stock
 cmp dword ptr [{T:#x}],0
 je idle
 jmp update_started
update_stock:
 cmp dword ptr [{B:#x}],0
 je idle
update_started:
 mov dword ptr [{R + 32:#x}],1
 jmp update_out
idle:
 # A message window the Guest still has open is left to the player (or to the closing layer); the ending follows it.
 cmp dword ptr [{POPUP:#x}],0
 jne update_out
 cmp dword ptr [edi+32],4
 je consent
 cmp dword ptr [edi+32],0
 jne update_out
 mov dword ptr [edi+32],4
consent:
 # The game's own End Mission timer (Game+0x19d: +1 delay, +5 due time) still pending: it fires from the main loop.
 mov edx,[{GAME:#x}]
 cmp dword ptr [edx+{TIMER + 1:#x}],0
 jne update_out
 inc dword ptr [{R + 16:#x}]
 cmp dword ptr [{R + 16:#x}],{LIMIT}
 ja drop
 mov ebp,esp
 sub esp,544
 and esp,-16
 fxsave [esp]
 fninit
 fldcw [esp]
 cld
 # Exactly what the script action ``End Mission`` does (0x680bfb..0x680c44): delay 1, due = now + 1, queue the timer.
 mov edx,[{GAME:#x}]
 lea esi,[edx+{TIMER:#x}]
 mov dword ptr [esi+1],1
 call {NOW:#x}
 add eax,1
 adc edx,0
 mov [esi+5],eax
 mov [esi+9],edx
 sub esp,8
 mov [esp],esi
 mov eax,esp
 lea ecx,[esp+4]
 push eax
 push dword ptr [{TIMERS + 4:#x}]
 push ecx
 mov ecx,{TIMERS:#x}
 call {QUEUE:#x}
 add esp,8
 fxrstor [esp]
 mov esp,ebp
 jmp update_out
drop:
 mov dword ptr [{R + 12:#x}],0
update_out:
 popad
 popfd
 jmp {previous[UPDATE]:#x}

# End Mission, after the stock freeze call.  A Guest with an admitted debrief barrier ends only when the Host has.
gate:
 pushfd
 pushad
 cmp dword ptr [{COOP:#x}],1
 jne pass
 mov esi,[{WORLD:#x}]
 test esi,esi
 jz pass
 # The Host has announced its export for this World: the Guest's ending may run.
 cmp dword ptr [{R + 12:#x}],1
 jne closed
 cmp esi,[{R + 4:#x}]
 je pass
closed:
 cmp byte ptr [esi+{MULTIPLAYER:#x}],0
 je pass
 mov eax,[{GAME:#x}]
 test eax,eax
 jz pass
 call barrier
 test edi,edi
 jz pass
 cmp dword ptr [edi],1
 jne pass
 cmp [edi+4],esi
 jne pass
 mov ecx,[edi+12]
 mov eax,[{GAME:#x}]
 cmp ecx,[eax+0xfe]
 jne pass
 cmp dword ptr [ecx+0x248],0
 jne pass
 cmp byte ptr [ecx+0x10b],38
 jne pass
 inc dword ptr [{R + 28:#x}]
 popad
 popfd
 jmp {SKIP:#x}
pass:
 popad
 popfd
 jmp {previous[END]:#x}

# Called by the global runtime reset (New, Join, Load) in front of the previous reset chain.
reset:
 mov dword ptr [{R + 4:#x}],0
 mov dword ptr [{R + 8:#x}],0
 mov dword ptr [{R + 12:#x}],0
 mov dword ptr [{R + 16:#x}],0
 jmp {previous[RESET]:#x}
'''


def build(address, previous=None):
    machine, labels = emitter.assemble(source(previous or PREVIOUS), address, 'receive')
    if len(machine) > hotfix.PAGE:
        raise ValueError('Bounded paired ending page exceeded')
    return machine + bytes(hotfix.PAGE - len(machine)), labels


def plan(raw):
    verify(raw)
    machine, labels = build(hotfix.next_page_address(raw))
    patches = [(RECEIVE, b'\xe9' + hotfix.rel32(RECEIVE, labels['receive']) + b'\x90\x90'),
               (WRITER, b'\xe8' + hotfix.rel32(WRITER, labels['writer'])),
               (UPDATE, b'\xe9' + hotfix.rel32(UPDATE, labels['update'])),
               (END, b'\xe9' + hotfix.rel32(END, labels['gate'])),
               (RESET, b'\xe8' + hotfix.rel32(RESET, labels['reset']))]
    return machine, patches


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)
