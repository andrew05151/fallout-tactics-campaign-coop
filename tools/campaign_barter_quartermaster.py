"""Alpha 4 layer 56: the shared barter asks the original barter predicate of a Quartermaster.

Defect (native, 2026-11-29): Bunker Beta's Quartermaster (Caligari) opened the shared dialogue with an enabled Barter
button, and the button did nothing.  The shared barter's click gate (``0x15571ae``, original page) requires BOTH ``Is
QuarterMaster`` (``+0x1055``) and ``Can Barter`` (``+0x1056``) of a controller 3 merchant.  Alpha's Octavius carries both
flags; Beta's Caligari carries only ``Is QuarterMaster``.  The original game's predicate ``0x57e2a0`` (vtable slot
``+0x3f8``: Dialogue's Barter button, the enable hook and the receive check ``0x1557507``) accepts either flag, so the
click gate was the only place that disagreed.

Rule: after the unchanged ``Is QuarterMaster`` test, the ``Can Barter`` compare (``0x15571c9``) is replaced by the same
original predicate call that layers 22 and 47 use for the other merchants (which also refuses an actor the original
refuses).  Controller 3 without ``Is QuarterMaster`` is still refused; every other controller does not pass this site.
"""
from tools import campaign_celsius_barter as celsius
from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_hotfix_layer as hotfix
from tools.campaign_session_lifecycle import offset

SITE = 0x15571c9                                  # cmp byte [esi+0x1056],1 ; jne reject
SITE_SIZE = 9
ACCEPT, REJECT = celsius.A_ACCEPT, celsius.A_REJECT
PREDICATE_SLOT = celsius.PREDICATE_SLOT
# Literal constant (the launcher has no assembler); verified against the layer in the tests.
HOOK_SPANS = ((SITE, SITE_SIZE),)
CONTEXT = (
    (0x15571c0, bytes.fromhex('80be5510000001' '7545')),          # cmp byte [esi+0x1055],1 ; jne reject
    (SITE, bytes.fromhex('80be5610000001' '753c')),               # the replaced compare
    (ACCEPT, bytes.fromhex('833d0052a40000')),                    # accept: cmp [0xa45200],0
    (REJECT, bytes.fromhex('619dc20400')),                        # reject: popad ; popfd ; ret 4
)


def verify(raw):
    for address, expected in CONTEXT:
        at = offset(raw, address, len(expected))
        if raw[at:at + len(expected)] != expected:
            raise ValueError(f'Exact shared-barter Quartermaster gate required at {address:#x}')    # refuses a second application


def source():
    # ESI = the merchant actor.  EAX/ECX/EDX are dead (reloaded after the accept target) inside the pushfd/pushad frame.
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global gate
gate:
 mov ecx,esi
 mov eax,[esi]
 call dword ptr [eax+{PREDICATE_SLOT:#x}]
 test al,al
 jz {REJECT:#x}
 jmp {ACCEPT:#x}
'''


def build(address):
    machine, labels = emitter.assemble(source(), address, 'gate')
    if len(machine) > hotfix.PAGE:
        raise ValueError('Bounded Quartermaster barter page exceeded')
    return machine + bytes(hotfix.PAGE - len(machine)), labels['gate']


def plan(raw):
    verify(raw)
    machine, entry = build(hotfix.next_page_address(raw))
    return machine, [(SITE, b'\xe9' + hotfix.rel32(SITE, entry) + b'\x90' * (SITE_SIZE - 5))]


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)
