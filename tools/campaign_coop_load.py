"""Experimental native host Load bridge for the existing co-op menu.

The original chooser selects the native save. An existing owned launcher worker
prepares it and publishes one request-bound response. This helper never writes
the save or substitutes a campaign database. Guest delivery/readiness remains a
separate gate; this image is deliberately not the default human candidate.
"""
from functools import lru_cache
import struct

from tools import campaign_coop_flow as flow
from tools import campaign_bunker_xp_cache as cache
from tools.campaign_freeport_debrief_patch import assemble

pe=flow.pe
SOURCE_SHA='dbb6da78ce81b35373920ebebd0b5aa3f1a6b0da0dced6cae3937e7acaadc7f2'
ADDRESS,DATA=0xd1a000,0xd1b000
PUMP=0x705370
PUMP_BYTES=bytes.fromhex('a06ee18b0083ec08')
PARTY=0x4f51d1
OLD_PARTY=0xd0030b
CACHE_ROUTER=0xd00560
PARTY_BYTES=b'\xe9'+struct.pack('<i',OLD_PARTY-PARTY-5)+b'\x90'
RESPONSE='core/user/alpha02-load/host-ready.bin'
MAGIC=b'A2LOAD01'
RESPONSE_SIZE=128


@lru_cache(maxsize=1)
def code():
    f=flow.code()[1]
    asm=f'''.intel_syntax noprefix
.section .text,"ax"
.global load_game,new_game,pump,button,poll,carried_party
.equ L,{DATA:#x}
.equ D,{flow.DATA:#x}
.equ M,0x948000
.equ S,0xa1fd80

# Original native button constructor consumes five stack arguments.
button:
 push dword ptr [esp+20]
 push dword ptr [esp+20]
 push dword ptr [esp+20]
 push dword ptr [esp+20]
 push dword ptr [esp+20]
 call 0x65bcb0
 cmp ebx,{f['button_table']+8:#x}
 jne button_return
 cmp edi,3
 jne button_return
 mov [L+36],eax
button_return:
 ret 20

# All GUI callbacks preserve their native event argument and machine state.
load_game:
 pushfd
 pushad
 mov ebp,esp
 sub esp,544
 and esp,-16
 fxsave [esp]
 fninit
 fldcw [esp]
 cld
 call choose
 fxrstor [esp]
 mov esp,ebp
 popad
 popfd
 ret 4

choose:
 cmp dword ptr [M],1
 jne choose_return
 cmp ecx,[D+8]
 jne choose_return
 cmp dword ptr [ecx],0x807868
 jne choose_return
 cmp dword ptr [L],1
 je choose_return
 mov [L+4],ecx
 mov dword ptr [L],0
 mov dword ptr [D+4],2
 mov ecx,D+52
 call {f['release_string']:#x}
 push 0x183
 call 0x6c4dd0
 add esp,4
 test eax,eax
 jz choose_cancel
 push 0
 push 0
 push 0
 push 0
 push dword ptr [L+4]
 mov ecx,eax
 call 0x4bcfa0
 mov esi,eax
 mov ecx,eax
 mov eax,[eax]
 call dword ptr [eax+0x2c]
 cmp eax,4
 jne choose_cancel
 mov eax,[esi+0x100]
 test eax,eax
 jz choose_cancel
 mov [D+52],eax
 inc dword ptr [eax-12]
 cmp dword ptr [L+8],0xffffffff
 je choose_error
 inc dword ptr [L+8]
 cmp dword ptr [L+80],0
 jne have_pid_function
 push offset kernel
 call dword ptr [0x7fc198]
 test eax,eax
 jz choose_error
 push offset pid_name
 push eax
 call dword ptr [0x7fc194]
 test eax,eax
 jz choose_error
 mov [L+80],eax
have_pid_function:
 call dword ptr [L+80]
 test eax,eax
 jz choose_error
 mov [L+16],eax
 push L+20
 call dword ptr [0x7fc1a8]
 mov eax,[D+52]
 mov [L+12],eax
 mov dword ptr [L+40],0
 inc dword ptr [L+44]
 mov dword ptr [L],1
 mov eax,offset preparing
 xor edx,edx
 call caption
 ret
choose_cancel:
 mov dword ptr [D+4],0
 ret
choose_error:
 mov dword ptr [L],13
 mov dword ptr [D+4],0
 inc dword ptr [L+52]
 call error_message
choose_return:
 ret

new_game:
 pushfd
 pushad
 mov ebp,esp
 sub esp,544
 and esp,-16
 fxsave [esp]
 fninit
 fldcw [esp]
 cld
 call cancel
 mov ecx,D+56
 call {f['release_string']:#x}
 fxrstor [esp]
 mov esp,ebp
 popad
 popfd
 mov dword ptr [D+4],1
 jmp {f['new_game']+10:#x}

cancel:
 mov dword ptr [L],0
 mov dword ptr [L+12],0
 mov ecx,D+52
 call {f['release_string']:#x}
 mov eax,offset load_label
 mov edx,1
 call caption
 ret

pump:
 pushfd
 pushad
 mov ebp,esp
 sub esp,544
 and esp,-16
 fxsave [esp]
 fninit
 fldcw [esp]
 cld
 call poll
 fxrstor [esp]
 mov esp,ebp
 popad
 popfd
 mov al,byte ptr [0x8be16e]
 sub esp,8
 jmp {PUMP+len(PUMP_BYTES):#x}

poll:
 cmp dword ptr [L],1
 jne poll_return
 cmp dword ptr [M],1
 jne poll_cancel
 cmp dword ptr [D+4],2
 jne poll_cancel
 mov eax,[D+8]
 cmp eax,[L+4]
 jne poll_cancel
 test eax,eax
 jz poll_cancel
 cmp dword ptr [eax],0x807868
 jne poll_cancel
 mov eax,[D+52]
 cmp eax,[L+12]
 jne poll_cancel
 call dword ptr [0x7fc14c]
 mov edx,eax
 sub eax,[L+40]
 cmp eax,100
 jb poll_return
 mov [L+40],edx
 push 0
 push 0x80
 push 3
 push 0
 push 5
 push 0x80000000
 push offset response_path
 call dword ptr [0x7fc118]
 cmp eax,-1
 je poll_return
 mov [L+84],eax
 mov dword ptr [L+88],0
 push 0
 push L+88
 push 129
 push L+128
 push eax
 call dword ptr [0x7fc0e4]
 mov [L+92],eax
 push dword ptr [L+84]
 call dword ptr [0x7fc178]
 cmp dword ptr [L+92],0
 je poll_return
 cmp dword ptr [L+88],128
 jne poll_return
 cmp dword ptr [L+128],0x4f4c3241
 jne poll_return
 cmp dword ptr [L+132],0x31304441
 jne poll_return
 mov eax,[L+8]
 cmp eax,[L+136]
 jne poll_return
 mov eax,[L+16]
 cmp eax,[L+140]
 jne poll_return
 mov esi,L+20
 mov edi,L+144
 mov ecx,4
 repe cmpsd
 jne poll_return
 mov esi,L+244
 mov ecx,3
 xor eax,eax
reserved:
 or eax,[esi]
 add esi,4
 loop reserved
 test eax,eax
 jnz poll_error
 cmp dword ptr [L+160],2
 je poll_error
 cmp dword ptr [L+160],1
 jne poll_error
 cmp dword ptr [L+168],3
 jne poll_error
 cmp dword ptr [L+172],8192
 ja poll_error
 cmp dword ptr [L+172],1
 jb poll_error
 mov esi,L+176
 xor edi,edi
 xor ebx,ebx
rows:
 mov eax,[esi]
 test eax,eax
 jz poll_error
 shr eax,16
 cmp eax,[L+172]
 jae poll_error
 cmp [esi+8],edi
 jne poll_error
 mov eax,[esi+4]
 cmp eax,1
 je row_host
 cmp eax,38
 jne poll_error
 inc ebx
 test edi,edi
 jz poll_error
row_host:
 add esi,12
 inc edi
 cmp edi,3
 jne rows
 test ebx,ebx
 jz poll_error
 mov eax,[L+176]
 cmp eax,[L+188]
 je poll_error
 cmp eax,[L+200]
 je poll_error
 mov eax,[L+188]
 cmp eax,[L+200]
 je poll_error
 # Ready is consumed before invoking the reentrant native network UI.
 mov dword ptr [L],3
 inc dword ptr [L+48]
 mov eax,offset load_label
 mov edx,1
 call caption
 mov ecx,D+56
 call {f['release_string']:#x}
 push dword ptr [0x82ea44]
 push offset bunker
 mov ecx,D+56
 call 0x6c8bf0
 mov dword ptr [D+4],1
 push 0
 call {f['start_network']:#x}
 ret
poll_cancel:
 call cancel
 ret
poll_error:
 mov dword ptr [L],13
 mov dword ptr [D+4],0
 inc dword ptr [L+52]
 mov eax,offset load_label
 mov edx,1
 call caption
 call error_message
poll_return:
 ret

# Caption values are narrow ASCII, as required by native String6c8bf0.
# Only touch the captured button while its exact owning menu is current.
caption:
 cmp dword ptr [M],1
 jne caption_return
 mov ecx,[D+8]
 cmp ecx,[L+4]
 jne caption_return
 test ecx,ecx
 jz caption_return
 cmp dword ptr [ecx],0x807868
 jne caption_return
 mov ecx,[L+36]
 test ecx,ecx
 jz caption_return
 push edx
 push eax
 push edx
 call 0x6d1350
 pop eax
 pop edx
 mov ecx,[L+36]
 mov ecx,[ecx+0x14b]
 test ecx,ecx
 jz caption_return
 add ecx,0xeb
 push eax
 push ecx
 call {f['release_string']:#x}
 pop ecx
 pop eax
 push dword ptr [0x82ea44]
 push eax
 call 0x6c8bf0
caption_return:
 ret

error_message:
 sub esp,12
 mov dword ptr [esp],0
 mov dword ptr [esp+4],0
 push dword ptr [0x82ea44]
 push offset refused
 lea ecx,[esp+16]
 call 0x6c8bf0
 mov eax,esp
 push eax
 push 4
 lea eax,[esp+16]
 push eax
 push dword ptr [L+4]
 call 0x65f900
 add esp,16
 lea ecx,[esp+8]
 call {f['release_string']:#x}
 add esp,12
 ret

# The existing saved-World/CAM loader remains in charge. Only replace its
# generation-zero spawn representative with a current, owned, living original.
# No Actor/roster/cache is constructed, moved, duplicated or reassigned here.
carried_party:
 pushfd
 pushad
 cmp dword ptr [M],1
 jne carried_forward_plain
 cmp dword ptr [0xd02000],1
 jne carried_forward_plain
 cmp dword ptr [S],3
 jne carried_forward_plain
 cmp ebp,[S+16]
 jne carried_forward_plain
 # The host keeps its selected-save binding. A joining process derives current
 # IDs from the already admitted native World, rather than a second protocol.
 cmp dword ptr [D+4],3
 je carry_join_scope
 cmp dword ptr [D+4],1
 jne carried_forward_plain
 cmp dword ptr [L],3
 jne carried_forward_plain
 mov eax,1
 jmp carry_scoped
carry_join_scope:
 mov eax,2
carry_scoped:
 mov edx,esp
 sub esp,544
 and esp,-16
 fxsave [esp]
 mov [esp+512],edx
 mov [esp+532],eax
 fninit
 fldcw [esp]
 cld
 inc dword ptr [L+64]
 mov eax,ebp
 mov edx,0x7ce
 call readable
 test eax,eax
 jz carried_invalid
 mov eax,ebx
 mov edx,349
 call readable
 test eax,eax
 jz carried_invalid
 cmp byte ptr [0x8bd851],1
 jne carried_invalid
 cmp byte ptr [ebp+0x7c9],1
 jne carried_invalid
 cmp dword ptr [ebx+0x159],2
 jne carried_forward
 mov ecx,[ebx+0x3b]
 cmp ecx,1
 je carry_host
 cmp ecx,38
 jne carried_invalid
 cmp word ptr [ebx+0x39],8
 jne carried_invalid
 jmp carry_role
carry_host:
 cmp word ptr [ebx+0x39],1
 jne carried_invalid
carry_role:
 mov [esp+516],ecx
 cmp byte ptr [ebx+4],1
 jne carried_invalid
 cmp byte ptr [ebx+8],0
 jne carried_invalid
 cmp byte ptr [ebx+0x12c],1
 jne carried_invalid
 mov edi,[ebp+0x733]
 mov eax,[ebp+0x737]
 sub eax,edi
 cmp eax,39*349
 jne carried_invalid
 imul ecx,349
 add ecx,edi
 jc carried_invalid
 cmp ecx,ebx
 jne carried_invalid
 mov edi,[ebp+0x743]
 mov edx,[ebp+0x747]
 sub edx,edi
 jc carried_invalid
 test edx,7
 jnz carried_invalid
 cmp edx,8192*8
 ja carried_invalid
 mov eax,edx
 shr eax,3
 mov [esp+528],eax
 cmp dword ptr [esp+532],2
 je carry_check_registry
 mov eax,[L+172]
 cmp eax,1
 jb carried_invalid
 cmp eax,8192
 ja carried_invalid
 shl eax,3
 cmp edx,eax
 jb carried_invalid
carry_check_registry:
 mov eax,edi
 call readable
 test eax,eax
 jz carried_invalid
 cmp dword ptr [esp+532],2
 je join_rows
 jmp carry_rows_ready

# Reuse native serialized ownership and generation fields on the guest. Accept
# exactly the three supported originals; unknown controlled Actors, duplicate
# keys or missing roles refuse admission. This writes helper metadata only.
join_rows:
 cmp dword ptr [esp+528],1
 jb carried_invalid
 mov eax,[esp+528]
 mov [L+172],eax
 mov dword ptr [L+168],3
 mov dword ptr [L+176],0
 mov dword ptr [L+188],0
 mov dword ptr [L+200],0
 mov dword ptr [esp+536],0
join_slot:
 mov ecx,[esp+536]
 mov edi,[ebp+0x743]
 lea edi,[edi+ecx*8]
 mov esi,[edi]
 test esi,esi
 jz join_next
 mov eax,esi
 mov edx,4
 call readable
 test eax,eax
 jz carried_invalid
 cmp dword ptr [esi],0x80c1d0
 jne join_next
 mov eax,esi
 mov edx,0x300
 call readable
 test eax,eax
 jz carried_invalid
 movzx edx,word ptr [edi+6]
 mov ecx,[esp+536]
 shl ecx,16
 or edx,ecx
 cmp [esi+0x146],edx
 jne carried_invalid
 mov [esp+524],edx
 mov eax,[esi+0x152]
 mov [esp+540],eax
 mov edx,28
 call readable
 test eax,eax
 jz join_unrecognized
 mov dword ptr [esp+520],0
join_key:
 mov ecx,[esp+520]
 mov edi,[keys+ecx*8]
 mov ecx,[keys+ecx*8+4]
 push esi
 mov esi,[esp+544]
 repe cmpsb
 pop esi
 je join_found
 inc dword ptr [esp+520]
 cmp dword ptr [esp+520],3
 jb join_key
join_unrecognized:
 cmp dword ptr [esi+0x163],1
 je carried_invalid
 cmp dword ptr [esi+0x163],38
 je carried_invalid
 jmp join_next
join_found:
 mov eax,[esp+520]
 imul edi,eax,12
 lea edi,[edi+L+176]
 cmp dword ptr [edi],0
 jne carried_invalid
 mov edx,[esi+0x163]
 cmp edx,1
 je join_owner
 cmp edx,38
 jne carried_invalid
join_owner:
 mov ecx,[esp+524]
 mov [edi],ecx
 mov [edi+4],edx
 mov [edi+8],eax
join_next:
 inc dword ptr [esp+536]
 mov eax,[esp+536]
 cmp eax,[esp+528]
 jb join_slot
 cmp dword ptr [L+176],0
 je carried_invalid
 cmp dword ptr [L+188],0
 je carried_invalid
 cmp dword ptr [L+200],0
 je carried_invalid
 cmp dword ptr [L+180],1
 jne carried_invalid
 cmp dword ptr [L+192],38
 je carry_rows_ready
 cmp dword ptr [L+204],38
 jne carried_invalid
carry_rows_ready:
 mov edi,[ebp+0x743]
 cmp dword ptr [L+168],3
 jne carried_invalid
 mov dword ptr [esp+520],0
carry_row:
 mov ecx,[esp+520]
 imul ecx,12
 lea esi,[ecx+L+176]
 mov eax,[esp+516]
 cmp [esi+4],eax
 jne carry_next
 mov edx,[esi]
 mov [esp+524],edx
 test edx,edx
 jz carried_invalid
 shr edx,16
 cmp edx,[L+172]
 jae carried_invalid
 lea edi,[edi+edx*8]
 mov edx,[esp+524]
 cmp [edi+6],dx
 jne carried_invalid
 mov esi,[edi]
 mov eax,esi
 mov edx,0x300
 call readable
 test eax,eax
 jz carried_invalid
 cmp dword ptr [esi],0x80c1d0
 jne carried_invalid
 mov edx,[esp+524]
 cmp [esi+0x146],edx
 jne carried_invalid
 mov eax,[esp+516]
 cmp [esi+0x163],eax
 jne carried_invalid
 cmp dword ptr [esi+0x27d],0x824c24
 jne carried_invalid
 # The ordinal is bound to the original key, as well as the current full ID.
 mov ecx,[esp+520]
 mov edi,[keys+ecx*8]
 mov edx,[keys+ecx*8+4]
 mov eax,[esi+0x152]
 push eax
 call readable
 test eax,eax
 pop edx
 jz carried_invalid
 push esi
 mov esi,edx
 # Pushing the Actor shifts the saved row index520 to524.
 mov ecx,[esp+524]
 mov ecx,[keys+ecx*8+4]
 repe cmpsb
 pop esi
 jne carried_invalid
 cmp dword ptr [esi+0x281],0
 jle carry_next
 mov eax,[esi+0x9a]
 mov [ebx+0x135],eax
 mov eax,[esi+0x9e]
 mov [ebx+0x139],eax
 mov eax,[esi+0xa2]
 mov [ebx+0x13d],eax
 mov edx,[esp+524]
 mov [S+172],edx
 mov [L+60],ebp
 cmp dword ptr [esp+516],1
 jne carry_guest_ok
 or dword ptr [S+164],1
 inc dword ptr [L+68]
 jmp carry_ok
carry_guest_ok:
 or dword ptr [S+164],2
 inc dword ptr [L+72]
carry_ok:
 fxrstor [esp]
 mov esp,[esp+512]
 popad
 popfd
 jmp 0x4f53ae
carry_next:
 mov edi,[ebp+0x743]
 inc dword ptr [esp+520]
 cmp dword ptr [esp+520],3
 jb carry_row
carried_invalid:
 inc dword ptr [S+168]
 inc dword ptr [L+76]
 mov dword ptr [S],14
 fxrstor [esp]
 mov esp,[esp+512]
 popad
 popfd
 xor eax,eax
 jmp 0x4f53b0
carried_forward:
 fxrstor [esp]
 mov esp,[esp+512]
carried_forward_plain:
 popad
 popfd
 jmp {OLD_PARTY:#x}

readable:
 cmp eax,0x10000
 jb unreadable
 test edx,edx
 jz unreadable
 cmp edx,65536
 ja unreadable
 mov ecx,eax
 add ecx,edx
 jc unreadable
 push edx
 push eax
 call dword ptr [0x7fc13c]
 test eax,eax
 sete al
 movzx eax,al
 ret
unreadable:
 xor eax,eax
 ret

keys:
 .long key0,26,key1,28,key2,28
key0:.byte {','.join(str(v)for v in ('CORE_prefab1'+chr(0)).encode('utf-16-le'))}
key1:.byte {','.join(str(v)for v in ('CORE_rec_hm09'+chr(0)).encode('utf-16-le'))}
key2:.byte {','.join(str(v)for v in ('CORE_rec_hf03'+chr(0)).encode('utf-16-le'))}
kernel:.asciz "kernel32.dll"
pid_name:.asciz "GetCurrentProcessId"
response_path:.asciz "{RESPONSE}"
bunker:.asciz "missions/alpha02-continuation/Bunker-Base.mis"
preparing:.asciz "PREPARING..."
load_label:.asciz "LOAD CAMPAIGN"
refused:.asciz "Campaign preparation failed. The original save has not been changed."
'''
    machine,symbols=assemble(asm,ADDRESS,'load_game')
    if len(machine)>4096:raise ValueError('Finite native host Load page exceeded')
    return machine,symbols


