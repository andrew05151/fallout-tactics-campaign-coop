"""Private native file/saved-World observation on the exact C9 baseline.

Only the owned ring and PE metadata are written. Original loaders/options run
unchanged. Raw asynchronous records do not prove multiplayer synchronization.
"""
from functools import lru_cache
from pathlib import Path
import struct
import subprocess
import tempfile

from tools import campaign_debrief_patch as base

SOURCE_SHA=base.TARGET_SHA
ADDRESS,RAW_OFFSET=0x920000,0x51c000
DATA=0x91f100
RECORD_SIZE,RECORDS,MAGIC=192,16,0x31444c53
HOOKS=((0x4e8280,bytes.fromhex('6aff6850fa7c00'),'file',0xe9),
       (0x4e8900,bytes.fromhex('6aff68fdfd7c00'),'stream',0xe9),
       (0x4e9065,bytes.fromhex('e8661e0000'),'sgd',0xe8),
       (0x636e93,bytes.fromhex('e8f8deebff'),'options',0xe8))

ASM=r'''.intel_syntax noprefix
.section .text,"ax"
.global file, stream, sgd, options
.equ L,0x91f100
file:
 pushfd
 pushad
 mov eax,1
 call record
 popad
 popfd
 push -1
 push 0x7cfa50
 jmp 0x4e8287
stream:
 pushfd
 pushad
 mov eax,2
 call record
 popad
 popfd
 push -1
 push 0x7cfdfd
 jmp 0x4e8907
sgd:
 pushfd
 pushad
 mov eax,3
 call record
 popad
 popfd
 # Forward the original two thiscall arguments, not the wrapper return.
 push dword ptr [esp+8]
 push dword ptr [esp+8]
 call 0x4eaed0
 pushfd
 pushad
 mov eax,4
 call record
 popad
 popfd
 ret 8
options:
 pushfd
 pushad
 mov eax,5
 call record
 popad
 popfd
 push dword ptr [esp+8]
 push dword ptr [esp+8]
 call 0x4f4d90
 pushfd
 pushad
 mov eax,6
 call record
 popad
 popfd
 ret 8

# Called immediately after pushfd/pushad. Preserve the native machine state
# in that outer frame. The record's sequence commits last; readers validate
# it twice and reject records concurrently replaced by later ring writes.
record:
 lea ebp,[esp+4]
 mov edx,eax
 mov eax,1
 lock xadd dword ptr [L+4],eax
 push eax
 and eax,15
 imul eax,eax,192
 lea ebx,[eax+L+64]
 mov edi,ebx
 xor eax,eax
 mov ecx,48
 cld
 rep stosd
 mov [ebx+4],edx
 mov eax,[ebp+24]
 mov [ebx+8],eax
 mov eax,[0x8bc564]
 mov [ebx+12],eax
 mov eax,[ebp+40]
 mov [ebx+24],eax
 mov eax,[ebp+44]
 mov [ebx+28],eax
 cmp edx,2
 ja two_arguments
 mov eax,[ebp+48]
 mov [ebx+32],eax
 mov eax,[ebp+52]
 mov [ebx+36],eax
 mov [ebx+16],eax
 jmp context
two_arguments:
 cmp edx,4
 ja context
 mov eax,[ebp+44]
 mov [ebx+16],eax
context:
 mov eax,[ebp+36]
 mov [ebx+40],eax
 movzx eax,byte ptr [0x8bd851]
 mov [ebx+44],eax
 movzx eax,byte ptr [ebp+28]
 mov [ebx+52],eax
 mov eax,[ebx+12]
 mov edx,0x800
 call readable
 test eax,eax
 jz client
 mov eax,[ebx+12]
 movzx eax,byte ptr [eax+0x7c9]
 mov [ebx+48],eax
client:
 mov eax,[ebx+16]
 test eax,eax
 jz filename
 mov edx,0x24c
 call readable
 test eax,eax
 jz filename
 mov eax,[ebx+16]
 mov eax,[eax+0x248]
 mov [ebx+20],eax
filename:
 cmp dword ptr [ebx+4],1
 jne committed
 mov eax,[ebx+24]
 mov edx,4
 call readable
 test eax,eax
 jz invalid_path
 mov eax,[ebx+24]
 mov esi,[eax]
 lea edi,[ebx+64]
 xor ebp,ebp
path_loop:
 cmp ebp,63
 je truncated_path
 mov eax,esi
 mov edx,2
 call readable
 test eax,eax
 jz invalid_path
 mov ax,[esi]
 test ax,ax
 jz path_done
 mov [edi],ax
 add edi,2
 add esi,2
 inc ebp
 jmp path_loop
truncated_path:
 mov dword ptr [ebx+60],1
path_done:
 mov [ebx+56],ebp
 jmp committed
invalid_path:
 mov dword ptr [ebx+60],2
committed:
 pop eax
 inc eax
 mov [ebx],eax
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


@lru_cache(maxsize=1)
def code():
    with tempfile.TemporaryDirectory(prefix='tactics-saved-load-') as directory:
        folder=Path(directory);(folder/'probe.s').write_text(ASM)
        for command in (['as','--32','-o','probe.o','probe.s'],
                        ['ld','-m','elf_i386','-Ttext',hex(ADDRESS),'-e','file',
                         '-o','probe.elf','probe.o'],
                        ['objcopy','-O','binary','-j','.text','probe.elf','probe.bin']):
            subprocess.run(command,cwd=folder,check=True,capture_output=True)
        symbols={}
        for line in subprocess.check_output(['nm','-n','probe.elf'],cwd=folder,text=True).splitlines():
            at,kind,name=line.split()
            if kind.lower()=='t':symbols[name]=int(at,16)
        machine=(folder/'probe.bin').read_bytes()
    if len(machine)>4096:raise ValueError('Saved-load observer exceeds RX page')
    return machine,symbols


def transform(raw):
    if base.digest(raw)!=SOURCE_SHA or len(raw)!=RAW_OFFSET:
        raise ValueError('Exact accepted C9 native image required')
    pe,opt,table=base._headers(raw);header=table+7*40
    if raw[header:header+40]!=bytes(40):raise ValueError('Unused PE section differs')
    machine,symbols=code();result=bytearray(raw)+bytearray(4096)
    result[RAW_OFFSET:RAW_OFFSET+len(machine)]=machine
    for at,expected,name,opcode in HOOKS:
        offset=at-0x400000
        if raw[offset:offset+len(expected)]!=expected:
            raise ValueError('Exact original observer seam differs: '+name)
        result[offset:offset+len(expected)]=bytes((opcode,))+struct.pack(
            '<i',symbols[name]-at-5)+b'\x90'*(len(expected)-5)
    struct.pack_into('<8sIIIIIIHHI',result,header,b'.loadobs',len(machine),
                     ADDRESS-0x400000,4096,RAW_OFFSET,0,0,0,0,0x60000020)
    struct.pack_into('<H',result,pe+6,8)
    struct.pack_into('<I',result,opt+4,struct.unpack_from('<I',raw,opt+4)[0]+4096)
    struct.pack_into('<I',result,opt+56,ADDRESS-0x400000+4096)
    struct.pack_into('<I',result,table+6*40+8,DATA-0x91f000+64+RECORD_SIZE*RECORDS)
    start=base.DATA_RAW+DATA-base.DATA
    if raw[start:start+64+RECORD_SIZE*RECORDS]!=bytes(64+RECORD_SIZE*RECORDS):
        raise ValueError('Owned observer ring is not empty')
    struct.pack_into('<4I',result,start,MAGIC,0,RECORD_SIZE,RECORDS)
    return bytes(result)


def snapshot(mem):
    header=struct.unpack('<4I',mem.read(DATA,16))
    if header[0]==0:return None
    if (header[0],header[2],header[3])!=(MAGIC,RECORD_SIZE,RECORDS):
        raise ValueError('Native saved-load ring schema differs')
    rows=[]
    names=('sequence','stage','native_this','world','client','server','arg0','arg1',
           'arg2','arg3','return_address','saved_flag','multiplayer','al','path_units','path_status')
    for index in range(RECORDS):
        at=DATA+64+index*RECORD_SIZE;raw=mem.read(at,RECORD_SIZE)
        row=dict(zip(names,struct.unpack_from('<16I',raw)))
        if not row['sequence']:continue
        if mem.u32(at)!=row['sequence']:raise ValueError('Native loader ring changed during read')
        if row['path_units']>63:raise ValueError('Native loader path bound differs')
        row['path']=raw[64:64+row['path_units']*2].decode('utf-16-le')
        rows.append(row)
    return dict(total_started=header[1],events=sorted(rows,key=lambda r:r['sequence']),
                limits='Raw asynchronous native call observation; no common-phase or two-peer state proof')
