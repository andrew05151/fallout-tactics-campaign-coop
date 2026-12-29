"""Select original co-op controller slots through native lobby callbacks.

Runs only after a successful header/list rebuild in the locally chosen co-op
route and one of four exact private maps. Does not ready/start, purchase actors,
change Actor ownership, replace networking or change ordinary SP/MP callbacks.
"""
from functools import lru_cache
import struct
from tools import campaign_unified_sources as pe
from tools.campaign_freeport_debrief_patch import assemble

SOURCE_SHA='3f2eb5313fcb693cd9478f465f1869ff8e4fccbdb11cfc7622a73081052376c0'
ADDRESS,DATA=0xd09000,0xd0a000
HOOK=0x484d27
DISPLACED=bytes.fromhex('e854030000')
MAPS=('missions/coop/brahminwood-alpha02-unified.mis',
      'missions/alpha02-continuation/bunker-base.mis',
      'missions/alpha02-continuation/freeport-base.mis',
      'missions/alpha02-continuation/rockfalls-base.mis')


@lru_cache(maxsize=1)
def code():
    checks=''
    for i,name in enumerate(MAPS):
        checks+=f'''
 cmp dword ptr [ebx-4],{len(name)}
 jne map_next_{i}
 mov esi,ebx
 mov edi,offset map_{i}
 mov ecx,{len(name)}
 call equal_map
 test eax,eax
 jz map_next_{i}
 mov dword ptr [D+60],{i}
 jmp map_ready
map_next_{i}:
'''
    asm=f'''.intel_syntax noprefix
.section .text,"ax"
.global header_ready,configure
.equ D,{DATA:#x}
header_ready:
 call 0x485080
 pushfd
 pushad
 cld
 mov ebp,esi
 call configure
 popad
 popfd
 ret
configure:
 cmp dword ptr [0x948000],1
 jne done
 cmp dword ptr [D+40],0
 jne done
 inc dword ptr [D+4]
 mov dword ptr [D],1
 mov [D+8],ebp
 mov dword ptr [D+36],1
 mov eax,ebp
 mov edx,0x1cb
 call readable
 test eax,eax
 jz failed
 cmp dword ptr [ebp],0x802e78
 jne failed
 cmp dword ptr [ebp+0x11c],2
 jne failed
 mov ebx,[ebp+0x19b]
 lea eax,[ebx-12]
 mov edx,12
 call readable
 test eax,eax
 jz failed
 mov edx,[ebx-4]
 test edx,edx
 jz failed
 cmp edx,240
 ja failed
 shl edx,1
 mov eax,ebx
 call readable
 test eax,eax
 jz failed
 {checks}
 jmp failed
map_ready:
 mov ebx,[ebp+0x107]
 mov [D+12],ebx
 mov eax,ebx
 mov edx,0x260
 call readable
 test eax,eax
 jz failed
 cmp dword ptr [ebx+9],0x824d34
 jne failed
 mov eax,[ebp+0x10b]
 cmp eax,[ebx+0x248]
 jne failed
 mov dword ptr [D+16],38
 mov dword ptr [D+20],8
 test eax,eax
 jz role_ready
 mov dword ptr [D+16],1
 mov dword ptr [D+20],1
role_ready:
 mov dword ptr [D+36],2
 # Exact original two-controller header; native vectors remain authoritative.
 mov esi,[ebp+0x154]
 mov eax,[ebp+0x158]
 sub eax,esi
 cmp eax,8
 jne failed
 mov eax,esi
 mov edx,8
 call readable
 test eax,eax
 jz failed
 mov edi,[ebp+0x164]
 mov eax,[ebp+0x168]
 sub eax,edi
 cmp eax,8
 jne failed
 mov eax,edi
 mov edx,8
 call readable
 test eax,eax
 jz failed
 xor ecx,ecx
 xor ebx,ebx
player_header_loop:
 mov eax,[esi+ecx*4]
 cmp eax,1
 jne guest_header
 cmp dword ptr [edi+ecx*4],1
 jne failed
 test ebx,1
 jnz failed
 or ebx,1
 jmp header_id_ready
guest_header:
 cmp eax,38
 jne failed
 cmp dword ptr [edi+ecx*4],8
 jne failed
 test ebx,2
 jnz failed
 or ebx,2
header_id_ready:
 cmp eax,[D+16]
 jne header_id_next
 mov [D+48],ecx
header_id_next:
 inc ecx
 cmp ecx,2
 jb player_header_loop
 cmp ebx,3
 jne failed
 mov eax,[ebp+0x144]
 mov edx,[ebp+0x148]
 sub edx,eax
 cmp edx,8
 jne failed
 call readable
 test eax,eax
 jz failed
 mov esi,[ebp+0x134]
 mov edi,[ebp+0x138]
 sub edi,esi
 cmp edi,4
 jb failed
 cmp edi,32*4
 ja failed
 test edi,3
 jnz failed
 mov eax,esi
 mov edx,edi
 call readable
 test eax,eax
 jz failed
 shr edi,2
 xor ecx,ecx
 mov dword ptr [D+24],0
team_find:
 mov eax,[D+20]
 cmp eax,[esi+ecx*4]
 jne team_next
 cmp dword ptr [D+24],0
 jne failed
 lea eax,[ecx+1]
 mov [D+24],eax
team_next:
 inc ecx
 cmp ecx,edi
 jb team_find
 cmp dword ptr [D+24],0
 je failed
 mov eax,[ebp+0x1a3]
 call dropdown
 test eax,eax
 jz failed
 mov eax,[ebp+0x19f]
 call dropdown
 test eax,eax
 jz failed
 mov dword ptr [D+40],1
 mov dword ptr [D+36],3
 push dword ptr [D+24]
 mov ecx,[ebp+0x1a3]
 call 0x6df940
 mov ecx,[ebp+0x1a3]
 call 0x6df9c0
 cmp eax,[D+24]
 jne failed
 push 0
 mov ecx,ebp
 call 0x485ac0
 inc dword ptr [D+52]
 mov ebx,[D+12]
 movzx eax,word ptr [ebx+0x138]
 cmp eax,[D+20]
 jne failed
 mov dword ptr [D+36],4
 mov ecx,ebp
 call 0x484e90
 xor esi,esi
 xor edi,edi
filtered_player:
 push esi
 mov ecx,ebp
 call 0x484d50
 test al,al
 jz filtered_next
 inc edi
 cmp esi,[D+48]
 je player_found
filtered_next:
 inc esi
 cmp esi,2
 jb filtered_player
 jmp failed
player_found:
 mov [D+28],edi
 mov dword ptr [D+36],5
 push edi
 mov ecx,[ebp+0x19f]
 call 0x6df940
 mov ecx,[ebp+0x19f]
 call 0x6df9c0
 cmp eax,[D+28]
 jne failed
 push 0
 mov ecx,ebp
 call 0x485a20
 inc dword ptr [D+56]
 mov ebx,[D+12]
 movzx eax,byte ptr [ebx+0x10b]
 cmp eax,[D+16]
 jne failed
 movzx eax,word ptr [ebx+0x138]
 cmp eax,[D+20]
 jne failed
 inc dword ptr [D+32]
 mov dword ptr [D],2
 mov dword ptr [D+36],0
 mov dword ptr [D+40],0
 ret
failed:
 mov dword ptr [D],14
 mov dword ptr [D+40],0
done:
 ret
dropdown:
 push eax
 mov edx,0x12b
 call readable
 test eax,eax
 pop edx
 jz bad_dropdown
 cmp dword ptr [edx],0x802ce0
 jne bad_dropdown
 mov eax,1
 ret
bad_dropdown:
 xor eax,eax
 ret
equal_map:
 # Native paths are relative ASCII names held in UTF-16 Strings. Match the
 # whole bounded string, accepting case and the native Windows slash form.
 movzx eax,word ptr [esi]
 cmp eax,0x5c
 jne case_fold
 mov eax,0x2f
case_fold:
 cmp eax,0x41
 jb folded
 cmp eax,0x5a
 ja folded
 add eax,32
folded:
 cmp ax,[edi]
 jne different
 add esi,2
 add edi,2
 loop equal_map
 mov eax,1
 ret
different:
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
    for i,name in enumerate(MAPS):
        asm+=f'map_{i}:\n .byte '+','.join(str(v)for v in name.encode('utf-16-le'))+'\n'
    machine,symbols=assemble(asm,ADDRESS,'header_ready')
    if len(machine)>4096:raise ValueError('Finite lobby RX page exceeded')
    return machine,symbols


def transform(raw):
    if pe.sha(raw)!=SOURCE_SHA:raise ValueError('Exact accepted Bunker-fixed unified input required')
    if raw[HOOK-pe.BASE:HOOK-pe.BASE+5]!=DISPLACED:raise ValueError('Native successful header callback differs')
    h,opt,table=pe.pe._headers(raw);count=struct.unpack_from('<H',raw,h+6)[0];header=table+count*40
    if (header+80>struct.unpack_from('<I',raw,opt+60)[0]or raw[header:header+80]!=bytes(80)
            or len(raw)%4096 or struct.unpack_from('<I',raw,opt+56)[0]>ADDRESS-pe.BASE):
        raise ValueError('Spare headers and non-overlapping finite lobby pages required')
    machine,_=code();out=bytearray(raw);start=len(out);out+=machine+bytes(8192-len(machine))
    for i,(name,at,size,flags)in enumerate(((b'.cooplby',ADDRESS,len(machine),0x60000020),(b'.lbydata',DATA,4096,0xc0000040))):
        struct.pack_into('<8sIIIIIIHHI',out,header+i*40,name,size,at-pe.BASE,4096,start+i*4096,0,0,0,0,flags)
    struct.pack_into('<H',out,h+6,count+2)
    for field in (4,8):struct.pack_into('<I',out,opt+field,struct.unpack_from('<I',raw,opt+field)[0]+4096)
    struct.pack_into('<I',out,opt+56,DATA-pe.BASE+4096)
    out[HOOK-pe.BASE:HOOK-pe.BASE+5]=b'\xe8'+struct.pack('<i',ADDRESS-HOOK-5)
    return bytes(out)