def hooks():
    machine,f=flow.code()
    constructors=[]
    for i in range(len(machine)-4):
        if machine[i]==0xe8 and flow.ADDRESS+i+5+struct.unpack_from('<i',machine,i+1)[0]==0x65bcb0:
            constructors.append(flow.ADDRESS+i)
    if len(constructors)!=1:raise ValueError('Unique owned button constructor required')
    ctor=constructors[0]
    return ((f['load_game'],machine[f['load_game']-flow.ADDRESS:f['load_game']-flow.ADDRESS+5],'load_game',0xe9),
            (f['new_game'],b'\xc7\x05'+struct.pack('<II',flow.DATA+4,1),'new_game',0xe9),
            (ctor,b'\xe8'+struct.pack('<i',0x65bcb0-ctor-5),'button',0xe8),
            (PUMP,PUMP_BYTES,'pump',0xe9),
            (PARTY,PARTY_BYTES,'carried_party',0xe9))


def transform(raw):
    if pe.sha(raw)!=SOURCE_SHA:raise ValueError('Exact default unified development image required')
    for at,old,_,_ in hooks():
        pos=flow.offset(raw,at,len(old))
        if raw[pos:pos+len(old)]!=old:raise ValueError(f'Owned Load seam differs: {at:#x}')
    legacy,legacy_symbols=cache.code(CACHE_ROUTER)
    selected,selected_symbols=cache.code(CACHE_ROUTER,load_data=DATA)
    cache_sections=[(i,s)for i,s in enumerate(pe.sections(raw))if s.address==cache.ADDRESS]
    if len(cache_sections)!=1:raise ValueError('Unique inherited cache helper required')
    cache_index,cache_section=cache_sections[0]
    if (cache_section.name!='.buxp' or cache_section.size!=len(legacy)
            or cache_section.raw_size!=4096 or cache_section.flags!=0x60000020
            or raw[cache_section.raw:cache_section.raw+4096]!=legacy+bytes(4096-len(legacy))
            or len(selected)>4096
            or any(legacy_symbols[name]!=selected_symbols[name]for name in ('dispatch','initialize'))):
        raise ValueError('Exact inherited cache page and stable entrypoints required')
    h,opt,table=pe.pe._headers(raw);n=struct.unpack_from('<H',raw,h+6)[0];header=table+n*40
    if (header+80>struct.unpack_from('<I',raw,opt+60)[0] or raw[header:header+80]!=bytes(80)
            or len(raw)%4096 or struct.unpack_from('<I',raw,opt+56)[0]>ADDRESS-pe.BASE):
        raise ValueError('Spare headers and finite non-overlapping Load pages required')
    machine,symbols=code();out=bytearray(raw);start=len(out);out+=machine+bytes(8192-len(machine))
    out[cache_section.raw:cache_section.raw+4096]=selected+bytes(4096-len(selected))
    struct.pack_into('<I',out,table+cache_index*40+8,len(selected))
    for i,(name,address,size,flags)in enumerate(((b'.coopload',ADDRESS,len(machine),0x60000020),
                                                (b'.loaddat',DATA,4096,0xc0000040))):
        struct.pack_into('<8sIIIIIIHHI',out,header+i*40,name,size,address-pe.BASE,4096,start+i*4096,0,0,0,0,flags)
    struct.pack_into('<H',out,h+6,n+2)
    for field in (4,8):struct.pack_into('<I',out,opt+field,struct.unpack_from('<I',raw,opt+field)[0]+4096)
    struct.pack_into('<I',out,opt+56,DATA-pe.BASE+4096)
    for at,old,label,opcode in hooks():
        pos=flow.offset(raw,at,len(old))
        out[pos:pos+len(old)]=bytes([opcode])+struct.pack('<i',symbols[label]-at-5)+b'\x90'*(len(old)-5)
    return bytes(out)
