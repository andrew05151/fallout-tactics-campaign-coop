"""Release V1 (WAN-1): a co-op campaign transfer ends only when it stops making progress, not 120 s after it began.

The Guest stopped a transfer 120 s after it began, even while data was still arriving (``0x15ece03`` for the Load / transition path,
``0x1604e53`` for the first-mission pairing).  On a slow line (measured: 105 ms round trip, 0.5 % loss, about 13 KB/s) a 1.87 MB campaign
was 88 % done at that limit.  Both sites now call one routine: while the Guest is receiving (``[0xd20000] == 2``) and the received count
``[0xd20048]`` has moved since it last looked, it moves the bind time ``J+212`` to now, so the same compare measures 120 s *without
progress*.  A transfer that never starts or stalls ends exactly as before.

The two limits that sit around the transfer are raised to match, in place:

* the carrier's total limit for both roles (``0x15beb0a``) from 300 to 900 s (a late save can need 225-280 s at 13 KB/s);
* the loading curtain's "no progress" card (``0x1632577``) from 150 to 300 s.

The loading curtain had two limits of its own that ended a healthy slow transfer (review of Integration 1, finding 7): 300 s without a new
step and 360 s in total (``0x163256f`` / ``0x163257f``).  On the Host neither moved: it hands the whole campaign to DirectPlay long before
the Guest has it, so its own count stands still while the data still arrives.

* The Guest now tells the Host every 2 s how much it holds (a control frame of type 6, sent like its hello and acknowledgement; hooked
  where the Guest's lobby pump has nothing else to send, ``0x15beb3d``).  The Host accepts it only for the running transfer (same nonce and
  size; ``0x15be5e0``) and stores the count.
* The curtain counts both limits from the last progress of the transfer: the count the Guest holds on the Guest, the reported count on the
  Host.  A stalled transfer ends as long after its last byte as it did before after its start; the carrier's 900 s stays the last bound.
* The Host's 120 s "no Guest has arrived" Leave card (``campaign_seamless_load``, in-game Load) also counts from the last report, or it
  would be offered over a healthy transfer.
* That card's clock is never set ahead of the time (owner review, Astra finding 9).  It was kept as ``now | 1``; at an even count a
  second look within the same millisecond (on Windows the count stands still for 10-16 ms) saw an age of 4294967295 ms and raised the
  card at once.  The refresh here stores ``now`` (one back if that is 0), and the ``or eax,1`` of the card's own first start
  (``0x16d08d0``) is removed: a stored 0 just starts the clock again on the next pass.

DirectPlay's own loss detection (75-82 s) still ends a dead connection first.  The other copies of these routines are not reached.

State (``campaign_alpha5_state.V1_NET``): ``+0x18`` the received count last seen, ``+0x1c`` how often the limit moved, ``+0x24`` the count
the Guest reported (Host), ``+0x28`` / ``+0x2c`` the count last reported and when (Guest), ``+0x30`` / ``+0x34`` the count the curtain last
saw and when it changed, ``+0x38`` reports accepted (Host).
"""
import struct

from tools import campaign_alpha5_state as state
from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_hotfix_layer as hotfix
from tools.campaign_session_lifecycle import offset

J = 0x1581dc0                                            # the Guest's Load continuation record; +212 = when it was bound
TRANSFER, RECEIVED = 0xd20000, 0xd20048                  # delivery state (2 = receiving) and received byte count
LAST, MOVES = state.V1_NET + 0x18, state.V1_NET + 0x1c
ACKED, SENT, SENT_AT, SEEN, PROGRESS_AT, REPORTS = (state.V1_NET + at for at in (0x24, 0x28, 0x2c, 0x30, 0x34, 0x38))
REPORT_MS, REPORT_TYPE, FRAME = 2000, 6, 116

