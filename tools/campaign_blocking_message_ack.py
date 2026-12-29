"""Alpha 4 layer: strict shared hold for an authored blocking message window (Fable Blocker FB7, owner decision: per-occurrence acknowledgement).

Owner requirement: after an authored blocking message neither game executes a World tick until BOTH players have dismissed it.  Prototype and static
proof: owner-run Fable investigation ``poc/alpha4/blocking/SONNET_HANDOFF.md`` section 1 (branch ``alpha4/shared-blocking-investigation``); product
integration and lifecycle corrections: ``poc/alpha4/ALPHA4_SHARED_BLOCKING_REPORT.md``.

Facts (static, ``si2`` image ``dc6e144b``):

* The message window has ONE factory, ``0x4d0510`` (a new window closes the open one: there is never more than one, ``0x8bc494``).  Its callers are the
  player listener's ``displayMessage`` (``0x476aa0``) and the local Help screen (key H, ``0x476360``).  ``displayMessage`` is reached from exactly two
  places of the script engine: the text action ``0x683be4`` and the debrief action ``0x688204``, both run by the trigger phase of a World tick, i.e. in
  lockstep on both games.
* Help is the one local source.  It is never armed, so nobody waits for an acknowledgement of a window the other player never had.
* The debrief has its own two-sided Done barrier (the member payload value 3 of both players), but nothing in it stops a game from stepping ticks
  already issued while the partner's debrief is still open (Sol High review of ``bi1``: Guest 543 -> 545 under the Host's debrief).  It is armed
  here like any authored window.  The barrier's facts reach each game on their own, so a release on the dismissal record alone would let the two
  scripts finish the debrief on different ticks; the debrief is therefore released only when this game also holds the barrier's facts.
* Every player order reaches the Client's queue through one function, ``0x634880`` (the 27-byte actor commands of the HUD, the tactical mouse and the
  keys); chat records do not use it.

Rule.  Per World: ``armed`` (authored text windows opened; lockstep), ``own`` (of those, dismissed here), ``acked`` (the newest occurrence whose
dismissal by the partner has been confirmed).  A game steps no World tick while ``own < armed`` or ``acked < armed``.

* **Arm** (``0x683be7`` after the text action's display call and ``0x688207`` after the debrief's, inside the tick): ``armed += 1``, remember the window and the World counter (the
  occurrence's tick, lockstep).  A window replacing a still tracked one marks that one dismissed first (identical on both games).
* **Dismissal**: the World update sees the tracked window is no longer open: ``own = armed``, the record is sent.
* **Record** ``BMA1`` on the reliable chat transport of layers 85/87, both ways, 20 payload bytes: magic, version/role, ``armed<<16 | own``, the
  sender's ``acked``, and the tick of the sender's occurrence ``own``.  Sent on dismissal, every ``REFRESH`` updates while not released, and, at most once per ``REPAIR`` updates,
  when a received record shows the partner has not confirmed this game's newest dismissal.
* **Acceptance**: only from the current Client, from exactly the other role and from the other member of this Client's own member list, and only an
  occurrence whose number AND tick match this game's own occurrence.  A record for the next occurrence (the partner is a delivery ahead) is kept
  and applied when this game arms it; no other number is kept.  Windows after the debrief are matched the same way; should their ticks ever differ,
  the number identifies them (counted in ``K+108``; never seen natively) so that no pair of games can wait for each other for good.  A record of
  another session, another World or an older occurrence confirms nothing.  (Each World is a new native session and both runtime reset chains clear the record;
  the tick and Client tests do not depend on that.)
* **Debrief release**: the partner's dismissal AND the barrier's own facts on this game (its Done recorded, both member payloads 3 in this Client's
  list; the barrier's own repair of a regressed own value is repeated while waiting, since its script step does not run in a held World).  Both
  games then take the first tick after the debrief with the same barrier state.  Once the partner has dismissed, the Host no longer leaves its
  update (the member list may need it); the step tests alone hold both games.
* **Hold** while not released: the Host leaves its World update at the front of the ``0x4fbf8e`` chain while it waits for the partner only (before the
  Server issues a tick); both can-step calls (``0x4fc060``, ``0x4fc0c5``) answer "no" on either game.  The transport, input and drawing are outside.
* **Silence never releases.**  A partner that is still reading is waited for without limit.  Actual loss is the engine's own verdict: the Host's Server
  clears the departed member's node (native: about 17 s after the process died); when a well formed walk of the member list shows fewer than two active
  members for ``GONE`` consecutive updates the Host stops waiting, and the stock departure ending runs from the next ticks as it does without a message.
  A Guest that lost the Host gets the stock "Connection to server was lost" box from the network pump, which this hold does not touch.
* **No orders during the hold**: the order append ``0x634880`` returns without queuing while this World's hold is active, except inside the arming tick
  itself.  Camera, windows, the menu, chat and the transports are unaffected.  Order type ``0x21``, which the interface itself sends when it leaves the loot screen
  (``0x471b18``), is not a tactical order and is always queued.
* **Keyboard close of the debrief**: the message window also closes on Space / Enter, through another virtual than its Done button, so
  the stock barrier would never see this game's Done and the debrief would never be released.  For the window the barrier has admitted, that
  key close runs the Done handler instead (as the button does); every other window keeps the stock key close.
* **Catch-up gate of the Host** (``0x4fc0c5``): the Host's pause for a message window (``campaign_popup_pause``) acts at the front of the update, so a
  catch-up loop could run a further tick under the window opened by its current one (Fable handoff section 4).  The inner stub refuses that tick,
  as ``campaign_guest_window_pause`` does for the Guest.
* **Reset**: the session reset call ``0x16063b8``, the transition head of layer 88 and a changed World pointer clear the record.

``K`` (``Q + 0x100``, zero-filled scratch of layers 87/89, 128 bytes): +0 World, +4 armed, +8 own, +12 acked, +16 tracked window, +20 poll of the last
send, +24 poll counter, +28 occurrence number of this World's debrief, +32 tick of occurrence ``armed``, +36 tick of occurrence ``armed - 1``, +40
partner's pending occurrence, +44 its tick, +48 consecutive updates with the partner gone, +52 resend request, +56 view, +60 length, +64 payload
(20 bytes); counters +84 sends, +88 receives, +92 Host leaves, +96 refused steps, +100 departures released, +104 arms, +108 windows after the
debrief confirmed by number alone, +112 World counter at the last refused step or Host leave, +116 orders not queued, +120 Host catch-up ticks
refused under its own window, +124 records that confirmed nothing (another tick or occurrence).
``K2`` (``Q + 0x200``, 64 bytes): +0 debrief occurrence awaiting release, +4 the partner has dismissed it; counters +8 debriefs released with the
barrier's facts, +12 own barrier value published again, +16 records refused for their role or sender, +20 updates spent waiting for the barrier's
facts after the partner's dismissal, +24 / +28 the field barter layer's second admissions refused and records refused, +32 debrief key closes routed through the Done handler.
"""
from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_guest_popup_hold as hold
from tools import campaign_hotfix_layer as hotfix
from tools.campaign_session_lifecycle import offset

