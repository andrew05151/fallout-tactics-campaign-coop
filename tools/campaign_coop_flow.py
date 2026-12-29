"""Original-style co-op submenu and native New/Join routing.

Load uses the original chooser and safely refuses unsupported selected saves.
Connected save admission/transport is still a separate required increment.
Native SP/MP, network providers, Host settings and Join/password UI are retained.
"""
from functools import lru_cache
import struct
from tools import campaign_unified_sources as pe
from tools import campaign_coop_menu as menu
from tools import campaign_coop_recruits as purchases
from tools.campaign_freeport_debrief_patch import assemble

SOURCE_SHA='15d85afe5057d734ca9fd6ca668ad00e821a4dd41bf4c093c729fe051f6cc8a9'
ADDRESS,DATA=0xd0d000,0xd0e000
CALLBACKS=((0x4a9017,0x4a9a20,'host_role'),(0x4a8ecc,0x4a9820,'join_role'))
CALL_HOOKS=('new_map','new_header','row_join')


def offset(raw,address,size):
    matches=[s.raw+address-s.address for s in pe.sections(raw)
             if s.address<=address and address+size<=s.address+s.raw_size]
    if len(matches)!=1:raise ValueError('Unique mapped flow instruction span required')
    return matches[0]


def hooks():
    old=purchases.code()[1];m=menu.code()[1]
    prefix=lambda value:b'\x9c\xc7\x05'+struct.pack('<II',menu.STATE,value)
    return ((m['cooperative'],prefix(1),'open_menu'),
      (m['single_player'],prefix(0),'single_player'),
      (m['multiplayer'],prefix(0),'multiplayer'),
      (0x4ca220,bytes.fromhex('64a100000000'),'menu_key'),
      (0x727067,b'\xe9'+struct.pack('<i',old['modal']-0x72706c),'modal_arm'),
      (0x736f90,b'\xe9'+struct.pack('<i',old['loop_done']-0x736f95),'loop_host'),
      (0x4a9d92,bytes.fromhex('e889faffff'),'row_join'),
      (0x483588,bytes.fromhex('e8f3582400'),'new_map'),
      (0x4847f1,bytes.fromhex('e86a030000'),'new_header'))


