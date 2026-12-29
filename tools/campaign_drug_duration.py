"""V1.2: in co-op a drug lasts as long as in single player.

The original has one function for the length of every drug effect, after-effect and addiction (``0x5c5b50``, four callers).  Single
player reads the item's number as hours (20 minutes of World time each) or minutes, as the item says.  In a multiplayer World it
reads every number as minutes and then holds the result between 90 and 240 seconds, a rule for short matches: in co-op a Buffout or a
Mentats was gone after a few minutes, and so was its after-effect.

Both questions to the World's multiplayer flag in that function now answer no in co-op.  Nothing else reads this answer.  Competitive
multiplayer and single player are unchanged.  The function runs on both games in the tick of the replicated order and draws nothing at
random; the end of an effect is a World time stored with the soldier, as before.
"""
from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_hotfix_layer as hotfix
from tools.campaign_session_lifecycle import offset

COOP, WORLD, MULTIPLAYER = 0x948000, 0x8bc564, 0x7c9
DURATION = 0x5c5b50                                            # stdcall (effect), EDX:EAX = milliseconds of World time
UNIT, UNIT_OLD = 0x5c5bbd, bytes.fromhex('8a88c9070000')       # mov cl,[eax+0x7c9]   (hours, but multiplayer: minutes)
CLAMP, CLAMP_OLD = 0x5c5c50, bytes.fromhex('8a99c9070000')     # mov bl,[ecx+0x7c9]   (multiplayer: 90 to 240 seconds)
HOOK_SPANS = ((UNIT, 6), (CLAMP, 6))
CONTEXT_BYTES = {
    0x5c5bb8: bytes.fromhex('a164c58b00'),                     # mov eax,[World]
    0x5c5bc3: bytes.fromhex('84c97504' '32db'),                # test cl,cl ; jne minutes ; xor bl,bl   (hours)
    0x5c5c41: bytes.fromhex('8b0d64c58b00' '5e'),              # mov ecx,[World] ; pop esi
    0x5c5c48: bytes.fromhex('89442404' '89542408'),            # the result, as EAX:EDX are left
    0x5c5c56: bytes.fromhex('84db' '5b' '7457'),               # test bl,bl ; pop ebx ; je done
}


def verify(raw):
    for address, expected in ((UNIT, UNIT_OLD), (CLAMP, CLAMP_OLD), *CONTEXT_BYTES.items()):
        at = offset(raw, address, len(expected))
        if raw[at:at + len(expected)] != expected:
            raise ValueError(f'Exact drug duration bytes required at {address:#x}')


def source():
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global unit,clamp

# both returns test the byte again, so the flags are free
unit:
 mov cl,byte ptr [eax+{MULTIPLAYER:#x}]
 cmp dword ptr [{COOP:#x}],1
 jne unit_done
 xor cl,cl
unit_done:
 jmp {UNIT + 6:#x}

clamp:
 mov bl,byte ptr [ecx+{MULTIPLAYER:#x}]
 cmp dword ptr [{COOP:#x}],1
 jne clamp_done
 xor bl,bl
clamp_done:
 jmp {CLAMP + 6:#x}
'''


def build(address):
    machine, labels = emitter.assemble(source(), address, 'unit')
    if len(machine) > hotfix.PAGE:
        raise ValueError('Bounded drug duration page exceeded')
    return machine + bytes(hotfix.PAGE - len(machine)), labels


def plan(raw):
    verify(raw)
    machine, labels = build(hotfix.next_page_address(raw))
    patches = [(site, (b'\xe9' + hotfix.rel32(site, labels[label])).ljust(6, b'\x90')) for site, label in ((UNIT, 'unit'), (CLAMP, 'clamp'))]
    return machine, patches


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)
