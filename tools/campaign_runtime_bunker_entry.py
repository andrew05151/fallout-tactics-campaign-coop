"""Extend the accepted native capture/reconnect flow to post-M2 Bunker import.

Reuse the existing RW records, mailbox, private save, native UI and networking.
Published M2 consent gates capture; its later captured-file consent gates exit.
Only exact parent helper entry points become veneers into these reused emitters.
"""
from functools import lru_cache
import struct

from tools import campaign_entry_capture as capture
from tools import campaign_entry_load as entry
from tools import campaign_entry_reconnect as reconnect
from tools import campaign_runtime_intermission as intermission
from tools import campaign_unified_sources as pe

SOURCE_SHA='e4ea4c3a3b9d7e9257075118eb50e252cf08cfbcfc4fbf5c8f0395280d3da872'
ADDRESS=0x15ce000
RECONNECT_ADDRESS=ADDRESS+4096
SOURCE_CONTEXT=504
TARGET_CONTEXT=508


@lru_cache(maxsize=4)
def capture_code(old_tick):
    text=capture.code(old_tick)[2]
    replace=intermission.debrief.extraction.freeport.replace_once
    text=replace(text,'scope:\n cmp dword ptr [0x948000],1',f'''scope:
 mov dword ptr [C+84],0
 call bunker_lease
 test eax,eax
 jz original_scope
 mov dword ptr [C+84],1
 jmp mission_ok
original_scope:
 cmp dword ptr [0x948000],1''')
    text=replace(text,'mission_ok:\n mov esi,[0x8bc564]\n cmp dword ptr [esi+0x2eb],0\n jne no', ''' mov dword ptr [C+84],2
mission_ok:
 mov esi,[0x8bc564]
 cmp dword ptr [C+84],1
 je counter_ok
 cmp dword ptr [esi+0x2eb],0
 jne no
counter_ok:''')
    text=replace(text,'counter_ok:\n # Start Mission', '''counter_ok:
 cmp dword ptr [esi+0x2eb],0
 jl no
 # Start Mission''')
    text=replace(text,'fresh:\n mov [C+8],eax', '''fresh:
 call rearm_entry
 test eax,eax
 jz done
 mov eax,[L+8]
 mov [C+8],eax''')
    text=replace(text,' inc dword ptr [C+4]\n mov dword ptr [C+28],0',
                 ' mov dword ptr [C+28],0')
    text=replace(text,' mov ebx,offset parents\nparents_loop:',f''' # The same mailbox/reader first authorizes capture with size0 and the
 # protected M2 digest. After capture, size>0 authorizes only that saved file.
 cmp dword ptr [C+84],1
 jne capture_authorized
 call {entry.code()[1]['ready']:#x}
 test eax,eax
 jnz capture_authorized
 cmp dword ptr [{entry.DATA:#x}],13
 je consent_failed
 mov dword ptr [C],0
 ret
consent_failed:
 mov dword ptr [C+40],4
 jmp failed
capture_authorized:
 inc dword ptr [C+4]
 mov ebx,offset parents
parents_loop:''')
    text=replace(text,' cmp dword ptr [C+48],0\n jne capture_failed', ''' mov eax,[C+44]
 cmp eax,[C+48]
 jne capture_failed''')
    text=replace(text,' cmp dword ptr [eax+0x2eb],0\n jne refuse_pop', ''' push edx
 mov edx,[C+44]
 cmp [eax+0x2eb],edx
 pop edx
 jne refuse_pop''')
    d=intermission.debrief.DATA;j=reconnect.DATA
    parked=intermission.code(0,0)[1]['parked']
    text+=f'''
bunker_lease:
 cmp dword ptr [0x948000],1
 jne no
 cmp dword ptr [0xd02000],0
 jne no
 cmp dword ptr [L],3
 jne no
 # Native carried_party stores its World pointer at L+60, not a context.
 # Source mission2 is already bound by J+SOURCE_CONTEXT below.
 mov eax,[L+60]
 cmp eax,[B+4]
 jne no
 cmp dword ptr [L+8],0
 je no
 cmp dword ptr [L+16],0
 je no
 cmp dword ptr [{j:#x}],2
 jne no
 cmp dword ptr [{j+SOURCE_CONTEXT:#x}],2
 jne no
 cmp dword ptr [{j+TARGET_CONTEXT:#x}],1
 jne no
 cmp dword ptr [{d:#x}],1
 jne no
 cmp dword ptr [{d+28:#x}],1
 jne no
 cmp dword ptr [{d+32:#x}],2
 jne no
 cmp dword ptr [B],6
 jne no
 cmp dword ptr [B+16],1
 jne no
 cmp dword ptr [B+48],1
 jne no
 cmp byte ptr [B+52],1
 jne no
 cmp dword ptr [B+60],0
 jne no
 cmp dword ptr [B+76],5
 jne no
 mov eax,[B+8]
 test eax,eax
 jz no
 cmp eax,[{d+8:#x}]
 jne no
 mov eax,[B+4]
 cmp eax,[{d+4:#x}]
 jne no
 cmp eax,[R+12]
 jne no
 mov eax,[B+12]
 test eax,eax
 jz no
 cmp eax,[{j+8:#x}]
 jne no
 cmp eax,[R+16]
 je no
 mov eax,[B+4]
 cmp eax,[{j+140:#x}]
 jne no
 mov eax,[B+64]
 cmp eax,[{j+152:#x}]
 jne no
 mov eax,[0x8bc564]
 cmp eax,esi
 jne no
 call {parked:#x}
 ret

rearm_entry:
 cmp dword ptr [C+84],1
 jne rearm_ok
 cmp dword ptr [{entry.DATA:#x}],0
 jne rearm_previous
 cmp dword ptr [{reconnect.host.DATA:#x}],0
 jne no
 jmp rearm_ok
rearm_previous:
 cmp dword ptr [{entry.DATA:#x}],4
 jne no
 cmp dword ptr [{reconnect.host.DATA:#x}],2
 jne no
 cmp dword ptr [C],4
 jne no
 cmp dword ptr [C+36],0
 jne no
 cmp dword ptr [C+60],0
 jne no
 cmp dword ptr [{entry.DATA+36:#x}],0
 jne no
 cmp dword ptr [{entry.DATA+56:#x}],0
 jne no
 mov eax,[C+8]
 inc eax
 cmp eax,[L+8]
 jne no
 cmp eax,[{entry.DATA+28:#x}]
 jne no
 xor eax,eax
 mov edi,{entry.DATA:#x}
 mov ecx,80
 rep stosd
 mov edi,{reconnect.host.DATA:#x}
 mov ecx,32
 rep stosd
rearm_ok:
 mov eax,1
 ret
'''
    # Native29: the newer outer resume tick returns directly for a parked
    # Bunker, so its older capture predecessor is never reached. Poll capture
    # before that return, then retain the exact accepted outer tick. Ordinary
    # worlds still reach their existing capture/World predecessor once.
    parent=intermission.code(reconnect.code()[1]['returned'],capture.ADDRESS)[1]
    text+=f'''
parked_tick:
 pushfd
 pushad
 mov ebp,esp
 sub esp,544
 and esp,-16
 fxsave [esp]
 fninit
 fldcw [esp]
 cld
 mov [C+80],esi
 push ebp
 call {parent['parked']:#x}
 test eax,eax
 jz parked_capture_done
 # parked's path matcher borrows ESI for its String. Poll expects the World.
 mov esi,[0x8bc564]
 call poll
parked_capture_done:
 pop ebp
 fxrstor [esp]
 mov esp,ebp
 popad
 popfd
 jmp {parent['tick']:#x}
'''
    machine,symbols=intermission.debrief.extraction.assemble(text,ADDRESS,'tick')
    if len(machine)>4096:raise ValueError('Bounded reused capture RX page required')
    return machine,symbols,text


