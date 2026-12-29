"""Initialize native saved-MP Actor delta caches after final roster construction.

Original4e22d0 is append-only. Both complete rosters and logically empty caches
must qualify before either native call; no World tick/global/stat reset occurs.
"""
from functools import lru_cache
from pathlib import Path
import struct
import subprocess
import tempfile
from tools import campaign_freeport_load_patch as previous

ADDRESS,RAW_OFFSET=0x940000,0x51e000
STATUS=0x91fe90
HOOK=0x637619
DISPLACED=bytes.fromhex('e8b2ddebff')


def validation(spec):
    blocks=[]
    for owner in (1,38):
        actors=[(slot,1<<i) for i,(_,_,slot,wanted,_) in enumerate(spec.actors) if wanted==owner]
        count=len(actors);tag='p'+str(owner)
        blocks.append(f'''
 mov ebx,[ebp+0x733]
 add ebx,{owner}*349
 mov eax,ebx
 mov edx,349
 call readable
 test eax,eax
 jz invalid
 cmp dword ptr [ebx+0x3b],{owner}
 jne invalid
 cmp dword ptr [ebx+0x159],2
 jne invalid
 cmp dword ptr [ebx],0x80942c
 jne invalid
 cmp byte ptr [ebx+4],1
 jne invalid
 cmp byte ptr [ebx+8],0
 jne invalid
 cmp byte ptr [ebx+0x12c],1
 jne invalid
 cmp dword ptr [ebx+0x4f],{count}
 jne invalid
 mov eax,[ebx+0x14d]
 cmp dword ptr [D+20],0
 jne {tag}_post_cache
 cmp eax,[ebx+0x151]
 jne invalid
 cmp eax,[ebx+0x155]
 jne invalid
 test eax,eax
 jz {tag}_cache_ready
 mov edx,4
 call readable
 test eax,eax
 jz invalid
 jmp {tag}_cache_ready
{tag}_post_cache:
 mov ecx,[ebx+0x151]
 sub ecx,eax
 cmp ecx,{count}*123
 jne invalid
 mov edx,[ebx+0x151]
 cmp [ebx+0x155],edx
 jb invalid
 mov edx,[ebx+0x155]
 sub edx,eax
 cmp edx,6*123
 ja invalid
 mov edx,{count}*123
 call readable
 test eax,eax
 jz invalid
 mov eax,[ebx+0x14d]
''')
        for i in range(count):
            blocks.append(f' mov edx,[eax+{i}*123+0x6c]\n')
            for offset in (0x70,0x74):
                blocks.append(f' cmp edx,[eax+{i}*123+{offset}]\n jne invalid\n')
        blocks.append(f'''
{tag}_cache_ready:
 mov esi,[ebx+0x4b]
 mov eax,esi
 mov edx,12
 call readable
 test eax,eax
 jz invalid
 mov [D+36],esi
 mov edi,[esi]
''')
        for step in range(count):
            label=f'{tag}_{step}'
            blocks.append(f'''
 test edi,edi
 jz invalid
 cmp edi,esi
 je invalid
 mov eax,edi
 mov edx,12
 call readable
 test eax,eax
 jz invalid
 mov eax,[edi+4]
 cmp eax,[D+36]
 jne invalid
 mov eax,[edi]
 mov edx,12
 call readable
 test eax,eax
 jz invalid
 mov eax,[edi]
 cmp [eax+4],edi
 jne invalid
 mov ecx,[edi+8]
''')
            for slot,bit in actors:
                blocks.append(f' cmp ecx,{slot}*65536\n je {label}_slot{slot}\n')
            blocks.append(' jmp invalid\n')
            for slot,bit in actors:
                blocks.append(f'''{label}_slot{slot}:
 mov eax,{slot}
 mov edx,{bit}
 jmp {label}_actor
''')
            blocks.append(f'''{label}_actor:
 test [D+16],edx
 jnz invalid
 or [D+16],edx
 mov edx,[ebp+0x743]
 lea edx,[edx+eax*8]
 cmp word ptr [edx+6],0
 jne invalid
 mov eax,[edx]
 mov [D+44],eax
 mov edx,0x1100
 call readable
 test eax,eax
 jz invalid
 mov eax,[D+44]
 cmp dword ptr [eax],0x80c1d0
 jne invalid
 cmp [eax+0x146],ecx
 jne invalid
 cmp dword ptr [eax+0x163],{owner}
 jne invalid
 cmp dword ptr [eax+0x27d],0x824c24
 jne invalid
 cmp dword ptr [eax+0x281],0
 jle invalid
 cmp dword ptr [D+20],0
 je {label}_index_ready
 cmp dword ptr [eax+0xff9],{step}
 jne invalid
{label}_index_ready:
 mov [D+36],edi
 mov edi,[edi]
''')
        blocks.append(' cmp edi,esi\n jne invalid\n mov eax,[D+36]\n cmp [esi+4],eax\n jne invalid\n')
    return ''.join(blocks)


def saved_map(spec,context):
    if context=='freeport':return 'user/$$current$$/mission02.sav'
    if context=='rockfalls' and spec.name.startswith('rockfalls-'):
        return 'user/$$current$$/mission03.sav'
    raise ValueError('Explicit supported saved-MP reward context required')


