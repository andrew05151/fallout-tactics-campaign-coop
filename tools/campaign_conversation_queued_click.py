"""Alpha 4 layer: an NPC click that was already queued when the shared conversation opened does not open it again after it closed
(the conversational remainder of review finding N1; layer ``campaign_barter_queued_click`` covers direct clicks into barter).

Cause.  A click on an NPC is the 27-byte actor order of type ``0x17`` appended to the Client's queue and executed on both games by the
order loop.  With network latency a second click can be appended before the first one's conversation window appears.  That order
executes after the conversation and the stock interaction speaks to the NPC again: an ordinary, admitted second session.

The correction is layer N1's own mechanism, with the same skip rule, marker order, slot table, bound and resets; only the moment of
arming and the test for "the session has ended" are new:

* **Arm** at the one success tail of each shared conversation admission (``inc dword [D+0x3c]`` of the four phase pages: Bunker
  conversations, recruitment, services, conversational barter, the T01-T04 merchant conversations that borrow the Bunker path, and
  the three mission-dialogue records).  Both games run it in the same tick: from here both skip a ``0x17`` order of that actor for
  that NPC until the marker runs.
* **Marker**: only the game whose own player started the conversation (``D+0xac``) remembers it in ``P``.  At the World update head,
  once the record is idle, replaced, or retired (presented, no longer held and no window up), the slot's marker is handed to layer
  N1's sender (``N+96``), which appends it behind every click made while the conversation was running.  A click made after that
  passes.  A conversation that goes on into barter or recruitment still holds or shows a window, so the marker waits for its end.
* **Lifecycle**: a ``P`` entry is valid only while its slot still names the same World, actor and NPC; the global runtime reset (New,
  Join, Load) and transitions clear ``P`` along with the slots.

``P`` (``0xf00500``, zero-filled scratch, 128 bytes): four entries of 16 bytes, parallel to N1's slots (+0 dialogue record, 0 free;
+4 admission count ``D+0x104``; +8 actor entity index; +12 NPC handle); +64 conversations armed, +68 markers handed to the sender,
+72 entries dropped (slot taken over or cleared).
"""
import struct

from tools import campaign_barter_queued_click as queued
from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_hotfix_layer as hotfix
from tools.campaign_session_lifecycle import offset

WORLD, GAME = queued.WORLD, queued.GAME
N, SLOTS, SLOT_BYTES, N_PENDING = queued.N, queued.SLOTS, queued.SLOT_BYTES, queued.PENDING
HEAD, RESET = queued.HEAD, queued.RESET
P = 0xf00500
ARMED, HANDED, DROPPED = (P + SLOTS * SLOT_BYTES + 4 * n for n in range(3))
RECORD_BYTES = 128
# record -> its admission success tail: inc dword [D+0x3c], followed by popa ; popf ; jmp
TAILS = {0x945000: 0x944288, 0xa45000: 0x155615a, 0xb45000: 0x15bc15a, 0xc45000: 0x15d915a}
D_ACTOR, D_NPC, D_HOLD, D_INITIATOR, D_ADMISSIONS = 0x0c, 0x10, 0x58, 0xac, 0x104
GAME_WINDOW = 0x136
HOOK_SPANS = tuple((site, 6) for site in TAILS.values()) + ((HEAD, 6), (RESET, 5))


def verify(raw):
    for d, site in TAILS.items():
        expected = b'\xff\x05' + struct.pack('<I', d + 0x3c) + b'\x61\x9d\xe9'
        at = offset(raw, site, len(expected))
        if raw[at:at + len(expected)] != expected:
            raise ValueError(f'Exact conversation admission tail required for {d:#x}')       # also refuses a second application
    at = offset(raw, HEAD, 6)
    if raw[at] != 0xe9 or raw[at + 5] != 0x90:
        raise ValueError('Exact earlier World update head route required')
    at = offset(raw, RESET, 5)
    if raw[at] != 0xe8:
        raise ValueError('Exact earlier runtime reset call required')
    head, reset = hotfix.jump_target(raw, HEAD), hotfix.jump_target(raw, RESET)
    # the head, reset and order-dispatch routes must still lead to layer N1's page: this layer hands its markers to that page's
    # sender, and that page's dispatch skips for these slots
    dispatch = hotfix.jump_target(raw, queued.DISPATCH)
    if head < 0x1000000 or len({head & ~0xfff, reset & ~0xfff, dispatch & ~0xfff}) != 1:
        raise ValueError('Exact queued click page at the head, reset and dispatch routes required')
    transition = queued.transition_jump(raw, reset)
    return dict(head=head, reset=reset, transition=hotfix.jump_target(raw, transition)), transition