@lru_cache(maxsize=1)
def reconnect_code():
    text=reconnect.code()[2]
    replace=intermission.debrief.extraction.freeport.replace_once
    text=replace(text,' cmp dword ptr [0xd0a03c],1\n jne done',f''' mov eax,[0xd0a03c]
 cmp eax,1
 je source_context_ok
 cmp eax,2
 jne done
source_context_ok:
 mov [J+{SOURCE_CONTEXT}],eax
 mov edx,3
 sub edx,eax
 mov [J+{TARGET_CONTEXT}],edx''')
    text=replace(text,' cmp dword ptr [W+40],1\n jne canceled',f''' mov eax,[W+40]
 cmp eax,[J+{SOURCE_CONTEXT}]
 jne canceled''')
    # Both carrier phases must have the actual intended next context; a valid
    # package/nonce from another context cannot grant native Ready or Start.
    before=' cmp dword ptr [0xd0a03c],2\n jne canceled'
    if text.count(before)!=2:raise ValueError('Two exact delivered-context checks required')
    text=text.replace(before,f''' mov eax,[0xd0a03c]
 cmp eax,[J+{TARGET_CONTEXT}]
 jne canceled''')
    text=replace(text,'mission_entered:\n cmp dword ptr [0xd02000],2\n jne done',f'''mission_entered:
 mov eax,[0xd02000]
 cmp eax,[J+{TARGET_CONTEXT}]
 jne done''')
    text=replace(text,' mov dword ptr [J],11\n ret',f''' # Retain the successful new receipt as the next departure's source.
 # All three String slots own references; rebuild only the room token.
 cmp dword ptr [J+488],1
 jne done
 call retire_completed_entry
 test eax,eax
 jz done
 mov eax,[F+16]
 mov [J+8],eax
 mov eax,[eax+4]
 mov [J+12],eax
 mov esi,J+384
 mov edi,J+16
 mov ecx,26
 rep movsd
 mov eax,[J+{TARGET_CONTEXT}]
 mov [J+{SOURCE_CONTEXT}],eax
 mov edx,3
 sub edx,eax
 mov [J+{TARGET_CONTEXT}],edx
 # Discovery/Ready pointers are borrowed only inside their completed phase.
 xor eax,eax
 mov edi,J+132
 mov ecx,47
 rep stosd
 mov edi,J+488
 mov ecx,4
 rep stosd
 mov ecx,J+120
 call release_string
 mov esi,J+40
 mov edi,J+326
 mov ecx,16
next_room_hex:
 lodsb
 mov dl,al
 shr al,4
 and edx,15
 movzx eax,al
 mov al,[hex_digits+eax]
 stosb
 mov al,[hex_digits+edx]
 stosb
 loop next_room_hex
 mov byte ptr [edi],0
 push dword ptr [0x82ea44]
 push J+320
 mov ecx,J+120
 call 0x6c8bf0
 cmp dword ptr [J+120],0
 je latch_failed
 mov dword ptr [J],1
 ret''')
    text+=f'''
retire_completed_entry:
 cmp dword ptr [N+36],0
 jne no
 cmp dword ptr [N+56],0
 jne no
 cmp dword ptr [C+36],0
 jne no
 cmp dword ptr [C+60],0
 jne no
 cmp dword ptr [J+4],1
 jne retired_guest_entry
 cmp dword ptr [N],4
 jne no
 cmp dword ptr [H],2
 jne no
 cmp dword ptr [C],4
 jne no
 jmp retired_entry_shape
retired_guest_entry:
 cmp dword ptr [N],0
 jne no
 cmp dword ptr [H],0
 jne no
 cmp dword ptr [C],0
 jne no
retired_entry_shape:
 cmp dword ptr [J+{TARGET_CONTEXT}],1
 jne retired_headers_done
 # Only the completed M2 -> actual new paired Bunker retires these records.
 # R2 is still an active SP loop; neither its frame nor its lease may reset.
 cmp dword ptr [{intermission.DATA:#x}],0
 je retired_bunker_lease
 cmp dword ptr [{intermission.DATA:#x}],3
 jne no
retired_bunker_lease:
 cmp dword ptr [B],6
 jne no
 cmp dword ptr [{intermission.debrief.DATA+32:#x}],2
 jne no
 mov eax,[B+12]
 cmp eax,[F+16]
 je no
 cmp dword ptr [W+80],2
 je no
 xor eax,eax
 mov edi,B
 mov ecx,32
 rep stosd
 mov edi,{intermission.DATA:#x}
 mov ecx,256
 rep stosd
 mov edi,{intermission.prior.DATA:#x}
 mov ecx,51
 rep stosd
 # Preserve the separate held Provider callback frame at W+512.
 mov edi,W
 mov ecx,128
 rep stosd
retired_headers_done:
 xor eax,eax
 mov edi,N
 mov ecx,80
 rep stosd
 mov edi,H
 mov ecx,32
 rep stosd
 mov eax,1
 ret
'''
    machine,symbols=intermission.debrief.extraction.assemble(text,RECONNECT_ADDRESS,'pump')
    if len(machine)>8192:raise ValueError('Bounded reused reconnect RX pages required')
    return machine,symbols,text


