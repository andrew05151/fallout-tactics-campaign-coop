"""Host travel on the original guest map over the existing native carrier.

Only a currently held native Guest Provider callback grants inbound authority.
The guest mirrors bounded presentation fields and the original campaign clock;
it never calls destination/travel/admission callbacks. Ordinary Load/gameplay
retains the exact preceding routes. Native rendering/transport needs Wine proof.
"""
from functools import lru_cache
import struct

from tools import campaign_unified_sources as pe
from tools import campaign_bunker_handoff as terminal
from tools import campaign_map_transition as maps
from tools import campaign_load_delivery as carrier
from tools.campaign_freeport_debrief_patch import assemble

SOURCE_SHA='63051825c911e661185eabcaa42e899da061b576a1a9783b1b69c94b4f3bb2e3'
ADDRESS,DATA=0x15b0000,0x15b2000
MAGIC=0x504d3447
WORDS=15
PAYLOAD_BYTES=WORDS*4
PACKET_BYTES=16+PAYLOAD_BYTES
TICK,RECEIVE,CALLBACK=0x6ba780,0x632ed0,carrier.probe.CALLBACK


@lru_cache(maxsize=4)
def code(old_tick,old_receive,old_callback,active):
    readable=terminal.cache_code()[1]['readable']
    # Reuse the accepted held-frame comparison, not packet-supplied sender alone.
    with pe.capture()as emitted:
        carrier.code.cache_clear()
        carrier.code(0x180000,0x180100,0x180200,file_handoff=True)
    source=next(s.text for s in emitted if s.address==carrier.ADDRESS)
    held=source[source.index('\nauthenticated:'):source.index('\ncallback:')]
    held=held.replace(f"{carrier.probe.source.view.cache.code()[1]['readable']:#x}",f'{readable:#x}')
    text=f'''.intel_syntax noprefix
.section .text,"ax"
.global tick,receive,callback,scope,validate,apply,queue,send,authenticated
.equ W,{DATA:#x}
.equ Q,W+512
.equ A,{maps.DATA:#x}
.equ F,0xd0e000
tick:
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
 call poll
 pop ebp
 fxrstor [esp]
 mov esp,ebp
 popad
 popfd
 jmp {old_tick:#x}

scope:
 call {active:#x}
 test eax,eax
 jz bad
 mov eax,[0x8bdd2c]
 mov edx,0x251
 call {readable:#x}
 test eax,eax
 jz bad
 mov ebx,[0x8bdd2c]
 cmp dword ptr [ebx+0x199],65
 jne bad
 cmp dword ptr [ebx+0x19d],34
 jne bad
 cmp dword ptr [ebx+0x1a1],75
 jne bad
 mov esi,[A+8]
 mov eax,esi
 mov edx,0x255
 call {readable:#x}
 test eax,eax
 jz bad
 cmp esi,[F+16]
 jne bad
 cmp dword ptr [esi],0x824ec0
 jne bad
 cmp dword ptr [esi+9],0x824d34
 jne bad
 mov edi,[esi+4]
 cmp dword ptr [A+4],38
 je guest_readable
 mov eax,edi
 mov edx,0x2c
 call {readable:#x}
 test eax,eax
 jz bad
 cmp dword ptr [A+4],1
 jne bad
 cmp dword ptr [edi],0x83366c
 jne bad
 cmp [edi+0x28],esi
 jne bad
 cmp byte ptr [esi+0x10b],1
 jne bad
 cmp word ptr [esi+0x138],1
 jne bad
 cmp dword ptr [esi+0x130],1
 jne bad
 mov eax,[esi+0x248]
 cmp eax,[A+24]
 jne bad
 cmp eax,[F+104]
 jne bad
 mov edx,0xfb
 call {readable:#x}
 test eax,eax
 jz bad
 mov eax,[esi+0x248]
 cmp dword ptr [eax],0x825260
 jne bad
 jmp scope_valid
guest_readable:
 mov eax,edi
 mov edx,0x54
 call {readable:#x}
 test eax,eax
 jz bad
guest_scope:
 cmp dword ptr [edi],0x832aa4
 jne bad
 cmp [edi+0x48],esi
 jne bad
 cmp byte ptr [esi+0x10b],38
 jne bad
 cmp word ptr [esi+0x138],8
 jne bad
 cmp dword ptr [esi+0x130],0
 je bad
 cmp dword ptr [esi+0x130],1
 je bad
 cmp dword ptr [esi+0x248],0
 jne bad
scope_valid:
 cmp dword ptr [W],0
 jne scope_bound
 mov eax,[A+28]
 mov [W+4],eax
 mov [W+8],ebx
 mov [W+12],esi
 mov eax,[A+12]
 mov [W+16],eax
 mov eax,[A+16]
 mov [W+20],eax
 mov eax,[A+4]
 mov [W+24],eax
 mov [W+28],edi
 mov eax,[A+24]
 mov [W+32],eax
 mov eax,[A+28]
 mov eax,[eax+0x2eb]
 mov [W+36],eax
 mov eax,[0xd02000]
 mov [W+40],eax
 mov dword ptr [W],1
scope_bound:
 cmp [W+8],ebx
 jne bad
 cmp [W+12],esi
 jne bad
 cmp [W+28],edi
 jne bad
 mov eax,[A+28]
 cmp eax,[W+4]
 jne bad
 mov eax,[eax+0x2eb]
 cmp eax,[W+36]
 jne bad
 mov eax,[A+12]
 cmp eax,[W+16]
 jne bad
 mov eax,[A+16]
 cmp eax,[W+20]
 jne bad
 mov eax,[A+4]
 cmp eax,[W+24]
 jne bad
 mov eax,[0xd02000]
 cmp eax,[W+40]
 jne bad
 mov eax,1
 ret
bad:
 xor eax,eax
 ret
yes:
 mov eax,1
 ret

poll:
 cmp ecx,[A+16]
 jne poll_done
 cmp dword ptr [W+72],0
 jne poll_done
 call scope
 test eax,eax
 jz poll_done
 cmp dword ptr [W+24],38
 je guest_poll
 cmp dword ptr [W+24],1
 jne poll_done
 mov dword ptr [W+72],1
 # Refresh initial host canvas through the exact native travel reveal/redraw.
 cmp dword ptr [W+76],0
 jne host_time
 call {maps.code()[1]['guest_reveal']:#x}
 test eax,eax
 jz poll_unlock
 mov ecx,[W+20]
 mov eax,[ecx]
 call dword ptr [eax+0xc]
 mov dword ptr [W+76],1
host_time:
 call dword ptr [0x7fc14c]
 mov edx,eax
 sub eax,[W+68]
 cmp eax,200
 jb poll_unlock
 mov [W+68],edx
 cmp dword ptr [W+48],0x7ffffffe
 jae poll_unlock
 mov dword ptr [W+96],{MAGIC:#x}
 mov dword ptr [W+100],1
 mov eax,[W+40]
 mov [W+104],eax
 mov eax,[W+36]
 mov [W+108],eax
 mov eax,[W+48]
 inc eax
 mov [W+112],eax
 mov esi,[W+8]
 add esi,0x9d
 mov edi,W+116
 mov ecx,4
 rep movsd
 mov esi,[W+20]
 add esi,0x10a
 mov ecx,2
 rep movsd
 mov esi,0x8bdd50
 mov ecx,2
 rep movsd
 mov eax,[W+20]
 movzx eax,byte ptr [eax+0x101]
 mov [W+148],eax
 test eax,eax
 jnz destination_set
 # Native destination fields are unset until the first trip. Idle means here;
 # do not send unused heap contents as destination coordinates.
 mov eax,[W+124]
 mov [W+132],eax
 mov eax,[W+128]
 mov [W+136],eax
destination_set:
 mov dword ptr [W+152],0
 mov esi,W+96
 call validate
 test eax,eax
 jz poll_unlock
 mov eax,[W+112]
 mov [W+48],eax
 call send
poll_unlock:
 mov dword ptr [W+72],0
poll_done:
 ret
guest_poll:
 # Network callbacks publish data only. GUI work runs at this native map tick.
 mov eax,1
 mov edx,3
 lock cmpxchg [W+80],edx
 jne poll_done
 mov esi,W+160
 call validate
 test eax,eax
 jz guest_bad
 call apply
 jmp guest_applied
guest_bad:
 inc dword ptr [W+64]
guest_applied:
 mov dword ptr [W+80],0
 ret
send:
 mov dword ptr [W+88],W+96
 mov dword ptr [W+92],{PAYLOAD_BYTES//2}
 inc dword ptr [W+56]
 push 0
 push 0
 push W+88
 mov ecx,[W+12]
 call 0x6347f0
 ret

# ESI is a complete readable payload; validate all fields before any apply.
validate:
 cmp dword ptr [esi],{MAGIC:#x}
 jne bad
 cmp dword ptr [esi+4],1
 jne bad
 mov eax,[esi+8]
 cmp eax,[W+40]
 jne bad
 mov eax,[esi+12]
 cmp eax,[W+36]
 jne bad
 mov eax,[esi+16]
 test eax,eax
 jz bad
 cmp eax,0x7fffffff
 jae bad
 xor ecx,ecx
float_loop:
 mov eax,[esi+20+ecx*4]
 test cl,1
 jnz y_bound
 cmp eax,0x45985800
 ja bad
 jmp float_next
y_bound:
 cmp eax,0x451f6000
 ja bad
float_next:
 inc ecx
 cmp ecx,6
 jb float_loop
 cmp dword ptr [esi+48],0x7fffffff
 ja bad
 cmp dword ptr [esi+52],1
 ja bad
 cmp dword ptr [esi+56],0
 jne bad
 mov eax,1
 ret

# ESI=payload held by mailbox consumer. No GUI work in the Provider callback.
apply:
 mov eax,[esi+16]
 cmp eax,[W+52]
 jbe apply_done
 mov [W+52],eax
 add esi,20
 mov edi,[W+8]
 add edi,0x9d
 mov ecx,4
 rep movsd
 mov edi,[W+20]
 add edi,0x10a
 mov ecx,2
 rep movsd
 mov edi,0x8bdd50
 mov ecx,2
 rep movsd
 # Guest never independently advances travel, time, encounters or admission.
 mov eax,[W+20]
 mov byte ptr [eax+0x101],0
 call {maps.code()[1]['guest_reveal']:#x}
 # The entire original modal must be dirty, including frame/date/sidebar.
 mov ecx,[W+16]
 mov eax,[ecx]
 call dword ptr [eax+0xc]
 inc dword ptr [W+60]
apply_done:
 ret

# One bounded latest-snapshot mailbox, never a queue of travel actions. The
# producer and native map consumer never borrow a packet across callbacks.
# CAS also makes nested/reentrant dispatch fail safely without waiting.
queue:
 xor ecx,ecx
 xor eax,eax
 mov edx,2
 lock cmpxchg [W+80],edx
 je queue_owned
 cmp eax,1
 jne queue_busy
 mov eax,1
 lock cmpxchg [W+80],edx
 jne queue_busy
 mov ecx,1
queue_owned:
 mov eax,[esi+16]
 cmp eax,[W+52]
 jbe queue_duplicate
 cmp eax,[W+176]
 jbe queue_duplicate
 mov edi,W+160
 mov ecx,{WORDS}
 rep movsd
 mov dword ptr [W+80],1
 ret
queue_duplicate:
 mov [W+80],ecx
 ret
queue_busy:
 inc dword ptr [W+84]
 ret

# Cheap reserved-prefix detection; malformed controls never become chat text.
prefix:
 cmp ebx,20
 jb bad
 mov eax,esi
 mov edx,20
 call {readable:#x}
 test eax,eax
 jz bad
 cmp dword ptr [esi],0x12e
 jne bad
 cmp dword ptr [esi+16],{MAGIC:#x}
 jne bad
 mov eax,1
 ret
header:
 call prefix
 test eax,eax
 jz bad
 cmp ebx,{PACKET_BYTES}
 jne bad
 mov eax,esi
 mov edx,{PACKET_BYTES}
 call {readable:#x}
 test eax,eax
 jz bad
 cmp dword ptr [esi+8],{PAYLOAD_BYTES//2<<16:#x}
 jne bad
 cmp dword ptr [esi+12],0
 jne bad
 mov eax,1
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
 cmp dword ptr [W+24],38
 jne consumed
 mov ecx,[esp+24]
 cmp ecx,[W+12]
 jne rejected
 mov esi,[esp+40]
 mov ebx,[esp+44]
 call header
 test eax,eax
 jz rejected
 call authenticated
 test eax,eax
 jz rejected
 cmp dword ptr [Q+164],0
 jne rejected
 cmp dword ptr [Q+168],1
 jne rejected
 mov eax,[W+28]
 cmp eax,[Q+152]
 jne rejected
 cmp dword ptr [esi+4],1
 jne rejected
 add esi,16
 call validate
 test eax,eax
 jz rejected
 call queue
 jmp consumed
rejected:
 inc dword ptr [W+64]
consumed:
 popad
 popfd
 ret 8
receive_prior:
 popad
 popfd
 jmp {old_receive:#x}

callback:
 pushfd
 pushad
 cld
 # Foreign/nested callbacks permanently invalidate the outer capability.
 mov dword ptr [Q+148],0
 call scope
 test eax,eax
 jz callback_prior
 cmp dword ptr [W+24],38
 jne callback_prior
 mov ecx,[esp+24]
 cmp ecx,[W+12]
 jne callback_prior
 mov eax,[esp]
 cmp eax,[W+28]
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
 # Same preserved first-frame/native-dispatch/clear sequence as Load delivery.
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
'''
    machine,symbols=assemble(text,ADDRESS,'tick')
    if len(machine)>8192:raise ValueError('Bounded native map update helper required')
    return machine,symbols,text


