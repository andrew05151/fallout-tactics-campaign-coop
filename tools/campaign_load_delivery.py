"""UNINSTALLED bounded native lobby carrier for the existing saved campaign.

Original reliable chat serializer/Provider transport, owned native sender binding,
existing save payload/worker. No networking layer or assignment system. State1
waits for source/bytes,2 transfers,3 guest awaits local preparation,4 guest ready,
5 host has matching guest acknowledgement,13 refuses. Only the current held
Provider frame grants inbound authority; diagnostic snapshots never do.

This source is not native execution acceptance. Installed consumer/publication
and Ready/Start gates require matching independent Sol then Claude before live.
"""
from functools import lru_cache
import struct

from tools import campaign_load_lobby_probe as probe
from tools import campaign_load_payload as payload
from tools.campaign_freeport_debrief_patch import assemble

SOURCE_SHA='c385ca79a43eaa0ff32426f728f89ef9cfa55d030d39367e40cc032182f28258'
ADDRESS,DATA=0xd1e000,0xd20000
BUFFER=DATA+0x10000
CHUNK=1024
FRAME=116
LOCAL=struct.Struct('<8s16sII16sI32s32s')
SEND_MAGIC=b'A2LSEND1'
READY_MAGIC=b'A2LREADY'
SEND_PATH='core/user/alpha02-load/send.bin'
READY_PATH='core/user/alpha02-load/guest-ready.bin'
RECEIVE_PATH='core/user/alpha02-load/received.bin'
RECEIVE_MAGIC=b'A2LRECV1'
ENCOUNTER_RECEIVE_MAGIC=b'A2LRENC1'
FIRST_MISSION_RECEIVE_MAGIC=b'A2LREM01'
WORLD_MAP_RECEIVE_MAGIC=b'A2LREMAP'
AUTHORED_RECEIVE_PREFIX=b'A2LRA'
AUTHORED_REVISIT_RECEIVE_PREFIX=b'A2LRV'
START,READY,PUMP=0x484850,0x484ae0,0x705370
START_BYTES=bytes.fromhex('558bec6aff')
READY_BYTES=bytes.fromhex('8b4424048b8907010000')


