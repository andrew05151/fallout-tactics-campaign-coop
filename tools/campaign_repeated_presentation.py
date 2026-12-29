"""Private finite repeated M1 Elder / saved-M2 Charon probe, with non-reused wire phase banks.

26 presentations maximum per owned process, then original MP fallback. No wrap,
new transport, speech replay or delayed borrowed text. Not general dialogue.
"""
from functools import lru_cache
import struct
from tools import campaign_mission1_presentation as image_previous
from tools import campaign_presentation_close_probe as close

previous=close.previous
ADDRESS,DATA=close.ADDRESS,close.DATA
MAX_EPOCH=25


def assembly(spec=None,*,mission1=True,binding_override=None):
    s=close.assembly(spec,mission1=mission1,binding_override=binding_override)
    def replace(old,new):
        nonlocal s
        if s.count(old)!=1:raise ValueError('Exact preceding repeated-probe source required')
        s=s.replace(old,new,1)
    replace(' cmp dword ptr [D],0\n jne original\n', ''' call admission_ready
 test eax,eax
 jz original
''')
    replace(' mov eax,[esp+48]\n call capture_close_context', ''' call prepare_admission
 mov eax,[esp+48]
 call capture_close_context''')
    replace(' cmp byte ptr [ecx+0x104],1\n jne capture_bad', ''' cmp byte ptr [ecx+0x104],1
 je capture_ready
 cmp dword ptr [D+256],0
 je capture_bad
 movzx eax,byte ptr [ecx+0x104]
 mov edx,[D+256]
 dec edx
 imul edx,edx,9
 sub eax,edx
 cmp eax,19
 jb capture_bad
 cmp eax,27
 ja capture_bad
capture_ready:''')
    replace(' movzx eax,byte ptr [esi+9]\n mov [D+196],eax\n cmp eax,31\n ja close_invalid', ''' movzx eax,byte ptr [esi+9]
 mov [D+264],eax
 call decode_peer
 mov [D+196],eax
'''.rstrip())
    # Keep the observer paused until it sees the initiator completion, or the
    # next open bank, which can only be emitted after that completion.
    replace(' mov dword ptr [D+176],25\n mov dword ptr [D+88],0', ' mov dword ptr [D+176],25')
    replace(' mov dword ptr [D+176],27\n mov dword ptr [D+212],1', ''' mov dword ptr [D+176],27
 mov dword ptr [D+212],1
 mov dword ptr [D+88],0''')
    replace(' mov edx,[D+176]\n cmp eax,edx', ''' mov edx,[D+176]
 mov ebx,edx
 cmp edx,1
 je phase_encoded
 imul edx,dword ptr [D+256],9
 add edx,ebx
phase_encoded:
 cmp eax,edx''')
    replace(' bts dword ptr [D+228],edx',' bts dword ptr [D+228],ebx')
    if mission1:
        elder=previous.M1_NPC;shaman=(167<<16)|12
        replace(f' cmp dword ptr [esp+52],{elder:#x}\n jne original',f""" mov eax,[esp+52]
 cmp eax,{elder:#x}
 je admitted_npc
 cmp eax,{shaman:#x}
 jne original
admitted_npc:""")
        replace(' cmp word ptr [ebx+673*8+6],58\n jne original\n mov esi,[ebx+673*8]',""" mov ecx,[esp+52]
 mov edx,ecx
 shr edx,16
 cmp word ptr [ebx+edx*8+6],cx
 jne original
 mov esi,[ebx+edx*8]""")
        replace(f' cmp dword ptr [esi+0x146],{elder:#x}', ' mov eax,[esp+52]\n cmp dword ptr [esi+0x146],eax')
        replace(' cmp dword ptr [esi+0x163],11\n jne original',f""" cmp eax,{elder:#x}
 jne shaman_owner
 cmp dword ptr [esi+0x163],11
 jne original
 jmp npc_owner_valid
shaman_owner:
 cmp dword ptr [esi+0x163],2
 jne original
npc_owner_valid:""")
        replace(f' cmp dword ptr [esp+52],{elder:#x}\n jne returned_original', ' mov eax,[esp+52]\n cmp eax,[D+16]\n jne returned_original')
        replace(' mov eax,[eax+673*8]', ' mov edx,[D+16]\n shr edx,16\n mov eax,[eax+edx*8]')
        replace(' cmp word ptr [ebx+673*8+6],58\n jne cleanup_wait\n mov eax,[ebx+673*8]',""" mov ecx,[D+16]
 mov edx,ecx
 shr edx,16
 cmp word ptr [ebx+edx*8+6],cx
 jne cleanup_wait
 mov eax,[ebx+edx*8]""")
        replace(' mov eax,[ebx+673*8]', ' mov ecx,[D+16]\n mov edx,ecx\n shr edx,16\n mov eax,[ebx+edx*8]')
        replace(f' cmp dword ptr [eax+0x146],{elder:#x}', ' cmp dword ptr [eax+0x146],ecx')
    # Insert helpers before the fixed-location M1 context guard.
    helpers=f'''
# D+256 epoch;260 admissions;264 last raw peer byte;272 ignored old/foreign.
admission_ready:
 cmp dword ptr [D],0
 je admission_good
 cmp dword ptr [D],2
 jne admission_bad
 cmp dword ptr [D+256],{MAX_EPOCH}
 jae admission_bad
 cmp dword ptr [D+216],0
 jne admission_bad
 mov eax,[0x8bc564]
 cmp eax,[D+4]
 jne admission_bad
 mov eax,[0x8bc384]
 cmp eax,[D+8]
 jne admission_bad
 cmp dword ptr [D+88],0
 jne admission_bad
 cmp dword ptr [D+184],1
 jne admission_bad
 cmp dword ptr [D+208],2
 jne admission_bad
 cmp dword ptr [D+212],1
 jne admission_bad
 mov eax,[D+176]
 cmp eax,1
 je admission_good
 cmp eax,26
 je admission_good
 cmp eax,27
 jne admission_bad
admission_good:
 mov eax,1
 ret
admission_bad:
 xor eax,eax
 ret

prepare_admission:
 pushad
 cmp dword ptr [D],0
 je admission_count
 inc dword ptr [D+256]
 mov edi,D
 mov ecx,64
 xor eax,eax
 cld
 rep stosd
admission_count:
 inc dword ptr [D+260]
 popad
 ret

decode_peer:
 cmp eax,1
 je peer_decoded
 mov edx,[D+256]
 imul edx,edx,9
 sub eax,edx
 cmp eax,19
 jb peer_ignored
 cmp eax,27
 jbe peer_decoded
 # Next bank's open(28) proves the sender completed this conversation. This
 # lets an older terminal receiver finish if ready1/26/27 was superseded.
 cmp eax,28
 jne peer_ignored
 cmp dword ptr [D+184],1
 jne peer_ignored
 cmp dword ptr [D+208],2
 jne peer_ignored
 mov edx,[D+176]
 cmp edx,25
 je peer_implicit_complete
 cmp dword ptr [D+212],1
 jne peer_ignored
 cmp edx,26
 je peer_implicit_receipt
 cmp edx,27
 je peer_implicit_restore
 cmp edx,1
 je peer_implicit_restore
 jmp peer_ignored
peer_implicit_complete:
 mov eax,26
 ret
peer_implicit_receipt:
 mov eax,27
 ret
peer_implicit_restore:
 mov eax,1
 ret
peer_ignored:
 inc dword ptr [D+272]
 xor eax,eax
peer_decoded:
 ret
'''
    if mission1:replace('.org 0xe00',helpers+'\n.org 0xe00')
    else:s+=helpers
    return s


