"""V1.2: a soldier who died in a Bunker stays there; the living leave.  The Warrior's death there ends the game.

The original (single player, run natively): a soldier who dies in a Bunker is gone from the squad when the party leaves, his body stays where it
fell with everything it carries and no controller, and the Warrior's death ends the game on the spot.  Release V1 had neither in co-op: the
hand-over of the squads at a Bunker exit (``campaign_bunker_handoff.merge``, context 1) refused any dead soldier, which put both games on the
Main Menu, and a Bunker World has no defeat rule, so the campaign's Warrior could die there and play went on.

Three places in that hand-over change; with nobody dead all three leave exactly what they left before.

* Capture (``0x15a022e``): a dead soldier is captured like the others instead of refusing the departure.
* Before the transfer (``0x15a0253``): refuse, as before, when nobody at all is left alive or the Warrior is among the dead (the game is over
  then; only a death in the very tick of the exit can get this far).  A dead Guest soldier is handed to the Host with the living ones, so that
  the original's own exit code finds him like a dead soldier of its single player.
* After the hand-over is committed (``0x15a0305``): the rows of the dead (and their captured templates) are removed from the departure receipt,
  so that everything after it (the Host's departure record and acknowledgment, the next arrival, the pending-mission resume) sees the living
  only and ``B+0x18`` means what it meant: the number of soldiers who leave.  ``B+0x54`` is set to the same number when somebody died.

The Warrior (``0x4fc25d``, the World step's call of the trigger manager, both games, co-op Bunkers only): when the party's premade protagonist
(an actor of controller 1 or 38 from ``entities/special/prefab/``; every co-op campaign's Warrior is one, ``campaign_warrior``) is dead, record
him where ``campaign_coop_end_screen`` reads the Warrior of a mission and end the round with no winning team.  Both games then show the accepted
co-op defeat screen (death).  A Warrior of the Guest who was killed because the Guest left is no defeat, as in missions.

State ``campaign_alpha5_state.V11_REST`` + 0x20 (not saved; nothing reads it, for tests and diagnosis): +0 departures that left somebody
behind, +4 soldiers left behind, +8 Warrior deaths that ended a game in a Bunker.
"""
from tools import campaign_alpha5_state as alpha5
from tools import campaign_bunker_handoff as handoff
from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_hotfix_layer as hotfix
from tools.campaign_session_lifecycle import offset

B = handoff.DATA
ROW_SIZE, TEMPLATES, TEMPLATE_BYTES = handoff.ROW_SIZE, handoff.TEMPLATES, handoff.TEMPLATE_BYTES
ROWS = B + 128
FIELDS_AT = 0x15a0984                               # the captured fields: full ID, controller, hit points, ...
HP = 12 + 4 * handoff.FIELDS.index(0x281)           # a row's captured hit points
STATE, STATE_BYTES = alpha5.V11_REST + 0x20, 12
KEEP_DEAD = 0x15a022e                               # capture: cmp [actor+0x281],0 ; here jle refuse
CHECK, TRANSFER = 0x15a0253, 0x15a025d              # B = 2, then the transfer loop
COMMIT, COMMITTED = 0x15a0305, 0x15a030f            # B = 3, then the merge returns success
REFUSE = 0x15a0315                                  # cancel the cache transaction, B = 13
STATE_2 = bytes.fromhex('c70500305a0102000000')     # mov dword [B],2
STATE_3 = bytes.fromhex('c70500305a0103000000')     # mov dword [B],3
JLE = bytes.fromhex('0f8ee1000000')
WORLD, COOP, CONTEXT = 0x8bc564, 0x948000, 0xd02000
BUNKER = 1                                          # [CONTEXT]: a Bunker
ACTORS, ENDING = 0x743, 0x2d5                       # World: the actor slots (8 bytes each; end at +4) and the tick the round ends at
ACTOR_VTABLE, OWNER, PATH, HEALTH, FULL_ID = 0x80c1d0, 0x163, 0x199, 0x281, 0x146
HOST, GUEST = 1, 38
PLAYERS, PLAYER_SIZE, PLAYER_VTABLE = 0x733, 0x15d, 0x80942c
PREMADE = 'entities/special/prefab/'
WARRIOR_ID, WARRIOR_WORLD = alpha5.GAMEOVER + 0x10, alpha5.GAMEOVER + 0x14    # read by campaign_coop_end_screen's team test
ROUND = 0x4fcff0                                    # thiscall(World, winning team; -1 = none), ret 4: the multiplayer round's result
STEP, TRIGGERS = 0x4fc25d, 0x67a180                 # World step: call of the trigger manager update (EBX = the World)
STEP_CALL = b'\xe8' + hotfix.rel32(STEP, TRIGGERS)
PAGES = 1
HOOK_SPANS = ((KEEP_DEAD, len(JLE)), (CHECK, len(STATE_2)), (COMMIT, len(STATE_3)), (STEP, len(STEP_CALL)))
CONTEXT_BYTES = {
    0x15a0227: bytes.fromhex('83be8102000000'),     # cmp dword [actor+0x281],0
    KEEP_DEAD: JLE,
    0x15a0234: bytes.fromhex('31c9'),
    CHECK: STATE_2,
    TRANSFER: bytes.fromhex('31db6bf350'),
    COMMIT: STATE_3,
    COMMITTED: bytes.fromhex('b801000000c3'),
    REFUSE: bytes.fromhex('e8e9200000'),
    FIELDS_AT: bytes.fromhex('46010000' '63010000' '81020000'),
    0x4fc257: bytes.fromhex('8d8b0d030000'),        # lea ecx,[ebx+0x30d]
    STEP: STEP_CALL,
    ROUND + 0x1b: bytes.fromhex('8b87d5020000' '85c0' '0f8f'),     # mov eax,[World+0x2d5] ; test eax,eax ; jg return
}


