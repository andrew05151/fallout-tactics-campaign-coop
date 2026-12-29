"""V1.3 ``campaign_gamble_play``: GAMBLE is an action of the shared trade session, applied on both games by the original's own routine.

The session (``campaign_gamble_session``) is the shared trade session with the windows built for gambling.  This layer adds its one new action to
the live action page (``0x1558000``):

* **Press** (``0x1558ace``, the GAMBLE button's route, so far swallowed inside a session): in a gambling session it is a request like OFFER,
  with opcode 5, and takes the same checks, sequence number and state hash.
* **Receiver** (``0x1558c71``): opcode 5 only in a gambling session, opcode 3 (Offer) only outside one; a stage or take-back action must carry the
  session's gamble flag (1 gambling, 0 trading), so ``0x457540``, the merchant's own adjustment of the boxes, never runs on stakes
  (``0x1558d02``).
* **Apply** (``0x1558df3``): ``0x455e70``, the original's play: the limits, the chance, the roll from the gambler's own random counter, the goods
  and the gambler's mood.  Cart cleanup, state hash and acknowledgement are those of an Offer.
* **Hash** (``0x1558388``): in a gambling session it also covers, for the soldier and the person of the trade record, everything else the play
  reads and writes: the random counter ``+0x185`` and the id it advances by, the mood ``+0x1a8``, Charisma, Luck and Gambling.  A difference
  between the games is so found before anything moves.
* **Message box** (``0x6604e4``).  A refusal is a message box (``0x6602b0``), and the original shows it with a nested message loop
  (``0x726fb0(gui, box, 1)``) that returns only after OK.  Inside an applied action that loop holds back the action's acknowledgement on both
  games, and the sender's own 20 second limit on an unanswered action ends its game (seen natively: build v13g1).  While a gambling session
  applies an action the box is shown the same way without that loop (``0x726fb0(gui, box, 0)``, as ``0x6c61d0`` does): it still takes this
  player's input until OK, the action completes, and each player closes their own box.  A later refusal replaces a box still open, and the
  session's end closes it (``close_box``), so none is left behind when the initiator's Done ends the session for both.
"""
from tools import campaign_field_barter as field
from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_gamble_session as session
from tools import campaign_hotfix_layer as hotfix
from tools.campaign_session_lifecycle import offset

