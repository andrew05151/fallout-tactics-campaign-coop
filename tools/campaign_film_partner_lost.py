"""Release V1: the Host's shared film hold ends when its partner is gone, instead of holding the Host for ever.

During a shared film no World turns run, and "Player X has left the game." is itself a turn, so a Guest lost during a film was never
reported: the Host waited for the partner's film phase for ever (native Wine, 2026-12-19; the only permanent wait found).  The Host now
asks its own Server member list (the walk ``campaign_blocking_message_ack.census_source()``; an inactive or removed member counts as
gone).  After 180 consecutive frames with fewer than two active members:

* while the lease check still passes (the Guest is still listed on the Client), the re-pointed votes call ``0x15e92ca`` sets the partner's
  phase ``D+116`` to "released" (``base+4``) and his skip vote ``D+164``.  The film plays on or the Host skips it, and then ends as after a
  real release;
* when the lease check fails (the Client's member list no longer has two entries), the stock code stored fault 5 at ``0x15e93d3``, which
  also never releases.  That site now counts instead of faulting.  While the Host's own film is still to be played or playing
  (``D`` = 1) it does what the votes call does and stays held: releasing there would run the World behind the film window, and the
  trigger call that co-op leaves out would be made at the film's end.  Once the film has ended or been skipped (``D`` = 2 or 3) the
  hold is released as ``0x15e9359`` does.  Any other lease failure (the partner is still there, a changed Client, the Guest) stores
  fault 5 as before.
* the Host's skip is applied by the film window's update, which asks the lease check again (``0x15e99bd``).  That call accepts, too,
  the lost partner counted above; without it the Host's skip would be swallowed once the Client's list has dropped him.
  The list does drop without a turn: natively the failed-lease path ran 13 to 28 s after the Guest's process was killed during a film.

A Guest that loses its Host keeps the stock "Connection to server was lost" box.  The frame count is per process and only read by the Host,
so it cannot affect the lockstep simulation (no turns run during the hold anyway).

State (``campaign_alpha5_state.V1_NET``): ``+0`` consecutive frames with the partner gone, ``+4`` holds released this way.
"""
from tools import campaign_alpha5_state as state
from tools import campaign_blocking_message_ack as ack
from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_hotfix_layer as hotfix
from tools.campaign_session_lifecycle import offset

FILM = 0x1553100                 # D of the film driver: 0 state, +8 GameMain, +12 Client, +40 base, +60 fault, +116 peer phase, +164 peer vote
GAMEMAIN = 0x8bc384
GONE_FRAMES = 180
COUNT, RELEASES = state.V1_NET, state.V1_NET + 4

VOTES_CALL, VOTES = 0x15e92ca, 0x15e98ff
SKIP_LEASE_CALL, LEASE = 0x15e99bd, 0x15e9408         # apply_vote: call lease_context, between push esi and pop esi
FAULT_SITE, FAULT_DONE = 0x15e93d3, 0x15e93dd
RELEASE, HELD = 0x15e9359, 0x15e93bb
FAULT_OLD = bytes.fromhex('c7053c31550105000000')            # mov dword [D+60],5
HOOK_SPANS = ((VOTES_CALL, 5), (FAULT_SITE, len(FAULT_OLD)), (SKIP_LEASE_CALL, 5))

CONTEXT_BYTES = {
    0x15e92c2: bytes.fromhex('85c00f8409010000'),            # test eax,eax ; je 0x15e93d3 (the lease check failed)
    FAULT_DONE: bytes.fromhex('ebdc'),                       # jmp 0x15e93bb (held)
    0x15e9359: bytes.fromhex('c7050031550100000000'),        # the release: state := 0 ...
    0x15e937d: bytes.fromhex('ba01000000e8f9020000e970050000'),  # ... publish 1, return "not held"
    0x15e93bb: bytes.fromhex('ff054c315501b801000000c3'),    # held: count, return 1
    0x15e98ff: bytes.fromhex('a1743155018b1528315501'),      # the votes routine: peer phase against base
    LEASE: bytes.fromhex('833d0080940001'),                  # the lease check: cmp [co-op],1
    SKIP_LEASE_CALL - 1: b'\x56',                            # push esi
    SKIP_LEASE_CALL + 5: bytes.fromhex('5e85c0'),            # pop esi ; test eax,eax
}


def verify(raw):
    for site, target in ((VOTES_CALL, VOTES), (SKIP_LEASE_CALL, LEASE)):
        at = offset(raw, site, 5)
        if raw[at:at + 5] != b'\xe8' + hotfix.rel32(site, target):
            raise ValueError(f'Exact film hold call required at {site:#x}')
    for address, expected in ((FAULT_SITE, FAULT_OLD), *CONTEXT_BYTES.items()):
        at = offset(raw, address, len(expected))
        if raw[at:at + len(expected)] != expected:
            raise ValueError(f'Exact film hold bytes required at {address:#x}')
    state.verify_free(raw, COUNT, 8)


