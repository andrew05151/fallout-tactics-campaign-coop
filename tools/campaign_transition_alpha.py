"""Preserve the WinPE5 image and extend its native campaign transition seams."""
import hashlib
from functools import lru_cache
from pathlib import Path
import struct

from tools import campaign_bunker_handoff as bunker
from tools import campaign_bunker_dialogue_recovery as dialogue
from tools import campaign_bunker_mission_resume as resume
from tools import campaign_checkpoint as checkpoint
from tools import campaign_coop_load as load
from tools import campaign_entry_load as entry
from tools import campaign_entry_reconnect as reconnect
from tools import campaign_fidelity_alpha as fidelity
from tools import campaign_freeport_departure as departure
from tools import campaign_pe_layout as layout
from tools import campaign_recoverable_map as maps
from tools.campaign_freeport_debrief_patch import assemble,replace_once

PARENT_SHA=fidelity.IMAGE_SHA
IMAGE_SHA=checkpoint.NORMAL_ALPHA_TRANSITION_IMAGE_SHA
ADDRESS=0x160d000
TEMPLATE_HOOK=0x15a0213
TEMPLATE_MOV=bytes.fromhex('8b8646010000')
BROWSER_CHECK=0x15eca42
PROVIDER_CHECK=0x15ecb05
PARKED_ENTRY_CHECK=0x15c5069
BROWSER_BYTES=bytes.fromhex('3b35781e58010f85b3feffffa110e0d0003b057c1e58010f85a2feffff')
PROVIDER_BYTES=bytes.fromhex('3b3d801e58010f85f0fdffff')
PARKED_ENTRY_BYTES=bytes.fromhex('833d0018580104')
HOOKS=fidelity.HOOKS+(
    (TEMPLATE_HOOK,len(TEMPLATE_MOV)),(BROWSER_CHECK,len(BROWSER_BYTES)),
    (PROVIDER_CHECK,len(PROVIDER_BYTES)),(PARKED_ENTRY_CHECK,len(PARKED_ENTRY_BYTES)))+dialogue.HOOKS