# the carrier's frame buffer (decoded on receipt, built by ``frame``) and the places of its live copy
T = TRANSFER + 0x400
FRAME_ROUTINE, SEND_ROUTINE, POLL_DONE, REFUSED = 0x15bee49, 0x15beea7, 0x15bee3e, 0x15be74b
HOST_OTHER_SITE, GUEST_IDLE_SITE = 0x15be5e0, 0x15beb3d         # "jne refused" (not hello, not ack) ; "jmp poll_done"
HOST_OTHER_OLD = bytes.fromhex('0f8565010000')
GUEST_IDLE_OLD = bytes.fromhex('e9fc020000')
# the curtain: "mov edx,eax ; sub edx,[D+step]" and "... [D+raise]" in front of its two compares
CURTAIN = 0x1540000
RAISE_AT, STEP_AT = CURTAIN + 0x44, CURTAIN + 0x48
STEP_SITE, TOTAL_SITE = 0x163256f, 0x163257f
STEP_OLD = b'\x89\xc2\x2b\x15' + struct.pack('<I', STEP_AT)
TOTAL_OLD = b'\x89\xc2\x2b\x15' + struct.pack('<I', RAISE_AT)
# campaign_seamless_load: when the Host's "no Guest has arrived" clock started (0: not running)
LOBBY_CLOCK = state.SEAMLESS + 172
# the card's first start: "or eax,1 ; mov [clock],eax"
CLOCK_START_SITE, CLOCK_START_OLD = 0x16d08d0, b'\x83\xc8\x01'
CLOCK_STORE = b'\xa3' + struct.pack('<I', LOBBY_CLOCK)
TICK = 0x7fc14c
NO_PROGRESS_MS = 120000
SITES = (0x15ece03, 0x1604e53)
SITE_OLD = b'\x2b\x05' + struct.pack('<I', J + 212) + b'\x3d' + struct.pack('<I', NO_PROGRESS_MS)   # sub eax,[J+212] ; cmp eax,120000
# in place: (address of the immediate, old, new, the compare before it)
LIMITS = ((0x15beb0b, 300000, 900000, 0x15beb0a, b'\x3d'),                 # cmp eax,300000: the carrier's total
          (0x1632579, 150000, 300000, 0x1632577, b'\x81\xfa'))             # cmp edx,150000: the curtain's no-progress card
EXACT = tuple((site, SITE_OLD) for site in SITES) + ((HOST_OTHER_SITE, HOST_OTHER_OLD), (GUEST_IDLE_SITE, GUEST_IDLE_OLD),
                                                   (STEP_SITE, STEP_OLD), (TOTAL_SITE, TOTAL_OLD),
                                                   (CLOCK_START_SITE, CLOCK_START_OLD))
HOOK_SPANS = tuple((site, len(old)) for site, old in EXACT) + tuple((at, 4) for at, *_ in LIMITS)


def verify(raw):
    # the two sends this layer calls are checked by their first instruction
    for site, old in EXACT + ((FRAME_ROUTINE, b'\xa3' + struct.pack('<I', T)), (SEND_ROUTINE, b'\xa1' + struct.pack('<I', TRANSFER + 240)),
                                (CLOCK_START_SITE + 3, CLOCK_STORE)):
        at = offset(raw, site, len(old))
        if raw[at:at + len(old)] != old:
            raise ValueError(f'Exact transfer site required at {site:#x}')
    for _, old, _, start, opcode in LIMITS:
        expected = opcode + struct.pack('<I', old)
        at = offset(raw, start, len(expected))
        if raw[at:at + len(expected)] != expected:
            raise ValueError(f'Exact transfer limit required at {start:#x}')
    state.verify_free(raw, LAST, 8)
    state.verify_free(raw, ACKED, REPORTS + 4 - ACKED)          # +0x20 between them is campaign_lobby_assigner_retry's