COOP, WORLD, POPUP, MULTIPLAYER, J = hold.COOP, hold.WORLD, hold.POPUP, hold.MULTIPLAYER, hold.J
CLIENT_VTABLE, SERVER, LEAVE, ARGUMENT = hold.CLIENT_VTABLE, hold.SERVER, hold.LEAVE, hold.ARGUMENT
READABLE, SERIALIZE_CHAT, REFRESH = hold.READABLE, hold.SERIALIZE_CHAT, hold.REFRESH
GAME = 0x8bc384
SERVER_VTABLE = 0x825260
COUNTER = 0x2eb                                  # World tick counter
MAGIC, UNITS = 0x31414d42, 10                    # 'BMA1'; 20 payload bytes
GONE = 180                                       # consecutive updates with the partner's member node cleared
REPAIR = 15                                      # a repair is sent at most once per this many updates
K = hold.Q + 0x100
(W, ARMED, OWN, ACKED, WINDOW, LAST_SEND, POLL, DEBRIEF_NUMBER, ARM_TICK, PREV_TICK, PENDING, PENDING_TICK, GONE_COUNT, RESEND, VIEW, LENGTH) = (
    K + 4 * n for n in range(16))
PAYLOAD = K + 64                                 # the serializer reads the length from the dword in front of the payload
SENDS, RECEIVES, HOLDS, REFUSED, DEPARTED, ARMS, OFFSETS, HOLD_TICK, ORDERS, CATCHUP, MISMATCH = (K + 84 + 4 * n for n in range(11))
RECORD_BYTES = 128
K2 = hold.Q + 0x200
DEBRIEF_WAIT, DEBRIEF_ACK, DEBRIEF_RELEASES, REPUBLISHED, REJECTED, BARRIER_WAITS, FIELD_SECOND, FIELD_REJECTED, KEY_ROUTED = (K2 + 4 * n for n in range(9))
CONTEXT, PUBLISH = hold.CONTEXT, 0x6347a0        # the story context; the Client publishes its own member payload (thiscall, no arguments)
BARRIER = {0: 0x91f000, 2: 0x15b8fc0, 3: 0xc46fc0}          # debrief barrier of the context: +0 admitted, +4 World, +12 Client, +28 own Done
UI_ORDER = 0x21                                  # the interface's own command on leaving the loot screen
KEY = 0x4d0740                                   # the message window's key handler, keys Space / Enter: close through the window's vtable +0x38
KEY_BEFORE = bytes.fromhex('8a442404' '3c0b' '7408' '3c0a' '7404' '3c20' '7507')
KEY_OLD = bytes.fromhex('8b01' '6a10' 'ff5038')       # mov eax,[ecx] ; push 0x10 ; call [eax+0x38]
KEY_NEXT = 0x4d0747
DONE = 0x4d0ab0                                  # the message window's Done handler (ECX window, one argument, callee pops)
LISTENER = 0x2b9                                 # World: the local player listener (the display call's object)
ARM = 0x683be7                                   # after the text action's ``call [eax+0x4c]``
ARM_OLD = bytes.fromhex('6a01' 'b968e38b00' 'e80d8c0900')      # push 1 ; mov ecx,0x8be368 ; call 0x71c800
ARM_BEFORE = bytes.fromhex('ff504c')             # call dword ptr [eax+0x4c]
ARM_NEXT = 0x683bee
DEBRIEF_SITE = 0x688207                          # after the debrief action's display call (already a chain of jumps)
RECEIVE, UPDATE, RESET = hold.RECEIVE, hold.UPDATE, hold.RESET
OUTER, INNER = 0x4fc060, 0x4fc0c5                # the two can-step calls of the World update
ORDER = 0x634880                                 # Client: append one order to the command queue
ORDER_OLD = bytes.fromhex('51' '53' '55' '56' '8bf1')          # push ecx ; push ebx ; push ebp ; push esi ; mov esi,ecx
ORDER_NEXT = 0x634886
ORDER_BEFORE = bytes.fromhex('57' '8a864d020000')              # the continuation: push edi ; mov al,[esi+0x24d]
TRANSITION_PAGE = 0x16a8000                      # layer 88: its last instruction jumps to the head of the reset chain
HOOK_SPANS = ((ARM, 7), (DEBRIEF_SITE, 5), (RECEIVE, 7), (UPDATE, 5), (RESET, 5), (OUTER, 5), (INNER, 5), (ORDER, 6), (KEY, 7))


