"""Extend the accepted saved-campaign admission flow to current-roster M3.

Reuse existing native Load/carry/cache, capture and reconnect emitters. Preserve
all earlier contexts and native sender/nonce/Ready gates. This candidate requires
independent source acceptance and real two-Wine proof before any runtime claim.
"""
from functools import lru_cache
import re
import struct

from tools import campaign_freeport_roster_image as mission
from tools import campaign_runtime_bunker_entry as previous
from tools import campaign_runtime_roster as roster
from tools import campaign_unified_sources as pe
from tools.campaign_freeport_debrief_patch import assemble,replace_once

SOURCE_SHA='d820b8853863354ed04cbbf66ecbc3ac63a8b08fb94651d11064a5b3835ec0f3'
ADDRESS=0x15d1000
PAGES=dict(load=ADDRESS,cache=ADDRESS+8192,stage=ADDRESS+12288,
           capture=ADDRESS+16384,reconnect=ADDRESS+20480)
ADMISSION=0xc1fd80
# The variable-roster cache includes a1024-byte registry bitmap. Give it a full
# zero-filled virtual page after the existing M3 story RW page, never the small
# historical fixed-three cache record near the end of c1f000.
DATA=0xc46000
OLD_CACHE=mission.roster.PAGES['cache']


def load_source():
    text=mission.load_source()
    text=replace_once(text,' cmp dword ptr [L+280],2\n jne poll_error',
        ' cmp dword ptr [L+280],2\n je context_ready\n cmp dword ptr [L+280],3\n jne poll_error')
    text=replace_once(text,' mov edi,offset bunker\n cmp dword ptr [L+280],2',
        ' mov edi,offset rockfalls\n cmp dword ptr [L+280],3\n je selected_base\n mov edi,offset bunker\n cmp dword ptr [L+280],2')
    text=replace_once(text,'carried_party:\n pushfd\n cmp dword ptr [0xd02000],2',
        'carried_party:\n pushfd\n cmp dword ptr [0xd02000],3\n jne not_rockfalls\n popfd\n jmp rf_carried_party\nnot_rockfalls:\n cmp dword ptr [0xd02000],2')
    body=text[text.index('\nfp_carried_party:'):text.index('\nfreeport:.asciz')]
    body=re.sub(r'\bfp_([A-Za-z_0-9]+)',r'rf_\1',body)
    body=re.sub(r'\bSF\b','SR',body)
    body=replace_once(body,' cmp dword ptr [0xd02000],2',' cmp dword ptr [0xd02000],3')
    # Both existing carrier map predicates call the old supported_lobby entry;
    # its veneer extends only that context set, preserving every other check.
    text=replace_once(text,' cmp eax,1\n setbe al',' cmp eax,2\n setbe al')
    return text+f'\n.equ SR,{ADMISSION:#x}\n.global rf_carried_party\n'+body+'''
rockfalls:.asciz "missions/alpha02-continuation/RockFalls-Base.mis"
'''


def cache_source():
    text=mission.cache_source(mission.CACHE)
    text=replace_once(text,' cmp dword ptr [0xd02000],2',' cmp dword ptr [0xd02000],3')
    text=replace_once(text,f'.equ S,{mission.ADMISSION:#x}',f'.equ S,{ADMISSION:#x}')
    text=replace_once(text,f'.equ D,{mission.DATA:#x}',f'.equ D,{DATA:#x}')
    before=('user/$$current$$/mission02.sav\0').encode('utf-16-le')
    after=('user/$$current$$/mission03.sav\0').encode('utf-16-le')
    return replace_once(text,'expected_map:\n .byte '+','.join(map(str,before)),
                        'expected_map:\n .byte '+','.join(map(str,after)))


