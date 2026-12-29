"""Finite saved-M2 Charon shared close experiment on native ready traffic.

One conversation per process, two bound native participant IDs. The original
speech event/window is never replayed. Only its initiator requests Done; each
endpoint calls the whole native Done once, waits for native cleanup, and holds
its private simulation pause until the reciprocal closed/release receipts.
This remains a private diagnostic, not general dialogue/barter/cinematic support.
"""
from functools import lru_cache
import struct

from tools import campaign_presentation_probe as previous

ADDRESS,DATA=previous.ADDRESS,previous.DATA


def assembly(spec,*,mission1=False,binding_override=None):
    b=previous.binding(spec,mission1) if binding_override is None else binding_override
    npc_slot,npc_gen,npc_owner=b['npc'];npc=(npc_slot<<16)|npc_gen
    source=previous.assembly(spec,True,mission1=mission1,binding_override=binding_override)
    marker=' mov dword ptr [D],1\n'
    if source.count(marker)!=1:raise ValueError('Exact one-shot admission required')
    source=source.replace(marker,''' mov eax,[esp+48]
 call capture_close_context
 test eax,eax
 jz original
 mov dword ptr [D],1
''',1)
    source=source[:source.index('\n.global tick,provider_poll,done_gate\n')]
    source=source.replace(' mov [D+40],eax\n', ' mov [D+40],eax\n mov eax,[D+36]\n mov eax,[eax+0x108]\n mov [D+84],eax\n',1)
    h=b['helpers'];q=b['q']
    owner_checks='\n'.join(f''' cmp eax,{ident:#x}
 jne owner_next_{i}
 mov edx,{owner}
 jmp owner_found
owner_next_{i}:''' for i,(ident,owner) in enumerate(b['actors']))
    source+=f'''
.global tick,provider_poll,done_gate
# D+160..236 are private protocol observations/latches, never packet memory.
capture_close_context:
 pushad
 mov [D+240],eax
 mov ecx,[0x8bc384]
 mov ecx,[ecx+0xfe]
 cmp ecx,[{b['client_slot']:#x}]
 jne capture_bad
 cmp byte ptr [ecx+0x104],1
 jne capture_bad
 mov eax,[ecx+0x130]
 mov [D+164],eax
 mov [D+160],ecx
 mov eax,[{q+48:#x}]
 mov [D+168],eax
 mov eax,[D+240]
{owner_checks}
 jmp capture_bad
owner_found:
 mov ebp,[0x8bc564]
 mov ebx,[ebp+0x733]
 imul eax,edx,349
 add eax,ebx
 mov eax,[eax+0x31]
 cmp eax,[D+164]
 je local_initiator
 cmp eax,[D+168]
 jne capture_bad
 mov dword ptr [D+172],0
 jmp local_player_owner
local_initiator:
 mov dword ptr [D+172],1
local_player_owner:
 mov eax,[D+164]
 cmp [ebx+349+0x31],eax
 je local_host
 cmp [ebx+38*349+0x31],eax
 jne capture_bad
 mov dword ptr [D+232],38
 jmp local_owner
local_host:
 mov dword ptr [D+232],1
local_owner:
 mov dword ptr [D+176],19
 mov dword ptr [esp+28],1
 popad
 ret
capture_bad:
 mov dword ptr [esp+28],0
 popad
 ret

# These helpers validate original3, the selected finite mission, Client, two circular-list
# records, native IDs and distinct slots. Their separate scratch is not a phase.
close_context:
 call {h['context']:#x}
 test eax,eax
 jz close_invalid
 call {h['members']:#x}
 test eax,eax
 jz close_invalid
 mov eax,[{q+36:#x}]
 cmp eax,[D+4]
 jne close_invalid
 mov eax,[{q+40:#x}]
 cmp eax,[D+8]
 jne close_invalid
 mov edi,[{q+44:#x}]
 cmp edi,[D+160]
 jne close_invalid
 mov eax,[edi+0x130]
 cmp eax,[D+164]
 jne close_invalid
 mov eax,[{q+48:#x}]
 cmp eax,[D+168]
 jne close_invalid
 mov esi,[edi+0x142]
 mov esi,[esi]
 mov eax,[esi+0x35]
 cmp eax,[D+168]
 je peer_record
 mov esi,[esi]
 cmp [esi+0x35],eax
 je close_invalid
 mov eax,[esi+0x35]
 cmp eax,[D+168]
 jne close_invalid
peer_record:
 movzx eax,byte ptr [esi+9]
 mov [D+196],eax
 cmp eax,31
 ja close_invalid
 bts dword ptr [D+236],eax
 inc dword ptr [D+224]
 mov eax,1
 ret
close_invalid:
 xor eax,eax
 ret

# No window access after native Done consumes it. Cleanup is observed through
# surviving GameMain/World/NPC state, not a freed/deferred window pointer.
window_check:
 mov eax,[D+8]
 mov edx,0x140
 call {h['readable']:#x}
 test eax,eax
 jz close_invalid
 mov eax,[D+8]
 mov eax,[eax+0x136]
 cmp dword ptr [D+184],0
 jne consumed_window
 cmp eax,[D+36]
 jne close_invalid
 mov edx,0x14c
 call {h['readable']:#x}
 test eax,eax
 jz close_invalid
 mov eax,[D+36]
 cmp dword ptr [eax],0x807d2c
 jne close_invalid
 mov ecx,[eax+0x100]
 cmp ecx,[D+12]
 jne close_invalid
 mov ecx,[eax+0x104]
 cmp ecx,[D+16]
 jne close_invalid
 mov eax,1
 ret
consumed_window:
 test eax,eax
 jnz close_invalid
 mov eax,1
 ret

native_close:
 cmp dword ptr [D+184],0
 jne cleanup_check
 inc dword ptr [D+184]
 mov dword ptr [D+188],1
 mov ecx,[D+36]
 push 0
 call 0x4cffd0
 mov dword ptr [D+188],0
 mov dword ptr [D+208],1
cleanup_check:
 mov ebp,[D+4]
 mov eax,[D+8]
 cmp dword ptr [eax+0x136],0
 jne cleanup_wait
 mov eax,[ebp+0x2db]
 cmp eax,[D+28]
 jne cleanup_wait
 movzx eax,byte ptr [ebp+0x2da]
 cmp eax,[D+24]
 jne cleanup_wait
 mov ebx,[ebp+0x743]
 cmp word ptr [ebx+{npc_slot}*8+6],{npc_gen}
 jne cleanup_wait
 mov eax,[ebx+{npc_slot}*8]
 mov edx,0x285
 call {h['readable']:#x}
 test eax,eax
 jz cleanup_wait
 mov eax,[ebx+{npc_slot}*8]
 cmp dword ptr [eax],0x80c1d0
 jne cleanup_wait
 cmp dword ptr [eax+0x146],{npc:#x}
 jne cleanup_wait
 movzx eax,byte ptr [eax+0xb2]
 xor eax,[D+68]
 test eax,0x40
 jnz cleanup_wait
 mov dword ptr [D+208],2
 mov eax,1
 ret
cleanup_wait:
 xor eax,eax
 ret

# Finite one-shot phases:19 open,20 initiator request,21 observer closed,
#22 initiator closed,23 observer saw both closed,24 initiator release,
#25 observer release receipt,26 initiator complete,27 observer complete.
# A terminal tombstone answers late26 with27, then returns to native1. No phase
# can cause another close. Delivery is evidenced by a distinct peer record.
advance_close:
 mov eax,[D+176]
 cmp dword ptr [D+172],1
 jne observer_phases
 cmp eax,19
 je initiator_open
 cmp eax,20
 je initiator_close
 cmp eax,22
 je initiator_both_closed
 cmp eax,24
 je initiator_release
 cmp eax,26
 je initiator_complete
 ret
initiator_open:
 cmp dword ptr [D+180],1
 jne advance_return
 cmp dword ptr [D+196],19
 jne advance_return
 mov dword ptr [D+176],20
 ret
initiator_close:
 cmp dword ptr [D+196],21
 jne advance_return
 call native_close
 test eax,eax
 jz advance_return
 mov dword ptr [D+176],22
 ret
initiator_both_closed:
 cmp dword ptr [D+196],23
 jne advance_return
 mov dword ptr [D+176],24
 ret
initiator_release:
 cmp dword ptr [D+196],25
 jne advance_return
 mov dword ptr [D+176],26
 mov dword ptr [D+88],0
 mov dword ptr [D+212],1
 ret
initiator_complete:
 cmp dword ptr [D+196],27
 jne advance_return
 mov dword ptr [D+176],1
 ret
observer_phases:
 cmp eax,19
 je observer_close
 cmp eax,21
 je observer_both_closed
 cmp eax,23
 je observer_release
 cmp eax,25
 je observer_complete
 cmp eax,27
 je observer_restore
 cmp eax,1
 jne advance_return
 cmp dword ptr [D+196],26
 jne advance_return
 mov dword ptr [D+176],27
 ret
observer_close:
 cmp dword ptr [D+196],20
 jne advance_return
 call native_close
 test eax,eax
 jz advance_return
 mov dword ptr [D+176],21
 ret
observer_both_closed:
 cmp dword ptr [D+196],22
 jne advance_return
 mov dword ptr [D+176],23
 ret
observer_release:
 cmp dword ptr [D+196],24
 jne advance_return
 mov dword ptr [D+176],25
 mov dword ptr [D+88],0
 ret
observer_complete:
 cmp dword ptr [D+196],26
 jne advance_return
 mov dword ptr [D+176],27
 mov dword ptr [D+212],1
 ret
observer_restore:
 cmp dword ptr [D+196],1
 jne advance_return
 mov dword ptr [D+176],1
advance_return:
 ret

publish_phase:
 mov ecx,[D+160]
 movzx eax,byte ptr [ecx+0x104]
 mov [D+220],eax
 mov edx,[D+176]
 cmp eax,edx
 jne publish_now
 cmp edx,[D+200]
 jne publish_now
 inc dword ptr [D+204]
 cmp dword ptr [D+204],128
 jb publish_return
publish_now:
 mov [ecx+0x104],dl
 mov [D+200],edx
 bts dword ptr [D+228],edx
 mov dword ptr [D+204],0
 inc dword ptr [D+192]
 call 0x6347a0
publish_return:
 ret

tick:
 pushfd
 pushad
 cmp dword ptr [D],2
 jne tick_prior
 cmp dword ptr [D+176],0
 je tick_prior
 cmp esi,[D+4]
 jne tick_prior
 mov eax,[0x8bc564]
 cmp eax,[D+4]
 jne tick_prior
 mov eax,[0x8bc384]
 cmp eax,[D+8]
 jne pause_context_lost
 # The accepted M2 debrief owns native ready2/3. Once shared story cleanup
 # and terminal receipt are complete, stop writing ready1 before its barrier.
 cmp dword ptr [D+212],1
 jne story_context
 cmp dword ptr [D+88],0
 jne story_context
 cmp dword ptr [{q:#x}],1
 jne story_context
 mov eax,[{q+4:#x}]
 cmp eax,[D+4]
 jne story_context
 mov dword ptr [D+216],1
 mov dword ptr [D+176],0
 jmp tick_prior
story_context:
 call close_context
 test eax,eax
 jz pause_context_lost
 call window_check
 test eax,eax
 jz pause_context_lost
 call advance_close
 call publish_phase
 cmp dword ptr [D+88],1
 jne tick_prior
 jmp pause_return
pause_context_lost:
 mov dword ptr [D+104],1
 cmp dword ptr [D+88],1
 je pause_return
 # A later native debrief/ownership/map transition retires the terminal probe;
 # it cannot reacquire a pause or perform another local close.
 mov dword ptr [D+176],0
 jmp tick_prior
pause_return:
 inc dword ptr [D+92]
 mov esi,[D+4]
 mov eax,[esi+0x2eb]
 mov [D+112],eax
 popad
 popfd
 mov al,0
 jmp 0x4fc178
tick_prior:
 popad
 popfd
 jmp {b['tick']:#x}

provider_poll:
 pushfd
 pushad
 cmp dword ptr [D],2
 jne provider_original
 cmp dword ptr [D+176],0
 je provider_original
 mov eax,[0x8bc564]
 cmp eax,[D+4]
 jne provider_original
 cmp ecx,[D+160]
 jne provider_original
 inc dword ptr [D+96]
provider_original:
 popad
 popfd
 jmp 0x728870

done_gate:
 pushfd
 pushad
 cmp dword ptr [D],2
 jne done_original
 cmp ecx,[D+36]
 jne done_original
 mov eax,[0x8bc564]
 cmp eax,[D+4]
 jne done_original
 mov eax,[0x8bc384]
 cmp eax,[D+8]
 jne done_original
 cmp dword ptr [D+188],1
 je done_original
 cmp dword ptr [D+184],0
 jne blocked_done
 cmp dword ptr [D+88],1
 jne done_original
 cmp [eax+0x136],ecx
 jne blocked_done
 cmp dword ptr [D+172],1
 jne blocked_done
 cmp dword ptr [D+176],19
 jne blocked_done
 mov dword ptr [D+180],1
 jmp done_return
blocked_done:
 inc dword ptr [D+100]
done_return:
 popad
 popfd
 xor eax,eax
 ret 4
done_original:
 popad
 popfd
 push esi
 mov esi,ecx
 mov ecx,[0x8bc384]
 jmp 0x4cffd9
'''
    if mission1:source+=previous.mission1_tail()
    return source


