"""Finite saved-Freeport reuse of accepted original combat-XP computation.

Admission and both repaired human caches must already qualify. All other
contexts retain the preceding original-squad combat hook. No NPC cache writes,
new XP formula, quest actions, Actor/stat copies or new RNG draws occur here.
"""
from functools import lru_cache
from pathlib import Path
import struct
import subprocess
import tempfile

from tools import campaign_freeport_xp_patch as previous
from tools import campaign_combat_xp_patch as combat

ADDRESS,RAW_OFFSET=0x941000,0x51f000
BODY=ADDRESS+0x200


@lru_cache(maxsize=4)
def code(spec,*,context='freeport'):
    path=previous.saved_map(spec,context)
    if len(spec.actors)!=3 or sorted(a[3] for a in spec.actors)!=[1,1,38]:
        raise ValueError('Finite original three-soldier restored assignment required')
    asm=r'''.intel_syntax noprefix
.section .text,"ax"
.global guard
guard:
 pushfd
 pushad
 cmp dword ptr [0x91fd80],3
 jne fallback
 cmp [0x91fd90],ebp
 jne fallback
 cmp dword ptr [0x91fe90],3
 jne fallback
 cmp [0x91fe94],ebp
 jne fallback
 cmp [0x8bc564],ebp
 jne fallback
 cmp byte ptr [ebp+0x7c9],1
 jne fallback
 mov eax,[0x8bdd2c]
 mov edx,0x24
 call readable
 test eax,eax
 jz fallback
 mov eax,[0x8bdd2c]
 mov esi,[eax+0x10]
 mov eax,esi
 mov edx,MAP_BYTES
 call readable
 test eax,eax
 jz fallback
 mov edi,offset expected_map
 mov ecx,MAP_BYTES
 cld
 repe cmpsb
 jne fallback
 popad
 popfd
 jmp BODY
fallback:
 popad
 popfd
 jmp OLD_HOOK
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
expected_map:
 MAP_STRING
'''
    name=(path+'\0').encode('utf-16-le')
    asm=asm.replace('MAP_BYTES',str(len(name))).replace('MAP_STRING','.byte '+','.join(str(b) for b in name))
    asm=asm.replace('OLD_HOOK',hex(combat.ADDRESS)).replace('BODY',hex(BODY))
    with tempfile.TemporaryDirectory(prefix='freeport-combat-xp-') as directory:
        folder=Path(directory);(folder/'guard.s').write_text(asm)
        for command in (['as','--32','-o','guard.o','guard.s'],
                        ['ld','-m','elf_i386','-Ttext',hex(ADDRESS),'-e','guard','-o','guard.elf','guard.o'],
                        ['objcopy','-O','binary','-j','.text','guard.elf','guard.bin']):
            subprocess.run(command,cwd=folder,check=True,capture_output=True)
        guard=(folder/'guard.bin').read_bytes()
    if len(guard)>BODY-ADDRESS:raise ValueError('Combat context guard exceeds finite padding')
    # The qualified Freeport descriptor admits generation zero original Actors;
    # its fifth tuple member is a serialized property offset, not a generation.
    actors=tuple((slot,0,(owner,)) for _,_,slot,owner,_ in spec.actors)
    # The saved campaign's actual signed faction values are at World+520;
    # preserve MP22's established secondary-table guard in the default thunk.
    return guard+bytes(BODY-ADDRESS-len(guard))+combat.thunk(BODY,actors=actors,faction_base=0x520)


def transform(raw,*,profile,stack_observer=False,context='freeport'):
    out=bytearray(previous.transform(raw,profile=profile,stack_observer=stack_observer,context=context))
    pe,opt,table=previous.previous.observer.base._headers(out);header=table+10*40
    if len(out)!=RAW_OFFSET or out[header:header+40]!=bytes(40):
        raise ValueError('Exact preceding native cache image and unused header required')
    expected=b'\xe9'+struct.pack('<i',combat.ADDRESS-combat.HOOK-5)+b'\x90'*5
    if out[combat.HOOK-0x400000:combat.HOOK-0x400000+10]!=expected:
        raise ValueError('Exact accepted original combat XP hook required')
    machine=code(profile,context=context)
    if len(machine)>4096:raise ValueError('Finite combat XP page exceeded')
    out+=machine+bytes(4096-len(machine))
    out[combat.HOOK-0x400000:combat.HOOK-0x400000+5]=b'\xe9'+struct.pack('<i',ADDRESS-combat.HOOK-5)
    struct.pack_into('<8sIIIIIIHHI',out,header,b'.fpxp',len(machine),ADDRESS-0x400000,
                     4096,RAW_OFFSET,0,0,0,0,0x60000020)
    struct.pack_into('<H',out,pe+6,11)
    struct.pack_into('<I',out,opt+4,struct.unpack_from('<I',out,opt+4)[0]+4096)
    struct.pack_into('<I',out,opt+56,ADDRESS-0x400000+4096)
    return bytes(out)
