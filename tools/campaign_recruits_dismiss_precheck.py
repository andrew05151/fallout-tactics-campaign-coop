"""Alpha 04 Hotfix 4: a dismissal that would be refused no longer changes the soldier's owner first.

The Host dismisses a living Guest-owned soldier in two agreed steps (``campaign_recruits_workflow``): ChangePlayer to the
Host, then the stock dismissal.  The dismissal backend refuses a soldier seated in a vehicle (``Actor+0x195``, "vehicles
remain the established deferred scope"), but only in the second step.  The chain was then cancelled with the first step
already applied: the soldier stayed in the squad, silently moved from the Guest to the Host.  Reproduced on the Wine pair
with build16 (Bunker Beta, two soldiers seated in the Hummer): the Guest soldier changed 38 -> 1 and was not dismissed
(``poc/alpha4/ALPHA4_HOTFIX4_REPORT.md``).  Owner rule: existing ownership never changes silently.

Before the first step the vehicle seat is now checked.  A seated Guest soldier is refused exactly like a seated Host
soldier: nothing is requested, nothing changes.  The other refusals of the backend (the first roster slot, a squad of one)
are already made before this point.  A dead soldier takes the direct path and never had a first step.
"""
from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_hotfix_layer as hotfix
from tools.campaign_session_lifecycle import offset

CONTINUATION_TARGET = 0xd13364                    # workflow W+100
SITE = 0x15f4208                                  # mov [W+100],eax : first instruction of the two-step path
OLD = bytes.fromhex('a36433d100')
BACK = SITE + 5
REFUSE = 0x15f41ad                                # popa ; popf ; ret 4 : the request's own refusal exit
VEHICLE = 0x195                                   # Actor: registry slot of the vehicle the soldier sits in, 0 on foot
CONTEXT = {
    # cmp [V+192+edi*4],38 ; jne begin ; mov esi,[V+160+edi*4] ; cmp [esi+0x281],0 ; jle begin
    0x15f41ee: bytes.fromhex('833cbdc020d10026' '7524' '8b34bda020d100' '83be8102000000' '7e14'),
    BACK: bytes.fromhex('c7056033d10001000000'),   # mov [W+96],1
    REFUSE: bytes.fromhex('619dc20400'),
}


def verify(raw):
    for address, expected in ((SITE, OLD), *CONTEXT.items()):
        at = offset(raw, address, len(expected))
        if raw[at:at + len(expected)] != expected:
            raise ValueError(f'Exact Recruits dismissal request bytes required at {address:#x}')


def source():
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global precheck
# EAX = soldier ID, EDI = roster index, ESI = Actor (living, Guest-owned); inside the request's pushfd/pushad frame.
precheck:
 cmp word ptr [esi+{VEHICLE:#x}],0
 jne refuse
 mov dword ptr [{CONTINUATION_TARGET:#x}],eax
 jmp {BACK:#x}
refuse:
 jmp {REFUSE:#x}
'''


def build(address):
    machine, labels = emitter.assemble(source(), address, 'precheck')
    if len(machine) > hotfix.PAGE:
        raise ValueError('Bounded dismissal precheck page exceeded')
    return machine + bytes(hotfix.PAGE - len(machine)), labels


def plan(raw):
    verify(raw)
    address = hotfix.next_page_address(raw)
    machine, labels = build(address)
    return machine, [(SITE, b'\xe9' + hotfix.rel32(SITE, labels['precheck']))]


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)


# Literal constants (the launcher has no assembler); verified against the layer in the tests.
HOOK_SPANS = ((SITE, 5),)
