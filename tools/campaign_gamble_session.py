"""V1.3 ``campaign_gamble_session``: in co-op a click on a person who gambles opens the shared trade session as a gambling session.

In the original, gambling is the trade window in another GameMain mode: both window constructors take a gamble flag as their last argument, and
the window then has GAMBLE instead of OFFER.  The flag is also the second argument of the staging and take-back routines
(``0x456f20`` / ``0x457290``), which keeps the merchant's own adjustment of the boxes (``0x457540``) away from the stakes.  ``Player::gamble``
(``0x477330``) opens that window on the clicking player's game only, so co-op has refused the click since V1.2 (``campaign_mission_trader``).

Here the click opens the **shared trade session** instead, and the two constructors are given the flag.  GameMain stays in mode 6, so every test
of the shared trade window holds unchanged.

* **Dispatcher** (``0x547a56``, in front of ``campaign_mission_trader``'s refusal; the tick of the replicated click, on both games): co-op,
  contexts 1 to 4, a multiplayer World, no trade open, and the original gambling predicate (vtable ``+0x400``): the session is marked as a
  gambling one for this person and soldier and the click goes on at the dispatcher's own barter test (``0x5479a6``), to the admission every
  direct trade uses.  Everything else keeps the earlier answer.
* **Eligibility** (``0x57e2a0``, the original barter predicate): the person of the marked session is answered with the gambling predicate, so the
  admission and the session's own checks accept a person who only gambles.  Nobody else.  The mark answers in two cases only: while the trade
  session is bound to it (``F``, the soldier at ``D+12`` and the person at ``D+16`` are the mark's), and inside the one ``Player::barter`` call
  that is still to bind it (the armed byte: set by the click or the order that marks, cleared at that call's return and with the mark).
* **Windows** (``0x47206b``, ``0x4720e0``, the two constructor calls of mode 6): the flag is 1 while the gambling session is bound.
* **End.**  The mark is dropped **where the session is ended**: the four places at which ``campaign_field_barter`` writes ``F = 0`` (a failed
  admission; no windows, a lost partner or an abort; the Done or a transition seen by its World update; the session reset).  No simulated tick
  runs between the two, on either game: the update ends a session in the very frame whose ticks follow it (V1.3 review 1, finding 1).  The mark
  is also dropped when the admission bound no session (``0x547a27``, the barter call's return), with every new World and by the session reset.
  With the mark, a refusal box that ``campaign_gamble_play`` showed and that its reader has not closed is closed by the box's own method
  (``0x6c6210``, what OK does): the partner's Done ends the session for both.
* **The box pointer** (``0x665913``, in the message box's destructor).  The game frees a closed box one frame after OK (deferred delete at
  ``0x725b30``), so the pointer is cleared by the destructor itself, whichever way the box was closed: ``[BOX]`` is 0 or a live box
  (V1.3 review 1, finding 2).
* **Escape / Return** (``0x471ad0``, in front of ``campaign_barter_native_close``): while this player's refusal box is open the two keys do
  nothing, as in the original, whose box does not react to them; without this they would end the session behind the box.

State ``V13_GAMBLE`` (not saved): +0 person handle (0 none), +4 World, +8 soldier handle, +12 acting player (the client id of the trade record's
initiator, from the admission on), +48 armed (the barter call that is to bind the session is running), counters +16 sessions opened, +20 marks dropped without a session, +24 window constructors given the flag,
+28 GAMBLE presses made in scope (only the initiator's are sent on, as for Offer), +32 plays applied, +36 actions refused by the receiver,
+40 message boxes shown without their loop (``campaign_gamble_play``), +44 the last of them.
Soldier, person and player come from the trade record (``D`` at ``0xa45000``: +12, +16, +0xa4 / +0xa8 by +0xac): nothing here assumes which of
the two players acts.
"""
from tools import campaign_alpha5_state as alpha5
from tools import campaign_field_barter as field
from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_hotfix_layer as hotfix
from tools import campaign_mission_trader as trader
from tools import campaign_v12_shield as shield
from tools.campaign_session_lifecycle import offset

