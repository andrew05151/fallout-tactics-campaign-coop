"""Diagnostic shared hold around the original native Play Bink lifecycle.

Default stage2 retains the native65/66 queue/seen lists/decoder/cleanup and
swallows skip. The explicit stage3 overlay requires both users' votes and
applies the end request only from the original live MovieWindow update.
Private finite generations do not wrap. Current native member records carry
HELD/DONE/RELEASE_READY through the established guaranteed ready publisher.
No connected timeout or natural finish supplies another user's skip consent.
Source, protocol interleavings and native two-Wine qualification are REQUIRED.
"""
from functools import lru_cache
import struct
from tools import campaign_cinematic_containment as parent
from tools.campaign_freeport_debrief_patch import assemble

pe=parent.pe
SOURCE_SHA='c0aa3814f49eb81a8f392a0a387af468ad5fdf5ec4c021e2398ac7177b6a4d55'
ADDRESS,DATA=0x15e9000,parent.parent.alt.DATA+256
SITES={
    0x688d20:('execute',7,'e9dbf2f5009090','jump'),
    0x4fbf76:('tick',6,'e985b00e0190','jump'),
    0x4fc0c5:('inner',5,'e8169c1300','call'),
    0x47a050:('callback_enter',6,'64a100000000','jump'),
    0x47a292:('callback_leave',7,'8b4c24385f5e5d','jump'),
    0x47a21e:('bind_window',5,'e8fdde0200','call'),
    0x47a241:('post_trigger',5,'e83aff1f00','call'),
    0x4a7e98:('skip_input',5,'e853062800','call'),
    0x4a7f56:('skip_input',5,'e895052800','call'),
}


