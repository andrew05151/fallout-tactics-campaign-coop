"""Alpha 3.2 layer 35: the Recruits agreement no longer fails because the two games stopped in slightly different states (second audit, priority one).

Native findings of 2026-11-25 on the installed build33 (two Wine clients; ``poc/alpha32/ALPHA32_FABLE_AUDIT2_REPORT.md``, evidence ``~/claude/alpha32-native/evidence/b34/``):

A. **"Recruit does nothing."**  The Recruits fingerprint (``campaign_recruits_workflow``, ``fingerprint_body``) hashes the World's generator word ``World+0x729``.  The engine reseeds that
   word at the start of every tick from the synchronised seed, but the number of draws inside a tick is not the same on both games (measured: 7 and 8, 11 and 6, 13 and 9 draws from the
   same seed at the same counter).  With equal World counters and identical rosters the Guest then computed another fingerprint, answered the Prepare with the existing refusal (message 6)
   and the Host cancelled: three of four dialogues, on build33 and on Hotfix 3 alike.  The word cannot simply be left out: the native Recruits constructor draws from it (seen changing
   to the same value on both games when it started equal).
B. **The Nov 24 freeze (Opus report H).**  The speech that opens the shared dialogue is produced by each game's own simulation, so one game can open it some ticks before the other (human
   log: Guest 9460, Host 9473; reproduced natively: Guest 10082, Host 10102).  Layer 17 turned the Guest's silence into a refusal, so Recruit then did nothing until the dialogue was
   closed and opened again.  In every observed case the Guest was behind: once the Host has stopped, the Guest cannot pass the Host's tick.
C. **Guest-initiated OPEN / Done race** (Sol, Alpha 3.2 round 1, should-fix; documented in layer 17): the Guest answers Ready and then presses Done before the Host's Commit arrives; its
   Recruits envelope rejects the Commit (close requested), the Host has already applied OPEN, both games end through the 20 s shared-dialogue recovery.

One page, four re-pointed instructions.  Every accepted page stays byte for byte; no check of the agreement is removed.

1. ``open_sync`` (6 bytes ``mov eax,[ecx+0x2eb]`` in ``prepare_open``, ``0x15f46af``; both games run it for the same OPEN, the Guest only after its counter test passed): the generator
   word is set to the World counter before the fingerprint.  Both games then hash the same word and the native constructor draws the same values.  The World is held by the dialogue and
   the engine reseeds the word at its next tick, so nothing else reads the value.
2. ``guest_behind`` (the ``jne`` at ``0x15f6a09`` that layer 17 pointed at its refusal): when the Prepare's counter is AHEAD of this World by at most ``MAX_BEHIND`` ticks and the shared
   dialogue holds this World (``D+88 == 1``, phase 19), the request is remembered (``C``) instead of refused.  Any other difference takes layer 17's refusal exactly as before.
3. ``tick_catchup`` (7 bytes ``cmp dword [D+88],1`` at ``0x15568e8``, the Bunker dialogue's pause decision): while a request is remembered and this World is behind it, the tick is NOT
   held, so the stock tick consumes the Host's pending ticks one by one.  At the Prepare's counter the remembered message is handed to the accepted ``guest_message`` (after the accepted
   ``scope``), which now finds equal counters and answers as for any Prepare.  The Host needs no second press.  A request that is not reached within ``CATCHUP_MS`` is refused through
   layer 17's stub; a changed World, another message or a counter beyond the request drops it silently (the Host's Done then cancels the prepared OPEN, layer 17).
4. ``done_arbitrate`` (10 bytes ``mov dword [D+180],1`` at ``0x15569d1``, the initiator's Done in the Bunker dialogue): while this game has answered Ready and waits for the Commit
   (``Q == 2``), or a Prepare is being caught up, the press is counted as blocked like every other ineligible Done.  For ``Q == 2`` the hold lasts at most ``HOLD_MS`` from the first held
   press of that request, after which Done behaves as before (so a lost Commit can never trap the dialogue).

``C`` (``0x1551c00``, zero-filled writable ``.bsavdat``, never saved): +0 armed, +4 target counter, +8 request sequence, +12 arming time, +16 times armed, +20 held request, +24 hold time.
"""
from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_hotfix_layer as hotfix
from tools.campaign_session_lifecycle import offset