@lru_cache(maxsize=4)
def code(spec,*,context='freeport'):
    path=saved_map(spec,context)
    if len(spec.actors)!=3 or sorted(a[3] for a in spec.actors)!=[1,1,38]:
        raise ValueError('Finite three-original two-roster cache profile required')
    asm=r'''.intel_syntax noprefix
.section .text,"ax"
.global initialize
.equ S,0x91fd80
.equ D,0x91fe90
initialize:
 push ecx
 call 0x4f53d0
 pushfd
 pushad
 test al,al
 jz forwarded
 cmp dword ptr [S],3
 jne forwarded
 mov eax,[esp+36]
 cmp eax,[S+16]
 jne forwarded
 cmp eax,[0x8bc564]
 jne refused
 cmp byte ptr [eax+0x7c9],1
 jne forwarded
 cmp byte ptr [0x8bd851],1
 jne forwarded
 mov eax,[0x8bdd2c]
 mov edx,0x24
 call readable
 test eax,eax
 jz forwarded
 mov eax,[0x8bdd2c]
 mov esi,[eax+0x10]
 mov eax,esi
 mov edx,MAP_BYTES
 call readable
 test eax,eax
 jz forwarded
 mov edi,offset expected_map
 mov ecx,MAP_BYTES
 cld
 repe cmpsb
 jne forwarded
 cmp dword ptr [S+164],3
 jne refused
 mov eax,[0x8bc384]
 mov edx,0x110
 call readable
 test eax,eax
 jz refused
 mov eax,[0x8bc384]
 cmp dword ptr [eax],0x801ac8
 jne refused
 mov eax,[eax+0xfe]
 cmp eax,[S+20]
 jne refused
 mov eax,[esp+36]
 cmp dword ptr [D],0
 jne refused
 mov [D+4],eax
 cmp dword ptr [eax+0x2eb],2
 jb refused
 cmp dword ptr [eax+0x2eb],0x7fffffff
 ja refused
 mov edx,[eax+0x2eb]
 mov [D+24],edx
 mov dword ptr [D+20],0
 call validate
 test eax,eax
 jz refused
 mov dword ptr [D],1
 mov eax,[D+4]
 mov ecx,[eax+0x733]
 add ecx,349
 call 0x4e22d0
 inc dword ptr [D+8]
 mov eax,[D+4]
 mov ecx,[eax+0x733]
 add ecx,38*349
 call 0x4e22d0
 inc dword ptr [D+12]
 mov dword ptr [D+20],1
 call validate
 test eax,eax
 jz refused
 mov eax,[D+4]
 mov edx,[D+24]
 cmp edx,[eax+0x2eb]
 jne refused
 mov dword ptr [D],3
 jmp forwarded
refused:
 mov dword ptr [D],14
 mov dword ptr [esp+28],0
forwarded:
 popad
 popfd
 lea esp,[esp+4]
 ret
validate:
 mov dword ptr [D+16],0
 mov ebp,[D+4]
 mov eax,ebp
 mov edx,0x800
 call readable
 test eax,eax
 jz invalid
 cmp byte ptr [ebp+0x7c9],1
 jne invalid
 mov eax,[ebp+0x737]
 sub eax,[ebp+0x733]
 cmp eax,39*349
 jne invalid
 mov eax,[ebp+0x733]
 mov edx,39*349
 call readable
 test eax,eax
 jz invalid
 mov eax,[ebp+0x743]
 mov edx,[ebp+0x747]
 sub edx,eax
 cmp edx,REGISTRY_MINIMUM
 jb invalid
 cmp edx,65536*8
 ja invalid
 test edx,7
 jnz invalid
 call readable
 test eax,eax
 jz invalid
VALIDATION
 cmp dword ptr [D+16],7
 jne invalid
 mov eax,1
 ret
invalid:
 xor eax,eax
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
expected_map:
 MAP_STRING
'''
    name=(path+'\0').encode('utf-16-le')
    asm=asm.replace('MAP_BYTES',str(len(name))).replace('MAP_STRING','.byte '+','.join(str(b) for b in name))
    asm=asm.replace('REGISTRY_MINIMUM',str((max(a[2] for a in spec.actors)+1)*8)).replace('VALIDATION',validation(spec))
    with tempfile.TemporaryDirectory(prefix='freeport-native-cache-') as directory:
        folder=Path(directory);(folder/'cache.s').write_text(asm)
        for command in (['as','--32','-o','cache.o','cache.s'],
                        ['ld','-m','elf_i386','-Ttext',hex(ADDRESS),'-e','initialize','-o','cache.elf','cache.o'],
                        ['objcopy','-O','binary','-j','.text','cache.elf','cache.bin']):
            subprocess.run(command,cwd=folder,check=True,capture_output=True)
        result=(folder/'cache.bin').read_bytes()
    if len(result)>4096:raise ValueError('Native cache initializer exceeds one RX page')
    return result


def transform(raw,*,profile,stack_observer=False,context='freeport'):
    saved_map(profile,context)
    out=bytearray(previous.transform(raw,profile=profile,stack_observer=stack_observer,context=context))
    pe,opt,table=previous.observer.base._headers(out);header=table+9*40
    if len(out)!=RAW_OFFSET or out[header:header+40]!=bytes(40):
        raise ValueError('Exact saved-admission image and unused header required')
    if out[HOOK-0x400000:HOOK-0x400000+5]!=DISPLACED:
        raise ValueError('Exact native final roster construction call required')
    machine=code(profile,context=context);out+=machine+bytes(4096-len(machine))
    out[HOOK-0x400000:HOOK-0x400000+5]=b'\xe8'+struct.pack('<i',ADDRESS-HOOK-5)
    struct.pack_into('<8sIIIIIIHHI',out,header,b'.xpcache',len(machine),ADDRESS-0x400000,
                     4096,RAW_OFFSET,0,0,0,0,0x60000020)
    struct.pack_into('<H',out,pe+6,10)
    struct.pack_into('<I',out,opt+4,struct.unpack_from('<I',out,opt+4)[0]+4096)
    struct.pack_into('<I',out,opt+56,ADDRESS-0x400000+4096)
    struct.pack_into('<I',out,table+6*40+8,STATUS-0x91f000+64)
    return bytes(out)
