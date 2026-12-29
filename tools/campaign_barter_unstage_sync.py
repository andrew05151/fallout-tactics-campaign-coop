"""Alpha 4 layer: an item can be taken back out of an offer box in shared barter, on both games.

Owner request after the Beta 5 playtest: "Ability to remove individual staged barter items before accepting."  The stock
move out of an offer box is ``0x457290(parent, side, actor, item, quantity)`` (the sibling of the staging move
``0x456f20`` with the same arguments and the same quantity prompt for a negative quantity).  Alpha 3.1 blocked its four
click callers during a shared barter (layer 1, ``campaign_barter_unstage_guard``) because it was never synchronised.

This layer carries it over the existing action protocol of the live Bunker barter page (``0x1558000``), using the reserved
opcode 2:

* entry (``0x457290``): a click caller that the staging move would accept (current shared barter, not applying, the
  initiating player, the previous action settled on both) runs the stock routine; everything else still goes to the layer-1
  guard, which blocks clicks during a shared barter and passes every other caller;
* quantity point (``0x4572e5``, after the stock quantity prompt): for such a click the move is not made locally; the action
  (opcode 2, side, actor, item, quantity, pre-state hash) is sent and the function leaves by its epilogue;
* receive: opcode 2 is no longer refused, is validated like a staging action (side, one of the two barter actors, positive
  quantity, the item present in that actor's inventories with at least that quantity, equal pre-state hash) and is applied
  on both games by the stock routine, followed by the existing cart cleanup, post-state hash and acknowledgment.

No price, item or ownership rule changes; Offer, Done, Gamble and the wire format are unchanged.
"""
import struct

from tools import campaign_barter_unstage_guard as guard
from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_hotfix_layer as hotfix
from tools.campaign_session_lifecycle import offset

SITE, QUANTITY = 0x457290, 0x4572e5
STOCK_MOVE_OUT, CONTINUE = SITE, SITE + 6
QUANTITY_CONTINUE, QUANTITY_ZERO, EPILOGUE = 0x4572eb, 0x45749e, 0x45752a
STAGE_MOVE = 0x456f20
S = 0xa45000                                       # shared story/barter page; transaction state at S+0x300
T = S + 0x300
ACTORS = (S + 12, S + 16)                          # the two barter actors of the current admission
WINDOW = S + 0x26c                                 # B+20: the barter window object
ACTIVE_SCOPE, SCOPE, READY, SEND = 0x1557530, 0x1558000, 0x155880a, 0x155887f
OPCODE_CHECK = 0x1558c83                           # cmp eax,2 ; je refuse
FIELD_CHECKS = (0x1558cf9, 0x1558d93, 0x1558dbd)   # cmp dword [T+164],1 ; jne <not a staging move>
APPLY_CALL = 0x1558de9                             # call 0x456f20 with the five received arguments
UNSTAGE = 2
OLD_CHECK = {OPCODE_CHECK: bytes.fromhex('83f8020f841e030000'),
             FIELD_CHECKS[0]: bytes.fromhex('833da453a400017535'),
             FIELD_CHECKS[1]: bytes.fromhex('833da453a40001750d'),
             FIELD_CHECKS[2]: bytes.fromhex('833da453a40001752d')}
QUANTITY_OLD = bytes.fromhex('0f84b3010000')      # je 0x45749e
HOOK_SPANS = ((SITE, 5), (QUANTITY, 6), (OPCODE_CHECK, 9), *((site, 9) for site in FIELD_CHECKS), (APPLY_CALL, 5))


def verify(raw):
    guard_entry = hotfix.jump_target(raw, SITE)
    for address, expected in ((QUANTITY, QUANTITY_OLD), *OLD_CHECK.items()):
        at = offset(raw, address, len(expected))
        if raw[at:at + len(expected)] != expected:
            raise ValueError(f'Exact live barter bytes required at {address:#x}')
    if hotfix.jump_target(raw, APPLY_CALL) != STAGE_MOVE:
        raise ValueError('Exact staging apply call required')
    return guard_entry


