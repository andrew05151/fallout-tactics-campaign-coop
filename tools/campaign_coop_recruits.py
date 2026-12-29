"""Finish only the already registered empty co-op MP purchase pane natively.

Original4d8210 performs submission/cleanup/Close(4) after the real modal loop's
first callback. Registration only arms the pane: RunLoop rearms its predicate.
No actor purchases, fake result, modal-loop bypass or SP Recruits changes.
"""
from functools import lru_cache
import struct
from tools import campaign_unified_sources as pe
from tools.campaign_freeport_debrief_patch import assemble

SOURCE_SHA='21c506c53b63304753f80ed860152ca2b7424505ff162ec4b9b359291b9560e7'
ADDRESS,DATA=0xd0b000,0xd0c000
LOBBY=0xd0a000
HOOKS=((0x727067,bytes.fromhex('05f8000000'),'modal'),
       (0x736f90,bytes.fromhex('803f00745f'),'loop_done'),
       (0x485233,bytes.fromhex('668b91380100003bd3'),'team_label'))


@lru_cache(maxsize=1)
def code():
    asm=f'''.intel_syntax noprefix
.section .text,"ax"
.global modal,loop_done,team_label
.equ D,{DATA:#x}
.equ L,{LOBBY:#x}
modal:
 cmp dword ptr [0x948000],1
 jne modal_original
 cmp dword ptr [esp+4],0x6c61ba
 jne modal_original
 cmp dword ptr [esp+20],0x63892a
 jne modal_original
 cmp dword ptr [esp+12],1
 jne modal_original
 pushfd
 pushad
 mov ebp,esp
 sub esp,544
 and esp,-16
 fxsave [esp]
 fninit
 fldcw [esp]
 cld
 mov edi,[ebp+28]
 cmp edi,[ebp+44]
 jne modal_restore
 mov esi,[ebp+4]
 xor ebx,ebx
 call finish_empty
modal_restore:
 fxrstor [esp]
 mov esp,ebp
 popad
 popfd
modal_original:
 add eax,0xf8
 jmp 0x72706c

loop_done:
 pushfd
 cmp dword ptr [0x948000],1
 jne loop_original
 cmp dword ptr [esp+12],0x727072
 jne loop_original
 cmp dword ptr [D],3
 jne loop_original
 pushad
 mov ebp,esp
 sub esp,544
 and esp,-16
 fxsave [esp]
 fninit
 fldcw [esp]
 cld
 mov edi,[D+8]
 lea eax,[edi+0xf8]
 cmp eax,[ebp]
 jne loop_restore
 mov esi,[D+12]
 mov ebx,1
 call finish_empty
loop_restore:
 fxrstor [esp]
 mov esp,ebp
 popad
loop_original:
 popfd
 cmp byte ptr [edi],0
 je loop_closed
 jmp 0x736f95
loop_closed:
 jmp 0x736ff4

finish_empty:
 cmp dword ptr [D+24],0
 jne unchanged
 inc dword ptr [D+4]
 mov [D+52],ebx
 mov dword ptr [D],1
 mov dword ptr [D+28],1
 mov [D+8],edi
 mov eax,edi
 mov edx,0x198
 call readable
 test eax,eax
 jz refused
 cmp dword ptr [edi],0x808d94
 jne refused
 cmp byte ptr [edi+0xf8],1
 jne refused
 mov al,[edi+0xf7]
 and al,0x30
 cmp al,0x30
 jne refused
 mov [D+12],esi
 mov eax,esi
 mov edx,0x177
 call readable
 test eax,eax
 jz refused
 cmp [esi+0x173],edi
 jne refused
 cmp [edi+0xb7],esi
 jne refused
 mov dword ptr [D+28],2
 cmp dword ptr [L],2
 jne refused
 mov ebx,[edi+0x147]
 mov [D+16],ebx
 cmp ebx,[L+12]
 jne refused
 mov eax,ebx
 mov edx,0x260
 call readable
 test eax,eax
 jz refused
 cmp dword ptr [ebx+9],0x824d34
 jne refused
 movzx eax,byte ptr [ebx+0x10b]
 cmp eax,[L+16]
 jne refused
 cmp eax,1
 je valid_owner
 cmp eax,38
 jne refused
valid_owner:
 movzx eax,word ptr [ebx+0x138]
 cmp eax,[L+20]
 jne refused
 mov dword ptr [D+28],3
 lea ecx,[edi+0x12f]
 mov edx,6
empty_slots:
 cmp dword ptr [ecx],0
 jne refused
 add ecx,4
 dec edx
 jnz empty_slots
 mov eax,[0x8bc564]
 mov [D+36],eax
 mov edx,0x800
 call readable
 test eax,eax
 jz refused
 mov eax,[D+36]
 mov eax,[eax+0x743]
 mov edx,8
 call readable
 test eax,eax
 jz refused
 mov eax,[D+36]
 mov eax,[eax+0x743]
 mov eax,[eax]
 mov edx,4
 call readable
 test eax,eax
 jz refused
 mov eax,[D+36]
 mov eax,[eax+0x743]
 mov eax,[eax]
 mov eax,[eax]
 mov edx,0x2c
 call readable
 test eax,eax
 jz refused
 # Original cleanup also releases the pane's native preview Actor vector.
 mov eax,[edi+0x102]
 mov edx,[edi+0x106]
 sub edx,eax
 cmp edx,512*4
 ja refused
 test edx,3
 jnz refused
 test edx,edx
 jz native_done
 call readable
 test eax,eax
 jz refused
native_done:
 cmp dword ptr [D+52],0
 jnz complete
 mov dword ptr [D],3
 mov dword ptr [D+28],0
 ret
complete:
 inc dword ptr [D+40]
 mov dword ptr [D+24],1
 mov dword ptr [D+28],4
 mov eax,[esi+0x16f]
 mov [D+44],eax
 mov ecx,edi
 call 0x4d8210
 inc dword ptr [D+20]
 mov eax,[edi+0xb3]
 mov [D+32],eax
 mov eax,[esi+0x16f]
 mov [D+48],eax
 cmp byte ptr [edi+0xf8],0
 jne refused
 cmp dword ptr [edi+0xb3],4
 jne refused
 cmp [esi+0x173],edi
 je refused
 mov dword ptr [D],2
 mov dword ptr [D+28],0
 mov dword ptr [D+24],0
 ret
refused:
 mov dword ptr [D],14
 mov dword ptr [D+24],0
unchanged:
 ret

team_label:
 mov dx,[ecx+0x138]
 pushfd
 pushad
 cmp dword ptr [0x948000],1
 jne original_compare
 cmp dword ptr [L],2
 jne original_compare
 cmp [L+8],esi
 jne original_compare
 cmp [L+12],ecx
 jne original_compare
 cmp dword ptr [esi],0x802e78
 jne original_compare
 cmp dword ptr [esi+0x11c],2
 jne original_compare
 cmp edx,[L+20]
 jne original_compare
 movzx eax,byte ptr [ecx+0x10b]
 cmp eax,[L+16]
 jne original_compare
 mov eax,[esi+0x134]
 cmp eax,0x10000
 jb original_compare
 mov ecx,[esi+0x138]
 sub ecx,eax
 cmp ecx,4
 jb original_compare
 cmp ecx,32*4
 ja original_compare
 test ecx,3
 jnz original_compare
 mov ebx,[esi+0x128]
 sub ebx,[esi+0x124]
 cmp ecx,ebx
 jne original_compare
 shr ecx,2
 cmp edi,ecx
 jae original_compare
 mov eax,[eax+edi*4]
 # Replace the saved flags with our compare operand; only MOV/CMP/TEST/SHR
 # above, so non-arithmetic flags survive.
 # Final CMP sets exactly the native branch flags without clobbering any GPR.
 mov [esp+32],eax
 popad
 cmp edx,[esp]
 lea esp,[esp+4]
 jmp 0x48523c
original_compare:
 popad
 popfd
 cmp edx,ebx
 jmp 0x48523c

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
 call dword ptr [0x7fc13c]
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
    machine,symbols=assemble(asm,ADDRESS,'modal')
    if len(machine)>4096:raise ValueError('Finite co-op purchases RX page exceeded')
    return machine,symbols


def transform(raw):
    if pe.sha(raw)!=SOURCE_SHA:raise ValueError('Exact accepted automatic-lobby candidate required')
    for at,old,_ in HOOKS:
        if raw[at-pe.BASE:at-pe.BASE+len(old)]!=old:raise ValueError('Original modal/team hook identity differs')
    h,opt,table=pe.pe._headers(raw);n=struct.unpack_from('<H',raw,h+6)[0];header=table+n*40
    if (header+80>struct.unpack_from('<I',raw,opt+60)[0]or raw[header:header+80]!=bytes(80)
            or len(raw)%4096 or struct.unpack_from('<I',raw,opt+56)[0]>ADDRESS-pe.BASE):
        raise ValueError('Spare headers and non-overlapping finite purchases pages required')
    machine,symbols=code();out=bytearray(raw);start=len(out);out+=machine+bytes(8192-len(machine))
    for i,(name,at,size,flags)in enumerate(((b'.coopbuy',ADDRESS,len(machine),0x60000020),(b'.buydata',DATA,4096,0xc0000040))):
        struct.pack_into('<8sIIIIIIHHI',out,header+i*40,name,size,at-pe.BASE,4096,start+i*4096,0,0,0,0,flags)
    struct.pack_into('<H',out,h+6,n+2)
    for field in (4,8):struct.pack_into('<I',out,opt+field,struct.unpack_from('<I',raw,opt+field)[0]+4096)
    struct.pack_into('<I',out,opt+56,DATA-pe.BASE+4096)
    for at,old,label in HOOKS:
        out[at-pe.BASE:at-pe.BASE+len(old)]=b'\xe9'+struct.pack('<i',symbols[label]-at-5)+b'\x90'*(len(old)-5)
    return bytes(out)
