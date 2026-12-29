"""Alpha 4 layer: coordinated abort of a field barter session that fails on one game (Fable Blocker FB6).

Prototype and evidence: owner-run Fable investigation ``poc/alpha4/blocking/SONNET_HANDOFF.md`` section 2 (branch
``alpha4/shared-blocking-investigation``); product integration and lifecycle corrections: ``poc/alpha4/ALPHA4_SHARED_BLOCKING_REPORT.md``.

What ``si2`` does.  Both games admit a field merchant click in the same World tick (layer 86, symmetric) and both run the stock ``setMode(6)``.  The
game whose window capture fails calls ``fail_session`` in that tick: its session record is reset and nothing else happens.  Its stock barter windows
stay open and its World is no longer held; the other game captured, holds its World and waits for a twin that never joins, until the stock 20 s story
deadline ends that game (native ``sync-int/evidence/cf1..cf4``).  The two entity tables are identical after such a failure (both games ran the stock
open and created the two offer inventories) and the counters of the shared reset are equal once the capturing game resets once.  Missing were only
the news, the close of the windows and nobody stepping in between.

* ``begin`` replaces the ``call fail_session`` of layer 86's ``windows`` hook (the click's own tick): note the session key, mark this game waiting,
  run ``fail_session`` unchanged.
* The World update head (``0x4fbf76``, every frame, also of a held World) is the poll.  A waiting game closes its stock barter windows with the native
  ``setMode(0)`` (what the shared Done ends with) and sends ``FBA1`` with the key until the partner's record with the same key has arrived.  While it
  waits its World does not step: the Host leaves at the front of the ``0x4fbf8e`` chain (no tick is issued), both can-step calls refuse on either role.
* A game with a bound session of that key that receives the record ends its session the same way, answers and resumes.  A game with no bound session
  answers once its World counter has passed the key (it ran the click's tick and has nothing to end); a record that arrives before its own click tick
  keeps the key and ends the session the moment its admission binds it.
* A game on which the stock routine opened nothing (layer 86's ``refused`` epilogue with a session bound in that very call, nothing captured) replays
  the stock open there, at its own place in the tick, so that it creates the same offer inventories in the same order as its twin; the abort then
  closes the windows.  The replay runs only for this already-admitted session and only while its eligibility still holds exactly as layer 86 admitted
  it: this World, no barter windows yet, the initiator is a live actor of a human player's soldier record, the merchant is a live non-player actor with
  hit points and the original barter predicate.  Otherwise nothing is opened and only the abort runs.
* **No second admission.**  ``begin`` ends the session in the click's own tick, so a further click of the same tick would find nothing bound on the
  failed game while its twin, still bound, refuses it (Sol High review of ``bi1``).  A waiting game therefore refuses admission exactly as a bound one
  does, through the stock refusal epilogue (counted in ``Q+0x218``).  Its World does not step while it waits, so only that tick is concerned.
* **No timer.**  Silence never resumes a waiting game.  The one exit besides the partner's answer is actual loss of the partner: the Host leaves the
  wait when a well formed walk of its Server's member list shows fewer than two active members for ``GONE`` consecutive frames (the engine's own
  departure verdict; the stock departure ending then runs); a Guest that lost the Host gets the stock "Connection to server was lost" box.
* Records are accepted only by the current Client, from exactly the other role and from the other member of its own member list (refusals counted
  in ``Q+0x21c``).  **Reset**: the session reset call ``0x16063b8`` (New, Join, Load), the transition head of layer 88
  and a changed World pointer clear the record.

The key is lockstep state: the World counter the admission wrote into the session record (``D+0x14``) plus one.  The admission counter ``F+20`` is per
process and only notices a new admission.  Not covered: an open that fails by memory exhaustion or a broken process (unknown entity state; the abort
still returns both games to the mission).  A partner bound to a session with another key never answers; no source of that state is known.

Record ``A`` (``Q+0x180``): +0 World, +4 state (1 waiting for the partner's record), +8 key waited for, +12 own bound session's key, +16 admission
(``F+20``) the own key belongs to, +20 partner's last key, +24 key to answer with (0 none), +28 windows closed for this abort, +32 frame counter,
+36 frame of the last send, +40 view, +44 length, +48 payload (16 bytes), +64 failures begun here, +68 aborts joined, +72 releases, +76 sends,
+80 receives, +84 window closes, +88 frames held, +92 World counter at the last release, +96 last key released, +100 the partner waits for an answer
to +20, +104 Host leaves, +108 refused steps, +112 failures in the ``refused`` epilogue, +116 stock opens replayed there, +120 consecutive frames
with the partner gone, +124 departures released.
"""
from tools import campaign_blocking_message_ack as message_ack
from tools import campaign_field_barter as field
from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_guest_popup_hold as hold
from tools import campaign_hotfix_layer as hotfix
from tools.campaign_session_lifecycle import offset

