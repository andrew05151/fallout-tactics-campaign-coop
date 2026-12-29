"""Saved-M2 descriptor-bound reuse of the accepted native both-Done barrier.

The M1 code/state remain present. Four dispatchers select a separate M2 copy
only for its admitted World or its outstanding ending phase. This does not
implement terminal squad handoff or authorize publishing a completed M2 save.
Default builds hold after both Done. The explicit release option is an offline
integration seam for a future qualified handoff; the session CLI does not set it.
"""
from functools import lru_cache
from pathlib import Path
import struct
import subprocess
import tempfile

from tools import campaign_freeport_combat_xp_patch as previous
from tools import campaign_debrief_patch as original

ADDRESS,RAW_OFFSET=0x942000,0x520000
BODY=ADDRESS+0x200
DATA=0x91ffb0


def replace_once(text,old,new):
    if text.count(old)!=1:raise ValueError('Exact prior barrier assembly fragment required')
    return text.replace(old,new,1)


def actor_check(slot,generation,owners):
    result=f'''
 cmp word ptr [ebx+{slot}*8+6],{generation}
 jne invalid
 mov eax,[ebx+{slot}*8]
 mov edx,0x167
 call readable
 test eax,eax
 jz invalid
 mov eax,[ebx+{slot}*8]
 cmp dword ptr [eax],0x80c1d0
 jne invalid
 cmp dword ptr [eax+0x146],{(slot<<16)|generation}
 jne invalid
 cmp dword ptr [eax+0x163],{owners[0]}
'''
    if owners==(1,38):
        result+=f''' je actor_{slot}_ok
 cmp dword ptr [eax+0x163],38
 jne invalid
actor_{slot}_ok:
'''
    else:result+=' jne invalid\n'
    return result


def assembly(spec,release=False,*,context='freeport'):
    path=previous.previous.saved_map(spec,context)
    if type(release) is not bool:raise ValueError('Explicit terminal-release build option required')
    if (len(spec.actors)!=3 or sorted(a[3] for a in spec.actors)!=[1,1,38]
            or len({a[2] for a in spec.actors})!=3):
        raise ValueError('Finite restored original three-soldier M2 descriptor required')
    source=original.ASM
    if not release:
        source=replace_once(source,' mov byte ptr [esp+28],1\ncomplete_return:',
                            ' mov byte ptr [esp+28],0\ncomplete_return:')
    source=replace_once(source,'.equ D, 0x91f000',f'.equ D, {DATA:#x}')
    source=replace_once(source,'cmp edx,1308*8',f'cmp edx,{max(a[2] for a in spec.actors)+1}*8')
    for old,new in zip(original.previous.ACTORS,spec.actors):
        # The descriptor admits generation-zero originals. Its fifth tuple
        # element is the serialized owner offset, not an Actor generation.
        source=replace_once(source,actor_check(*old),actor_check(new[2],0,(new[3],)))
    for old,new in ((0x582,0x531),(0x5ba,0x569)):
        source=replace_once(source,f'cmp byte ptr [ebp+{old:#x}],10',f'cmp byte ptr [ebp+{new:#x}],10')
    qualification=r'''
 cmp dword ptr [0x91fd80],3
 jne invalid
 cmp [0x91fd90],ebp
 jne invalid
 cmp dword ptr [0x91fe90],3
 jne invalid
 cmp [0x91fe94],ebp
 jne invalid
 cmp dword ptr [0x91fe24],3
 jne invalid
 mov eax,[0x8bdd2c]
 mov edx,0x24
 call readable
 test eax,eax
 jz invalid
 mov eax,[0x8bdd2c]
 mov esi,[eax+0x10]
 mov eax,esi
 mov edx,MAP_BYTES
 call readable
 test eax,eax
 jz invalid
 mov edi,offset expected_m2_map
 mov ecx,MAP_BYTES
 cld
 repe cmpsb
 jne invalid
'''
    source=replace_once(source,' cmp byte ptr [ebp+0x7c9],1\n jne invalid\n',
                        ' cmp byte ptr [ebp+0x7c9],1\n jne invalid\n'+qualification)
    source=replace_once(source,' cmp dword ptr [edi+9],0x824d34\n jne invalid\n',
                        ' cmp dword ptr [edi+9],0x824d34\n jne invalid\n cmp edi,[0x91fd94]\n jne invalid\n')
    name=(path+'\0').encode('utf-16-le')
    source=source.replace('MAP_BYTES',str(len(name)))
    source+='\nexpected_m2_map:\n.byte '+','.join(str(b) for b in name)+'\n'
    return source