@lru_cache(maxsize=2)
def code(unanimous_skip=False):
    if type(unanimous_skip)is not bool:raise ValueError('Explicit cinematic mode required')
    h=parent.code()[1]
    readable=parent.parent.parent.cache.code()[1]['readable']
    fx=parent.parent.parent.runtime.fx_wrapper
    source=f'''.intel_syntax noprefix
.section .text,"ax"
.global execute,tick,inner,callback_enter,callback_leave,bind_window,post_trigger,skip_input,driver
.equ D,{DATA:#x}
.equ C,{parent.DATA:#x}
# State0 idle,1 held,2 local done,3 both done/release-ready. GEN1..5 uses
# disjoint three-value banks4..18. GEN exhaustion or identity loss holds closed.
# D: state0,World4,Game8,Client12,local16,peer20,context24,actionTick28,
# targetTick32,gen36,base40,callbackActive44,callbackSeen48,window52,done56,
# fault60,published64,republish68,driverCalls72,heldFrames76,innerBlocks80,
# binds84,callbackStarts88,callbackEnds92,triggerSkips96,skipSwallows100,
# actionCalls104,nativeActions108,releases112,peerPhase116,lastCounter120,
# serverTick124,membershipBitmap128,membershipOwnCount132,membershipPeer136,
# originalPause140,qualifiedRole144,lastNativeReady148,retirements152.
execute:
 pushfd
 pushad
 inc dword ptr [D+104]
 mov esi,ecx
 call begin
 test eax,eax
 jz execute_fallback
 cmp eax,1
 jne execute_refused
 popad
 popfd
 call {h['native_execute']:#x}
 pushfd
 pushad
 inc dword ptr [D+108]
 call after_action
execute_refused:
 popad
 popfd
 ret
execute_fallback:
 popad
 popfd
 jmp {h['execute']:#x}

begin_body:
 call {h['scope']:#x}
 test eax,eax
 jz no
 # A second action cannot overwrite a live lease. Hold/refuse; do not silently
 # complete it, call unsafe native playback or reuse a finite wire generation.
 cmp dword ptr [D],0
 jne overlap
 mov eax,[0x8bc564]
 mov [D+4],eax
 mov edx,[eax+0x2eb]
 mov [D+28],edx
 cmp byte ptr [eax+0x5d2],0
 je boundary_ready
 inc edx
boundary_ready:
 mov [D+32],edx
 mov edx,[eax+0x2db]
 mov [D+140],edx
 mov eax,[0x8bc384]
 mov [D+8],eax
 mov edx,[eax+0xfe]
 mov [D+12],edx
 mov ecx,[edx+0x130]
 mov [D+16],ecx
 movzx ecx,byte ptr [edx+0x10b]
 mov [D+144],ecx
 mov eax,[0xd02000]
 mov [D+24],eax
 mov dword ptr [D],1
 mov dword ptr [D+20],0
 mov dword ptr [D+44],0
 mov dword ptr [D+48],0
 mov dword ptr [D+52],0
 mov dword ptr [D+56],0
 mov dword ptr [D+60],0
 mov dword ptr [D+64],0
 mov dword ptr [D+68],0
 cmp dword ptr [D+36],5
 jae exhausted
 mov eax,[D+8]
 mov edx,0x230
 call {readable:#x}
 test eax,eax
 jz unsafe_entry
 mov eax,[D+8]
 cmp dword ptr [eax+0x220],0
 jne unsafe_entry
 cmp dword ptr [0x8be430],0
 jne unsafe_entry
 mov eax,[0x8bdc94]
 cmp eax,[0x8bdc98]
 jne unsafe_entry
 cmp byte ptr [{parent.FINISHED:#x}],1
 jne unsafe_entry
 mov edi,[D+12]
 cmp byte ptr [edi+0x104],1
 jne unsafe_entry
 call members
 test eax,eax
 jz unsafe_entry
 mov eax,[D+136]
 mov [D+20],eax
 inc dword ptr [D+36]
 mov eax,[D+36]
 lea eax,[eax+eax*2+1]
 mov [D+40],eax
 mov eax,1
 ret
overlap:
 mov dword ptr [D+60],1
 jmp refused
exhausted:
 mov dword ptr [D+60],2
 jmp refused
unsafe_entry:
 mov dword ptr [D+60],3
refused:
 mov byte ptr [{parent.FINISHED:#x}],0
 mov eax,2
 ret

after_action_body:
 cmp dword ptr [D+60],0
 jne no
 cmp byte ptr [{parent.FINISHED:#x}],0
 je yes
 # Native already-seen/empty action: no callback is pending, but still require
 # the other current participant's matching DONE before letting World run.
 mov dword ptr [D+56],1
 mov dword ptr [D],2
 jmp yes

tick:
 pushfd
 pushad
 cmp esi,[0x8bc564]
 jne tick_prior
 call driver
 test eax,eax
 jz tick_prior
 popad
 popfd
 jmp 0x4fc178
tick_prior:
 popad
 popfd
 jmp {parent.parent.ADDRESS:#x}

inner:
 pushfd
 pushad
 cmp dword ptr [D],0
 je inner_native
 cmp esi,[D+4]
 jne inner_native
 cmp esi,[0x8bc564]
 jne inner_native
 cmp ecx,[D+12]
 jne inner_native
 inc dword ptr [D+80]
 popad
 popfd
 xor eax,eax
 ret
inner_native:
 popad
 popfd
 jmp 0x635ce0

driver_body:
 inc dword ptr [D+72]
 cmp dword ptr [D],0
 je no
 mov eax,[0x8bc564]
 cmp eax,[D+4]
 jne retired
 cmp dword ptr [D+60],0
 jne held
 call lease_context
 test eax,eax
 jz held_fault
 mov eax,[D+4]
 mov eax,[eax+0x2eb]
 mov [D+120],eax
 cmp eax,[D+32]
 ja boundary_fault
 jb publish_held
 cmp dword ptr [D],2
 je local_done
 cmp dword ptr [D],3
 je release_ready
 jmp publish_held
local_done:
 mov eax,[D+116]
 mov edx,[D+40]
 inc edx
 cmp eax,edx
 je both_done
 inc edx
 cmp eax,edx
 jne publish_held
both_done:
 mov dword ptr [D],3
 # Publish READY and stay held for this frame. The peer may not have observed
 # our DONE yet; native level replication can collapse intermediate values.
 jmp publish_held
release_ready:
 mov eax,[D+116]
 mov edx,[D+40]
 add edx,2
 cmp eax,edx
 je released
 # Only after BOTH DONE were proved may native idle, a later finite movie bank
 # or original story19..27 retire the acknowledged movie. Never treat these as
 # DONE evidence in state2. Current World/Client/member identity is rechecked.
 cmp eax,1
 je released
 cmp eax,edx
 jbe publish_held
 cmp eax,18
 jbe released
 cmp eax,19
 jb publish_held
 cmp eax,27
 jbe released
 jmp publish_held
released:
 mov dword ptr [D],0
 mov dword ptr [D+44],0
 mov dword ptr [D+52],0
 inc dword ptr [D+112]
 mov edx,1
 call publish
 jmp no
publish_held:
 mov edx,[D+40]
 add edx,[D]
 dec edx
 call publish
held:
 inc dword ptr [D+76]
 mov eax,1
 ret
boundary_fault:
 mov dword ptr [D+60],4
 jmp held
held_fault:
 mov dword ptr [D+60],5
 jmp held
retired:
 # New current World is native session retirement. Do not touch an old Client
 # or write a ready byte through a stale pointer into another session.
 mov dword ptr [D],0
 mov dword ptr [D+44],0
 mov dword ptr [D+52],0
 inc dword ptr [D+152]
 jmp no

lease_context:
 cmp dword ptr [0x948000],1
 jne no
 mov eax,[0xd02000]
 cmp eax,[D+24]
 jne no
 mov eax,[D+4]
 mov edx,0x800
 call {readable:#x}
 test eax,eax
 jz no
 mov eax,[D+4]
 cmp byte ptr [eax+0x60],1
 jne no
 cmp byte ptr [eax+0x7c9],1
 jne no
 mov eax,[0x8bc384]
 cmp eax,[D+8]
 jne no
 mov edx,0x230
 call {readable:#x}
 test eax,eax
 jz no
 mov eax,[D+8]
 cmp dword ptr [eax],0x801ac8
 jne no
 mov eax,[eax+0xfe]
 cmp eax,[D+12]
 jne no
 mov edx,0x250
 call {readable:#x}
 test eax,eax
 jz no
 mov edi,[D+12]
 cmp dword ptr [edi],0x824ec0
 jne no
 mov eax,[edi+0x130]
 cmp eax,[D+16]
 jne no
 movzx eax,byte ptr [edi+0x10b]
 cmp eax,[D+144]
 jne no
 cmp eax,1
 je lease_host
 cmp eax,38
 jne no
 cmp dword ptr [edi+0x248],0
 jne no
 jmp lease_members
lease_host:
 mov eax,[edi+0x248]
 mov edx,0xef
 call {readable:#x}
 test eax,eax
 jz no
 mov eax,[edi+0x248]
 cmp dword ptr [eax],0x825260
 jne no
 mov edx,[D+16]
 cmp [eax+0xa1],edx
 jne no
 mov eax,[eax+0x95]
 mov [D+124],eax
lease_members:
 call members
 test eax,eax
 jz no
 mov eax,[D+136]
 cmp eax,[D+20]
 jne no
 jmp yes

# Established native Client circular-list layout. Match actual local and peer
# IDs every frame; a foreign/new member cannot supply movie completion.
members:
 cmp dword ptr [edi+0x146],2
 jne no
 mov ebx,[edi+0x142]
 mov eax,ebx
 mov edx,8
 call {readable:#x}
 test eax,eax
 jz no
 mov ebp,ebx
 mov esi,[ebx]
 mov ecx,2
 mov dword ptr [D+128],0
 mov dword ptr [D+132],0
 mov dword ptr [D+136],0
member:
 cmp esi,ebx
 je no
 mov eax,esi
 mov edx,0x40
 call {readable:#x}
 test eax,eax
 jz no
 cmp [esi+4],ebp
 jne no
 cmp byte ptr [esi+8],1
 jne no
 cmp byte ptr [esi+0xf],1
 jne no
 mov eax,[esi+0x35]
 test eax,eax
 jz no
 mov edx,[esi+0x39]
 cmp edx,16
 jae no
 bts dword ptr [D+128],edx
 jc no
 cmp eax,[edi+0x130]
 jne peer
 inc dword ptr [D+132]
 jmp member_next
peer:
 cmp dword ptr [D+136],0
 jne no
 mov [D+136],eax
 movzx eax,byte ptr [esi+9]
 mov [D+116],eax
member_next:
 mov ebp,esi
 mov esi,[esi]
 dec ecx
 jnz member
 cmp esi,ebx
 jne no
 cmp [ebx+4],ebp
 jne no
 cmp dword ptr [D+132],1
 jne no
 cmp dword ptr [D+136],0
 je no
 jmp yes

publish:
 mov ecx,[D+12]
 movzx eax,byte ptr [ecx+0x104]
 mov [D+148],eax
 cmp eax,edx
 jne publish_now
 cmp edx,[D+64]
 jne publish_now
 inc dword ptr [D+68]
 cmp dword ptr [D+68],128
 jb publish_return
publish_now:
 mov [ecx+0x104],dl
 mov [D+64],edx
 mov dword ptr [D+68],0
 call 0x6347a0
publish_return:
 ret

callback_enter:
 pushfd
 pushad
 cmp ecx,[D+8]
 jne callback_enter_native
 cmp ecx,[0x8bc384]
 jne callback_enter_native
 cmp dword ptr [D],1
 jne callback_enter_native
 mov eax,[0x8bc564]
 cmp eax,[D+4]
 jne callback_enter_native
 mov dword ptr [D+44],1
 mov dword ptr [D+48],1
 inc dword ptr [D+88]
callback_enter_native:
 popad
 popfd
 mov eax,fs:0
 jmp 0x47a056

bind_window:
 pushfd
 pushad
 mov esi,ecx
 call bind
 popad
 popfd
 # Original method consumes a 16-byte vector argument. Tail-call preserves
 # its by-value ownership and original return-address/argument stack exactly.
 jmp 0x4a8120
bind_body:
 cmp dword ptr [D+44],1
 jne no
 mov eax,[D+4]
 cmp eax,[0x8bc564]
 jne no
 mov eax,esi
 mov edx,0x12c
 call {readable:#x}
 test eax,eax
 jz bind_fault
 cmp dword ptr [esi],0x80508c
 jne bind_fault
 mov eax,[D+8]
 cmp [esi+0x14],eax
 jne bind_fault
 cmp eax,[0x8bc384]
 jne bind_fault
 mov [D+52],esi
 inc dword ptr [D+84]
 jmp yes
bind_fault:
 mov dword ptr [D+60],6
 jmp no

post_trigger:
 pushfd
 pushad
 cmp dword ptr [D+44],1
 jne post_trigger_native
 mov eax,[D+8]
 cmp eax,[0x8bc384]
 jne post_trigger_native
 mov eax,[D+4]
 cmp eax,[0x8bc564]
 jne post_trigger_native
 add eax,0x30d
 cmp ecx,eax
 jne post_trigger_native
 inc dword ptr [D+96]
 popad
 popfd
 ret
post_trigger_native:
 popad
 popfd
 jmp 0x67a180

callback_leave:
 pushfd
 pushad
 call cleaned
 popad
 popfd
 # Native cleanup, string destruction and pause restoration already finished.
 # Remaining instructions only restore GP/SEH/stack then RET4; no frame, UI,
 # provider or protocol driver can run between this latch and callback return.
 mov ecx,[esp+0x38]
 pop edi
 pop esi
 pop ebp
 jmp 0x47a299
cleaned_body:
 cmp dword ptr [D+44],1
 jne no
 mov eax,[D+8]
 cmp eax,[0x8bc384]
 jne no
 mov eax,[D+4]
 cmp eax,[0x8bc564]
 jne no
 mov edx,0x800
 call {readable:#x}
 test eax,eax
 jz cleanup_fault
 mov eax,[D+4]
 mov edx,[D+140]
 cmp [eax+0x2db],edx
 jne cleanup_fault
 cmp dword ptr [0x8be430],0
 jne cleanup_fault
 mov dword ptr [D+44],0
 mov dword ptr [D+52],0
 mov dword ptr [D+56],1
 mov dword ptr [D],2
 inc dword ptr [D+92]
 jmp yes
cleanup_fault:
 mov dword ptr [D+60],7
 jmp no

skip_input:
 pushfd
 pushad
 cmp dword ptr [D+44],1
 jne skip_native
 mov eax,[D+4]
 cmp eax,[0x8bc564]
 jne skip_native
 mov eax,[D+8]
 cmp eax,[0x8bc384]
 jne skip_native
 mov eax,[D+52]
 test eax,eax
 jz skip_native
 add eax,0x10c
 cmp ecx,eax
 jne skip_native
 inc dword ptr [D+100]
 popad
 popfd
 ret
skip_native:
 popad
 popfd
 jmp 0x7284f0
yes:
 mov eax,1
 ret
no:
 xor eax,eax
 ret
'''
    if unanimous_skip:source=unanimous_source(source)
    for label in ('begin','after_action','driver','bind','cleaned')+(('apply_vote',)if unanimous_skip else()):
        source+=fx(label,label+'_body')
    machine,symbols=assemble(source,ADDRESS,'execute')
    if len(machine)>4096:raise ValueError('One bounded original-playback helper required')
    return machine,symbols


