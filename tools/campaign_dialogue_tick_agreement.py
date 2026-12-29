"""Alpha 3.2 layer 38: both games agree on one World tick for every shared Bunker dialogue before a service (barter) may act; pending dialogue state is bound to its dialogue.

Native findings on the installed build34 (two Wine clients, 55 ms delay per packet, 2026-11-26, ``~/claude/alpha32-native/evidence/b35/``):

A. A Guest-initiated Recruits dialogue paused the Guest **19 ticks behind** the Host with ordinary input (Nov 24 human log: 13).  Layer 35 corrects this for a Recruits Prepare only.
B. **Barter:** with a split of 13 ticks (test-only write letting the Host run on inside the open Quartermaster dialogue) the first staged item was rejected by the receiver's counter test
   (``campaign_barter_transactions``: ``cmp [esi+24],eax``, receive guard 4), the sender waited for an acknowledgment that cannot come and 20 s later the merchant watchdog (layer 5)
   ended the game on the Host ("Shared dialogue could not recover safely"); the Guest then lost its server.

Design (Sol, build34 review, item 2: explicit target, authenticated transport, bound pending state, gate service actions, a Guest ahead is refused):

* Once per dialogue binding, when the dialogue is open, held and idle on both (state 2, paused, phase 19 and peer 19, no close request), the **Host** sends ``AGREE(serial, its counter,
  initiator, NPC)`` on the original reliable chat transport used by the barter transactions (the native Server stamps the sender; only the partner's packets are accepted).  It repeats it
  every ``RESEND_MS`` up to ``TRIES`` times while unanswered, and starts a new agreement if its own counter ever differs from the agreed one.
* The **Guest** answers ``REACHED`` when its counter equals the target.  If it is up to ``MAX_BEHIND`` ticks behind it releases its dialogue tick, so the stock tick consumes the Host's queued
  ticks (the technique of layer 35, no counter is written and no queued work is discarded), and answers ``REACHED`` at the target.  Ahead, further behind or not there within
  ``CATCHUP_MS``: ``REFUSED``.  Nothing is stepped backwards and the Host is not stepped.
* **Gate:** the barter transaction's ``ready`` test (stage, quantity, Offer) now also requires an agreement for the live dialogue at the current counter.  A refused or missing agreement
  leaves the buttons without effect; Done still works, and talking to the trader again makes a new agreement.  Before this layer the same situation ended the game after 20 s.
* **Binding:** the agreement, layer 35's remembered Prepare and the held Done belong to one World, GameMain, dialogue admission, Client and partner.  Anything else is dropped, so a stale
  record cannot act in a replaced or reloaded dialogue (Sol: Done serial reuse, stale catch-up state).
* **Done ordering:** a Guest that has answered Ready (``Q==2``) keeps Done held until the Commit or Abort arrives, for at most ``HOLD_MS`` (the shared recovery's own bound; build34 used 3 s,
  after which Done could overtake a very late Commit).  A lost partner is handled by the stock session loss and layer 37.

Five re-pointed instructions of accepted pages, one new page; every accepted page stays byte for byte and no check is removed.

``G`` (``0x1551e00``, zero-filled writable ``.bsavdat``, never saved): +0 binding (World, GameMain, admission, Client, partner, NPC, initiator), +28 Host serial, +32 Host state (0 none,
1 sent, 2 agreed, 3 refused/unanswered), +36 sent time, +40 tries, +44 agreed counter, +48 Guest catching up, +52 target, +56 serial answered, +60 since, +64 Guest state (1 catching up,
2 reached, 3 refused), +68 last serial seen; +72 sends, +76 agreements, +80 refusals, +84 rejected packets, +88 catch-ups, +92 dropped layer-35 records; +96 send view and payload;
+144 layer-35 binding (World, GameMain, admission, partner); +160 held Done (admission, Client, request serial, since).
"""
from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_hotfix_layer as hotfix
from tools.campaign_session_lifecycle import offset

