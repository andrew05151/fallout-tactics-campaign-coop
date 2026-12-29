"""Alpha 3.2 layer 37: a lost partner no longer leaves the Host frozen in the Recruits window, and no Recruits agreement word survives into the next session.

Native findings on the installed build34 (two Wine clients, 55 ms delay per packet, 2026-11-26, ``~/claude/alpha32-native/evidence/b35/``):

A. **The World tick does not run while the Recruits window is open** (the held-tick counter ``D+92`` stays frozen), so none of the shared dialogue's own recovery can act.  The Client's network
   poll (``call`` at ``0x638bb5``, one per frame in every GameMain mode) keeps running on both games.
B. **Guest lost:** the Host stayed at workflow ``W=3`` for good; Done only proposed a CLOSE nobody answered (``Q=1``).  The Host's Server marked the dead member departed about 70 s after the
   loss (member node: active byte ``+0xf`` cleared, DirectPlay record ``+0x31`` zeroed) and nothing consumed that fact.
C. **Host lost:** the Guest needs no help: the stock "Connection to server was lost" box appears over the Recruits window and OK returns to the Main Menu.  The surviving process kept
   ``W=3`` / ``A=3`` afterwards, and nothing clears the protocol's last accepted request serial ``Q+24`` either (``session_reset`` of the agreement has no caller in the composed image):
   in the next session the surviving Guest would refuse every OPEN (``prepare_open`` requires ``W==0``) and would ignore a restarted Host's serials; a surviving Host would offer no Save
   and no Recruit (``Q`` not available).

One page, two re-pointed calls.  No accepted page changes and no check of the agreement is removed.

1. ``pump`` (the call at ``0x638bb5``): runs ``watch`` and continues at the previous callee.  ``watch`` acts only on the **Host** of the exact live co-op dialogue (same World and GameMain as
   the shared dialogue, owned Client with an owned Server) while the Recruits workflow is not idle (``W`` not 0 and not 14).  Two conditions end that exact game with the native End call,
   the same guarded call the shared dialogue's recovery uses (nothing is applied, saved or continued on one side):

   * **confirmed departure**: a well-formed walk of the Server's member list does not hold the bound partner (native player ID ``D+168``) as an active member, continuously for
     ``DEPART_MS`` and at least ``DEPART_POLLS`` polls.  A malformed or unreadable list confirms nothing and restarts the interval;
   * **unanswered agreement**: the Host waits for Ready (``Q=1``) or Done (``Q=3``) of one request for ``PENDING_MS`` of wall clock (a lost partner the transport has not reported yet).

   Recovery result 3 is recorded for the launcher.  The in-flight hire, assignment or dismissal is never written to disk (saving stays refused while ``W`` is not idle); the players
   recover from the last committed save.
2. ``episode`` (the call at ``0x16063b8``, the runtime episode reset that runs only for a player-selected New / Join / Load with no GameMain; automatic reconnects keep the continuing
   campaign): zeroes the per-window agreement words (``W`` state, native control, close receipt, dismissal continuation; ``Q`` state, last accepted serial, held frame; ``A``, ``H``, ``G``
   states; layer 35's catch-up and hold record) and this layer's own state, then continues at the previous callee (layer 3's stale capture reset).  Serial counters that only ever grow
   (``W+24``, ``Q+12``, ``Q+16``) are kept.

``L`` (``0x1551d00``, zero-filled writable ``.bsavdat``, never saved): +0 GameMain, +4 Client, +8 partner ID, +12 admission, +16 departed since, +20 departed polls, +24 departed armed,
+28 pending armed, +32 pending key, +36 pending since, +40 last reason (1 departed, 2 unanswered), +44 ends, +48 episode resets, +52 member count (scratch), +56 member found (scratch).
"""
from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_hotfix_layer as hotfix
from tools.campaign_session_lifecycle import offset

