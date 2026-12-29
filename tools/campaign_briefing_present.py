"""Alpha 3.2 layer 24b (briefing sequence, steps 2 and 3): the original mission briefing is presented on BOTH clients after admission, both Worlds are held, only the Host starts the mission.

Owner decisions (2026-11-24): Host-only START MISSION; the Guest is a passive observer that cannot dismiss, advance or interrupt the briefing.  Specification: Opus report M
(``poc/alpha32/opus/M_REPORT.md``; every site below re-verified in the shipped image).  Layer 24a (``campaign_briefing_suppress``) stops the Host's parked Freeport / Rock Falls World
from opening the Pip-Boy briefing before the curtain and records a token (``B`` = ``0x1551400``: state 1 SUPPRESSED, the mission number).  This layer adds three hooks and one RX page:

* **Receive (``0x632ed0``)**: a stub in front of the chain head ``0x162f288`` recognises the fixed 132-byte all-chat packet that carries the magic ``'FTBR'`` at ``+0x10`` (kind OPEN/DONE, mission,
  brief id, the Host's voice path).  Every packet with the magic is SWALLOWED (``ret 8``), so nothing reaches the native chat.  It is acted on only by a Guest (``Client+0x10b == 38``), only when
  ``this`` is the current Client (``[[0x8bc384]+0xfe]``), the size/words match, the sender equals the id of the single other member of the Client's circular member list (the walk of
  ``campaign_cinematic_playback.members``), the mission equals the context word ``[0xd02000]`` and the id is not the last completed one; the voice path must be a relative printable ``....mp3`` path without ``:`` or ``..`` (native evidence: the engine builds it from fragments, it does not necessarily start with ``locale/``).
  The stub only RECORDS the message (``B+0x40`` ..); all action happens in the tick.
* **Tick hop (``0xd116df``)**: the end of the World tick chain (the target is the context router ``0xd0037f``).  While a briefing is PRESENTING on that client the hop returns to the tick
  epilogue ``0x4fc178`` with ``al = 0`` (the World is not simulated; the pane's own ``0x4fc800(1)`` does NOT hold an MP World, Opus M4) and otherwise runs the drive state machine inside the
  accepted fxsave/fninit frame.  **Host**: when the token is SUPPRESSED and the World is the admitted multiplayer World (``J == 1``, ``World+0x7c9 == 1``, the context equals the token's
  mission, Game vtable ``0x801ac8``, ``Game+0x156`` in {0, 14}, the byte ``+0x15a``, the dword ``+0x15c`` and ``+0x136`` all 0, the story idle, no cinematic, the curtain down, a peer member present) it copies its own voice path
  ``[0x8bc454]`` (a UTF-16 engine String, narrowed to ASCII), sends OPEN, and presents: ``[0x89ccb8] = 2; [0x8bc464] = 1; [0x8bc45c] = 0; [0x8bc460] = 0; 0x471ad0(0xb)`` (the stock block ``0x4712e8..0x471309``).  It re-sends OPEN every 3 s while
  presenting.  **Guest**: a recorded OPEN that passes the same readiness checks assigns the voice String (``0x6c8bf0`` / ``0x6c8e80``, the sequence of ``0x4b8307..0x4b8351``) and presents; it closes on
  DONE, after 10 s of silence, when ``J`` leaves 1 or if its pane disappears.  A Host whose pane disappears by another route counts as DONE.
* **START MISSION (``0x471ad0`` head)**: a guard in front of the layer-2 chain (``0x1636000``).  While PRESENTING and the pane is open it acts on the six known caller routes (``0x4b9c86`` START
  MISSION/back, ``0x47320b``/``0x47325d`` Escape/Return, ``0x4ba11d`` the Pip-Boy off button, ``0x471ab5``/``0x471abe`` the screen toggles).  **Host**: the START MISSION, Escape/Return and off routes send DONE
  (re-sent twice more by the drive) and fall through to the stock close; the toggles are swallowed.  **Guest**: all six are swallowed (counter ``B+0x38``).  A guard that does not apply
  (the opening call itself, the Guest's own scripted close, any other caller or state) falls through to ``0x1636000`` unchanged.

**Mission 1** (owner decision 2026-11-24, Opus N): layer 24a also ARMS the briefing of a co-op New Campaign on BOTH clients (state 1, mission key 1, ``B+0x190`` = the World, ``B+0x19c`` = the arming tick).
There is no Host-parked World and J stays 0, so the role comes from ``Client+0x10b`` (1 Host, 38 Guest), the mission key of context 0 is 1 and the story page is ``0x945000``.  Both clients hold their World
from the first tick (the intro movie runs at the first tick of the unheld World).  The Guest sends a READY packet (kind 3) once a second while it is ready; the Host presents when it is ready AND has
a READY (or after 90 s), sends OPEN without a voice (both clients registered the briefing, voice included, locally) and the rest is the Freeport / Rock Falls sequence.  A client that is never ready, whose
World is not the armed World, or whose J leaves 0 drops the hold after 90 s at the latest.

**Admission identity** (Sol review of build27): a pending or presented briefing is bound to the Game, World, Client object, its own and its peer's DirectPlay id, the session generation
(the menu episode serial ``[0xd0e08c]`` and the delivery epoch ``J+16``), the mission and the admission id.  The drive binds Game and World and, when the peer is first established, the session part
(a READY heard before that is refused; the Guest repeats it every second).  A change of any part ends the hold and the pane without presenting, never carries READY, OPEN or ACK to the new session, and terminal
messages (DONE / CANCEL, with the bound mission and admission) are sent only while the Client, its id and the peer id are the bound ones.  A READY counts for 5 s and a READY
without the ready flag withdraws it.

**One eligibility rule** (Sol review of build31): ``eligible`` (co-op, the admission's own context word, the reconnect state, the World of the admission's state, Game and session) decides
network receive (READY, ACK, OPEN, DONE, CANCEL), the presenting drive and the Host's completion routes alike.  An ineligible admission is never acknowledged or completed: a Host click
releases it (CANCEL to the bound peer only), whether or not the Guest had acknowledged.  The Mission 1 admission requires the context word 0 in both armed holds.

The token is process memory only; a Host that loses it (crash) simply gets no briefing (the text stays in the Pip-Boy notes).  Loss/robustness: DirectPlay delivers the chat reliably; a Guest that
never receives OPEN misses the briefing and is never held; a Host click ends the Host's own hold once the Guest has acknowledged; a Guest hold always ends by DONE or CANCEL, 45 s of silence, a changed admission or session, or leaving J == 1.
"""
from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_hotfix_layer as hotfix
from tools.campaign_session_lifecycle import offset