D, Q = 0xa45000, 0xd18000
C = 0x1551c00                                   # layer 35's remembered Prepare
G, G_BYTES = 0x1551e00, 192
WORLD, GAME, TICK, READABLE = 0x8bc564, 0x8bc384, 0x7fc14c, 0xd0f86e
CLIENT_VTABLE, SERIALIZE_CHAT = 0x824ec0, 0x6347f0
MAGIC, PAYLOAD_BYTES, PACKET_BYTES = 0x31524741, 32, 48        # 'AGR1'; 12e packet header 16 bytes + 16 UTF-16 units
AGREE, REACHED, REFUSED = 1, 2, 3
MAX_BEHIND, CATCHUP_MS, RESEND_MS, TRIES, HOLD_MS = 64, 5000, 1000, 10, 20000

RECEIVE_SITE, RECEIVE_BYTES = 0x632ed0, 7                       # client chat receive head: jmp <previous chain> ; nop ; nop
TICK_SITE, DONE_SITE = 0x15568e8, 0x15569d1                     # layer 35 re-pointed both (jmp rel32 + nops)
GUEST_SITE = 0x15f6a09                                          # layer 35 re-pointed: jne guest_behind
READY_SITE, READY_OLD, SETTLED = 0x155880a, bytes.fromhex('e816000000'), 0x1558825      # barter ready: call settled
EPISODE_SITE = 0x16063b8                                        # layer 37 re-pointed: call episode
PAUSE, PRIOR, DONE_NEXT, DONE_BLOCKED = 0x1556912, 0x1556932, 0x15569e3, 0x15569dd
CONTEXT = {
    SETTLED: bytes.fromhex('833d0053a40000'),                   # settled: cmp dword [T],0
    SETTLED - 6: bytes.fromhex('b801000000c3'),                 # ready's success return, directly before settled
    PAUSE: bytes.fromhex('ff055c50a400'),                       # pause_return: inc dword [D+92]
    PRIOR: bytes.fromhex('619d'),                               # tick_prior: popad ; popfd
    DONE_NEXT - 6: bytes.fromhex('ff056450a400'),               # blocked: inc [D+100]
    DONE_NEXT: bytes.fromhex('619d31c0c20400'),                 # popad ; popfd ; xor eax,eax ; ret 4
}
# Literal constants (the launcher has no assembler).  Earlier layers already verify the receive head, tick, Done, Guest and episode sites; only the barter site is new.
HOOK_SPANS = ((READY_SITE, 5),)


def seams(raw):
    """The previous targets of the re-pointed instructions, verified by shape."""
    def read(address, size):
        at = offset(raw, address, size)
        return raw[at:at + size]
    for address, expected in ((READY_SITE, READY_OLD), *CONTEXT.items()):
        if read(address, len(expected)) != expected:
            raise ValueError(f'Exact accepted dialogue agreement seam required at {address:#x}')
    head = read(RECEIVE_SITE, RECEIVE_BYTES)
    if head[0] != 0xe9 or head[5:] != b'\x90\x90':
        raise ValueError('Exact re-pointed chat receive head required')
    for address, size in ((TICK_SITE, 7), (DONE_SITE, 10)):
        data = read(address, size)
        if data[0] != 0xe9 or data[5:] != b'\x90' * (size - 5):
            raise ValueError(f'Exact re-pointed dialogue instruction required at {address:#x}')
    if read(GUEST_SITE, 2) != b'\x0f\x85':
        raise ValueError('Exact re-pointed Guest Prepare branch required')
    if read(EPISODE_SITE, 1) != b'\xe8':
        raise ValueError('Exact re-pointed episode reset call required')
    relative = lambda address, skip: address + skip + 4 + int.from_bytes(read(address + skip, 4), 'little', signed=True)
    return dict(receive=relative(RECEIVE_SITE, 1), tick=relative(TICK_SITE, 1), done=relative(DONE_SITE, 1), behind=relative(GUEST_SITE, 2), episode=relative(EPISODE_SITE, 1))


def source(s):
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global receive,tick_agree,done_agree,behind_bind,agreed,episode