@lru_cache(maxsize=4)
def code(address=ADDRESS):
    readable=fidelity.alt.parent.cache.code()[1]['readable']
    _,_,text=maps.code(0x160c000,readable)
    text=replace_once(text,' cmp dword ptr [0xd02000],0\n',
        ' cmp dword ptr [0xd02000],1\n je bunker_check\n cmp dword ptr [0xd02000],0\n')
    text=replace_once(text,' push offset refusal_text\n', ''' mov eax,offset refusal_text
 cmp dword ptr [D+4],3
 jne check_bunker_path_message
 mov eax,offset departure_wait_text
check_bunker_path_message:
 cmp dword ptr [D+4],4
 jne push_message
 mov eax,offset departure_path_text
push_message:
 push eax
''')
    paths=[]
    for i,path in enumerate(resume.PATHS):
        paths.append(f'''
 cmp dword ptr [ebx-4],{len(path)}
 jne path_{i}_next
 mov esi,ebx
 mov edi,offset native_path_{i}
 mov ecx,{len(path)+1}
 repe cmpsw
 jne path_{i}_next
 mov ebx,{2+i%2}
 jmp read_ack
path_{i}_next:
''')
    path_data=''.join(f'native_path_{i}: .byte '+','.join(
        map(str,(path+'\0').encode('utf-16-le')))+'\n' for i,path in enumerate(resume.PATHS))
    lifecycle=fidelity.session.lifecycle.DATA
    magic1,magic2=struct.unpack('<II',departure.ACK_MAGIC)
    text+=f'''
.global capture_template,bunker_check
.equ B,{bunker.DATA:#x}
.equ L,{load.DATA:#x}
.equ E,{lifecycle:#x}
.equ CD,{bunker.COMMITTED_DIGEST:#x}
.equ CC,{bunker.COMMITTED_CONTEXT:#x}

# This call replaces only MOV EAX,[ESI+146]. ESI is the current Actor and
# EBX its row ordinal in the already qualified native merge transaction.
capture_template:
 pushfd
 pushad
 cld
 cmp ebx,6
 jae restore_template_frame
 test ebx,ebx
 jnz template_slot
 mov dword ptr [CC],0
 mov dword ptr [B+0x288],0
template_slot:
 shl ebx,9
 add ebx,{bunker.TEMPLATES:#x}
 mov word ptr [ebx],0
 mov esi,[esi+0x199]
 lea eax,[esi-4]
 mov edx,4
 call {readable:#x}
 test eax,eax
 jz restore_template_frame
 mov ecx,[esi-4]
 test ecx,ecx
 jz restore_template_frame
 cmp ecx,255
 ja restore_template_frame
 lea edx,[ecx*2+2]
 mov eax,esi
 call {readable:#x}
 test eax,eax
 jz restore_template_frame
 mov ecx,[esi-4]
 cmp word ptr [esi+ecx*2],0
 jne restore_template_frame
 inc ecx
 mov edi,ebx
 rep movsw
restore_template_frame:
 popad
 popfd
 mov eax,[esi+0x146]
 ret

bunker_check:
 cmp dword ptr [A],2
 jne forward
 cmp dword ptr [A+4],1
 jne forward
 cmp ecx,[A+12]
 jne forward
 # Only the active Host Bunker modal reaches this branch. Any missing part of
 # its export or worker acknowledgment keeps the modal in the old session.
 cmp dword ptr [B],4
 jne departure_wait
 cmp dword ptr [B+16],1
 jne departure_wait
 cmp dword ptr [B+48],1
 jne departure_wait
 cmp dword ptr [B+52],1
 jne departure_wait
 cmp dword ptr [B+60],0
 jne departure_wait
 mov eax,[0x8bc564]
 cmp eax,[B+4]
 jne departure_wait
 cmp eax,[A+28]
 jne departure_wait
 mov eax,[0x8bc384]
 cmp eax,[B+8]
 jne departure_wait
 mov eax,[0x8bdd2c]
 cmp eax,[B+64]
 jne departure_wait
 mov eax,[F+16]
 cmp eax,[B+12]
 jne departure_wait
 cmp eax,[A+8]
 jne departure_wait
 cmp dword ptr [F+4],1
 jne departure_wait
 cmp dword ptr [L],3
 jne departure_wait
 cmp dword ptr [CC],0
 jne departure_wait
 cmp dword ptr [ebp+44],1
 jne departure_path
 mov eax,[ebp+40]
 mov edx,4
 call {readable:#x}
 test eax,eax
 jz departure_path
 mov eax,[ebp+40]
 mov ebx,[eax]
 lea eax,[ebx-4]
 mov edx,{max(4+2*(len(path)+1) for path in resume.PATHS)}
 call {readable:#x}
 test eax,eax
 jz departure_path
{''.join(paths)}
 jmp departure_path

read_ack:
 sub esp,112
 mov edi,esp
 push 0
 push 0x80
 push 3
 push 0
 push 5
 push 0x80000000
 push offset departure_pathname
 call dword ptr [0x7fc118]
 cmp eax,-1
 je ack_invalid
 mov esi,eax
 lea edx,[edi+100]
 mov dword ptr [edx],0
 push 0
 push edx
 push {departure.ACK_SIZE+1}
 push edi
 push esi
 call dword ptr [0x7fc0e4]
 mov [edi+104],eax
 push esi
 call dword ptr [0x7fc178]
 test eax,eax
 jz ack_invalid
 cmp dword ptr [edi+104],0
 je ack_invalid
 cmp dword ptr [edi+100],{departure.ACK_SIZE}
 jne ack_invalid
 cmp dword ptr [edi],{magic1:#x}
 jne ack_invalid
 cmp dword ptr [edi+4],{magic2:#x}
 jne ack_invalid
 mov eax,[L+16]
 cmp eax,[edi+8]
 jne ack_invalid
 mov eax,[L+8]
 cmp eax,[edi+12]
 jne ack_invalid
 mov eax,[E+12]
 cmp eax,[edi+16]
 jne ack_invalid
 mov eax,[B+4]
 cmp eax,[edi+36]
 jne ack_invalid
 mov eax,[B+8]
 cmp eax,[edi+40]
 jne ack_invalid
 mov eax,[B+12]
 cmp eax,[edi+44]
 jne ack_invalid
 mov eax,[B+64]
 cmp eax,[edi+48]
 jne ack_invalid
 mov eax,[B+20]
 cmp eax,[edi+52]
 jne ack_invalid
 mov eax,[B+24]
 cmp eax,[edi+56]
 jne ack_invalid
 lea edi,[edi+20]
 mov esi,L+20
 mov ecx,4
 repe cmpsd
 jne ack_invalid
 cmp ebx,[edi+24]
 jne ack_wrong_path
 lea esi,[edi+28]
 mov ecx,8
 xor eax,eax
ack_digest:
 or eax,[esi]
 add esi,4
 loop ack_digest
 test eax,eax
 jz ack_invalid
 sub esi,32
 mov edi,CD
 mov ecx,8
 rep movsd
 mov [CC],ebx
 add esp,112
 jmp forward
ack_wrong_path:
 add esp,112
 jmp departure_path
ack_invalid:
 add esp,112
departure_wait:
 mov edx,3
 jmp show_refusal
departure_path:
 mov edx,4
 jmp show_refusal
departure_wait_text:
 .asciz "Co-op departure is not ready. Wait and select the mission again. Your last checkpoint is preserved."
departure_path_text:
 .asciz "This destination is unavailable for the current co-op transition."
departure_pathname:
 .asciz "{departure.ACK_PATH}"
{path_data}
.equ J,{reconnect.DATA:#x}
.equ N,{entry.DATA:#x}
.equ R,{resume.DATA:#x}
.equ C,{entry.capture.DATA:#x}

# The original discovery code has already checked current menu/Join epoch and
# typed active unjoined browser. Only replace borrowed browser bindings.
current_browser:
 mov [J+184],esi
 mov eax,[F+16]
 cmp eax,[J+188]
 je same_browser_client
 mov [J+188],eax
 mov dword ptr [J+192],0
 mov dword ptr [J+280],0
same_browser_client:
 mov dword ptr [J+256],0
 jmp 0x15eca5f

current_provider:
 # The original code has checked that this is the live unjoined Provider
 # from the exact currently bound Client. Its retained endpoint is verified
 # by the existing string comparison before a room may be selected.
 mov dword ptr [J+256],0
 jmp 0x15ecb11

parked_entry_deadline:
 cmp dword ptr [CC],0
 je original_entry_begin
 cmp dword ptr [B],6
 jne original_entry_begin
 cmp dword ptr [R],2
 jne original_entry_begin
 cmp dword ptr [0x948000],1
 jne original_entry_begin
 cmp dword ptr [0xd02000],0
 jne original_entry_begin
 mov esi,[0x8bc564]
 call {resume.code(0,0)[1]['parked']:#x}
 test eax,eax
 jz original_entry_begin
 call dword ptr [0x7fc14c]
 cmp dword ptr [B+0x288],0
 jne elapsed_entry
 mov [B+0x284],eax
 mov dword ptr [B+0x288],1
 jmp original_entry_begin
elapsed_entry:
 sub eax,[B+0x284]
 cmp eax,90000
 jb original_entry_begin
 cmp dword ptr [C+36],0
 jne original_entry_begin
 cmp dword ptr [C+60],0
 jne original_entry_begin
 # Native confirmed GameMenu exit constructor, as for successful entry.
 # The observer reports the failed entry and the prior chooser is retained.
 mov dword ptr [N+32],8
 mov dword ptr [N],13
 mov dword ptr [N+36],1
 push 0x124
 call 0x6c4dd0
 add esp,4
 test eax,eax
 jz failed_entry_exit
 mov ecx,eax
 push dword ptr [0x8bddb8]
 call 0x6bff50
failed_entry_exit:
 mov dword ptr [N+36],0
 ret
original_entry_begin:
 cmp dword ptr [C],4
 jmp 0x15c5070
'''
    return assemble(text+dialogue.assembly(),address,'admission')