@lru_cache(maxsize=4)
def code(spec,*,mission1=False):return previous.previous.previous.assemble(assembly(spec,mission1=mission1),ADDRESS,'gate')


def transform(raw,*,profile,stack_observer=False):
    out=bytearray(previous.transform(raw,profile=profile,stack_observer=stack_observer,shared_pause=True))
    machine,symbols=code(profile);_,old=previous.code(profile,True)
    if len(machine)>4096:raise ValueError('One-shot shared-close RX page exceeded')
    for at,length,label in ((previous.GUARD,6,'gate'),(previous.RETURN,5,'returned'),
                            (0x4fbf76,6,'tick'),(0x638bb5,5,'provider_poll'),(0x4cffd0,9,'done_gate')):
        offset=at-0x400000;opcode=b'\xe8' if label=='provider_poll' else b'\xe9'
        expected=opcode+struct.pack('<i',old[label]-at-5)+b'\x90'*(length-5)
        if out[offset:offset+length]!=expected:raise ValueError('Exact preceding presentation hook required')
        out[offset:offset+length]=opcode+struct.pack('<i',symbols[label]-at-5)+b'\x90'*(length-5)
    out[previous.RAW_OFFSET:previous.DATA_RAW]=machine+bytes(4096-len(machine))
    _,_,table=previous.previous.previous.original._headers(out)
    struct.pack_into('<I',out,table+13*40+8,len(machine))
    return bytes(out)


