"""Observe the native scripted-Horus Done lease at close, not action admission.

Two exact M1 helper seams only. Original Done/destructor performs its one native
pause decrement; no World/Actor counter or pause writes, extra native calls,
window replay or transport change. Clicked and other contexts keep prior checks.
"""
from functools import lru_cache
import struct
from tools import campaign_unified_sources as pe
from tools import campaign_horus_shared_presentation as previous
from tools.campaign_freeport_debrief_patch import assemble

SOURCE_SHA='148cf4455a45d63358eaec2745336686818bf6762cf4c7def7ee57a4edaf2473'
ADDRESS,DATA=0x1570000,0x1571000
D=previous.DATA


def hooks():
    machine,symbols=previous.code()
    raw=bytes.fromhex('8b85db020000')+b'\x3b\x05'+struct.pack('<I',D+28)
    if machine.count(raw)!=1:raise ValueError('Unique native cleanup depth comparison required')
    at=symbols['native_close'];start=at-previous.ADDRESS
    first=b'\x83\x3d'+struct.pack('<I',D+184)+b'\0'
    if machine[start:start+7]!=first:raise ValueError('Exact whole native-close entry required')
    return ((at,first,'capture'),(previous.ADDRESS+machine.index(raw),raw,'depth'))


def assembly():
    close,depth=hooks()
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global capture,depth
.equ D,{D:#x}
.equ C,{DATA:#x}
capture:
 pushfd
 pushad
 cmp dword ptr [D+184],0
 jne capture_done
 mov dword ptr [C],0
 cmp dword ptr [0x948000],1
 jne capture_done
 cmp dword ptr [0xd02000],0
 jne capture_done
 cmp dword ptr [D],2
 jne capture_done
 cmp dword ptr [D+12],0
 jne capture_done
 cmp dword ptr [D+16],{previous.HORUS:#x}
 jne capture_done
 cmp dword ptr [D+648],1
 jne capture_done
 mov ebp,[0x8bc564]
 test ebp,ebp
 jz capture_done
 cmp ebp,[D+4]
 jne capture_done
 cmp ebp,[D+656]
 jne capture_done
 mov eax,[0x8bc384]
 test eax,eax
 jz capture_done
 cmp eax,[D+8]
 jne capture_done
 mov edx,[eax+0x136]
 test edx,edx
 jz capture_done
 cmp edx,[D+36]
 jne capture_done
 mov [C+4],ebp
 mov [C+8],eax
 mov [C+12],edx
 mov eax,[D+256]
 mov [C+16],eax
 mov eax,[ebp+0x2db]
 mov [C+20],eax
 dec eax
 mov [C+24],eax
 mov eax,[D+28]
 mov [C+28],eax
 inc dword ptr [C+32]
 mov dword ptr [C],1
capture_done:
 popad
 popfd
 cmp dword ptr [D+184],0
 jmp {close[0]+len(close[1]):#x}

depth:
 push edx
 cmp dword ptr [C],1
 jne legacy
 cmp dword ptr [0x948000],1
 jne legacy
 cmp dword ptr [0xd02000],0
 jne legacy
 cmp dword ptr [D],2
 jne legacy
 cmp dword ptr [D+12],0
 jne legacy
 cmp dword ptr [D+16],{previous.HORUS:#x}
 jne legacy
 cmp dword ptr [D+184],1
 jne legacy
 cmp ebp,[C+4]
 jne legacy
 cmp ebp,[D+4]
 jne legacy
 cmp ebp,[0x8bc564]
 jne legacy
 mov edx,[C+8]
 cmp edx,[D+8]
 jne legacy
 cmp edx,[0x8bc384]
 jne legacy
 mov edx,[C+12]
 cmp edx,[D+36]
 jne legacy
 mov edx,[C+16]
 cmp edx,[D+256]
 jne legacy
 inc dword ptr [C+36]
 mov eax,[ebp+0x2db]
 cmp eax,[C+24]
 pop edx
 jmp {depth[0]+len(depth[1]):#x}
legacy:
 mov eax,[ebp+0x2db]
 cmp eax,[D+28]
 pop edx
 jmp {depth[0]+len(depth[1]):#x}
'''


@lru_cache(maxsize=1)
def code():
    machine,symbols=assemble(assembly(),ADDRESS,'capture')
    if len(machine)>4096:raise ValueError('Bounded scripted-close page required')
    return machine,symbols


def offset(raw,at,size):
    matches=[s.raw+at-s.address for s in pe.sections(raw)
             if s.address<=at and at+size<=s.address+s.raw_size]
    if len(matches)!=1:raise ValueError('Unique mapped helper span required')
    return matches[0]


def transform(raw):
    if pe.sha(raw)!=SOURCE_SHA:raise ValueError('Exact accepted map V2 parent required')
    old,_=previous.code();at=offset(raw,previous.ADDRESS,len(old))
    if raw[at:at+len(old)]!=old:raise ValueError('Entire original M1 story helper must match')
    h,opt,table=pe.pe._headers(raw);count=struct.unpack_from('<H',raw,h+6)[0]
    if (table+(count+2)*40>struct.unpack_from('<I',raw,opt+60)[0]
        or raw[table+count*40:table+(count+2)*40]!=bytes(80)
        or len(raw)%4096 or struct.unpack_from('<I',raw,opt+56)[0]>ADDRESS-pe.BASE):
        raise ValueError('Two unused bounded scripted-close section headers required')
    machine,symbols=code();out=bytearray(raw);ledger=[]
    for at,expected,label in hooks():
        k=offset(raw,at,len(expected))
        if raw[k:k+len(expected)]!=expected:raise ValueError('Exact whole scripted-close seam required')
        out[k:k+len(expected)]=b'\xe9'+struct.pack('<i',symbols[label]-at-5)+bytes([0x90])*(len(expected)-5)
        ledger.append(dict(address=at,bytes=len(expected),label='scripted_close_'+label,
                           router=symbols[label],previous_bytes=expected.hex()))
    start=len(out);out+=machine+bytes(8192-len(machine))
    for i,(name,address,k,flags)in enumerate(((b'.scrclose',ADDRESS,start,0x60000020),
        (b'.scrclst',DATA,start+4096,0xc0000040))):
        struct.pack_into('<8sIIIIIIHHI',out,table+(count+i)*40,name,
                         len(machine)if i==0 else 4096,address-pe.BASE,4096,k,0,0,0,0,flags)
    struct.pack_into('<H',out,h+6,count+2)
    struct.pack_into('<I',out,opt+4,struct.unpack_from('<I',out,opt+4)[0]+4096)
    struct.pack_into('<I',out,opt+8,struct.unpack_from('<I',out,opt+8)[0]+4096)
    struct.pack_into('<I',out,opt+56,DATA-pe.BASE+4096)
    return bytes(out),dict(parent_sha256=SOURCE_SHA,executable_sha256=pe.sha(out),hooks=ledger,
        address=ADDRESS,data=DATA,bytes=len(machine),machine_sha256=pe.sha(machine),
        limits='Only qualified M1 scripted Horus native Done depth observation; prior native state checks and protocol unchanged.')


def snapshot(memory):
    return dict(zip(('valid','world','game','window_identity','epoch','depth_before_done',
        'expected_after_done','admission_depth','captures','checks'),
        struct.unpack('<10I',memory.read(DATA,40))))
