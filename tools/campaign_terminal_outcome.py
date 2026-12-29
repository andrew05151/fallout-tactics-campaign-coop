"""Host failure containment on the existing reliable native chat channel.

First scope: the admitted current-roster Freeport transaction. Native TeamVictory
produces the result; only its terminal fields are mirrored, never combat state.
Provider callbacks copy bounded messages; native World ticks apply/finish them.
No positive/success outcome, export or reward can be created by this protocol.
"""
from functools import lru_cache
import struct
from tools import campaign_map_updates as maps
from tools import campaign_load_delivery as carrier
from tools import campaign_freeport_session_reset as session
from tools import campaign_freeport_roster_image as admission
from tools import campaign_runtime_roster as roster
from tools import campaign_runtime_freeport as runtime
from tools import campaign_unified_sources as pe
from tools.campaign_freeport_debrief_patch import assemble

SOURCE_SHA='f4851a3d7693001b28486b83ccaebd9c6f0338b856503ddc9e4f7efc49e672ab'
ADDRESS,DATA=0x15c2000,admission.DATA+0x900
MAGIC=0x354e4554
WORDS=61
PAYLOAD_BYTES=WORDS*4
PACKET_BYTES=16+PAYLOAD_BYTES
ROUND=0x4fcff0
ROUND_BYTES=bytes.fromhex('64a100000000')
SITES=((0x4fbf76,6,0xe9,'tick'),(0x632ed0,6,0xe9,'receive'),
       (0x63dc39,5,0xe8,'server_chat'),(0x75a49f,12,0xe9,'callback'))