Q, R, D, WORLD, TICK = 0xd18000, 0xd18100, 0xa45000, 0x8bc564, 0x7fc14c
C = 0x1551c00
MAX_BEHIND, CATCHUP_MS, HOLD_MS = 64, 5000, 3000
SCOPE, GUEST_MESSAGE, LAYER17_REFUSE = 0x15f6000, 0x15f691c, 0x1645000
OPEN_SITE, OPEN_OLD, OPEN_NEXT = 0x15f46af, bytes.fromhex('8b81eb020000'), 0x15f46b5                # prepare_open: mov eax,[ecx+0x2eb]
GUEST_SITE, GUEST_OLD = 0x15f6a09, bytes.fromhex('0f85f1e50400')                                    # guest_prepare: jne layer 17's refusal
TICK_SITE, TICK_OLD, PAUSE, PRIOR = 0x15568e8, bytes.fromhex('833d5850a40001'), 0x1556912, 0x1556932     # cmp dword [D+88],1
DONE_SITE, DONE_OLD, DONE_NEXT, DONE_BLOCKED = 0x15569d1, bytes.fromhex('c705b450a40001000000'), 0x15569e3, 0x15569dd    # mov dword [D+180],1
CONTEXT = {
    OPEN_NEXT: bytes.fromhex('a31433d100c7050033d10001000000'),          # mov [W+20],eax ; mov dword [W],1
    0x15f69f7: bytes.fromhex('8b156480d1008b92eb0200003b150c81d100'),      # mov edx,[Q+100] ; mov edx,[edx+0x2eb] ; cmp edx,[R+12]
    0x15f6a0f: bytes.fromhex('a31880d100'),                                # mov [Q+24],eax (the accepted path)
    LAYER17_REFUSE: bytes.fromhex('a31880d100'),                           # layer 17 mismatch: mov [Q+24],eax
    GUEST_MESSAGE: bytes.fromhex('833d0081d100010f8496000000'),            # cmp dword [R],1 ; je guest_prepare
    SCOPE: bytes.fromhex('833d0020d00001'),                                # cmp dword [0xd02000],1
    TICK_SITE + 7: bytes.fromhex('7541eb1f'),                              # jne tick_prior ; jmp pause_return
    PAUSE: bytes.fromhex('ff055c50a400'),                                  # pause_return: inc dword [D+92]
    PRIOR: bytes.fromhex('619d'),                                          # tick_prior: popad ; popfd
    DONE_SITE + 10: bytes.fromhex('eb06ff056450a400619d31c0c20400'),       # jmp done_return ; blocked: inc [D+100] ; popad ; popfd ; xor eax,eax ; ret 4
}
# Literal constants (the launcher has no assembler).  The Guest site is ALREADY a verified span of layer 17 (``open_refuse.HOOK_SPANS``): the loaded-image check reads the expected bytes
# from the composed image, so the re-pointed jump is verified through that span.
HOOK_SPANS = ((OPEN_SITE, 6), (TICK_SITE, 7), (DONE_SITE, 10))


def verify(raw):
    for address, expected in ((OPEN_SITE, OPEN_OLD), (GUEST_SITE, GUEST_OLD), (TICK_SITE, TICK_OLD), (DONE_SITE, DONE_OLD), *CONTEXT.items()):
        at = offset(raw, address, len(expected))
        if raw[at:at + len(expected)] != expected:
            raise ValueError(f'Exact accepted Recruits agreement bytes required at {address:#x}')