def verify(raw):
    for address, expected in CONTEXT_BYTES.items():
        at = offset(raw, address, len(expected))
        if raw[at:at + len(expected)] != expected:
            raise ValueError(f'Exact accepted Bunker hand-over required at {address:#x}')
    alpha5.verify_free(raw, STATE, STATE_BYTES)


def premade():
    """Compare the actor's entity path (ECX) with the premade folder, ignoring ASCII case and taking either slash; EAX stays 0."""
    fold = lambda word: int.from_bytes(word.encode('utf-16-le'), 'little') | 0x00200020
    code = []
    for at in range(0, len(PREMADE), 2):
        pair = PREMADE[at:at + 2]
        code.append(f' mov eax,[ecx+{2 * at}]\n or eax,0x200020\n')
        code += [f' cmp eax,{fold(spelling):#x}\n je premade_{at}\n' for spelling in dict.fromkeys((pair, pair.replace('/', '\\')))]
        code.append(f' xor eax,eax\n jmp walk\npremade_{at}:\n mov eax,0\n')
    return ''.join(code)


def source():
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global check,commit,watch
check:
 pushad
 xor ebx,ebx
 xor ecx,ecx
check_row:
 imul esi,ebx,{ROW_SIZE}
 cmp dword ptr [esi+{ROWS + HP:#x}],0
 jle check_next
 inc ecx
check_next:
 inc ebx
 cmp ebx,[{B + 24:#x}]
 jb check_row
 test ecx,ecx
 jz check_refused
 mov ebx,[{WORLD:#x}]
 call warrior_dead
 test eax,eax
 jnz check_refused
 popad
 mov dword ptr [{B:#x}],2
 jmp {TRANSFER:#x}
check_refused:
 popad
 jmp {REFUSE:#x}

# 0x4fc25d, instead of the call of the trigger manager (EBX = the World, ECX its argument): every register is restored before it.
watch:
 pushad
 cmp dword ptr [{COOP:#x}],1
 jne watch_done
 cmp dword ptr [{CONTEXT:#x}],{BUNKER}
 jne watch_done
 cmp dword ptr [ebx+{ENDING:#x}],0
 jg watch_done
 call warrior_dead
 test eax,eax
 jz watch_done
 mov ecx,[eax+{FULL_ID:#x}]
 mov [{WARRIOR_ID:#x}],ecx
 mov [{WARRIOR_WORLD:#x}],ebx
 inc dword ptr [{STATE + 8:#x}]
 push -1
 mov ecx,ebx
 call {ROUND:#x}
watch_done:
 popad
 jmp {TRIGGERS:#x}

# EBX = the World (or 0) -> EAX = the party's dead premade protagonist, or 0.  ECX, EDX, ESI, EDI are used; callers hold pushad.
warrior_dead:
 xor eax,eax
 test ebx,ebx
 jz warrior_none
 mov esi,[ebx+{ACTORS:#x}]
 mov edi,[ebx+{ACTORS + 4:#x}]
walk:
 cmp esi,edi
 jae warrior_none
 mov edx,[esi]
 add esi,8
 test edx,edx
 jz walk
 cmp dword ptr [edx],{ACTOR_VTABLE:#x}
 jne walk
 cmp dword ptr [edx+{OWNER:#x}],{HOST}
 je party
 cmp dword ptr [edx+{OWNER:#x}],{GUEST}
 jne walk
party:
 cmp dword ptr [edx+{HEALTH:#x}],0
 jg walk
 mov ecx,[edx+{PATH:#x}]
 test ecx,ecx
 jz walk
 cmp dword ptr [ecx-4],{len(PREMADE)}
 jl walk
{premade()} cmp dword ptr [edx+{OWNER:#x}],{GUEST}
 jne found
 mov ecx,[ebx+{PLAYERS + 4:#x}]
 sub ecx,[ebx+{PLAYERS:#x}]
 jb found
 cmp ecx,{(GUEST + 1) * PLAYER_SIZE:#x}
 jb found                                # no Guest slot to read: as with no Player array
 mov ecx,[ebx+{PLAYERS:#x}]
 test ecx,ecx
 jz found
 add ecx,{GUEST * PLAYER_SIZE:#x}
 cmp dword ptr [ecx],{PLAYER_VTABLE:#x}
 jne found
 cmp byte ptr [ecx+4],0
 je walk
found:
 mov eax,edx
 ret
warrior_none:
 ret

commit:
 pushad
 cld
 xor ebx,ebx
 xor edx,edx
row:
 imul esi,ebx,{ROW_SIZE}
 cmp dword ptr [esi+{ROWS + HP:#x}],0
 jle dropped
 cmp ebx,edx
 je kept
 add esi,{ROWS:#x}
 imul edi,edx,{ROW_SIZE}
 add edi,{ROWS:#x}
 mov ecx,{ROW_SIZE // 4}
 rep movsd
 imul esi,ebx,{TEMPLATE_BYTES}
 add esi,{TEMPLATES:#x}
 imul edi,edx,{TEMPLATE_BYTES}
 add edi,{TEMPLATES:#x}
 mov ecx,{TEMPLATE_BYTES // 4}
 rep movsd
kept:
 inc edx
 jmp next
dropped:
 inc dword ptr [{STATE + 4:#x}]
next:
 inc ebx
 cmp ebx,[{B + 24:#x}]
 jb row
 cmp edx,[{B + 24:#x}]
 je done
 inc dword ptr [{STATE:#x}]
 mov [{B + 24:#x}],edx
 mov [{B + 84:#x}],edx
done:
 popad
 mov dword ptr [{B:#x}],3
 jmp {COMMITTED:#x}
'''


def build(address):
    machine, labels = emitter.assemble(source(), address, 'check')
    if len(machine) > hotfix.PAGE:
        raise ValueError('One native page required')
    return machine + bytes(hotfix.PAGE - len(machine)), labels


def _append(raw):
    verify(raw)                                     # also refuses a second application
    machine, labels = build(hotfix.next_page_address(raw))
    jump = lambda site, label, width: (site, b'\xe9' + hotfix.rel32(site, labels[label]) + b'\x90' * (width - 5))
    return hotfix.append_page(raw, machine, [(KEEP_DEAD, b'\x90' * len(JLE)), jump(CHECK, 'check', len(STATE_2)),
                                             jump(COMMIT, 'commit', len(STATE_3)),
                                             (STEP, b'\xe8' + hotfix.rel32(STEP, labels['watch']))])
