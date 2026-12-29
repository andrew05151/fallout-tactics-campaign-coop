"""Alpha 4 layer (Sol review, phase 1 finding 2): taking an item back requires it in the offer box.

The receive path of the take-back action (opcode 2) reused the staging membership test, which sets its bit for the item in
either the actor's carried inventory or the offer inventory.  Staging wants the carried one; taking back must find the
item, with the requested quantity, in the offer inventory.

Two sites in the live Bunker barter page: the receive path's pre-state hash call (``0x1558d7c``) marks ``W`` for an
opcode 2 action only, and the actor hash's step between the carried and the offer walk (``0x1558412``) then discards the
carried membership of the requested actor, so only the offer walk can set it.  Staging, the Offer, the post-state hash
and the sender are unchanged.
"""
import struct

from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_hotfix_layer as hotfix
from tools.campaign_session_lifecycle import offset

CALL, HASH = 0x1558d7c, 0x1558314
MARK, MARK_OLD, MARK_NEXT = 0x1558412, bytes.fromhex('c7052454a40004000000'), 0x155841c
OPCODE, ACTOR, REQUESTED, MEMBER = 0xa453a4, 0xa45338, 0xa4533c, 0xa45334
W = 0x1551d94                                     # 1 only while an opcode-2 pre-state hash runs
UNSTAGE = 2
HOOK_SPANS = ((CALL, 5), (MARK, len(MARK_OLD)))


def verify(raw):
    if hotfix.jump_target(raw, CALL) != HASH:
        raise ValueError('Exact barter receive hash call required')
    at = offset(raw, MARK, len(MARK_OLD))
    if raw[at:at + len(MARK_OLD)] != MARK_OLD:
        raise ValueError('Exact barter actor hash step required')
    at = offset(raw, W, 4)
    if raw[at:at + 4] != bytes(4):
        raise ValueError('Unused barter mark word required')


def source():
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global received,carried_done
# MOV leaves the flags: the hash's carry reaches the caller.
received:
 cmp dword ptr [{OPCODE:#x}],{UNSTAGE}
 jne plain
 mov dword ptr [{W:#x}],1
 call {HASH:#x}
 mov dword ptr [{W:#x}],0
 ret
plain:
 jmp {HASH:#x}
carried_done:
 pushfd
 cmp dword ptr [{W:#x}],1
 jne keep
 push eax
 mov eax,[{ACTOR:#x}]
 cmp eax,[{REQUESTED:#x}]
 pop eax
 jne keep
 mov dword ptr [{MEMBER:#x}],0
keep:
 popfd
 .byte {",".join(str(b) for b in MARK_OLD)}
 jmp {MARK_NEXT:#x}
'''


def build(address):
    machine, labels = emitter.assemble(source(), address, 'received')
    if len(machine) > hotfix.PAGE:
        raise ValueError('Bounded page exceeded')
    return machine + bytes(hotfix.PAGE - len(machine)), labels


def plan(raw):
    verify(raw)
    machine, labels = build(hotfix.next_page_address(raw))
    return machine, [(CALL, b'\xe8' + hotfix.rel32(CALL, labels['received'])),
                     (MARK, b'\xe9' + hotfix.rel32(MARK, labels['carried_done']) + b'\x90' * (len(MARK_OLD) - 5))]


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)