COOP, WORLD, GAME, MULTIPLAYER, J = hold.COOP, hold.WORLD, field.GAME, hold.MULTIPLAYER, hold.J
CLIENT_VTABLE, SERVER, LEAVE = hold.CLIENT_VTABLE, hold.SERVER, hold.LEAVE
READABLE, SERIALIZE_CHAT, REFRESH = hold.READABLE, hold.SERIALIZE_CHAT, hold.REFRESH
F, D = field.F, field.D
SET_MODE = 0x471ad0
INITIATOR, MERCHANT = 0x8bc218, 0x8bc208          # the handles the stock ``Player::barter`` writes before ``setMode(6)``
MAGIC, UNITS = 0x31414246, 8                     # 'FBA1'; 16 payload bytes
A = hold.Q + 0x180
W, STATE, KEY, OWN_KEY, SEEN, PEER_KEY, REPLY, CLOSED, POLL, LAST_SEND, VIEW = (A + 4 * n for n in range(11))
PAYLOAD = A + 48
BEGUN, JOINED, RELEASES, SENDS, RECEIVES, CLOSES, HELD, RELEASE_TICK, RELEASED_KEY, PEER_WAIT, LEAVES, REFUSED, NOT_OPENED, PARITY, GONE_COUNT, DEPARTED = (
    A + 64 + 4 * n for n in range(16))
RECORD_BYTES = 128
GONE = message_ack.GONE
RESOLVE_ACTOR, RESOLVE_NPC = field.RESOLVE_ACTOR, field.RESOLVE_NPC
GUEST = field.GUEST
RESET = hold.RESET
GATE, REFUSED_EXIT = field.GATE, field.REFUSED   # layer 86's admission at the owner gate; the stock refusal epilogue
HEAD, RECEIVE, UPDATE = 0x4fbf76, hold.RECEIVE, hold.UPDATE
OUTER, INNER = 0x4fc060, 0x4fc0c5                # the two can-step calls of the World update
ARGUMENT = hold.ARGUMENT
FIELD_PAGE = 0x16a6000                           # layer 86
HOOK_SPANS = ((HEAD, 6), (RECEIVE, 7), (UPDATE, 5), (RESET, 5), (OUTER, 5), (INNER, 5), (GATE, 5))


def field_labels(raw):
    """Layer 86's labels as built from the tree's own source, and its two ``call fail_session`` (the ``windows`` hook: the stock open left
    no pair of barter windows; the ``refused`` epilogue: the stock routine opened nothing), found in the image."""
    labels = field.build(FIELD_PAGE)[1]
    calls = []
    for first, last in (('windows', 'windows_out'), ('refused', 'refused_out')):
        span = labels[last] - labels[first]
        at = offset(raw, labels[first], span)
        found = [labels[first] + m for m in range(span - 4) if raw[at + m] == 0xe8
                 and labels[first] + m + 5 + int.from_bytes(raw[at + m + 1:at + m + 5], 'little', signed=True) == labels['fail_session']]
        if len(found) != 1:
            raise ValueError(f'Exact layer 86 failed-session call required in {first}')          # also refuses a second application
        calls.append(found[0])
    return labels, calls


