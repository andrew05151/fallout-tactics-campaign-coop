"""M10-M15 preparation layer for Newton's escorted Elders: extraction speech closes, a full squad can escort.

M15's original script moves a Reaver Elder onto the Host's controller (one at a time) until he is extracted.  The emitted
party check (``campaign_runtime_roster``, 0x1554000, already vehicle-aware) refuses more than six Actors, per player and
for both together, so with six soldiers every runtime party consumer refused as soon as the Elder joined (found natively,
following a Sol High review finding).

1. The party check accepts ten.  It keeps its seen identities in a six-entry stack array, so its frame grows from 0x40 to
   0x60 bytes and its mode word moves from +0x38 to +0x50; all edits keep their length.
2. The four emitted Save gates keep the old bound.  The saved-roster reply and the native join each hold six rows, shared
   by every mission, and a save with a seventh owned Actor could not be loaded.  Each gate now calls ``saveable``: the
   party check, then at most six owned Actors in the World (the join's own rule), and (Neon final review H4) no escorted
   Elder on a player controller at all.  A saved Elder became a row of the loaded cohort; the script later moves him to
   controller 33, so the completion checkpoint's exact-cohort test (``campaign_checkpoint`` ``observe_loaded_roster``)
   refused the mission's end for ever.  With six soldiers the seventh-Actor bound already refused that save; with five or
   fewer it passed.  The Elder is the Actor whose unit tag (``Actor+0x1a1``, the wide string the Warrior rule reads too)
   is ``Elder A``..``Elder D``, the names the original script and the saved record use.  SAVE GAME is therefore greyed
   from the moment an Elder joins until his exit-zone trigger hands him to controller 33, whatever the squad size.
   Widening Load itself is left to integration.
3. The story-mission speech closes after the speaker is handed away.  Before the Host closes, the shared speech waits for
   the speaker's selection bit (``Actor+0xb2``, 0x40) to be what it was when the speech opened.  The Host selects an Elder
   to walk him to the extraction zone; the original speech there moves him to his own controller, which deselects him, so
   the bit never returned and both games stayed held (found natively; the earlier passing check placed an unselected
   Elder in the zone).  A speaker who is no longer selected and no longer belongs to either player now counts as
   restored.  Only the story-mission (router context 3) check changes.
"""
from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_hotfix_layer as hotfix
from tools.campaign_session_lifecycle import offset

ENTRY = 0x1554000
READABLE = 0x15543a7
LIMIT = 10
SAVE_LIMIT = 6                                  # saved rows and the native join's owned-Actor rows
FRAME, MODE = 0x60, 0x50
PER_PLAYER_JUMP = 0x1554128                     # into the vehicle-aware per-player count helper
PER_PLAYER = 0x1672280                          # that helper's ``cmp eax,6`` (helper + 16): a patched site, so a hook span
TAG = 0x1a1                                     # Actor: unit tag, a wide string (length dword before the characters)
TOTAL = 0x155413a                               # cmp eax, 6  (both players together)
SAVE_GATES = (0x155f41b, 0x15b944a, 0x16105df, 0x1651707)       # each: call party check ; walk the World's slots
GATE_TAIL = bytes.fromhex('85c074798b9d430700008bbd47070000')   # test ; jz ; mov ebx,[ebp+743] ; mov edi,[ebp+747]
CLOSE = 0x15d9533                               # context-3 speech close check, EAX = speaker Actor
CLOSE_PASS, CLOSE_WAIT = 0x15d9547, 0x15d9557
OPENED = 0xc45044                               # the speaker's flag byte as the speech found it
CLOSE_OLD = bytes.fromhex('0fb680b2000000' '33054450c400' 'a940000000' '7510')


def sites(raw):
    """(virtual address, expected bytes, new bytes) inside the party check and the vehicle helper it jumps to."""
    helper = hotfix.jump_target(raw, PER_PLAYER_JUMP)
    per_player = helper + 16                    # call ; mov ecx,[esi+0x4f] ; mov eax,ecx ; sub eax,[vehicles] ; cmp eax,6
    if per_player != PER_PLAYER:
        raise ValueError('Registered vehicle-aware per-player site required')
    at = offset(raw, helper + 5, 11)
    if raw[at:at + 7] != bytes.fromhex('8b4e4f89c82b05'):
        raise ValueError('Exact vehicle-aware per-player party count required')
    rows = [(per_player, '83f806', f'83f8{LIMIT:02x}'), (TOTAL, '83f806', f'83f8{LIMIT:02x}')]
    rows += [(va, '83ec40', f'83ec{FRAME:02x}') for va in (0x1554002, 0x1554018)]
    rows += [(0x155429d, '83c440', f'83c4{FRAME:02x}'),
             (0x1554299, '8944245c', f'894424{FRAME + 28:02x}'),              # result into the saved EAX
             (0x155400c, 'c744243800000000', f'c74424{MODE:02x}00000000'),    # mode = validate
             (0x155401e, 'c744243801000000', f'c74424{MODE:02x}01000000'),    # mode = resolve
             (0x155428a, '837c243800', f'837c24{MODE:02x}00')]
    return [(va, bytes.fromhex(old), bytes.fromhex(new)) for va, old, new in rows]