D = field.D
T = D + 0x300                                             # the action record: +0 applying, +100 sent opcode, +164 / +176 received opcode / flag
APPLYING, RECEIVED_OPCODE, RECEIVED_FLAG, TABLE_WINDOW = T, T + 164, T + 176, D + 0x26c
PLAY = 5                                                  # opcodes: 1 stage, 2 take back, 3 Offer, 4 acknowledgement
BUTTON, BUTTON_SWALLOW, REQUEST = 0x1558ace, 0x155773d, 0x1558ad3
OPCODE, OPCODE_OK, REJECT = 0x1558c71, 0x1558c8c, 0x1558faa
FLAG, FLAG_OK = 0x1558d02, 0x1558d0f
APPLY, APPLIED = 0x1558df3, 0x1558e00
MIX, MIXED, HASH_BAD = 0x1558388, 0x155838e, 0x1558396
LIGHT_SCOPE, RESOLVE = 0x1557530, 0x1558247
OFFER, GAMBLE_PLAY = 0x455830, 0x455e70
STATS_SLOT, STATS = 0x80c74c, 0x57e1e0                    # actor vtable +0x57c: the current statistics (actor+0xc4d)
CHARISMA, LUCK, GAMBLING = 0x15, 0x21, 0x105
COUNTER, ID, MOOD = 0x185, 4, 0x1a8
BOX_SHOW, BOX_SHOWN, SHOW_MODAL = 0x6604e4, 0x6604eb, 0x726fb0       # call box->vt+0x2c ; GuiManager::show(box, run a loop)
BOX_VTABLE = session.BOX_VTABLE
HOOK_SPANS = ((BUTTON, 5), (OPCODE, 27), (FLAG, 13), (APPLY, 13), (MIX, 6), (BOX_SHOW, 7))
OLD = {
    OPCODE: bytes.fromhex('83f801' '0f8230030000' '83f803' '0f8727030000' + '90' * 9),
    FLAG: bytes.fromhex('833db053a40001' '0f879b020000'),
    MIX: bytes.fromhex('331d14c28b00'),
    BOX_SHOW: bytes.fromhex('8b16' '8bce' 'ff522c'),
}
CONTEXT_BYTES = {
    REQUEST: b'\xe8' + hotfix.rel32(REQUEST, LIGHT_SCOPE),
    0x1558af9: bytes.fromhex('8b442418' '3b056c52a400'),    # the pressed window is the session's table window
    OPCODE_OK: bytes.fromhex('a1a850a400'),                # mov eax,[D+0xa8]
    FLAG_OK: bytes.fromhex('a1b453a400'),
    APPLIED: bytes.fromhex('c7050053a40000000000'),        # applying = 0
    MIXED: bytes.fromhex('89d8' '5d5f5e5b' 'f8c3'),
    HASH_BAD: bytes.fromhex('5d5f5e5b' 'f9c3'),
    LIGHT_SCOPE: bytes.fromhex('833d5852a40001'),
    RESOLVE: bytes.fromhex('c7054054a40001000000'),
    GAMBLE_PLAY: bytes.fromhex('6aff6845fe7b00'),
    STATS_SLOT: STATS.to_bytes(4, 'little'),
    STATS: bytes.fromhex('8d814d0c0000' 'c3'),
    BOX_VTABLE + 0x2c: (0x6c6190).to_bytes(4, 'little'),
    # the show-as-modal method the box class has, step by step: create, two layout calls, show(gui, box, 1)
    0x6c6190: bytes.fromhex('56' '8bf1' '8b06' 'ff500c' '8b16' '8bce' 'ff9214010000' '8b06' '8bce' 'ff90a4000000'
                            '8b8eb7000000' '6a01' '56' 'e8f60d0600'),
    SHOW_MODAL: bytes.fromhex('8b442404' '56' '85c0'),
}


def verify(raw):
    for address, expected in (*OLD.items(), *CONTEXT_BYTES.items()):
        at = offset(raw, address, len(expected))
        if raw[at:at + len(expected)] != expected:
            raise ValueError(f'Exact live action page bytes required at {address:#x}')
    at = offset(raw, APPLY, 13)
    if raw[at:at + 8] != bytes.fromhex('8b0d6c52a400' '6a00') or raw[at + 8] != 0xe8 or hotfix.jump_target(raw, APPLY + 8) != OFFER:
        raise ValueError('Exact Offer apply call required')
    if raw[offset(raw, BUTTON, 5)] != 0xe9 or hotfix.jump_target(raw, BUTTON) != BUTTON_SWALLOW:
        raise ValueError('Exact Gamble button route required')
    at = offset(raw, session.FIRST_WINDOW_CALL, 5)
    if raw[at] != 0xe8 or hotfix.jump_target(raw, session.FIRST_WINDOW_CALL) < 0x1000000:
        raise ValueError('The gambling session layer required')


def source():
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global press, opcode, flag, apply, mix, box