# EAX 1 when the live dialogue is open, held and idle on both and G is bound to it (a new dialogue starts with empty state).
healthy:
 cmp dword ptr [{D:#x}],2
 jne no
 cmp dword ptr [{D + 88:#x}],1
 jne no
 cmp dword ptr [{D + 176:#x}],19
 jne no
 cmp dword ptr [{D + 196:#x}],19
 jne no
 cmp dword ptr [{D + 180:#x}],0
 jne no
 mov eax,[{GAME:#x}]
 test eax,eax
 jz no
 cmp eax,[{D + 8:#x}]
 jne no
 mov eax,[{WORLD:#x}]
 cmp eax,[{D + 4:#x}]
 jne no
 mov eax,[{D + 160:#x}]
 mov edx,0x24c
 call {READABLE:#x}
 test eax,eax
 jz no
 mov eax,[{D + 160:#x}]
 cmp dword ptr [eax],{CLIENT_VTABLE:#x}
 jne no
 call bound
 test eax,eax
 jnz yes
 mov eax,[{D + 4:#x}]
 mov [{G:#x}],eax
 mov eax,[{D + 8:#x}]
 mov [{G + 4:#x}],eax
 mov eax,[{D + 260:#x}]
 mov [{G + 8:#x}],eax
 mov eax,[{D + 160:#x}]
 mov [{G + 12:#x}],eax
 mov eax,[{D + 168:#x}]
 mov [{G + 16:#x}],eax
 mov eax,[{D + 16:#x}]
 mov [{G + 20:#x}],eax
 mov eax,[{D + 12:#x}]
 mov [{G + 24:#x}],eax
 call forget
yes:
 mov eax,1
 ret
no:
 xor eax,eax
 ret

# EAX 1 when G is bound to the current dialogue (no rebinding).
bound:
 mov eax,[{D + 4:#x}]
 cmp eax,[{G:#x}]
 jne no
 mov eax,[{D + 8:#x}]
 cmp eax,[{G + 4:#x}]
 jne no
 mov eax,[{D + 260:#x}]
 cmp eax,[{G + 8:#x}]
 jne no
 mov eax,[{D + 160:#x}]
 cmp eax,[{G + 12:#x}]
 jne no
 mov eax,[{D + 168:#x}]
 cmp eax,[{G + 16:#x}]
 jne no
 mov eax,[{D + 16:#x}]
 cmp eax,[{G + 20:#x}]
 jne no
 mov eax,[{D + 12:#x}]
 cmp eax,[{G + 24:#x}]
 je yes
 jmp no

# Agreement state of one dialogue (the Host serial +28 only ever grows).
forget:
 mov dword ptr [{G + 32:#x}],0
 mov dword ptr [{G + 36:#x}],0
 mov dword ptr [{G + 40:#x}],0
 mov dword ptr [{G + 44:#x}],0
 mov dword ptr [{G + 48:#x}],0
 mov dword ptr [{G + 52:#x}],0
 mov dword ptr [{G + 56:#x}],0
 mov dword ptr [{G + 60:#x}],0
 mov dword ptr [{G + 64:#x}],0
 mov dword ptr [{G + 68:#x}],0
 ret

counter:
 mov eax,[{WORLD:#x}]
 mov eax,[eax+0x2eb]
 ret

# Layer 35's remembered Prepare belongs to the dialogue that armed it.
stale_behind:
 cmp dword ptr [{C:#x}],1
 jne stale_done
 mov eax,[{D + 4:#x}]
 cmp eax,[{G + 144:#x}]
 jne stale_drop
 mov eax,[{D + 8:#x}]
 cmp eax,[{G + 148:#x}]
 jne stale_drop
 mov eax,[{D + 260:#x}]
 cmp eax,[{G + 152:#x}]
 jne stale_drop
 mov eax,[{D + 168:#x}]
 cmp eax,[{G + 156:#x}]
 je stale_done
stale_drop:
 mov dword ptr [{C:#x}],0
 inc dword ptr [{G + 92:#x}]
stale_done:
 ret

# guest_prepare found another counter (EAX = request serial, EDX = this counter): bind what layer 35 may remember.
behind_bind:
 push eax
 mov eax,[{D + 4:#x}]
 mov [{G + 144:#x}],eax
 mov eax,[{D + 8:#x}]
 mov [{G + 148:#x}],eax
 mov eax,[{D + 260:#x}]
 mov [{G + 152:#x}],eax
 mov eax,[{D + 168:#x}]
 mov [{G + 156:#x}],eax
 pop eax
 jmp {s['behind']:#x}

# EAX = operation, EBX = serial, ESI = target counter.  The native serializer copies the view before it returns.
send:
 mov [{G + 108:#x}],eax
 mov dword ptr [{G + 104:#x}],{MAGIC:#x}
 mov [{G + 112:#x}],ebx
 mov [{G + 116:#x}],esi
 mov eax,[{D + 12:#x}]
 mov [{G + 120:#x}],eax
 mov eax,[{D + 16:#x}]
 mov [{G + 124:#x}],eax
 call counter
 mov [{G + 128:#x}],eax
 mov dword ptr [{G + 132:#x}],0
 mov dword ptr [{G + 96:#x}],{G + 104:#x}
 mov dword ptr [{G + 100:#x}],{PAYLOAD_BYTES // 2}
 inc dword ptr [{G + 72:#x}]
 push 0
 push 0
 push {G + 96:#x}
 mov ecx,[{D + 160:#x}]
 call {SERIALIZE_CHAT:#x}
 ret

# The dialogue's pause decision (inside its pushfd+pushad).  Layer 35's catch-up keeps priority; its page then decides the ordinary pause.
tick_agree:
 call stale_behind
 cmp dword ptr [{C:#x}],1
 je layer35
 call healthy
 test eax,eax
 jz layer35
 mov eax,[{D + 160:#x}]
 cmp dword ptr [eax+0x248],0
 jne host_service
 cmp dword ptr [{G + 48:#x}],1
 jne layer35
 call counter
 cmp eax,[{G + 52:#x}]
 je guest_reached
 ja guest_failed
 call dword ptr [{TICK:#x}]
 sub eax,[{G + 60:#x}]
 cmp eax,{CATCHUP_MS}
 jae guest_failed
 jmp {PRIOR:#x}
guest_reached:
 mov dword ptr [{G + 48:#x}],0
 mov dword ptr [{G + 64:#x}],2
 mov eax,{REACHED}
 jmp guest_answer
guest_failed:
 mov dword ptr [{G + 48:#x}],0
 mov dword ptr [{G + 64:#x}],3
 inc dword ptr [{G + 80:#x}]
 mov eax,{REFUSED}
guest_answer:
 cld
 mov ebx,[{G + 56:#x}]
 mov esi,[{G + 52:#x}]
 call send
 jmp layer35
host_service:
 cmp dword ptr [{G + 32:#x}],0
 je host_new
 cmp dword ptr [{G + 32:#x}],2
 jne host_waiting
 call counter
 cmp eax,[{G + 44:#x}]
 je layer35
 jmp host_new
host_waiting:
 cmp dword ptr [{G + 32:#x}],1
 jne layer35
 call dword ptr [{TICK:#x}]
 sub eax,[{G + 36:#x}]
 cmp eax,{RESEND_MS}
 jb layer35
 cmp dword ptr [{G + 40:#x}],{TRIES}
 jb host_send
 mov dword ptr [{G + 32:#x}],3
 inc dword ptr [{G + 80:#x}]
 jmp layer35
host_new:
 inc dword ptr [{G + 28:#x}]
 mov dword ptr [{G + 32:#x}],1
 mov dword ptr [{G + 40:#x}],0
host_send:
 inc dword ptr [{G + 40:#x}]
 call dword ptr [{TICK:#x}]
 mov [{G + 36:#x}],eax
 cld
 call counter
 mov esi,eax
 mov eax,{AGREE}
 mov ebx,[{G + 28:#x}]
 call send
layer35:
 jmp {s['tick']:#x}

# Client chat receive head (thiscall, ECX = Client, first argument = packet).  Every packet of this protocol is consumed.
receive:
 pushfd
 pushad
 cld
 mov esi,[esp+40]
 mov eax,esi
 mov edx,{PACKET_BYTES}
 call {READABLE:#x}
 test eax,eax
 jz receive_prior
 cmp dword ptr [esi],0x12e
 jne receive_prior
 cmp dword ptr [esi+8],{(PAYLOAD_BYTES // 2) << 16:#x}
 jne receive_prior
 cmp dword ptr [esi+12],0
 jne receive_prior
 cmp dword ptr [esi+16],{MAGIC:#x}
 jne receive_prior
 mov eax,[esp+24]
 cmp eax,[{D + 160:#x}]
 jne rejected
 call healthy
 test eax,eax
 jz rejected
 mov esi,[esp+40]
 # Own broadcasts echo back; only the partner's native sender ID is accepted.
 mov eax,[esi+4]
 cmp eax,[{D + 164:#x}]
 je consumed
 cmp eax,[{D + 168:#x}]
 jne rejected
 mov eax,[{D + 160:#x}]
 cmp dword ptr [eax+0x248],0
 jne host_receive
 cmp dword ptr [esi+20],{AGREE}
 jne rejected
 mov eax,[esi+32]
 cmp eax,[{D + 12:#x}]
 jne rejected
 mov eax,[esi+36]
 cmp eax,[{D + 16:#x}]
 jne rejected
 mov ebx,[esi+24]
 test ebx,ebx
 jz rejected
 cmp ebx,[{G + 68:#x}]
 jb rejected
 jne evaluate
 mov eax,[esi+28]
 cmp eax,[{G + 52:#x}]
 jne evaluate
 # A repeated request: repeat the answer already given.
 cmp dword ptr [{G + 64:#x}],2
 jne repeat_refusal
 call counter
 cmp eax,[{G + 52:#x}]
 jne consumed
 mov eax,{REACHED}
 jmp reply
repeat_refusal:
 cmp dword ptr [{G + 64:#x}],3
 jne consumed
 mov eax,{REFUSED}
 jmp reply
evaluate:
 mov [{G + 68:#x}],ebx
 mov [{G + 56:#x}],ebx
 mov eax,[esi+28]
 mov [{G + 52:#x}],eax
 mov dword ptr [{G + 48:#x}],0
 call counter
 mov edx,[{G + 52:#x}]
 sub edx,eax
 jz reached_now
 cmp edx,{MAX_BEHIND}
 ja refuse_now
 call dword ptr [{TICK:#x}]
 mov [{G + 60:#x}],eax
 mov dword ptr [{G + 64:#x}],1
 mov dword ptr [{G + 48:#x}],1
 inc dword ptr [{G + 88:#x}]
 jmp consumed
reached_now:
 mov dword ptr [{G + 64:#x}],2
 mov eax,{REACHED}
 jmp reply
refuse_now:
 mov dword ptr [{G + 64:#x}],3
 inc dword ptr [{G + 80:#x}]
 mov eax,{REFUSED}
reply:
 mov ebx,[{G + 56:#x}]
 mov esi,[{G + 52:#x}]
 call send
 jmp consumed
host_receive:
 mov eax,[esi+24]
 cmp eax,[{G + 28:#x}]
 jne rejected
 cmp dword ptr [{G + 32:#x}],1
 je host_answer
 cmp dword ptr [{G + 32:#x}],3
 jne consumed
host_answer:
 cmp dword ptr [esi+20],{REFUSED}
 jne host_reached
 mov dword ptr [{G + 32:#x}],3
 inc dword ptr [{G + 80:#x}]
 jmp consumed
host_reached:
 cmp dword ptr [esi+20],{REACHED}
 jne rejected
 call counter
 cmp [esi+28],eax
 jne consumed
 cmp [esi+40],eax
 jne rejected
 mov [{G + 44:#x}],eax
 mov dword ptr [{G + 32:#x}],2
 inc dword ptr [{G + 76:#x}]
 jmp consumed
rejected:
 inc dword ptr [{G + 84:#x}]
consumed:
 popad
 popfd
 ret 8
receive_prior:
 popad
 popfd
 jmp {s['receive']:#x}

# Barter ready: an agreement for this dialogue at this counter, then the original settled test.  Clobbers EAX only.
agreed:
 push ecx
 push edx
 call healthy
 test eax,eax
 jz not_agreed
 call counter
 mov ecx,eax
 mov edx,[{D + 160:#x}]
 cmp dword ptr [edx+0x248],0
 jne agreed_host
 cmp dword ptr [{G + 64:#x}],2
 jne not_agreed
 cmp ecx,[{G + 52:#x}]
 jne not_agreed
 jmp agreed_yes
agreed_host:
 cmp dword ptr [{G + 32:#x}],2
 jne not_agreed
 cmp ecx,[{G + 44:#x}]
 jne not_agreed
agreed_yes:
 pop edx
 pop ecx
 jmp {SETTLED:#x}
not_agreed:
 pop edx
 pop ecx
 xor eax,eax
 ret

# The initiator's Done, all of the dialogue's own conditions already passed (inside its pushfd+pushad).
done_agree:
 call stale_behind
 cmp dword ptr [{C:#x}],1
 je hold
 cmp dword ptr [{G + 48:#x}],1
 jne done_commit
 call bound
 test eax,eax
 jnz hold
done_commit:
 cmp dword ptr [{Q:#x}],2
 jne grant
 call dword ptr [{TICK:#x}]
 mov edx,[{D + 260:#x}]
 cmp edx,[{G + 160:#x}]
 jne hold_start
 mov edx,[{D + 160:#x}]
 cmp edx,[{G + 164:#x}]
 jne hold_start
 mov edx,[{Q + 24:#x}]
 cmp edx,[{G + 168:#x}]
 jne hold_start
 sub eax,[{G + 172:#x}]
 cmp eax,{HOLD_MS}
 jb hold
grant:
 mov dword ptr [{D + 180:#x}],1
 jmp {DONE_NEXT:#x}
hold_start:
 mov [{G + 172:#x}],eax
 mov edx,[{D + 260:#x}]
 mov [{G + 160:#x}],edx
 mov edx,[{D + 160:#x}]
 mov [{G + 164:#x}],edx
 mov edx,[{Q + 24:#x}]
 mov [{G + 168:#x}],edx
hold:
 jmp {DONE_BLOCKED:#x}

# A player-selected New / Join / Load: forget every dialogue binding, then continue the previous episode reset.
episode:
 pushfd
 mov dword ptr [{G:#x}],0
 mov dword ptr [{G + 4:#x}],0
 mov dword ptr [{G + 32:#x}],0
 mov dword ptr [{G + 48:#x}],0
 mov dword ptr [{G + 64:#x}],0
 mov dword ptr [{G + 68:#x}],0
 mov dword ptr [{G + 144:#x}],0
 mov dword ptr [{G + 160:#x}],0
 mov dword ptr [{G + 164:#x}],0
 popfd
 jmp {s['episode']:#x}
'''


def build(address, s):
    machine, labels = emitter.assemble(source(s), address, 'receive')
    if len(machine) > hotfix.PAGE:
        raise ValueError('Bounded dialogue agreement page exceeded')
    return machine + bytes(hotfix.PAGE - len(machine)), labels


def plan(raw):
    s = seams(raw)
    at = offset(raw, G, G_BYTES)
    if any(raw[at:at + G_BYTES]):
        raise ValueError('Zero-filled scratch words required')
    machine, labels = build(hotfix.next_page_address(raw), s)

    def jump(site, label, size):
        return site, b'\xe9' + hotfix.rel32(site, labels[label]) + b'\x90' * (size - 5)
    return machine, [jump(RECEIVE_SITE, 'receive', RECEIVE_BYTES), jump(TICK_SITE, 'tick_agree', 7), jump(DONE_SITE, 'done_agree', 10),
                     (GUEST_SITE, b'\x0f\x85' + hotfix.rel32(GUEST_SITE + 1, labels['behind_bind'])),
                     (READY_SITE, b'\xe8' + hotfix.rel32(READY_SITE, labels['agreed'])),
                     (EPISODE_SITE, b'\xe8' + hotfix.rel32(EPISODE_SITE, labels['episode']))]


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)
