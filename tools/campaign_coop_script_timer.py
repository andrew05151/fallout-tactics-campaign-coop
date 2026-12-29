"""Alpha 04 Track A: show the mission script's countdown in co-op, as single player does.

A script's ``Show Timer`` puts the timer in the World's shown list, and ``0x47a2e0`` draws it top-centre (``M:SS``).  The draw returns at
once when the World's multiplayer byte (``World+0x7c9``) is set, so the 60 s generator countdown of Quincy never appeared in co-op although
the timer itself ran and the bombs exploded (human playtest of Hotfix 3; stock single player verified natively).

Only that test changes, and only while a script timer is listed: when co-op is active (``0x948000`` = 1) and the shown list holds a timer,
the byte reads as clear for this draw.  Otherwise the multiplayer branch runs as before, which keeps its Observer label and match time
limit.  Single player is untouched (the byte is already clear) and competitive multiplayer is unchanged.  The routine only reads World
state: nothing replicated or saved changes.  EBX (already pushed, rewritten by both continuations) and EDX are scratch.
"""
from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_hotfix_layer as hotfix
from tools.campaign_session_lifecycle import offset

SITE = 0x47a302                                  # mov cl,[eax+0x7c9]   (eax = the World, [0x8bc564])
OLD = bytes.fromhex('8a88c9070000')
RESUME = SITE + len(OLD)                         # test cl,cl ; jne hidden
COOP = 0x948000
MULTIPLAYER = 0x7c9
SHOWN, SHOWN_END = 0x376, 0x37a                 # vector of shown timers: begin, end; empty slots are 0
CONTEXT = {
    0x47a2ee: bytes.fromhex('a164c58b00'),                       # mov eax,[World]
    RESUME: bytes.fromhex('84c9' '0f8502010000'),                 # test cl,cl ; jne 0x47a412
    0x47a310: bytes.fromhex('8b9076030000'),                      # mov edx,[eax+0x376]   (the shown timers)
}


def verify(raw):
    for address, expected in ((SITE, OLD), *CONTEXT.items()):
        at = offset(raw, address, len(expected))
        if raw[at:at + len(expected)] != expected:
            raise ValueError(f'Exact script timer draw bytes required at {address:#x}')


def source():
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global timer_gate
timer_gate:
 mov cl,[eax+{MULTIPLAYER:#x}]
 test cl,cl
 jz back
 cmp dword ptr [{COOP:#x}],1
 jne back
 mov edx,[eax+{SHOWN:#x}]
 test edx,edx
 jz back
 mov ebx,[eax+{SHOWN_END:#x}]
scan:
 cmp edx,ebx
 jae back
 cmp dword ptr [edx],0
 jne listed
 add edx,4
 jmp scan
listed:
 xor cl,cl
back:
 jmp {RESUME:#x}
'''


def build(address):
    machine, labels = emitter.assemble(source(), address, 'timer_gate')
    if len(machine) > hotfix.PAGE:
        raise ValueError('Bounded script timer page exceeded')
    return machine + bytes(hotfix.PAGE - len(machine)), labels


def plan(raw):
    verify(raw)
    machine, labels = build(hotfix.next_page_address(raw))
    return machine, [(SITE, b'\xe9' + hotfix.rel32(SITE, labels['timer_gate']) + b'\x90')]


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)


# Literal constant (the launcher has no assembler); verified against the layer in the tests.
HOOK_SPANS = ((SITE, len(OLD)),)
