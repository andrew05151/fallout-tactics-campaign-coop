"""Alpha 4 layer (Sol review, phase 1 finding 1): a co-op world-map Save accepts only names Co-op Load can open.

The launcher opens a save by a plain name (letter or digit first; letters, digits, space, ``_ . -``; at most 95
characters with ``.sav``).  The map Save admitted any name, so a file such as one with an accented letter was written and
could never be loaded.  On the co-op world map such a name is now refused by the earlier Save guard (the original
"Failed to save file" message).  Everything else continues into the map Save page unchanged.
"""
import struct

from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_hotfix_layer as hotfix
from tools import campaign_map_manual_save as save
from tools.campaign_session_lifecycle import offset

HOOK_SPANS = save.HOOK_SPANS
LONGEST, SHORTEST = 95, 5


def verify(raw):
    """(the map Save route, the guard it continues into when it does not admit a write)."""
    route = hotfix.jump_target(raw, save.SITE)
    page = route & ~(hotfix.PAGE - 1)
    body = raw[offset(raw, page, hotfix.PAGE):][:hotfix.PAGE]
    found = [i for i in range(len(body) - 7) if body[i:i + 3] == b'\x61\x9d\xe9']      # popad ; popfd ; jmp prior
    if len(found) != 1:
        raise ValueError('Exact map Save page required')
    previous = page + found[0] + 7 + struct.unpack_from('<i', body, found[0] + 3)[0]
    built, labels = save.build(page, previous)
    # campaign_mission_return_encounters widened the page's ten-byte context comparison in place
    changed = [i for i in range(hotfix.PAGE) if built[i] != body[i]]
    if labels['route'] != route or changed and changed[-1] - changed[0] >= 10:
        raise ValueError('Exact map Save page required')
    return route, previous


def source(route, previous):
    suffix = ''.join(f''' movzx eax,word ptr [edi+ecx*2-{8 - 2 * i}]
{'' if c == '.' else ' or eax,0x20' + chr(10)} cmp eax,{ord(c)}
 jne bad
''' for i, c in enumerate('.sav'))
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global names
# Entered by the chooser's call: ECX = writer object, [esp+4] = the chosen name String.
names:
 pushfd
 pushad
 cld
 cmp dword ptr [{save.COOP:#x}],1
 jne fine
 cmp dword ptr [{save.FLOW + 4:#x}],1
 jne fine
 mov ebp,[{save.MANAGER:#x}]
 test ebp,ebp
 jz fine
 cmp [esp+24],ebp
 jne fine
 cmp dword ptr [ebp+0x14],0
 jne fine
 mov esi,[esp+40]
 test esi,esi
 jz fine
 mov esi,[esi]
 test esi,esi
 jz fine
 mov ecx,[esi-4]
 test ecx,ecx
 jz fine
 cmp ecx,{save.NAME_CHARS}
 ja fine
 mov edi,esi
 mov eax,esi
 mov edx,ecx
base_scan:
 cmp word ptr [eax],0x2f
 je base_here
 cmp word ptr [eax],0x5c
 jne base_next
base_here:
 lea edi,[eax+2]
base_next:
 add eax,2
 dec edx
 jnz base_scan
 # EDI = base name, ECX = its length
 lea ecx,[esi+ecx*2]
 sub ecx,edi
 shr ecx,1
 cmp ecx,{SHORTEST}
 jb bad
 cmp ecx,{LONGEST}
 ja bad
{suffix} xor edx,edx
each:
 movzx eax,word ptr [edi+edx*2]
 cmp eax,0x30
 jb punct
 cmp eax,0x39
 jbe good
 mov ebx,eax
 or ebx,0x20
 cmp ebx,0x61
 jb punct
 cmp ebx,0x7a
 jbe good
punct:
 test edx,edx
 jz bad
 cmp eax,0x20
 je good
 cmp eax,0x5f
 je good
 cmp eax,0x2e
 je good
 cmp eax,0x2d
 jne bad
good:
 inc edx
 lea eax,[edx+4]
 cmp eax,ecx
 jb each
fine:
 popad
 popfd
 jmp {route:#x}
bad:
 popad
 popfd
 jmp {previous:#x}
'''


def build(address, route, previous):
    machine, labels = emitter.assemble(source(route, previous), address, 'names')
    if len(machine) > hotfix.PAGE:
        raise ValueError('Bounded page exceeded')
    return machine + bytes(hotfix.PAGE - len(machine)), labels


def plan(raw):
    route, previous = verify(raw)
    machine, labels = build(hotfix.next_page_address(raw), route, previous)
    return machine, [(save.SITE, b'\xe8' + hotfix.rel32(save.SITE, labels['names']))]


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)