COOP, CONTEXT, WORLD, MULTIPLAYER = field.COOP, field.CONTEXT, field.WORLD, field.MULTIPLAYER
D, F = field.D, field.F
SOLDIER_AT, PERSON_AT = D + 12, D + 16                    # the trade record's two actor handles
OWN_ID, OTHER_ID, IS_INITIATOR = D + 0xa4, D + 0xa8, D + 0xac
HANDLE = 0x146                                           # actor: its full entity handle

W, STATE_BYTES = alpha5.V13_GAMBLE, 0x40
PERSON, AT_WORLD, SOLDIER, PLAYER, OPENED, DROPPED, WINDOWS, SENT, PLAYED, REFUSED, BOXES, BOX, ARMED = (W + 4 * n for n in range(13))
BOX_VTABLE, BOX_CLOSE, BOX_VISIBLE = 0x827ce8, 0x6c6210, 0xf8  # WBOSMessageBox ; Window::close ; its byte "on screen"

GAMBLE = trader.GAMBLE                                   # 0x547a56: call <campaign_mission_trader's gambling predicate> ; nop
BARTER_TEST = trader.BARTER                              # 0x5479a6
AFTER_BARTER = 0x547a27                                  # jmp 0x547aac (both barter calls of the dispatcher return here)
DONE = trader.DONE
CAN_BARTER, CAN_GAMBLE = 0x57e2a0, 0x57e2f0              # actor vtable +0x3f8 / +0x400
FIRST_WINDOW_CALL, TABLE_WINDOW_CALL = 0x47206b, 0x4720e0
WBARTER, WBARTER_TABLE = 0x453e00, 0x454330
# the four places where campaign_field_barter ends its session, ``mov dword ptr [F],0``: its admission's abort, fail_session (no windows,
# an abort, a lost partner), its World update (Done, transition) and the session reset.  It writes F in no other way but the binding's 1.
ENDS = (0x16a67a5, 0x16a68f0, 0x16a69d1, 0x16a69fa)
END_WRITE = bytes.fromhex('c705') + F.to_bytes(4, 'little') + bytes(4)
BOX_DESTRUCT, BOX_DESTRUCTOR = 0x665913, 0x665930        # the message box's deleting destructor calls the destructor (ECX = the box)
SET_MODE, KEY_RETURNS = 0x471ad0, (0x47320b, 0x47325d)   # GameMain::setMode(mode) ; its callers for Escape and Return
CALLS = (shield.NEW_WORLD, shield.NEW_WORLD_2, shield.RESET)
HOOK_SPANS = ((GAMBLE, 5), (AFTER_BARTER, 5), (CAN_BARTER, 6), (FIRST_WINDOW_CALL, 5), (TABLE_WINDOW_CALL, 5), (SET_MODE, 5),
              (BOX_DESTRUCT, 5)) + tuple((site, len(END_WRITE)) for site in ENDS) + tuple((site, 5) for site in CALLS)
CAN_BARTER_OLD = bytes.fromhex('8a8156100000')           # mov al,[ecx+0x1056]
CONTEXT_BYTES = {
    BOX_CLOSE: bytes.fromhex('56' '8bf1' '8a86f7000000' 'c686f800000000'),
    BARTER_TEST: trader.CONTEXT_BYTES[trader.BARTER],     # mov ecx,[World] ; mov edx,ebp   (EBP = the target's entity index)
    0x5479db: bytes.fromhex('ff90f8030000'),              # call [eax+0x3f8]
    0x547a24: bytes.fromhex('ff5628'),                    # listener->barter(soldier, person)
    AFTER_BARTER: bytes.fromhex('e980000000'),
    0x547a5b: bytes.fromhex('90' '84c0' '7444'),
    CAN_GAMBLE: bytes.fromhex('8a815810000084c0'),
    0x80c5c8: CAN_BARTER.to_bytes(4, 'little'),           # actor vtable +0x3f8
    0x80c5d0: CAN_GAMBLE.to_bytes(4, 'little'),           # actor vtable +0x400
    0x472065: bytes.fromhex('53' '52' '51' '56' '8bc8'),  # mode 6: push flag, parent, client, GameMain ; mov ecx,eax
    0x4720db: bytes.fromhex('53' '51' '56' '8bc8'),       # mode 6: push flag, client, GameMain ; mov ecx,eax
    0x4721e8: bytes.fromhex('6a01'),                      # mode 7 gives the first window 1
    0x47225f: bytes.fromhex('6a01'),                      # ... and the table window 1
}


