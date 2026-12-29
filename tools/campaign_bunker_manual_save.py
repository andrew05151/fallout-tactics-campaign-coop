"""Private host native-Save experiment on the accepted selected-Load image.

Enables the original Save UI only for the admitted original-three Bunker host.
The original full campaign writer remains the only writer. No World MP flag,
Actor state, save format or guest networking is changed. Captures a bounded
writer receipt; no ownership sidecar is published by this experiment.
"""
from functools import lru_cache
import struct
from tools import campaign_unified_sources as pe
from tools.campaign_freeport_debrief_patch import assemble

SOURCE_SHA='6a773016efffc0c6d1bb36d7c6b3a150fa45e522723154841fe07dbb2dc0eadf'
ADDRESS,DATA=0x1550000,0x1551000
ELIGIBILITY,CALLBACK,WRITER=0x4782a0,0x482180,0x6a1600
SAVE_CALL=0x4be496
SPANS=((ELIGIBILITY,bytes.fromhex('a164c58b0053'),'eligibility',0xe9),
       (CALLBACK,bytes.fromhex('64a100000000'),'callback',0xe9),
       (SAVE_CALL,bytes.fromhex('e865311e00'),'writer',0xe8))


@lru_cache(maxsize=1)
def code():
    path=('user/$$current$$/bunker01.sav\0').encode('utf-16-le')
    asm=f'''.intel_syntax noprefix
.section .text,"ax"
.global eligibility,callback,writer,gate,native_writer
.equ D,{DATA:#x}
.equ S,0xa1fd80
.equ H,0xd1b000
# Return0 for untouched ordinary paths,1 for this admitted host,2 to refuse.
# Callers save GP/flags/FX. No diagnostic field confers host authority.
gate:
 xor eax,eax
 cmp dword ptr [0x948000],1
 jne gate_return
 mov esi,[0x8bc564]
 test esi,esi
 jz gate_return
 mov eax,esi
 mov edx,0x800
 call readable
 test eax,eax
 jz refused
 xor eax,eax
 cmp byte ptr [esi+0x7c9],1
 jne gate_return
 mov eax,2
 cmp dword ptr [D+36],0
 jne gate_return
 cmp dword ptr [0xd02000],1
 jne gate_return
 cmp dword ptr [S],3
 jne gate_return
 cmp dword ptr [S+164],3
 jne gate_return
 cmp esi,[S+16]
 jne gate_return
 cmp esi,[H+60]
 jne gate_return
 mov eax,[0x8bdd2c]
 mov edx,0x1d5
 call readable
 test eax,eax
 jz refused
 mov ebp,[0x8bdd2c]
 cmp dword ptr [ebp+0x14],1
 jne refused
 mov eax,[ebp+0x1cd]
 test eax,eax
 jz refused
 mov eax,[ebp+0x1d1]
 sub eax,[ebp+0x1cd]
 cmp eax,27*47
 jne refused
 mov eax,[ebp+0x1cd]
 mov edx,27*47
 call readable
 test eax,eax
 jz refused
 mov eax,[ebp+0x10]
 mov edx,{len(path)}
 call readable
 test eax,eax
 jz refused
 mov esi,[ebp+0x10]
 mov edi,offset bunker_path
 mov ecx,{len(path)}
 repe cmpsb
 jne refused
 mov eax,[S+20]
 mov edx,0x24c
 call readable
 test eax,eax
 jz refused
 mov eax,[0x8bc384]
 mov edx,0x110
 call readable
 test eax,eax
 jz refused
 mov eax,[0x8bc384]
 cmp dword ptr [eax],0x801ac8
 jne refused
 mov ebx,[S+20]
 cmp [eax+0xfe],ebx
 jne refused
 cmp dword ptr [ebx],0x824ec0
 jne refused
 cmp byte ptr [ebx+0x10b],1
 jne refused
 cmp word ptr [ebx+0x138],1
 jne refused
 mov eax,[ebx+4]
 mov edx,0x2c
 call readable
 test eax,eax
 jz refused
 mov eax,[ebx+4]
 cmp dword ptr [eax],0x83366c
 jne refused
 cmp [eax+0x28],ebx
 jne refused
 mov eax,[ebx+0x248]
 mov edx,0xef
 call readable
 test eax,eax
 jz refused
 mov eax,[ebx+0x248]
 cmp dword ptr [eax],0x825260
 jne refused
 mov edi,[ebx+0x130]
 test edi,edi
 jz refused
 cmp [eax+0xa1],edi
 jne refused
 mov esi,[0x8bc564]
 mov eax,[esi+0x733]
 mov edx,[esi+0x737]
 sub edx,eax
 cmp edx,39*349
 jne refused
 call readable
 test eax,eax
 jz refused
 mov eax,[esi+0x733]
 add eax,349
 cmp dword ptr [eax],0x80942c
 jne refused
 cmp dword ptr [eax+0x159],2
 jne refused
 cmp dword ptr [eax+0x3b],1
 jne refused
 cmp word ptr [eax+0x39],1
 jne refused
 cmp byte ptr [eax+0x12c],1
 jne refused
 cmp [eax+0x31],edi
 jne refused
 mov eax,1
 ret
refused:
 mov eax,2
gate_return:
 ret
readable:
 test eax,eax
 jz unreadable
 push edx
 push eax
 call dword ptr [0x7fc13c]
 test eax,eax
 setz al
 movzx eax,al
 ret
unreadable:
 xor eax,eax
 ret

# Shared stack-local qualification: no scratch global decision across callbacks.
qualify:
 pushfd
 pushad
 mov ebp,esp
 sub esp,544
 and esp,-16
 fxsave [esp]
 fninit
 fldcw [esp]
 cld
 push ebp
 call gate
 pop ebp
 mov [ebp+28],eax
 fxrstor [esp]
 mov esp,ebp
 popad
 popfd
 ret

eligibility:
 call qualify
 cmp eax,1
 je host_eligibility
 cmp eax,2
 je eligibility_no
 # Replay the exact displaced entry; all ordinary SP/MP checks remain native.
 mov eax,[0x8bc564]
 push ebx
 jmp {ELIGIBILITY+6:#x}
host_eligibility:
 inc dword ptr [D+40]
 # Skip only the native MP rejection. Continue native save/death eligibility.
 mov eax,[0x8bc564]
 push ebx
 xor ebx,ebx
 push esi
 mov dl,[eax+0x7c9]
 push edi
 jmp 0x4782b4
eligibility_no:
 xor eax,eax
 ret
callback:
 call qualify
 cmp eax,2
 je callback_no
 mov eax,fs:0
 jmp {CALLBACK+6:#x}
callback_no:
 inc dword ptr [D+44]
 ret 4
writer:
 call qualify
 cmp eax,2
 je writer_no
 cmp eax,1
 jne native_writer
 cmp ecx,[0x8bdd2c]
 jne writer_no
 mov dword ptr [D+36],1
 mov dword ptr [D],1
 inc dword ptr [D+4]
 push eax
 mov eax,[0x8bc564]
 mov [D+16],eax
 mov eax,[0x8bdd2c]
 mov [D+20],eax
 mov eax,[S+20]
 mov [D+24],eax
 mov eax,[esp+8]
 mov [D+28],eax
 pop eax
 # Only the original chooser call is wrapped; quick/world-map saves stay native.
 # Original five-argument thiscall; native entry builds its own SEH frame.
 push dword ptr [esp+20]
 push dword ptr [esp+20]
 push dword ptr [esp+20]
 push dword ptr [esp+20]
 push dword ptr [esp+20]
 call native_writer
 pushfd
 pushad
 movzx eax,al
 mov [D+12],eax
 inc dword ptr [D+8]
 mov dword ptr [D],2
 test eax,eax
 jnz writer_recorded
 mov dword ptr [D],3
writer_recorded:
 mov dword ptr [D+36],0
 popad
 popfd
 ret 20
writer_no:
 inc dword ptr [D+48]
 xor eax,eax
 ret 20
native_writer:
 jmp {WRITER:#x}
bunker_path:
 .byte {','.join(str(b)for b in path)}
'''
    machine,symbols=assemble(asm,ADDRESS,'eligibility')
    if len(machine)>4096:raise ValueError('Bounded native Save helper exceeded')
    return machine,symbols