COOP = 0x948000
J = 0x1581dc0
EPISODE = 0xd0e08c                              # the menu episode serial (campaign_session_lifecycle DATA+12): every player-selected New / Join / Load starts another
GAME, WORLD, CONTEXT = 0x8bc384, 0x8bc564, 0xd02000
B = 0x1551400
MAGIC = 0x52425446                              # 'FTBR'
READABLE, SEND = 0x15a286e, 0x6347f0
TICK = 0x7fc14c                                 # kernel32!GetTickCount IAT slot
CURTAIN_STATE, CINEMATIC = 0x1540040, 0x1553100
STORY = {1: 0x945000, 2: 0xb45000, 3: 0xc45000}
STR_NEW, STR_ASSIGN, STR_FREE, STR_DEFAULT = 0x6c8bf0, 0x6c8e80, 0x6c4e50, 0x82ea44
VOICE_GLOBAL, PIPBOY_FLAG, UI_FLAG, UI_TITLE, UI_MODE = 0x8bc454, 0x8bc464, 0x89ccb8, 0x8bc460, 0x8bc45c
OPEN_UI = 0x471ad0
RX_SITE, GUARD_SITE, HOP_SITE = 0x632ed0, 0x471ad0, 0xd116df
RX_NEXT, GUARD_NEXT, HOP_NEXT, TICK_EPILOGUE = 0x162f288, 0x1636000, 0xd0037f, 0x4fc178
ROUTES_SWALLOW = (0x471ab5, 0x471abe)
ROUTES_HOST_DONE = (0x4b9c86, 0x47320b, 0x47325d, 0x4ba11d)
STATE_PAGES = {'resend_ms': 3000, 'done_ms': 1000, 'silence_ms': 45000, 'voice_max': 96, 'ready_ms': 1000, 'm1_cap_ms': 90000, 'guest_cap_ms': 120000, 'ack_ms': 1000, 'ack_timeout_ms': 20000,
               'ready_window_ms': 60000, 'ack_stale_ms': 45000, 'ready_fresh_ms': 5000}
PAGES = 2                                       # the page group of this layer (the admission binding no longer fits in one page)
SITE_BYTES = {RX_SITE: bytes.fromhex('e9b3c3ff009090'), GUARD_SITE: bytes.fromhex('e92b451c019090'), HOP_SITE: bytes.fromhex('e99becfeff')}
CONTEXT_BYTES = {
    RX_NEXT: bytes.fromhex('9c60fc8b742428'),            # the receive chain head: pushfd ; pushad ; cld ; mov esi,[esp+0x28]
    GUARD_NEXT: bytes.fromhex('9c608b4424243d0b324700'),   # layer 2's guard head: pushfd ; pushad ; mov eax,[esp+0x24] ; cmp eax,0x47320b
    HOP_NEXT: bytes.fromhex('9c833d0020d00000'),         # the context router head: pushf ; cmp dword [0xd02000],0
    TICK_EPILOGUE: bytes.fromhex('5f5e5bc21000'),        # pop edi ; pop esi ; pop ebx ; ret 0x10
    0x6347f0: bytes.fromhex('51535556'),                 # the chat send routine (thiscall, ret 0xc): push ecx ; push ebx ; push ebp ; push esi
    0x6c8bf0: bytes.fromhex('8b54240456'),               # String(const char*, max): mov edx,[esp+4] ; push esi
    0x6c8e80: bytes.fromhex('56'),                       # String::operator=: push esi
    0x6c4e50: None,
}
del CONTEXT_BYTES[0x6c4e50]
EXPECTED_JUMPS = {RX_SITE: RX_NEXT, GUARD_SITE: GUARD_NEXT, HOP_SITE: HOP_NEXT}


def verify(raw):
    for address, expected in SITE_BYTES.items():
        at = offset(raw, address, len(expected))
        if raw[at] != 0xe9:
            raise ValueError(f'Exact live briefing hook site required at {address:#x}')
        if hotfix.jump_target(raw, address) != EXPECTED_JUMPS[address]:
            raise ValueError(f'The jump at {address:#x} must still lead to {EXPECTED_JUMPS[address]:#x}')
        if raw[at + 5:at + len(expected)] != expected[5:]:
            raise ValueError(f'Exact live briefing hook padding required at {address:#x}')
    for address, expected in CONTEXT_BYTES.items():
        at = offset(raw, address, len(expected))
        if raw[at:at + len(expected)] != expected:
            raise ValueError(f'Exact live briefing context bytes required at {address:#x}')


def b(offset_):
    return f'{B + offset_:#x}'


def source():
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global rx_head,guard_head,hop_head
# State B: +0 state (1 SUPPRESSED, 3 PRESENTING, 5 DONE, 6 DROPPED), +4 mission, +8 suppress count, +0xc brief id, +0x14/+0x18 token tick/J (24a), +0x1c open tick,
# +0x20 last OPEN send tick, +0x24 DONE sends left, +0x28 DONE tick, +0x2c fault, +0x30 UI mode after open, +0x38 swallowed clicks, +0x40 rx kind (1 OPEN, 2 DONE),
# +0x44 rx id, +0x48 rx mission, +0x4c voice length, +0x50 rx seq, +0x54 rx tick, +0x58 closing flag, +0x5c last done id, +0x60 sent, +0x64 accepted, +0x68 rejected,
# +0x6c prefix swallowed, +0x70 last reject reason, +0x74 presents, +0x78 held frames, +0x80 voice (96), +0xe0..+0xe8 member-walk scratch, +0xf0/+0xf4 scratch,
# +0xf8 send view (-> +0x100), +0xfc char count (58), +0x100 payload (116 bytes).
# Token binding: +0xc the admission id (the Guest creates it, every message of that admission carries it), +0x174 the role bound to the token, +0x178 the Game it was bound to, +0x17c a peer was seen,
# +0x190 the admission World, +0x1b0 the presented World, +0x1bc the ready flag of the next READY.  +0x40/+0x44 hold the one PENDING message of the admission; the ACTIVE briefing is +0xc.
# Session identity, bound once per admission by the drive when the peer is first established (after the Game and World): +0x1f0 the Client object, +0x188 its own DirectPlay id,
# +0x1f4 the peer's id, +0x1f8 the menu episode, +0x1fc the delivery epoch (J+16).  READY (+0x180, expiring after 5 s), OPEN, ACK, DONE and CANCEL count only while the bound Game and that
# identity are unchanged; the Host accepts no READY before its drive has bound the Game and the World.

