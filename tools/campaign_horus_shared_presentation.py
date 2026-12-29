"""Private original M1 scripted Horus window, using the native Force Speech body.

The original scripted presenter has initiator0. Only the synchronous qualified
Horus Force Speech lease may admit that call; host controls its Done. Existing
clicked Elder/Shaman and original SP/unrelated MP branches remain unchanged.
No text is queued, retained or replayed. This is not general cinematic support.
"""
from functools import lru_cache
import struct
from tools import campaign_horus_presentation as previous

ADDRESS,DATA,HORUS=previous.ADDRESS,previous.DATA,previous.HORUS


def assembly():
    source=previous.assembly(dispatch=True)
    def replace(old,new):
        nonlocal source
        if source.count(old)!=1:raise ValueError('Exact preceding Horus source required')
        source=source.replace(old,new,1)
    replace(' cmp eax,0xa7000c\n jne original\nadmitted_npc:',f''' cmp eax,0xa7000c
 je admitted_npc
 cmp eax,{HORUS:#x}
 jne original
 cmp dword ptr [esp+48],0
 jne original
admitted_npc:''')
    replace(' mov eax,[esp+48]\n cmp eax,0x2900016',f''' mov eax,[esp+48]
 test eax,eax
 jnz clicked_initiator
 cmp dword ptr [esp+52],{HORUS:#x}
 jne original
 cmp dword ptr [D+652],1
 jne original
 mov ecx,[0x8bc564]
 cmp ecx,[D+656]
 jne original
 cmp dword ptr [esp+44],0x4fb547
 jne original
 jmp initiator_ok
clicked_initiator:
 cmp eax,0x2900016''')
    replace('shaman_owner:\n cmp dword ptr [esi+0x163],2',f'''shaman_owner:
 cmp eax,{HORUS:#x}
 jne actual_shaman_owner
 cmp dword ptr [esi+0x163],36
 jne original
 jmp npc_owner_valid
actual_shaman_owner:
 cmp dword ptr [esi+0x163],2''')
    replace(' mov eax,[D+240]\n cmp eax,0x2900016',''' mov eax,[D+240]
 test eax,eax
 jnz clicked_owner
 # Scripted initiator0 belongs to the host for shared Done authority. The
 # actual native window keeps its original initiator0 and original text.
 mov edx,1
 jmp owner_found
clicked_owner:
 cmp eax,0x2900016''')
    return source


@lru_cache(maxsize=1)
def code():
    result=previous.previous.close.previous.previous.previous.assemble(assembly(),ADDRESS,'gate')
    if len(result[0])>4096:raise ValueError('Existing finite Horus RX page exceeded')
    return result


def transform(raw):
    out=bytearray(previous.transform(raw,dispatch=True));machine,symbols=code();_,old=previous.code(dispatch=True)
    for at,n,label in ((0x477131,6,'gate'),(0x47723b,5,'returned'),(0x4fbf76,6,'tick'),
                       (0x638bb5,5,'provider_poll'),(0x4cffd0,9,'done_gate'),
                       (0x684e6e,6,'force_gate'),(0x684fb7,5,'force_return')):
        offset=at-0x400000;opcode=b'\xe8'if label=='provider_poll'else b'\xe9'
        expected=opcode+struct.pack('<i',old[label]-at-5)+b'\x90'*(n-5)
        if out[offset:offset+n]!=expected:raise ValueError('Exact prior Horus hook required')
        out[offset:offset+n]=opcode+struct.pack('<i',symbols[label]-at-5)+b'\x90'*(n-5)
    out[previous.previous.image_previous.RAW_OFFSET:previous.previous.image_previous.DATA_RAW]=machine+bytes(4096-len(machine))
    _,_,table=previous.previous.image_previous.previous.previous._headers(out)
    struct.pack_into('<I',out,table+9*40+8,len(machine))
    return bytes(out)


snapshot=previous.snapshot