def transition_jump(raw, head):
    """The one ``jmp head`` inside layer 88's page (a later layer that adds to the reset chain must re-point it, as that layer says)."""
    page = offset(raw, TRANSITION_PAGE, hotfix.PAGE)
    found = [TRANSITION_PAGE + m for m in range(hotfix.PAGE - 5)
             if raw[page + m] == 0xe9 and TRANSITION_PAGE + m + 5 + int.from_bytes(raw[page + m + 1:page + m + 5], 'little', signed=True) == head]
    if len(found) != 1:
        raise ValueError('Exact transition reset jump required')
    return found[0]


def verify(raw):
    at = offset(raw, ARM - len(ARM_BEFORE), len(ARM_BEFORE) + len(ARM_OLD))
    if raw[at:at + len(ARM_BEFORE) + len(ARM_OLD)] != ARM_BEFORE + ARM_OLD:
        raise ValueError('Exact stock text action display call required')         # also refuses a second application
    for site, opcode in ((DEBRIEF_SITE, 0xe9), (RECEIVE, 0xe9), (UPDATE, 0xe9), (RESET, 0xe8), (OUTER, 0xe8), (INNER, 0xe8)):
        at = offset(raw, site, 5)
        if raw[at] != opcode or hotfix.jump_target(raw, site) < 0x1000000:
            raise ValueError(f'Exact earlier route required at {site:#x}')
    at = offset(raw, RECEIVE, 7)
    if raw[at + 5:at + 7] != b'\x90\x90':
        raise ValueError('Exact re-pointed chat receive head required')
    at = offset(raw, ORDER, len(ORDER_OLD) + len(ORDER_BEFORE))
    if raw[at:at + len(ORDER_OLD) + len(ORDER_BEFORE)] != ORDER_OLD + ORDER_BEFORE:
        raise ValueError('Exact stock Client order append required')
    at = offset(raw, KEY - len(KEY_BEFORE), len(KEY_BEFORE) + len(KEY_OLD))
    if raw[at:at + len(KEY_BEFORE) + len(KEY_OLD)] != KEY_BEFORE + KEY_OLD:
        raise ValueError('Exact stock message window key handler required')
    previous = {site: hotfix.jump_target(raw, site) for site in (DEBRIEF_SITE, RECEIVE, UPDATE, RESET, OUTER, INNER)}
    return previous, transition_jump(raw, previous[RESET])


