"""Observe the original EndMission writer result after the accepted handoff.

This private image adds no save operation and changes no native result. The
host supervisor still validates fresh native files before publishing a checkpoint.
"""
from functools import lru_cache
from pathlib import Path
import struct
import subprocess
import tempfile

from tools import campaign_handoff_patch as handoff

ADDRESS,RAW_OFFSET=0x940000,0x51e000
HOOK=0x6a2fd7
STATUS=0x91f0f4
DISPLACED=bytes.fromhex('e844d0ffff')

ASM=r'''.intel_syntax noprefix
.section .text,"ax"
.global save_result
save_result:
 push dword ptr [esp+8]
 push dword ptr [esp+8]
 call 0x6a0020
 pushfd
 pushad
 cmp dword ptr [0x91f0a0],3
 jne finished
 cmp dword ptr [0x91f0a8],1
 jne finished
 mov edx,[0x8bc564]
 cmp edx,[0x91f0a4]
 jne finished
 mov [0x91f0f4],eax
 inc dword ptr [0x91f0f8]
finished:
 popad
 popfd
 ret 8
'''


@lru_cache(maxsize=1)
def code():
    with tempfile.TemporaryDirectory(prefix='tactics-save-result-') as directory:
        folder=Path(directory);(folder/'save.s').write_text(ASM)
        for command in (['as','--32','-o','save.o','save.s'],
                        ['ld','-m','elf_i386','-Ttext',hex(ADDRESS),'-e','save_result',
                         '-o','save.elf','save.o'],
                        ['objcopy','-O','binary','-j','.text','save.elf','save.bin']):
            subprocess.run(command,cwd=folder,check=True,capture_output=True)
        result=(folder/'save.bin').read_bytes()
    if len(result)>4096:raise ValueError('Save observation exceeds RX page')
    return result


def transform(raw):
    out=bytearray(handoff.transform(raw));pe,opt,table=handoff.previous._headers(out)
    header=table+9*40
    if len(out)!=RAW_OFFSET or out[header:header+40]!=bytes(40):
        raise ValueError('Exact handoff image and unused PE header required')
    if out[HOOK-0x400000:HOOK-0x400000+5]!=DISPLACED:
        raise ValueError('Exact native EndMission save call required')
    machine=code();out+=machine+bytes(4096-len(machine))
    out[HOOK-0x400000:HOOK-0x400000+5]=b'\xe8'+struct.pack('<i',ADDRESS-HOOK-5)
    struct.pack_into('<8sIIIIIIHHI',out,header,b'.saveobs',len(machine),ADDRESS-0x400000,
                     4096,RAW_OFFSET,0,0,0,0,0x60000020)
    struct.pack_into('<H',out,pe+6,10)
    struct.pack_into('<I',out,opt+4,struct.unpack_from('<I',out,opt+4)[0]+4096)
    struct.pack_into('<I',out,opt+56,ADDRESS-0x400000+4096)
    struct.pack_into('<I',out,table+6*40+8,STATUS-0x91f000+8)
    return bytes(out)