def source(guard_entry):
    def clicks(slot, no):
        return (f' mov eax,[esp+{slot:#x}]\n'
                + ''.join(f' cmp eax,{value:#x}\n je 1f\n' for value in guard.CLICK_RETURNS) + f' jmp {no}\n1:\n')
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global entry,quantity,apply
# At 0x457290: [esp+36] after pushfd/pushad is the caller's return address.
entry:
 pushfd
 pushad
 cld
{clicks(36, 'entry_prior')} call {ACTIVE_SCOPE:#x}
 test eax,eax
 jz entry_prior
 cmp dword ptr [{T:#x}],1
 je entry_prior
 cmp dword ptr [{S + 188:#x}],1
 je entry_prior
 call {SCOPE:#x}
 test eax,eax
 jz entry_prior
 cmp dword ptr [{S + 172:#x}],1
 jne entry_prior
 call {READY:#x}
 test eax,eax
 jz entry_prior
 popad
 popfd
 .byte 0x64,0xa1,0x00,0x00,0x00,0x00
 jmp {CONTINUE:#x}
entry_prior:
 popad
 popfd
 jmp {guard_entry:#x}

# At 0x4572e5, flags of "cmp edi,ebx" (EDI = resolved quantity).  Frame after pushfd/pushad: return +0x84,
# parent +0x88, side +0x8c, actor +0x90, item +0x94.
quantity:
 pushfd
 pushad
 cld
{clicks(0x84, 'quantity_stock')} call {ACTIVE_SCOPE:#x}
 test eax,eax
 jz quantity_stock
 cmp dword ptr [{T:#x}],1
 je quantity_stock
 cmp dword ptr [{S + 188:#x}],1
 je quantity_stock
 call {SCOPE:#x}
 test eax,eax
 jz quantity_leave
 cmp dword ptr [{S + 172:#x}],1
 jne quantity_leave
 call {READY:#x}
 test eax,eax
 jz quantity_leave
 mov eax,[esp]
 test eax,eax
 jle quantity_leave
 mov [{T + 124:#x}],eax
 mov edx,[{WINDOW:#x}]
 mov eax,[esp+0x88]
 cmp eax,[edx+0xb7]
 jne quantity_leave
 movzx eax,byte ptr [esp+0x8c]
 cmp eax,1
 ja quantity_leave
 mov [{T + 112:#x}],eax
 mov eax,[esp+0x90]
 cmp eax,[{ACTORS[0]:#x}]
 je quantity_actor
 cmp eax,[{ACTORS[1]:#x}]
 jne quantity_leave
quantity_actor:
 mov [{T + 116:#x}],eax
 mov eax,[esp+0x94]
 mov [{T + 120:#x}],eax
 mov dword ptr [{T + 100:#x}],{UNSTAGE}
 inc dword ptr [{T + 48:#x}]
 call {SEND:#x}
quantity_leave:
 popad
 popfd
 jmp {EPILOGUE:#x}
quantity_stock:
 popad
 popfd
 je {QUANTITY_ZERO:#x}
 jmp {QUANTITY_CONTINUE:#x}

# The receive page's apply call: both moves take (parent, side, actor, item, quantity).
apply:
 cmp dword ptr [{T + 164:#x}],{UNSTAGE}
 je {STOCK_MOVE_OUT:#x}
 jmp {STAGE_MOVE:#x}
'''


def build(address, guard_entry):
    machine, labels = emitter.assemble(source(guard_entry), address, 'entry')
    if len(machine) > hotfix.PAGE:
        raise ValueError('Bounded page exceeded')
    return machine + bytes(hotfix.PAGE - len(machine)), labels


def accepting(old):
    """``cmp [opcode],1 ; jne`` becomes ``cmp [opcode],2 ; ja``: opcodes 1 and 2 are the two moves, 3 the Offer."""
    new = bytearray(old)
    new[6], new[7] = UNSTAGE, 0x77
    return bytes(new)


def plan(raw):
    guard_entry = verify(raw)
    machine, labels = build(hotfix.next_page_address(raw), guard_entry)
    patches = [(SITE, b'\xe9' + hotfix.rel32(SITE, labels['entry'])),
               (QUANTITY, b'\xe9' + hotfix.rel32(QUANTITY, labels['quantity']) + b'\x90'),
               (OPCODE_CHECK, b'\x90' * 9),
               *((site, accepting(OLD_CHECK[site])) for site in FIELD_CHECKS),
               (APPLY_CALL, b'\xe8' + hotfix.rel32(APPLY_CALL, labels['apply']))]
    return machine, patches


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)