def gate(fail):
    """Enforcement gate shared by the hold sites (ESI = the World; EAX is clobbered)."""
    return f'''
 cmp dword ptr [{COOP:#x}],1
 jne {fail}
 cmp esi,[{WORLD:#x}]
 jne {fail}
 cmp byte ptr [esi+{MULTIPLAYER:#x}],0
 je {fail}
 mov eax,[{J:#x}]
 sub eax,3
 cmp eax,7
 jbe {fail}
'''


def step(name, previous, host_window):
    """A can-step stub.  ``host_window``: also refuse the Host's catch-up tick under its own message window (the inner site only)."""
    own = f'''
 cmp dword ptr [{POPUP:#x}],0
 je {name}_pass
{gate(name + '_pass')}
 cmp dword ptr [ecx],{CLIENT_VTABLE:#x}
 jne {name}_pass
 cmp dword ptr [ecx+{SERVER:#x}],0
 je {name}_pass
 inc dword ptr [{CATCHUP:#x}]
 jmp {name}_refuse
''' if host_window else f' jmp {name}_pass\n'
    return f'''
# ECX = EDI = the Client, ESI = the World; AL is the answer (EAX is free, as in layer 89).
.global {name}
{name}:
 pushfd
 cmp esi,[{W:#x}]
 jne {name}_window
 mov eax,[{ARMED:#x}]
 cmp [{OWN:#x}],eax
 jb {name}_gate
 cmp [{ACKED:#x}],eax
 jae {name}_window
{name}_gate:
{gate(name + '_pass')}
 inc dword ptr [{REFUSED:#x}]
{name}_refuse:
 mov eax,[esi+{COUNTER:#x}]
 mov [{HOLD_TICK:#x}],eax
 popfd
 xor eax,eax
 ret
{name}_window:
{own}
{name}_pass:
 popfd
 jmp {previous:#x}
'''


def census_source():
    """The departure verdict shared by the two layers that hold the Host for the partner (each keeps its own copy in its page)."""
    return f'''
# ECX = a validated Client with a Server.  EAX = 1 when a well formed walk of the Server's member list finds fewer than two active members
# (node +8 and +0xf set), 0 otherwise or when the list cannot be read.  ESI, EDI, EBX, EBP, EDX are clobbered; ECX is kept.
census:
 mov edi,[ecx+{SERVER:#x}]
 mov eax,edi
 mov edx,0xef
 call {READABLE:#x}
 test eax,eax
 jz census_unknown
 cmp dword ptr [edi],{SERVER_VTABLE:#x}
 jne census_unknown
 mov ebp,[edi+0xdb]
 mov eax,ebp
 mov edx,8
 call {READABLE:#x}
 test eax,eax
 jz census_unknown
 mov esi,ebp
 mov ebx,[ebp]
 xor edi,edi
 push ecx
 mov ecx,9
census_walk:
 cmp ebx,ebp
 je census_walked
 dec ecx
 jz census_broken
 mov eax,ebx
 mov edx,0x39
 call {READABLE:#x}
 test eax,eax
 jz census_broken
 cmp [ebx+4],esi
 jne census_broken
 cmp byte ptr [ebx+8],0
 je census_next
 cmp byte ptr [ebx+0xf],0
 je census_next
 inc edi
census_next:
 mov esi,ebx
 mov ebx,[ebx]
 jmp census_walk
census_walked:
 pop ecx
 cmp [ebp+4],esi
 jne census_unknown
 xor eax,eax
 cmp edi,2
 jae census_out
 mov eax,1
census_out:
 ret
census_broken:
 pop ecx
census_unknown:
 xor eax,eax
 ret
'''


def peer_source():
    """The partner test shared by the two layers that take records from it (each keeps its own copy in its page)."""
    return f'''
# ECX = a validated Client, ESI = a validated packet (+4: the native sender).  EAX = 1 when the sender is a member of this Client's own list
# other than this Client.  EBX, EDX, EDI, EBP are clobbered; ECX and ESI are kept.
peer:
 mov eax,[esi+4]
 test eax,eax
 jz peer_no
 cmp eax,[ecx+0x130]
 je peer_no
 mov eax,[ecx+0x142]
 mov edx,8
 call {READABLE:#x}
 test eax,eax
 jz peer_no
 mov ebp,[ecx+0x142]
 mov ebx,[ebp]
 mov edi,9
peer_walk:
 cmp ebx,ebp
 je peer_no
 dec edi
 jz peer_no
 mov eax,ebx
 mov edx,0x40
 call {READABLE:#x}
 test eax,eax
 jz peer_no
 mov eax,[ebx+0x35]
 cmp eax,[esi+4]
 je peer_yes
 mov ebx,[ebx]
 jmp peer_walk
peer_yes:
 mov eax,1
 ret
peer_no:
 xor eax,eax
 ret
'''


