"""Alpha 3.2 layer 17: a Recruits OPEN that the Guest cannot answer is refused instead of silently dropped, and an unapplied OPEN never deadlocks the shared Done.

Nov 24 playtest (Opus report H, ``poc/alpha32/opus/H_REPORT.md``; Host 05:40Z): after M3 the Recruit button "did nothing" and then the game ended through the 20 s shared-dialogue
recovery.  The sequence: the Host's Recruit press sends a Prepare (workflow ``W`` = 1 PREPARED, protocol ``Q`` = 1 "host waits Ready").  The Guest's ``guest_prepare``
(``campaign_recruits_assignment_protocol``) compares ITS World counter (``[[Q+100]+0x2eb]``, 9460: it had paused 13 ticks earlier at its own speech admission) with the
Prepare's (``R+12``, 9473), found them different and took ``ignored`` (``inc [Q+40]; ret``): no reply.  The Host has no timeout for ``Q == 1``, so ``W == 1`` stayed set.
Pressing Done then reached the workflow ``mode`` router with ``[W] == 1``: the router only accepts the Recruits window's own close (return ``0x4d70a1``), so the stock
speech-window Done's ``setMode(0)`` (return ``0x4cffec``, called by the story ``native_close`` with ``[D+188] == 1``) was SWALLOWED (``inc [W+52]; ret 4``), the speech window
stayed open (``GM+0x136``), the story pause stayed held and 20 s later ``story_deadline`` ended the game (``campaign_recovery`` "Shared dialogue could not recover safely").

1. **Guest refusal (H2-b).**  The mismatching-counter ``jne ignored`` (6 bytes at ``0x15f6a09``) now jumps to a stub that does exactly what the accepted path does before it
   could refuse for any other reason: ``[Q+24] = [R+8]`` (accept the request sequence), ``copy_request``, ``bind``, then the existing ``guest_refuse`` (``Q = 13``, send message 6).  The Host's
   existing ``host_message`` R == 6 at ``Q == 1`` verifies the request identity and cancels the prepared OPEN (``W = 0``, ``A = 0``, ``Q = 13``), so the player can press Recruit again
   and the stock Done is no longer swallowed.  No counter, fingerprint or position check is weakened: an unequal counter is still a refusal, it is just no longer silent.
2. **Host safety (H2-a).**  At the start of ``mode_close`` (8 bytes at ``0x15f40b5``): when ``[W] == 1`` (OPEN prepared, never applied; ``cancel_open`` already proves it is cancellable
   without poison), the caller is the stock speech Done's ``setMode(0)`` (return ``0x4cffec``, argument 0), the router's own instance check holds and the story's granted native close is in
   progress (``[D+188] == 1``), the stub runs the same cancel the Host runs on a Guest refusal (``call 0x15e45af``: the workflow ``backend_cancel_body``), sets ``Q = 13`` and lets the stock
   ``setMode(0)`` run (``jmp 0x15e5498``).  A refused cancel, any other caller or any other workflow state takes the original compare unchanged.

Known limitation (Sol, Alpha 3.2 review round 1, should-fix; PRE-EXISTING in Hotfix 3 and not worsened by this layer): the Host's Recruit callback (``0x4d0110 -> 0x15f4000``)
checks the Host role but not that the Host is the dialogue's initiator.  In a GUEST-initiated dialogue with EQUAL counters the Guest can send Ready and then press Done (Done sets the
Guest's ``D+180``); if the Host handles Ready before it observes the Guest's close phase it applies OPEN (``W=2``) and sends Commit, which the Guest's Recruits envelope now rejects
(``D+180`` set), leaving the Host outside the ``W == 1`` cancel above.  For a HOST-initiated Done the Host's own ``D+180`` and phase checks close the race before application.  This layer
changes only the mismatching-counter branch and the ``W == 1`` close, so that ordering is exactly as in Hotfix 3.  Smallest correction (not implemented here, it is protocol code that needs
native two-client packet-ordering tests): require the Host to be the dialogue initiator when proposing OPEN, or arbitrate OPEN and Done before either peer applies.
"""
from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_hotfix_layer as hotfix
from tools.campaign_session_lifecycle import offset