def verify(raw):
    """The sites as this layer expects them; returns the earlier targets it chains to."""
    for address, expected in ((CAN_BARTER, CAN_BARTER_OLD), *CONTEXT_BYTES.items()):
        at = offset(raw, address, len(expected))
        if raw[at:at + len(expected)] != expected:
            raise ValueError(f'Exact gambling seam bytes required at {address:#x}')
    for site, target in ((FIRST_WINDOW_CALL, WBARTER), (TABLE_WINDOW_CALL, WBARTER_TABLE)):
        if raw[offset(raw, site, 5)] != 0xe8 or hotfix.jump_target(raw, site) != target:
            raise ValueError(f'Exact window constructor call required at {site:#x}')
    for site in CALLS:
        if raw[offset(raw, site, 5)] != 0xe8:
            raise ValueError(f'Exact earlier call required at {site:#x}')
    at = offset(raw, SET_MODE, 5)
    if raw[at] != 0xe9 or hotfix.jump_target(raw, SET_MODE) < 0x1000000:
        raise ValueError('Exact earlier setMode route required')
    for back in KEY_RETURNS:
        if raw[offset(raw, back - 5, 1)] != 0xe8 or hotfix.jump_target(raw, back - 5) != SET_MODE:
            raise ValueError(f'Exact key handler call required before {back:#x}')
    for site in ENDS:
        at = offset(raw, site, len(END_WRITE))
        if raw[at:at + len(END_WRITE)] != END_WRITE:
            raise ValueError(f'Exact field session end required at {site:#x}')
    if raw.count(END_WRITE) != len(ENDS):
        raise ValueError('Exactly the known field session ends required')
    if raw[offset(raw, BOX_DESTRUCT, 5)] != 0xe8 or hotfix.jump_target(raw, BOX_DESTRUCT) != BOX_DESTRUCTOR:
        raise ValueError('Exact message box destructor call required')
    if raw[offset(raw, GAMBLE, 5)] != 0xe8:
        raise ValueError('The mission trader gambling route required')
    refusal = hotfix.jump_target(raw, GAMBLE)
    at = offset(raw, refusal, 8)
    if raw[at:at + 8] != trader.GAMBLE_OLD + b'\x84\xc0':
        raise ValueError('The mission trader gambling predicate required')
    alpha5.verify_free(raw, W, STATE_BYTES)
    return {'gamble': refusal, 'mode': hotfix.jump_target(raw, SET_MODE), **{site: hotfix.jump_target(raw, site) for site in CALLS}}


def active_source():
    """``active``: ZF clear while the marked gambling session is the bound trade session; every register is kept.
    Shared by ``campaign_gamble_play``."""
    return f'''
active:
 push eax
 mov eax,[{PERSON:#x}]
 test eax,eax
 jz active_no
 cmp eax,[{PERSON_AT:#x}]
 jne active_no
 mov eax,[{SOLDIER:#x}]
 cmp eax,[{SOLDIER_AT:#x}]
 jne active_no
 mov eax,[{WORLD:#x}]
 cmp eax,[{AT_WORLD:#x}]
 jne active_no
 cmp dword ptr [{F:#x}],1
 jne active_no
 cmp eax,[{F + 4:#x}]
 jne active_no
 pop eax
 test esp,esp
 ret
active_no:
 pop eax
 cmp eax,eax
 ret
'''


def close_box_source():
    """``close_box``: the box shown without its loop is closed if it is still on screen; every register is kept.
    Shared by ``campaign_gamble_play``.  The game frees a closed box one frame after OK; the destructor's hook (``box_gone``) clears the
    pointer then, so it is read only while the box it names is alive."""
    return f'''
close_box:
 pushfd
 pushad
 mov ecx,[{BOX:#x}]
 mov dword ptr [{BOX:#x}],0
 test ecx,ecx
 jz close_done
 cmp dword ptr [ecx],{BOX_VTABLE:#x}
 jne close_done
 cmp byte ptr [ecx+{BOX_VISIBLE:#x}],0
 je close_done
 call {BOX_CLOSE:#x}
close_done:
 popad
 popfd
 ret
'''