def assemble(source,address,entry):
    with tempfile.TemporaryDirectory(prefix='freeport-debrief-') as directory:
        folder=Path(directory);(folder/'code.s').write_text(source)
        for command in (['as','--32','-o','code.o','code.s'],
                        ['ld','-m','elf_i386','-Ttext',hex(address),'-e',entry,'-o','code.elf','code.o'],
                        ['objcopy','-O','binary','-j','.text','code.elf','code.bin']):
            subprocess.run(command,cwd=folder,check=True,capture_output=True)
        symbols={}
        for line in subprocess.check_output(['nm','-n','code.elf'],cwd=folder,text=True).splitlines():
            at,kind,name=line.split()
            if kind.lower()=='t':symbols[name]=int(at,16)
        return (folder/'code.bin').read_bytes(),symbols


@lru_cache(maxsize=4)
def code(spec,release=False,*,context='freeport'):
    body,body_symbols=assemble(assembly(spec,release,context=context),BODY,'opened')
    _,old_symbols=original.code()
    dispatch='.intel_syntax noprefix\n.section .text,"ax"\n.global opened,done,complete,competitive\n'
    for label in ('opened','done','complete','competitive'):
        dispatch+=f'''
{label}:
 pushfd
 pushad
 mov eax,[0x8bc564]
 cmp dword ptr [0x91fd80],3
 jne {label}_pending
 cmp eax,[0x91fd90]
 je {label}_m2
{label}_pending:
 cmp dword ptr [{DATA:#x}],1
 jne {label}_prior
 cmp eax,[{DATA+4:#x}]
 jne {label}_prior
{label}_m2:
 popad
 popfd
 jmp {body_symbols[label]:#x}
{label}_prior:
 popad
 popfd
 jmp {old_symbols[label]:#x}
'''
    front,front_symbols=assemble(dispatch,ADDRESS,'opened')
    if len(front)>BODY-ADDRESS or len(body)+BODY-ADDRESS>4096:
        raise ValueError('Finite M2 barrier RX page exceeded')
    return front+bytes(BODY-ADDRESS-len(front))+body,front_symbols,body_symbols


def transform(raw,*,profile,stack_observer=False,release=False,context='freeport'):
    out=bytearray(previous.transform(raw,profile=profile,stack_observer=stack_observer,context=context))
    pe,opt,table=original._headers(out);header=table+11*40
    if len(out)!=RAW_OFFSET or out[header:header+40]!=bytes(40):
        raise ValueError('Exact preceding Freeport XP image and unused header required')
    data_at=original.DATA_RAW+DATA-original.DATA
    if out[data_at:data_at+64]!=bytes(64):raise ValueError('Unused separate M2 barrier state required')
    machine,symbols,_=code(profile,release,context=context);_,old_symbols=original.code()
    for at,displaced,label in original.HOOKS:
        expected=b'\xe9'+struct.pack('<i',old_symbols[label]-at-5)+b'\x90'*(len(displaced)-5)
        if out[at-original.BASE:at-original.BASE+len(expected)]!=expected:
            raise ValueError('Exact preceding native/M1 barrier hook required')
        out[at-original.BASE:at-original.BASE+5]=b'\xe9'+struct.pack('<i',symbols[label]-at-5)
    out+=machine+bytes(4096-len(machine))
    struct.pack_into('<8sIIIIIIHHI',out,header,b'.fpdb',len(machine),ADDRESS-original.BASE,
                     4096,RAW_OFFSET,0,0,0,0,0x60000020)
    struct.pack_into('<H',out,pe+6,12)
    struct.pack_into('<I',out,opt+4,struct.unpack_from('<I',out,opt+4)[0]+4096)
    struct.pack_into('<I',out,opt+56,ADDRESS-original.BASE+4096)
    struct.pack_into('<I',out,table+6*40+8,DATA-original.DATA+64)
    return bytes(out)