@lru_cache(maxsize=1)
def code():
    old=purchases.code()[1];m=menu.code()[1]
    asm=f'''.intel_syntax noprefix
.section .text,"ax"
.global open_menu,single_player,multiplayer,menu_key,modal_arm,loop_host
.global new_map,new_header,host_role,join_role,row_join,new_game,join_game,load_game,back
.equ D,{DATA:#x}
.equ M,{menu.STATE:#x}
open_menu:
 push ebp
 mov ebp,esp
 sub esp,64
 push ebx
 push esi
 push edi
 cld
 mov dword ptr [M],1
 inc dword ptr [M+8]
 mov dword ptr [D+4],0
 mov dword ptr [D+12],0
 mov dword ptr [D+8],0
 mov dword ptr [D+28],0
 mov dword ptr [D],0
 push 0xfa
 call 0x6c4dd0
 add esp,4
 test eax,eax
 jz menu_failed
 mov esi,eax
 mov dword ptr [ebp-16],0
 mov dword ptr [ebp-12],0
 mov dword ptr [ebp-8],800
 mov dword ptr [ebp-4],600
 lea eax,[ebp-16]
 push eax
 push dword ptr [0x8bddb8]
 mov ecx,esi
 call 0x6c5d00
 mov dword ptr [esi],0x807868
 mov dword ptr [esi+0x10],0x807860
 mov [D+8],esi
 # Original SP background, using the native String and image constructors.
 push 0x100
 call 0x6c4dd0
 add esp,4
 test eax,eax
 jz menu_failed_live
 mov edi,eax
 push dword ptr [0x82ea44]
 push offset background
 lea ecx,[ebp-20]
 call 0x6c8bf0
 mov dword ptr [ebp-28],0
 mov dword ptr [ebp-24],0
 lea eax,[ebp-20]
 push eax
 lea eax,[ebp-28]
 push eax
 push esi
 mov ecx,edi
 call 0x718a40
 lea ecx,[ebp-20]
 call release_string
 mov ebx,offset button_table
 mov edi,4
 mov dword ptr [ebp-16],520
 mov dword ptr [ebp-12],50
 mov dword ptr [ebp-8],0
 mov dword ptr [ebp-4],0
make_buttons:
 push 0x15b
 call 0x6c4dd0
 add esp,4
 test eax,eax
 jz menu_failed_live
 mov [ebp-60],eax
 push dword ptr [0x82ea44]
 push dword ptr [ebx]
 lea ecx,[ebp-20]
 call 0x6c8bf0
 push 0
 push dword ptr [ebx+4]
 lea eax,[ebp-40]
 push eax
 mov ecx,esi
 call 0x4ce6e0
 push 0
 lea eax,[ebp-20]
 push eax
 lea eax,[ebp-40]
 push eax
 lea eax,[ebp-16]
 push eax
 push esi
 mov ecx,[ebp-60]
 call 0x65bcb0
 mov [ebp-60],eax
 inc dword ptr [D+28]
 mov ecx,[ebp-40]
 test ecx,ecx
 je no_delegate
 lea eax,[ebp-40]
 push eax
 call 0x6c7d40
no_delegate:
 lea ecx,[ebp-20]
 call release_string
 mov eax,[ebp-60]
 mov ecx,[eax+0xcf]
 sub ecx,[eax+0xc7]
 add ecx,6
 add [ebp-12],ecx
 add ebx,8
 dec edi
 jnz make_buttons
 mov dword ptr [D],5
 jmp menu_return
menu_failed_live:
 inc dword ptr [D+32]
 mov dword ptr [D],14
 # Native Back retires the partially constructed screen and rebuilds Main.
 push 0
 mov ecx,esi
 call back
 jmp menu_return
menu_failed:
 inc dword ptr [D+32]
 mov dword ptr [D],14
 mov dword ptr [M],0
menu_return:
 pop edi
 pop esi
 pop ebx
 mov esp,ebp
 pop ebp
 ret 4

release_string:
 mov eax,[ecx]
 test eax,eax
 jz string_done
 mov dword ptr [ecx],0
 sub eax,12
 dec dword ptr [eax]
 jnz string_done
 push eax
 call 0x6c4e50
 add esp,4
string_done:
 ret

single_player:
 mov dword ptr [D+4],0
 mov dword ptr [D+8],0
 mov dword ptr [D+12],0
 pushfd
 mov dword ptr [M],0
 jmp {m['single_player']+11:#x}
multiplayer:
 mov dword ptr [D+4],0
 mov dword ptr [D+8],0
 mov dword ptr [D+12],0
 pushfd
 mov dword ptr [M],0
 jmp {m['multiplayer']+11:#x}

back:
 mov dword ptr [D+4],0
 mov dword ptr [D+8],0
 mov dword ptr [D+12],0
 mov dword ptr [M],0
 inc dword ptr [D+76]
 jmp 0x6c62c0
menu_key:
 pushfd
 cmp dword ptr [M],1
 jne ordinary_key
 cmp ecx,[D+8]
 jne ordinary_key
 cmp byte ptr [esp+8],0x0b
 jne blocked_key
 popfd
 push 0
 call back
 mov al,1
 ret 12
blocked_key:
 inc dword ptr [D+80]
 popfd
 mov al,1
 ret 12
ordinary_key:
 popfd
 mov eax,fs:0
 jmp 0x4ca226

new_game:
 mov dword ptr [D+4],1
 inc dword ptr [D+64]
 cmp dword ptr [D+56],0
 jne start_network
 push dword ptr [0x82ea44]
 push offset mission1
 mov ecx,D+56
 call 0x6c8bf0
 jmp start_network
join_game:
 mov dword ptr [D+4],3
 inc dword ptr [D+68]
start_network:
 mov dword ptr [M],1
 mov dword ptr [D+12],0
 mov dword ptr [D+16],0
 mov dword ptr [D+24],0
 mov dword ptr [D+100],0
 mov dword ptr [D+104],0
 push 1
 call 0x6c0c10
 ret 4

load_game:
 push ebx
 push esi
 push edi
 mov esi,ecx
 mov dword ptr [D+4],2
 mov dword ptr [D],5
 mov dword ptr [D+40],0
 inc dword ptr [D+36]
 mov ecx,D+52
 call release_string
 push 0x183
 call 0x6c4dd0
 add esp,4
 test eax,eax
 jz load_return
 push 0
 push 0
 push 0
 push 0
 push esi
 mov ecx,eax
 call 0x4bcfa0
 mov edi,eax
 mov ecx,eax
 mov eax,[eax]
 call dword ptr [eax+0x2c]
 mov [D+40],eax
 cmp eax,4
 jne load_return
 # Retain the chosen native String before the deferred chooser destruction.
 mov ecx,D+52
 call release_string
 mov eax,[edi+0x100]
 mov [D+52],eax
 inc dword ptr [eax-12]
 mov dword ptr [D],6
 # Native message dialog. Connected save admission is intentionally not faked.
 sub esp,12
 mov dword ptr [esp],0
 mov dword ptr [esp+4],0
 push dword ptr [0x82ea44]
 push offset unsupported
 lea ecx,[esp+16]
 call 0x6c8bf0
 mov eax,esp
 push eax
 push 4
 lea eax,[esp+16]
 push eax
 push esi
 call 0x65f900
 add esp,16
 lea ecx,[esp+8]
 call release_string
 add esp,12
load_return:
 mov dword ptr [D+4],0
 pop edi
 pop esi
 pop ebx
 ret 4

modal_arm:
 pushfd
 cmp dword ptr [M],1
 jne modal_forward
 cmp dword ptr [esp+8],0x6c61ba
 jne modal_forward
 cmp dword ptr [esp+24],0x63777e
 jne modal_forward
 cmp dword ptr [esp+16],1
 jne modal_forward
 cmp dword ptr [D+4],1
 je capture_cfg
 cmp dword ptr [D+4],3
 jne modal_forward
capture_cfg:
 cmp eax,[esp+12]
 jne modal_forward
 cmp dword ptr [eax],0x805228
 jne modal_forward
 push edx
 mov edx,[eax+0x100]
 cmp dword ptr [edx+9],0x824d34
 jne no_capture
 mov [D+12],eax
 mov [D+16],edx
 mov dword ptr [D],1
no_capture:
 pop edx
modal_forward:
 popfd
 jmp {old['modal']:#x}

loop_host:
 pushfd
 cmp dword ptr [M],1
 jne loop_forward
 cmp dword ptr [D+4],1
 jne loop_forward
 cmp dword ptr [D],1
 jne loop_forward
 cmp dword ptr [D+24],0
 jne loop_forward
 cmp dword ptr [esp+12],0x727072
 jne loop_forward
 pushad
 mov ebp,esp
 sub esp,544
 and esp,-16
 fxsave [esp]
 fninit
 fldcw [esp]
 cld
 mov ecx,[D+12]
 lea eax,[ecx+0xf8]
 cmp eax,edi
 jne host_restore
 cmp dword ptr [ecx],0x805228
 jne host_restore
 cmp byte ptr [ecx+0xf8],1
 jne host_restore
 mov al,[ecx+0xf7]
 and al,0x30
 cmp al,0x30
 jne host_restore
 mov eax,[ecx+0xb7]
 cmp [eax+0x173],ecx
 jne host_restore
 mov eax,[ecx+0x100]
 cmp eax,[D+16]
 jne host_restore
 mov dword ptr [D+24],1
 mov dword ptr [D],2
 inc dword ptr [D+20]
 push 0
 call 0x4a9a20
 mov dword ptr [D+24],0
 mov dword ptr [D],3
host_restore:
 fxrstor [esp]
 mov esp,ebp
 popad
loop_forward:
 popfd
 jmp {old['loop_done']:#x}

host_role:
 pushfd
 cmp dword ptr [M],1
 jne host_allowed
 cmp ecx,[D+12]
 jne host_allowed
 cmp dword ptr [D+4],3
 je role_refused
host_allowed:
 popfd
 jmp 0x4a9a20
row_join:
join_role:
 pushfd
 cmp dword ptr [M],1
 jne join_allowed
 cmp ecx,[D+12]
 jne join_allowed
 cmp dword ptr [D+4],1
 je role_refused
join_allowed:
 popfd
 jmp 0x4a9820
role_refused:
 inc dword ptr [D+48]
 popfd
 ret 4

# Both wrappers tail-forward native thiscall. Only their borrowed String*
# argument changes, preserving native String ownership and the caller's ABI.
new_map:
 pushfd
 pushad
 cmp dword ptr [M],1
 jne map_forward
 cmp dword ptr [D+4],1
 jne map_forward
 cmp dword ptr [D+56],0
 je map_forward
 cmp dword ptr [esi],0x802e78
 jne map_forward
 mov eax,[esi+0x107]
 cmp eax,[D+16]
 jne map_forward
 mov edx,[esi+0x10b]
 test edx,edx
 jz map_forward
 add edx,0x2d
 cmp ecx,edx
 jne map_forward
 mov dword ptr [esp+40],D+56
 sub edx,0x2d
 mov [D+104],edx
 mov ecx,[edx+0xa1]
 cmp ecx,[eax+0x130]
 sete cl
 movzx ecx,cl
 mov [D+100],ecx
 inc dword ptr [D+44]
map_forward:
 popad
 popfd
 jmp 0x6c8e80

new_header:
 pushfd
 pushad
 cmp dword ptr [M],1
 jne header_forward
 cmp dword ptr [D+4],1
 jne header_forward
 cmp dword ptr [ecx],0x802e78
 jne header_forward
 mov eax,[ecx+0x107]
 cmp eax,[D+16]
 jne header_forward
 mov eax,[ecx+0x10b]
 test eax,eax
 jz header_forward
 cmp eax,[D+104]
 jne header_forward
 mov edx,[D+56]
 test edx,edx
 jz header_forward
 cmp edx,[eax+0x2d]
 jne header_forward
 lea edx,[eax+0x2d]
 mov [esp+40],edx
 inc dword ptr [D+84]
 cmp dword ptr [D+100],1
 jne header_forward
 mov dword ptr [D+100],0
 mov ebp,esp
 sub esp,544
 and esp,-16
 fxsave [esp]
 fninit
 fldcw [esp]
 cld
 push 0
 push 1
 mov ecx,eax
 call 0x63e3a0
 fxrstor [esp]
 mov esp,ebp
header_forward:
 popad
 popfd
 jmp 0x484b60

button_table:
 .long new_label,new_game,load_label,load_game,join_label,join_game,back_label,back
new_label:.asciz "NEW CAMPAIGN"
load_label:.asciz "LOAD CAMPAIGN"
join_label:.asciz "JOIN CAMPAIGN"
back_label:.asciz "BACK"
background:.asciz "gui/back/title_screen.jpg"
mission1:.asciz "missions/coop/BrahminWood-Alpha02-Unified.mis"
unsupported:.asciz "This save cannot yet be loaded in co-op."
'''
    machine,symbols=assemble(asm,ADDRESS,'open_menu')
    if len(machine)>4096:raise ValueError('Finite native co-op flow RX page exceeded')
    return machine,symbols