def source():
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global bound, guest_report, host_report, step_limit, total_limit
# EAX = now.  EDX is free here (it was just clobbered by GetTickCount); the flags of the compare are returned.
bound:
 cmp dword ptr ds:[{TRANSFER:#x}],2
 jne total
 mov edx,dword ptr ds:[{RECEIVED:#x}]
 cmp edx,dword ptr ds:[{LAST:#x}]
 je total
 mov dword ptr ds:[{LAST:#x}],edx
 mov dword ptr ds:[{J + 212:#x}],eax
 inc dword ptr ds:[{MOVES:#x}]
total:
 sub eax,dword ptr ds:[{J + 212:#x}]
 cmp eax,{NO_PROGRESS_MS}
 ret

# Guest lobby pump with nothing else to send: while receiving, say every {REPORT_MS} ms how much has arrived.
guest_report:
 cmp dword ptr ds:[{TRANSFER:#x}],2
 jne report_done
 mov eax,dword ptr ds:[{RECEIVED:#x}]
 cmp eax,dword ptr ds:[{SENT:#x}]
 je report_done
 call dword ptr ds:[{TICK:#x}]
 mov edx,eax
 sub eax,dword ptr ds:[{SENT_AT:#x}]
 cmp eax,{REPORT_MS}
 jb report_done
 mov dword ptr ds:[{SENT_AT:#x}],edx
 mov eax,dword ptr ds:[{RECEIVED:#x}]
 mov dword ptr ds:[{SENT:#x}],eax
 mov eax,{REPORT_TYPE}
 call {FRAME_ROUTINE:#x}                     # fills the frame: type, nonce, size, received count
 mov dword ptr ds:[{TRANSFER + 240:#x}],{FRAME}
 call {SEND_ROUTINE:#x}
report_done:
 jmp {POLL_DONE:#x}

# Host, a control frame that is neither hello nor acknowledgement: accept a report of the running transfer only.
host_report:
 cmp dword ptr ds:[{T:#x}],{REPORT_TYPE}
 jne not_report
 cmp dword ptr ds:[{TRANSFER:#x}],2
 jne not_report
 cmp dword ptr ds:[{TRANSFER + 240:#x}],{FRAME}
 jne not_report
 mov eax,dword ptr ds:[{T + 4:#x}]
 cmp eax,dword ptr ds:[{TRANSFER + 48:#x}]
 jne not_report
 mov eax,dword ptr ds:[{T + 8:#x}]
 cmp eax,dword ptr ds:[{TRANSFER + 52:#x}]
 jne not_report
 mov eax,dword ptr ds:[{T + 12:#x}]
 cmp eax,dword ptr ds:[{TRANSFER + 56:#x}]
 jne not_report
 mov eax,dword ptr ds:[{T + 16:#x}]
 cmp eax,dword ptr ds:[{TRANSFER + 60:#x}]
 jne not_report
 mov eax,dword ptr ds:[{T + 44:#x}]
 cmp eax,dword ptr ds:[{TRANSFER + 68:#x}]
 jne not_report
 mov eax,dword ptr ds:[{T + 48:#x}]
 cmp eax,dword ptr ds:[{TRANSFER + 68:#x}]
 ja not_report
 mov dword ptr ds:[{ACKED:#x}],eax
 inc dword ptr ds:[{REPORTS:#x}]
 ret
not_report:
 jmp {REFUSED:#x}

# Curtain, EAX = now.  Note progress of the transfer, then return EDX = now - time of the last step (the compare follows).
step_limit:
 push ecx
 cmp dword ptr ds:[{TRANSFER:#x}],2
 jne step_return
 mov ecx,dword ptr ds:[{RECEIVED:#x}]        # Guest: what has arrived
 cmp dword ptr ds:[{TRANSFER + 4:#x}],1
 jne counted
 mov ecx,dword ptr ds:[{ACKED:#x}]           # Host: what the Guest says has arrived
counted:
 cmp ecx,dword ptr ds:[{SEEN:#x}]
 je step_return
 mov dword ptr ds:[{SEEN:#x}],ecx
 mov dword ptr ds:[{PROGRESS_AT:#x}],eax
 mov dword ptr ds:[{STEP_AT:#x}],eax
 cmp dword ptr ds:[{LOBBY_CLOCK:#x}],0
 je step_return
 mov ecx,eax                                # 0 means "not running": then one back, never a time in the future
 test ecx,ecx
 jnz clock_set
 dec ecx
clock_set:
 mov dword ptr ds:[{LOBBY_CLOCK:#x}],ecx
step_return:
 pop ecx
 mov edx,eax
 sub edx,dword ptr ds:[{STEP_AT:#x}]
 ret

# Curtain, EAX = now: EDX = now - the later of "raised" and "last progress".  A progress time of an earlier curtain is not used.
total_limit:
 push ecx
 mov edx,dword ptr ds:[{PROGRESS_AT:#x}]
 sub edx,dword ptr ds:[{RAISE_AT:#x}]
 mov ecx,eax
 sub ecx,dword ptr ds:[{RAISE_AT:#x}]
 cmp edx,ecx
 ja since_raise
 mov edx,eax
 sub edx,dword ptr ds:[{PROGRESS_AT:#x}]
 pop ecx
 ret
since_raise:
 mov edx,ecx
 pop ecx
 ret
'''


def build(address):
    machine, labels = emitter.assemble(source(), address, 'bound')
    if len(machine) > hotfix.PAGE:
        raise ValueError('Bounded transfer progress page exceeded')
    return machine + bytes(hotfix.PAGE - len(machine)), labels


def plan(raw):
    verify(raw)
    machine, labels = build(hotfix.next_page_address(raw))
    def call(site, name, old):
        return site, b'\xe8' + hotfix.rel32(site, labels[name]) + b'\x90' * (len(old) - 5)
    patches = [call(site, 'bound', SITE_OLD) for site in SITES]
    patches += [call(STEP_SITE, 'step_limit', STEP_OLD), call(TOTAL_SITE, 'total_limit', TOTAL_OLD),
                (HOST_OTHER_SITE, b'\x0f\x85' + hotfix.rel32(HOST_OTHER_SITE + 1, labels['host_report'])),
                (GUEST_IDLE_SITE, b'\xe9' + hotfix.rel32(GUEST_IDLE_SITE, labels['guest_report']))]
    patches += [(at, struct.pack('<I', new)) for at, _, new, *_ in LIMITS]
    patches.append((CLOCK_START_SITE, b'\x90' * len(CLOCK_START_OLD)))
    return machine, patches


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)
