"""Alpha 04 Hotfix 4: a joining game asks for the Host's room every second, not every five seconds.

The game lists rooms with ``IDirectPlay4::EnumSessions`` in asynchronous mode and passes 0 as the timeout, which leaves
the interval at DirectPlay's default.  Measured on the Wine pair: one request every 5.0 s.  After every co-op
transition the Host opens a new room and the Guest cannot see it before its next request, so both players sat on the
loading screen for up to 5 s with nothing happening (1.6-4.2 s, 3.4 s on average, over 14 transitions;
``poc/alpha4/ALPHA4_HOTFIX4_REPORT.md``).

The only change is that argument: 1000 ms.  The request is one small datagram, so the extra traffic is negligible.
Joining, the password, the room list contents and every transition timeout are unchanged.
"""
from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_hotfix_layer as hotfix
from tools.campaign_session_lifecycle import offset

INTERVAL = 1000                                   # milliseconds between room requests
# The argument setup of the one asynchronous EnumSessions call, up to and including the call itself.
BLOCK_AT = 0x759acf
BLOCK = bytes.fromhex('6a50f3ab8d43285368709c7500c7442428500000008b086a00894c24448b4804894c24488b4808894c244c'
                      '8b400c894424508b0a8d44242c5052ff5134')
SITE = 0x759ae4
OLD = bytes.fromhex('8b086a00894c2444')           # mov ecx,[eax]; push 0 (the timeout); mov [esp+0x44],ecx
RESUME = SITE + len(OLD)


def verify(raw):
    at = offset(raw, BLOCK_AT, len(BLOCK))
    if raw[at:at + len(BLOCK)] != BLOCK:
        raise ValueError(f'Exact room enumeration call required at {BLOCK_AT:#x}')


def source():
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global enumerate_rooms
# The three replaced instructions with the timeout argument changed.  No flags change.
enumerate_rooms:
 mov ecx,dword ptr [eax]
 push {INTERVAL}
 mov dword ptr [esp+0x44],ecx
 jmp {RESUME:#x}
'''


def build(address):
    machine, labels = emitter.assemble(source(), address, 'enumerate_rooms')
    if len(machine) > hotfix.PAGE:
        raise ValueError('Bounded join interval page exceeded')
    return machine + bytes(hotfix.PAGE - len(machine)), labels


def plan(raw):
    verify(raw)
    address = hotfix.next_page_address(raw)
    machine, labels = build(address)
    jump = b'\xe9' + hotfix.rel32(SITE, labels['enumerate_rooms'])
    return machine, [(SITE, jump + b'\x90' * (len(OLD) - len(jump)))]


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)


# Literal constants (the launcher has no assembler); verified against the layer in the tests.
HOOK_SPANS = ((SITE, len(OLD)),)
