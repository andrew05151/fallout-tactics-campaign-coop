"""DIAGNOSTIC: seed the original campaign before MP22 campaign-variable writes.

Original native deserializer and initial campaign setup only. This does not
reconcile the guest roster, enable saving, or establish campaign continuity.
Use only derived isolated copies; the Alpha01 distribution remains unchanged.
"""
from functools import lru_cache
from pathlib import Path
import struct
import subprocess
import tempfile

from tools import campaign_unarmed_patch as unarmed

ADDRESS = unarmed.ADDRESS
STATUS = 0x91f080
SEED = r'''
seed_campaign:
 pushad
 mov eax,[0x8bdd2c]
 mov edx,0x25d
 call readable
 test eax,eax
 jz seed_return
 mov edi,[0x8bdd2c]
 # An existing campaign is never replaced with a fresh seed.
 mov eax,[edi+0x1cd]
 cmp eax,[edi+0x1d1]
 jne seed_return
 cmp dword ptr [0x91f080],ebp
 je seed_return
 mov [0x91f080],ebp
 mov dword ptr [0x91f084],1
 # Native string (ASCII constructor input) and original no-op callback.
 sub esp,32
 mov dword ptr [esp],0
 mov dword ptr [esp+4],0x809594
 mov dword ptr [esp+8],0
 mov dword ptr [esp+12],0
 mov dword ptr [esp+16],0
 mov eax,esp
 push dword ptr [0x82ea44]
 push 0x89d3c4
 mov ecx,eax
 call 0x6c8bf0
 mov eax,esp
 lea edx,[esp+4]
 push 1
 push 0
 push 0
 push edx
 push eax
 mov ecx,edi
 call 0x69d3d0
 test al,al
 jz seed_failed
 mov ecx,edi
 call 0x69d0f0
 mov dword ptr [0x91f084],2
 jmp seed_release
seed_failed:
 mov dword ptr [0x91f084],3
seed_release:
 mov eax,[esp]
 sub eax,12
 dec dword ptr [eax]
 jnz seed_released
 push eax
 call 0x6c4e50
 add esp,4
seed_released:
 add esp,32
seed_return:
 popad
 ret
'''
ASM = unarmed.ASM.replace(' # Stable entity-slot order',
                         ' call seed_campaign\n # Stable entity-slot order')+SEED


@lru_cache(maxsize=1)
def code():
    with tempfile.TemporaryDirectory(prefix='tactics-campaign-seed-') as directory:
        folder=Path(directory);(folder/'seed.s').write_text(ASM)
        for command in (['as','--32','-o','seed.o','seed.s'],
                        ['ld','-m','elf_i386','-Ttext',hex(ADDRESS),'-e','initialize',
                         '-o','seed.elf','seed.o'],
                        ['objcopy','-O','binary','-j','.text','seed.elf','seed.bin']):
            subprocess.run(command,cwd=folder,check=True,capture_output=True)
        result=(folder/'seed.bin').read_bytes()
    if len(result)>4096:raise ValueError('Seed diagnostic exceeds its owned RX page')
    return result


def transform(raw):
    result=bytearray(unarmed.transform(raw));machine=code()
    result[unarmed.RAW_OFFSET:unarmed.RAW_OFFSET+4096]=machine+bytes(4096-len(machine))
    _,_,table=unarmed.previous._headers(result)
    struct.pack_into('<I',result,table+7*40+8,len(machine))
    struct.pack_into('<I',result,table+6*40+8,0x88)
    return bytes(result)
