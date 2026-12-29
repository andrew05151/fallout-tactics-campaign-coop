"""Private Horus Force Speech diagnostic over accepted M1 story image.

Does not admit Horus to shared presentation. Optional narrowly scoped native
Force Speech continuation is experimental; counts and numeric presenter args
only. No borrowed dialogue text read, queued or replayed.
"""
from functools import lru_cache
import struct
from tools import campaign_repeated_presentation as previous
ADDRESS,DATA=previous.ADDRESS,previous.DATA
HORUS=(480<<16)|6
LOG=DATA+320


def assembly(*,dispatch=False):
    s=previous.assembly();b=previous.previous.binding(None,True);h=b['helpers']
    marker='\ngate:\n pushfd\n pushad\n'
    if s.count(marker)!=1:raise ValueError('Exact prior presenter entry required')
    logger=f'''
 pushad
 mov ebp,[0x8bc564]
 cmp dword ptr [D+320],8
 jae horus_observed
 mov ecx,[D+320]
 imul ecx,ecx,24
 add ecx,D+336
 mov eax,[esp+80]
 mov [ecx],eax
 mov eax,[esp+84]
 mov [ecx+4],eax
 mov [ecx+8],ebp
 mov dword ptr [ecx+12],0xffffffff
 mov eax,[esp+76]
 mov [ecx+16],eax
 mov eax,[esp+32]
 mov [ecx+20],eax
 inc dword ptr [D+320]
horus_observed:
 popad
'''
    s=s.replace(marker,marker+logger,1)
    force=f"""
force_gate:
 pushfd
 pushad
 inc dword ptr [D+600]
 mov [D+604],edi
 mov [D+608],esi
 mov eax,[esi+0x2eb]
 mov [D+612],eax
 mov eax,edi
 mov edx,0x13
 call {h['readable']:#x}
 test eax,eax
 jz force_original
 mov eax,[edi]
 mov [D+616],eax
 movzx eax,byte ptr [esi+0x7c9]
 mov [D+620],eax
 mov eax,[edi+0xf]
 mov [D+624],eax
 mov eax,[0x91f084]
 mov [D+632],eax
 call {h['context']:#x}
 mov [D+636],eax
 test eax,eax
 jz force_original
 call {h['members']:#x}
 mov [D+640],eax
 test eax,eax
 jz force_original
 cmp dword ptr [D+652],0
 jne force_original
 mov ebp,[0x8bc564]
 mov ebx,[ebp+0x743]
 cmp word ptr [ebx+480*8+6],6
 jne force_original
 mov eax,[ebx+480*8]
 mov edx,0x167
 call {h['readable']:#x}
 test eax,eax
 jz force_original
 mov eax,[ebx+480*8]
 cmp dword ptr [eax],0x80c1d0
 jne force_original
 cmp dword ptr [eax+0x146],{HORUS:#x}
 jne force_original
 cmp dword ptr [eax+0x163],36
 jne force_original
 mov eax,[esp]
 mov edx,0x13
 call {h['readable']:#x}
 test eax,eax
 jz force_original
 mov ebx,[esp]
 cmp dword ptr [ebx],0x82b708
 jne force_original
 mov eax,[ebx+0xb]
 mov edx,offset force_unit
 mov ecx,14
 call force_match
 test eax,eax
 jz force_original
 mov ebx,[esp]
 mov eax,[ebx+0xf]
 mov edx,offset force_node0
 mov ecx,24
 call force_match
 test eax,eax
 jnz force_qualified
 mov ebx,[esp]
 mov eax,[ebx+0xf]
 mov edx,offset force_node1
 mov ecx,24
 call force_match
 test eax,eax
 jz force_original
force_qualified:
 mov dword ptr [D+648],1
 mov eax,[0x8bc384]
 mov edx,0x140
 call {h['readable']:#x}
 test eax,eax
 jz force_original
 mov eax,[0x8bc384]
 cmp dword ptr [eax+0x136],0
 jne force_original
 cmp dword ptr [D+652],0
 jne force_original
 {"jmp force_forward" if dispatch else "jmp force_original"}
force_forward:
 inc dword ptr [D+644]
 mov dword ptr [D+652],1
 mov eax,[0x8bc564]
 mov [D+656],eax
 lea eax,[esp+88]
 mov [D+664],eax
 popad
 popfd
 jmp 0x684e74
force_original:
 popad
 popfd
 jnz 0x684fa5
 jmp 0x684e74
force_return:
 pushfd
 pushad
 lea eax,[esp+36]
 cmp eax,[D+664]
 jne force_return_original
 mov dword ptr [D+652],0
force_return_original:
 popad
 popfd
 ret
force_match:
 push esi
 push edi
 push ebx
 mov ebx,eax
 mov edi,edx
 mov edx,ecx
 call {h['readable']:#x}
 test eax,eax
 jz force_match_end
 mov esi,ebx
 cld
 repe cmpsb
 sete al
 movzx eax,al
force_match_end:
 pop ebx
 pop edi
 pop esi
 ret
force_unit:
 .byte {','.join(str(x) for x in ('Leader'+chr(0)).encode('utf-16-le'))}
force_node0:
 .byte {','.join(str(x) for x in ('Horus_A00_W'+chr(0)).encode('utf-16-le'))}
force_node1:
 .byte {','.join(str(x) for x in ('Horus_A01_W'+chr(0)).encode('utf-16-le'))}
"""
    if s.count('.org 0xe00')!=1:raise ValueError('Exact guard boundary required')
    return s.replace('.org 0xe00',force+'\n.org 0xe00',1)