def source():
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global open_sync,guest_behind,tick_catchup,done_arbitrate
# prepare_open, ECX = this World: both games leave the same generator word before the fingerprint and the native constructor.
open_sync:
 mov eax,[ecx+0x2eb]
 mov [ecx+0x729],eax
 jmp {OPEN_NEXT:#x}

# guest_prepare, the Prepare's counter differs.  EAX = [R+8] (request sequence), EDX = this World's counter.
guest_behind:
 mov ecx,[{R + 12:#x}]
 sub ecx,edx
 jbe refuse_now
 cmp ecx,{MAX_BEHIND}
 ja refuse_now
 cmp dword ptr [{D + 88:#x}],1
 jne refuse_now
 cmp dword ptr [{D + 176:#x}],19
 jne refuse_now
 mov [{C + 8:#x}],eax
 mov ecx,[{R + 12:#x}]
 mov [{C + 4:#x}],ecx
 call dword ptr [{TICK:#x}]
 mov [{C + 12:#x}],eax
 mov dword ptr [{C:#x}],1
 inc dword ptr [{C + 16:#x}]
 ret
refuse_now:
 jmp {LAYER17_REFUSE:#x}

# The Bunker dialogue's pause decision (inside its pushfd+pushad).
tick_catchup:
 cmp dword ptr [{D + 88:#x}],1
 jne not_paused
 cmp dword ptr [{C:#x}],1
 jne pause
 mov esi,[{D + 4:#x}]
 cmp esi,[{WORLD:#x}]
 jne drop
 cmp dword ptr [{R:#x}],1
 jne drop
 mov eax,[{R + 8:#x}]
 cmp eax,[{C + 8:#x}]
 jne drop
 mov eax,[esi+0x2eb]
 cmp eax,[{C + 4:#x}]
 ja drop
 je reached
 call dword ptr [{TICK:#x}]
 sub eax,[{C + 12:#x}]
 cmp eax,{CATCHUP_MS}
 jae expired
 jmp {PRIOR:#x}
reached:
 mov dword ptr [{C:#x}],0
 cld
 call {SCOPE:#x}
 test eax,eax
 jz pause
 cmp dword ptr [{Q + 116:#x}],2
 jne pause
 call {GUEST_MESSAGE:#x}
 jmp pause
expired:
 mov dword ptr [{C:#x}],0
 cld
 call {SCOPE:#x}
 test eax,eax
 jz pause
 cmp dword ptr [{Q + 116:#x}],2
 jne pause
 mov eax,[{R + 8:#x}]
 call {LAYER17_REFUSE:#x}
 jmp pause
drop:
 mov dword ptr [{C:#x}],0
pause:
 jmp {PAUSE:#x}
not_paused:
 mov dword ptr [{C:#x}],0
 jmp {PRIOR:#x}

# The initiator's Done, all of the dialogue's own conditions already passed (inside its pushfd+pushad).
done_arbitrate:
 cmp dword ptr [{C:#x}],1
 je hold
 cmp dword ptr [{Q:#x}],2
 jne grant
 call dword ptr [{TICK:#x}]
 mov edx,[{Q + 24:#x}]
 cmp edx,[{C + 20:#x}]
 je timed
 mov [{C + 20:#x}],edx
 mov [{C + 24:#x}],eax
 jmp hold
timed:
 sub eax,[{C + 24:#x}]
 cmp eax,{HOLD_MS}
 jb hold
grant:
 mov dword ptr [{D + 180:#x}],1
 jmp {DONE_NEXT:#x}
hold:
 jmp {DONE_BLOCKED:#x}
'''


def build(address):
    machine, labels = emitter.assemble(source(), address, 'open_sync')
    if len(machine) > hotfix.PAGE:
        raise ValueError('Bounded Recruits agreement page exceeded')
    return machine + bytes(hotfix.PAGE - len(machine)), labels


def plan(raw):
    verify(raw)
    at = offset(raw, C, 32)
    if any(raw[at:at + 32]):
        raise ValueError('Zero-filled scratch words required')
    machine, labels = build(hotfix.next_page_address(raw))

    def jump(site, label, size):
        return site, b'\xe9' + hotfix.rel32(site, labels[label]) + b'\x90' * (size - 5)
    return machine, [jump(OPEN_SITE, 'open_sync', 6),
                     (GUEST_SITE, b'\x0f\x85' + hotfix.rel32(GUEST_SITE + 1, labels['guest_behind'])),
                     jump(TICK_SITE, 'tick_catchup', 7), jump(DONE_SITE, 'done_arbitrate', 10)]


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)
