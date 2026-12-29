"""TEST BRANCH layer: refuse encounters on a mission-return world map instead of stranding both players (Opus
investigation ``poc/alpha4/ALPHA4_OPUS_RETURN_ENCOUNTER_REPORT.md``).

Defect (ours, since co-op encounters first shipped; observed natively 2026-11-29): after a mission's ending the world map
keeps unified context 2 or 3, and the co-op map admission handles only contexts 1, 4 and 0.  A chosen encounter then ran
as a stock selection: the Host fell back to the main menu and the Guest waited for a room that never appeared.

INTERIM rule: on a live Host mission-return map, every selection other than a Bunker click is refused through the existing
refusal dialog, which resumes travel as the game's own "No" does: random and authored encounters (mode other than 1) and
arrivals at a cached mission or special World.  Every other context, and a missing precondition, take the old route.  A
refused special is consumed by the stock code, as on Bunker maps.  Playing the encounter needs a mission-return departure
record (report section 3).
"""
import struct
from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_hotfix_layer as hotfix
from tools.campaign_session_lifecycle import offset

CONTEXT, A, D = 0xd02000, 0x1561000, 0x1561050
READABLE = 0x15a286e
DISPATCH_SITE = 0x161c014
DISPATCH_OLD = bytes.fromhex('0f8537500100')                 # jne 0x1631051 (after cmp [0xd02000],4; retargeted by the cold-map layer)
ENCOUNTER_RETURN, OTHER = 0x161c01a, 0x1631051
REFUSE = 0x160d27b                                          # show_refusal (edx = message kind)
TEXT_SITE = 0x160d2c0
TEXT_OLD = bytes.fromhex('833d5410560104' '7505' 'b8a8d76001')  # cmp [D+4],4 ; jne 0x160d2ce ; mov eax,0x160d7a8
TEXT_NEXT, PATH_TEXT = 0x160d2ce, 0x160d7a8
MARKER_RETURN = 0x6ba756
KIND = 5
PREFIX = 'user/$$current$$/mission'
MESSAGE = ('Encounters cannot start on the way back from a mission in co-op yet. Your completed mission is preserved. '
           'Travel to your Bunker; encounters work again after you leave it.')
CONTEXT_BYTES = {0x161c000: bytes.fromhex('833d0020d00001' '0f844b14ffff' '833d0020d00004'),  # cmp [0xd02000],1 ; je 0x160d458 ; cmp [0xd02000],4
                 0x160d2b2: bytes.fromhex('833d5410560103' '7505' 'b844d76001')} # the kind-3 text choice before the site
HOOK_SPANS = ((DISPATCH_SITE, len(DISPATCH_OLD)), (TEXT_SITE, len(TEXT_OLD)))


def verify(raw):
    for address, expected in ((DISPATCH_SITE, DISPATCH_OLD), (TEXT_SITE, TEXT_OLD), *CONTEXT_BYTES.items()):
        at = offset(raw, address, len(expected))
        if raw[at:at + len(expected)] != expected:
            raise ValueError(f'Exact native bytes required at {address:#x}')


def source():
    prefix = ','.join(str(ord(c)) for c in PREFIX)
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global dispatch,text
# Reached by the retargeted jne at 0x161c014 (context neither 1 nor 4); registers and the
# admission frame (EBP: +36 caller, +40 &path String, +44 mode) are the original ones.  ECX (map root) is kept.
dispatch:
 cmp dword ptr [{CONTEXT:#x}],2
 jb {OTHER:#x}
 cmp dword ptr [{CONTEXT:#x}],3
 ja {OTHER:#x}
 cmp dword ptr [{A:#x}],2
 jne {OTHER:#x}
 cmp dword ptr [{A+4:#x}],1
 jne {OTHER:#x}
 cmp ecx,[{A+12:#x}]
 jne {OTHER:#x}
 cmp dword ptr [ebp+44],1
 jne refuse
 cmp dword ptr [ebp+36],{MARKER_RETURN:#x}
 jne {OTHER:#x}
 push ecx
 call mission_cache
 pop ecx
 test eax,eax
 jz {OTHER:#x}
refuse:
 mov edx,{KIND}
 jmp {REFUSE:#x}

# EAX=1 only for a bounded, terminated user/$$current$$/mission*.sav of 30 or 31 characters (ASCII case folded).
mission_cache:
 push ebx
 push esi
 mov eax,[ebp+40]
 mov edx,4
 call {READABLE:#x}
 test eax,eax
 jz cache_no
 mov eax,[ebp+40]
 mov esi,[eax]
 lea eax,[esi-4]
 mov edx,{4 + 2 * 32}
 call {READABLE:#x}
 test eax,eax
 jz cache_no
 mov ecx,[esi-4]
 cmp ecx,30
 jb cache_no
 cmp ecx,31
 ja cache_no
 cmp word ptr [esi+2*ecx],0
 jne cache_no
 xor ebx,ebx
cache_prefix:
 movzx eax,word ptr [esi+2*ebx]
 call fold
 movzx edx,byte ptr [prefix+ebx]
 cmp eax,edx
 jne cache_no
 inc ebx
 cmp ebx,{len(PREFIX)}
 jb cache_prefix
 lea esi,[esi+2*ecx-8]
 xor ebx,ebx
cache_suffix:
 movzx eax,word ptr [esi+2*ebx]
 call fold
 movzx edx,byte ptr [suffix+ebx]
 cmp eax,edx
 jne cache_no
 inc ebx
 cmp ebx,4
 jb cache_suffix
 mov eax,1
 pop esi
 pop ebx
 ret
cache_no:
 xor eax,eax
 pop esi
 pop ebx
 ret
fold:
 lea edx,[eax-0x41]
 cmp edx,25
 ja fold_done
 or eax,0x20
fold_done:
 ret

# Replaces the kind-4 text choice: kinds 1, 3 and 4 keep their texts, kind 5 is the mission-return message.
text:
 cmp dword ptr [{D+4:#x}],4
 jne text_kind
 mov eax,{PATH_TEXT:#x}
 jmp {TEXT_NEXT:#x}
text_kind:
 cmp dword ptr [{D+4:#x}],{KIND}
 jne {TEXT_NEXT:#x}
 mov eax,offset message
 jmp {TEXT_NEXT:#x}
prefix: .byte {prefix}
suffix: .byte 46,115,97,118
message: .asciz "{MESSAGE}"
'''


def build(address):
    machine, labels = emitter.assemble(source(), address, 'dispatch')
    if len(machine) > hotfix.PAGE:
        raise ValueError('Bounded page exceeded')
    return machine + bytes(hotfix.PAGE - len(machine)), labels


def plan(raw):
    verify(raw)
    machine, labels = build(hotfix.next_page_address(raw))
    patches = [(DISPATCH_SITE, b'\x0f\x85' + struct.pack('<i', labels['dispatch'] - (DISPATCH_SITE + 6))),
               (TEXT_SITE, b'\xe9' + hotfix.rel32(TEXT_SITE, labels['text']) + b'\x90' * (len(TEXT_OLD) - 5))]
    return machine, patches


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)