# ---- receive: entered at the head of the native chat receive (ecx = Client, [esp+4] = packet, [esp+8] = size) ----
rx_head:
 pushfd
 pushad
 mov esi,[esp+40]
 mov ebx,[esp+44]
 cmp ebx,20
 jb rx_pass
 mov eax,esi
 mov edx,20
 call {READABLE:#x}
 test eax,eax
 jz rx_pass
 cmp dword ptr [esi],0x12e
 jne rx_pass
 cmp dword ptr [esi+16],{MAGIC:#x}
 jne rx_pass
 inc dword ptr [{b(0x6c)}]
 call rx_check
 test eax,eax
 jnz rx_swallow
 inc dword ptr [{b(0x68)}]
rx_swallow:
 popad
 popfd
 ret 8
rx_pass:
 popad
 popfd
 jmp {RX_NEXT:#x}

# esi = packet, ebx = size; EAX = 1 when accepted and recorded, else 0 with the reason in B+0x70.  ECX of the hooked function is at [esp+28] here.
rx_check:
 cmp ebx,132
 jne r1
 cmp dword ptr [esi+8],0x3a0000
 jne r1
 cmp dword ptr [esi+12],0
 jne r1
 call game_client
 mov edi,eax
 test edi,edi
 jz r2
 cmp edi,[esp+28]
 jne r2
 movzx eax,byte ptr [edi+0x10b]
 cmp eax,38
 je rx_member
 cmp eax,1
 jne r3
 mov eax,[esi+0x14]
 cmp eax,3
 je rx_member
 cmp eax,4
 jne r3
rx_member:
 call peer_id
 test eax,eax
 jz r4
 cmp eax,[esi+4]
 jne r4
 mov ebp,[esi+0x1c]
 test ebp,ebp
 jz r6
 call ctx_key
 cmp eax,[esi+0x18]
 jne r5
 mov eax,[esi+0x14]
 cmp eax,3
 je rx_ready
 cmp eax,4
 je rx_ack
 cmp byte ptr [edi+0x10b],38
 jne r10
 cmp eax,2
 je rx_done
 cmp eax,5
 je rx_done
 cmp eax,1
 jne r10
 call rx_admission
 test eax,eax
 jnz rx_refuse
 cmp dword ptr [{b(0)}],3
 je rx_record
 mov edx,[esi+0x20]
 cmp edx,{STATE_PAGES['voice_max']}
 ja r8
 call voice_check
 test eax,eax
 jz r9
 cmp dword ptr [{b(0x40)}],2
 je rx_record
 mov ecx,edx
 lea edi,[{b(0x80)}]
 lea esi,[esi+0x24]
 rep movsb
 mov byte ptr [edi],0
 mov [{b(0x4c)}],edx
 mov [{b(0x44)}],ebp
 call ctx_key
 mov [{b(0x48)}],eax
 mov dword ptr [{b(0x40)}],1
 jmp rx_record
rx_done:
 call rx_admission
 test eax,eax
 jnz rx_refuse
 cmp dword ptr [esi+0x14],5
 jne rx_end
 inc dword ptr [{b(0x1b8)}]
rx_end:
 mov eax,ebp
 call retire
 mov dword ptr [{b(0x40)}],2
 jmp rx_record

# A Guest message belongs to the current admission only: the admission id, its mission and an eligible admission on its World (the presented World while presenting).  EBP = id, ESI = packet; EAX = 0, or the refusal reason.
rx_admission:
 mov eax,ebp
 call is_retired
 test eax,eax
 mov eax,7
 jnz ra_out
 mov eax,12
 cmp ebp,[{b(0xc)}]
 jne ra_out
 mov eax,[esi+0x18]
 cmp eax,[{b(4)}]
 mov eax,11
 jne ra_out
 mov edx,[{b(0x1b0)}]
 cmp dword ptr [{b(0)}],3
 je ra_eligible
 mov edx,[{b(0x190)}]
 cmp dword ptr [{b(0)}],1
 je ra_eligible
 cmp dword ptr [{b(0)}],7
 jne ra_out
ra_eligible:
 call eligible
ra_out:
 ret
rx_refuse:
 mov [{b(0x70)}],eax
 xor eax,eax
 ret

# Host: a READY announces the Guest's admission id; its flag says the Guest is ready.  Only an armed Host admits one (Mission 1: on its armed World).
rx_ready:
 cmp byte ptr [edi+0x10b],1
 jne r10
 mov eax,ebp
 call is_retired
 test eax,eax
 jnz r7
 cmp dword ptr [{b(0)}],1
 jne r11
 mov eax,[esi+0x18]
 cmp eax,[{b(4)}]
 jne r11
 cmp dword ptr [{b(0x174)}],1
 jne r11
 mov edx,[{b(0x190)}]
 call eligible
 test eax,eax
 jnz rx_refuse
 cmp ebp,[{b(0xc)}]
 je rx_ready_flag
 mov [{b(0xc)}],ebp
rx_ready_flag:
 mov dword ptr [{b(0x180)}],0
 cmp dword ptr [esi+0x20],1
 jne rx_record
 call [{TICK:#x}]
 mov [{b(0x180)}],eax
 inc dword ptr [{b(0x184)}]
 jmp rx_record
rx_ack:
 cmp byte ptr [edi+0x10b],1
 jne r10
 cmp dword ptr [{b(0)}],3
 jne r11
 cmp ebp,[{b(0xc)}]
 jne r12
 mov eax,[esi+0x18]
 cmp eax,[{b(4)}]
 jne r11
 mov edx,[{b(0x1b0)}]
 call eligible
 test eax,eax
 jnz rx_refuse
 call [{TICK:#x}]
 mov [{b(0x1a4)}],eax
 inc dword ptr [{b(0x1a8)}]
rx_record:
 inc dword ptr [{b(0x50)}]
 call [{TICK:#x}]
 mov [{b(0x54)}],eax
 inc dword ptr [{b(0x64)}]
 mov eax,1
 ret
r1: mov dword ptr [{b(0x70)}],1
 xor eax,eax
 ret
r2: mov dword ptr [{b(0x70)}],2
 xor eax,eax
 ret
r3: mov dword ptr [{b(0x70)}],3
 xor eax,eax
 ret
r4: mov dword ptr [{b(0x70)}],4
 xor eax,eax
 ret
r5: mov dword ptr [{b(0x70)}],5
 xor eax,eax
 ret
r6: mov dword ptr [{b(0x70)}],6
 xor eax,eax
 ret
r7: mov dword ptr [{b(0x70)}],7
 xor eax,eax
 ret
r8: mov dword ptr [{b(0x70)}],8
 xor eax,eax
 ret
r9: mov dword ptr [{b(0x70)}],9
 xor eax,eax
 ret
r10: mov dword ptr [{b(0x70)}],10
 xor eax,eax
 ret
r11: mov dword ptr [{b(0x70)}],11
 xor eax,eax
 ret
r12: mov dword ptr [{b(0x70)}],12
 xor eax,eax
 ret
r13: mov dword ptr [{b(0x70)}],13
 xor eax,eax
 ret

# EAX = a briefing id: remember it as finished (ring of the last 8 ids at B+0x1c4, index at B+0x1c0).  Every completed, cancelled or abandoned entry retires its id (once: a second
# retirement of the same id, e.g. the receive and then the close, takes no further slot).  EAX is preserved.
retire:
 push eax
 call is_retired
 test eax,eax
 pop eax
 jnz retire_done
 push ebx
 mov ebx,[{b(0x1c0)}]
 and ebx,7
 mov [ebx*4+{b(0x1c4)}],eax
 inc ebx
 mov [{b(0x1c0)}],ebx
 pop ebx
retire_done:
 ret

# EAX = a briefing id: EAX = 1 when that id was retired (a stale OPEN / DONE / CANCEL).
is_retired:
 push ecx
 mov ecx,8
ir_loop:
 cmp eax,[ecx*4+{b(0x1c0)}]
 je ir_yes
 dec ecx
 jnz ir_loop
 xor eax,eax
 pop ecx
 ret
ir_yes:
 mov eax,1
 pop ecx
 ret

# esi = packet, edx = voice length (<= 96): EAX = 1 when empty or a relative, printable path without ':' or ".." that ends in .mp3 (the engine builds it from fragments, so no fixed prefix is assumed).
voice_check:
 test edx,edx
 jz v_ok
 cmp edx,5
 jb v_bad
 cmp byte ptr [esi+0x24],0x2f
 je v_bad
 cmp byte ptr [esi+0x24],0x5c
 je v_bad
 lea edi,[esi+edx+0x20]
 mov eax,[edi]
 or eax,0x20202020
 cmp eax,0x33706d2e
 jne v_bad
 xor ecx,ecx
v_scan:
 movzx eax,byte ptr [esi+ecx+0x24]
 cmp al,0x21
 jb v_bad
 cmp al,0x7e
 ja v_bad
 cmp al,0x3a
 je v_bad
 cmp al,0x2e
 jne v_next
 lea eax,[ecx+1]
 cmp eax,edx
 jae v_next
 cmp byte ptr [esi+ecx+0x25],0x2e
 je v_bad
v_next:
 inc ecx
 cmp ecx,edx
 jb v_scan
v_ok:
 mov eax,1
 ret
v_bad:
 xor eax,eax
 ret

# edi = Client: EAX = the id of the single other member of the Client's circular member list (the walk of campaign_cinematic_playback.members), or 0.
peer_id:
 push ebx
 push esi
 push ebp
 push ecx
 mov dword ptr [{b(0xe0)}],0
 mov dword ptr [{b(0xe4)}],0
 mov dword ptr [{b(0xe8)}],0
 cmp dword ptr [edi+0x146],2
 jne p_no
 mov ebx,[edi+0x142]
 mov eax,ebx
 mov edx,8
 call {READABLE:#x}
 test eax,eax
 jz p_no
 mov ebp,ebx
 mov esi,[ebx]
 mov ecx,2
p_member:
 cmp esi,ebx
 je p_no
 mov eax,esi
 mov edx,0x40
 call {READABLE:#x}
 test eax,eax
 jz p_no
 cmp [esi+4],ebp
 jne p_no
 cmp byte ptr [esi+8],1
 jne p_no
 cmp byte ptr [esi+0xf],1
 jne p_no
 mov eax,[esi+0x35]
 test eax,eax
 jz p_no
 mov edx,[esi+0x39]
 cmp edx,16
 jae p_no
 bts dword ptr [{b(0xe0)}],edx
 jc p_no
 cmp eax,[edi+0x130]
 jne p_peer
 inc dword ptr [{b(0xe4)}]
 jmp p_next
p_peer:
 cmp dword ptr [{b(0xe8)}],0
 jne p_no
 mov [{b(0xe8)}],eax
p_next:
 mov ebp,esi
 mov esi,[esi]
 dec ecx
 jnz p_member
 cmp esi,ebx
 jne p_no
 cmp [ebx+4],ebp
 jne p_no
 cmp dword ptr [{b(0xe4)}],1
 jne p_no
 mov eax,[{b(0xe8)}]
 jmp p_out
p_no:
 xor eax,eax
p_out:
 pop ecx
 pop ebp
 pop esi
 pop ebx
 ret

# EAX = the mission key of the current context: the context word, or 1 (Mission 1) when the context is 0.
ctx_key:
 mov eax,[{CONTEXT:#x}]
 test eax,eax
 jnz ck_out
 mov eax,1
ck_out:
 ret

# EDI = the current Client, EAX = its peer's id (nonzero): bind the admission's session identity on first use, else require it unchanged.  EAX = 1 / 0.
identity_bind:
 cmp dword ptr [{b(0x1f4)}],0
 jne identity_ok
 mov [{b(0x1f4)}],eax
 mov [{b(0x1f0)}],edi
 mov eax,[edi+0x130]
 mov [{b(0x188)}],eax
 mov eax,[{EPISODE:#x}]
 mov [{b(0x1f8)}],eax
 mov eax,[{J + 16:#x}]
 mov [{b(0x1fc)}],eax
 mov eax,1
 ret

# EAX = 1 when the admission is the current one in every part: the bound Game, the audience (below), the menu episode and the delivery epoch.  (Worlds are checked by each caller.)
identity_ok:
 mov eax,[{b(0x178)}]
 cmp eax,[{GAME:#x}]
 jne io_no
 call audience
 test eax,eax
 jz io_out
 mov eax,[{EPISODE:#x}]
 cmp eax,[{b(0x1f8)}]
 jne io_no
 mov eax,[{J + 16:#x}]
 cmp eax,[{b(0x1fc)}]
 jne io_no
 mov eax,1
io_out:
 ret
io_no:
 xor eax,eax
 ret

# EAX = 1 when the Client object, its own id and its single peer are the bound ones: only that audience may be sent a message of this admission.
audience:
 push ecx
 push edx
 push edi
 cmp dword ptr [{b(0x1f4)}],0
 je au_no
 call game_client
 test eax,eax
 jz au_no
 mov edi,eax
 cmp edi,[{b(0x1f0)}]
 jne au_no
 mov eax,[edi+0x130]
 cmp eax,[{b(0x188)}]
 jne au_no
 call peer_id
 test eax,eax
 jz au_no
 cmp eax,[{b(0x1f4)}]
 jne au_no
 mov eax,1
 jmp au_out
au_no:
 xor eax,eax
au_out:
 pop edi
 pop edx
 pop ecx
 ret

# A new admission: no READY, pending message or session identity of an earlier one survives.
identity_clear:
 push eax
 xor eax,eax
 mov [{b(0x180)}],eax
 mov [{b(0x188)}],eax
 mov [{b(0x1f0)}],eax
 mov [{b(0x1f4)}],eax
 mov [{b(0x1f8)}],eax
 mov [{b(0x1fc)}],eax
 pop eax
 ret

# EAX = 1 when the Guest's READY may open the briefing: heard, younger than the heartbeat limit and from the bound, unchanged session.
ready_gate:
 cmp dword ptr [{b(0x180)}],0
 je rg_no
 call [{TICK:#x}]
 sub eax,[{b(0x180)}]
 cmp eax,{STATE_PAGES['ready_fresh_ms']}
 jae rg_no
 jmp identity_ok
rg_no:
 xor eax,eax
 ret

# EAX = this client's role: 1 Host, 2 Guest, 0 unknown.  Freeport / Rock Falls use the reconnect word J+4; the Mission 1 token (B+4 == 1) uses Client+0x10b (1 Host, 38 Guest).
get_role:
 mov eax,[{J + 4:#x}]
 cmp eax,1
 je gr_out
 cmp eax,2
 je gr_out
 xor eax,eax
 cmp dword ptr [{b(4)}],1
 jne gr_out
 push edx
 call game_client
 test eax,eax
 jz gr_pop
 movzx eax,byte ptr [eax+0x10b]
 cmp eax,1
 je gr_pop
 cmp eax,38
 jne gr_none
 mov eax,2
 jmp gr_pop
gr_none:
 xor eax,eax
gr_pop:
 pop edx
gr_out:
 ret

# EDI = the Game object when it is readable (EAX = 1), else EAX = 0.
game_obj:
 mov edi,[{GAME:#x}]
 test edi,edi
 jz go_no
 mov eax,edi
 mov edx,0x200
 call {READABLE:#x}
 test eax,eax
 jz go_no
 ret
go_no:
 xor eax,eax
 ret

# EAX = the validated Client of the Game object (the Game and the Client are both checked readable), or 0.
game_client:
 mov eax,[{GAME:#x}]
 test eax,eax
 jz gc_no
 mov edx,0x140
 call {READABLE:#x}
 test eax,eax
 jz gc_no
 mov eax,[{GAME:#x}]
 mov eax,[eax+0xfe]
 test eax,eax
 jz gc_no
 push eax
 mov edx,0x150
 call {READABLE:#x}
 test eax,eax
 pop eax
 jz gc_no
 ret
gc_no:
 xor eax,eax
 ret

# ONE eligibility rule of a bound admission, for network receive, the drive and the Host's completion.  EDX = the World the admission has in this state (B+0x190 armed, B+0x1b0 presented).
# EAX = 0 when eligible, else 11 (not co-op, another mission context, reconnect state or World) or 13 (another Game or session).  EDX is preserved.
eligible:
 cmp dword ptr [{COOP:#x}],1
 jne el_state
 call context_ok
 test eax,eax
 jz el_state
 call j_ok
 test eax,eax
 jz el_state
 cmp edx,[{WORLD:#x}]
 jne el_state
 push edx
 call identity_ok
 pop edx
 test eax,eax
 jz el_session
 xor eax,eax
 ret
el_state:
 mov eax,11
 ret
el_session:
 mov eax,13
 ret

# EAX = 1 when the context word is the one this admission was armed in: 0 for Mission 1 (the New Campaign start), else the mission's own context.
context_ok:
 cmp dword ptr [{b(4)}],1
 jne co_mission
 cmp dword ptr [{CONTEXT:#x}],0
 jne co_no
 jmp co_yes
co_mission:
 mov eax,[{CONTEXT:#x}]
 cmp eax,[{b(4)}]
 jne co_no
co_yes:
 mov eax,1
 ret
co_no:
 xor eax,eax
 ret

# EAX = 1 when the reconnect word has the value this briefing needs: 1 for Freeport / Rock Falls, 0 for the Mission 1 token.
j_ok:
 cmp dword ptr [{b(4)}],1
 je jo_m1
 cmp dword ptr [{J:#x}],1
 jne jo_no
 jmp jo_yes
jo_m1:
 cmp dword ptr [{J:#x}],0
 jne jo_no
jo_yes:
 mov eax,1
 ret
jo_no:
 xor eax,eax
 ret

# ---- tick hop: ESI = the World; flags and registers preserved on the pass-through path ----
hop_head:
 pushfd
 pushad
 mov eax,[{b(0)}]
 cmp eax,1
 je hop_busy
 cmp eax,3
 je hop_busy
 cmp eax,7
 je hop_busy
 cmp dword ptr [{b(0x40)}],0
 jne hop_busy
 cmp eax,5
 jne hop_idle
 cmp dword ptr [{b(0x24)}],0
 jne hop_busy
hop_idle:
 cmp dword ptr [{J + 4:#x}],2
 jne hop_plain
 cmp dword ptr [{J:#x}],1
 jne hop_plain
 mov eax,[{CONTEXT:#x}]
 cmp eax,2
 jb hop_plain
 cmp eax,3
 ja hop_plain
 mov eax,[{WORLD:#x}]
 cmp eax,[{b(0x190)}]
 je hop_plain
hop_busy:
 mov eax,[{WORLD:#x}]
 cmp eax,[esp+4]
 jne hop_plain
 mov ebp,esp
 sub esp,0x220
 and esp,0xfffffff0
 fxsave [esp]
 fninit
 fldcw [esp]
 cld
 push ebp
 call drive
 pop ebp
 fxrstor [esp]
 mov esp,ebp
 test eax,eax
 jnz hop_hold
hop_plain:
 popad
 popfd
 jmp {HOP_NEXT:#x}
hop_hold:
 inc dword ptr [{b(0x78)}]
 popad
 popfd
 mov al,0
 jmp {TICK_EPILOGUE:#x}

# EAX = 1 holds this World tick.  (EBP holds the hop's frame pointer: drive never touches it.)
drive:
 cmp dword ptr [{COOP:#x}],1
 jne d_not_coop
 cmp dword ptr [{b(0)}],3
 je d_presenting
 cmp dword ptr [{b(0)}],1
 jne d_role
 cmp dword ptr [{b(4)}],1
 jne d_role
 mov eax,[{WORLD:#x}]
 cmp eax,[{b(0x190)}]
 jne armed_lost
 call get_role
 test eax,eax
 jnz m1_bound
 cmp dword ptr [{b(0x174)}],0
 jne armed_lost
 mov ecx,{STATE_PAGES['guest_cap_ms']}
 call m1_alive
 test eax,eax
 jz drop_token
 mov eax,1
 ret
m1_bound:
 mov edx,eax
 call bind_token
 test eax,eax
 jz armed_lost
 call peer_track
 test eax,eax
 jz armed_lost
d_role:
 call get_role
 cmp eax,1
 je d_host
 cmp eax,2
 je d_guest
 cmp dword ptr [{b(0)}],5
 jne d_none
 cmp dword ptr [{b(0x174)}],1
 je h_end_resend
d_none:
 xor eax,eax
 ret

# A token left over outside co-op holds nothing, presents nothing and swallows no click.
d_not_coop:
 mov dword ptr [{b(0x40)}],0
 mov dword ptr [{b(0x24)}],0
 mov dword ptr [{b(0)}],6
 xor eax,eax
 ret

# The armed token lost its World, Game, Client or peer: the bound role decides, never a role looked up through the vanished object.
armed_lost:
 cmp dword ptr [{b(0x174)}],1
 je h_cancel_armed
drop_token:
 mov eax,[{b(0xc)}]
 test eax,eax
 jz dt_state
 call retire
dt_state:
 mov dword ptr [{b(0x40)}],0
 mov dword ptr [{b(0)}],6
 xor eax,eax
 ret

# EDX = role: bind the token to this role and Game once both are readable.  EAX = 0 when a bound Game was replaced or became unreadable.
bind_token:
 push edx
 call game_obj
 pop edx
 test eax,eax
 jz bt_unreadable
 cmp dword ptr [{b(0x178)}],0
 je bt_first
 cmp edi,[{b(0x178)}]
 jne bt_no
 jmp bt_yes
bt_first:
 mov [{b(0x178)}],edi
 mov [{b(0x174)}],edx
bt_yes:
 mov eax,1
 ret
bt_unreadable:
 cmp dword ptr [{b(0x178)}],0
 je bt_yes
bt_no:
 xor eax,eax
 ret

# EAX = 0 once a peer that was seen is gone (or can no longer be established) or any part of the bound session changed.  The first established peer binds it.
peer_track:
 call game_client
 mov edi,eax
 test edi,edi
 jz pt_missing
 call peer_id
 test eax,eax
 jz pt_missing
 mov dword ptr [{b(0x17c)}],1
 jmp identity_bind
pt_missing:
 mov eax,[{b(0x17c)}]
 xor eax,1
 ret

# PRESENTING: the token ends as soon as its Game, Client, World or admission word is gone, whatever role lookup would now say.
d_presenting:
 call game_obj
 test eax,eax
 jz p_lost
 cmp edi,[{b(0x178)}]
 jne p_lost
 call game_client
 test eax,eax
 jz p_lost
 mov edx,[{b(0x1b0)}]
 call eligible
 test eax,eax
 jnz p_lost
 cmp dword ptr [{b(0x174)}],1
 je h_present
 jmp g_present
p_lost:
 cmp dword ptr [{b(0x174)}],1
 je h_abort
 jmp g_close

# ECX = cap in ms: EAX = 1 while J is still 0 and the Mission 1 arming is younger than the cap.
m1_alive:
 cmp dword ptr [{J:#x}],0
 jne ma_no
 push ecx
 call [{TICK:#x}]
 pop ecx
 sub eax,[{b(0x19c)}]
 cmp eax,ecx
 jae ma_no
 mov eax,1
 ret
ma_no:
 xor eax,eax
 ret

# B+0xf0 = milliseconds since the token was armed.
elapsed:
 call [{TICK:#x}]
 sub eax,[{b(0x19c)}]
 mov [{b(0xf0)}],eax
 ret

m1_drop:
 mov dword ptr [{b(0)}],6
 xor eax,eax
 ret

d_host:
 mov eax,[{b(0)}]
 cmp eax,5
 je h_end_resend
 cmp eax,1
 jne d_none
 cmp dword ptr [{b(4)}],1
 je h_m1
 mov eax,[{J:#x}]
 cmp eax,0
 je h_cancel_armed
 cmp eax,13
 je h_cancel_armed
 cmp eax,1
 jne d_none
 mov edx,[{CONTEXT:#x}]
 cmp edx,[{b(4)}]
 jne h_cancel_armed
 mov eax,[{WORLD:#x}]
 cmp dword ptr [{b(0x174)}],0
 jne h_bound
 mov [{b(0x190)}],eax
h_bound:
 cmp eax,[{b(0x190)}]
 jne h_cancel_armed
 mov edx,1
 call bind_token
 test eax,eax
 jz h_cancel_armed
 call peer_track
 test eax,eax
 jz h_cancel_armed
 call elapsed
 mov edx,[{b(4)}]
 call ready
 test eax,eax
 jz h_wait
 call ready_gate
 test eax,eax
 jnz h_open
h_wait:
 cmp dword ptr [{b(0xf0)}],{STATE_PAGES['m1_cap_ms']}
 jae h_cancel_armed
 jmp d_none
h_open:
 call [{TICK:#x}]
 mov [{b(0x1c)}],eax
 mov [{b(0x20)}],eax
 cmp dword ptr [{b(4)}],1
 jne h_voice
 mov dword ptr [{b(0x4c)}],0
 jmp h_voiced
h_voice:
 call host_voice
h_voiced:
 mov dword ptr [{b(0x174)}],1
 mov eax,[{GAME:#x}]
 mov [{b(0x178)}],eax
 mov eax,[{WORLD:#x}]
 mov [{b(0x1b0)}],eax
 mov dword ptr [{b(0x1a4)}],0
 mov edx,1
 call build_payload
 call send
 call present
 test eax,eax
 jz h_abort
 mov dword ptr [{b(0)}],3
 mov eax,1
 ret

# Mission 1, Host, armed: hold both Worlds; present when ready and the Guest said READY; at the cap CANCEL (coordinated release), never a unilateral present.
h_m1:
 cmp dword ptr [{J:#x}],0
 jne h_cancel_armed
 cmp dword ptr [{CONTEXT:#x}],0
 jne h_cancel_armed
 call elapsed
 cmp dword ptr [{b(0xf0)}],{STATE_PAGES['m1_cap_ms']}
 jae h_cancel_armed
 mov edx,1
 call ready
 test eax,eax
 jz h_m1_hold
 call ready_gate
 test eax,eax
 jnz h_open
h_m1_hold:
 mov eax,1
 ret
h_cancel_armed:
 call host_cancel_armed
 xor eax,eax
 ret

h_present:
 call game_obj
 cmp dword ptr [edi+0x156],0xb
 jne h_gone
 call game_client
 mov edi,eax
 call peer_id
 test eax,eax
 jz h_abort
 call [{TICK:#x}]
 mov [{b(0xf4)}],eax
 sub eax,[{b(0x20)}]
 cmp eax,{STATE_PAGES['resend_ms']}
 jb h_ack_check
 mov eax,[{b(0xf4)}]
 mov [{b(0x20)}],eax
 mov edx,1
 call build_payload
 call send
h_ack_check:
 mov eax,[{b(0xf4)}]
 cmp dword ptr [{b(0x1a4)}],0
 je h_unacknowledged
 sub eax,[{b(0x1a4)}]
 cmp eax,{STATE_PAGES['ack_stale_ms']}
 jge h_abort
 jmp h_hold
h_unacknowledged:
 sub eax,[{b(0x1c)}]
 cmp eax,{STATE_PAGES['ack_timeout_ms']}
 jae h_abort
h_hold:
 mov eax,1
 ret
h_gone:
 call host_done
 xor eax,eax
 ret
h_abort:
 call close_pane
 call host_cancel
 xor eax,eax
 ret

h_end_resend:
 cmp dword ptr [{b(0x24)}],0
 je d_none
 call [{TICK:#x}]
 mov edx,eax
 sub edx,[{b(0x28)}]
 cmp edx,{STATE_PAGES['done_ms']}
 jb d_none
 mov [{b(0x28)}],eax
 call audience
 test eax,eax
 jnz h_end_send
 mov dword ptr [{b(0x24)}],0
 jmp d_none
h_end_send:
 dec dword ptr [{b(0x24)}]
 mov edx,[{b(0x1e8)}]
 call build_payload
 call send
 jmp d_none

d_guest:
 mov eax,[{b(0x40)}]
 cmp eax,2
 je g_done
 cmp eax,1
 jne g_idle
 cmp dword ptr [{b(0)}],1
 je g_pending
 cmp dword ptr [{b(0)}],7
 jne g_stale
g_pending:
 mov edx,2
 call bind_token
 test eax,eax
 jz g_stale
 call identity_ok
 test eax,eax
 jz g_stale
 mov eax,[{b(0x44)}]
 cmp eax,[{b(0xc)}]
 jne g_stale
 mov eax,[{WORLD:#x}]
 cmp eax,[{b(0x190)}]
 jne g_stale
 mov edx,[{b(0x48)}]
 call ready
 test eax,eax
 jz g_idle
 mov dword ptr [{b(0x40)}],0
 call [{TICK:#x}]
 mov [{b(0x1c)}],eax
 mov [{b(0x54)}],eax
 mov dword ptr [{b(0x1ac)}],0
 mov dword ptr [{b(0x174)}],2
 mov eax,[{GAME:#x}]
 mov [{b(0x178)}],eax
 mov eax,[{WORLD:#x}]
 mov [{b(0x1b0)}],eax
 call present
 test eax,eax
 jz g_close
 mov dword ptr [{b(0)}],3
 mov eax,1
 ret
g_stale:
 mov dword ptr [{b(0x40)}],0

# Guest, nothing to present yet: Mission 1 armed hold; Freeport / Rock Falls READY window; otherwise a new admitted Freeport / Rock Falls World opens that window.
g_idle:
 mov eax,[{b(0)}]
 cmp eax,1
 je g_armed
 cmp eax,7
 je g_readying
 cmp dword ptr [{J + 4:#x}],2
 jne d_none
 cmp dword ptr [{J:#x}],1
 jne d_none
 mov eax,[{CONTEXT:#x}]
 cmp eax,2
 jb d_none
 cmp eax,3
 ja d_none
 mov edx,[{WORLD:#x}]
 cmp edx,[{b(0x190)}]
 je d_none
 mov [{b(0x190)}],edx
 mov [{b(4)}],eax
 xor eax,eax
 mov [{b(0xc)}],eax
 mov [{b(0x40)}],eax
 mov [{b(0x17c)}],eax
 mov [{b(0x178)}],eax
 mov [{b(0x18c)}],eax
 mov [{b(0x1b0)}],eax
 call identity_clear
 mov dword ptr [{b(0x174)}],2
 call [{TICK:#x}]
 mov [{b(0x19c)}],eax
 mov dword ptr [{b(0)}],7
 jmp d_none

# Freeport / Rock Falls, Guest: announce this admission once a second while this World is admitted, for up to a minute; the Guest World is not held before an OPEN.
g_readying:
 mov eax,[{WORLD:#x}]
 cmp eax,[{b(0x190)}]
 jne g_ready_end
 cmp dword ptr [{J:#x}],1
 jne g_ready_end
 mov eax,[{CONTEXT:#x}]
 cmp eax,[{b(4)}]
 jne g_ready_end
 mov edx,2
 call bind_token
 test eax,eax
 jz g_ready_end
 call peer_track
 test eax,eax
 jz g_ready_end
 call elapsed
 cmp dword ptr [{b(0xf0)}],{STATE_PAGES['ready_window_ms']}
 jae g_ready_end
 mov edx,[{b(4)}]
 call ready
 mov edx,eax
 call send_ready
 jmp d_none
g_ready_end:
 mov eax,[{b(0xc)}]
 test eax,eax
 jz gre_state
 call retire
gre_state:
 mov dword ptr [{b(0x40)}],0
 mov dword ptr [{b(0)}],0
 jmp d_none

# Mission 1, Guest, armed and no OPEN yet: hold, announce the admission once a second (flag: ready), give up (coordinated: the Host's CANCEL normally comes first) at the Guest cap.
g_armed:
 cmp dword ptr [{b(4)}],1
 jne d_none
 call context_ok
 test eax,eax
 jz drop_token
 mov ecx,{STATE_PAGES['guest_cap_ms']}
 call m1_alive
 test eax,eax
 jz drop_token
 mov edx,1
 call ready
 mov edx,eax
 call send_ready
 mov eax,1
 ret

# While presenting (reached from the token checks): DONE / CANCEL, then the pane, the peer and the Host's heartbeat; acknowledge once a second.
g_present:
 cmp dword ptr [{b(0x40)}],2
 je g_done
 mov dword ptr [{b(0x40)}],0
 call game_obj
 cmp dword ptr [edi+0x156],0xb
 jne g_gone
 call game_client
 mov edi,eax
 call peer_id
 test eax,eax
 jz g_close
 call [{TICK:#x}]
 mov [{b(0xf4)}],eax
 sub eax,[{b(0x54)}]
 cmp eax,{STATE_PAGES['silence_ms']}
 jg g_close
 mov eax,[{b(0xf4)}]
 sub eax,[{b(0x1ac)}]
 cmp eax,{STATE_PAGES['ack_ms']}
 jb g_hold
 mov eax,[{b(0xf4)}]
 mov [{b(0x1ac)}],eax
 mov edx,4
 call build_payload
 call send
g_hold:
 mov eax,1
 ret
g_done:
 mov dword ptr [{b(0x40)}],0
 cmp dword ptr [{b(0)}],1
 je g_gone
 cmp dword ptr [{b(0)}],7
 je g_gone
 cmp dword ptr [{b(0)}],3
 jne d_none
g_close:
 call close_pane
g_gone:
 mov eax,[{b(0xc)}]
 test eax,eax
 jz gg_state
 call retire
gg_state:
 mov dword ptr [{b(0x40)}],0
 call [{TICK:#x}]
 mov [{b(0x28)}],eax
 mov dword ptr [{b(0)}],5
 mov dword ptr [{b(0x24)}],0
 xor eax,eax
 ret

# Guest: READY (kind 3, EDX = ready flag) at most once a second; it names the admission id, created once per admission.
send_ready:
 mov [{b(0x1bc)}],edx
 call [{TICK:#x}]
 mov [{b(0xf4)}],eax
 sub eax,[{b(0x18c)}]
 cmp eax,{STATE_PAGES['ready_ms']}
 jb sr_out
 call identity_ok
 test eax,eax
 jz sr_out
 mov eax,[{b(0xf4)}]
 mov [{b(0x18c)}],eax
 cmp dword ptr [{b(0xc)}],0
 jne sr_send
 xor eax,{MAGIC:#x}
 or eax,1
 mov [{b(0xc)}],eax
sr_send:
 mov edx,3
 call build_payload
 call send
sr_out:
 ret

# Close the Pip-Boy briefing pane THIS token opened (the guard lets the stock close pass): the Game must be readable and be the bound one.
close_pane:
 call game_obj
 test eax,eax
 jz cp_out
 cmp edi,[{b(0x178)}]
 jne cp_out
 cmp dword ptr [edi+0x156],0xb
 jne cp_out
 mov dword ptr [{b(0x58)}],1
 mov ecx,edi
 push 0
 call {OPEN_UI:#x}
 mov dword ptr [{b(0x58)}],0
cp_out:
 ret

# edx = mission that must equal the context: EAX = 1 when this client is the admitted multiplayer World and nothing else holds the screen.
ready:
 cmp edx,1
 je rd_m1
 cmp dword ptr [{J:#x}],1
 jne rd_no
 jmp rd_key
rd_m1:
 cmp dword ptr [{J:#x}],0
 jne rd_no
rd_key:
 mov eax,edx
 cmp edx,1
 jne rd_context
 xor eax,eax
rd_context:
 cmp eax,[{CONTEXT:#x}]
 jne rd_no
 mov esi,[{WORLD:#x}]
 test esi,esi
 jz rd_no
 mov eax,esi
 mov edx,0x800
 call {READABLE:#x}
 test eax,eax
 jz rd_no
 cmp byte ptr [esi+0x7c9],1
 jne rd_no
 mov edi,[{GAME:#x}]
 test edi,edi
 jz rd_no
 mov eax,edi
 mov edx,0x200
 call {READABLE:#x}
 test eax,eax
 jz rd_no
 cmp dword ptr [edi],0x801ac8
 jne rd_no
 mov eax,[edi+0x156]
 test eax,eax
 jz rd_mode
 cmp eax,14
 jne rd_no
rd_mode:
 cmp byte ptr [edi+0x15a],0
 jne rd_no
 cmp dword ptr [edi+0x15c],0
 jne rd_no
 cmp dword ptr [edi+0x136],0
 jne rd_no
 call ctx_key
 mov ebx,{STORY[1]:#x}
 cmp eax,1
 je rd_story
 mov ebx,{STORY[2]:#x}
 cmp eax,2
 je rd_story
 mov ebx,{STORY[3]:#x}
 cmp eax,3
 jne rd_no
rd_story:
 cmp dword ptr [ebx],2
 jne rd_idle
 cmp dword ptr [ebx+0x58],0
 jne rd_no
 cmp dword ptr [ebx+0xb0],0
 jne rd_no
rd_idle:
 cmp dword ptr [{CINEMATIC:#x}],0
 jne rd_no
 cmp dword ptr [{CURTAIN_STATE:#x}],0
 jne rd_no
 call game_client
 mov edi,eax
 test edi,edi
 jz rd_no
 call peer_id
 test eax,eax
 jz rd_no
 mov eax,1
 ret
rd_no:
 xor eax,eax
 ret

# Host: copy the Host's own voice path String into B+0x80 as narrow ASCII.  Native evidence (recorder): the engine String at [0x8bc454] holds UTF-16 characters, its character count is at p-4;
# a character above 0xff leaves the voice empty (the Guest then presents silently).
host_voice:
 mov dword ptr [{b(0x4c)}],0
 mov esi,[{VOICE_GLOBAL:#x}]
 test esi,esi
 jz hv_out
 lea eax,[esi-4]
 mov edx,4
 call {READABLE:#x}
 test eax,eax
 jz hv_out
 mov ecx,[esi-4]
 test ecx,ecx
 jz hv_out
 cmp ecx,{STATE_PAGES['voice_max']}
 ja hv_out
 mov eax,esi
 lea edx,[ecx+ecx]
 call {READABLE:#x}
 test eax,eax
 jz hv_out
 lea edi,[{b(0x80)}]
 xor edx,edx
hv_copy:
 movzx eax,word ptr [esi+edx*2]
 cmp eax,0x100
 jae hv_out
 mov [edi+edx],al
 inc edx
 cmp edx,ecx
 jb hv_copy
 mov byte ptr [edi+ecx],0
 mov [{b(0x4c)}],ecx
hv_out:
 ret

# edx = kind: fill the 116-byte payload.
build_payload:
 push edx
 lea edi,[{b(0x100)}]
 mov ecx,29
 xor eax,eax
 rep stosd
 pop edx
 mov dword ptr [{b(0x100)}],{MAGIC:#x}
 mov [{b(0x104)}],edx
 mov eax,[{b(4)}]
 mov [{b(0x108)}],eax
 mov eax,[{b(0xc)}]
 mov [{b(0x10c)}],eax
 cmp edx,3
 jne bp_voice
 mov eax,[{b(0x1bc)}]
 mov [{b(0x110)}],eax
bp_voice:
 cmp edx,1
 jne bp_out
 mov ecx,[{b(0x4c)}]
 mov [{b(0x110)}],ecx
 lea esi,[{b(0x80)}]
 lea edi,[{b(0x114)}]
 rep movsb
bp_out:
 ret

# Send the payload as an all-chat packet from this client (Host).
send:
 call game_client
 test eax,eax
 jz s_fail
 mov ecx,eax
 mov dword ptr [{b(0xf8)}],{B + 0x100:#x}
 mov dword ptr [{b(0xfc)}],58
 push 0
 push 0
 push {B + 0xf8:#x}
 call {SEND:#x}
 inc dword ptr [{b(0x60)}]
 ret
s_fail:
 inc dword ptr [{b(0x1ec)}]
 ret

# Present the stock Pip-Boy briefing (the block 0x4712e8..0x471309); a Guest first assigns the voice String received from the Host.  EAX = 1 when mode 0xb is open.
present:
 call game_obj
 test eax,eax
 jz pr_fail
 cmp dword ptr [{b(0x174)}],2
 jne pr_open
 cmp dword ptr [{b(0x4c)}],0
 je pr_open
 sub esp,16
 mov ecx,esp
 push dword ptr [{STR_DEFAULT:#x}]
 lea eax,[{b(0x80)}]
 push eax
 call {STR_NEW:#x}
 mov edx,esp
 mov ecx,{VOICE_GLOBAL:#x}
 push edx
 call {STR_ASSIGN:#x}
 mov eax,[esp]
 sub eax,12
 dec dword ptr [eax]
 jnz pr_freed
 push eax
 call {STR_FREE:#x}
 add esp,4
pr_freed:
 add esp,16
pr_open:
 mov dword ptr [{UI_FLAG:#x}],2
 mov byte ptr [{PIPBOY_FLAG:#x}],1
 mov dword ptr [{UI_MODE:#x}],0
 mov dword ptr [{UI_TITLE:#x}],0
 mov ecx,[{GAME:#x}]
 push 0xb
 call {OPEN_UI:#x}
 mov edx,[{GAME:#x}]
 mov eax,[edx+0x156]
 mov [{b(0x30)}],eax
 cmp eax,0xb
 jne pr_fail
 mov edx,[{WORLD:#x}]
 mov byte ptr [edx+0x402],0
 inc dword ptr [{b(0x74)}]
 mov eax,1
 ret
pr_fail:
 mov dword ptr [{b(0x2c)}],1
 xor eax,eax
 ret

# EDX = 2 DONE or 5 CANCEL: retire the briefing id, release this Host and send the message now and twice more (the drive re-sends it).
host_end:
 mov [{b(0x1e8)}],edx
 call [{TICK:#x}]
 mov [{b(0x28)}],eax
 mov dword ptr [{b(0x24)}],2
 mov dword ptr [{b(0)}],5
 mov eax,[{b(0xc)}]
 call retire
 call audience
 test eax,eax
 jz he_silent
 mov edx,[{b(0x1e8)}]
 call build_payload
 call send
 ret
he_silent:
 inc dword ptr [{b(0x1ec)}]
 mov dword ptr [{b(0x24)}],0
 ret

# Host: the briefing ended (click or vanished pane).
host_done:
 mov edx,2
 jmp host_end

# Host: the briefing is abandoned (no acknowledgment, World replaced, never ready): CANCEL, so the Guest releases too.
host_cancel:
 inc dword ptr [{b(0x1b8)}]
 mov edx,5
 jmp host_end

# As above while still armed: the CANCEL names the Guest's admission; with none heard there is nothing the Guest could match, so the token only drops.
host_cancel_armed:
 cmp dword ptr [{b(0xc)}],0
 jne host_cancel
 inc dword ptr [{b(0x1b8)}]
 mov dword ptr [{b(0x40)}],0
 mov dword ptr [{b(0)}],6
 ret

# ---- START MISSION guard: entered at the head of 0x471ad0 (ECX = Game, [esp] = caller); falls through to layer 2's chain ----
guard_head:
 pushfd
 pushad
 cmp dword ptr [{COOP:#x}],1
 jne gd_pass
 cmp dword ptr [{b(0)}],3
 jne gd_pass
 cmp dword ptr [{b(0x58)}],0
 jne gd_pass
 mov eax,[{GAME:#x}]
 test eax,eax
 jz gd_pass
 cmp eax,[esp+24]
 jne gd_pass
 cmp dword ptr [eax+0x156],0xb
 jne gd_pass
 cmp eax,[{b(0x178)}]
 jne gd_pass
 mov eax,[esp+36]
 cmp eax,{ROUTES_SWALLOW[0]:#x}
 je gd_swallow
 cmp eax,{ROUTES_SWALLOW[1]:#x}
 je gd_swallow
 mov esi,eax
 mov ebx,[{b(0x174)}]
 mov ecx,4
gd_route:
 cmp esi,[ecx*4+routes-4]
 je gd_end_route
 dec ecx
 jnz gd_route
 jmp gd_pass
gd_end_route:
 cmp ebx,1
 je gd_done
 cmp ebx,2
 jne gd_pass
 jmp gd_swallow
gd_done:
 mov edx,[{b(0x1b0)}]
 call eligible
 test eax,eax
 jnz gd_ineligible
 cmp dword ptr [{b(0x1a4)}],0
 je gd_early
 call host_done
 jmp gd_pass
gd_ineligible:
 call host_cancel      # an ineligible admission is never completed, acknowledged or not: only released, to its bound peer
gd_pass:
 popad
 popfd
 jmp {GUARD_NEXT:#x}
gd_early:
 inc dword ptr [{b(0x1b4)}]
gd_swallow:
 inc dword ptr [{b(0x38)}]
 popad
 popfd
 ret 4

.balign 4
routes:
 .long {ROUTES_HOST_DONE[0]:#x},{ROUTES_HOST_DONE[1]:#x},{ROUTES_HOST_DONE[2]:#x},{ROUTES_HOST_DONE[3]:#x}
'''


def build(address):
    machine, labels = emitter.assemble(source(), address, 'rx_head')
    size = PAGES * hotfix.PAGE
    if len(machine) > size:
        raise ValueError('Bounded briefing present pages exceeded')
    return machine + bytes(size - len(machine)), labels


def plan(raw):
    verify(raw)
    machine, labels = build(hotfix.next_page_address(raw))
    patches = []
    for site, label in ((RX_SITE, 'rx_head'), (GUARD_SITE, 'guard_head'), (HOP_SITE, 'hop_head')):
        padding = SITE_BYTES[site][5:]
        patches.append((site, b'\xe9' + hotfix.rel32(site, labels[label]) + padding))
    return machine, patches


def _append(raw):
    machine, patches = plan(raw)
    # The hooks go in with the first page; the second page is its contiguous continuation.
    for n in range(PAGES):
        raw = hotfix.append_page(raw, machine[n * hotfix.PAGE:(n + 1) * hotfix.PAGE], patches if n == 0 else [])
    return raw


# Literal constants (the launcher has no assembler); verified against the layer in the tests.  0x471ad0 is already layer 2's span.
HOOK_SPANS = ((RX_SITE, 7), (HOP_SITE, 5))