def source(previous):
    clear = ''.join(f' mov dword ptr [{P + SLOT_BYTES * n:#x}],0\n' for n in range(SLOTS))
    text = f'''.intel_syntax noprefix
.section .text,"ax"
.global {','.join(f'arm_{n}' for n in range(len(TAILS)))}, head, crossing, reset
'''
    for n, (d, site) in enumerate(TAILS.items()):
        text += f'''
# ---- the admission success tail of record {d:#x} (both games, same tick) ----
arm_{n}:
 pushfd
 pushad
 cld
 mov esi,{d:#x}
 call arm
 popad
 popfd
 inc dword ptr [{d + 0x3c:#x}]
 jmp {site + 6:#x}
'''
    text += f'''
# ESI = the dialogue record.  Take a slot of N1's table for (World, actor entity index, NPC handle), as N1's own arm does.
arm:
 mov edi,[esi+4]
 mov eax,[esi+{D_ACTOR:#x}]
 shr eax,16
 mov ebx,[esi+{D_NPC:#x}]
 mov edx,{N:#x}
 mov ecx,{SLOTS}
arm_same:
 cmp [edx],edi
 jne arm_same_next
 cmp [edx+4],eax
 jne arm_same_next
 cmp [edx+8],ebx
 je arm_take
arm_same_next:
 add edx,{SLOT_BYTES}
 dec ecx
 jnz arm_same
 mov edx,{N:#x}
 mov ecx,{SLOTS}
arm_free:
 cmp [edx],edi
 jne arm_take
 add edx,{SLOT_BYTES}
 dec ecx
 jnz arm_free
 mov edx,{N:#x}
arm_take:
 mov [edx],edi
 mov [edx+4],eax
 mov [edx+8],ebx
 mov dword ptr [edx+12],0
 inc dword ptr [{ARMED:#x}]
 mov ecx,edx
 sub ecx,{N:#x}
 mov ebp,ecx
 shr ebp,2
 mov dword ptr [ebp+{N_PENDING:#x}],0
 mov dword ptr [ecx+{P:#x}],0
 # the marker is this game's to send only when its own player started the conversation
 cmp dword ptr [esi+{D_INITIATOR:#x}],1
 jne arm_out
 mov [ecx+{P + 8:#x}],eax
 mov [ecx+{P + 12:#x}],ebx
 mov eax,[esi+{D_ADMISSIONS:#x}]
 mov [ecx+{P + 4:#x}],eax
 mov [ecx+{P:#x}],esi
arm_out:
 ret

# ---- World update head (ESI = the World), every frame: hand the marker of a conversation that has ended to N1's sender ----
head:
 pushfd
 pushad
 cld
 xor ebp,ebp
head_entry:
 mov edi,ebp
 shl edi,4
 mov ebx,[edi+{P:#x}]
 test ebx,ebx
 jz head_next
 cmp [edi+{N:#x}],esi
 jne head_drop
 mov eax,[edi+{P + 8:#x}]
 cmp [edi+{N + 4:#x}],eax
 jne head_drop
 mov eax,[edi+{P + 12:#x}]
 cmp [edi+{N + 8:#x}],eax
 jne head_drop
 cmp dword ptr [ebx],0
 je head_ended
 mov eax,[edi+{P + 4:#x}]
 cmp [ebx+{D_ADMISSIONS:#x}],eax
 jne head_ended
 # presented, no longer held, and neither the speech window nor one it led to is up
 cmp dword ptr [ebx],2
 jne head_next
 cmp dword ptr [ebx+{D_HOLD:#x}],0
 jne head_next
 mov eax,[{GAME:#x}]
 test eax,eax
 jz head_next
 cmp [ebx+8],eax
 jne head_ended
 cmp dword ptr [eax+{GAME_WINDOW:#x}],0
 jne head_next
head_ended:
 cmp dword ptr [ebp*4+{N_PENDING:#x}],0
 jne head_drop
 mov dword ptr [ebp*4+{N_PENDING:#x}],0xffffffff
 inc dword ptr [{HANDED:#x}]
 mov dword ptr [edi+{P:#x}],0
 jmp head_next
head_drop:
 inc dword ptr [{DROPPED:#x}]
 mov dword ptr [edi+{P:#x}],0
head_next:
 inc ebp
 cmp ebp,{SLOTS}
 jb head_entry
 popad
 popfd
 jmp {previous['head']:#x}

# ---- the transition's jump and the global runtime reset (New, Join, Load): nothing outlives its session, then the previous route ----
crossing:
{clear} jmp {previous['transition']:#x}
reset:
{clear} jmp {previous['reset']:#x}
'''
    return text


def build(address, previous):
    machine, labels = emitter.assemble(source(previous), address, 'arm_0')
    if len(machine) > hotfix.PAGE:
        raise ValueError(f'Bounded conversation click page exceeded ({len(machine)})')
    return machine + bytes(hotfix.PAGE - len(machine)), labels


def plan(raw):
    previous, transition = verify(raw)
    machine, labels = build(hotfix.next_page_address(raw), previous)
    patches = [(site, b'\xe9' + hotfix.rel32(site, labels[f'arm_{n}']) + b'\x90') for n, site in enumerate(TAILS.values())]
    patches += [(HEAD, b'\xe9' + hotfix.rel32(HEAD, labels['head']) + b'\x90'),
                (RESET, b'\xe8' + hotfix.rel32(RESET, labels['reset'])),
                (transition, b'\xe9' + hotfix.rel32(transition, labels['crossing']))]
    return machine, patches


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)
