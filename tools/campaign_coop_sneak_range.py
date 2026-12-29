"""V1.3: in co-op a sneaking unit is found out at Solo Play's range.

Two routines compare an observer's range with the distance to a sneaking unit: the sneak order (``0x544770``, compare ``0x545459``) and the
check repeated every 5000 ms while a unit sneaks (``Sneak::0x5a2120``, compare ``0x5a2aa5``).  In a multiplayer World (``World+0x7c9``) both
double the finished range.  Measured natively on 2026-12-28 (Kansas City, same soldier, spots and observers): 21.82 in Solo Play and 43.64 in
co-op, standing 39.61 away the soldier stays hidden in Solo Play and is found in co-op; the ratio was 2.000 in all four comparable pairs.
Ordinary sight (``0x4ff340``) has no such rule: its limit is 100 in both, and this layer does not touch it.

Both questions to the flag now answer no in co-op.  Neither routine asks who sneaks or who watches, so the rule changes for soldiers, enemies
and neutral persons alike, which is Solo Play's rule too.  The range follows from the units and the World alone, so both games compute the
same.  Single player and ordinary multiplayer keep their rules.
"""
from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_hotfix_layer as hotfix
from tools.campaign_session_lifecycle import offset

COOP, MULTIPLAYER = 0x948000, 0x7c9
ORDER, ORDER_OLD = 0x54544f, bytes.fromhex('389ac9070000')     # cmp [edx+0x7c9],bl  (EDX = World, EBX = 0)
ORDER_RESUME = 0x545455                                        # je: not doubled
CHECK, CHECK_OLD = 0x5a2832, bytes.fromhex('8a81c9070000')     # mov al,[ecx+0x7c9]  (ECX = World)
CHECK_RESUME = 0x5a2838                                        # test al,al ; ... ; je: not doubled
HOOK_SPANS = ((ORDER, len(ORDER_OLD)), (CHECK, len(CHECK_OLD)))
CONTEXT_BYTES = {
    0x545445: bytes.fromhex('8b1564c58b00d9442418'),           # mov edx,[World] ; fld the range
    ORDER_RESUME: bytes.fromhex('7402dcc0d85c243c'),           # je +2 ; fadd st(0),st ; fcomp the distance
    0x5a282c: bytes.fromhex('dc05c0c08000'),
    CHECK_RESUME: bytes.fromhex('84c0dc0db8c08000d84c242cd84c241cd84c244cd84c243cd84c2434d95c2428'),
    0x5a2858: bytes.fromhex('740ad9442428dcc0d95c2428'),       # je +10 ; the range doubled
}


def verify(raw):
    for address, expected in ((ORDER, ORDER_OLD), (CHECK, CHECK_OLD), *CONTEXT_BYTES.items()):
        at = offset(raw, address, len(expected))
        if raw[at:at + len(expected)] != expected:
            raise ValueError(f'Exact sneak range bytes required at {address:#x}')   # also refuses a second application


def source():
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global order
.global check

order:
 cmp dword ptr [{COOP:#x}],1
 je order_resume
 cmp byte ptr [edx+{MULTIPLAYER:#x}],bl
order_resume:
 jmp {ORDER_RESUME:#x}

check:
 mov al,byte ptr [ecx+{MULTIPLAYER:#x}]
 cmp dword ptr [{COOP:#x}],1
 jne check_resume
 xor al,al
check_resume:
 jmp {CHECK_RESUME:#x}
'''


def build(address):
    machine, labels = emitter.assemble(source(), address, 'order')
    if len(machine) > hotfix.PAGE:
        raise ValueError('Bounded sneak range page exceeded')
    return machine + bytes(hotfix.PAGE - len(machine)), labels


def plan(raw):
    verify(raw)
    machine, labels = build(hotfix.next_page_address(raw))
    return machine, [(site, (b'\xe9' + hotfix.rel32(site, labels[name])).ljust(len(old), b'\x90'))
                     for site, name, old in ((ORDER, 'order', ORDER_OLD), (CHECK, 'check', CHECK_OLD))]


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)
