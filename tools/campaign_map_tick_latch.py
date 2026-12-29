"""Alpha 4 layer: the Guest world map follows the Host even when both games left the mission World on different ticks.

The map-update packet carries the Host's World tick, and ``validate`` required it to equal the receiver's own.  The two
games can leave a mission on different ticks (1 to 57 observed on 2026-11-30, with mission popups closed at different
moments and also with none after the debrief); the Guest then rejected every update of that map visit (803 rejected,
none applied; writing the Host's tick into the Guest made it apply them at once).

The receiver now accepts the Host tick of the first update of a map visit (applied sequence ``W+52`` still zero) and
requires that same tick afterwards.  Its own binding of World, context and sequence is unchanged, as is the Host's check
of its own packet.

One site: the tick comparison of ``validate``, ``0x15b04b6``.
"""
from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_hotfix_layer as hotfix
from tools.campaign_session_lifecycle import offset

W = 0x15b2000
TICK, APPLIED = W + 36, W + 52
LATCH = 0x1551d98
SITE = 0x15b04b6
OLD = bytes.fromhex('8b460c' '3b0524205b01' '0f85f1fdffff')
BAD, NEXT = 0x15b02b6, 0x15b04c5
HOOK_SPANS = ((SITE, len(OLD)),)


def verify(raw):
    at = offset(raw, SITE, len(OLD))
    if raw[at:at + len(OLD)] != OLD:
        raise ValueError('Exact map update tick comparison required')
    at = offset(raw, LATCH, 4)
    if raw[at:at + 4] != bytes(4):
        raise ValueError('Unused map tick latch word required')


def source():
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global tick
# ESI = a readable payload.  EAX is reloaded by the next check.
tick:
 mov eax,[esi+12]
 cmp eax,[{TICK:#x}]
 je same
 cmp dword ptr [{APPLIED:#x}],0
 jne later
 mov [{LATCH:#x}],eax
 jmp {NEXT:#x}
later:
 cmp eax,[{LATCH:#x}]
 jne refuse
same:
 jmp {NEXT:#x}
refuse:
 jmp {BAD:#x}
'''


def build(address):
    machine, labels = emitter.assemble(source(), address, 'tick')
    if len(machine) > hotfix.PAGE:
        raise ValueError('Bounded page exceeded')
    return machine + bytes(hotfix.PAGE - len(machine)), labels


def plan(raw):
    verify(raw)
    machine, labels = build(hotfix.next_page_address(raw))
    return machine, [(SITE, b'\xe9' + hotfix.rel32(SITE, labels['tick']) + b'\x90' * (len(OLD) - 5))]


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)
