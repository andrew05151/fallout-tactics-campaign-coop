"""Alpha 3.1 hotfix: the Recruits stillness gate only requires the soldier being changed to be idle.

Post-M3 playtest (triage 13.6, Opus 5.5 static analysis verified against the Host log): the recorded refusals are reserve HIRE
(native recruit routine ``0x4d6da0``, backend ``reserve_prepare`` phase 2); Assign of an active soldier reaches the same shared gate
through its own backend (``campaign_assignment_action``).  The gate refused because ``quiet_components`` (live copy at ``0x15e428b``, callers ``0x15e418a``/``0x15e44d3`` Assign
prepare/apply and ``0x15f0315``/``0x15f049e`` Hire prepare/apply) requires EVERY squad soldier to be idle with an empty order list, and a
non-initiating soldier that was still walking when the shared conversation paused the World can never become idle in the frozen
World.  The native ChangePlayer body (0x6859e0..0x685afd, Hire/Assign) never reads or writes another soldier's orders or animation
(Opus), so only the soldier being changed has to be quiet.

This layer makes the idle (``0x541ad0``), order-state (``[+0x1066]``) and empty-queue checks of the per-soldier loop apply only to
the Assign target ``[A+24]`` (the pointer ``canonical`` stores; ``A = 0xd16000``): at the ``mov ecx,esi; call 0x541ad0`` (7 bytes at
``0x15e429d``) a stub compares ESI with ``[A+24]`` and, for any other soldier, jumps to the loop's ``quiet_actor_next``.  Hire stores
the reserve actor (never a view soldier) in ``[A+24]`` later, so a second hook at Hire's ``mov dword ptr [A+12],1`` (10 bytes at
``0x15f02ba``) clears ``[A+24]`` first, making every view soldier a non-target for Hire.  The CombatFX scan, the world entity checks
and everything else of ``quiet_components`` are unchanged.  A position divergence between the clients is still refused: a changed
position word changes the peer fingerprint hash (a mismatch refuses the prepare) and both apply paths compare the three position
words exactly with the local snapshot.
"""
from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_hotfix_layer as hotfix
from tools.campaign_session_lifecycle import offset

A = 0xd16000
TARGET = A + 24
KIND = A + 12
GATE_SITE = 0x15e429d                    # mov ecx,esi ; call 0x541ad0
GATE_OLD = bytes.fromhex('89f1e82cd8f5fe')
AFTER_CALL = 0x15e42a4                   # test al,al
SKIP = 0x15e42e8                         # quiet_actor_next
HIRE_SITE = 0x15f02ba                    # mov dword ptr [A+12],1
HIRE_OLD = bytes.fromhex('c7050c60d10001000000')
HIRE_BACK = HIRE_SITE + 10
CONTEXT = {
    0x15e428b: bytes.fromhex('31db8b349da020d100'),              # quiet_components entry: xor ebx,ebx; mov esi,[V+160+ebx*4]
    0x15e4294: bytes.fromhex('83be8102000000') + b'\x7e\x4b',    # cmp [esi+0x281],0 ; jle quiet_actor_next
    0x15e42e8: bytes.fromhex('433b1d1c60d100'),                  # inc ebx ; cmp ebx,[A+28]
    0x15e437e: bytes.fromhex('b801000000c3'),                    # mov eax,1 ; ret
    0x15e40e7: bytes.fromhex('31c0c3'),                          # bad: xor eax,eax ; ret
}


def verify(raw):
    for address, expected in ((GATE_SITE, GATE_OLD), (HIRE_SITE, HIRE_OLD), *CONTEXT.items()):
        at = offset(raw, address, len(expected))
        if raw[at:at + len(expected)] != expected:
            raise ValueError(f'Exact live Recruits stillness gate bytes required at {address:#x}')


def source():
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global gate,hire
gate:
 cmp esi,[{TARGET:#x}]
 jne skip
 mov ecx,esi
 call 0x541ad0
 jmp {AFTER_CALL:#x}
skip:
 jmp {SKIP:#x}
hire:
 mov dword ptr [{KIND:#x}],1
 mov dword ptr [{TARGET:#x}],0
 jmp {HIRE_BACK:#x}
'''


def build(address):
    machine, labels = emitter.assemble(source(), address, 'gate')
    if len(machine) > hotfix.PAGE:
        raise ValueError('Bounded Recruits stillness page exceeded')
    return machine + bytes(hotfix.PAGE - len(machine)), labels


def plan(raw):
    verify(raw)
    machine, labels = build(hotfix.next_page_address(raw))
    return machine, [(GATE_SITE, b'\xe9' + hotfix.rel32(GATE_SITE, labels['gate']) + b'\x90\x90'),
                     (HIRE_SITE, b'\xe9' + hotfix.rel32(HIRE_SITE, labels['hire']) + b'\x90' * 5)]


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)
