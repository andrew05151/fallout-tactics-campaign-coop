"""Preserve original recruit availability across the initial co-op M1 return.

The common qualified M1 export snapshots actual recruit casualties with the
native Campaign action. In an admitted Bunker, original scripted Add actions
reuse current human Actors as SP does, and retain an existing native dead record.
The original duplicate guard, save format, Actor state and ownership stay intact.
"""
from functools import lru_cache
import hashlib
import struct

from tools import campaign_m1_survivor_handoff as parent
from tools import campaign_runtime_roster as roster
from tools.campaign_freeport_debrief_patch import assemble

SOURCE_SHA='4bd584ffbfa72a822aac6a07d11c33b7d6d8ac82208d7ca40a200488b38ef36b'
ADDRESS,DATA,DATA_BYTES=0x15ff000,0x15a4b00,128
M1_HOOK,M1_ORIGINAL=0x6a2443,bytes.fromhex('33db3bc389442428')
POOL_HOOK,POOL_ORIGINAL=0x689425,bytes.fromhex('e8d6d60100')
ADMISSION=0xa1fd80


def wrapper(label,body,continuation):
    return f'''{label}:
 pushfd
 pushad
 mov ebp,esp
 sub esp,544
 and esp,-16
 fxsave [esp]
 mov [esp+512],ebp
 fninit
 fldcw [esp]
 cld
 call {body}
 mov [D+124],eax
 fxrstor [esp]
 mov esp,[esp+512]
 popad
 popfd
{continuation}
'''