def source(previous):
    clear = ''.join(f' mov dword ptr [{a:#x}],0\n' for a in (ARMED, OWN, ACKED, WINDOW, DEBRIEF_NUMBER, ARM_TICK, PREV_TICK, PENDING,
                                                              PENDING_TICK, GONE_COUNT, RESEND, DEBRIEF_WAIT, DEBRIEF_ACK))
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global arm, debrief, receive, update, reset, order, keyboard, census, peer, barrier_ready

# ESI = the World: bind the record to it (a new World starts with nothing armed).  Nothing else is clobbered.
bind:
 cmp esi,[{W:#x}]
 je bind_out
 mov [{W:#x}],esi
{clear}bind_out:
 ret

# ECX = this game's Client (validated).  EAX, ECX, EDX are clobbered.
send:
 mov eax,[{POLL:#x}]
 mov [{LAST_SEND:#x}],eax
 mov dword ptr [{RESEND:#x}],0
 mov dword ptr [{PAYLOAD:#x}],{MAGIC:#x}
 mov eax,0x101
 cmp dword ptr [ecx+{SERVER:#x}],0
 jne send_role
 mov eax,0x201
send_role:
 mov [{PAYLOAD + 4:#x}],eax
 mov eax,[{ARMED:#x}]
 shl eax,16
 or eax,[{OWN:#x}]
 mov [{PAYLOAD + 8:#x}],eax
 mov eax,[{ACKED:#x}]
 mov [{PAYLOAD + 12:#x}],eax
 mov eax,[{ARM_TICK:#x}]
 mov edx,[{OWN:#x}]
 cmp edx,[{ARMED:#x}]
 je send_tick
 mov eax,[{PREV_TICK:#x}]
send_tick:
 mov [{PAYLOAD + 16:#x}],eax
 mov dword ptr [{VIEW:#x}],{PAYLOAD:#x}
 mov dword ptr [{LENGTH:#x}],{UNITS}
 inc dword ptr [{SENDS:#x}]
 push 0
 push 0
 push {VIEW:#x}
 call {SERIALIZE_CHAT:#x}
 ret

# ESI = the World, EBX = the window just shown, EDI = 1 for the debrief.  EAX, EDX are clobbered.
occur:
 mov eax,[{ARMED:#x}]
 cmp dword ptr [{WINDOW:#x}],0
 je occur_new
 mov [{OWN:#x}],eax
occur_new:
 inc eax
 mov [{ARMED:#x}],eax
 mov [{WINDOW:#x}],ebx
 mov edx,[{ARM_TICK:#x}]
 mov [{PREV_TICK:#x}],edx
 mov edx,[esi+{COUNTER:#x}]
 mov [{ARM_TICK:#x}],edx
 mov dword ptr [{DEBRIEF_WAIT:#x}],0
 mov dword ptr [{DEBRIEF_ACK:#x}],0
 test edi,edi
 jz occur_pending
 mov [{DEBRIEF_WAIT:#x}],eax
 mov [{DEBRIEF_NUMBER:#x}],eax
occur_pending:
 cmp [{PENDING:#x}],eax
 jne occur_timer
 cmp [{PENDING_TICK:#x}],edx
 je occur_known
 test edi,edi
 jnz occur_timer
 cmp dword ptr [{DEBRIEF_NUMBER:#x}],0
 je occur_timer
 inc dword ptr [{OFFSETS:#x}]
occur_known:
 test edi,edi
 jz occur_take
 mov dword ptr [{DEBRIEF_ACK:#x}],1
 jmp occur_timer
occur_take:
 mov [{ACKED:#x}],eax
occur_timer:
 mov eax,[{POLL:#x}]
 sub eax,{REFRESH}
 mov [{LAST_SEND:#x}],eax
 mov dword ptr [{GONE_COUNT:#x}],0
 inc dword ptr [{ARMS:#x}]
 ret

# The text action has just shown its window (or skipped the call: no listener).  Every register and the flags are kept.
arm:
 pushfd
 pushad
 cmp dword ptr [{COOP:#x}],1
 jne arm_out
 mov esi,[{WORLD:#x}]
 test esi,esi
 jz arm_out
 cmp byte ptr [esi+{MULTIPLAYER:#x}],0
 je arm_out
 cmp dword ptr [esi+{LISTENER:#x}],0
 je arm_out
 mov ebx,[{POPUP:#x}]
 test ebx,ebx
 jz arm_out
 call bind
 xor edi,edi
 call occur
arm_out:
 popad
 popfd
 push 1
 mov ecx,0x8be368
 jmp {ARM_NEXT:#x}

# The debrief action has shown its window: the same occurrence, released only with the barrier's own facts.
debrief:
 pushfd
 pushad
 cmp dword ptr [{COOP:#x}],1
 jne debrief_out
 mov esi,[{WORLD:#x}]
 test esi,esi
 jz debrief_out
 cmp byte ptr [esi+{MULTIPLAYER:#x}],0
 je debrief_out
 cmp dword ptr [esi+{LISTENER:#x}],0
 je debrief_out
 mov ebx,[{POPUP:#x}]
 test ebx,ebx
 jz debrief_out
 call bind
 cmp dword ptr [{DEBRIEF_NUMBER:#x}],0
 je debrief_new
 cmp ebx,[{WINDOW:#x}]
 je debrief_out
debrief_new:
 mov edi,1
 call occur
debrief_out:
 popad
 popfd
 jmp {previous[DEBRIEF_SITE]:#x}

# ECX = a validated Client, ESI = the World.  EAX = 1 when the debrief barrier of this context holds its facts here (or none is admitted for
# this World): this game's Done recorded and both member payloads 3.  EBX, EDX, EDI, EBP are clobbered; ECX and ESI are kept.
barrier_ready:
 call barrier_of
 test edi,edi
 jz barrier_yes
 cmp dword ptr [edi],1
 jne barrier_yes
 cmp [edi+4],esi
 jne barrier_yes
 cmp [edi+12],ecx
 jne barrier_yes
 cmp dword ptr [edi+28],1
 jne barrier_no
 cmp byte ptr [ecx+0x104],3
 je barrier_members
 # an older server snapshot took the own value back: published again, exactly as the barrier's own completion test does
 mov byte ptr [ecx+0x104],3
 inc dword ptr [{REPUBLISHED:#x}]
 push ecx
 push esi
 call {PUBLISH:#x}
 pop esi
 pop ecx
 jmp barrier_no
barrier_members:
 cmp dword ptr [ecx+0x146],2
 jne barrier_no
 mov eax,[ecx+0x142]
 mov edx,8
 call {READABLE:#x}
 test eax,eax
 jz barrier_no
 mov ebp,[ecx+0x142]
 mov ebx,[ebp]
 mov edi,2
barrier_walk:
 cmp ebx,ebp
 je barrier_no
 mov eax,ebx
 mov edx,0x40
 call {READABLE:#x}
 test eax,eax
 jz barrier_no
 cmp byte ptr [ebx+9],3
 jne barrier_no
 mov ebx,[ebx]
 dec edi
 jnz barrier_walk
 cmp ebx,ebp
 jne barrier_no
barrier_yes:
 mov eax,1
 ret
barrier_no:
 xor eax,eax
 ret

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
 movzx eax,word ptr [esi+24]
 mov edx,[esi+32]
 test eax,eax
 jz receive_view
 mov ebx,eax
 dec ebx
 cmp dword ptr [{DEBRIEF_WAIT:#x}],0
 je receive_number
 # the debrief waits: a partner at it, or one occurrence past it, has dismissed it
 cmp ebx,[{ARMED:#x}]
 jne receive_debrief
 mov dword ptr [{DEBRIEF_ACK:#x}],1
 jmp receive_pending
receive_debrief:
 cmp eax,[{ARMED:#x}]
 jne receive_nothing
 cmp edx,[{ARM_TICK:#x}]
 jne receive_nothing
 mov dword ptr [{DEBRIEF_ACK:#x}],1
 jmp receive_view
receive_number:
 cmp eax,[{ARMED:#x}]
 je receive_same
 cmp ebx,[{ARMED:#x}]
 jne receive_nothing
receive_pending:
 mov [{PENDING:#x}],eax
 mov [{PENDING_TICK:#x}],edx
 jmp receive_view
receive_same:
 cmp edx,[{ARM_TICK:#x}]
 je receive_take
 # after the debrief the number alone identifies the occurrence, so that two games can never wait for each other for good; counted
 cmp dword ptr [{DEBRIEF_NUMBER:#x}],0
 je receive_nothing
 cmp eax,[{DEBRIEF_NUMBER:#x}]
 jbe receive_nothing
 cmp eax,[{ACKED:#x}]
 jbe receive_view
 inc dword ptr [{OFFSETS:#x}]
receive_take:
 mov [{ACKED:#x}],eax
 jmp receive_view
receive_refused:
 inc dword ptr [{REJECTED:#x}]
 jmp consumed
receive_nothing:
 cmp eax,[{ACKED:#x}]
 jbe receive_view
 inc dword ptr [{MISMATCH:#x}]
receive_view:
 mov edx,[esi+28]
 cmp edx,[{OWN:#x}]
 jae consumed
 mov dword ptr [{RESEND:#x}],1
consumed:
 popad
 popfd
 ret 8
receive_prior:
 popad
 popfd
 jmp {previous[RECEIVE]:#x}

{census_source()}
{peer_source()}
# World update.  ESI = the World.  Every register and the flags are passed on, except that the Host leaves the update while it waits for
# the partner's acknowledgement.
update:
 pushfd
 pushad
 cld
 inc dword ptr [{POLL:#x}]
 cmp dword ptr [{COOP:#x}],1
 jne update_out
 cmp esi,[{WORLD:#x}]
 jne update_out
 cmp byte ptr [esi+{MULTIPLAYER:#x}],0
 je update_out
 call bind
 mov ecx,[esp+{ARGUMENT + 36:#x}]
 test ecx,ecx
 jz update_out
 cmp dword ptr [ecx],{CLIENT_VTABLE:#x}
 jne update_out
 mov eax,[{WINDOW:#x}]
 test eax,eax
 jz update_resend
 cmp eax,[{POPUP:#x}]
 je update_resend
 mov dword ptr [{WINDOW:#x}],0
 mov eax,[{ARMED:#x}]
 mov [{OWN:#x}],eax
 call send
 mov ecx,[esp+{ARGUMENT + 36:#x}]
update_resend:
 cmp dword ptr [{RESEND:#x}],0
 je update_state
 mov edx,[{POLL:#x}]
 sub edx,[{LAST_SEND:#x}]
 cmp edx,{REPAIR}
 jb update_state
 call send
 mov ecx,[esp+{ARGUMENT + 36:#x}]
update_state:
 # the debrief: both dismissals known; released once this game also holds the barrier's facts
 cmp dword ptr [{DEBRIEF_WAIT:#x}],0
 je update_check
 mov eax,[{ARMED:#x}]
 cmp [{OWN:#x}],eax
 jb update_check
 cmp dword ptr [{DEBRIEF_ACK:#x}],1
 jne update_check
 call barrier_ready
 test eax,eax
 jz update_barrier
 mov eax,[{ARMED:#x}]
 mov [{ACKED:#x}],eax
 mov dword ptr [{DEBRIEF_WAIT:#x}],0
 inc dword ptr [{DEBRIEF_RELEASES:#x}]
 jmp update_check
update_barrier:
 inc dword ptr [{BARRIER_WAITS:#x}]
update_check:
 mov eax,[{ARMED:#x}]
 cmp [{OWN:#x}],eax
 jb update_active
 cmp [{ACKED:#x}],eax
 jae update_released
update_active:
 mov edx,[{POLL:#x}]
 sub edx,[{LAST_SEND:#x}]
 cmp edx,{REFRESH}
 jb update_wait
 call send
 mov ecx,[esp+{ARGUMENT + 36:#x}]
update_wait:
 mov eax,[{ARMED:#x}]
 cmp [{OWN:#x}],eax
 jb update_released
 cmp dword ptr [ecx+{SERVER:#x}],0
 je update_released
 mov eax,[{J:#x}]
 sub eax,3
 cmp eax,7
 jbe update_released
 # the Host waits for the partner only: actual departure is the Server's own verdict, never silence
 call census
 test eax,eax
 jz update_present
 inc dword ptr [{GONE_COUNT:#x}]
 cmp dword ptr [{GONE_COUNT:#x}],{GONE}
 jb update_hold
 mov eax,[{ARMED:#x}]
 mov [{ACKED:#x}],eax
 mov dword ptr [{DEBRIEF_WAIT:#x}],0
 inc dword ptr [{DEPARTED:#x}]
 jmp update_released
update_present:
 mov dword ptr [{GONE_COUNT:#x}],0
update_hold:
 # the partner has dismissed the debrief and only the barrier's facts are missing: the Host's update runs (the step tests still refuse)
 cmp dword ptr [{DEBRIEF_WAIT:#x}],0
 je update_leave
 cmp dword ptr [{DEBRIEF_ACK:#x}],1
 je update_released
update_leave:
 inc dword ptr [{HOLDS:#x}]
 mov esi,[{WORLD:#x}]
 mov eax,[esi+{COUNTER:#x}]
 mov [{HOLD_TICK:#x}],eax
 popad
 popfd
 jmp {LEAVE:#x}
update_released:
update_out:
 popad
 popfd
 jmp {previous[UPDATE]:#x}
{step('can_step', previous[OUTER], False)}
{step('inner', previous[INNER], True)}

# Client order append (ECX = Client, two arguments, ``ret 8``).  While this World's hold is active, outside the arming tick itself, the order
# is not queued.  Flags and EAX are kept for the stock routine.
order:
 pushfd
 push eax
 mov eax,[{W:#x}]
 test eax,eax
 jz order_pass
 cmp eax,[{WORLD:#x}]
 jne order_pass
 cmp dword ptr [{COOP:#x}],1
 jne order_pass
 cmp byte ptr [eax+{MULTIPLAYER:#x}],0
 je order_pass
 mov eax,[{ARMED:#x}]
 cmp [{OWN:#x}],eax
 jb order_active
 cmp [{ACKED:#x}],eax
 jae order_pass
order_active:
 mov eax,[{J:#x}]
 sub eax,3
 cmp eax,7
 jbe order_pass
 mov eax,[{W:#x}]
 mov eax,[eax+{COUNTER:#x}]
 cmp eax,[{ARM_TICK:#x}]
 je order_pass
 mov eax,[esp+16]
 cmp byte ptr [eax],{UI_ORDER}
 je order_pass
 inc dword ptr [{ORDERS:#x}]
 pop eax
 popfd
 ret 8
order_pass:
 pop eax
 popfd
 push ecx
 push ebx
 push ebp
 push esi
 mov esi,ecx
 jmp {ORDER_NEXT:#x}

# EDI = the debrief barrier of the story context, 0 for a context without one.  EAX is clobbered.
barrier_of:
 mov eax,[{CONTEXT:#x}]
 mov edi,{BARRIER[0]:#x}
 test eax,eax
 jz barrier_of_out
 mov edi,{BARRIER[2]:#x}
 cmp eax,2
 je barrier_of_out
 mov edi,{BARRIER[3]:#x}
 cmp eax,3
 je barrier_of_out
 xor edi,edi
barrier_of_out:
 ret

# ---- the message window closes on Space / Enter through another virtual than its Done button, which would leave an admitted debrief's Done
# unrecorded (the stock barrier, and with it this hold, would never complete).  That one window's key close goes through its Done handler.
# ECX = the window.
keyboard:
 pushfd
 pushad
 call barrier_of
 test edi,edi
 jz keyboard_stock
 cmp dword ptr [edi],1
 jne keyboard_stock
 cmp [edi+16],ecx
 jne keyboard_stock
 mov eax,[{WORLD:#x}]
 cmp [edi+4],eax
 jne keyboard_stock
 cmp dword ptr [edi+28],0
 jne keyboard_stock
 inc dword ptr [{KEY_ROUTED:#x}]
 popad
 popfd
 push 0
 call {DONE:#x}
 mov al,1
 ret 0xc
keyboard_stock:
 popad
 popfd
 mov eax,[ecx]
 push 0x10
 call dword ptr [eax+0x38]
 jmp {KEY_NEXT:#x}

# Called by the global runtime reset (New, Join, Load) and by the two transition stubs in front of the previous reset chain.
reset:
 mov dword ptr [{W:#x}],0
{clear} jmp {previous[RESET]:#x}
'''


def build(address, previous):
    machine, labels = emitter.assemble(source(previous), address, 'arm')
    if len(machine) > hotfix.PAGE:
        raise ValueError(f'Bounded page exceeded ({len(machine)})')
    return machine + bytes(hotfix.PAGE - len(machine)), labels


def plan(raw):
    previous, transition = verify(raw)
    machine, labels = build(hotfix.next_page_address(raw), previous)
    patches = [(ARM, b'\xe9' + hotfix.rel32(ARM, labels['arm']) + b'\x90\x90'),
               (DEBRIEF_SITE, b'\xe9' + hotfix.rel32(DEBRIEF_SITE, labels['debrief'])),
               (RECEIVE, b'\xe9' + hotfix.rel32(RECEIVE, labels['receive']) + b'\x90\x90'),
               (UPDATE, b'\xe9' + hotfix.rel32(UPDATE, labels['update'])),
               (RESET, b'\xe8' + hotfix.rel32(RESET, labels['reset'])),
               (transition, b'\xe9' + hotfix.rel32(transition, labels['reset'])),
               (OUTER, b'\xe8' + hotfix.rel32(OUTER, labels['can_step'])),
               (INNER, b'\xe8' + hotfix.rel32(INNER, labels['inner'])),
               (ORDER, b'\xe9' + hotfix.rel32(ORDER, labels['order']) + b'\x90'),
               (KEY, b'\xe9' + hotfix.rel32(KEY, labels['keyboard']) + b'\x90\x90')]
    return machine, patches


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)