@lru_cache(maxsize=4)
def code(spec=None,*,mission1=True):return close.previous.previous.previous.assemble(assembly(spec,mission1=mission1),ADDRESS,'gate')


def transform(raw,*,profile=None,stack_observer=False):
    mission1=profile is None
    out=bytearray(image_previous.transform(raw) if mission1 else close.transform(raw,profile=profile,stack_observer=stack_observer))
    machine,symbols=code(profile,mission1=mission1);_,old=close.code(profile,mission1=mission1)
    if len(machine)>4096:raise ValueError('Finite repeated presentation page exceeded')
    for at,n,label in ((previous.GUARD,6,'gate'),(previous.RETURN,5,'returned'),
                       (0x4fbf76,6,'tick'),(0x638bb5,5,'provider_poll'),(0x4cffd0,9,'done_gate')):
        offset=at-0x400000;opcode=b'\xe8' if label=='provider_poll' else b'\xe9'
        expected=opcode+struct.pack('<i',old[label]-at-5)+b'\x90'*(n-5)
        if out[offset:offset+n]!=expected:raise ValueError('Exact preceding M1 hook required')
        out[offset:offset+n]=opcode+struct.pack('<i',symbols[label]-at-5)+b'\x90'*(n-5)
    raw_offset=image_previous.RAW_OFFSET if mission1 else previous.RAW_OFFSET
    data_raw=image_previous.DATA_RAW if mission1 else previous.DATA_RAW
    out[raw_offset:data_raw]=machine+bytes(4096-len(machine))
    _,_,table=image_previous.previous.previous._headers(out)
    struct.pack_into('<I',out,table+(9 if mission1 else 13)*40+8,len(machine))
    return bytes(out)


def snapshot(mem,*,mission1=True):
    result=close.snapshot(mem,mission1=mission1)
    result.update(conversation_epoch=mem.u32(DATA+256),admission_count=mem.u32(DATA+260),
                  last_peer_wire_phase=mem.u32(DATA+264),ignored_peer_phases=mem.u32(DATA+272))
    if mission1 and result['probe_raw'][4]:
        npc_id=result['probe_raw'][4];world=result['world'];registry=mem.u32(world+0x743)
        slot=npc_id>>16;gen=npc_id&0xffff
        result.pop('npc_speech_flags',None)
        if mem.unpack('<H',registry+slot*8+6)==gen:
            npc=mem.u32(registry+slot*8)
            if npc and mem.u32(npc+0x146)==npc_id:result['npc_speech_flags']=mem.read(npc+0xb2,1)[0]
    return result