def transform(raw):
    if pe.sha(raw)!=SOURCE_SHA:raise ValueError('Exact accepted modal-loop candidate required')
    for at,old,_ in hooks():
        pos=offset(raw,at,len(old))
        if raw[pos:pos+len(old)]!=old:raise ValueError(f'Owned flow seam differs: {at:#x}')
    for at,old,_ in CALLBACKS:
        if struct.unpack_from('<I',raw,at-pe.BASE)[0]!=old:raise ValueError('Native role callback differs')
    h,opt,table=pe.pe._headers(raw);n=struct.unpack_from('<H',raw,h+6)[0];header=table+n*40
    if (header+80>struct.unpack_from('<I',raw,opt+60)[0]or raw[header:header+80]!=bytes(80)
            or len(raw)%4096 or struct.unpack_from('<I',raw,opt+56)[0]>ADDRESS-pe.BASE):
        raise ValueError('Spare headers and non-overlapping finite flow pages required')
    machine,symbols=code();out=bytearray(raw);start=len(out);out+=machine+bytes(8192-len(machine))
    for i,(name,at,size,flags)in enumerate(((b'.coopflow',ADDRESS,len(machine),0x60000020),(b'.flowdat',DATA,4096,0xc0000040))):
        struct.pack_into('<8sIIIIIIHHI',out,header+i*40,name,size,at-pe.BASE,4096,start+i*4096,0,0,0,0,flags)
    struct.pack_into('<H',out,h+6,n+2)
    for field in (4,8):struct.pack_into('<I',out,opt+field,struct.unpack_from('<I',raw,opt+field)[0]+4096)
    struct.pack_into('<I',out,opt+56,DATA-pe.BASE+4096)
    for at,old,label in hooks():
        opcode=0xe8 if label in CALL_HOOKS else 0xe9
        pos=offset(raw,at,len(old))
        out[pos:pos+len(old)]=bytes([opcode])+struct.pack('<i',symbols[label]-at-5)+b'\x90'*(len(old)-5)
    for at,_,label in CALLBACKS:struct.pack_into('<I',out,at-pe.BASE,symbols[label])
    return bytes(out)