D, WDG = 0xa45000, 0xa45500
W, Q, A, H, G = 0xd13300, 0xd18000, 0xd16000, 0xd12900, 0xd12a00
C = 0x1551c00                                   # layer 35's catch-up / Done hold record
L, L_BYTES = 0x1551d00, 64
WORLD, GAME, TICK, READABLE = 0x8bc564, 0x8bc384, 0x7fc14c, 0xd0f86e
CLIENT_VTABLE, SERVER_VTABLE, GAME_VTABLE, GAME_END_SLOT, GAME_END = 0x824ec0, 0x825260, 0x801ac8, 0x801b00, 0x6c6260
DEPART_MS, DEPART_POLLS, PENDING_MS = 3000, 3, 45000
RECOVERY_RESULT = 3                             # WDG+16: 2 is the shared dialogue's own recovery
PUMP_SITE, PUMP_OLD, PUMP_PRIOR = 0x638bb5, bytes.fromhex('e8cb796c00'), 0xd00585          # Client poll: call 0xd00585 (context router)
EPISODE_SITE, EPISODE_OLD, EPISODE_PRIOR = 0x16063b8, bytes.fromhex('e8430c0300'), 0x1637000    # runtime episode reset: call layer 3's stub
CONTEXT = {
    0x638bac: bytes.fromhex('8d5ef78bcb895c2418'),                  # lea ebx,[esi-9] ; mov ecx,ebx ; mov [esp+0x18],ebx   (the polled Client)
    0x638bba: bytes.fromhex('a0aadd8b00'),                          # the poll's own continuation
    PUMP_PRIOR: bytes.fromhex('9c833d0020d00000'),                  # router: pushfd ; cmp [0xd02000],0
    EPISODE_PRIOR: bytes.fromhex('9cc7050024d10000000000'),         # layer 3: pushfd ; mov dword [M],0
    READABLE: bytes.fromhex('51523d00000100'),                      # readable(EAX, EDX): preserves ECX, EDX
    GAME_END: bytes.fromhex('8b442404568bf18986b3000000'),          # native GameMain End(reason)
}
# Literal constants (the launcher has no assembler).
HOOK_SPANS = ((PUMP_SITE, 5), (EPISODE_SITE, 5))


def verify(raw):
    for address, expected in ((PUMP_SITE, PUMP_OLD), (EPISODE_SITE, EPISODE_OLD), *CONTEXT.items()):
        at = offset(raw, address, len(expected))
        if raw[at:at + len(expected)] != expected:
            raise ValueError(f'Exact accepted Recruits peer-loss seam required at {address:#x}')


