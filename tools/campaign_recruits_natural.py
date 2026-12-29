"""Retire naturally opened Recruits through the existing shared speech close.

No assignment, reserve deserialization, transport or World pause write. The
original speech window must be witnessed before its native Recruits transition;
only a constructed current Recruits window can attest that speech has retired.
Native Recruits destruction requests the existing initiator close handshake.
Its native pause/level/hover postconditions still gate shared release.
"""
from functools import lru_cache
import struct

from tools import campaign_recruits_view as view
from tools import campaign_runtime_freeport as runtime
from tools import campaign_unified_sources as pe
from tools.campaign_freeport_debrief_patch import assemble

SOURCE_SHA='7937ab3824000b5942c66b49e941848c9871abedd724f2caaf3902017b6ada27'
# The accepted image has no spare section headers. Extend its existing RX tail
# and use 88 verified-unused bytes beyond the view's bounded 216-byte state.
ADDRESS,DATA,STORY=0x15e2000,view.DATA+1024,0xa45000
REQUEST,CONSTRUCT,DESTROY,TICK=0x4d0110,0x4d680e,0x4d68dd,view.TICK


@lru_cache(maxsize=4)
def code(old_request,old_construct,old_destroy,old_tick,view_scope,readable):
    source=f'''.intel_syntax noprefix
.section .text,"ax"
.global request,constructed,destroy,tick,active
.equ M,{DATA:#x}
.equ D,{STORY:#x}
.equ V,{view.DATA:#x}
.equ S,0xa1fd80

request:
 pushfd
 pushad
 mov eax,ecx
 call capture
 test eax,eax
 jz request_refused
 cmp eax,2
 je request_original
 popad
 popfd
 push dword ptr [esp+4]
 call {old_request:#x}
 # Publish retirement before returning to provider/input polling, even when
 # Game mode/window fields were published after the constructor callback.
 pushfd
 pushad
 call retire_speech
 popad
 popfd
 ret 4
request_original:
 popad
 popfd
 jmp {old_request:#x}
request_refused:
 popad
 popfd
 ret 4

constructed:
 push dword ptr [esp+4]
 call {old_construct:#x}
 pushfd
 pushad
 call register_window
 popad
 popfd
 ret 4

destroy:
 pushfd
 pushad
 mov eax,edi
 call finish_window
 popad
 popfd
 jmp {old_destroy:#x}

tick:
 pushfd
 pushad
 cmp dword ptr [M],2
 jne tick_original
 call retire_speech
tick_original:
 popad
 popfd
 jmp {old_tick:#x}

# All below run inside the existing GP/flags/FX protection wrapper.
base:
 call {view_scope:#x}
 test eax,eax
 jz no
 cmp dword ptr [D],2
 jne no
 cmp dword ptr [D+88],1
 jne no
 mov ebp,[0x8bc564]
 cmp ebp,[D+4]
 jne no
 mov eax,[0x8bc384]
 cmp eax,[D+8]
 jne no
 mov edx,0x160
 call {readable:#x}
 test eax,eax
 jz no
 mov ebx,[D+8]
 mov eax,[D+160]
 cmp eax,[ebx+0xfe]
 jne no
 cmp eax,[S+20]
 jne no
 mov edx,0x24c
 call {readable:#x}
 test eax,eax
 jz no
 mov esi,[D+160]
 cmp dword ptr [esi],0x824ec0
 jne no
 mov eax,[esi+0x130]
 cmp eax,[D+164]
 jne no
 test eax,eax
 jz no
 cmp dword ptr [D+168],0
 je no
 cmp eax,[D+168]
 je no
 # Bound current original recruiter identity, including registry generation.
 mov esi,[ebp+0x743]
 mov ecx,[ebp+0x747]
 sub ecx,esi
 jbe no
 cmp ecx,8192*8
 ja no
 test ecx,7
 jnz no
 mov eax,esi
 mov edx,ecx
 call {readable:#x}
 test eax,eax
 jz no
 mov ebx,[D+16]
 mov eax,ebx
 shr eax,16
 test eax,eax
 jz no
 cmp eax,8192
 jae no
 lea edi,[esi+eax*8]
 lea eax,[edi+8]
 cmp eax,[ebp+0x747]
 ja no
 cmp word ptr [edi+6],bx
 jne no
 mov eax,[edi]
 mov edx,0x1100
 call {readable:#x}
 test eax,eax
 jz no
 mov esi,[edi]
 cmp dword ptr [esi],0x80c1d0
 jne no
 cmp [esi+0x146],ebx
 jne no
 cmp dword ptr [esi+0x281],0
 jle no
 cmp byte ptr [esi+0x1054],0
 je no
 cmp dword ptr [esi+0x163],1
 je no
 cmp dword ptr [esi+0x163],38
 jae no
 mov eax,1
 ret

bound:
 call base
 test eax,eax
 jz no
 mov eax,[D+4]
 cmp eax,[M+4]
 jne no
 mov eax,[D+8]
 cmp eax,[M+8]
 jne no
 mov eax,[D+36]
 cmp eax,[M+12]
 jne no
 mov eax,[D+16]
 cmp eax,[M+16]
 jne no
 mov eax,[D+256]
 cmp eax,[M+24]
 jne no
 mov eax,[D+260]
 cmp eax,[M+28]
 jne no
 mov eax,[D+20]
 cmp eax,[M+56]
 jne no
 mov eax,[D+160]
 cmp eax,[M+60]
 jne no
 mov eax,[D+164]
 cmp eax,[M+64]
 jne no
 mov eax,[D+168]
 cmp eax,[M+68]
 jne no
 mov eax,[D+12]
 cmp eax,[M+80]
 jne no
 mov eax,[D+172]
 cmp eax,[M+84]
 jne no
 mov eax,[M+4]
 mov eax,[eax+0x2eb]
 cmp eax,[M+20]
 jne no
 mov eax,1
 ret

# EAX=the original native WSpeech receiver. Outside this co-op Bunker, forward.
capture_body:
 cmp dword ptr [0x948000],1
 jne outside
 cmp dword ptr [0xd02000],1
 jne outside
 push eax
 call base
 pop edi
 test eax,eax
 jz refused
 cmp dword ptr [D+176],19
 jne refused
 cmp dword ptr [D+196],19
 jne refused
 cmp dword ptr [D+180],0
 jne refused
 cmp dword ptr [D+184],0
 jne refused
 cmp dword ptr [V],0
 jne refused
 cmp dword ptr [M],0
 je capture_allowed
 cmp dword ptr [M],1
 je capture_allowed
 cmp dword ptr [M],4
 jne refused
 mov eax,[D+256]
 cmp eax,[M+24]
 jne capture_allowed
 mov eax,[D+260]
 cmp eax,[M+28]
 je refused
capture_allowed:
 cmp edi,[D+36]
 jne refused
 mov eax,edi
 mov edx,0x108
 call {readable:#x}
 test eax,eax
 jz refused
 cmp dword ptr [edi],0x807d2c
 jne refused
 mov ebx,[D+8]
 cmp dword ptr [ebx+0x156],12
 jne refused
 cmp [ebx+0x136],edi
 jne refused
 mov eax,[edi+0x100]
 cmp eax,[D+12]
 jne refused
 mov eax,[edi+0x104]
 cmp eax,[D+16]
 jne refused
 mov [M+12],edi
'''
    for target,origin in ((4,4),(8,8),(16,16),(24,256),(28,260),(48,28),
                          (52,24),(56,20),(60,160),(64,164),(68,168),(80,12),(84,172)):
        source+=f' mov eax,[D+{origin}]\n mov [M+{target}],eax\n'
    source+=f'''
 mov eax,[D+4]
 mov eax,[eax+0x2eb]
 mov [M+20],eax
 mov dword ptr [M+32],0
 mov dword ptr [M],1
 inc dword ptr [M+76]
 mov eax,1
 ret
outside:
 mov eax,2
 ret
refused:
 inc dword ptr [M+36]
no:
 xor eax,eax
 ret

register_window_body:
 cmp dword ptr [M],1
 jne no
 push ebp
 call bound
 pop edi
 test eax,eax
 jz no
 cmp dword ptr [D+176],19
 jne no
 cmp dword ptr [D+180],0
 jne no
 cmp dword ptr [D+184],0
 jne no
 cmp dword ptr [V],2
 jne no
 mov eax,[M+4]
 cmp eax,[V+4]
 jne no
 cmp edi,[V+8]
 jne no
 mov eax,edi
 mov edx,0x153
 call {readable:#x}
 test eax,eax
 jz no
 cmp dword ptr [edi],0x808bc0
 jne no
 mov [M+32],edi
 mov dword ptr [M],2
 inc dword ptr [M+72]
 # The real new constructor plus the removed native speech pointer already
 # witnesses retirement. Current mode/window publication can still follow.
 mov ebx,[M+8]
 cmp dword ptr [ebx+0x136],0
 jne no
 jmp retirement_witnessed

# Native Game mode/window publication may complete after the constructor call.
retire_speech_body:
 cmp dword ptr [M],2
 jne no
 call bound
 test eax,eax
 jz no
 cmp dword ptr [D+176],19
 jne no
 cmp dword ptr [D+180],0
 jne no
 cmp dword ptr [D+184],0
 jne no
 cmp dword ptr [V],2
 jne no
 mov eax,[M+4]
 cmp eax,[V+4]
 jne no
 mov edi,[M+32]
 cmp edi,[V+8]
 jne no
 mov ebx,[M+8]
 cmp dword ptr [ebx+0x136],0
 jne no
 cmp dword ptr [ebx+0x156],8
 jne no
 cmp [ebx+0x122],edi
 jne no
 mov eax,edi
 mov edx,0x153
 call {readable:#x}
 test eax,eax
 jz no
 cmp dword ptr [edi],0x808bc0
 jne no
retirement_witnessed:
 # This attests original WSpeech destruction, not Recruits completion. Never
 # call the retained D+36 pointer after its native mode transition retired it.
 mov dword ptr [D+184],1
 mov dword ptr [M],3
 inc dword ptr [M+40]
 mov eax,1
 ret

# EAX=EDI at the exact native Recruits destructor tail, before prior V cleanup.
finish_window_body:
 cmp dword ptr [M],2
 je finish_candidate
 cmp dword ptr [M],3
 jne no
finish_candidate:
 push eax
 call bound
 pop edi
 test eax,eax
 jz no
 cmp edi,[M+32]
 jne no
 cmp dword ptr [V],2
 jne no
 cmp edi,[V+8]
 jne no
 mov ebx,[M+8]
 cmp dword ptr [ebx+0x136],0
 jne no
 cmp dword ptr [M],3
 je finish_retired
 # Fast native close before the first World tick still has the constructor
 # and destructor witnesses; a base destructor may already change the vtable.
 cmp dword ptr [D+184],0
 jne no
 mov dword ptr [D+184],1
 inc dword ptr [M+40]
finish_retired:
 cmp dword ptr [D+184],1
 jne no
 mov dword ptr [M],4
 inc dword ptr [M+44]
 cmp dword ptr [D+172],1
 jne finished
 cmp dword ptr [D+176],19
 jne finished
 cmp dword ptr [D+180],0
 jne finished
 mov dword ptr [D+180],1
finished:
 mov eax,1
 ret

# Future assignment must additionally use its authenticated protocol scope and
# backend. This predicate alone is neither membership nor transaction authority.
active_body:
 cmp dword ptr [M],3
 jne no
 call bound
 test eax,eax
 jz no
 cmp dword ptr [D+176],19
 jne no
 cmp dword ptr [D+196],19
 jne no
 cmp dword ptr [D+180],0
 jne no
 cmp dword ptr [D+184],1
 jne no
 cmp dword ptr [V],2
 jne no
 mov edi,[M+32]
 cmp edi,[V+8]
 jne no
 mov ebx,[M+8]
 cmp dword ptr [ebx+0x156],8
 jne no
 cmp [ebx+0x122],edi
 jne no
 cmp dword ptr [ebx+0x136],0
 jne no
 mov eax,1
 ret
'''
    for label in ('capture','register_window','retire_speech','finish_window','active'):
        source+=runtime.fx_wrapper(label,label+'_body')
    machine,labels=assemble(source,ADDRESS,'request')
    if len(machine)>4096:raise ValueError('Bounded natural Recruits lifecycle helper required')
    return machine,labels


