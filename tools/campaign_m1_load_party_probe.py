"""Alpha 4 layer: the Mission 1 saved-party search no longer demands 0x300 readable bytes from every World entity (review N3 cause).

Defect (native, Wine; layer 28 ``campaign_m1_load``, accepted since Alpha 3.2).  When a loaded first mission seats a controller, its
search for that player's saved soldier asked ``IsBadReadPtr`` for 0x300 bytes of **every** entity in the World before looking at its
type.  A small non-soldier entity lying just before unmapped memory fails that request, and the search answers "refused" although the
controller is already seated.  The stock spawn loop then seats the same client a second time and, the slot being taken, appends a
"generated player".  On the Guest that appended Player moved the exactly sized player vector under kept pointers (the null read at
``0x49f61b`` after a Join), and the refusal also skipped the layer's World-start fix-ups.  Traced natively: entity slot 570 on the
faulty Guest, refusal state 14, second seating of the Host's client, 40 Players.  Whether it happens depends on the heap layout.

Rule, only at that one request (``0x1652309``): an entity whose first four bytes are readable and are not the soldier type is accepted
as it is (the search then steps over it, as before); a soldier must still be readable for the whole 0x300 bytes, and an unreadable
entity still refuses.
"""
from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_hotfix_layer as hotfix
from tools.campaign_session_lifecycle import offset

SITE, READABLE = 0x1652309, 0x165288e        # call readable(EAX entity, EDX bytes) -> EAX; preserves ECX and EDX
ACTOR = 0x80c1d0
HOOK_SPANS = ((SITE, 5),)
CONTEXT = (
    (0x1652302, bytes.fromhex('89f0ba00030000')),              # mov eax,esi ; mov edx,0x300
    (0x165230e, bytes.fromhex('85c00f84b3000000813ed0c18000754b')),   # refuse on 0 ; step over anything that is not a soldier
    (READABLE, bytes.fromhex('51523d00000100')),
)


def verify(raw):
    for address, expected in CONTEXT:
        at = offset(raw, address, len(expected))
        if raw[at:at + len(expected)] != expected:
            raise ValueError(f'Exact Mission 1 saved-party search required at {address:#x}')
    if hotfix.jump_target(raw, SITE) != READABLE:
        raise ValueError('Exact preceding readability request required')       # also refuses a second application


def source():
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global probe

probe:
 push eax
 mov edx,4
 call {READABLE:#x}
 test eax,eax
 pop eax                            # leaves the flags
 jz unreadable
 cmp dword ptr [eax],{ACTOR:#x}
 mov edx,0x300                      # leaves the flags
 jne not_a_soldier
 jmp {READABLE:#x}
not_a_soldier:
 mov eax,1
 ret
unreadable:
 mov edx,0x300
 xor eax,eax
 ret
'''


def build(address):
    machine, labels = emitter.assemble(source(), address, 'probe')
    if len(machine) > hotfix.PAGE:
        raise ValueError('Bounded party probe page exceeded')
    return machine + bytes(hotfix.PAGE - len(machine)), labels


def plan(raw):
    verify(raw)
    machine, labels = build(hotfix.next_page_address(raw))
    return machine, [(SITE, b'\xe8' + hotfix.rel32(SITE, labels['probe']))]


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)