def source():
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global votes,lost,skip_lease
# The lease check passed: the Client still lists a partner, but the Server may already know he is gone.
votes:
 pushad
 mov ecx,dword ptr [{FILM + 12:#x}]
 cmp dword ptr [ecx+{ack.SERVER:#x}],0
 je votes_present
 call census
 test eax,eax
 jz votes_present
 inc dword ptr [{COUNT:#x}]
 cmp dword ptr [{COUNT:#x}],{GONE_FRAMES}
 jb votes_out
 cmp dword ptr [{FILM + 164:#x}],1
 je votes_set
 inc dword ptr [{RELEASES:#x}]
votes_set:
 call agree
 jmp votes_out
votes_present:
 mov dword ptr [{COUNT:#x}],0
votes_out:
 popad
 jmp {VOTES:#x}

# The lease check failed.  Only a Host whose Server member list has lost the partner keeps counting; everything else is fault 5 as before.
lost:
 pushad
 call gone
 test eax,eax
 jz fault
 inc dword ptr [{COUNT:#x}]
 cmp dword ptr [{COUNT:#x}],{GONE_FRAMES}
 jb still_held
 cmp dword ptr [{FILM:#x}],1
 jne ended
 # the Host's own film is still to be played or playing: stay held, and agree for the partner.  The votes routine, which turns two
 # skip votes into the authority to close the window, does not run while the lease check fails, so that step is made here.
 call agree
 cmp dword ptr [{FILM + 156:#x}],1
 jne still_held
 cmp dword ptr [{FILM + 44:#x}],1
 jne still_held
 mov dword ptr [{FILM + 168:#x}],1
still_held:
 popad
 jmp {HELD:#x}
ended:
 mov dword ptr [{COUNT:#x}],0
 inc dword ptr [{RELEASES:#x}]
 popad
 jmp {RELEASE:#x}
fault:
 popad
 mov dword ptr [{FILM + 60:#x}],5
 jmp {FAULT_DONE:#x}

# 0x15e99bd: the window update's own lease check before it applies a skip (ESI, the window, is saved by the caller).
skip_lease:
 call {LEASE:#x}
 test eax,eax
 jnz skip_out
 call gone
 test eax,eax
 jz skip_out
 cmp dword ptr [{COUNT:#x}],{GONE_FRAMES}
 jae skip_out
 xor eax,eax
skip_out:
 ret

# The partner's phase "released" and his skip vote.
agree:
 mov eax,dword ptr [{FILM + 40:#x}]
 add eax,4
 mov dword ptr [{FILM + 116:#x}],eax
 mov dword ptr [{FILM + 164:#x}],1
 ret

# EAX = 1 when this is the film's own Host (same GameMain and Client) and its Server's list has lost the partner.  Registers are clobbered.
gone:
 mov eax,dword ptr [{GAMEMAIN:#x}]
 cmp eax,dword ptr [{FILM + 8:#x}]
 jne gone_no
 mov edx,0x230
 call {ack.READABLE:#x}
 test eax,eax
 jz gone_no
 mov eax,dword ptr [{GAMEMAIN:#x}]
 mov ecx,dword ptr [eax+0xfe]
 cmp ecx,dword ptr [{FILM + 12:#x}]
 jne gone_no
 mov eax,ecx
 mov edx,0x250
 call {ack.READABLE:#x}
 test eax,eax
 jz gone_no
 mov ecx,dword ptr [{FILM + 12:#x}]
 cmp dword ptr [ecx],{ack.CLIENT_VTABLE:#x}
 jne gone_no
 cmp dword ptr [ecx+{ack.SERVER:#x}],0
 je gone_no
 jmp census
gone_no:
 xor eax,eax
 ret
{ack.census_source()}
'''


def build(address):
    machine, labels = emitter.assemble(source(), address, 'votes')
    if len(machine) > hotfix.PAGE:
        raise ValueError('Bounded film partner page exceeded')
    return machine + bytes(hotfix.PAGE - len(machine)), labels


def plan(raw):
    verify(raw)
    machine, labels = build(hotfix.next_page_address(raw))
    return machine, [(VOTES_CALL, b'\xe8' + hotfix.rel32(VOTES_CALL, labels['votes'])),
                     (FAULT_SITE, b'\xe9' + hotfix.rel32(FAULT_SITE, labels['lost']) + b'\x90' * (len(FAULT_OLD) - 5)),
                     (SKIP_LEASE_CALL, b'\xe8' + hotfix.rel32(SKIP_LEASE_CALL, labels['skip_lease']))]


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)