@lru_cache(maxsize=1)
def code(*,dispatch=False):return previous.close.previous.previous.previous.assemble(assembly(dispatch=dispatch),ADDRESS,'gate')


def transform(raw,*,dispatch=False):
    out=bytearray(previous.transform(raw));machine,symbols=code(dispatch=dispatch);_,old=previous.code()
    if len(machine)>4096:raise ValueError('Finite Horus observation page exceeded')
    for at,n,label in ((0x477131,6,'gate'),(0x47723b,5,'returned'),(0x4fbf76,6,'tick'),(0x638bb5,5,'provider_poll'),(0x4cffd0,9,'done_gate')):
        offset=at-0x400000;opcode=b'\xe8' if label=='provider_poll' else b'\xe9'
        expected=opcode+struct.pack('<i',old[label]-at-5)+b'\x90'*(n-5)
        if out[offset:offset+n]!=expected:raise ValueError('Exact prior repeated hook required')
        out[offset:offset+n]=opcode+struct.pack('<i',symbols[label]-at-5)+b'\x90'*(n-5)
    at=0x684e6e;offset=at-0x400000
    if out[offset:offset+6]!=bytes.fromhex('0f8531010000'):raise ValueError('Exact native Force Speech MP guard required')
    out[offset:offset+6]=b'\xe9'+struct.pack('<i',symbols['force_gate']-at-5)+b'\x90'
    at=0x684fb7;offset=at-0x400000
    if out[offset:offset+5]!=bytes.fromhex('c390909090'):raise ValueError('Exact native Force Speech return required')
    out[offset:offset+5]=b'\xe9'+struct.pack('<i',symbols['force_return']-at-5)
    out[previous.image_previous.RAW_OFFSET:previous.image_previous.DATA_RAW]=machine+bytes(4096-len(machine))
    _,_,table=previous.image_previous.previous.previous._headers(out)
    struct.pack_into('<I',out,table+9*40+8,len(machine))
    return bytes(out)


def snapshot(mem):
    r=previous.snapshot(mem);count=mem.u32(LOG)
    if count>8:raise ValueError('Bounded Horus observation count required')
    r['horus_calls']=[dict(zip(('initiator','npc','world','counter','caller','interface'),struct.unpack('<6I',mem.read(DATA+336+i*24,24)))) for i in range(count)]
    action=mem.u32(DATA+604);force_world=mem.u32(DATA+608)
    r['force_action']=dict(calls=mem.u32(DATA+600),action=action,world=force_world,
        counter=mem.u32(DATA+612),vtable=mem.u32(DATA+616),multiplayer=mem.u32(DATA+620),node_address=mem.u32(DATA+624))
    if action and force_world==r['world'] and mem.u32(action)==0x82b708 and mem.u32(action+0xf)==r['force_action']['node_address']:
        try:r['force_action']['node']=mem.text(r['force_action']['node_address'])
        except (ValueError,OSError):pass
    r['force_action'].update(seed=mem.u32(DATA+632),context=mem.u32(DATA+636),members=mem.u32(DATA+640),forwarded=mem.u32(DATA+644),qualified=mem.u32(DATA+648),active=mem.u32(DATA+652))
    return r