def stage_source():
    """Read the already loaded shared CAM's bounded native variable vectors."""
    readable=roster.code()[1]['readable']
    strings=''
    for label,value in (('key1','CVAR_M01_COMPLETE'),('key2','CVAR_M02_COMPLETE'),
                        ('key3','CVAR_M03_COMPLETE'),('yes','TRUE'),('false','FALSE')):
        strings+=label+':.byte '+','.join(map(str,(value+'\0').encode('utf-16-le')))+'\n'
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global stage
stage:
 pushfd
 pushad
 sub esp,32
 mov dword ptr [esp+16],0
 mov dword ptr [esp+20],0
 mov ebx,[0x8bdd2c]
 mov eax,ebx
 mov edx,0x60
 call {readable:#x}
 test eax,eax
 jz stage_bad
 mov eax,[ebx+0x2b]
 cmp eax,0x10000
 jb stage_bad
 mov edx,[ebx+0x2f]
 cmp edx,[ebx+0x33]
 ja stage_bad
 sub edx,eax
 jc stage_bad
 cmp edx,12
 jb stage_bad
 cmp edx,4096
 ja stage_bad
 test edx,3
 jnz stage_bad
 mov [esp],eax
 mov [esp+8],edx
 call {readable:#x}
 test eax,eax
 jz stage_bad
 mov eax,[ebx+0x3b]
 cmp eax,0x10000
 jb stage_bad
 mov edx,[ebx+0x3f]
 cmp edx,[ebx+0x43]
 ja stage_bad
 sub edx,eax
 jc stage_bad
 cmp edx,[esp+8]
 jne stage_bad
 mov [esp+4],eax
 call {readable:#x}
 test eax,eax
 jz stage_bad
 shr dword ptr [esp+8],2
 mov dword ptr [esp+12],0
stage_loop:
 mov ebx,[esp+12]
 mov eax,[esp+4]
 mov eax,[eax+ebx*4]
 mov edx,offset key1
 mov ecx,17
 call string_equal
 mov edi,1
 test eax,eax
 jnz stage_key
 mov eax,[esp+4]
 mov eax,[eax+ebx*4]
 mov edx,offset key2
 call string_equal
 mov edi,2
 test eax,eax
 jnz stage_key
 mov eax,[esp+4]
 mov eax,[eax+ebx*4]
 mov edx,offset key3
 call string_equal
 mov edi,4
 test eax,eax
 jz stage_next
stage_key:
 test [esp+16],edi
 jnz stage_bad
 or [esp+16],edi
 mov eax,[esp]
 mov eax,[eax+ebx*4]
 mov edx,offset yes
 mov ecx,4
 call string_equal
 test eax,eax
 jnz stage_true
 mov eax,[esp]
 mov eax,[eax+ebx*4]
 mov edx,offset false
 mov ecx,5
 call string_equal
 test eax,eax
 jz stage_bad
 jmp stage_next
stage_true:
 or [esp+20],edi
stage_next:
 inc dword ptr [esp+12]
 mov eax,[esp+12]
 cmp eax,[esp+8]
 jb stage_loop
 cmp dword ptr [esp+16],7
 jne stage_bad
 mov eax,2
 cmp dword ptr [esp+20],1
 je stage_return
 inc eax
 cmp dword ptr [esp+20],3
 je stage_return
stage_bad:
 xor eax,eax
stage_return:
 mov [esp+60],eax
 add esp,32
 popad
 popfd
 ret
# Fixed expected strings bound every native pointer read, including its header.
string_equal:
 pushfd
 pushad
 mov esi,eax
 cmp esi,0x10004
 jb string_bad
 lea eax,[esi-4]
 lea edx,[ecx*2+6]
 call {readable:#x}
 test eax,eax
 jz string_bad
 cmp [esi-4],ecx
 jne string_bad
 mov edi,[esp+20]
 inc ecx
 cld
 repe cmpsw
 sete al
 movzx eax,al
 jmp string_return
string_bad:
 xor eax,eax
string_return:
 mov [esp+28],eax
 popad
 popfd
 ret
{strings}'''


def capture_source(old_tick=0x15c210d):
    text=previous.capture_code(old_tick)[2]
    before=''' cmp dword ptr [R+24],1
 je mission_ok
 cmp dword ptr [R+24],3
 jne no
 mov dword ptr [C+84],2
mission_ok:'''
    after=''' cmp dword ptr [R+24],1
 je freeport_entry
 cmp dword ptr [R+24],3
 je freeport_entry
 cmp dword ptr [R+24],2
 je rockfalls_entry
 cmp dword ptr [R+24],4
 jne no
rockfalls_entry:
 mov dword ptr [C+84],3
 jmp mission_ok
freeport_entry:
 mov dword ptr [C+84],2
mission_ok:'''
    return replace_once(text,before,after)


def reconnect_source(stage):
    text=previous.reconnect_code()[2]
    # Native37: original M3 import/capture/rehost outlasted the guest's 30s
    # discovery deadline. Use the existing delivery phase's bounded 120s budget;
    # retain exact room matching, cancellation and all admission authority checks.
    if text.count(' cmp eax,30000')!=2:
        raise ValueError('Two exact native discovery deadline checks required')
    text=text.replace(' cmp eax,30000',' cmp eax,120000')
    # Qualify destination before the old session can be lost. Both peers have
    # the same loaded CAM; never guess from a filename or a new lobby's packet.
    before=' mov eax,[W+8]\n mov [J+152],eax\n mov dword ptr [J],2'
    after=f''' mov eax,[W+8]
 mov [J+152],eax
 cmp dword ptr [J+{previous.SOURCE_CONTEXT}],1
 jne destination_pinned
 call {stage:#x}
 test eax,eax
 jz canceled
 mov [J+{previous.TARGET_CONTEXT}],eax
destination_pinned:
 mov dword ptr [J],2'''
    text=replace_once(text,before,after)
    # Goal5 ends at M3 completion; retain that successful receipt without
    # arming a fictitious Mission4 or disturbing the existing M2->Bunker rearm.
    text=replace_once(text,' call retire_completed_entry\n test eax,eax\n jz done',f''' call retire_completed_entry
 test eax,eax
 jz done
 cmp dword ptr [J+{previous.TARGET_CONTEXT}],3
 jne rearm_supported_entry
 mov dword ptr [J],11
 ret
rearm_supported_entry:''')
    return text


@lru_cache(maxsize=1)
def code():
    built={};texts=dict(load=load_source(),cache=cache_source(),stage=stage_source(),capture=capture_source())
    for name in ('load','cache','stage','capture'):
        entry=dict(load='load_game',cache='dispatch',stage='stage',capture='tick')[name]
        built[name]=assemble(texts[name],PAGES[name],entry)
    texts['reconnect']=reconnect_source(built['stage'][1]['stage'])
    built['reconnect']=assemble(texts['reconnect'],PAGES['reconnect'],'pump')
    for name,(machine,_)in built.items():
        if len(machine)>(8192 if name in('load','reconnect')else 4096):
            raise ValueError('Bounded current-roster M3 helper required: '+name)
    return built,texts


def transform(raw):
    if pe.sha(raw)!=SOURCE_SHA:raise ValueError('Exact native36 paired Bunker parent required')
    old_load=mission.code(OLD_CACHE)[:2]
    old_capture=previous.capture_code(0x15c210d);old_reconnect=previous.reconnect_code()
    built,texts=code();out=bytearray(raw);hooks=[];position=mission.intermission.seams.offset
    for name,before,address,labels in (
            ('load',old_load,mission.ADDRESS,('load_game','new_game','pump','button','carried_party','supported_lobby')),
            ('capture',old_capture,previous.ADDRESS,('tick','scope','writer','world_writer','parked_tick')),
            ('reconnect',old_reconnect,previous.RECONNECT_ADDRESS,
             ('permit','pump','host_ctor','host_loop','loss_detach','loss_dialog','returned',
              'native_options','native_credits','native_exit'))):
        at=position(raw,address,len(before[0]))
        if raw[at:at+len(before[0])]!=before[0]:raise ValueError('Exact accepted '+name+' helper required')
        for label in labels:
            old=before[1][label];at=position(raw,old,5);target=built[name][1][label]
            # Every predecessor entry is a whole-instruction span; decode it
            # using the existing native span helper before placing its veneer.
            span=mission.roster.linker._span(raw,old)
            out[at:at+span]=b'\xe9'+struct.pack('<i',target-old-5)+b'\x90'*(span-5)
            hooks.append(dict(address=old,bytes=span,previous_bytes=raw[at:at+span].hex(),
                              router=target,label='rockfalls_entry_'+label))
    native=mission.roster.cache.HOOK;at=position(raw,native,5)
    before=b'\xe8'+struct.pack('<i',mission.CACHE-native-5)
    if raw[at:at+5]!=before:raise ValueError('Exact native M2 cache predecessor required')
    out[at:at+5]=b'\xe8'+struct.pack('<i',built['cache'][1]['dispatch']-native-5)
    hooks.append(dict(address=native,bytes=5,previous_bytes=before.hex(),previous_router=mission.CACHE,
                      router=built['cache'][1]['dispatch'],label='rockfalls_entry_cache'))
    _,opt,table=pe.pe._headers(raw);sections=pe.sections(raw);last=sections[-1]
    if (last.name!='.rtfp' or last.flags!=0x60000020 or last.size!=90112
            or last.raw_size!=last.size or last.address+last.size!=ADDRESS
            or last.raw+last.raw_size!=len(raw)
            or struct.unpack_from('<I',raw,opt+56)[0]!=ADDRESS-pe.BASE):
        raise ValueError('Exact native36 final RX allocation required')
    writable=next(s for s in sections if s.address==DATA-4096)
    if (writable.flags!=0xc0000040 or writable.size!=4096 or writable.raw_size!=4096
            or any(s.address<DATA+4096 and DATA<s.address+max(s.size,s.raw_size)
                   for s in sections if s is not writable)):
        raise ValueError('Unclaimed virtual page after exact M3 story RW state required')
    # Reuse the carrier's native PE zero-fill mechanism. Raw bytes stay exact;
    # the new page is RW only and overlaps no existing virtual section.
    index=sections.index(writable)
    struct.pack_into('<I',out,table+index*40+8,8192)
    for name in ('load','cache','stage','capture','reconnect'):
        machine=built[name][0];size=8192 if name in('load','reconnect')else 4096
        out+=machine+bytes(size-len(machine))
    extra=28672;header=table+(len(sections)-1)*40
    for field in(8,16):struct.pack_into('<I',out,header+field,last.size+extra)
    struct.pack_into('<I',out,opt+4,struct.unpack_from('<I',raw,opt+4)[0]+extra)
    struct.pack_into('<I',out,opt+56,ADDRESS-pe.BASE+extra)
    return bytes(out),dict(parent_sha256=SOURCE_SHA,executable_sha256=pe.sha(out),hooks=hooks,
        admission=ADMISSION,cache_data=DATA,
        writable_extension=dict(section=writable.name,address=DATA,bytes=4096,
                                preceding_size=4096,virtual_size=8192,raw_size=4096,flags=writable.flags),
        helpers={name:dict(address=PAGES[name],bytes=len(machine),symbols=syms,sha256=pe.sha(machine))
                 for name,(machine,syms)in built.items()},
        limits='Candidate M3 current-roster automatic entry; source/native gates pending. '
               'M3 runtime story/XP/extraction/debrief/endings/checkpoints remain separate work.'),texts


def snapshot(memory):
    return dict(admission=memory.u32(ADMISSION),admission_world=memory.u32(ADMISSION+16),
        admission_client=memory.u32(ADMISSION+20),participant_mask=memory.u32(ADMISSION+164),
        carried_failures=memory.u32(ADMISSION+168),initialized=memory.u32(DATA),
        world=memory.u32(DATA+4),host_calls=memory.u32(DATA+8),guest_calls=memory.u32(DATA+12),
        validated_after=memory.u32(DATA+16),status=memory.u32(DATA+24),counter=memory.u32(DATA+48))