@lru_cache(maxsize=8)
def code(old_tick,old_receive,old_server,old_callback,*,diagnostic_ticks=0):
    if type(diagnostic_ticks)is not int or not 0<=diagnostic_ticks<=900:
        raise ValueError('Explicit bounded diagnostic tick required')
    readable=roster.code()[1]['readable']
    ingress=carrier.probe.source.ingress_assembly({'readable':readable})
    ingress=ingress[:ingress.index('\n# Exact native CALL63dc39 wrapper.')]
    ingress=ingress.replace('[S+20]','[T+20]').replace(f'call {readable:#x}','call READABLE')
    with pe.capture()as emitted:
        carrier.code.__wrapped__(0x180000,0x180100,0x180200,file_handoff=True)
    source=next(s.text for s in emitted if s.address==carrier.ADDRESS)
    held=source[source.index('\nauthenticated:'):source.index('\ncallback:')]
    held=held.replace(f"call {carrier.probe.source.view.cache.code()[1]['readable']:#x}",'call READABLE')
    diagnostic=''
    if diagnostic_ticks:
        diagnostic=f'''
 cmp dword ptr [T+16],1
 jne no_diagnostic
 cmp dword ptr [T+32],0
 jne no_diagnostic
 mov eax,[T+4]
 mov eax,[eax+0x2eb]
 sub eax,[T+168]
 cmp eax,{diagnostic_ticks}
 jb no_diagnostic
 mov eax,2
 call team_victory
no_diagnostic:
'''
    text=f'''.intel_syntax noprefix
.section .text,"ax"
.global tick,round,receive,server_chat,callback,scope,poll,capture,validate,queue
.equ T,{DATA:#x}
.equ P,T+800
.equ Q,T+1024
.equ R,{session.DATA:#x}
.equ S,{admission.ADMISSION:#x}
.equ READABLE,terminal_readable

# Preserve original native scheduler ABI, including its post-call FX/flags.
round:
 push ebp
 mov ebp,esp
 push ecx
 pushfd
 pushad
 mov ecx,esp
 sub esp,544
 and esp,-16
 fxsave [esp]
 mov [esp+512],ecx
 fninit
 fldcw [esp]
 cld
 call hold_local_failure
 test eax,eax
 jnz round_held
 fxrstor [esp]
 mov esp,[esp+512]
 popad
 popfd
 push dword ptr [ebp+8]
 call native_round
 pushfd
 pushad
 mov ecx,esp
 sub esp,544
 and esp,-16
 fxsave [esp]
 mov [esp+512],ecx
 fninit
 fldcw [esp]
 cld
 mov eax,[ebp-4]
 mov edx,[ebp+8]
 call capture
 fxrstor [esp]
 mov esp,[esp+512]
 popad
 popfd
 lea esp,[esp+4]
 pop ebp
 ret 4
round_held:
 fxrstor [esp]
 mov esp,[esp+512]
 popad
 popfd
 lea esp,[esp+4]
 pop ebp
 ret 4
native_round:
 .byte {','.join(map(str,ROUND_BYTES))}
 jmp {ROUND+6:#x}

# A guest-local losing TeamVictory must not outrun the host's event. Resolve
# the same native effective teams as the scheduler rather than guessing from
# the raw controller team numbers. Authenticated stage2 still runs native I/O.
hold_local_failure:
 call scope
 test eax,eax
 jz bad
 cmp dword ptr [T+16],2
 jne bad
 cmp dword ptr [T+32],2
 je bad
 mov eax,[ebp-4]
 cmp eax,[T+4]
 jne bad
 cmp dword ptr [ebp+8],9
 jae bad
 push 1
 push 1
 call 0x4df680
 add esp,8
 cmp eax,[ebp+8]
 je bad
 push 8
 push 38
 call 0x4df680
 add esp,8
 cmp eax,[ebp+8]
 je bad
 jmp yes

tick:
 pushfd
 pushad
 mov ecx,esp
 sub esp,544
 and esp,-16
 fxsave [esp]
 mov [esp+512],ecx
 fninit
 fldcw [esp]
 cld
 call poll
 test eax,eax
 jnz tick_finished
 fxrstor [esp]
 mov esp,[esp+512]
 popad
 popfd
 jmp {old_tick:#x}
tick_finished:
 fxrstor [esp]
 mov esp,[esp+512]
 popad
 popfd
 mov al,0
 jmp 0x4fc178

# No Actor count or HP predicate: empty individual rosters remain participants.
scope_body:
 cmp dword ptr [0x948000],1
 jne bad
 cmp dword ptr [0xd02000],2
 jne bad
 cmp dword ptr [R],1
 jne bad
 cmp dword ptr [S],3
 jne bad
 mov ebp,[0x8bc564]
 mov eax,ebp
 mov edx,0x800
 call READABLE
 test eax,eax
 jz bad
 cmp [S+16],ebp
 jne bad
 cmp [{admission.DATA+4:#x}],ebp
 jne bad
 cmp dword ptr [{admission.DATA:#x}],3
 jne bad
 cmp byte ptr [ebp+0x7c9],1
 jne bad
 cmp dword ptr [ebp+0x7bb],1
 jne bad
 cmp dword ptr [ebp+0x2d1],0
 jne bad
 cmp dword ptr [ebp+0x2b9],0
 je bad
 mov esi,[ebp+0x733]
 mov edx,[ebp+0x737]
 sub edx,esi
 cmp edx,39*349
 jne bad
 mov eax,esi
 call READABLE
 test eax,eax
 jz bad
 mov ebx,1
human:
 imul edi,ebx,349
 add edi,esi
 cmp dword ptr [edi],0x80942c
 jne bad
 cmp dword ptr [edi+0x159],2
 jne bad
 cmp byte ptr [edi+4],1
 ja bad
 cmp [edi+0x3b],ebx
 jne bad
 mov eax,1
 cmp ebx,1
 je human_team
 mov eax,8
human_team:
 cmp word ptr [edi+0x39],ax
 jne bad
 cmp ebx,38
 je humans_done
 mov ebx,38
 jmp human
humans_done:
 mov edi,[0x8bc384]
 mov eax,edi
 mov edx,0x160
 call READABLE
 test eax,eax
 jz bad
 cmp dword ptr [edi],0x801ac8
 jne bad
 mov esi,[edi+0xfe]
 cmp esi,[R+20]
 jne bad
 cmp esi,[0xd0e010]
 jne bad
 mov eax,esi
 mov edx,0x24c
 call READABLE
 test eax,eax
 jz bad
 cmp dword ptr [esi],0x824ec0
 jne bad
 cmp dword ptr [esi+9],0x824d34
 jne bad
 mov ebx,[esi+4]
 cmp dword ptr [R+16],1
 je scope_host
 cmp dword ptr [R+16],2
 jne bad
 cmp byte ptr [esi+0x10b],38
 jne bad
 cmp word ptr [esi+0x138],8
 jne bad
 cmp dword ptr [esi+0x130],1
 jbe bad
 cmp dword ptr [esi+0x248],0
 jne bad
 mov eax,ebx
 mov edx,0x54
 call READABLE
 test eax,eax
 jz bad
 cmp dword ptr [ebx],0x832aa4
 jne bad
 cmp [ebx+0x48],esi
 jne bad
 jmp scope_identity
scope_host:
 cmp byte ptr [esi+0x10b],1
 jne bad
 cmp word ptr [esi+0x138],1
 jne bad
 cmp dword ptr [esi+0x130],1
 jne bad
 mov eax,ebx
 mov edx,0x2c
 call READABLE
 test eax,eax
 jz bad
 cmp dword ptr [ebx],0x83366c
 jne bad
 cmp [ebx+0x28],esi
 jne bad
 mov eax,[esi+0x248]
 mov edx,0xef
 call READABLE
 test eax,eax
 jz bad
 mov eax,[esi+0x248]
 cmp dword ptr [eax],0x825260
 jne bad
scope_identity:
 cmp dword ptr [T],1
 jne scope_new
 cmp [T+4],ebp
 jne scope_new
 cmp [T+8],edi
 jne scope_new
 cmp [T+20],esi
 jne scope_new
 cmp [T+24],ebx
 jne scope_new
 mov eax,[R+16]
 cmp eax,[T+16]
 jne scope_new
 mov eax,[R+24]
 cmp eax,[T+80]
 jne scope_new
 push esi
 push edi
 mov esi,R+32
 mov edi,T+84
 mov ecx,12
 repe cmpsd
 pop edi
 pop esi
 jne scope_new
 jmp yes
scope_new:
 # Retire all private event/held-frame state on a new accepted transaction.
 push esi
 push edi
 mov edi,T
 mov ecx,1792/4
 xor eax,eax
 rep stosd
 pop edi
 pop esi
 mov [T+4],ebp
 mov [T+8],edi
 mov dword ptr [T+12],2
 mov eax,[R+16]
 mov [T+16],eax
 mov [T+20],esi
 mov [T+24],ebx
 mov eax,[esi+0x248]
 mov [T+28],eax
 mov eax,[R+24]
 mov [T+80],eax
 mov eax,[ebp+0x2eb]
 mov [T+168],eax
 mov esi,R+32
 mov edi,T+84
 mov ecx,12
 rep movsd
 mov dword ptr [T],1
yes:
 mov eax,1
 ret
bad:
 xor eax,eax
 ret

# EAX=original receiver, EDX=original scheduler argument. Only actual host loss.
capture:
 push eax
 push edx
 call scope
 test eax,eax
 pop edx
 pop eax
 jz capture_done
 cmp dword ptr [T+16],1
 jne capture_done
 cmp eax,[T+4]
 jne capture_done
 cmp dword ptr [T+32],0
 jne capture_done
 cmp edx,9
 jae capture_done
 cmp edx,1
 je capture_done
 cmp edx,8
 je capture_done
 mov esi,[eax+0x733]
 cmp byte ptr [esi+349+0x127],0
 jne capture_done
 cmp byte ptr [esi+38*349+0x127],0
 jne capture_done
 mov ecx,[eax+0x2d5]
 cmp ecx,[eax+0x2eb]
 jbe capture_done
 mov [T+36],edx
 mov [T+40],ecx
 mov ecx,[eax+0x2eb]
 mov [T+44],ecx
 mov dword ptr [T+48],1
 # Immutable host-native terminal tally, one packed count/flag per controller.
 mov edi,T+256+88
 mov ecx,39
capture_player:
 mov eax,[esi+0x128]
 cmp eax,0x3fffffff
 ja capture_done
 shl eax,1
 movzx edx,byte ptr [esi+0x127]
 cmp edx,1
 ja capture_done
 or eax,edx
 stosd
 add esi,349
 loop capture_player
 mov dword ptr [T+32],1
 # The original 150-step deadline must not retire transport before ACK or
 # bounded recovery. Keep its real value only in the immutable event.
 mov ecx,[T+4]
 mov dword ptr [ecx+0x2d5],0x7fffffff
 call dword ptr [0x7fc14c]
 mov [T+160],eax
 mov dword ptr [T+56],0
capture_done:
 ret

poll:
 call scope
 test eax,eax
 jz poll_no
 # Only the World tick may repair a local loss queued during admission.
 # Scope also runs in Provider callbacks and never writes native World data.
 cmp dword ptr [T+16],2
 jne poll_qualified
 cmp dword ptr [T+32],0
 jne poll_qualified
 mov edi,[T+4]
 cmp dword ptr [edi+0x2d5],0
 jle poll_qualified
 mov esi,[edi+0x733]
 cmp byte ptr [esi+349+0x127],0
 jne poll_qualified
 cmp byte ptr [esi+38*349+0x127],0
 jne poll_qualified
 mov dword ptr [edi+0x2d5],-1
poll_qualified:
{diagnostic}
 cmp dword ptr [T+16],1
 jne poll_guest
 cmp dword ptr [T+32],1
 jne poll_no
 cmp dword ptr [T+52],1
 je finish
 call dword ptr [0x7fc14c]
 mov edx,eax
 sub eax,[T+160]
 cmp eax,10000
 jae finish
 mov eax,edx
 sub eax,[T+56]
 cmp eax,250
 jb poll_no
 mov [T+56],edx
 mov eax,1
 call build_send
 jmp poll_no
poll_guest:
 xor eax,eax
 mov edx,3
 mov ecx,1
 mov eax,1
 lock cmpxchg [T+136],edx
 jne poll_no
 cmp dword ptr [T+32],0
 jne guest_duplicate
 mov dword ptr [T+32],2
 mov eax,[T+256+68]
 mov [T+36],eax
 mov eax,[T+256+72]
 mov [T+40],eax
 mov eax,[T+256+76]
 mov [T+44],eax
 mov dword ptr [T+48],1
 # Native TeamVictory provides original local loss presentation; the host's
 # tally replaces only terminal fields, including any conflicting local result.
 mov ecx,[T+4]
 mov dword ptr [ecx+0x2d5],-1
 mov eax,[T+36]
 call team_victory
 mov ebp,[T+4]
 mov dword ptr [ebp+0x2d1],0
 mov edi,[ebp+0x733]
 mov esi,T+256+88
 mov ecx,39
apply_player:
 lodsd
 mov edx,eax
 and edx,1
 mov [edi+0x127],dl
 shr eax,1
 mov [edi+0x128],eax
 add edi,349
 loop apply_player
 inc dword ptr [T+72]
guest_duplicate:
 mov dword ptr [T+136],0
 mov eax,2
 call build_send
 jmp finish
poll_no:
 xor eax,eax
 ret
finish:
 mov dword ptr [T+32],3
 mov ecx,[T+4]
 call 0x4fd210
 mov eax,1
 ret

# Same original TeamVictory implementation, with its original native team name.
team_victory:
 imul eax,eax,18
 mov edx,[T+4]
 mov edx,[edx+eax+0x46d]
 sub esp,16
 mov [esp+11],edx
 mov ecx,esp
 call 0x68c610
 add esp,16
 ret

# EAX=kind. Use a private StringView, original serializer and reliable Provider.
build_send:
 mov edi,T+512
 mov dword ptr [edi],{MAGIC:#x}
 mov dword ptr [edi+4],1
 mov [edi+8],eax
 mov dword ptr [edi+12],2
 mov esi,T+80
 add edi,16
 mov ecx,13
 rep movsd
 mov eax,[T+36]
 stosd
 mov eax,[T+40]
 stosd
 mov eax,[T+44]
 stosd
 mov eax,1
 stosd
 xor eax,eax
 stosd
 mov esi,T+256+88
 mov ecx,39
 rep movsd
 # Original String stores its length immediately before the pointed UTF16
 # data. The serializer reads [view.pointer-4], not view.pointer+4.
 mov dword ptr [T+508],{PAYLOAD_BYTES//2}
 mov dword ptr [T+768],T+512
 inc dword ptr [T+60]
 push 0
 push 0
 push T+768
 mov ecx,[T+20]
 mov dword ptr [T+172],1
 call 0x6347f0
 # Native loopback queues a copy; its pump consumes the publication later.
 ret

prefix:
 cmp ebx,20
 jb bad
 mov eax,esi
 mov edx,20
 call READABLE
 test eax,eax
 jz bad
 cmp dword ptr [esi],0x12e
 jne bad
 cmp dword ptr [esi+16],{MAGIC:#x}
 jne bad
 jmp yes
header:
 call prefix
 test eax,eax
 jz bad
 cmp ebx,{PACKET_BYTES}
 jne bad
 mov eax,esi
 mov edx,{PACKET_BYTES}
 call READABLE
 test eax,eax
 jz bad
 cmp dword ptr [esi+8],{PAYLOAD_BYTES//2<<16:#x}
 jne bad
 cmp dword ptr [esi+12],0
 jne bad
 jmp yes

# ESI=payload, all bytes already readable. Entire accepted mission identity.
validate:
 cmp dword ptr [esi],{MAGIC:#x}
 jne bad
 cmp dword ptr [esi+4],1
 jne bad
 cmp dword ptr [esi+12],2
 jne bad
 push esi
 add esi,16
 mov edi,T+80
 mov ecx,13
 repe cmpsd
 pop esi
 jne bad
 mov eax,[esi+68]
 cmp eax,9
 jae bad
 cmp eax,1
 je bad
 cmp eax,8
 je bad
 mov eax,[esi+76]
 cmp eax,0x7fffffff-150
 ja bad
 add eax,150
 cmp eax,[esi+72]
 jne bad
 cmp dword ptr [esi+80],1
 jne bad
 cmp dword ptr [esi+84],0
 jne bad
 cmp dword ptr [esi+88+1*4],0
 jne bad
 cmp dword ptr [esi+88+38*4],0
 jne bad
 mov ecx,39
 lea edi,[esi+88]
validate_player:
 test dword ptr [edi],0x80000000
 jnz bad
 add edi,4
 loop validate_player
 jmp yes
queue:
 xor eax,eax
 mov edx,2
 lock cmpxchg [T+136],edx
 jne queue_done
 mov edi,T+256
 mov ecx,{WORDS}
 rep movsd
 mov dword ptr [T+136],1
queue_done:
 ret

receive:
 pushfd
 pushad
 cld
 mov esi,[esp+40]
 mov ebx,[esp+44]
 call prefix
 test eax,eax
 jz receive_prior
 call scope
 test eax,eax
 jz rejected
 cmp dword ptr [T+16],2
 jne consumed
 mov ecx,[esp+24]
 cmp ecx,[T+20]
 jne rejected
 mov esi,[esp+40]
 mov ebx,[esp+44]
 call header
 test eax,eax
 jz rejected
 call authenticated
 test eax,eax
 jz rejected
 cmp dword ptr [Q+176],0
 jne rejected
 cmp dword ptr [Q+164],0
 jne rejected
 cmp dword ptr [Q+168],1
 jne rejected
 mov eax,[T+24]
 cmp eax,[Q+152]
 jne rejected
 cmp dword ptr [esi+4],1
 jne rejected
 add esi,16
 cmp dword ptr [esi+8],1
 jne rejected
 call validate
 test eax,eax
 jz rejected
 inc dword ptr [T+64]
 call queue
 jmp consumed
rejected:
 inc dword ptr [T+68]
consumed:
 popad
 popfd
 ret 8
receive_prior:
 popad
 popfd
 jmp {old_receive:#x}

server_chat:
 pushfd
 pushad
 cld
 mov esi,[esp+40]
 mov ebx,[esp+60]
 call prefix
 test eax,eax
 jz server_prior
 call scope
 test eax,eax
 jz rejected
 cmp dword ptr [T+16],1
 jne rejected
 mov ecx,[esp+24]
 cmp ecx,[T+28]
 jne rejected
 mov esi,[esp+40]
 mov ebx,[esp+60]
 call header
 test eax,eax
 jz rejected
 # The original local queue pump (not the remote Provider callback) delivers
 # host publications asynchronously. Its saved ESI is the actual endpoint.
 cmp dword ptr [esp+52],0x7578c4
 jne remote_ack
 cmp dword ptr [T+172],1
 jne rejected
 mov edi,[esp+48]
 mov eax,edi
 mov edx,0x30
 call READABLE
 test eax,eax
 jz rejected
 cmp dword ptr [edi],0x83366c
 jne rejected
 mov eax,[T+28]
 cmp [edi+0x28],eax
 jne rejected
 cmp byte ptr [edi+0x1a],0
 je rejected
 mov eax,[T+24]
 cmp [0x8be614],eax
 jne local_pair_reverse
 cmp [0x8be618],edi
 jne rejected
 jmp local_pair_valid
local_pair_reverse:
 cmp [0x8be618],eax
 jne rejected
 cmp [0x8be614],edi
 jne rejected
local_pair_valid:
 xor eax,eax
 cmp byte ptr [edi+0x19],0
 je local_source_valid
 mov eax,[edi+0x2c]
local_source_valid:
 cmp eax,[esp+44]
 jne rejected
 mov esi,[esp+40]
 add esi,16
 mov edi,T+512
 mov ecx,{WORDS}
 repe cmpsd
 jne rejected
 mov dword ptr [T+172],0
 jmp server_prior
remote_ack:
 call authenticated
 test eax,eax
 jz rejected
 cmp dword ptr [Q+176],1
 jne rejected
 mov eax,[esp+44]
 cmp eax,[Q+164]
 jne rejected
 mov edx,8
 call READABLE
 test eax,eax
 jz rejected
 mov eax,[Q+164]
 mov edx,[eax+4]
 cmp edx,[Q+168]
 jne rejected
 mov [P+164],eax
 mov ecx,[esp+24]
 mov [P+144],ecx
 call server_member
 test eax,eax
 jz rejected
 cmp dword ptr [P+120],1
 je rejected
 cmp dword ptr [P+124],0
 je rejected
 mov esi,[esp+40]
 add esi,16
 cmp dword ptr [esi+8],2
 jne rejected
 call validate
 test eax,eax
 jz rejected
 cmp dword ptr [T+32],1
 jne consumed
 mov eax,[esi+68]
 cmp eax,[T+36]
 jne rejected
 mov eax,[esi+72]
 cmp eax,[T+40]
 jne rejected
 mov eax,[esi+76]
 cmp eax,[T+44]
 jne rejected
 mov dword ptr [T+52],1
 inc dword ptr [T+64]
 jmp consumed
server_prior:
 popad
 popfd
 jmp {old_server:#x}

callback:
 pushfd
 pushad
 cld
 mov dword ptr [Q+148],0
 call scope
 test eax,eax
 jz callback_prior
 mov ecx,[esp+24]
 cmp dword ptr [T+16],2
 jne callback_server
 cmp ecx,[T+20]
 jne callback_prior
 mov eax,[T+24]
 cmp eax,[esp]
 jne callback_prior
 mov dword ptr [Q+176],0
 jmp callback_provider
callback_server:
 cmp ecx,[T+28]
 jne callback_prior
 mov edi,[esp]
 call server_provider
 test eax,eax
 jz callback_prior
 mov dword ptr [Q+176],1
callback_provider:
 mov eax,[esp]
 mov edx,0x54
 call READABLE
 test eax,eax
 jz callback_prior
 mov eax,[esp]
 cmp dword ptr [eax],0x832aa4
 jne callback_prior
 mov ecx,[esp+24]
 cmp [eax+0x48],ecx
 jne callback_prior
 mov esi,[esp+20]
 mov ebx,[esp+52]
 call header
 test eax,eax
 jz callback_prior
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
callback_prior:
 popad
 popfd
 jmp {old_callback:#x}
{held}
{ingress}
'''+runtime.fx_wrapper('scope','scope_body')+runtime.fx_wrapper('terminal_readable',hex(readable))
    machine,symbols=assemble(text,ADDRESS,'tick')
    if len(machine)>8192:raise ValueError('Bounded terminal RX helper required')
    return machine,symbols,text


