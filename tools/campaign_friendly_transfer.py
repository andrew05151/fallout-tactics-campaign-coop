"""Private M1 / saved-Freeport original-squad item sharing before the native theft roll.

Only the exact initialized original3/two-connected-player campaign qualifies.
Shared-squad inventory access is the explicit policy of this private test profile;
there is no per-transaction consent UI. NPCs, outsiders, corpses and SP retain the
native path. Original capacity, item removal/addition and rollback stay native.
"""
from functools import lru_cache
import struct
from tools import campaign_repeated_presentation as previous
ADDRESS,DATA=previous.ADDRESS,previous.DATA
HOOK=0x5599ed
DISPLACED=bytes.fromhex('8b088b01ff907c050000')


def assembly(spec=None):
    mission1=spec is None
    b=previous.previous.binding(spec,mission1)
    s=previous.assembly(spec,mission1=mission1);h=b['helpers']
    hosts=sorted(ident for ident,owner in b['actors'] if owner==1)
    guests=[ident for ident,owner in b['actors'] if owner==38]
    if len(hosts)!=2 or len(guests)!=1:raise ValueError('Exact two-host/one-guest original trio required')
    extra=f'''
transfer_gate:
 pushfd
 pushad
 inc dword ptr [D+1024]
 call {h['context']:#x}
 test eax,eax
 jz transfer_original
 mov eax,[0x8bc564]
 cmp byte ptr [eax+0x7c9],1
 jne transfer_original
 call {h['members']:#x}
 test eax,eax
 jz transfer_original
 mov eax,[esp+8]
 call transfer_member
 test eax,eax
 jz transfer_original
 mov eax,[esp+28]
 mov edx,8
 call {h['readable']:#x}
 test eax,eax
 jz transfer_original
 mov eax,[esp+28]
 mov eax,[eax]
 cmp eax,[esp+8]
 je transfer_original
 call transfer_member
 test eax,eax
 jz transfer_original
 mov eax,[esp+28]
 mov ecx,[eax]
 mov edx,[ecx+0x146]
 mov ebx,edx
 shr ebx,16
 mov esi,[0x8bc564]
 mov esi,[esi+0x743]
 lea esi,[esi+ebx*8]
 cmp esi,eax
 jne transfer_original
 cmp word ptr [esi+6],dx
 jne transfer_original
 mov [D+1032],edx
 mov eax,[esp+8]
 mov eax,[eax+0x146]
 mov [D+1028],eax
 inc dword ptr [D+1036]
 popad
 popfd
 # Original equal-owner success entry expects AX slot and DX generation.
 mov ecx,[eax]
 mov edx,[ecx+0x146]
 mov eax,edx
 shr eax,16
 and edx,0xffff
 jmp 0x55a3e1
transfer_original:
 popad
 popfd
 mov ecx,[eax]
 mov eax,[ecx]
 call [eax+0x57c]
 jmp 0x5599f7

transfer_member:
 mov esi,eax
 mov edx,0x285
 call {h['readable']:#x}
 test eax,eax
 jz transfer_bad
 cmp dword ptr [esi],0x80c1d0
 jne transfer_bad
 cmp dword ptr [esi+0x281],0
 jle transfer_bad
 mov ecx,[esi+0x146]
 mov edx,1
 cmp ecx,{hosts[0]:#x}
 je transfer_owner
 cmp ecx,{hosts[1]:#x}
 je transfer_owner
 mov edx,38
 cmp ecx,{guests[0]:#x}
 jne transfer_bad
transfer_owner:
 cmp dword ptr [esi+0x163],edx
 jne transfer_bad
 mov ebx,[0x8bc564]
 mov ebx,[ebx+0x743]
 mov edi,ecx
 shr edi,16
 cmp word ptr [ebx+edi*8+6],cx
 jne transfer_bad
 cmp dword ptr [ebx+edi*8],esi
 jne transfer_bad
 mov eax,1
 ret
transfer_bad:
 xor eax,eax
 ret
'''
    if not mission1:return s+extra
    if s.count('.org 0xe00')!=1:raise ValueError('Exact M1 guard boundary required')
    return s.replace('.org 0xe00',extra+'\n.org 0xe00',1)


@lru_cache(maxsize=4)
def code(spec=None):return previous.close.previous.previous.previous.assemble(assembly(spec),ADDRESS,'gate')


def transform(raw,*,profile=None,stack_observer=False):
    mission1=profile is None
    out=bytearray(previous.transform(raw,profile=profile,stack_observer=stack_observer));machine,symbols=code(profile);_,old=previous.code(profile,mission1=mission1)
    if len(machine)>4096:raise ValueError('Finite shared presentation/transfer page exceeded')
    for at,n,label in ((0x477131,6,'gate'),(0x47723b,5,'returned'),(0x4fbf76,6,'tick'),(0x638bb5,5,'provider_poll'),(0x4cffd0,9,'done_gate')):
        offset=at-0x400000;opcode=b'\xe8' if label=='provider_poll' else b'\xe9'
        expected=opcode+struct.pack('<i',old[label]-at-5)+b'\x90'*(n-5)
        if out[offset:offset+n]!=expected:raise ValueError('Exact prior story hook required')
        out[offset:offset+n]=opcode+struct.pack('<i',symbols[label]-at-5)+b'\x90'*(n-5)
    at=HOOK;offset=at-0x400000
    if out[offset:offset+len(DISPLACED)]!=DISPLACED:raise ValueError('Exact native pre-theft target resolution required')
    out[offset:offset+len(DISPLACED)]=b'\xe9'+struct.pack('<i',symbols['transfer_gate']-at-5)+b'\x90'*(len(DISPLACED)-5)
    raw_at=previous.image_previous.RAW_OFFSET if mission1 else previous.previous.RAW_OFFSET
    data_at=previous.image_previous.DATA_RAW if mission1 else previous.previous.DATA_RAW
    out[raw_at:data_at]=machine+bytes(4096-len(machine))
    _,_,table=previous.image_previous.previous.previous._headers(out)
    struct.pack_into('<I',out,table+(9 if mission1 else 13)*40+8,len(machine))
    return bytes(out)


def snapshot(mem):
    return dict(calls=mem.u32(DATA+1024),last_actor=mem.u32(DATA+1028),last_target=mem.u32(DATA+1032),shared_bypasses=mem.u32(DATA+1036),limits='Explicit private original3 sharing policy; native outcome/inventory must be checked separately; no atomic peer comparison.')