def verify(raw):
    at = offset(raw, HEAD, 6)
    if raw[at] != 0xe9 or raw[at + 5] != 0x90 or hotfix.jump_target(raw, HEAD) < 0x1000000:
        raise ValueError('Exact earlier World update head route required')
    at = offset(raw, RECEIVE, 7)
    if raw[at] != 0xe9 or raw[at + 5:at + 7] != b'\x90\x90':
        raise ValueError('Exact re-pointed chat receive head required')
    for site, opcode in ((UPDATE, 0xe9), (RESET, 0xe8), (OUTER, 0xe8), (INNER, 0xe8)):
        at = offset(raw, site, 5)
        if raw[at] != opcode or hotfix.jump_target(raw, site) < 0x1000000:
            raise ValueError(f'Exact earlier route required at {site:#x}')
    labels, calls = field_labels(raw)
    at = offset(raw, GATE, 5)
    if raw[at] != 0xe9 or hotfix.jump_target(raw, GATE) != labels['admit']:
        raise ValueError('Exact layer 86 admission route required')
    previous = {site: hotfix.jump_target(raw, site) for site in (HEAD, RECEIVE, UPDATE, RESET, OUTER, INNER, GATE)}
    return previous, labels, calls, message_ack.transition_jump(raw, previous[RESET])


def step(name, previous):
    return f'''
# ECX = EDI = the Client, ESI = the World; AL is the answer (EAX is free, as in layer 89).
.global {name}
{name}:
 pushfd
 cmp dword ptr [{STATE:#x}],1
 jne {name}_pass
 cmp esi,[{W:#x}]
 jne {name}_pass
 mov eax,[{J:#x}]
 sub eax,3
 cmp eax,7
 jbe {name}_pass
 inc dword ptr [{REFUSED:#x}]
 popfd
 xor eax,eax
 ret
{name}_pass:
 popfd
 jmp {previous:#x}
'''


def source(previous, theirs):
    fail_session = theirs['fail_session']
    clear = ''.join(f' mov dword ptr [{a:#x}],0\n' for a in (STATE, KEY, OWN_KEY, PEER_KEY, PEER_WAIT, REPLY, CLOSED, GONE_COUNT))
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global begin, begin_refused, admit_gate, head, receive, update, reset, census, peer