def unanimous_source(source):
    """Five distinct states preserve explicit consent after natural completion.

    Keep the native65/66 stage2 machine byte-identical in default mode. Every
    assembly replacement is anchored once; drift refuses the new variant.
    """
    def replace(old,new):
        nonlocal source
        if source.count(old)!=1:raise ValueError('Exact cinematic overlay anchor required')
        source=source.replace(old,new,1)
    replace(' cmp dword ptr [D+36],5',' cmp dword ptr [D+36],3')
    replace(' lea eax,[eax+eax*2+1]',' lea eax,[eax+eax*4-1]')
    replace(' mov dword ptr [D+68],0\n cmp dword ptr [D+36]',
        ''' mov dword ptr [D+68],0
 mov dword ptr [D+156],0
 mov dword ptr [D+164],0
 mov dword ptr [D+168],0
 mov dword ptr [D+172],0
 mov dword ptr [D+180],0
 cmp dword ptr [D+36]''')
    replace(' jz held_fault\n mov eax,[D+4]',
        ' jz held_fault\n call observe_votes\n mov eax,[D+4]')
    replace('''local_done:
 mov eax,[D+116]
 mov edx,[D+40]
 inc edx
 cmp eax,edx
 je both_done
 inc edx
 cmp eax,edx
 jne publish_held''','''local_done:
 mov eax,[D+116]
 mov edx,[D+40]
 add edx,2
 cmp eax,edx
 jb publish_held
 add edx,2
 cmp eax,edx
 ja publish_held''')
    replace('''release_ready:
 mov eax,[D+116]
 mov edx,[D+40]
 add edx,2''','''release_ready:
 mov eax,[D+116]
 mov edx,[D+40]
 add edx,4''')
    replace('''publish_held:
 mov edx,[D+40]
 add edx,[D]
 dec edx
 call publish''','''publish_held:
 mov edx,[D+40]
 cmp dword ptr [D],3
 je publish_ready_vote
 cmp dword ptr [D],2
 jne publish_playing_vote
 add edx,2
publish_playing_vote:
 cmp dword ptr [D+156],0
 je publish_vote_phase
 inc edx
 jmp publish_vote_phase
publish_ready_vote:
 add edx,4
publish_vote_phase:
 call publish''')
    replace(''' inc dword ptr [D+100]
 popad''',''' inc dword ptr [D+100]
 mov dword ptr [D+156],1
 cmp dword ptr [D+180],0
 jne vote_recorded
 mov eax,[D+72]
 mov [D+180],eax
vote_recorded:
 popad''')
    replace('''cleanup_fault:
 mov dword ptr [D+60],7''','''cleanup_fault:
 # Native callback is returning even on refused cleanup. Retire its private
 # binding so an allocated-again window cannot inherit it (review OBS-1).
 mov dword ptr [D+44],0
 mov dword ptr [D+52],0
 mov dword ptr [D+60],7''')
    source+='''
.global movie_update
# Additional private fields: localVote156, peerVote164, closeAuthorized168,
# closeApplied172, cumulativeNativeEndRequests176, firstVoteDriverCall180.
# Vote and DONE are separate. Natural completion is never another user's vote.
observe_votes:
 mov eax,[D+116]
 mov edx,[D+40]
 inc edx
 cmp eax,edx
 je peer_voted
 add edx,2
 cmp eax,edx
 jne votes_known
peer_voted:
 mov dword ptr [D+164],1
votes_known:
 cmp dword ptr [D],1
 jne votes_return
 cmp dword ptr [D+156],1
 jne votes_return
 cmp dword ptr [D+164],1
 jne votes_return
 cmp dword ptr [D+44],1
 jne votes_return
 mov dword ptr [D+168],1
votes_return:
 ret

movie_update:
 pushfd
 pushad
 mov esi,ecx
 call apply_vote
 popad
 popfd
 # Exact original complete prologue. The end request is applied only while
 # the native UI is actually updating this live receiver, never via cached ptr.
 push esi
 mov esi,ecx
 push edi
 mov al,[esi+0xfa]
 jmp 0x4a7f6a

apply_vote_body:
 cmp dword ptr [D],1
 jne no
 cmp dword ptr [D+60],0
 jne no
 cmp dword ptr [D+44],1
 jne no
 cmp dword ptr [D+168],1
 jne no
 cmp dword ptr [D+172],0
 jne no
 cmp dword ptr [D+156],1
 jne no
 cmp dword ptr [D+164],1
 jne no
 # Recheck current marker, World/Game/Client/local identity and the complete
 # two-member list at the store boundary (independent review R1). Preserve the
 # live receiver across the read-only validator; it performs bounded pointer
 # probes, no provider send, message pump, UI update or window destruction.
 push esi
 call lease_context
 pop esi
 test eax,eax
 jz no
 cmp esi,[D+52]
 jne no
 mov eax,[D+4]
 cmp eax,[0x8bc564]
 jne no
 mov eax,[D+8]
 cmp eax,[0x8bc384]
 jne no
 cmp dword ptr [esi],0x80508c
 jne no
 cmp [esi+0x14],eax
 jne no
 mov edx,[D+12]
 cmp [eax+0xfe],edx
 jne no
 mov eax,[0xd02000]
 cmp eax,[D+24]
 jne no
 # No provider send or UI dispatch here. Only the existing bounded readability
 # probe is used by the current membership validator before the single store.
 mov byte ptr [esi+0xfa],1
 mov dword ptr [D+172],1
 inc dword ptr [D+176]
 jmp yes
'''
    return source


