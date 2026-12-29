"""UNINSTALLED two-peer original-Recruits assignment agreement.

begin(ECX=screen,EAX=fullID,EDX=owner1/38) is a local host request. Commands
use the original chat serializer/Provider transport. Guest commands require
the current native Client callback, server relay and dynamic host member;
host acknowledgements require the current owned Server callback and actual
Provider/source/member binding. HostClient echoes never grant authority.

The caller MUST supply seam(ECX=World)->boolean, preserving other registers,
which qualifies the coherent held UI/noncombat/queued-input boundary. No such
native seam, UI lifecycle or executable transform is installed by this module.
The backend's idle/order/FX checks alone do not satisfy that requirement.
The caller must hold closure/simulation/save while state1/2/3/5/6/14 is active.
Lost membership/transport after mutation is a held failure, never rollback.

State0 idle,1 host waits Ready,2 guest prepared,3 host waits Done,4 finished,
5 applying,6 guest waits Finish,13 refused,14 poisoned. A complete transaction
is Prepare->Ready->Commit->Done->Finish. Replays never execute another action.
prepare cache copies are cancelled before waiting; apply makes fresh copies.
Fingerprints cover the backend's listed fields only, not all character state.
session_reset is for a qualified NEW native session/admission, never a packet.
Request/reset preserve flags/general registers except boolean EAX; hook entries
retain their original native calling conventions.
"""
from functools import lru_cache

from tools import campaign_assignment_action as action
from tools.campaign_freeport_debrief_patch import assemble

ADDRESS, DATA = 0xd13000, 0xd18000
WORDS, PACKET_BYTES = 76, 168
CALLBACK, RECEIVE, SERVER_CHAT = 0x75a49f, 0x632ed0, 0x63dc39


