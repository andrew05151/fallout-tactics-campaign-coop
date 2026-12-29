"""TEST BRANCH layer: leave a named special for later while the party is on a mission-return world map (Opus
``poc/alpha4/ALPHA4_OPUS_RETURN_SPECIAL_REPORT.md``; completes ``campaign_return_encounter_guard``).

Native (2026-11-29): a named special chosen on that map was recorded (a ``Visited`` location without a cached World)
before the guard refused it, and the launcher then rightly refused the return to the Bunker.  The stock code records and
consumes a special only after picking it, so the pick itself is declined:

A. At the travel check, "is this special available here?" answers no for an authored or landscape special on the
   qualified Host mission-return map.  The stock caller clears the pick and travel simply goes on.
B. Backstop at the roll: a special that still got there is dropped with the game's own decline fields, before the
   location record and without removing it from the pending pool.

Nothing is recorded or consumed, so the special can happen after the party next leaves a Bunker.  Other contexts, the
Guest, single player and competitive multiplayer run the stock code.
"""
import struct
from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_hotfix_layer as hotfix
from tools.campaign_session_lifecycle import offset

COOP, CONTEXT, A = 0x948000, 0xd02000, 0x1561000
AVAIL_SITE, AVAIL_OLD = 0x6bb032, bytes.fromhex('e849fcffff')            # call 0x6bac80 (special still available here?)
AVAILABLE = 0x6bac80
ROLL_SITE, ROLL_OLD = 0x6bcbe1, bytes.fromhex('3bc3' '0f8448010000')    # cmp eax,ebx ; je 0x6bcd31 (eax = [map+0x116])
ROLL_RANDOM, ROLL_SPECIAL, ROLL_DONE = 0x6bcd31, 0x6bcbe9, 0x6bce38
CONTEXT_BYTES = {
    0x6bb026: bytes.fromhex('8bce' '8d0450' '50' '898616010000'),        # mov ecx,esi ; lea eax,[eax+edx*2] ; push eax ; mov [esi+0x116],eax
    0x6bb037: bytes.fromhex('84c0' '750f' 'c78616010000' '00000000' 'e937050000'),  # test al,al ; jne ; mov [esi+0x116],0 ; jmp 0x6bb581
    0x6bcbe9: bytes.fromhex('3858' '24'),                               # cmp [eax+0x24],bl
    0x6bcde3: bytes.fromhex('c68601010000' '01' '899e1a010000'),        # stock decline: mov byte [esi+0x101],1 ; mov [esi+0x11a],ebx
}
HOOK_SPANS = ((AVAIL_SITE, len(AVAIL_OLD)), (ROLL_SITE, len(ROLL_OLD)))


def verify(raw):
    for address, expected in ((AVAIL_SITE, AVAIL_OLD), (ROLL_SITE, ROLL_OLD), *CONTEXT_BYTES.items()):
        at = offset(raw, address, len(expected))
        if raw[at:at + len(expected)] != expected:
            raise ValueError(f'Exact native bytes required at {address:#x}')


def source():
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global available,roll
# EAX=1 (ZF clear) on the live co-op Host mission-return map whose world window is EDX.
qualified:
 xor eax,eax
 cmp dword ptr [{COOP:#x}],1
 jne q_done
 cmp dword ptr [{CONTEXT:#x}],2
 jb q_done
 cmp dword ptr [{CONTEXT:#x}],3
 ja q_done
 cmp dword ptr [{A:#x}],2
 jne q_done
 cmp dword ptr [{A+4:#x}],1
 jne q_done
 cmp edx,[{A+16:#x}]
 jne q_done
 inc eax
q_done:
 test eax,eax
 ret

# Replaces CALL 0x6bac80 (thiscall, one argument, RET 4): ECX = world window, [esp+4] = the pool entry.
# A named special (+0x24 authored, +0x25 landscape) is "not available here": the stock caller clears [map+0x116]
# and leaves the travel check; travel continues, nothing is inserted or erased.
available:
 push edx
 mov edx,ecx
 call qualified
 pop edx
 jz {AVAILABLE:#x}
 mov eax,[esp+4]
 test eax,eax
 jz {AVAILABLE:#x}
 cmp byte ptr [eax+0x24],0
 jne defer_entry
 cmp byte ptr [eax+0x25],0
 je {AVAILABLE:#x}
defer_entry:
 xor eax,eax
 ret 4

# Replaces CMP EAX,EBX ; JE 0x6bcd31 at the roll (EAX = [map+0x116], EBX = 0, ESI = world window).  Backstop for a
# pending named special that reached the roll anyway (e.g. the test-only forced pick): the stock decline fields,
# and the pending pointer cleared without erasing the pool entry, before the location insert at 0x6bcc72.
roll:
 test eax,eax
 jz {ROLL_RANDOM:#x}
 push eax
 push edx
 mov edx,esi
 call qualified
 pop edx
 pop eax
 jz {ROLL_SPECIAL:#x}
 cmp byte ptr [eax+0x24],0
 jne defer_roll
 cmp byte ptr [eax+0x25],0
 je {ROLL_SPECIAL:#x}
defer_roll:
 mov dword ptr [esi+0x116],0
 mov byte ptr [esi+0x101],1
 mov dword ptr [esi+0x11a],0
 jmp {ROLL_DONE:#x}
'''


def build(address):
    machine, labels = emitter.assemble(source(), address, 'available')
    if len(machine) > hotfix.PAGE:
        raise ValueError('Bounded page exceeded')
    return machine + bytes(hotfix.PAGE - len(machine)), labels


def plan(raw):
    verify(raw)
    machine, labels = build(hotfix.next_page_address(raw))
    patches = [(AVAIL_SITE, b'\xe8' + hotfix.rel32(AVAIL_SITE, labels['available'])),
               (ROLL_SITE, b'\xe9' + hotfix.rel32(ROLL_SITE, labels['roll']) + b'\x90' * 3)]
    return machine, patches


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)