def transform(raw,*,diagnostic_ticks=0):
    if pe.sha(raw)!=SOURCE_SHA:raise ValueError('Exact accepted Save-guard image required')
    targets=[]
    for at,size,opcode,label in SITES:
        k=runtime.reuse._position(raw,at);span=raw[k:k+size]
        if span[0]!=opcode or span[5:]!=b'\x90'*(size-5):
            raise ValueError('Exact preceding terminal route required: '+label)
        targets.append(at+5+struct.unpack_from('<i',span,1)[0])
    if tuple(targets)!=(0x15b4458,0x15b067a,0xd1e401,0x15b0710):
        raise ValueError('Exact four named terminal predecessors required')
    k=runtime.reuse._position(raw,ROUND)
    if raw[k:k+6]!=ROUND_BYTES:raise ValueError('Original native scheduler entry required')
    state=runtime.reuse._position(raw,DATA)
    if raw[state:state+1792]!=bytes(1792):raise ValueError('Unused bounded cache-tail state required')
    machine,symbols,text=code(*targets,diagnostic_ticks=diagnostic_ticks)
    h,opt,table=pe.pe._headers(raw);sections=pe.sections(raw);last=sections[-1]
    if(last.name!='.rtfp' or last.flags!=0x60000020 or last.size!=28672 or last.raw_size!=28672
            or last.raw+last.raw_size!=len(raw)or struct.unpack_from('<I',raw,opt+56)[0]!=ADDRESS-pe.BASE):
        raise ValueError('Exact final Save-guard RX allocation required')
    out=bytearray(raw);ledger=[]
    for (at,size,opcode,label),target in zip(SITES,targets):
        k=runtime.reuse._position(raw,at)
        out[k:k+size]=bytes([opcode])+struct.pack('<i',symbols[label]-at-5)+b'\x90'*(size-5)
        ledger.append(dict(address=at,bytes=size,opcode=opcode,label='terminal_'+label,
            previous_router=target,previous_bytes=raw[k:k+size].hex(),router=symbols[label]))
    k=runtime.reuse._position(raw,ROUND)
    out[k:k+6]=b'\xe9'+struct.pack('<i',symbols['round']-ROUND-5)+b'\x90'
    ledger.append(dict(address=ROUND,bytes=6,opcode=0xe9,label='terminal_round',
        previous_bytes=ROUND_BYTES.hex(),router=symbols['round']))
    out+=machine+bytes(8192-len(machine));header=table+(len(sections)-1)*40
    for field in (8,16):struct.pack_into('<I',out,header+field,last.size+8192)
    struct.pack_into('<I',out,opt+4,struct.unpack_from('<I',raw,opt+4)[0]+8192)
    struct.pack_into('<I',out,opt+56,ADDRESS-pe.BASE+8192)
    return bytes(out),dict(parent_sha256=SOURCE_SHA,executable_sha256=pe.sha(out),
        address=ADDRESS,data=DATA,state_bytes=1792,bytes=len(machine),helper_sha256=pe.sha(machine),
        symbols=symbols,hooks=ledger,diagnostic_ticks=diagnostic_ticks,
        limits='Current Freeport host failure containment only; native and source acceptance pending. '
               'Diagnostic variant triggers real host TeamVictory with living soldiers; no HP changes.'),text


def snapshot(mem, *, data=DATA):
    names=('valid','world','game','context','role','client','provider','server','event',
           'team','due','counter','event_sequence','ack','last_sent_ms','sent',
           'received','rejected','applied')
    result=dict(zip(names,[mem.u32(data+4*i)for i in range(len(names))]))
    result.update(request_sequence=mem.u32(data+80),mailbox=mem.u32(data+136),
                  initial_counter=mem.u32(data+168),publication_pending=mem.u32(data+172),
                  captured_ms=mem.u32(data+160),outgoing_utf16_length=mem.u32(data+508),
                  outgoing_human_tallies=[mem.u32(data+512+88+i*4)for i in (1,38)])
    return result