# ---- the GAMBLE button inside a session (ECX = the table window) ----
press:
 pushfd
 pushad
 call active
 jz press_earlier
 cmp dword ptr [{APPLYING:#x}],1
 je press_swallow
 call {LIGHT_SCOPE:#x}
 test eax,eax
 jz press_swallow
 inc dword ptr [{session.SENT:#x}]
 mov ebp,{PLAY}
 jmp {REQUEST:#x}
press_swallow:
 popad
 popfd
 ret 4
press_earlier:
 popad
 popfd
 jmp {BUTTON_SWALLOW:#x}

# ---- received action (EAX = the opcode, 4 already handled; inside the receiver's pushfd/pushad) ----
opcode:
 cmp eax,{PLAY}
 je opcode_play
 cmp eax,1
 jb refuse
 cmp eax,3
 ja refuse
 jne opcode_ok
 call active
 jnz refuse
opcode_ok:
 jmp {OPCODE_OK:#x}
opcode_play:
 call active
 jz refuse
 jmp {OPCODE_OK:#x}
refuse:
 inc dword ptr [{session.REFUSED:#x}]
 jmp {REJECT:#x}

# ---- stage and take-back: the received flag is the session's ----
flag:
 xor eax,eax
 call active
 setnz al
 cmp [{RECEIVED_FLAG:#x}],eax
 jne refuse
 jmp {FLAG_OK:#x}

# ---- apply an Offer or a play ----
apply:
 mov ecx,[{TABLE_WINDOW:#x}]
 cmp dword ptr [{RECEIVED_OPCODE:#x}],{PLAY}
 je apply_play
 push 0
 call {OFFER:#x}
 jmp {APPLIED:#x}
apply_play:
 call {GAMBLE_PLAY:#x}
 inc dword ptr [{session.PLAYED:#x}]
 jmp {APPLIED:#x}

# ---- the message box of 0x6602b0 (ESI = the box): inside an applied gambling action it is shown without the nested loop ----
box:
 pushfd
 cmp dword ptr [{APPLYING:#x}],1
 jne box_stock
 call active
 jz box_stock
 popfd
 call close_box
 mov ecx,esi
 mov eax,[esi]
 call dword ptr [eax+0xc]
 mov eax,[esi]
 mov ecx,esi
 call dword ptr [eax+0x114]
 mov eax,[esi]
 mov ecx,esi
 call dword ptr [eax+0xa4]
 mov ecx,[esi+0xb7]
 push 0
 push esi
 call {SHOW_MODAL:#x}
 mov [{session.BOX:#x}],esi
 inc dword ptr [{session.BOXES:#x}]
 jmp {BOX_SHOWN:#x}
box_stock:
 popfd
 mov edx,[esi]
 mov ecx,esi
 call dword ptr [edx+0x2c]
 jmp {BOX_SHOWN:#x}

# ---- the end of the state hash (EBX = the hash so far; ESI, EDI and EBP are restored by the hash's epilogue) ----
mix:
 xor ebx,[0x8bc214]
 call active
 jz mix_done
 mov eax,[{session.SOLDIER_AT:#x}]
 call mix_actor
 jc mix_bad
 mov eax,[{session.PERSON_AT:#x}]
 call mix_actor
 jc mix_bad
mix_done:
 jmp {MIXED:#x}
mix_bad:
 jmp {HASH_BAD:#x}

# EAX = an actor's handle; CF set when it does not resolve
mix_actor:
 mov edx,0x100e
 call {RESOLVE:#x}
 jc mix_return
 mov esi,eax
 mov eax,[esi+{COUNTER:#x}]
 call mix_word
 movzx eax,word ptr [esi+{ID}]
 call mix_word
 mov eax,[esi+{MOOD:#x}]
 call mix_word
 mov ecx,esi
 mov eax,[esi]
 call dword ptr [eax+0x57c]
 mov esi,eax
 mov eax,[esi+{CHARISMA:#x}]
 call mix_word
 mov eax,[esi+{LUCK:#x}]
 call mix_word
 mov eax,[esi+{GAMBLING:#x}]
 call mix_word
 clc
mix_return:
 ret
mix_word:
 xor ebx,eax
 imul ebx,ebx,0x1000193
 ret
{session.active_source()}{session.close_box_source()}
'''


def build(address):
    machine, labels = emitter.assemble(source(), address, 'press')
    if len(machine) > hotfix.PAGE:
        raise ValueError('Bounded gambling play page exceeded')
    return machine + bytes(hotfix.PAGE - len(machine)), labels


def plan(raw):
    verify(raw)
    machine, labels = build(hotfix.next_page_address(raw))
    patches = [(site, b'\xe9' + hotfix.rel32(site, labels[label]) + b'\x90' * (length - 5))
               for site, label, length in ((BUTTON, 'press', 5), (OPCODE, 'opcode', 27), (FLAG, 'flag', 13), (APPLY, 'apply', 13),
                                           (MIX, 'mix', 6), (BOX_SHOW, 'box', 7))]
    return machine, patches


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)