def transform(raw):
    if pe.sha(raw)!=SOURCE_SHA:raise ValueError('Exact current survivor-view parent required')
    section=next(s for s in pe.sections(raw)if s.address==view.ADDRESS)
    probe=view.code(0x180000,survivor_view=True)[1]
    at=section.raw+probe['tick_original']-view.ADDRESS
    if raw[at:at+2]!=b'\x9d\xe9':raise ValueError('Exact inherited view tick chain required')
    old_tick=probe['tick_original']+6+struct.unpack_from('<i',raw,at+2)[0]
    helper,h=view.code(old_tick,survivor_view=True)
    if raw[section.raw:section.raw+4096]!=helper+bytes(4096-len(helper)):
        raise ValueError('Exact survivor view and layout required')
    targets={}
    for label,address,size,opcode in (('request',REQUEST,10,0xe9),
        ('constructed',CONSTRUCT,5,0xe8),('destroy',DESTROY,6,0xe9),('tick',TICK,6,0xe9)):
        i=address-pe.BASE
        if raw[i]!=opcode or raw[i+5:i+size]!=b'\x90'*(size-5):
            raise ValueError('Exact complete natural Recruits predecessor required: '+label)
        targets[label]=address+5+struct.unpack_from('<i',raw,i+1)[0]
    if (targets['request']!=h['request'] or targets['destroy']!=h['destroy_done']
            or targets['constructed']!=0x4d5d60):
        raise ValueError('Exact inherited native Recruits callbacks required')
    machine,labels=code(targets['request'],targets['constructed'],targets['destroy'],
        targets['tick'],h['scope'],view.cache.code()[1]['readable'])
    _,opt,table=pe.pe._headers(raw);sections=pe.sections(raw);last=sections[-1]
    state=next(s for s in sections if s.address==view.DATA)
    if (last.name!='.rtfp' or last.flags!=0x60000020 or last.size!=last.raw_size
            or last.address+last.size!=ADDRESS or last.raw+last.raw_size!=len(raw)
            or struct.unpack_from('<I',raw,opt+56)[0]!=ADDRESS-pe.BASE
            or state.flags!=0xc0000040 or state.raw_size!=4096
            or raw[state.raw+1024:state.raw+1024+88]!=bytes(88)):
        raise ValueError('Exact RX tail and isolated zeroed view-state reserve required')
    out=bytearray(raw)
    out+=machine+bytes(4096-len(machine))
    header=table+(len(sections)-1)*40
    for field in (8,16):struct.pack_into('<I',out,header+field,last.size+4096)
    struct.pack_into('<I',out,opt+4,struct.unpack_from('<I',raw,opt+4)[0]+4096)
    struct.pack_into('<I',out,opt+56,ADDRESS-pe.BASE+4096)
    hooks=[]
    for label,address,size,opcode in (('request',REQUEST,10,0xe9),
        ('constructed',CONSTRUCT,5,0xe8),('destroy',DESTROY,6,0xe9),('tick',TICK,6,0xe9)):
        i=address-pe.BASE;out[i:i+size]=bytes((opcode,))+struct.pack('<i',labels[label]-address-5)+b'\x90'*(size-5)
        hooks.append(dict(address=address,bytes=size,previous_bytes=raw[i:i+size].hex(),
            previous_router=targets[label],router=labels[label],label='natural_recruits_'+label))
    return bytes(out),dict(parent_sha256=pe.sha(raw),executable_sha256=pe.sha(out),
        helper=ADDRESS,data=DATA,hooks=hooks,active=labels['active'],
        limits='Natural read-only lifecycle candidate. Existing shared close retains its native '
               'pause/level/hover and peer gates. No assignment, recruitment, new transport, '
               'checkpoint authority or native acceptance.'),hooks