def transform(raw,*,unanimous_skip=False):
    if pe.sha(raw)!=SOURCE_SHA:raise ValueError('Exact native64-qualified containment parent required')
    sections=pe.sections(raw);last=sections[-1];_,opt,table=pe.pe._headers(raw)
    if (last.name!='.rtfp' or last.flags!=0x60000020 or last.size!=last.raw_size
            or last.address+last.size!=ADDRESS or last.raw+last.raw_size!=len(raw)
            or struct.unpack_from('<I',raw,opt+56)[0]!=ADDRESS-pe.BASE):
        raise ValueError('Exact existing RX extent required')
    sites=dict(SITES)
    if unanimous_skip:
        sites[0x4a7f60]=('movie_update',10,'568bf1578a86fa000000','jump')
        if struct.unpack_from('<I',raw,0x80508c+0xc0-pe.BASE)[0]!=0x4a7f60:
            raise ValueError('Original live MovieWindow update vtable required')
    for at,(_,size,original,_)in sites.items():
        if raw[at-pe.BASE:at-pe.BASE+size]!=bytes.fromhex(original):
            raise ValueError(f'Exact native/predecessor hook bytes required at {at:#x}')
    if raw[0x4a830a-pe.BASE:0x4a830d-pe.BASE]!=bytes.fromhex('c21000'):
        raise ValueError('Native playlist vector RET16 ABI required')
    state=next(s for s in sections if s.address==parent.parent.alt.DATA)
    if state.flags!=0xc0000040 or state.raw_size!=4096 or raw[state.raw:state.raw+4096]!=bytes(4096):
        raise ValueError('Existing initially zero private local data page required')
    machine,h=code(unanimous_skip);out=bytearray(raw);out+=machine+bytes(4096-len(machine))
    head=table+(len(sections)-1)*40
    for field in(8,16):struct.pack_into('<I',out,head+field,last.size+4096)
    struct.pack_into('<I',out,opt+4,struct.unpack_from('<I',raw,opt+4)[0]+4096)
    struct.pack_into('<I',out,opt+56,ADDRESS-pe.BASE+4096)
    hooks=[]
    for at,(label,size,original,kind)in sites.items():
        patch=(b'\xe8'if kind=='call'else b'\xe9')+struct.pack('<i',h[label]-at-5)+b'\x90'*(size-5)
        out[at-pe.BASE:at-pe.BASE+size]=patch
        hooks.append(dict(address=at,bytes=size,previous_bytes=original,router=h[label],label='cinematic_'+label))
    limits=('STAGE3 DIAGNOSTIC: original playback and explicit unanimous skip via live native window update. '
        'Three nonwrapping ready banks per process; exhaustion/ambiguous membership holds for native Quit. '
        'No reconnect, campaign/publication or release acceptance. Native tests pending.'if unanimous_skip else
        'STAGE2 DIAGNOSTIC: native playback under shared hold, local skip swallowed. '
        'Five nonwrapping ready banks per process; exhaustion/ambiguous membership holds for native Quit. '
        'No unanimous skip, reconnect, campaign/publication or release acceptance. Native tests pending.')
    return bytes(out),dict(parent_sha256=pe.sha(raw),executable_sha256=pe.sha(out),helper=ADDRESS,data=DATA,limits=limits),hooks
