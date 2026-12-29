"""Initialize original native Player delta records after saved Bunker admission.

Combat and XP mutation remain original. Validate every native roster/cache before
calling append-only4e22d0, including NPCs and empty Players. Never retry partial
initialization. Other contexts tail-forward to the accepted composed dispatcher.
"""
from functools import lru_cache
import struct
from tools import campaign_unified_sources as pe
from tools.campaign_freeport_debrief_patch import assemble

SOURCE_SHA='5eeee3efc67eab77cbffdcef29c7765aaf8c6e7d10e68f93f5cdd73516695fae'
ADDRESS,DATA=0xd07000,0xd08000
HOOK=0x637619
ADMISSION=0xa1fd80
MAX_SLOTS=8192
MAP='user/$$current$$/bunker01.sav'


@lru_cache(maxsize=4)
def code(old_target,*,load_data=0):
    path=(MAP+'\0').encode('utf-16-le')
    scope=count=identity=''
    if load_data:
        scope=f'''
 mov dword ptr [D+60],0
 cmp dword ptr [0x948000],1
 jne pinned_rosters
 cmp ebp,[{load_data+60:#x}]
 jne pinned_rosters
 cmp dword ptr [{load_data+168:#x}],3
 jne invalid
 mov dword ptr [D+60],1
pinned_rosters:
'''
        count=f'''
 cmp dword ptr [D+60],1
 jne pinned_count
 xor ecx,ecx
 xor edx,edx
selected_count:
 imul edi,ecx,12
 cmp [edi+{load_data+180:#x}],ebx
 jne selected_count_next
 inc edx
selected_count_next:
 inc ecx
 cmp ecx,3
 jb selected_count
 test edx,edx
 jz invalid
 cmp eax,edx
 jne invalid
 jmp player_cache
pinned_count:
'''
        identity=f'''
 cmp ebx,1
 je selected_human
 cmp ebx,38
 jne actor_ready
selected_human:
 cmp dword ptr [D+60],1
 jne pinned_identity
 xor edx,edx
selected_identity:
 imul edx,edx,12
 cmp [edx+{load_data+176:#x}],ecx
 jne selected_identity_next
 cmp [edx+{load_data+180:#x}],ebx
 je actor_ready
selected_identity_next:
 mov edx,[D+52]
 inc edx
 mov [D+52],edx
 cmp edx,3
 jb selected_identity
 jmp invalid
pinned_identity:
'''
        # D+52 is temporary metadata-row ordinal, not native Player cache state.
        identity=' mov dword ptr [D+52],0\n'+identity
    asm=f'''.intel_syntax noprefix
.section .text,"ax"
.global dispatch,initialize
.equ D,{DATA:#x}
.equ S,{ADMISSION:#x}
dispatch:
 pushfd
 cmp dword ptr [0xd02000],1
 je bunker
 popfd
 jmp {old_target:#x}
bunker:
 popfd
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
 cmp byte ptr [0x8bdd82],0
 jne refused
 cmp dword ptr [S+164],3
 jne refused
 cmp dword ptr [D],0
 jne refused
 mov [D+4],eax
 mov edx,[eax+0x2eb]
 cmp edx,2
 jb refused
 cmp edx,0x7fffffff
 ja refused
 mov [D+48],edx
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
 mov eax,[0x8bdd2c]
 mov edx,0x24
 call readable
 test eax,eax
 jz refused
 mov eax,[0x8bdd2c]
 mov esi,[eax+0x10]
 mov eax,esi
 mov edx,{len(path)}
 call readable
 test eax,eax
 jz refused
 mov edi,offset expected_map
 mov ecx,{len(path)}
 cld
 repe cmpsb
 jne refused
 mov dword ptr [D+16],0
 call validate
 test eax,eax
 jz refused
 mov dword ptr [D],1
 mov eax,[D+4]
 mov esi,[eax+0x733]
 xor ebx,ebx
build_loop:
 cmp dword ptr [esi+0x4f],0
 je build_next
 mov ecx,esi
 call 0x4e22d0
 inc dword ptr [D+64+ebx*4]
 cmp ebx,1
 je built_host
 cmp ebx,38
 je built_guest
 inc dword ptr [D+56]
 jmp build_next
built_host:
 inc dword ptr [D+8]
 jmp build_next
built_guest:
 inc dword ptr [D+12]
build_next:
 add esi,349
 inc ebx
 cmp ebx,39
 jb build_loop
 mov dword ptr [D+16],1
 call validate
 test eax,eax
 jz refused
 mov eax,[D+4]
 mov edx,[D+48]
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
 cld
 xor eax,eax
 mov edi,D+512
 mov ecx,256
 rep stosd
 mov ebp,[D+4]
 {scope}
 mov eax,ebp
 mov edx,0x800
 call readable
 test eax,eax
 jz invalid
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
 cmp edx,995*8
 jb invalid
 cmp edx,{MAX_SLOTS}*8
 ja invalid
 test edx,7
 jnz invalid
 call readable
 test eax,eax
 jz invalid
 mov esi,[ebp+0x733]
 xor ebx,ebx
player_loop:
 mov [D+20],ebx
 cmp dword ptr [esi],0x80942c
 jne invalid
 cmp [esi+0x3b],ebx
 jne invalid
 mov eax,[esi+0x4f]
 cmp eax,128
 ja invalid
 cmp ebx,1
 je human
 cmp ebx,38
 je human
 cmp eax,0
 je player_cache
 cmp dword ptr [esi+0x159],1
 jne invalid
 jmp player_cache
human:
 cmp dword ptr [esi+0x159],2
 jne invalid
 cmp byte ptr [esi+4],1
 jne invalid
 cmp byte ptr [esi+8],0
 jne invalid
 cmp byte ptr [esi+0x12c],1
 jne invalid
 {count}
 mov edx,1
 cmp ebx,38
 je human_count
 inc edx
human_count:
 cmp eax,edx
 jne invalid
player_cache:
 mov eax,[esi+0x14d]
 mov [D+44],eax
 cmp dword ptr [D+16],0
 jne post_cache
 cmp eax,[esi+0x151]
 jne invalid
 cmp eax,[esi+0x155]
 jne invalid
 test eax,eax
 jz roster_ready
 mov edx,4
 call readable
 test eax,eax
 jz invalid
 jmp roster_ready
post_cache:
 mov edx,[esi+0x4f]
 imul edx,edx,123
 mov ecx,[esi+0x151]
 sub ecx,eax
 cmp ecx,edx
 jne invalid
 mov ecx,[esi+0x151]
 cmp ecx,[esi+0x155]
 ja invalid
 mov ecx,[esi+0x155]
 sub ecx,eax
 cmp ecx,128*123
 ja invalid
 test edx,edx
 jz roster_ready
 call readable
 test eax,eax
 jz invalid
roster_ready:
 mov eax,[esi+0x4b]
 mov edx,12
 call readable
 test eax,eax
 jz invalid
 mov edi,[esi+0x4b]
 mov [D+28],edi
 mov [D+32],edi
 mov edi,[edi]
 mov dword ptr [D+24],0
node_loop:
 mov eax,[D+24]
 cmp eax,[esi+0x4f]
 jae roster_done
 cmp edi,[D+28]
 je invalid
 mov eax,edi
 mov edx,12
 call readable
 test eax,eax
 jz invalid
 mov eax,[D+32]
 cmp [edi+4],eax
 jne invalid
 mov ecx,[edi+8]
 mov eax,ecx
 shr eax,16
 mov [D+36],eax
 cmp eax,{MAX_SLOTS}
 jae invalid
 bts dword ptr [D+512],eax
 jc invalid
 mov edx,[ebp+0x743]
 lea edx,[edx+eax*8]
 lea eax,[edx+8]
 cmp eax,[ebp+0x747]
 ja invalid
 cmp word ptr [edx+6],cx
 jne invalid
 mov eax,[edx]
 mov [D+40],eax
 mov edx,0x1100
 call readable
 test eax,eax
 jz invalid
 mov eax,[D+40]
 cmp dword ptr [eax],0x80c1d0
 jne invalid
 cmp [eax+0x146],ecx
 jne invalid
 cmp [eax+0x163],ebx
 jne invalid
 {identity}
 cmp ebx,1
 jne guest_id
 cmp ecx,953*65536
 je actor_ready
 cmp ecx,971*65536
 jne invalid
 jmp actor_ready
guest_id:
 cmp ebx,38
 jne actor_ready
 cmp ecx,994*65536
 jne invalid
actor_ready:
 cmp dword ptr [D+16],0
 je node_next
 mov edx,[D+24]
 cmp [eax+0xff9],edx
 jne invalid
 imul eax,edx,123
 add eax,[D+44]
 mov edx,[eax+0x6c]
 cmp edx,[eax+0x70]
 jne invalid
 cmp edx,[eax+0x74]
 jne invalid
node_next:
 mov [D+32],edi
 mov edi,[edi]
 inc dword ptr [D+24]
 jmp node_loop
roster_done:
 cmp edi,[D+28]
 jne invalid
 mov eax,[D+32]
 cmp [edi+4],eax
 jne invalid
 add esi,349
 inc ebx
 cmp ebx,39
 jb player_loop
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
expected_map:
 .byte '''+','.join(str(v)for v in path)+'\n'
    return assemble(asm,ADDRESS,'dispatch')