@lru_cache(maxsize=4)
def code(old_receive,old_server,old_pump,*,file_handoff=False):
    if type(file_handoff) is not bool:raise ValueError('Explicit file handoff option required')
    c=probe.source.view.cache.code()[1]
    ph=probe.code(0xd0042b)[1]
    # Keep the accepted legacy emitter byte-exact. The Goal4 composition opts
    # into this path explicitly and verifies all six native hook predecessors.
    cleanup=guest_bind=export_poll=export_code=''
    if file_handoff:
        cleanup='''
 cmp dword ptr [Q+4],2
 jne reset_memory
 call discard_received
reset_memory:
 mov dword ptr [Q+264],0
'''
        guest_bind='''
 mov dword ptr [Q+264],0
 call discard_received
'''
        export_poll='''
 call export_guest
 test eax,eax
 jz poll_done
'''
        export_code=f'''
# Only the qualified lobby pump calls this after the native receiver completed
# its authenticated, bounded envelope. No file or worker can grant state3.
export_guest:
 cmp dword ptr [Q],3
 jne bad
 cmp dword ptr [Q+4],2
 jne bad
 cmp dword ptr [Q+264],1
 je yes
 mov eax,[Q+68]
 cmp eax,{payload.HEADER.size+1}
 jb bad
 cmp eax,{payload.MAX_ENVELOPE}
 ja bad
 cmp eax,[Q+72]
 jne bad
 # Check fixed parent directories and break old hardlinks/reparse entries before
 # CREATE_NEW. Never truncate an existing local alias to an unrelated file.
 call received_parents
 test eax,eax
 jz export_failed
 call discard_received
 test eax,eax
 jz export_failed
 # Exclusive handle: Windows readers see a complete closed file. The portable
 # worker additionally checks length/hash/stable file identity on all platforms.
 push 0
 push 0x80
 push 1
 push 0
 push 0
 push 0x40000000
 push offset received_path
 call dword ptr [0x7fc118]
 cmp eax,-1
 je export_failed
 mov [Q+208],eax
 mov dword ptr [Q+2048],0x524c3241
 mov dword ptr [Q+2052],0x31564345
 mov esi,Q+48
 mov edi,Q+2056
 mov ecx,4
 rep movsd
 mov esi,Q+24
 mov edi,Q+2072
 mov ecx,6
 rep movsd
 mov eax,[Q+68]
 mov [Q+2096],eax
 mov esi,Q+116
 mov edi,Q+2100
 mov ecx,8
 rep movsd
 mov esi,Q+84
 mov ecx,8
 rep movsd
 push 0
 push Q+212
 push {LOCAL.size}
 push Q+2048
 push dword ptr [Q+208]
 call dword ptr [0x7fc0e0]
 test eax,eax
 jz export_close_failed
 cmp dword ptr [Q+212],{LOCAL.size}
 jne export_close_failed
 push 0
 push Q+212
 push dword ptr [Q+68]
 push B
 push dword ptr [Q+208]
 call dword ptr [0x7fc0e0]
 test eax,eax
 jz export_close_failed
 mov eax,[Q+68]
 cmp eax,[Q+212]
 jne export_close_failed
 push dword ptr [Q+208]
 call dword ptr [0x7fc0dc]
 test eax,eax
 jz export_close_failed
 push dword ptr [Q+208]
 call dword ptr [0x7fc178]
 test eax,eax
 jz export_failed
 mov dword ptr [Q+264],1
 jmp yes
export_close_failed:
 push dword ptr [Q+208]
 call dword ptr [0x7fc178]
export_failed:
 call discard_received
 mov dword ptr [Q],13
 inc dword ptr [Q+200]
 jmp bad
# Cleanup must obey the same directory boundary as creation, including reset,
# rebind and failure after a rejected parent. A failed check performs no delete.
discard_received:
 call received_parents
 test eax,eax
 jz bad
 push offset received_path
 call dword ptr [0x7fc114]
 # A nonexistent old file is normal. Return the parent-boundary decision,
 # distinct from DeleteFile's result; CREATE_NEW handles an undeletable entry.
 jmp yes
received_parents:
'''+''.join(f'''
 push offset received_parent_{i}
 call dword ptr [0x7fc0f0]
 cmp eax,-1
 je bad
 and eax,0x410
 cmp eax,0x10
 jne bad
'''for i in range(3))+f'''
 jmp yes
received_path:
 .asciz "{RECEIVE_PATH}"
received_parent_0:
 .asciz "core"
received_parent_1:
 .asciz "core/user"
received_parent_2:
 .asciz "core/user/alpha02-load"
'''
    asm=f'''.intel_syntax noprefix
.section .text,"ax"
.global callback,receive,server_chat,pump,start,ready
.equ Q,{DATA:#x}
.equ B,{BUFFER:#x}
.equ T,Q+1024
.equ F,0xd0e000
.equ L,0xd0a000
.equ H,0xd1b000
.equ P,{probe.DATA:#x}

bad:
 xor eax,eax
 ret
yes:
 mov eax,1
 ret

# Thin selector only: failing deeper qualification must block the selected Load
# buttons, whereas ordinary New/SP/competitive paths retain their native ABI.
eligible:
 cmp dword ptr [0x948000],1
 jne bad
 cmp dword ptr [L+60],1
 jne bad
 cmp dword ptr [F+4],3
 je yes
 cmp dword ptr [F+4],1
 jne bad
 cmp dword ptr [H],3
 jne bad
 jmp yes

# Caller first qualifies the current native lobby with the existing scope.
binding:
 mov eax,[F+16]
 cmp eax,[Q+8]
 jne bad
 mov eax,[eax+4]
 cmp eax,[Q+16]
 jne bad
 mov eax,[L+8]
 cmp eax,[Q+12]
 jne bad
 cmp dword ptr [Q+4],1
 jne yes
 mov eax,[F+16]
 mov eax,[eax+0x248]
 cmp eax,[Q+20]
 jne bad
 mov eax,[H+8]
 cmp eax,[Q+24]
 jne bad
 mov eax,[H+16]
 cmp eax,[Q+28]
 jne bad
 push esi
 push edi
 push ecx
 mov esi,H+20
 mov edi,Q+32
 mov ecx,4
 repe cmpsd
 jne binding_no
 mov esi,H+212
 mov edi,Q+84
 mov ecx,8
 repe cmpsd
 jne binding_no
 pop ecx
 pop edi
 pop esi
 jmp yes
binding_no:
 pop ecx
 pop edi
 pop esi
 jmp bad

# Only inspect a bounded original chat buffer. Header is also the cheap fixed
# prefix detector: a malformed reserved carrier is dropped inside this scope.
prefix:
 cmp ebx,24
 jb bad
 mov eax,esi
 mov edx,ebx
 cmp edx,{24+4*(FRAME+CHUNK)}
 ja bad
 call {c['readable']:#x}
 test eax,eax
 jz bad
 cmp dword ptr [esi],0x12e
 jne bad
 cmp dword ptr [esi+16],0x00320041
 jne bad
 cmp dword ptr [esi+20],0x0031004c
 jne bad
 jmp yes
header:
 call prefix
 test eax,eax
 jz bad
 cmp ebx,{24+4*FRAME}
 jb bad
 cmp word ptr [esi+8],0
 jne bad
 cmp dword ptr [esi+12],0
 jne bad
 mov eax,ebx
 sub eax,24
 test eax,3
 jnz bad
 shr eax,2
 mov [Q+240],eax
 lea eax,[eax*2+4]
 cmp ax,[esi+10]
 jne bad
 jmp yes

# ECX is the native consumer; ESI/EBX are exactly its packet and byte count.
authenticated:
 mov eax,[Q+148]
 cmp eax,esp
 jb bad
 lea edx,[esp+8192]
 cmp eax,edx
 ja bad
 mov edx,64
 call {c['readable']:#x}
 test eax,eax
 jz bad
 mov edi,[Q+148]
 cmp ecx,[edi+24]
 jne bad
 cmp ecx,[Q+172]
 jne bad
 cmp esi,[edi+20]
 jne bad
 cmp esi,[Q+156]
 jne bad
 cmp ebx,[edi+52]
 jne bad
 cmp ebx,[Q+160]
 jne bad
 mov eax,[edi]
 cmp eax,[Q+152]
 jne bad
 mov eax,[edi+28]
 cmp eax,[Q+164]
 jne bad
 mov eax,[edi+60]
 cmp eax,[Q+168]
 jne bad
 jmp yes

callback:
 pushfd
 pushad
 cld
 mov dword ptr [Q+148],0
 call {ph['scope']:#x}
 test eax,eax
 jz callback_original
 mov ecx,[esp+24]
 cmp ecx,[F+16]
 je callback_client
 mov eax,[F+16]
 cmp [eax+0x248],ecx
 jne callback_original
 mov edi,[esp]
 call {ph['server_provider']:#x}
 test eax,eax
 jz callback_original
 mov dword ptr [Q+176],1
 jmp callback_provider
callback_client:
 mov eax,[ecx+4]
 cmp eax,[esp]
 jne callback_original
 mov dword ptr [Q+176],0
callback_provider:
 mov eax,[esp]
 mov edx,0x54
 call {c['readable']:#x}
 test eax,eax
 jz callback_original
 mov eax,[esp]
 cmp dword ptr [eax],0x832aa4
 jne callback_original
 mov ecx,[esp+24]
 cmp [eax+0x48],ecx
 jne callback_original
 mov esi,[esp+20]
 mov ebx,[esp+52]
 call header
 test eax,eax
 jz callback_original
 mov [Q+148],esp
 mov eax,[esp]
 mov [Q+152],eax
 mov [Q+156],esi
 mov [Q+160],ebx
 mov eax,[esp+28]
 mov [Q+164],eax
 mov eax,[esp+60]
 mov [Q+168],eax
 mov ecx,[esp+24]
 mov [Q+172],ecx
callback_original:
 # Keep the FIRST frame live while the native handler uses a second copy.
 # Invalidate any nested callback permanently; never restore an outer capability.
 mov esi,esp
 sub esp,36
 mov edi,esp
 mov ecx,9
 rep movsd
 popad
 popfd
 mov esi,[ecx]
 push eax
 mov eax,[esp+56]
 push eax
 push edx
 call [esi+0x10]
 pushfd
 pushad
 cld
 mov esi,esp
 lea edi,[esp+36]
 mov ecx,9
 rep movsd
 mov dword ptr [Q+148],0
 add esp,36
 popad
 popfd
 jmp 0x75a4ab

receive:
 pushfd
 pushad
 cld
 call eligible
 test eax,eax
 jz receive_original
 mov esi,[esp+40]
 mov ebx,[esp+44]
 call prefix
 test eax,eax
 jz receive_original
 # Delayed control traffic after lobby teardown is display-only discarded.
 # This grants no authority and prevents exposing raw transfer text in-game.
 call {ph['scope']:#x}
 test eax,eax
 jz receive_drop
 # HostClient copies are consumed for display only, never trusted as ingress.
 mov ecx,[esp+24]
 cmp ecx,[F+16]
 jne receive_drop
 cmp dword ptr [ecx+0x248],0
 jne receive_drop
 call header
 test eax,eax
 jz receive_drop
 call authenticated
 test eax,eax
 jz receive_drop
 cmp dword ptr [Q+176],0
 jne receive_drop
 cmp dword ptr [Q+168],1
 jne receive_drop
 cmp dword ptr [Q+164],0
 jne receive_drop
 mov eax,[ecx+4]
 cmp eax,[Q+152]
 jne receive_drop
 cmp dword ptr [esi+4],1
 jne receive_drop
 cmp dword ptr [ecx+0x130],0
 je receive_drop
 cmp dword ptr [ecx+0x130],1
 je receive_drop
 call binding
 test eax,eax
 jz receive_drop
 cmp dword ptr [Q+4],2
 jne receive_drop
 call decode
 test eax,eax
 jz receive_drop
 call guest_data
 jmp receive_consumed
receive_drop:
 inc dword ptr [Q+200]
receive_consumed:
 popad
 popfd
 ret 8
receive_original:
 popad
 popfd
 jmp {old_receive:#x}

server_chat:
 pushfd
 pushad
 cld
 call eligible
 test eax,eax
 jz server_original
 mov esi,[esp+40]
 mov ebx,[esp+60]
 call prefix
 test eax,eax
 jz server_original
 call {ph['scope']:#x}
 test eax,eax
 jz server_drop
 mov eax,[F+16]
 cmp [eax+0x248],ecx
 jne server_drop
 call header
 test eax,eax
 jz server_original
 call authenticated
 test eax,eax
 jz server_original
 cmp dword ptr [Q+176],1
 jne server_original
 # Source argument comes from the original dispatcher, never from chat sender.
 mov eax,[esp+44]
 test eax,eax
 jz server_drop
 cmp eax,[Q+164]
 jne server_drop
 mov edx,8
 call {c['readable']:#x}
 test eax,eax
 jz server_drop
 mov eax,[Q+164]
 mov edx,[eax+4]
 cmp edx,[Q+168]
 jne server_drop
 mov [P+164],eax
 mov eax,[esp+24]
 mov [P+144],eax
 mov ecx,eax
 call {ph['server_member']:#x}
 test eax,eax
 jz server_drop
 mov eax,[P+120]
 mov [Q+252],eax
 call binding
 test eax,eax
 jz server_drop
 cmp dword ptr [Q+4],1
 jne server_drop
 mov esi,[esp+40]
 call decode
 test eax,eax
 jz server_drop
 call host_message
 jmp server_consumed
server_drop:
 inc dword ptr [Q+200]
server_consumed:
 popad
 popfd
 ret 8
server_original:
 popad
 popfd
 # Unscoped local host data keeps original stamping/relay. Remote fallback is
 # stamped with its actual native member; guest accepts stamped host1 only.
 jmp {old_server:#x}

# Strict uppercase hex. No floats, allocations, packet edits or out-of-bound copy.
nibble:
 sub eax,48
 cmp eax,9
 jbe nibble_ok
 sub eax,17
 cmp eax,5
 ja nibble_bad
 add eax,10
nibble_ok:
 clc
 ret
nibble_bad:
 stc
 ret
decode:
 push esi
 lea esi,[esi+24]
 mov edi,T
 mov ecx,[Q+240]
decode_byte:
 movzx eax,word ptr [esi]
 call nibble
 jc decode_bad
 shl eax,4
 mov [edi],al
 movzx eax,word ptr [esi+2]
 call nibble
 jc decode_bad
 or [edi],al
 add esi,4
 inc edi
 loop decode_byte
 pop esi
 jmp yes
decode_bad:
 pop esi
 jmp bad

nonce_matches:
 push esi
 push edi
 push ecx
 mov esi,T+4
 mov edi,Q+48
 mov ecx,4
 repe cmpsd
 sete al
 movzx eax,al
 pop ecx
 pop edi
 pop esi
 ret
frame_matches:
 call nonce_matches
 test eax,eax
 jz bad
 push esi
 push edi
 push ecx
 mov esi,T+20
 mov edi,Q+24
 mov ecx,6
 repe cmpsd
 jne match_bad
 mov eax,[T+44]
 cmp eax,[Q+68]
 jne match_bad
 mov esi,T+52
 mov edi,Q+116
 mov ecx,8
 repe cmpsd
 jne match_bad
 mov esi,T+84
 mov edi,Q+84
 mov ecx,8
 repe cmpsd
 jne match_bad
 pop ecx
 pop edi
 pop esi
 jmp yes
match_bad:
 pop ecx
 pop edi
 pop esi
 jmp bad

host_message:
 cmp dword ptr [T],1
 je hello
 cmp dword ptr [T],3
 jne refused
 cmp dword ptr [Q],2
 je ack_state
 cmp dword ptr [Q],5
 jne refused
ack_state:
 cmp dword ptr [Q+240],{FRAME}
 jne refused
 mov eax,[Q+252]
 cmp eax,[Q+180]
 jne refused
 mov eax,[Q+164]
 cmp eax,[Q+184]
 jne refused
 mov eax,[Q+168]
 cmp eax,[Q+188]
 jne refused
 call frame_matches
 test eax,eax
 jz refused
 mov eax,[Q+68]
 cmp [Q+72],eax
 jne refused
 cmp [T+48],eax
 jne refused
 mov dword ptr [Q],5
 inc dword ptr [Q+192]
 ret
hello:
 cmp dword ptr [Q+240],{FRAME}
 jne refused
 # Hello has just a nonzero guest nonce; all host/data fields must be zero.
 mov esi,T+20
 mov ecx,24
 xor eax,eax
hello_zeros:
 or eax,[esi]
 add esi,4
 loop hello_zeros
 test eax,eax
 jnz refused
 mov eax,[T+4]
 or eax,[T+8]
 or eax,[T+12]
 or eax,[T+16]
 jz refused
 # Duplicate Hello while sending is harmless. A fresh qualified member/nonce
 # revokes the old readiness, enabling a cold lobby rejoin without stale data.
 mov eax,[Q+252]
 cmp eax,[Q+180]
 jne hello_new
 mov eax,[Q+164]
 cmp eax,[Q+184]
 jne hello_new
 mov eax,[Q+168]
 cmp eax,[Q+188]
 jne hello_new
 call nonce_matches
 test eax,eax
 jnz host_return
hello_new:
 mov esi,T+4
 mov edi,Q+48
 mov ecx,4
 rep movsd
 mov eax,[Q+252]
 mov [Q+180],eax
 mov eax,[Q+164]
 mov [Q+184],eax
 mov eax,[Q+168]
 mov [Q+188],eax
 mov dword ptr [Q+68],0
 mov dword ptr [Q+72],0
 mov dword ptr [Q],1
 call dword ptr [0x7fc14c]
 mov [Q+80],eax
 inc dword ptr [Q+192]
host_return:
 ret
refused:
 inc dword ptr [Q+200]
 ret

guest_data:
 cmp dword ptr [T],2
 jne refused
 cmp dword ptr [Q],1
 je first_data
 cmp dword ptr [Q],2
 jne refused
 jmp subsequent_data
first_data:
 call nonce_matches
 test eax,eax
 jz refused
 cmp dword ptr [T+20],0
 je refused
 cmp dword ptr [T+24],0
 je refused
 cmp dword ptr [T+44],{payload.HEADER.size+1}
 jb refused
 cmp dword ptr [T+44],{payload.MAX_ENVELOPE}
 ja refused
 cmp dword ptr [T+48],0
 jne refused
 mov eax,[T+44]
 cmp eax,{CHUNK}
 jbe first_size
 mov eax,{CHUNK}
first_size:
 add eax,{FRAME}
 cmp eax,[Q+240]
 jne refused
 mov esi,T+20
 mov edi,Q+24
 mov ecx,6
 rep movsd
 mov eax,[T+44]
 mov [Q+68],eax
 mov esi,T+52
 mov edi,Q+116
 mov ecx,8
 rep movsd
 mov esi,T+84
 mov edi,Q+84
 mov ecx,8
 rep movsd
 mov dword ptr [Q],2
subsequent_data:
 call frame_matches
 test eax,eax
 jz refused
 mov eax,[T+48]
 cmp eax,[Q+72]
 jne refused
 mov ecx,[Q+68]
 sub ecx,eax
 jbe refused
 cmp ecx,{CHUNK}
 jbe chunk_size
 mov ecx,{CHUNK}
chunk_size:
 mov edx,[Q+240]
 sub edx,{FRAME}
 cmp edx,ecx
 jne refused
 mov esi,T+{FRAME}
 lea edi,[B+eax]
 rep movsb
 add [Q+72],edx
 inc dword ptr [Q+192]
 mov eax,[Q+68]
 cmp eax,[Q+72]
 jne guest_return
 mov dword ptr [Q],3
guest_return:
 ret

# A second list/source lookup at Start rejects a disconnected/replaced peer.
peer:
 cmp dword ptr [Q+180],0
 je bad
 mov eax,[Q+184]
 mov edx,8
 call {c['readable']:#x}
 test eax,eax
 jz bad
 mov eax,[Q+184]
 mov edx,[eax+4]
 cmp edx,[Q+188]
 jne bad
 mov [P+164],eax
 mov ecx,[Q+20]
 mov [P+144],ecx
 call {ph['server_member']:#x}
 test eax,eax
 jz bad
 mov eax,[P+120]
 cmp eax,[Q+180]
 jne bad
 jmp yes

reset:
{cleanup}\
 mov edi,Q
 xor eax,eax
 mov ecx,16
 rep stosd
 # Guest nonce counter64 and diagnostic counters192+ intentionally survive.
 mov edi,Q+68
 mov ecx,31
 rep stosd
 ret
bind:
 mov eax,[F+16]
 mov [Q+8],eax
 mov eax,[eax+4]
 mov [Q+16],eax
 mov eax,[L+8]
 mov [Q+12],eax
 mov dword ptr [Q],1
 call dword ptr [0x7fc14c]
 mov [Q+80],eax
 mov [Q+220],eax
 cmp dword ptr [F+4],1
 jne bind_guest
 mov dword ptr [Q+4],1
 mov eax,[F+16]
 mov eax,[eax+0x248]
 mov [Q+20],eax
 mov eax,[H+8]
 mov [Q+24],eax
 mov eax,[H+16]
 mov [Q+28],eax
 mov esi,H+20
 mov edi,Q+32
 mov ecx,4
 rep movsd
 mov esi,H+212
 mov edi,Q+84
 mov ecx,8
 rep movsd
 ret
bind_guest:
{guest_bind}\
 mov dword ptr [Q+4],2
 cmp dword ptr [Q+64],0xffffffff
 je bind_exhausted
 inc dword ptr [Q+64]
 push Q+48
 call dword ptr [0x7fc1a8]
 call dword ptr [0x7fc14c]
 mov [Q+56],eax
 mov eax,[Q+64]
 mov [Q+60],eax
 # Send Hello on the first qualified pump, not a whole second later.
 mov dword ptr [Q+220],0
 ret
bind_exhausted:
 mov dword ptr [Q],13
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
 # Linked native list validators use EBP as scratch. Keep the saved-frame
 # anchor outside their register contract before restoring the FX/CPU frame.
 push ebp
 call poll
 pop ebp
 fxrstor [esp]
 mov esp,ebp
 popad
 popfd
 jmp {old_pump:#x}
poll:
 cmp dword ptr [Q+244],0
 jne poll_return
 cmp dword ptr [Q+148],0
 jne poll_return
 mov dword ptr [Q+244],1
 call eligible
 test eax,eax
 jz poll_reset
 call {ph['scope']:#x}
 test eax,eax
 jz poll_reset
 cmp dword ptr [Q],0
 je poll_bind
 call binding
 test eax,eax
 jnz poll_bound
 call reset
poll_bind:
 call bind
poll_bound:
 call dword ptr [0x7fc14c]
 mov edx,eax
 sub eax,[Q+76]
 cmp eax,20
 jb poll_done
 mov [Q+76],edx
 cmp dword ptr [Q],13
 je poll_done
 cmp dword ptr [Q+4],1
 jne timeout_guest
 cmp dword ptr [Q+180],0
 je poll_done
 call peer
 test eax,eax
 jz failed
 call dword ptr [0x7fc14c]
 mov edx,eax
timeout_guest:
 cmp dword ptr [Q],4
 je timeout_done
 cmp dword ptr [Q],5
 je timeout_done
 mov eax,edx
 sub eax,[Q+80]
 cmp eax,300000
 ja failed
timeout_done:
 cmp dword ptr [Q+4],1
 je poll_host
 cmp dword ptr [Q],3
 je poll_ready_file
 cmp dword ptr [Q],1
 je poll_hello
 cmp dword ptr [Q],4
 je poll_ack
 jmp poll_done
poll_hello:
 mov eax,1
 jmp poll_control
poll_ack:
 mov eax,3
poll_control:
 mov [Q+256],eax
 call dword ptr [0x7fc14c]
 mov edx,eax
 sub eax,[Q+220]
 cmp eax,1000
 jb poll_done
 mov [Q+220],edx
 mov eax,[Q+256]
 call frame
 mov dword ptr [Q+240],{FRAME}
 call send
 jmp poll_done
poll_host:
 cmp dword ptr [Q],1
 je poll_send_file
 cmp dword ptr [Q],2
 jne poll_done
 mov eax,[Q+72]
 cmp eax,[Q+68]
 jae poll_done
 mov eax,2
 call frame
 mov ecx,[Q+68]
 sub ecx,[Q+72]
 cmp ecx,{CHUNK}
 jbe send_size
 mov ecx,{CHUNK}
send_size:
 mov edx,ecx
 mov esi,[Q+72]
 add esi,B
 mov edi,T+{FRAME}
 rep movsb
 lea eax,[edx+{FRAME}]
 mov [Q+240],eax
 add [Q+72],edx
 call send
 jmp poll_done

# Local files are fixed mod paths, produced by the existing owned worker. Read
# exactly one bounded regular response; request/nonce/hash checks prevent reuse.
poll_send_file:
 mov esi,offset send_path
 call open
 cmp eax,-1
 je poll_done
 call local_header
 test eax,eax
 jz close_done
 cmp dword ptr [Q+2048],0x534c3241
 jne close_done
 cmp dword ptr [Q+2052],0x31444e45
 jne close_done
 call local_matches
 test eax,eax
 jz close_done
 mov eax,[Q+2096]
 cmp eax,{payload.HEADER.size+1}
 jb close_done
 cmp eax,{payload.MAX_ENVELOPE}
 ja close_done
 mov [Q+260],eax
 inc eax
 push 0
 push Q+212
 push eax
 push B
 push dword ptr [Q+208]
 call dword ptr [0x7fc0e4]
 test eax,eax
 jz close_done
 mov eax,[Q+260]
 cmp eax,[Q+212]
 jne close_done
 mov [Q+68],eax
 mov dword ptr [Q+72],0
 mov esi,Q+2100
 mov edi,Q+116
 mov ecx,8
 rep movsd
 mov dword ptr [Q],2
 jmp close_done
poll_ready_file:
{export_poll}\
 mov esi,offset ready_path
 call open
 cmp eax,-1
 je poll_done
 call local_header
 test eax,eax
 jz close_done
 cmp dword ptr [Q+2048],0x524c3241
 jne close_done
 cmp dword ptr [Q+2052],0x59444145
 jne close_done
 call local_matches
 test eax,eax
 jz close_done
 mov eax,[Q+2096]
 cmp eax,[Q+68]
 jne close_done
 mov esi,Q+2100
 mov edi,Q+116
 mov ecx,8
 repe cmpsd
 jne close_done
 # Refuse trailing bytes in readiness response.
 push 0
 push Q+212
 push 1
 push Q+2304
 push dword ptr [Q+208]
 call dword ptr [0x7fc0e4]
 test eax,eax
 jz close_done
 cmp dword ptr [Q+212],0
 jne close_done
 mov dword ptr [Q],4
 mov dword ptr [Q+220],0
close_done:
 push dword ptr [Q+208]
 call dword ptr [0x7fc178]
 jmp poll_done
open:
 push 0
 push 0x80
 push 3
 push 0
 push 5
 push 0x80000000
 push esi
 call dword ptr [0x7fc118]
 mov [Q+208],eax
 ret
local_header:
 push 0
 push Q+212
 push {LOCAL.size}
 push Q+2048
 push dword ptr [Q+208]
 call dword ptr [0x7fc0e4]
 test eax,eax
 jz bad
 cmp dword ptr [Q+212],{LOCAL.size}
 jne bad
 jmp yes
local_matches:
 mov esi,Q+2056
 mov edi,Q+48
 mov ecx,4
 repe cmpsd
 jne bad
 mov esi,Q+2072
 mov edi,Q+24
 mov ecx,6
 repe cmpsd
 jne bad
 mov esi,Q+2132
 mov edi,Q+84
 mov ecx,8
 repe cmpsd
 jne bad
 jmp yes
failed:
 mov dword ptr [Q],13
 inc dword ptr [Q+200]
 jmp poll_done
poll_reset:
 call reset
poll_done:
 mov dword ptr [Q+244],0
poll_return:
 ret

# Build one original-serializer message. T holds the binary frame; no wire field
# is interpreted as a native source identity. Original6347f0 copies synchronously.
frame:
 mov [T],eax
 mov esi,Q+48
 mov edi,T+4
 mov ecx,4
 rep movsd
 mov esi,Q+24
 mov edi,T+20
 mov ecx,6
 rep movsd
 mov eax,[Q+68]
 mov [T+44],eax
 mov eax,[Q+72]
 mov [T+48],eax
 mov esi,Q+116
 mov edi,T+52
 mov ecx,8
 rep movsd
 mov esi,Q+84
 mov edi,T+84
 mov ecx,8
 rep movsd
 ret
send:
 mov eax,[Q+240]
 lea eax,[eax*2+4]
 mov [Q+4108],eax
 mov dword ptr [Q+4096],Q+4112
 mov dword ptr [Q+4112],0x00320041
 mov dword ptr [Q+4116],0x0031004c
 mov esi,T
 mov edi,Q+4120
 mov ebx,[Q+240]
send_byte:
 movzx eax,byte ptr [esi]
 mov edx,eax
 shr eax,4
 call hex
 mov [edi],ax
 mov eax,edx
 and eax,15
 call hex
 mov [edi+2],ax
 add edi,4
 inc esi
 dec ebx
 jnz send_byte
 mov word ptr [edi],0
 inc dword ptr [Q+196]
 push 0
 push 0
 push Q+4096
 mov ecx,[Q+8]
 call 0x6347f0
 ret
hex:
 cmp eax,10
 jb hex_digit
 add eax,7
hex_digit:
 add eax,48
 ret

permit:
 call eligible
 test eax,eax
 jz yes
 call {ph['scope']:#x}
 test eax,eax
 jz permit_no
 cmp ecx,[Q+12]
 jne permit_no
 call binding
 test eax,eax
 jz permit_no
 cmp dword ptr [Q+4],1
 jne permit_guest
 cmp dword ptr [Q],5
 jne permit_no
 call peer
 test eax,eax
 jz permit_no
 jmp yes
permit_guest:
 cmp dword ptr [Q+4],2
 jne permit_no
 cmp dword ptr [Q],4
 jne permit_no
 jmp yes
permit_no:
 inc dword ptr [Q+204]
 jmp bad
start:
 pushfd
 pushad
 cld
 call permit
 test eax,eax
 jz button_blocked
 popad
 popfd
 push ebp
 mov ebp,esp
 push -1
 jmp {START+len(START_BYTES):#x}
ready:
 pushfd
 pushad
 cld
 call permit
 test eax,eax
 jz button_blocked
 popad
 popfd
 mov eax,[esp+4]
 mov ecx,[ecx+0x107]
 jmp {READY+len(READY_BYTES):#x}
button_blocked:
 popad
 popfd
 ret 4
send_path:
 .asciz "{SEND_PATH}"
ready_path:
 .asciz "{READY_PATH}"
{export_code}\
'''
    return assemble(asm,ADDRESS,'callback')


