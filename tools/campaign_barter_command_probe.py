"""ONE-SHOT diagnostic: does native command19 reach peers during shared pause?

The genuine Octavius Barter button submits one original command with a null
target/item, then leaves the original conversation open. No barter mode, Offer,
inventory operation, theft bypass, new transport or save publication is added.
Native command admission/rejection is preserved. This is not a barter fix.
"""
from functools import lru_cache
import struct
from tools import campaign_bunker_presentation as previous
base_transform=previous.transform

ADDRESS=previous.HELPER+0x800
STATE=previous.DATA+512
HOOKS=((0x4cfea0,bytes.fromhex('a164c58b00'),'enable'),
       (0x4d0000,bytes.fromhex('668b8100010000'),'request'),
       (0x634880,bytes.fromhex('515355568bf1'),'enqueue'),
       (0x5747e0,bytes.fromhex('6aff680e507d00'),'dispatch'))


def assembly(spec):
    previous.validate(spec);_,h=previous.helper_code(spec)
    guest=spec.guest_slot<<16
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global enable,request,enqueue,dispatch
.equ D,{previous.DATA:#x}
.equ P,{STATE:#x}
enable:
 pushfd
 pushad
 cmp dword ptr [D],1
 jne enable_original
 cmp dword ptr [D+172],1
 jne enable_original
 cmp dword ptr [D+16],{previous.NPC:#x}
 jne enable_original
 call {h['context']}
 test eax,eax
 jz enable_original
 call {h['members']}
 test eax,eax
 jz enable_original
 popad
 popfd
 mov eax,[0x8bc564]
 jmp 0x4cfeaf
enable_original:
 popad
 popfd
 mov eax,[0x8bc564]
 jmp 0x4cfea5

request:
 pushfd
 pushad
 mov eax,[0x8bc564]
 test eax,eax
 jz request_original
 cmp byte ptr [eax+0x7c9],1
 jne request_original
 cmp dword ptr [D],2
 jne request_blocked
 cmp dword ptr [D+88],1
 jne request_blocked
 cmp dword ptr [D+172],1
 jne request_blocked
 cmp dword ptr [D+176],19
 jne request_blocked
 cmp dword ptr [D+12],{guest:#x}
 jne request_blocked
 cmp dword ptr [D+16],{previous.NPC:#x}
 jne request_blocked
 call {h['context']}
 test eax,eax
 jz request_blocked
 call {h['members']}
 test eax,eax
 jz request_blocked
 mov eax,[D+160]
 cmp eax,[0x91fd94]
 jne request_blocked
 mov esi,[esp+24]
 cmp esi,[D+36]
 jne request_blocked
 mov eax,esi
 mov edx,0x108
 call {h['readable']}
 test eax,eax
 jz request_blocked
 cmp dword ptr [esi],0x807d2c
 jne request_blocked
 cmp dword ptr [esi+0x100],{guest:#x}
 jne request_blocked
 cmp dword ptr [esi+0x104],{previous.NPC:#x}
 jne request_blocked
 mov eax,[0x8bc564]
 mov ebx,[eax+0x743]
 cmp word ptr [ebx+96*8+6],20
 jne request_blocked
 mov esi,[ebx+96*8]
 mov eax,esi
 mov edx,0x1057
 call {h['readable']}
 test eax,eax
 jz request_blocked
 cmp dword ptr [esi],0x80c1d0
 jne request_blocked
 cmp dword ptr [esi+0x146],{previous.NPC:#x}
 jne request_blocked
 cmp dword ptr [esi+0x163],3
 jne request_blocked
 cmp dword ptr [esi+0x281],0
 jle request_blocked
 cmp byte ptr [esi+0x1055],1
 jne request_blocked
 cmp byte ptr [esi+0x1056],1
 jne request_blocked
 cmp dword ptr [P],0
 jne requested
 mov dword ptr [P],1
 mov eax,[0x8bc564]
 mov eax,[eax+0x2eb]
 mov [P+4],eax
 sub esp,12
 mov dword ptr [esp],{guest:#x}
 mov dword ptr [esp+4],0
 mov dword ptr [esp+8],0
 mov ebx,esp
 push 1
 lea eax,[ebx+8]
 push eax
 lea eax,[ebx+4]
 push eax
 push ebx
 mov ecx,[D+160]
 call 0x6318c0
 add esp,12
requested:
 popad
 popfd
 ret 4
request_blocked:
 popad
 popfd
 ret 4
request_original:
 popad
 popfd
 .byte 0x66,0x8b,0x81,0x00,0x01,0x00,0x00
 jmp 0x4d0007

enqueue:
 pushfd
 pushad
 mov eax,[esp+24]
 cmp eax,[D+160]
 jne enqueue_original
 mov eax,[esp+40]
 cmp dword ptr [eax],{guest:#x}
 jne enqueue_original
 mov eax,[esp+44]
 call probe_packet
 test eax,eax
 jz enqueue_original
 cmp dword ptr [P+8],32
 jae enqueue_original
 inc dword ptr [P+8]
enqueue_original:
 popad
 popfd
 .byte 0x51,0x53,0x55,0x56,0x8b,0xf1
 jmp 0x634886

dispatch:
 pushfd
 pushad
 mov edx,[esp+24]
 cmp dword ptr [edx],0x80c1d0
 jne dispatch_original
 cmp dword ptr [edx+0x146],{guest:#x}
 jne dispatch_original
 cmp dword ptr [edx+0x163],38
 jne dispatch_original
 mov eax,[0x8bc564]
 cmp eax,[D+4]
 jne dispatch_original
 mov eax,[esp+40]
 call probe_packet
 test eax,eax
 jz dispatch_original
 cmp dword ptr [P+12],32
 jae dispatch_original
 inc dword ptr [P+12]
 mov eax,[0x8bc564]
 mov eax,[eax+0x2eb]
 mov [P+16],eax
 mov eax,[D+88]
 mov [P+20],eax
dispatch_original:
 popad
 popfd
 .byte 0x6a,0xff,0x68,0x0e,0x50,0x7d,0x00
 jmp 0x5747e7

probe_packet:
 cmp byte ptr [eax],0x19
 jne packet_bad
 cmp dword ptr [eax+3],0
 jne packet_bad
 cmp dword ptr [eax+0x13],0
 jne packet_bad
 mov eax,[eax+0x17]
 shr eax,3
 cmp eax,1
 jne packet_bad
 mov eax,1
 ret
packet_bad:
 xor eax,eax
 ret
'''


@lru_cache(maxsize=2)
def code(spec):
    machine,symbols=previous.emitter.assemble(assembly(spec),ADDRESS,'enable')
    if len(machine)>0x800:raise ValueError('Finite native command probe helper space exceeded')
    return machine,symbols


def transform(raw,*,profile):
    out=bytearray(base_transform(raw,profile=profile))
    machine,symbols=code(profile)
    offset=previous.HELPER_RAW+0x800
    if (len(previous.helper_code(profile)[0])>0x800 or
            out[offset:offset+len(machine)]!=bytes(len(machine))):
        raise ValueError('Unused bounded Bunker RX helper tail required')
    data=previous.DATA_RAW+STATE-previous.DATA
    if out[data:data+24]!=bytes(24):raise ValueError('Unused native probe state required')
    for at,old,label in HOOKS:
        pos=at-0x400000
        if out[pos:pos+len(old)]!=old:raise ValueError('Exact original command-probe hook required')
        out[pos:pos+len(old)]=b'\xe9'+struct.pack('<i',symbols[label]-at-5)+b'\x90'*(len(old)-5)
    out[offset:offset+len(machine)]=machine
    _,_,table=previous.original._headers(out)
    struct.pack_into('<I',out,table+9*40+8,0x800+len(machine))
    return bytes(out)


def snapshot(mem):
    values=list(struct.unpack('<6I',mem.read(STATE,24)))
    return dict(zip(('requested','send_counter','enqueue_entries','actor_dispatch_entries',
                     'dispatch_counter','pause_lease_at_dispatch'),values))