@lru_cache(maxsize=1)
def code():
    native=roster.code()[1]
    links=parent.previous.previous.code()[1]
    old=parent.previous.code()[1]
    original=parent.previous.assembly()
    qualify=original[original.index(' cmp dword ptr [D],1'):
                     original.index(' mov esi,[ebp+0x743]')]
    qualify=qualify.replace('[D]','[M]').replace('D+','M+')
    qualify=qualify.replace('return_handoff','m1_bad')
    for token,label in (('CONTEXT','context'),('SAME_CONTEXT','same_context'),
                        ('MEMBERS','members'),('SAME_MEMBERS','same_members'),('READABLE','readable')):
        qualify=qualify.replace('call '+token,'call '+hex(links[label]))
    qualify=qualify.replace('MAP_BYTES',str(len(parent.previous._map())))
    qualify=qualify.replace('offset original_map',hex(old['original_map']))
    qualify=qualify.replace('call census','call '+hex(old['census']))
    m1=wrapper('m1_entry','m1_body',f'''
 cmp dword ptr [D+124],2
 je m1_abort
 # Exact displaced native continuation, including its final CMP flags.
 xor ebx,ebx
 cmp eax,ebx
 mov [esp+0x28],eax
 jmp {M1_HOOK+len(M1_ORIGINAL):#x}
m1_abort:
 jmp 0x6a2478''')
    # CMP after POPFD must not alter pass-through flags at the CALL hook.
    # Select the tail while the saved flags/GPR frame still exists instead.
    pool='''pool_entry:
 pushfd
 pushad
 mov ebp,esp
 sub esp,544
 and esp,-16
 fxsave [esp]
 mov [esp+512],ebp
 fninit
 fldcw [esp]
 cld
 mov eax,[ebp+24]
 mov [D+64],eax
 mov eax,[ebp+40]
 mov [D+68],eax
 mov eax,[ebp+44]
 mov [D+72],eax
 call pool_body
 test eax,eax
 jnz pool_handled
 inc dword ptr [D+60]
 fxrstor [esp]
 mov esp,[esp+512]
 popad
 popfd
 jmp 0x6a6b00
pool_handled:
 fxrstor [esp]
 mov esp,[esp+512]
 popad
 popfd
 ret 8
'''
    capture=''
    for index,(ident,key) in enumerate(((0x02930012,'stitch_key'),(0x02900016,'farsight_key'))):
        capture+=f'''
 mov eax,{ident}
 call {native['resolve']:#x}
 test eax,eax
 jz m1_bad
 mov esi,eax
 cmp dword ptr [esi+0x27d],0x824c24
 jne m1_bad
 mov eax,[esi+0x199]
 mov edi,offset {key}
 call same_key
 test eax,eax
 jz m1_bad
 mov eax,[esi+0x281]
 mov [D+{32+index*4}],eax
'''
    serialize=''
    for index,ident in enumerate((0x02930012,0x02900016)):
        key='stitch_key'if index==0 else'farsight_key'
        serialize+=f'''
 cmp dword ptr [D+{32+index*4}],0
 jg m1_next_{index}
 mov eax,{ident}
 call {native['resolve']:#x}
 test eax,eax
 jz m1_failed
 mov ecx,[D+{32+index*4}]
 cmp [eax+0x281],ecx
 jne m1_failed
 mov eax,[eax+0x199]
 mov edi,offset {key}
 call same_key
 test eax,eax
 jz m1_failed
 mov eax,{ident}
 mov edx,0x8ae6e4
 call native_snapshot
 inc dword ptr [D+12]
 mov dword ptr [D+16],{ident}
 mov eax,{ident}
 call {native['resolve']:#x}
 test eax,eax
 jz m1_failed
 mov eax,[eax+0x199]
 mov [D+68],eax
 call find_record
 test eax,eax
 jz m1_failed
 mov eax,[D+80]
 test eax,eax
 jz m1_failed
 cmp dword ptr [eax+12],3
 jne m1_failed
m1_next_{index}:
'''
    text=f'''.intel_syntax noprefix
.section .text,"ax"
.global m1_entry,pool_entry
.equ D,{DATA:#x}
.equ T,{parent.T:#x}
.equ M,0x91f000
.equ S,{ADMISSION:#x}
{m1}
{pool}
m1_body:
 cmp dword ptr [0x948000],1
 jne m1_plain
 cmp dword ptr [0xd02000],0
 jne m1_plain
 cmp dword ptr [T],3
 jne m1_plain
 cmp dword ptr [T+8],1
 jne m1_plain
 mov eax,[0x8bc564]
 cmp eax,[T+4]
 jne m1_plain
 cmp dword ptr [D],0
 je m1_begin
 cmp eax,[D+4]
 jne m1_failed
 cmp dword ptr [D],3
 jne m1_failed
 jmp m1_plain
m1_begin:
 mov dword ptr [D+24],1
{qualify}
 mov ebp,[0x8bc564]
 call {native['validate']:#x}
 test eax,eax
 jz m1_bad
 mov eax,[0x8bdd2c]
 mov edx,0x189
 call {native['readable']:#x}
 test eax,eax
 jz m1_bad
 mov eax,[0x8bdd2c]
 mov [D+64],eax
{capture}
 mov dword ptr [D+24],2
 mov [D+4],ebp
 mov dword ptr [D],1
{serialize}
 mov dword ptr [D],3
 mov dword ptr [D+24],3
m1_plain:
 xor eax,eax
 ret
m1_bad:
 # A previously qualified success must not export a missing casualty record.
m1_failed:
 inc dword ptr [D+20]
 mov dword ptr [D],14
 mov dword ptr [T],2
 mov eax,2
 ret
pool_body:
 inc dword ptr [D+48]
 mov dword ptr [D+76],1
 call bunker_scope
 test eax,eax
 jz pool_plain
 mov eax,[D+72]
 mov edx,4
 call {native['readable']:#x}
 test eax,eax
 jz pool_plain
 mov eax,[D+72]
 mov eax,[eax]
 mov edi,offset add_key
 call same_key
 test eax,eax
 jz pool_plain
 mov dword ptr [D+76],2
 mov eax,[D+68]
 mov edx,4
 call {native['readable']:#x}
 test eax,eax
 jz pool_plain
 mov eax,[D+68]
 mov eax,[eax]
 mov [D+68],eax
 call find_record
 test eax,eax
 jz pool_plain
 mov dword ptr [D+76],3
 mov eax,[D+80]
 test eax,eax
 jz pool_active
 cmp dword ptr [eax+12],3
 jne pool_active
 inc dword ptr [D+56]
 mov dword ptr [D+76],4
 mov eax,1
 ret
pool_active:
 mov dword ptr [D+84],0
 mov ebx,1
pool_player:
 imul eax,ebx,349
 add eax,[ebp+0x733]
 mov ecx,[eax+0x4f]
 mov esi,[eax+0x4b]
 mov esi,[esi]
pool_actor:
 test ecx,ecx
 jz pool_player_done
 mov eax,[esi+8]
 call {native['resolve']:#x}
 test eax,eax
 jz pool_plain
 mov edi,[eax+0x199]
 mov eax,[D+68]
 call same_key
 test eax,eax
 jz pool_actor_next
 cmp dword ptr [D+84],0
 jne pool_plain
 mov eax,[esi+8]
 mov [D+84],eax
pool_actor_next:
 mov esi,[esi]
 dec ecx
 jmp pool_actor
pool_player_done:
 cmp ebx,1
 jne pool_found
 mov ebx,38
 jmp pool_player
pool_found:
 mov eax,[D+84]
 test eax,eax
 jz pool_plain
 # Re-resolve after all comparisons; native serialization snapshots the Actor.
 call {native['resolve']:#x}
 test eax,eax
 jz pool_plain
 mov eax,[D+84]
 mov edx,0x89dee0
 call native_snapshot
 inc dword ptr [D+52]
 mov dword ptr [D+76],5
 mov eax,1
 ret
pool_plain:
 xor eax,eax
 ret
bunker_scope:
 cmp dword ptr [0x948000],1
 jne no
 cmp dword ptr [0xd02000],1
 jne no
 cmp dword ptr [S],3
 jne no
 cmp dword ptr [S+164],3
 jne no
 mov ebp,[0x8bc564]
 cmp ebp,[S+16]
 jne no
 mov eax,ebp
 mov edx,0x800
 call {native['readable']:#x}
 test eax,eax
 jz no
 cmp byte ptr [ebp+0x60],1
 jne no
 mov [D+96],ebp
 mov eax,[0x8bc384]
 mov edx,0x110
 call {native['readable']:#x}
 test eax,eax
 jz no
 mov eax,[0x8bc384]
 cmp dword ptr [eax],0x801ac8
 jne no
 mov esi,[eax+0xfe]
 cmp esi,[S+20]
 jne no
 mov eax,esi
 mov edx,0x24c
 call {native['readable']:#x}
 test eax,eax
 jz no
 cmp dword ptr [esi],0x824ec0
 jne no
 movzx eax,byte ptr [esi+0x10b]
 cmp eax,1
 je bunker_role
 cmp eax,38
 jne no
bunker_role:
 mov [D+100],eax
 mov eax,[0x8bdd2c]
 cmp eax,[D+64]
 jne no
 mov edx,0x189
 call {native['readable']:#x}
 test eax,eax
 jz no
 call {native['validate']:#x}
 ret
# EAX key-data pointer. Validate the complete bounded circular list before
# using a matching status. No record mutation, sorting or discarded entries.
find_record:
 pushad
 call key_valid
 test eax,eax
 jz record_bad
 mov dword ptr [D+80],0
 mov eax,[D+64]
 cmp eax,[0x8bdd2c]
 jne record_bad
 mov edi,[eax+0x181]
 mov eax,edi
 mov edx,8
 call {native['readable']:#x}
 test eax,eax
 jz record_bad
 mov [D+88],edi
 mov ebx,edi
 mov edi,[edi]
 xor ecx,ecx
record_loop:
 cmp edi,[D+88]
 je record_end
 cmp ecx,128
 jae record_bad
 mov eax,edi
 mov edx,20
 call {native['readable']:#x}
 test eax,eax
 jz record_bad
 cmp [edi+4],ebx
 jne record_bad
 cmp dword ptr [edi+12],3
 ja record_bad
 mov eax,[edi+16]
 call key_valid
 test eax,eax
 jz record_bad
 push edi
 mov edi,[edi+16]
 mov eax,[D+68]
 call same_key
 pop edi
 test eax,eax
 jz record_next
 cmp dword ptr [D+80],0
 jne record_bad
 mov [D+80],edi
 cmp dword ptr [edi+12],3
 jne record_next
 mov eax,[edi+8]
 mov edx,20
 call {native['readable']:#x}
 test eax,eax
 jz record_bad
 mov eax,[edi+8]
 cmp dword ptr [eax],0x7fde04
 jne record_bad
 cmp dword ptr [eax+4],0
 jle record_bad
 mov esi,[eax+12]
 mov edx,4
 lea eax,[esi-4]
 call {native['readable']:#x}
 test eax,eax
 jz record_bad
 mov edx,[esi-4]
 test edx,edx
 jz record_bad
 cmp edx,2097152
 ja record_bad
 cmp edx,20
 jb record_bad
 mov eax,[edi+8]
 cmp [eax+16],edx
 ja record_bad
 mov eax,esi
 call {native['readable']:#x}
 test eax,eax
 jz record_bad
 cmp dword ptr [esi],0x746e653c
 jne record_bad
 cmp dword ptr [esi+4],0x3e797469
 jne record_bad
 cmp word ptr [esi+8],0x3200
 jne record_bad
 cmp byte ptr [esi+10],0
 jne record_bad
 cmp dword ptr [esi+11],0x80000005
 je record_wide_actor
 cmp dword ptr [esi+11],5
 jne record_bad
 cmp dword ptr [esi+15],0x6f746341
 jne record_bad
 cmp byte ptr [esi+19],114
 jne record_bad
 jmp record_next
record_wide_actor:
 cmp edx,25
 jb record_bad
 cmp dword ptr [esi+15],0x00630041
 jne record_bad
 cmp dword ptr [esi+19],0x006f0074
 jne record_bad
 cmp word ptr [esi+23],114
 jne record_bad
record_next:
 mov ebx,edi
 mov edi,[edi]
 inc ecx
 jmp record_loop
record_end:
 cmp [edi+4],ebx
 jne record_bad
 mov dword ptr [esp+28],1
 popad
 ret
record_bad:
 mov dword ptr [esp+28],0
 popad
 ret
# Native QString data has positive reference count and an explicit length.
# Both the metadata and NUL-terminated UTF16 payload are bounded before reads.
key_valid:
 pushad
 mov esi,eax
 cmp esi,0x1000c
 jb key_bad
 lea eax,[esi-12]
 mov edx,12
 call {native['readable']:#x}
 test eax,eax
 jz key_bad
 cmp dword ptr [esi-12],0
 jle key_bad
 mov ecx,[esi-4]
 test ecx,ecx
 jz key_bad
 cmp ecx,256
 ja key_bad
 lea edx,[ecx*2+2]
 mov eax,esi
 call {native['readable']:#x}
 test eax,eax
 jz key_bad
 cmp word ptr [esi+ecx*2],0
 jne key_bad
key_unit:
 movzx eax,word ptr [esi]
 cmp eax,33
 jb key_bad
 cmp eax,126
 ja key_bad
 add esi,2
 loop key_unit
 mov dword ptr [esp+28],1
 popad
 ret
key_bad:
 mov dword ptr [esp+28],0
 popad
 ret
same_key:
 pushad
 mov esi,eax
 call key_valid
 test eax,eax
 jz same_bad
 mov eax,edi
 call key_valid
 test eax,eax
 jz same_bad
 mov ecx,[esi-4]
 cmp ecx,[edi-4]
 jne same_bad
 cld
 repe cmpsw
 jne same_bad
 mov dword ptr [esp+28],1
 popad
 ret
same_bad:
 mov dword ptr [esp+28],0
 popad
 ret
native_snapshot:
 # EAX actual fullID, EDX original ASCII action literal. The native String
 # constructor and release retain original lifetime and thiscall RET8 ABI.
 pushad
 mov esi,eax
 sub esp,4
 mov ecx,esp
 push dword ptr [0x82ea44]
 push edx
 call 0x6c8bf0
 mov eax,esp
 push eax
 push esi
 mov ecx,[D+64]
 call 0x6a7050
 mov eax,[esp]
 sub eax,12
 dec dword ptr [eax]
 jnz snapshot_released
 push eax
 call 0x6c4e50
 add esp,4
snapshot_released:
 add esp,4
 popad
 ret
no:
 xor eax,eax
 ret
.balign 4
'''
    for label,value in (('add_key','add'),('stitch_key','entities/recruits/hm09.ent'),
                        ('farsight_key','entities/recruits/hf03.ent')):
        text+=f'.long 1,0,{len(value)}\n{label}:\n .byte '+','.join(map(str,(value+'\0').encode('utf-16le')))+'\n.balign 4\n'
    machine,symbols=assemble(text,ADDRESS,'m1_entry')
    if len(machine)>4096:raise ValueError('One bounded recruit-availability page required')
    return machine,symbols,text