def transform(raw):
    if pe.sha(raw)!=SOURCE_SHA:raise ValueError('Exact accepted unified Alt prototype required')
    old=raw[HOOK-pe.BASE:HOOK-pe.BASE+5]
    if old[0]!=0xe8:raise ValueError('Exact existing composed CALL required')
    target=HOOK+5+struct.unpack_from('<i',old,1)[0]
    if not 0xd00000<=target<0xd02000:raise ValueError('Existing composed router required')
    machine,symbols=code(target)
    if len(machine)>4096:raise ValueError('Finite native cache RX page exceeded')
    h,opt,table=pe.pe._headers(raw);count=struct.unpack_from('<H',raw,h+6)[0];header=table+count*40
    if (header+80>struct.unpack_from('<I',raw,opt+60)[0] or raw[header:header+80]!=bytes(80)
            or len(raw)%4096 or struct.unpack_from('<I',raw,opt+56)[0]>ADDRESS-pe.BASE):
        raise ValueError('Spare headers/non-overlapping native cache pages required')
    out=bytearray(raw);start=len(out);out+=machine+bytes(8192-len(machine))
    for i,(name,at,size,flags)in enumerate(((b'.buxp',ADDRESS,len(machine),0x60000020),(b'.buxpdata',DATA,4096,0xc0000040))):
        struct.pack_into('<8sIIIIIIHHI',out,header+i*40,name,size,at-pe.BASE,4096,start+i*4096,0,0,0,0,flags)
    struct.pack_into('<H',out,h+6,count+2)
    for field in (4,8):struct.pack_into('<I',out,opt+field,struct.unpack_from('<I',raw,opt+field)[0]+4096)
    struct.pack_into('<I',out,opt+56,DATA-pe.BASE+4096)
    out[HOOK-pe.BASE:HOOK-pe.BASE+5]=b'\xe8'+struct.pack('<i',symbols['dispatch']-HOOK-5)
    return bytes(out)