def elder_check():
    """Inside ``saveable`` at ``owned`` (ESI = an Actor of controller 1 or 38 whose 0x285 bytes are readable): refuse for ``Elder A``..``Elder D``."""
    return f''' mov edx,[esi+{TAG:#x}]
 test edx,edx
 jz next
 lea eax,[edx-4]
 push edx
 mov edx,18
 call {READABLE:#x}
 pop edx
 test eax,eax
 jz refuse
 cmp dword ptr [edx-4],7
 jne next
 cmp dword ptr [edx],0x6c0045
 jne next
 cmp dword ptr [edx+4],0x650064
 jne next
 cmp dword ptr [edx+8],0x200072
 jne next
 movzx eax,word ptr [edx+12]
 sub eax,0x41
 cmp eax,3
 jbe refuse
'''


def source():
    """``saveable(EBP=World) -> EAX``: every other register and the flags are preserved, as by the party check."""
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global saveable,closed
saveable:
 pushfd
 pushad
 call {ENTRY:#x}
 test eax,eax
 jz done
 xor edi,edi
 mov ebx,[ebp+0x743]
slot:
 cmp ebx,[ebp+0x747]
 jae counted
 mov esi,[ebx]
 test esi,esi
 jz next
 mov eax,esi
 mov edx,4
 call {READABLE:#x}
 test eax,eax
 jz refuse
 cmp dword ptr [esi],0x80c1d0
 jne next
 mov eax,esi
 mov edx,0x285
 call {READABLE:#x}
 test eax,eax
 jz refuse
 cmp dword ptr [esi+0x163],1
 je owned
 cmp dword ptr [esi+0x163],38
 jne next
owned:
 inc edi
{elder_check()}next:
 add ebx,8
 jmp slot
counted:
 cmp edi,{SAVE_LIMIT}
 ja refuse
 mov eax,1
 jmp done
refuse:
 xor eax,eax
done:
 mov [esp+28],eax
 popad
 popfd
 ret

# EAX = speaker.  Replaces "his selection bit equals the opening one".
closed:
 test byte ptr [eax+0xb2],0x40
 jnz selected
 test byte ptr [{OPENED:#x}],0x40
 jz {CLOSE_PASS:#x}
 cmp dword ptr [eax+0x163],1
 je {CLOSE_WAIT:#x}
 cmp dword ptr [eax+0x163],38
 je {CLOSE_WAIT:#x}
 jmp {CLOSE_PASS:#x}
selected:
 test byte ptr [{OPENED:#x}],0x40
 jnz {CLOSE_PASS:#x}
 jmp {CLOSE_WAIT:#x}
'''


def build(address):
    machine, labels = emitter.assemble(source(), address, 'saveable')
    if len(machine) > hotfix.PAGE:
        raise ValueError('Bounded page exceeded')
    return machine + bytes(hotfix.PAGE - len(machine)), labels


HOOK_SPANS = ((0x1554002, 3), (0x155400c, 8), (0x1554018, 3), (0x155401e, 8), (PER_PLAYER, 3), (TOTAL, 3), (0x155428a, 5),
              (0x1554299, 4), (0x155429d, 3), (CLOSE, len(CLOSE_OLD))) + tuple((va, 5) for va in SAVE_GATES)


def plan(raw):
    patches = []
    for va, old, new in sites(raw):
        at = offset(raw, va, len(old))
        if raw[at:at + len(old)] != old or len(old) != len(new):
            raise ValueError('Exact six-Actor party check required')
        patches.append((va, new))
    machine, labels = build(hotfix.next_page_address(raw))
    for va in SAVE_GATES:
        at = offset(raw, va, 5 + len(GATE_TAIL))
        if raw[at] != 0xe8 or hotfix.jump_target(raw, va) != ENTRY or raw[at + 5:at + 5 + len(GATE_TAIL)] != GATE_TAIL:
            raise ValueError('Exact emitted Save gate required')
        patches.append((va, b'\xe8' + hotfix.rel32(va, labels['saveable'])))
    at = offset(raw, CLOSE, len(CLOSE_OLD))
    if raw[at:at + len(CLOSE_OLD)] != CLOSE_OLD:
        raise ValueError('Exact story speech close check required')
    patches.append((CLOSE, b'\xe9' + hotfix.rel32(CLOSE, labels['closed']) + b'\x90' * (len(CLOSE_OLD) - 5)))
    return machine, patches


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)
