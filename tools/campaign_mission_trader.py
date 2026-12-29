"""V1.2 ``campaign_mission_trader``: traders whose click line never runs out trade in a story mission; gambling stays closed in co-op.

Human Internet playtest of ``release-v1.2-review3`` (2026-12-27, Junction City, ``mission15``), two reports:

* **Juan did not trade.**  In the original a trader's conversation window has a Barter button.  In co-op that button exists only in a Bunker and
  with the four encounter merchants; in a story mission a trade opens by a direct click, which command 17 reaches only when the unit has no click
  line.  The mission scripts clear the line of most traders after their conversation (Dhal, Phillip, Chuck).  Juan's changes to a second
  conversation (``Juan_A01``) instead, so his trade, and with it the Robot Arm, could not be reached.
* **Angry Rick opened a window without pausing the game.**  He is no trader but a gambler.  After his third conversation his line is cleared and
  the same dispatcher calls ``Player::gamble`` (``0x477330``), which opens the original gambling window on the clicking player's game only: no
  shared session, no hold, and items change hands on one game.

Rules, both decided on both games in the tick of the replicated click:

* **Trade after the talk.**  Co-op, story contexts 2 and 3, a multiplayer World, a target with a click line and the original barter predicate
  (vtable ``+0x3f8``): if this very line was already heard from this unit in this World as a shared conversation, the click goes on at the
  dispatcher's own barter test (``0x5479a6``) as if the unit had no line, to the shared field trade (``campaign_field_barter``).  Otherwise the unit
  talks as before, and the line counts as heard only when the call admitted a shared conversation (``campaign_conversation_queued_click``'s count of
  them moved).  A new line from the script is therefore always heard first; floating lines and refused conversations never count.
* **No gambling.**  In co-op the dispatcher's gambling predicate (vtable ``+0x400``) answers no: the click ends as on a unit with nothing to offer.

State (``W``, 84 bytes of the small V1.2 claims): +0 pending unit handle (0 none), +4 pending line hash, +8 the conversation count before the talk,
+12 next entry, +16 trades opened this way, +20 gambling clicks refused, +24 lines counted as heard, +28 seven entries (unit handle, line hash).
Cleared with every new World and by the session reset, on both games, so a Load starts with one conversation again.  Nothing is saved.
"""
from tools import campaign_alpha5_state as alpha5
from tools import campaign_conversation_queued_click as conversations
from tools import campaign_field_barter as field
from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_hotfix_layer as hotfix
from tools import campaign_transfer_scratch as scratch
from tools import campaign_v12_shield as shield
from tools.campaign_session_lifecycle import offset

COOP, CONTEXT, WORLD, MULTIPLAYER = field.COOP, field.CONTEXT, field.WORLD, field.MULTIPLAYER
# shared conversations admitted, counted on both games in the same tick; where ``campaign_transfer_scratch`` moved the word
ARMED = conversations.ARMED - scratch.OLD + scratch.NEW
TALK, TALK_OLD = 0x547728, bytes.fromhex('389c24840000007435')     # cmp [esp+0x84],bl ; je 0x547766   (has the target a click line?)
SPOKEN, SPOKEN_OLD = 0x547761, bytes.fromhex('e946030000')         # jmp 0x547aac   (back from the speech dispatcher)
GAMBLE, GAMBLE_OLD = 0x547a56, bytes.fromhex('ff9000040000')       # call [eax+0x400]   (is the target a gambler?)
SPEECH, NO_SPEECH, BARTER, DONE = 0x547731, 0x547766, 0x5479a6, 0x547aac
CLICK_LINE = 0x1001                              # unit: its click line (UTF-16, zero terminated)
CONTEXT_BYTES = {
    SPEECH: bytes.fromhex('518bc4'), NO_SPEECH: bytes.fromhex('8b0d64c58b00'),
    BARTER: bytes.fromhex('8b0d64c58b00' '8bd5'),                  # mov ecx,[World] ; mov edx,ebp   (EBP = the target's entity index)
    0x5479db: bytes.fromhex('ff90f8030000'),                       # call [eax+0x3f8]
    0x547a5c: bytes.fromhex('84c07444'),                           # test al,al ; je 0x547aa4   (nothing to do)
    0x57b4a0: bytes.fromhex('8b44240481c101100000'),               # setClickSpeech: this+0x1001
}
W = alpha5.V12_SMALL + 0x18
NPC, HASH, COUNT, NEXT, TRADES, REFUSED, HEARD, TABLE = (W + 4 * n for n in range(8))
ENTRIES = 7
STATE_BYTES = 28 + 8 * ENTRIES
CALLS = (shield.NEW_WORLD, shield.NEW_WORLD_2, shield.RESET)
HOOK_SPANS = ((TALK, 9), (SPOKEN, 5), (GAMBLE, 6)) + tuple((site, 5) for site in CALLS)