def snapshot(mem,*,mission1=False):
    result=previous.snapshot(mem)
    raw=list(struct.unpack('<21I',mem.read(DATA+160,84)))
    result['close_raw']=raw
    result.update(close_client=raw[0],own_native_id=raw[1],peer_native_id=raw[2],
        local_is_initiator=raw[3],close_phase=raw[4],close_requested=raw[5],
        native_close_calls=raw[6],close_bypass=raw[7],control_publish_calls=raw[8],
        peer_phase=raw[9],last_published_phase=raw[10],cleanup_state=raw[12],
        completed_tombstone=raw[13],retired_for_debrief=raw[14],phase_history=raw[17],peer_phase_history=raw[19])
    game=result['game'];world=result['world']
    ui=mem.u32(game+0x102);player=mem.u32(ui+0xfe)
    begin=mem.u32(world+0x733)
    if player in (begin+349,begin+38*349):
        result['current_selected_full_id']=mem.u32(player+0x141)
    result['saved_selection_before_close']=result['probe_raw'][21]
    client=raw[0]
    if client:result['native_ready']=mem.read(client+0x104,1)[0]
    npc_id=previous.M1_NPC if mission1 else previous.NPC;slot=npc_id>>16;generation=npc_id&0xffff
    registry=mem.u32(world+0x743)
    if registry and mem.unpack('<H',registry+slot*8+6)==generation:
        npc=mem.u32(registry+slot*8)
        if npc and mem.u32(npc+0x146)==npc_id:
            result['npc_speech_flags']=mem.read(npc+0xb2,1)[0]
    return result