def transform(raw,*,active):
    if pe.sha(raw)!=SOURCE_SHA:raise ValueError('Exact accepted paired-map parent required')
    if active!=0x15a047a:raise ValueError('Exact preceding native map lifetime helper required')
    targets=[]
    for at,size in ((TICK,5),(RECEIVE,7),(CALLBACK,12)):
        k=terminal.runtime._position(raw,at);span=raw[k:k+size]
        if span[:1]!=b'\xe9' or span[5:]!=bytes([0x90])*(size-5):
            raise ValueError('Exact preceding native map/carrier route required')
        targets.append(at+5+struct.unpack_from('<i',span,1)[0])
    if tuple(targets)!=(0x158052a,0xd1e336,0xd1e225):
        raise ValueError('Pinned preceding map/Load ownership required')
    machine,symbols,text=code(*targets,active)
    out=bytearray(raw);hooks=[]
    for (at,size,label),previous in zip(((TICK,5,'tick'),(RECEIVE,7,'receive'),
                                      (CALLBACK,12,'callback')),targets):
        k=terminal.runtime._position(raw,at)
        out[k:k+size]=b'\xe9'+struct.pack('<i',symbols[label]-at-5)+b'\x90'*(size-5)
        hooks.append(dict(address=at,bytes=size,label='map_updates_'+label,
                          previous_router=previous,router=symbols[label]))
    h,opt,table=pe.pe._headers(raw);count=struct.unpack_from('<H',raw,h+6)[0];header=table+count*40
    if (header+80>struct.unpack_from('<I',raw,opt+60)[0]or raw[header:header+80]!=bytes(80)
            or len(raw)%4096 or struct.unpack_from('<I',raw,opt+56)[0]>ADDRESS-pe.BASE):
        raise ValueError('Two bounded map update sections required')
    body=machine+bytes(8192-len(machine))
    for i,(name,address,content,flags)in enumerate(((b'.mapupd',ADDRESS,body,0x60000020),
            (b'.mapupst',DATA,bytes(4096),0xc0000040))):
        start=len(out);out+=content
        struct.pack_into('<8sIIIIIIHHI',out,header+i*40,name,len(content),address-pe.BASE,
                         len(content),start,0,0,0,0,flags)
    struct.pack_into('<H',out,h+6,count+2)
    struct.pack_into('<I',out,opt+4,struct.unpack_from('<I',raw,opt+4)[0]+8192)
    struct.pack_into('<I',out,opt+8,struct.unpack_from('<I',raw,opt+8)[0]+4096)
    struct.pack_into('<I',out,opt+56,DATA-pe.BASE+4096)
    return bytes(out),dict(source_sha256=SOURCE_SHA,executable_sha256=pe.sha(out),
        symbols=symbols,hooks=hooks,helper_bytes=len(machine),helper_sha256=pe.sha(machine),
        limits='Source-only host original-map presentation updates. Native Wine/Windows and mission handoff acceptance pending.'),text


def snapshot(memory):
    labels=('state','world','manager','client','root','child','role','provider','server',
            'world_counter','context','reserved','sent_seq','received_seq','sent','applied',
            'rejected','last_send_ms','busy','initial_reveal','mailbox_state','mailbox_busy')
    return dict(zip(labels,struct.unpack('<22I',memory.read(DATA,88))))