def transform(raw):
    if hashlib.sha256(raw).hexdigest()!=SOURCE_SHA:
        raise ValueError('Exact cache-corrected terminal parent required')
    meta=parent.layout.inspect(raw)
    scratch=parent.position(raw,DATA,DATA_BYTES)
    state=next(s for s in meta['sections']if s['raw']<=scratch<s['raw']+s['raw_size'])
    last=meta['sections'][-1]
    if (state['name']!='.btermst' or state['flags']!=0xc0000040 or
            raw[scratch:scratch+DATA_BYTES]!=bytes(DATA_BYTES) or
            meta['section_count']!=89 or last['name']!='.rtfp' or
            last['flags']!=0x60000020 or last['virtual_size']!=last['raw_size'] or
            last['raw']+last['raw_size']!=len(raw) or
            0x400000+meta['size_of_image']!=ADDRESS):
        raise ValueError('Pinned final RX page and unused RW receipts required')
    machine,symbols,_=code();out=bytearray(raw);hooks=[]
    for site,before,label,opcode in ((M1_HOOK,M1_ORIGINAL,'m1_entry',0xe9),
                                    (POOL_HOOK,POOL_ORIGINAL,'pool_entry',0xe8)):
        at=parent.position(raw,site,len(before))
        if raw[at:at+len(before)]!=before:raise ValueError('Exact native recruit seam required')
        out[at:at+len(before)]=bytes((opcode,))+struct.pack('<i',symbols[label]-site-5)+b'\x90'*(len(before)-5)
        hooks.append(dict(address=site,bytes=len(before),previous_bytes=before.hex(),router=symbols[label]))
    out+=machine+bytes(4096-len(machine))
    for field in (8,16):struct.pack_into('<I',out,last['header']+field,last['raw_size']+4096)
    opt=struct.unpack_from('<I',raw,60)[0]+24
    for field in (4,56):struct.pack_into('<I',out,opt+field,struct.unpack_from('<I',raw,opt+field)[0]+4096)
    result=bytes(out);parent.layout.inspect(result)
    return result,dict(parent_sha256=SOURCE_SHA,image_sha256=hashlib.sha256(result).hexdigest(),
        address=ADDRESS,data=DATA,data_bytes=DATA_BYTES,helper_bytes=len(machine),hooks=hooks,
        limits='M1 original-cohort native dead snapshots and admitted Bunker scripted Add only. '
               'No ownership, HP, items, roster, cache or save-file edits. Native acceptance pending.')


def snapshot(mem):
    return dict(zip(('m1_state','m1_world','reserved','dead_snapshots'),
                    struct.unpack('<4I',mem.read(DATA,16))),
        last_dead_full_id=mem.u32(DATA+16),m1_refusals=mem.u32(DATA+20),m1_stage=mem.u32(DATA+24),
        pool_calls=mem.u32(DATA+48),
        active_snapshots=mem.u32(DATA+52),dead_adds_preserved=mem.u32(DATA+56),
        forwarded_calls=mem.u32(DATA+60),pool_stage=mem.u32(DATA+76),active_full_id=mem.u32(DATA+84),
        bunker_world=mem.u32(DATA+96),bunker_local_role=mem.u32(DATA+100))