def transform(raw):
    if pe.sha(raw)!=SOURCE_SHA:raise ValueError('Exact accepted Load-delivery image required')
    head,opt,table=pe.pe._headers(raw);count=struct.unpack_from('<H',raw,head+6)[0]
    first=table+count*40
    if (len(raw)%4096 or first+80>struct.unpack_from('<I',raw,opt+60)[0]
            or raw[first:first+80]!=bytes(80)
            or struct.unpack_from('<I',raw,opt+56)[0]>ADDRESS-pe.BASE):
        raise ValueError('Unused native Save RX/RW sections required')
    for at,old,_,_ in SPANS:
        if raw[at-pe.BASE:at-pe.BASE+len(old)]!=old:raise ValueError('Exact native Save hook required')
    machine,h=code();out=bytearray(raw)
    for i,(name,at,body,flags)in enumerate(((b'.bunksav',ADDRESS,machine,0x60000020),
                                         (b'.bsavdat',DATA,bytes(4096),0xc0000040))):
        start=len(out);out+=body+bytes(4096-len(body))
        struct.pack_into('<8sIIIIIIHHI',out,first+i*40,name,len(body),at-pe.BASE,4096,start,0,0,0,0,flags)
    struct.pack_into('<H',out,head+6,count+2)
    for offset in (4,8):struct.pack_into('<I',out,opt+offset,struct.unpack_from('<I',raw,opt+offset)[0]+4096)
    struct.pack_into('<I',out,opt+56,DATA-pe.BASE+4096)
    for at,old,label,opcode in SPANS:
        out[at-pe.BASE:at-pe.BASE+len(old)]=bytes([opcode])+struct.pack('<i',h[label]-at-5)+b'\x90'*(len(old)-5)
    return bytes(out)


def snapshot(memory):
    names=('state','attempts','completed','native_result','world','campaign','client','selected_string_object',
           'reserved','busy','eligibility_calls','callback_refusals','writer_refusals')
    return dict(zip(names,[memory.u32(DATA+i*4)for i in range(len(names))]))