def source():
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global pump,episode,watch
pump:
 pushfd
 pushad
 cld
 call watch
 popad
 popfd
 jmp {PUMP_PRIOR:#x}

# Host of the exact live Recruits agreement only.  Clobbers every register (the caller restores them).
watch:
 mov eax,[{W:#x}]
 test eax,eax
 jz idle
 cmp eax,14
 je idle
 cmp dword ptr [{D:#x}],2
 jne idle
 cmp dword ptr [{D + 176:#x}],0
 je idle
 mov eax,[{GAME:#x}]
 test eax,eax
 jz idle
 cmp eax,[{D + 8:#x}]
 jne idle
 mov eax,[{WORLD:#x}]
 cmp eax,[{D + 4:#x}]
 jne idle
 mov esi,[{D + 160:#x}]
 mov eax,esi
 mov edx,0x24c
 call {READABLE:#x}
 test eax,eax
 jz idle
 cmp dword ptr [esi],{CLIENT_VTABLE:#x}
 jne idle
 # The Guest has no owned Server: the stock session-lost handling returns it to the Main Menu.
 mov edi,[esi+0x248]
 mov eax,edi
 mov edx,0xef
 call {READABLE:#x}
 test eax,eax
 jz idle
 cmp dword ptr [edi],{SERVER_VTABLE:#x}
 jne idle
 # Timers belong to one game, Client, partner and dialogue admission.
 mov eax,[{D + 8:#x}]
 cmp eax,[{L:#x}]
 jne rebind
 cmp esi,[{L + 4:#x}]
 jne rebind
 mov eax,[{D + 168:#x}]
 cmp eax,[{L + 8:#x}]
 jne rebind
 mov eax,[{D + 260:#x}]
 cmp eax,[{L + 12:#x}]
 je bound
rebind:
 mov eax,[{D + 8:#x}]
 mov [{L:#x}],eax
 mov [{L + 4:#x}],esi
 mov eax,[{D + 168:#x}]
 mov [{L + 8:#x}],eax
 mov eax,[{D + 260:#x}]
 mov [{L + 12:#x}],eax
 mov dword ptr [{L + 24:#x}],0
 mov dword ptr [{L + 28:#x}],0
bound:
 call census
 cmp eax,2
 jne still_there
 call dword ptr [{TICK:#x}]
 cmp dword ptr [{L + 24:#x}],1
 jne depart_start
 inc dword ptr [{L + 20:#x}]
 sub eax,[{L + 16:#x}]
 cmp eax,{DEPART_MS}
 jb pending
 cmp dword ptr [{L + 20:#x}],{DEPART_POLLS}
 jb pending
 mov ebx,1
 jmp terminate
depart_start:
 mov [{L + 16:#x}],eax
 mov dword ptr [{L + 20:#x}],1
 mov dword ptr [{L + 24:#x}],1
 jmp pending
still_there:
 mov dword ptr [{L + 24:#x}],0
pending:
 mov ebx,[{Q:#x}]
 cmp ebx,1
 je waiting
 cmp ebx,3
 je waiting
 mov dword ptr [{L + 28:#x}],0
 ret
waiting:
 mov eax,[{Q + 16:#x}]
 shl eax,2
 or ebx,eax
 call dword ptr [{TICK:#x}]
 cmp dword ptr [{L + 28:#x}],1
 jne wait_start
 cmp ebx,[{L + 32:#x}]
 jne wait_start
 sub eax,[{L + 36:#x}]
 cmp eax,{PENDING_MS}
 jb done
 mov ebx,2
 jmp terminate
wait_start:
 mov [{L + 36:#x}],eax
 mov [{L + 32:#x}],ebx
 mov dword ptr [{L + 28:#x}],1
done:
 ret
idle:
 mov dword ptr [{L + 24:#x}],0
 mov dword ptr [{L + 28:#x}],0
 ret

# EDI = owned Server.  EAX: 1 the partner is an active member, 2 a well-formed list does not hold it as one, 0 unknown.
census:
 mov dword ptr [{L + 52:#x}],0
 mov dword ptr [{L + 56:#x}],0
 mov ebp,[edi+0xdb]
 mov eax,ebp
 mov edx,8
 call {READABLE:#x}
 test eax,eax
 jz unknown
 mov esi,ebp
 mov ebx,[ebp]
walk:
 cmp ebx,ebp
 je walked
 cmp dword ptr [{L + 52:#x}],8
 jae unknown
 mov eax,ebx
 mov edx,0x39
 call {READABLE:#x}
 test eax,eax
 jz unknown
 cmp [ebx+4],esi
 jne unknown
 mov eax,[ebx+0x35]
 cmp eax,[{D + 168:#x}]
 jne walk_next
 cmp byte ptr [ebx+8],0
 je walk_next
 cmp byte ptr [ebx+0xf],0
 je walk_next
 mov dword ptr [{L + 56:#x}],1
walk_next:
 inc dword ptr [{L + 52:#x}]
 mov esi,ebx
 mov ebx,[ebx]
 jmp walk
walked:
 cmp [ebp+4],esi
 jne unknown
 mov eax,2
 sub eax,[{L + 56:#x}]
 ret
unknown:
 xor eax,eax
 ret

# EBX = reason.  End exactly the current co-op game; never a one-sided continuation.
terminate:
 mov eax,[{GAME:#x}]
 cmp eax,[{D + 8:#x}]
 jne idle
 mov edx,0x140
 call {READABLE:#x}
 test eax,eax
 jz idle
 mov ecx,[{GAME:#x}]
 cmp dword ptr [ecx],{GAME_VTABLE:#x}
 jne idle
 cmp dword ptr [{GAME_END_SLOT:#x}],{GAME_END:#x}
 jne idle
 mov [{L + 40:#x}],ebx
 inc dword ptr [{L + 44:#x}]
 mov dword ptr [{WDG + 16:#x}],{RECOVERY_RESULT}
 mov dword ptr [{D + 176:#x}],0
 mov dword ptr [{D + 88:#x}],0
 mov dword ptr [{L + 24:#x}],0
 mov dword ptr [{L + 28:#x}],0
 push 16
 call {GAME_END:#x}
 ret

# A player-selected New / Join / Load with no GameMain: no agreement word survives into the next session.
episode:
 pushfd
 mov dword ptr [{W:#x}],0
 mov dword ptr [{W + 40:#x}],0
 mov dword ptr [{W + 68:#x}],0
 mov dword ptr [{W + 96:#x}],0
 mov dword ptr [{W + 100:#x}],0
 mov dword ptr [{Q:#x}],0
 mov dword ptr [{Q + 24:#x}],0
 mov dword ptr [{Q + 64:#x}],0
 mov dword ptr [{A:#x}],0
 mov dword ptr [{H:#x}],0
 mov dword ptr [{H + 4:#x}],0
 mov dword ptr [{G:#x}],0
 mov dword ptr [{C:#x}],0
 mov dword ptr [{C + 20:#x}],0
 mov dword ptr [{C + 24:#x}],0
 mov dword ptr [{L:#x}],0
 mov dword ptr [{L + 4:#x}],0
 mov dword ptr [{L + 24:#x}],0
 mov dword ptr [{L + 28:#x}],0
 inc dword ptr [{L + 48:#x}]
 popfd
 jmp {EPISODE_PRIOR:#x}
'''


def build(address):
    machine, labels = emitter.assemble(source(), address, 'pump')
    if len(machine) > hotfix.PAGE:
        raise ValueError('Bounded Recruits peer-loss page exceeded')
    return machine + bytes(hotfix.PAGE - len(machine)), labels


def plan(raw):
    verify(raw)
    at = offset(raw, L, L_BYTES)
    if any(raw[at:at + L_BYTES]):
        raise ValueError('Zero-filled scratch words required')
    machine, labels = build(hotfix.next_page_address(raw))
    return machine, [(PUMP_SITE, b'\xe8' + hotfix.rel32(PUMP_SITE, labels['pump'])),
                     (EPISODE_SITE, b'\xe8' + hotfix.rel32(EPISODE_SITE, labels['episode']))]


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)