@lru_cache(maxsize=8)
def code(old_receive, seam, *, old_callback=None, old_server=None):
    if (old_callback is None) != (old_server is None):
        raise ValueError('Both current transport predecessors are required')
    if old_callback is not None and any(type(v) is not int or not 0x10000<=v<0x2000000
                                        for v in (old_callback,old_server)):
        raise ValueError('Bounded current transport predecessor addresses required')
    a = action.code(0xd0061b)[1]
    c = action.cache.code()[1]
    asm = f'''.intel_syntax noprefix
.section .text,"ax"
.global begin,callback,receive,server_chat,session_reset
.equ Q,{DATA:#x}
.equ V,{action.view.DATA:#x}
.equ A,{action.DATA:#x}
.equ S,0xa1fd80
.equ T,Q+128
.equ R,Q+256

# Current local identities; never accept owner indices as network member IDs.
scope:
 cmp dword ptr [0xd02000],1
 jne bad
 cmp dword ptr [S],3
 jne bad
 cmp dword ptr [S+164],3
 jne bad
 cmp dword ptr [V],2
 jne bad
 mov eax,[0x8bc564]
 cmp eax,[S+16]
 jne bad
 cmp eax,[V+4]
 jne bad
 mov edx,0x800
 call {c['readable']:#x}
 test eax,eax
 jz bad
 mov ebp,[0x8bc564]
 mov [Q+100],ebp
 cmp byte ptr [ebp+0x7c9],1
 jne bad
 mov eax,[V+12]
 dec eax
 cmp eax,5
 ja bad
 mov eax,[V+8]
 mov edx,0x153
 call {c['readable']:#x}
 test eax,eax
 jz bad
 mov eax,[V+8]
 cmp dword ptr [eax],0x808bc0
 jne bad
 mov eax,[0x8bc384]
 mov edx,0x160
 call {c['readable']:#x}
 test eax,eax
 jz bad
 mov eax,[0x8bc384]
 cmp dword ptr [eax+0x156],8
 jne bad
 mov edx,[V+8]
 cmp [eax+0x122],edx
 jne bad
 mov eax,[ebp+0x733]
 mov edx,[ebp+0x737]
 sub edx,eax
 cmp edx,39*349
 jne bad
 call {c['readable']:#x}
 test eax,eax
 jz bad
 mov edi,[ebp+0x733]
 add edi,349
 mov esi,edi
 add esi,37*349
 mov ecx,2
scope_player:
 cmp dword ptr [edi],0x80942c
 jne bad
 cmp dword ptr [edi+0x159],2
 jne bad
 cmp byte ptr [edi+4],1
 jne bad
 cmp byte ptr [edi+8],0
 jne bad
 cmp byte ptr [edi+0x12c],1
 jne bad
 mov eax,[edi+0x31]
 test eax,eax
 jz bad
 mov [Q+104+ecx*4],eax
 mov edi,esi
 loop scope_player
 # The loop records host at112 and guest108; expose conventional names below.
 mov eax,[Q+108]
 xchg eax,[Q+112]
 mov [Q+108],eax
 cmp eax,[Q+112]
 je bad
 mov eax,[S+20]
 mov edx,0x24c
 call {c['readable']:#x}
 test eax,eax
 jz bad
 mov esi,[S+20]
 mov [Q+104],esi
 cmp dword ptr [esi],0x824ec0
 jne bad
 mov eax,[esi+4]
 mov edx,0x54
 call {c['readable']:#x}
 test eax,eax
 jz bad
 mov eax,[esi+0x130]
 cmp dword ptr [esi+0x248],0
 jne scope_host
 cmp eax,[Q+112]
 jne bad
 mov dword ptr [Q+116],2
 mov dword ptr [Q+120],0
 jmp scope_seam
scope_host:
 cmp eax,[Q+108]
 jne bad
 mov eax,[esi+0x248]
 mov edx,0xef
 call {c['readable']:#x}
 test eax,eax
 jz bad
 mov eax,[esi+0x248]
 cmp dword ptr [eax],0x825260
 jne bad
 mov edx,[Q+108]
 cmp [eax+0xa1],edx
 jne bad
 mov [Q+120],eax
 mov dword ptr [Q+116],1
scope_seam:
 mov ecx,[Q+100]
 call {seam:#x}
 ret
bad:
 xor eax,eax
 ret

# Validate both active native members, unique IDs and linked-list integrity.
# Return guest node EAX, native source object EDX, raw DirectPlay ID ECX.
members:
 mov eax,[Q+120]
 mov ebp,[eax+0xdb]
 mov eax,ebp
 mov edx,8
 call {c['readable']:#x}
 test eax,eax
 jz bad
 mov esi,ebp
 mov ebx,[ebp]
 xor edi,edi
 mov dword ptr [Q+124],0
 mov dword ptr [Q+96],0
member_node:
 cmp ebx,ebp
 je member_end
 cmp edi,2
 jae bad
 mov eax,ebx
 mov edx,0x39
 call {c['readable']:#x}
 test eax,eax
 jz bad
 cmp [ebx+4],esi
 jne bad
 cmp byte ptr [ebx+8],0
 je bad
 cmp byte ptr [ebx+0xf],0
 je bad
 mov eax,[ebx+0x35]
 cmp eax,[Q+108]
 je member_host
 cmp eax,[Q+112]
 jne bad
 bts dword ptr [Q+124],1
 jc bad
 mov [Q+96],ebx
 jmp member_next
member_host:
 bts dword ptr [Q+124],0
 jc bad
member_next:
 inc edi
 mov esi,ebx
 mov ebx,[ebx]
 jmp member_node
member_end:
 cmp [ebp+4],esi
 jne bad
 cmp edi,2
 jne bad
 cmp dword ptr [Q+124],3
 jne bad
 mov eax,[Q+96]
 mov eax,[eax+0x31]
 mov edx,8
 call {c['readable']:#x}
 test eax,eax
 jz bad
 mov eax,[Q+96]
 mov edx,[eax+0x31]
 mov ecx,[edx+4]
 cmp ecx,1
 jbe bad
 ret

# ECX=owned Server, EDI=current original DP Provider. Full bounded list check.
server_provider:
 mov ebp,[ecx+8]
 mov eax,ebp
 mov edx,8
 call {c['readable']:#x}
 test eax,eax
 jz bad
 mov esi,ebp
 mov ebx,[ebp]
 xor ecx,ecx
 xor edx,edx
provider_node:
 cmp ebx,ebp
 je provider_end
 cmp ecx,8
 jae bad
 push edx
 mov eax,ebx
 mov edx,12
 call {c['readable']:#x}
 pop edx
 test eax,eax
 jz bad
 cmp [ebx+4],esi
 jne bad
 cmp [ebx+8],edi
 jne provider_next
 inc edx
provider_next:
 inc ecx
 mov esi,ebx
 mov ebx,[ebx]
 jmp provider_node
provider_end:
 cmp [ebp+4],esi
 jne bad
 cmp edx,1
 jne bad
 mov eax,1
 ret

# ESI packet, EBX actual bytes. Recognition is deliberately finite.
header:
 cmp ebx,{PACKET_BYTES}
 jne bad
 mov eax,esi
 mov edx,ebx
 call {c['readable']:#x}
 test eax,eax
 jz bad
 cmp dword ptr [esi],0x12e
 jne bad
 cmp word ptr [esi+8],0
 jne bad
 cmp word ptr [esi+10],{WORDS}
 jne bad
 cmp dword ptr [esi+12],0
 jne bad
 cmp dword ptr [esi+16],0x00320041
 jne bad
 cmp dword ptr [esi+20],0x003a0041
 jne bad
 mov eax,1
 ret

# Decode exactly nine uppercase eight-digit UTF16 hexadecimal words.
decode:
 add esi,24
 mov edi,R
 mov ebx,9
decode_word:
 xor eax,eax
 mov ecx,8
decode_digit:
 movzx edx,word ptr [esi]
 add esi,2
 sub edx,48
 cmp edx,9
 jbe decode_add
 sub edx,17
 cmp edx,5
 ja bad
 add edx,10
decode_add:
 shl eax,4
 or eax,edx
 loop decode_digit
 stosd
 dec ebx
 jnz decode_word
 mov eax,1
 ret

# Only the current held native callback frame can authenticate a consumer.
# The frame remains allocated throughout the native thiscall, unlike a latest
# diagnostic snapshot. A nested callback invalidates it and never restores it.
authenticated:
 mov eax,[Q+64]
 cmp eax,esp
 jb bad
 lea edx,[esp+8192]
 cmp eax,edx
 ja bad
 mov edx,64
 call {c['readable']:#x}
 test eax,eax
 jz bad
 mov edi,[Q+64]
 cmp ecx,[edi+24]
 jne bad
 cmp ecx,[Q+88]
 jne bad
 cmp esi,[edi+20]
 jne bad
 cmp esi,[Q+72]
 jne bad
 cmp ebx,[edi+52]
 jne bad
 cmp ebx,[Q+76]
 jne bad
 mov eax,[edi]
 cmp eax,[Q+68]
 jne bad
 mov eax,[edi+28]
 cmp eax,[Q+80]
 jne bad
 mov eax,[edi+60]
 cmp eax,[Q+84]
 jne bad
 mov eax,1
 ret

callback:
 pushfd
 pushad
 cld
 mov dword ptr [Q+64],0
 call scope
 test eax,eax
 jz callback_original
 mov ecx,[esp+24]
 cmp ecx,[Q+104]
 je callback_client
 cmp ecx,[Q+120]
 jne callback_original
 mov edi,[esp]
 call server_provider
 test eax,eax
 jz callback_original
 mov dword ptr [Q+92],1
 jmp callback_provider
callback_client:
 mov eax,[ecx+4]
 cmp eax,[esp]
 jne callback_original
 mov dword ptr [Q+92],0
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
 mov [Q+64],esp
 mov eax,[esp]
 mov [Q+68],eax
 mov [Q+72],esi
 mov [Q+76],ebx
 mov eax,[esp+28]
 mov [Q+80],eax
 mov eax,[esp+60]
 mov [Q+84],eax
 mov [Q+88],ecx
callback_original:
 # Restore the original machine state from a SECOND copy while retaining the
 # first frame as a live stack capability until the original callback returns.
 mov esi,esp
 sub esp,36
 mov edi,esp
 mov ecx,9
 cld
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
 mov esi,esp
 lea edi,[esp+36]
 mov ecx,9
 cld
 rep movsd
 mov dword ptr [Q+64],0
 add esp,36
 popad
 popfd
 jmp 0x75a4ab

receive:
 pushfd
 pushad
 cld
 call scope
 test eax,eax
 jz receive_original
 mov esi,[esp+40]
 mov ebx,[esp+44]
 call header
 test eax,eax
 jz receive_original
 cmp dword ptr [Q+116],2
 jne received_refused
 mov ecx,[esp+24]
 cmp ecx,[Q+104]
 jne received_refused
 call authenticated
 test eax,eax
 jz received_refused
 cmp dword ptr [Q+92],0
 jne received_refused
 cmp dword ptr [Q+84],1
 jne received_refused
 cmp dword ptr [Q+80],0
 jne received_refused
 mov eax,[ecx+4]
 cmp eax,[Q+68]
 jne received_refused
 mov eax,[Q+108]
 cmp [esi+4],eax
 jne received_refused
 call decode
 test eax,eax
 jz received_refused
 call guest_message
 jmp received
receive_original:
 popad
 popfd
 jmp {old_receive:#x}
received_refused:
 inc dword ptr [Q+40]
received:
 popad
 popfd
 ret 8

server_chat:
 pushfd
 pushad
 cld
 call scope
 test eax,eax
 jz server_original
 mov esi,[esp+40]
 mov ebx,[esp+60]
 call header
 test eax,eax
 jz server_original
 cmp dword ptr [Q+116],1
 jne server_original
 mov ecx,[esp+24]
 cmp ecx,[Q+120]
 jne server_original
 # Local host commands use the untouched stock stamp/broadcast path.
 # Only positively bound remote guest acknowledgements are consumed here.
 call authenticated
 test eax,eax
 jz server_original
 cmp dword ptr [Q+92],1
 jne server_original
 mov eax,[esp+44]
 test eax,eax
 jz server_original
 cmp eax,[Q+80]
 jne server_original
 call members
 test eax,eax
 jz server_original
 cmp edx,[Q+80]
 jne server_original
 cmp ecx,[Q+84]
 jne server_original
 cmp edx,[Q+56]
 jne server_original
 cmp ecx,[Q+60]
 jne server_original
 mov [Q+300],eax
 push dword ptr [Q+80]
 push offset Q+96
 mov ecx,[Q+120]
 call 0x63f300
 mov eax,[Q+96]
 cmp eax,[Q+300]
 jne server_original
 mov edx,[Q+80]
 cmp [eax+0x31],edx
 jne server_original
 mov esi,[esp+40]
 call decode
 test eax,eax
 jz server_consumed
 call host_message
server_consumed:
 popad
 popfd
 ret 8
server_original:
 popad
 popfd
 jmp 0x63e1a0

bind:
 mov eax,[Q+100]
 mov [Q+4],eax
 mov eax,[V+8]
 mov [Q+8],eax
 mov eax,[Q+104]
 mov [Q+20],eax
 mov eax,[eax+4]
 mov [Q+28],eax
 mov eax,[Q+108]
 mov [Q+48],eax
 mov eax,[Q+112]
 mov [Q+52],eax
 ret
pending_scope:
 mov eax,[Q+100]
 cmp eax,[Q+4]
 jne bad
 mov eax,[V+8]
 cmp eax,[Q+8]
 jne bad
 mov eax,[Q+104]
 cmp eax,[Q+20]
 jne bad
 mov eax,[eax+4]
 cmp eax,[Q+28]
 jne bad
 mov eax,[Q+108]
 cmp eax,[Q+48]
 jne bad
 mov eax,[Q+112]
 cmp eax,[Q+52]
 jne bad
 mov eax,[Q+100]
 mov eax,[eax+0x2eb]
 cmp eax,[T+12]
 jne bad
 mov esi,R+4
 mov edi,T+4
 mov ecx,7
 repe cmpsd
 sete al
 movzx eax,al
 ret
copy_request:
 mov esi,R
 mov edi,T
 mov ecx,9
 rep movsd
 ret

begin:
 pushfd
 pushad
 cld
 call available
 test eax,eax
 jz no
 call scope
 test eax,eax
 jz no
 cmp dword ptr [Q+116],1
 jne no
 mov eax,[esp+24]
 cmp eax,[V+8]
 jne no
 call members
 test eax,eax
 jz no
 mov [Q+56],edx
 mov [Q+60],ecx
 mov eax,[esp+28]
 mov edx,[esp+20]
 mov ecx,[Q+100]
 call {a['prepare']:#x}
 test eax,eax
 jz no
 cmp dword ptr [Q+12],0xffffffff
 je begin_cancel
 cmp dword ptr [Q+16],0xffffffff
 je begin_cancel
 inc dword ptr [Q+12]
 inc dword ptr [Q+16]
 call bind
 mov eax,[Q+12]
 mov [T+4],eax
 mov eax,[Q+16]
 mov [T+8],eax
 mov eax,[A+16]
 mov [T+12],eax
 mov eax,[A+8]
 mov [T+16],eax
 mov eax,[A+12]
 mov [T+20],eax
 mov eax,[A+28]
 mov [T+24],eax
 mov eax,[A+32]
 mov [T+28],eax
 mov dword ptr [T+32],0
 mov dword ptr [Q],1
 mov eax,1
 call send
 jmp yes
begin_cancel:
 call {a['cancel']:#x}
 mov dword ptr [Q],13
 jmp no
available:
 cmp dword ptr [Q],0
 je good
 cmp dword ptr [Q],4
 je good
 cmp dword ptr [Q],13
 jne bad
good:
 mov eax,1
 ret

guest_message:
 cmp dword ptr [R],1
 je guest_prepare
 cmp dword ptr [R],3
 je guest_commit
 cmp dword ptr [R],7
 je guest_abort
 cmp dword ptr [R],5
 jne ignored
 cmp dword ptr [Q],6
 jne ignored
 call pending_scope
 test eax,eax
 jz ignored
 mov eax,[R+32]
 cmp eax,[T+32]
 jne ignored
 mov dword ptr [Q],4
 inc dword ptr [Q+36]
 ret
guest_abort:
 cmp dword ptr [Q],2
 jne ignored
 call pending_scope
 test eax,eax
 jz ignored
 cmp dword ptr [R+32],0
 jne ignored
 call {a['cancel']:#x}
 mov dword ptr [Q],13
 ret
guest_prepare:
 call available
 test eax,eax
 jz ignored
 cmp dword ptr [R+4],0
 je ignored
 mov eax,[R+8]
 cmp eax,[Q+24]
 jbe ignored
 cmp dword ptr [R+32],0
 jne ignored
 mov edx,[Q+100]
 mov edx,[edx+0x2eb]
 cmp edx,[R+12]
 jne ignored
 mov [Q+24],eax
 call copy_request
 call bind
 mov ecx,[Q+100]
 mov eax,[T+16]
 mov edx,[T+20]
 call {a['prepare']:#x}
 test eax,eax
 jz guest_refuse
 mov eax,[A+28]
 cmp eax,[T+24]
 jne guest_cancel
 mov eax,[A+32]
 cmp eax,[T+28]
 jne guest_cancel
 mov dword ptr [Q],2
 mov eax,2
 jmp send
guest_cancel:
 call {a['cancel']:#x}
guest_refuse:
 mov dword ptr [Q],13
 mov eax,6
 jmp send
guest_commit:
 cmp dword ptr [Q],2
 jne ignored
 call pending_scope
 test eax,eax
 jz ignored
 mov eax,[R+32]
 mov [T+32],eax
 mov dword ptr [Q],5
 mov ecx,[Q+100]
 call {a['apply']:#x}
 test eax,eax
 jz poisoned
 mov eax,[A+32]
 cmp eax,[T+32]
 jne poisoned
 mov dword ptr [Q],6
 mov eax,4
 jmp send

host_message:
 cmp dword ptr [R],2
 je host_ready
 cmp dword ptr [R],4
 je host_done
 cmp dword ptr [R],6
 jne ignored
 cmp dword ptr [Q],1
 jne ignored
 call pending_scope
 test eax,eax
 jz ignored
 cmp dword ptr [R+32],0
 jne ignored
 call {a['cancel']:#x}
 mov dword ptr [Q],13
 ret
host_ready:
 cmp dword ptr [Q],1
 jne ignored
 call pending_scope
 test eax,eax
 jz ignored
 cmp dword ptr [R+32],0
 jne ignored
 mov dword ptr [Q],5
 mov ecx,[Q+100]
 call {a['apply']:#x}
 test eax,eax
 jz host_abort
 mov eax,[A+32]
 mov [T+32],eax
 mov dword ptr [Q],3
 mov eax,3
 jmp send
host_abort:
 # A recoverable backend refusal precedes mutation. Cancel on both peers.
 call {a['cancel']:#x}
 mov dword ptr [Q],13
 mov eax,7
 jmp send
host_done:
 cmp dword ptr [Q],3
 jne ignored
 call pending_scope
 test eax,eax
 jz ignored
 mov eax,[R+32]
 cmp eax,[T+32]
 jne ignored
 mov dword ptr [Q],4
 inc dword ptr [Q+36]
 mov eax,5
 jmp send
ignored:
 inc dword ptr [Q+40]
 ret
poisoned:
 mov dword ptr [Q],14
 inc dword ptr [Q+44]
parked:
 push 1000
 call dword ptr [0x7fc19c]
 jmp parked

# Synchronous original serializer copies the finite mutable UTF16 buffer before
# returning. It does not poll another receive callback. ACKs prove delivery.
send:
 mov [T],eax
 mov dword ptr [Q+508],{WORDS}
 mov dword ptr [Q+504],Q+512
 mov dword ptr [Q+512],0x00320041
 mov dword ptr [Q+516],0x003a0041
 mov esi,T
 mov edi,Q+520
 mov ebx,9
encode_word:
 lodsd
 mov ecx,8
encode_digit:
 rol eax,4
 mov edx,eax
 and edx,15
 cmp edx,10
 jb encode_number
 add edx,7
encode_number:
 add edx,48
 mov [edi],dx
 add edi,2
 loop encode_digit
 dec ebx
 jnz encode_word
 mov word ptr [edi],0
 push 0
 push 0
 push offset Q+504
 mov ecx,[Q+104]
 call 0x6347f0
 ret

session_reset:
 pushfd
 pushad
 cld
 call available
 test eax,eax
 jz no
 cmp dword ptr [Q+64],0
 jne no
 cmp dword ptr [A],1
 je no
 cmp dword ptr [A],2
 je no
 cmp dword ptr [A],14
 je no
 mov dword ptr [Q],0
 mov dword ptr [Q+24],0
 mov dword ptr [Q+64],0
 # Host epoch/sequence counters NEVER reset or wrap within the process.
 jmp yes
no:
 inc dword ptr [Q+40]
 mov dword ptr [esp+28],0
 popad
 popfd
 ret
yes:
 mov dword ptr [esp+28],1
 popad
 popfd
 ret
'''
    if old_callback is not None:
        start=asm.index('\ncallback:\n');end=asm.index('\nreceive:\n',start)
        callback=asm[start:end]
        # Only this protocol's positively identified packet owns the temporary
        # callback capability. Other traffic retains the complete prior chain.
        callback=callback.replace('jz callback_original','jz callback_prior')
        callback=callback.replace('jne callback_original','jne callback_prior')
        callback+=f'\ncallback_prior:\n popad\n popfd\n jmp {old_callback:#x}\n'
        asm=asm[:start]+callback+asm[end:]
        boundary='server_original:\n popad\n popfd\n jmp 0x63e1a0'
        if asm.count(boundary)!=1:
            raise ValueError('Exact native Server chat fallback required')
        asm=asm.replace(boundary,boundary.replace('0x63e1a0',hex(old_server)),1)
    machine, symbols = assemble(asm, ADDRESS, 'begin')
    if len(machine) > 8192:
        raise ValueError('Uninstalled protocol exceeds its two RX pages')
    return machine, symbols