Q, R = 0xd18000, 0xd18100                       # protocol state / receive record
W, A_RECORD = 0xd13300, 0xd16000                # workflow state / assignment record
D_CLOSE = 0xa450bc                              # story D+188: the granted native close is running
COPY_REQUEST, BIND, GUEST_REFUSE, IGNORED = 0x15f67bd, 0x15f66ef, 0x15f6a6b, 0x15f6be6
BACKEND_CANCEL, MODE_OLD, MODE_NEXT, MODE_NO = 0x15e45af, 0x15e5498, 0x15f40bd, 0x15f411d
GUEST_SITE, GUEST_OLD = 0x15f6a09, bytes.fromhex('0f85d7010000')                 # jne ignored
MODE_SITE, MODE_OLD_BYTES = 0x15f40b5, bytes.fromhex('817c2424a1704d00')         # cmp dword ptr [esp+36],0x4d70a1
STORY_DONE_RETURN = 0x4cffec
CONTEXT = {
    0x15f69f7: bytes.fromhex('8b156480d100'),                    # mov edx,[Q+100]
    0x15f69fd: bytes.fromhex('8b92eb020000'),                    # mov edx,[edx+0x2eb]
    0x15f6a03: bytes.fromhex('3b150c81d100'),                    # cmp edx,[R+12]
    0x15f6a0f: bytes.fromhex('a31880d100e8a4fdffffe8d1fcffff'),  # mov [Q+24],eax ; call copy_request ; call bind
    0x15f6a6b: bytes.fromhex('c70500 80d1000d000000b806000000e9'.replace(' ', '')),    # guest_refuse: Q = 13 ; eax = 6 ; jmp send
    0x15e45af: bytes.fromhex('e967110100'),                      # jmp backend_cancel_body
    0x15f40bd: bytes.fromhex('755e'),                            # jne mode_no (the compare's branch)
}


def verify(raw):
    for address, expected in ((GUEST_SITE, GUEST_OLD), (MODE_SITE, MODE_OLD_BYTES), *CONTEXT.items()):
        at = offset(raw, address, len(expected))
        if raw[at:at + len(expected)] != expected:
            raise ValueError(f'Exact live Recruits protocol/router bytes required at {address:#x}')


def source():
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global mismatch,closeguard
# Guest: the World counter differs from the Prepare's.  EAX still holds [R+8] (the request sequence).
mismatch:
 mov [{Q + 24:#x}],eax
 call {COPY_REQUEST:#x}
 call {BIND:#x}
 jmp {GUEST_REFUSE:#x}
# Host router, mode_close entry (inside pushfd+pushad: [esp+36] = caller return, [esp+40] = the setMode argument, [esp+24] = ECX).
closeguard:
 cmp dword ptr [{W:#x}],1
 jne original
 cmp dword ptr [esp+36],{STORY_DONE_RETURN:#x}
 jne original
 cmp dword ptr [esp+40],0
 jne original
 mov eax,[esp+24]
 cmp eax,[{W + 8:#x}]
 jne original
 cmp dword ptr [{D_CLOSE:#x}],1
 jne original
 call {BACKEND_CANCEL:#x}
 test eax,eax
 jz original
 mov dword ptr [{Q:#x}],13
 popad
 popfd
 jmp {MODE_OLD:#x}
original:
 cmp dword ptr [esp+36],0x4d70a1
 jmp {MODE_NEXT:#x}
'''


def build(address):
    machine, labels = emitter.assemble(source(), address, 'mismatch')
    if len(machine) > hotfix.PAGE:
        raise ValueError('Bounded Recruits refusal page exceeded')
    return machine + bytes(hotfix.PAGE - len(machine)), labels


def plan(raw):
    verify(raw)
    machine, labels = build(hotfix.next_page_address(raw))
    return machine, [(GUEST_SITE, b'\x0f\x85' + hotfix.rel32(GUEST_SITE + 1, labels['mismatch'])),
                     (MODE_SITE, b'\xe9' + hotfix.rel32(MODE_SITE, labels['closeguard']) + b'\x90' * (len(MODE_OLD_BYTES) - 5))]


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)


# Literal constants (the launcher has no assembler); verified against the layer in the tests.
HOOK_SPANS = ((GUEST_SITE, 6), (MODE_SITE, 8))