def targets(raw):
    pe=probe.source.view.pe
    if pe.sha(raw)!=SOURCE_SHA:
        raise ValueError('Exact independently accepted lobby-source image required')
    result=[]
    for at,opcode in ((probe.RECEIVE,0xe9),(probe.SERVER_CHAT,0xe8),(PUMP,0xe9)):
        pos=at-pe.BASE
        if raw[pos]!=opcode:raise ValueError('Existing native route required')
        result.append(at+5+struct.unpack_from('<i',raw,pos+1)[0])
    for at,expected in ((START,START_BYTES),(READY,READY_BYTES)):
        if raw[at-pe.BASE:at-pe.BASE+len(expected)]!=expected:
            raise ValueError('Exact original native Ready/Start span required')
    return tuple(result)


def transform(raw):
    pe=probe.source.view.pe
    old_receive,old_server,old_pump=targets(raw)
    # The linked read-only lobby/list helpers must be exactly the reviewed ones.
    helper,_=probe.code(0xd0042b)
    section=next(s for s in pe.sections(raw)if s.address==probe.ADDRESS)
    if raw[section.raw:section.raw+len(helper)]!=helper:
        raise ValueError('Exact linked read-only lobby helper required')
    machine,h=code(old_receive,old_server,old_pump)
    head,opt,table=pe.pe._headers(raw)
    count=struct.unpack_from('<H',raw,head+6)[0];first=table+count*40
    if (len(machine)>8192 or len(raw)%4096 or
            first+80>struct.unpack_from('<I',raw,opt+60)[0]or raw[first:first+80]!=bytes(80)or
            struct.unpack_from('<I',raw,opt+56)[0]>ADDRESS-pe.BASE):
        raise ValueError('Unused bounded RX/RW extension required')
    out=bytearray(raw)
    # The zero-filled PE virtual tail holds only this bounded in-memory transfer;
    # it is not a file store. Raw output adds two code pages and one data page.
    virtual=((0x10000+payload.MAX_ENVELOPE+1+4095)//4096)*4096
    for i,(name,at,body,virtual_size,flags)in enumerate((
            (b'.ldxfer',ADDRESS,machine,len(machine),0x60000020),
            (b'.ldxdat',DATA,bytes(4096),virtual,0xc0000040))):
        size=8192 if i==0 else 4096
        start=len(out);out+=body+bytes(size-len(body))
        struct.pack_into('<8sIIIIIIHHI',out,first+i*40,name,virtual_size,at-pe.BASE,
                         size,start,0,0,0,0,flags)
    struct.pack_into('<H',out,head+6,count+2)
    struct.pack_into('<I',out,opt+4,struct.unpack_from('<I',raw,opt+4)[0]+8192)
    struct.pack_into('<I',out,opt+8,struct.unpack_from('<I',raw,opt+8)[0]+4096)
    struct.pack_into('<I',out,opt+56,DATA-pe.BASE+virtual)
    for at,size,label,opcode in ((probe.CALLBACK,12,'callback',0xe9),
                                 (probe.RECEIVE,5,'receive',0xe9),
                                 (probe.SERVER_CHAT,5,'server_chat',0xe8),
                                 (PUMP,8,'pump',0xe9),(START,5,'start',0xe9),
                                 (READY,10,'ready',0xe9)):
        pos=at-pe.BASE
        out[pos:pos+size]=bytes([opcode])+struct.pack('<i',h[label]-at-5)+b'\x90'*(size-5)
    return bytes(out)


def local_header(magic,nonce,sequence,native_pid,utc,size,envelope_digest,package_digest):
    if (magic not in (SEND_MAGIC,READY_MAGIC)or type(nonce)is not bytes or len(nonce)!=16
            or nonce==bytes(16)or type(utc)is not bytes or len(utc)!=16
            or any(type(n)is not int or not 1<=n<=0xffffffff for n in (sequence,native_pid))
            or type(size)is not int or not payload.HEADER.size<size<=payload.CARRIER_BYTES
            or type(envelope_digest)is not bytes or len(envelope_digest)!=32
            or type(package_digest)is not bytes or len(package_digest)!=32):
        raise ValueError('Bounded current delivery identity required')
    return LOCAL.pack(magic,nonce,sequence,native_pid,utc,size,envelope_digest,package_digest)


def snapshot(memory):
    names=('state','role','client','setup','provider','server','sequence','native_pid')
    raw=memory.read(DATA,208)
    result=dict(zip(names,struct.unpack_from('<8I',raw)))
    result.update(zip(('total','offset'),struct.unpack_from('<2I',raw,68)))
    result.update(zip(('peer_member','peer_source','peer_dpid','received','sent',
        'refused','button_blocks'),struct.unpack_from('<7I',raw,180)))
    return result