def transform(raw):
    if pe.sha(raw)!=SOURCE_SHA:raise ValueError('Exact native28 host Bunker resume parent required')
    position=intermission.debrief.extraction.freeport.reuse._position
    old_capture=capture.code(0x15c210d)
    old_reconnect=reconnect.code()
    current_capture=capture_code(0x15c210d);current_reconnect=reconnect_code()
    out=bytearray(raw);hooks=[]
    for old,new,address,labels in (
            (old_capture,current_capture,capture.ADDRESS,('tick','scope','writer','world_writer')),
            (old_reconnect,current_reconnect,reconnect.ADDRESS,
             ('permit','pump','host_ctor','host_loop','loss_detach','loss_dialog','returned',
              'native_options','native_credits','native_exit'))):
        at=position(raw,address)
        if raw[at:at+len(old[0])]!=old[0]:raise ValueError('Exact accepted capture/reconnect helper required')
        for label in labels:
            native=old[1][label];at=position(raw,native)
            out[at:at+5]=b'\xe9'+struct.pack('<i',new[1][label]-native-5)
            hooks.append(dict(address=native,bytes=5,previous_bytes=raw[at:at+5].hex(),
                router=new[1][label],label='bunker_entry_'+label))
    parent=intermission.code(reconnect.code()[1]['returned'],capture.ADDRESS)[1]
    native=intermission.prior.WORLD_TICK;at=position(raw,native)
    before=b'\xe9'+struct.pack('<i',parent['tick']-native-5)+b'\x90'
    if raw[at:at+6]!=before:raise ValueError('Exact outer Bunker parking predecessor required')
    out[at:at+6]=b'\xe9'+struct.pack('<i',current_capture[1]['parked_tick']-native-5)+b'\x90'
    hooks.append(dict(address=native,bytes=6,previous_bytes=before.hex(),
        previous_router=parent['tick'],router=current_capture[1]['parked_tick'],
        label='bunker_entry_parked_tick'))
    _,opt,table=pe.pe._headers(raw);sections=pe.sections(raw);last=sections[-1]
    if (last.name!='.rtfp' or last.flags!=0x60000020 or last.size!=77824
            or last.raw_size!=last.size or last.address+last.size!=ADDRESS
            or last.raw+last.raw_size!=len(raw)
            or struct.unpack_from('<I',raw,opt+56)[0]!=ADDRESS-pe.BASE):
        raise ValueError('Exact final native28 RX allocation required')
    out+=current_capture[0]+bytes(4096-len(current_capture[0]))
    out+=current_reconnect[0]+bytes(8192-len(current_reconnect[0]))
    header=table+(len(sections)-1)*40
    for field in (8,16):struct.pack_into('<I',out,header+field,last.size+12288)
    struct.pack_into('<I',out,opt+4,struct.unpack_from('<I',raw,opt+4)[0]+12288)
    struct.pack_into('<I',out,opt+56,ADDRESS-pe.BASE+12288)
    return bytes(out),dict(parent_sha256=SOURCE_SHA,executable_sha256=pe.sha(out),
        capture=dict(address=ADDRESS,symbols=current_capture[1],bytes=len(current_capture[0])),
        reconnect=dict(address=RECONNECT_ADDRESS,symbols=current_reconnect[1],bytes=len(current_reconnect[0])),
        hooks=hooks,limits='Post-M2 paired Bunker candidate; exact source and native gates pending.'),(
            current_capture[2]+'\n'+current_reconnect[2])
