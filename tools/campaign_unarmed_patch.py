"""Private MP22 initialization repair using the original Actor unarmed builder.

Runs in the script dispatcher on both simulations, before applying an original
campaign variable. Only the three original soldiers in the pinned MP22 image
qualify. No item templates, stat tiers, RNG calls or equipment are invented.
"""
from functools import lru_cache
import hashlib
from pathlib import Path
import struct
import subprocess
import tempfile

from tools import campaign_debrief_patch as previous

SOURCE_SHA = previous.TARGET_SHA
ADDRESS, RAW_OFFSET = 0x920000, 0x51c000
HOOK = 0x67ee30
DISPLACED = bytes.fromhex('8b510b8d410b')

ASM = r'''.intel_syntax noprefix
.section .text,"ax"
.global initialize
initialize:
 pushfd
 pushad
 cmp byte ptr [ecx+0x13],1
 jne finished
 mov eax,[0x8bc564]
 mov edx,0x800
 call readable
 test eax,eax
 jz finished
 mov ebp,[0x8bc564]
 cmp byte ptr [ebp+0x7c9],1
 jne finished
 mov eax,[0x8bc384]
 mov edx,0x110
 call readable
 test eax,eax
 jz finished
 mov eax,[0x8bc384]
 cmp dword ptr [eax],0x801ac8
 jne finished
 mov esi,[ebp+0x743]
 mov edx,[ebp+0x747]
 sub edx,esi
 jc finished
 cmp edx,1308*8
 jb finished
 cmp edx,65536*8
 ja finished
 test edx,7
 jnz finished
 mov eax,esi
 call readable
 test eax,eax
 jz finished
 # Validate all three objects before any native allocation occurs.
 mov ecx,656
 mov ebx,0x02900016
 call actor
 test eax,eax
 jz finished
 mov ecx,659
 mov ebx,0x02930012
 call actor
 test eax,eax
 jz finished
 mov ecx,1307
 mov ebx,0x051b0000
 call actor
 test eax,eax
 jz finished
 # Stable entity-slot order on both peers; never run from local UI painting.
 mov ecx,[esi+656*8]
 call rebuild_missing
 # Native entity creation can grow and replace the registry allocation.
 mov esi,[ebp+0x743]
 mov ecx,[esi+659*8]
 call rebuild_missing
 mov esi,[ebp+0x743]
 mov ecx,[esi+1307*8]
 call rebuild_missing
finished:
 popad
 popfd
 mov edx,[ecx+0x0b]
 lea eax,[ecx+0x0b]
 jmp 0x67ee36

actor:
 push ecx
 mov eax,[esi+ecx*8]
 mov edx,0x1100
 call readable
 test eax,eax
 jz actor_return
 mov ecx,[esp]
 mov eax,[esi+ecx*8]
 cmp dword ptr [eax],0x80c1d0
 jne actor_bad
 cmp [eax+0x146],ebx
 jne actor_bad
 mov edx,ebx
 and edx,0xffff
 cmp word ptr [esi+ecx*8+6],dx
 jne actor_bad
 cmp dword ptr [eax+0x163],1
 je actor_good
 cmp dword ptr [eax+0x163],38
 jne actor_bad
actor_good:
 mov eax,1
 jmp actor_return
actor_bad:
 xor eax,eax
actor_return:
 pop ecx
 ret

rebuild_missing:
 cmp dword ptr [ecx+0xf9e],0
 je rebuild
 cmp dword ptr [ecx+0xfa6],0
 jne rebuilt
rebuild:
 pushad
 call 0x54f4e0
 popad
rebuilt:
 ret

readable:
 push ecx
 push edx
 cmp eax,0x10000
 jb unreadable
 mov ecx,eax
 add ecx,edx
 jc unreadable
 push edx
 push eax
 call [0x7fc13c]
 test eax,eax
 sete al
 movzx eax,al
 pop edx
 pop ecx
 ret
unreadable:
 xor eax,eax
 pop edx
 pop ecx
 ret
'''


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


@lru_cache(maxsize=1)
def code():
    with tempfile.TemporaryDirectory(prefix='tactics-unarmed-') as directory:
        folder = Path(directory)
        (folder/'thunk.s').write_text(ASM)
        for command in (['as', '--32', '-o', 'thunk.o', 'thunk.s'],
                        ['ld', '-m', 'elf_i386', '-Ttext', hex(ADDRESS),
                         '-e', 'initialize', '-o', 'thunk.elf', 'thunk.o'],
                        ['objcopy', '-O', 'binary', '-j', '.text',
                         'thunk.elf', 'thunk.bin']):
            subprocess.run(command, cwd=folder, check=True, capture_output=True)
        raw = (folder/'thunk.bin').read_bytes()
    if len(raw) > 4096:
        raise ValueError('Unarmed initializer exceeds its RX page')
    return raw


def transform(raw):
    if digest(raw) != SOURCE_SHA or len(raw) != RAW_OFFSET:
        raise ValueError('Exact accepted debrief executable required')
    pe, opt, table = previous._headers(raw)
    header = table+7*40
    if (struct.unpack_from('<H', raw, pe+6)[0] != 7
            or raw[header:header+40] != bytes(40)
            or raw[HOOK-previous.BASE:HOOK-previous.BASE+6] != DISPLACED):
        raise ValueError('Original dispatcher / unused PE header differs')
    machine = code()
    out = bytearray(raw)+bytearray(4096)
    out[RAW_OFFSET:RAW_OFFSET+len(machine)] = machine
    struct.pack_into('<8sIIIIIIHHI', out, header, b'.unarmed', len(machine),
                     ADDRESS-previous.BASE, 4096, RAW_OFFSET, 0, 0, 0, 0, 0x60000020)
    struct.pack_into('<H', out, pe+6, 8)
    struct.pack_into('<I', out, opt+4, struct.unpack_from('<I', raw, opt+4)[0]+4096)
    struct.pack_into('<I', out, opt+56, ADDRESS-previous.BASE+4096)
    out[HOOK-previous.BASE:HOOK-previous.BASE+6] = (
        b'\xe9'+struct.pack('<i', ADDRESS-HOOK-5)+b'\x90')
    return bytes(out)