def verify(raw):
    """The sites as this layer expects them; returns the targets of the three calls it chains in front of."""
    for address, expected in ((TALK, TALK_OLD), (SPOKEN, SPOKEN_OLD), (GAMBLE, GAMBLE_OLD), *CONTEXT_BYTES.items()):
        at = offset(raw, address, len(expected))
        if raw[at:at + len(expected)] != expected:
            raise ValueError(f'Exact click dispatcher bytes required at {address:#x}')
    for site in CALLS:
        if raw[offset(raw, site, 5)] != 0xe8:
            raise ValueError(f'Exact earlier call required at {site:#x}')
    if raw.count(b'\xff\x05' + ARMED.to_bytes(4, 'little')) != 1:
        raise ValueError('The one count of admitted shared conversations required')
    alpha5.verify_free(raw, W, STATE_BYTES)
    return {site: hotfix.jump_target(raw, site) for site in CALLS}


def source(prior):
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global talk, spoken, gamble, new_world, new_world_2, reset

# ---- the dispatcher's "has the target a click line" (EBP = the clicking unit, SI/DI = the target's handle, BL = 0) ----
talk:
 cmp [esp+0x84],bl
 je talk_silent
 pushfd
 pushad
 cld
 mov dword ptr [{NPC:#x}],0
 cmp dword ptr [{COOP:#x}],1
 jne talk_speak
 mov eax,[{CONTEXT:#x}]
 sub eax,2
 cmp eax,1
 ja talk_speak
 mov eax,[{WORLD:#x}]
 test eax,eax
 jz talk_speak
 cmp byte ptr [eax+{MULTIPLAYER:#x}],0
 je talk_speak
 movzx edi,di
 test edi,edi
 jz talk_speak
 mov eax,[eax+0x743]
 cmp [eax+edi*8+6],si
 jne talk_speak
 mov ebp,[eax+edi*8]
 test ebp,ebp
 jz talk_speak
 mov ecx,ebp
 mov edx,[ecx]
 call dword ptr [edx+0x3f8]
 test al,al
 jz talk_speak
 mov eax,edi
 shl eax,16
 mov ax,si
 mov ebx,eax
 # EDX = the line's hash
 mov esi,[ebp+{CLICK_LINE:#x}]
 mov edx,0x811c9dc5
 mov ecx,64
hash_next:
 movzx eax,word ptr [esi]
 test eax,eax
 jz hashed
 xor edx,eax
 imul edx,edx,0x1000193
 add esi,2
 dec ecx
 jnz hash_next
hashed:
 xor ecx,ecx
look:
 cmp [ecx*8+{TABLE:#x}],ebx
 jne look_next
 cmp [ecx*8+{TABLE + 4:#x}],edx
 je talk_trade
look_next:
 inc ecx
 cmp ecx,{ENTRIES}
 jb look
 mov [{NPC:#x}],ebx
 mov [{HASH:#x}],edx
 mov eax,[{ARMED:#x}]
 mov [{COUNT:#x}],eax
talk_speak:
 popad
 popfd
 jmp {SPEECH:#x}
talk_trade:
 inc dword ptr [{TRADES:#x}]
 popad
 popfd
 mov ebp,[esp+0x26]
 jmp {BARTER:#x}
talk_silent:
 jmp {NO_SPEECH:#x}

# ---- back from the speech dispatcher: the line was heard when a shared conversation was admitted ----
spoken:
 pushfd
 pushad
 mov ebx,[{NPC:#x}]
 mov dword ptr [{NPC:#x}],0
 test ebx,ebx
 jz spoken_out
 mov eax,[{ARMED:#x}]
 cmp eax,[{COUNT:#x}]
 je spoken_out
 mov edx,[{HASH:#x}]
 inc dword ptr [{HEARD:#x}]
 xor ecx,ecx
same:
 cmp [ecx*8+{TABLE:#x}],ebx
 je keep
 inc ecx
 cmp ecx,{ENTRIES}
 jb same
 mov ecx,[{NEXT:#x}]
 lea eax,[ecx+1]
 cmp eax,{ENTRIES}
 jb next_ok
 xor eax,eax
next_ok:
 mov [{NEXT:#x}],eax
keep:
 mov [ecx*8+{TABLE:#x}],ebx
 mov [ecx*8+{TABLE + 4:#x}],edx
spoken_out:
 popad
 popfd
 jmp {DONE:#x}

# ---- the dispatcher's gambling predicate (EAX = the vtable, ECX = the target) ----
gamble:
 call dword ptr [eax+0x400]
 test al,al
 jz gamble_out
 cmp dword ptr [{COOP:#x}],1
 jne gamble_out
 inc dword ptr [{REFUSED:#x}]
 xor eax,eax
gamble_out:
 ret

clear:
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
    machine, labels = emitter.assemble(source(prior), address, 'talk')
    if len(machine) > hotfix.PAGE:
        raise ValueError('Bounded mission trader page exceeded')
    return machine + bytes(hotfix.PAGE - len(machine)), labels


def plan(raw):
    prior = verify(raw)
    machine, labels = build(hotfix.next_page_address(raw), prior)

    def route(site, label, length, opcode=b'\xe9'):
        return site, opcode + hotfix.rel32(site, labels[label]) + b'\x90' * (length - 5)

    return machine, [route(TALK, 'talk', 9), route(SPOKEN, 'spoken', 5), route(GAMBLE, 'gamble', 6, b'\xe8'),
                     route(shield.NEW_WORLD, 'new_world', 5, b'\xe8'), route(shield.NEW_WORLD_2, 'new_world_2', 5, b'\xe8'),
                     route(shield.RESET, 'reset', 5, b'\xe8')]


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)