# ---- layer 86's ``refused`` epilogue ends a session bound in this very call: the stock routine opened nothing on this game ----
# (a symmetric admission already holds a session on both games).  The stock open is what creates the offer inventories, so a game that skips it
# has another entity table than its twin from this tick on.  It is therefore run here, at its own place in the tick (the stock call is the
# instruction before this epilogue), with the handles ``Player::barter`` writes; the abort below then closes the windows like any other.
begin_refused:
 inc dword ptr [{NOT_OPENED:#x}]
 mov ecx,[{GAME:#x}]
 test ecx,ecx
 jz begin
 cmp dword ptr [ecx+0x156],6
 je begin
 # the replay is only the stock open this admission asked for: this World's session, and its eligibility still exactly as layer 86 admitted it
 mov ebp,[{WORLD:#x}]
 test ebp,ebp
 jz begin
 cmp ebp,[{F + 4:#x}]
 jne begin
 mov eax,[{D + 12:#x}]
 call {theirs['safe_actor']:#x}
 test eax,eax
 jz begin
 mov eax,[eax+0x163]
 cmp eax,1
 je replay_merchant
 cmp eax,{GUEST}
 jne begin
replay_merchant:
 mov eax,[{D + 16:#x}]
 call {theirs['safe_npc']:#x}
 test eax,eax
 jz begin
 mov esi,eax
 cmp dword ptr [esi+0x163],2
 jb begin
 cmp dword ptr [esi+0x163],{GUEST}
 je begin
 cmp dword ptr [esi+0x281],0
 jle begin
 call {theirs['safe_predicate']:#x}
 test eax,eax
 jz begin
 mov ecx,[{GAME:#x}]
 mov eax,[{D + 12:#x}]
 mov [{INITIATOR:#x}],eax
 mov eax,[{D + 16:#x}]
 mov [{MERCHANT:#x}],eax
 push 6
 call {SET_MODE:#x}
 inc dword ptr [{PARITY:#x}]
 mov ecx,[{GAME:#x}]
 mov eax,[ecx+0x11a]
 test eax,eax
 jz begin
 mov edx,[{D + 16:#x}]
 mov [eax+0x100],edx
# ---- layer 86's ``windows`` hook found no pair of barter windows after the stock open (the click's own tick; registers are free) ----
begin:
 mov eax,[{D + 0x14:#x}]
 inc eax
 mov [{KEY:#x}],eax
 mov dword ptr [{STATE:#x}],1
 mov dword ptr [{CLOSED:#x}],0
 mov eax,[{POLL:#x}]
 sub eax,{REFRESH}
 mov [{LAST_SEND:#x}],eax
 inc dword ptr [{BEGUN:#x}]
 jmp {fail_session:#x}

# ---- the owner gate in front of layer 86's admission (EDI = the World; the stack is the gate's own) ----
# A game that waits for its partner's abort refuses a further click exactly as the still bound partner does.
admit_gate:
 pushfd
 cmp dword ptr [{STATE:#x}],1
 jne admit_pass
 cmp edi,[{W:#x}]
 jne admit_pass
 inc dword ptr [{message_ack.FIELD_SECOND:#x}]
 popfd
 jmp {REFUSED_EXIT:#x}
admit_pass:
 popfd
 jmp {previous[GATE]:#x}

# EAX = the key, EDX = 1 when this game waits for the answer.  EAX, ECX, EDX are clobbered.
send:
 mov ecx,[{GAME:#x}]
 test ecx,ecx
 jz send_out
 mov ecx,[ecx+0xfe]
 test ecx,ecx
 jz send_out
 cmp dword ptr [ecx],{CLIENT_VTABLE:#x}
 jne send_out
 mov [{PAYLOAD + 8:#x}],eax
 mov [{PAYLOAD + 12:#x}],edx
 mov dword ptr [{PAYLOAD:#x}],{MAGIC:#x}
 mov eax,0x101
 cmp dword ptr [ecx+{SERVER:#x}],0
 jne send_role
 mov eax,0x201
send_role:
 mov [{PAYLOAD + 4:#x}],eax
 mov dword ptr [{VIEW:#x}],{PAYLOAD:#x}
 mov dword ptr [{VIEW + 4:#x}],{UNITS}
 mov eax,[{POLL:#x}]
 mov [{LAST_SEND:#x}],eax
 inc dword ptr [{SENDS:#x}]
 push 0
 push 0
 push {VIEW:#x}
 call {SERIALIZE_CHAT:#x}
send_out:
 ret

# ---- World update head (ESI = the World), every frame.  Every register and the flags are passed on. ----
head:
 pushfd
 pushad
 cld
 inc dword ptr [{POLL:#x}]
 cmp dword ptr [{COOP:#x}],1
 jne head_out
 cmp esi,[{WORLD:#x}]
 jne head_out
 cmp byte ptr [esi+{MULTIPLAYER:#x}],0
 je head_out
 cmp esi,[{W:#x}]
 je head_bound
 # another World: nothing of the last one counts (the click tick's ``begin`` runs inside this World's update, after this)
 mov [{W:#x}],esi
 xor eax,eax
 mov [{STATE:#x}],eax
 mov [{PEER_KEY:#x}],eax
 mov [{PEER_WAIT:#x}],eax
 mov [{REPLY:#x}],eax
 mov [{OWN_KEY:#x}],eax
head_bound:
 cmp dword ptr [{F:#x}],1
 jne head_state
 cmp esi,[{F + 4:#x}]
 jne head_state
 # a bound session: its key, taken once per admission
 mov eax,[{F + 20:#x}]
 cmp eax,[{SEEN:#x}]
 je head_keyed
 mov [{SEEN:#x}],eax
 mov eax,[{D + 0x14:#x}]
 inc eax
 mov [{OWN_KEY:#x}],eax
head_keyed:
 mov eax,[{PEER_KEY:#x}]
 test eax,eax
 jz head_state
 cmp eax,[{OWN_KEY:#x}]
 jne head_state
 # the partner reports this very session failed: it ends here too, exactly as a failed capture ends it
 mov [{KEY:#x}],eax
 call {fail_session:#x}
 mov dword ptr [{STATE:#x}],1
 mov dword ptr [{CLOSED:#x}],0
 inc dword ptr [{JOINED:#x}]
head_state:
 cmp dword ptr [{STATE:#x}],1
 je head_waiting
 # not waiting: a partner that waits is answered once this World has run the click's tick with no session to show for it
 cmp dword ptr [{PEER_WAIT:#x}],1
 jne head_reply
 cmp dword ptr [{F:#x}],1
 jne head_none
 cmp esi,[{F + 4:#x}]
 je head_reply
head_none:
 mov eax,[{PEER_KEY:#x}]
 cmp [esi+0x2eb],eax
 jb head_reply
 mov [{REPLY:#x}],eax
 mov dword ptr [{PEER_KEY:#x}],0
 mov dword ptr [{PEER_WAIT:#x}],0
 jmp head_reply
head_waiting:
 # this game's stock barter windows, once (the session is already gone: the native close finds nothing shared to end)
 cmp dword ptr [{CLOSED:#x}],0
 jne head_closed
 mov dword ptr [{CLOSED:#x}],1
 mov ecx,[{GAME:#x}]
 test ecx,ecx
 jz head_closed
 cmp dword ptr [ecx+0x156],6
 jne head_closed
 inc dword ptr [{CLOSES:#x}]
 push 0
 call {SET_MODE:#x}
head_closed:
 mov eax,[{PEER_KEY:#x}]
 cmp eax,[{KEY:#x}]
 jne head_wait
 # both games have ended the session: resume, and say so once
 mov dword ptr [{STATE:#x}],0
 mov [{RELEASED_KEY:#x}],eax
 mov [{REPLY:#x}],eax
 mov dword ptr [{PEER_KEY:#x}],0
 mov dword ptr [{PEER_WAIT:#x}],0
 mov eax,[esi+0x2eb]
 mov [{RELEASE_TICK:#x}],eax
 inc dword ptr [{RELEASES:#x}]
 jmp head_reply
head_wait:
 # actual loss of the partner (Host only; a Guest that lost the Host gets the stock session-lost box): the engine's departure verdict, never silence
 mov ecx,[{GAME:#x}]
 test ecx,ecx
 jz head_present
 mov ecx,[ecx+0xfe]
 test ecx,ecx
 jz head_present
 cmp dword ptr [ecx],{CLIENT_VTABLE:#x}
 jne head_present
 cmp dword ptr [ecx+{SERVER:#x}],0
 je head_present
 call census
 test eax,eax
 jz head_present
 inc dword ptr [{GONE_COUNT:#x}]
 cmp dword ptr [{GONE_COUNT:#x}],{GONE}
 jb head_hold
 mov dword ptr [{STATE:#x}],0
 mov dword ptr [{PEER_KEY:#x}],0
 mov dword ptr [{PEER_WAIT:#x}],0
 inc dword ptr [{DEPARTED:#x}]
 jmp head_out
head_present:
 mov dword ptr [{GONE_COUNT:#x}],0
head_hold:
 mov esi,[{WORLD:#x}]
 inc dword ptr [{HELD:#x}]
 mov edx,[{POLL:#x}]
 sub edx,[{LAST_SEND:#x}]
 cmp edx,{REFRESH}
 jb head_out
 mov eax,[{KEY:#x}]
 mov edx,1
 call send
 jmp head_out
head_reply:
 mov eax,[{REPLY:#x}]
 test eax,eax
 jz head_out
 mov dword ptr [{REPLY:#x}],0
 xor edx,edx
 call send
head_out:
 popad
 popfd
 jmp {previous[HEAD]:#x}

# ---- Client chat receive head (ECX = Client, first argument = packet).  Every packet of this protocol is consumed. ----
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
 cmp byte ptr [esi+20],1
 jne consumed
 mov ecx,[esp+24]
 test ecx,ecx
 jz consumed
 cmp dword ptr [ecx],{CLIENT_VTABLE:#x}
 jne consumed
 mov eax,[{GAME:#x}]
 test eax,eax
 jz consumed
 cmp ecx,[eax+0xfe]
 jne consumed
 mov eax,2
 cmp dword ptr [ecx+{SERVER:#x}],0
 jne receive_role
 mov eax,1
receive_role:
 cmp al,[esi+21]
 jne receive_refused
 call peer
 test eax,eax
 jz receive_refused
 inc dword ptr [{RECEIVES:#x}]
 mov eax,[esi+24]
 test eax,eax
 jz consumed
 # an answer (the sender does not wait) only matters to a game that waits; a waiting sender's key is kept for the head poll
 cmp dword ptr [esi+28],1
 je receive_waits
 cmp dword ptr [{STATE:#x}],1
 jne consumed
 mov [{PEER_KEY:#x}],eax
 jmp consumed
receive_waits:
 mov [{PEER_KEY:#x}],eax
 mov dword ptr [{PEER_WAIT:#x}],1
consumed:
 popad
 popfd
 ret 8
receive_refused:
 inc dword ptr [{message_ack.FIELD_REJECTED:#x}]
 jmp consumed
receive_prior:
 popad
 popfd
 jmp {previous[RECEIVE]:#x}

# ---- front of the ``0x4fbf8e`` chain (ESI = the World): a waiting Host leaves the update before the Server issues a tick ----
update:
 pushfd
 cmp dword ptr [{STATE:#x}],1
 jne update_out
 cmp esi,[{W:#x}]
 jne update_out
 push eax
 mov eax,[{J:#x}]
 sub eax,3
 cmp eax,7
 pop eax
 jbe update_out
 push ecx
 mov ecx,[esp+{ARGUMENT + 8:#x}]
 test ecx,ecx
 jz update_guest
 cmp dword ptr [ecx],{CLIENT_VTABLE:#x}
 jne update_guest
 cmp dword ptr [ecx+{SERVER:#x}],0
 je update_guest
 pop ecx
 inc dword ptr [{LEAVES:#x}]
 popfd
 jmp {LEAVE:#x}
update_guest:
 pop ecx
update_out:
 popfd
 jmp {previous[UPDATE]:#x}
{step('can_step', previous[OUTER])}
{step('inner', previous[INNER])}
{message_ack.census_source()}
{message_ack.peer_source()}

# Called by the global runtime reset (New, Join, Load) and by the two transition stubs in front of the previous reset chain.
reset:
 mov dword ptr [{W:#x}],0
{clear} jmp {previous[RESET]:#x}
'''


def build(address, previous, theirs):
    machine, labels = emitter.assemble(source(previous, theirs), address, 'begin')
    if len(machine) > hotfix.PAGE:
        raise ValueError(f'Bounded page exceeded ({len(machine)})')
    return machine + bytes(hotfix.PAGE - len(machine)), labels


def plan(raw):
    previous, theirs, calls, transition = verify(raw)
    machine, labels = build(hotfix.next_page_address(raw), previous, theirs)
    patches = [(GATE, b'\xe9' + hotfix.rel32(GATE, labels['admit_gate'])),
               (HEAD, b'\xe9' + hotfix.rel32(HEAD, labels['head']) + b'\x90'),
               (RECEIVE, b'\xe9' + hotfix.rel32(RECEIVE, labels['receive']) + b'\x90\x90'),
               (UPDATE, b'\xe9' + hotfix.rel32(UPDATE, labels['update'])),
               (RESET, b'\xe8' + hotfix.rel32(RESET, labels['reset'])),
               (transition, b'\xe9' + hotfix.rel32(transition, labels['reset'])),
               (OUTER, b'\xe8' + hotfix.rel32(OUTER, labels['can_step'])),
               (INNER, b'\xe8' + hotfix.rel32(INNER, labels['inner'])),
               (calls[0], b'\xe8' + hotfix.rel32(calls[0], labels['begin'])),
               (calls[1], b'\xe8' + hotfix.rel32(calls[1], labels['begin_refused']))]
    return machine, patches


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)