def source(prior):
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global dispatch, after, predicate, window, table_window, ended, box_gone, keys, new_world, new_world_2, reset

# ---- the dispatcher's gambling predicate (EAX = the vtable, ECX = the target; [esp+0x14] = the clicking soldier's handle, by address) ----
dispatch:
 pushfd
 pushad
 cld
 cmp dword ptr [{COOP:#x}],1
 jne dispatch_prior
 mov edx,[{CONTEXT:#x}]
 dec edx
 cmp edx,3
 ja dispatch_prior
 mov edx,[{WORLD:#x}]
 test edx,edx
 jz dispatch_prior
 cmp byte ptr [edx+{MULTIPLAYER:#x}],0
 je dispatch_prior
 cmp dword ptr [{PERSON:#x}],0
 jne dispatch_prior
 cmp dword ptr [{F:#x}],1
 je dispatch_prior
 mov esi,ecx
 call dword ptr [eax+0x400]
 test al,al
 jz dispatch_prior
 mov edx,[esp+0x38]
 mov edx,[edx]
 mov [{SOLDIER:#x}],edx
 mov dword ptr [{PLAYER:#x}],0
 mov eax,[{WORLD:#x}]
 mov [{AT_WORLD:#x}],eax
 mov eax,[esi+{HANDLE:#x}]
 mov [{PERSON:#x}],eax
 mov dword ptr [{ARMED:#x}],1
 # the barter test must now accept him, or the click keeps the earlier answer (never a loop between the two tests)
 mov ecx,esi
 mov eax,[esi]
 call dword ptr [eax+0x3f8]
 test al,al
 jz dispatch_undo
 popad
 popfd
 add esp,4
 jmp {BARTER_TEST:#x}
dispatch_undo:
 mov dword ptr [{PERSON:#x}],0
 mov dword ptr [{ARMED:#x}],0
dispatch_prior:
 popad
 popfd
 jmp {prior['gamble']:#x}

# ---- back from the barter call: the admission binds the trade record in that call, or there is no gambling session ----
after:
 pushfd
 pushad
 cld
 mov dword ptr [{ARMED:#x}],0
 cmp dword ptr [{PERSON:#x}],0
 je after_out
 call active
 jz after_drop
 cmp dword ptr [{PLAYER:#x}],0
 jne after_out
 mov eax,[{OWN_ID:#x}]
 cmp dword ptr [{IS_INITIATOR:#x}],1
 je after_player
 mov eax,[{OTHER_ID:#x}]
after_player:
 mov [{PLAYER:#x}],eax
 inc dword ptr [{OPENED:#x}]
 jmp after_out
after_drop:
 call drop
 inc dword ptr [{DROPPED:#x}]
after_out:
 popad
 popfd
 jmp {DONE:#x}

drop:
 mov dword ptr [{PERSON:#x}],0
 mov dword ptr [{AT_WORLD:#x}],0
 mov dword ptr [{SOLDIER:#x}],0
 mov dword ptr [{PLAYER:#x}],0
 mov dword ptr [{ARMED:#x}],0
 ret

# ---- the original barter predicate (thiscall, ECX = the actor, answer in AL) ----
predicate:
 cmp dword ptr [{PERSON:#x}],0
 je predicate_stock
 mov eax,[ecx+{HANDLE:#x}]
 cmp eax,[{PERSON:#x}]
 jne predicate_stock
 # the bound session of this mark, soldier and person ...
 call active
 jnz predicate_gambles
 # ... or the barter call that is about to bind it
 cmp dword ptr [{F:#x}],1
 je predicate_stock
 cmp dword ptr [{ARMED:#x}],0
 je predicate_stock
 mov eax,[{WORLD:#x}]
 cmp eax,[{AT_WORLD:#x}]
 jne predicate_stock
predicate_gambles:
 jmp {CAN_GAMBLE:#x}
predicate_stock:
 mov al,[ecx+0x1056]
 jmp {CAN_BARTER + 6:#x}

# ---- mode 6 builds its two windows: the constructors' last argument is the gamble flag ----
window:
 pushfd
 call active
 jz window_out
 mov byte ptr [esp+0x14],1
 inc dword ptr [{WINDOWS:#x}]
window_out:
 popfd
 jmp {WBARTER:#x}
table_window:
 pushfd
 call active
 jz table_out
 mov byte ptr [esp+0x10],1
 inc dword ptr [{WINDOWS:#x}]
table_out:
 popfd
 jmp {WBARTER_TABLE:#x}

# ---- GameMain::setMode(mode) from the Escape / Return keys while this player's refusal box is open: nothing ----
keys:
 pushfd
 push eax
 mov eax,[esp+8]
 cmp eax,{KEY_RETURNS[0]:#x}
 je keys_key
 cmp eax,{KEY_RETURNS[1]:#x}
 jne keys_prior
keys_key:
 cmp dword ptr [esp+12],0
 jne keys_prior
 call active
 jz keys_prior
 mov eax,[{BOX:#x}]
 test eax,eax
 jz keys_prior
 cmp dword ptr [eax],{BOX_VTABLE:#x}
 jne keys_prior
 cmp byte ptr [eax+{BOX_VISIBLE:#x}],0
 je keys_prior
 pop eax
 popfd
 ret 4
keys_prior:
 pop eax
 popfd
 jmp {prior['mode']:#x}

# ---- campaign_field_barter ends its session (``mov [F],0``, replaced by this call): the mark and an open box end with it, at once ----
ended:
 mov dword ptr [{F:#x}],0
 pushfd
 pushad
 cld
 call drop
 call close_box
 popad
 popfd
 ret

# ---- a message box is destroyed (ECX = the box): the pointer to it does not outlive it ----
box_gone:
 cmp ecx,[{BOX:#x}]
 jne box_other
 mov dword ptr [{BOX:#x}],0
box_other:
 jmp {BOX_DESTRUCTOR:#x}
{active_source()}{close_box_source()}
clear:
 call close_box
 pushfd
 pushad
 cld
 mov edi,{W:#x}
 mov ecx,{STATE_BYTES // 4}
 xor eax,eax
 rep stosd
 popad
 popfd
 ret
new_world:
 call clear
 jmp {prior[shield.NEW_WORLD]:#x}
new_world_2:
 call clear
 jmp {prior[shield.NEW_WORLD_2]:#x}
reset:
 call clear
 jmp {prior[shield.RESET]:#x}
'''


def build(address, prior):
    machine, labels = emitter.assemble(source(prior), address, 'dispatch')
    if len(machine) > hotfix.PAGE:
        raise ValueError('Bounded gambling session page exceeded')
    return machine + bytes(hotfix.PAGE - len(machine)), labels


def plan(raw):
    prior = verify(raw)
    machine, labels = build(hotfix.next_page_address(raw), prior)

    def route(site, label, length, opcode=b'\xe9'):
        return site, opcode + hotfix.rel32(site, labels[label]) + b'\x90' * (length - 5)

    return machine, [route(GAMBLE, 'dispatch', 5, b'\xe8'), route(AFTER_BARTER, 'after', 5), route(CAN_BARTER, 'predicate', 6),
                     route(FIRST_WINDOW_CALL, 'window', 5, b'\xe8'), route(TABLE_WINDOW_CALL, 'table_window', 5, b'\xe8'),
                     route(SET_MODE, 'keys', 5), route(BOX_DESTRUCT, 'box_gone', 5, b'\xe8'),
                     *(route(site, 'ended', len(END_WRITE), b'\xe8') for site in ENDS),
                     route(shield.NEW_WORLD, 'new_world', 5, b'\xe8'), route(shield.NEW_WORLD_2, 'new_world_2', 5, b'\xe8'),
                     route(shield.RESET, 'reset', 5, b'\xe8')]


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)