def overlay(raw):
    if hashlib.sha256(raw).hexdigest()!=PARENT_SHA:
        raise ValueError('Exact WinPE5 parent required')
    meta=layout.inspect(raw)
    last=meta['sections'][-1]
    if (0x400000+meta['size_of_image']!=ADDRESS or last['raw']+last['raw_size']!=len(raw)
            or last['flags']&0xe0000020!=0x60000020):
        raise ValueError('Gap-free transition code tail required')
    machine,symbols=code()
    if len(machine)>4096:
        raise ValueError('Bounded transition page required')
    out=bytearray(raw)
    old_map=b'\xe9'+struct.pack('<i',0x160c000-maps.HOOK-5)+b'\x90'
    pos=fidelity.session.lifecycle.offset
    for at,expected,target,opcode in (
            (maps.HOOK,old_map,symbols['admission'],0xe9),
            (TEMPLATE_HOOK,TEMPLATE_MOV,symbols['capture_template'],0xe8),
            (BROWSER_CHECK,BROWSER_BYTES,symbols['current_browser'],0xe9),
            (PROVIDER_CHECK,PROVIDER_BYTES,symbols['current_provider'],0xe9),
            (PARKED_ENTRY_CHECK,PARKED_ENTRY_BYTES,symbols['parked_entry_deadline'],0xe9)):
        start=pos(raw,at,len(expected))
        if raw[start:start+len(expected)]!=expected:
            raise ValueError('Exact native transition hook bytes required')
        out[start:start+len(expected)]=bytes([opcode])+struct.pack('<i',target-at-5)+b'\x90'*(len(expected)-5)
    dialogue.patch(out,pos,symbols)
    out+=machine+bytes(4096-len(machine))
    for field in (8,16):
        struct.pack_into('<I',out,last['header']+field,last['raw_size']+4096)
    optional=struct.unpack_from('<I',raw,60)[0]+24
    for field in (4,56):
        struct.pack_into('<I',out,optional+field,struct.unpack_from('<I',raw,optional+field)[0]+4096)
    image=bytes(out)
    layout.inspect(image)
    return image,dict(image_sha256=hashlib.sha256(image).hexdigest(),symbols=symbols)


def source_identity():
    parts=(Path(__file__).read_bytes(),Path(dialogue.__file__).read_bytes())
    authored=b''.join(hashlib.sha256(part).digest()for part in parts)
    return hashlib.sha256(bytes.fromhex(fidelity.source_identity())+authored).hexdigest()


def transform(raw):
    parent,before=fidelity.transform(raw)
    image,after=overlay(parent)
    if after['image_sha256']!=IMAGE_SHA:
        raise ValueError('Exact campaign transition candidate differs')
    return image,dict(image_sha256=IMAGE_SHA,fidelity=before,transition=after,
                      source_identity=source_identity())
