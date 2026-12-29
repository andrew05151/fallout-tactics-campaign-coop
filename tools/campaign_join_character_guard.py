"""Fixed native campaign initialization and live co-op Join character guards."""
import hashlib
import struct
from functools import lru_cache
from tools import campaign_coop_flow as flow
from tools.campaign_freeport_debrief_patch import assemble

PARENT_SHA='37da4a41ee9186afd1368b6e904e1499474163ecfeb2ecad0933cf5007ffda0d'
ADDRESS=0x1609800
DATA=flow.DATA+0x180
CALLBACKS=((0x4a9296,0x4a9da0,'create'),(0x4a93d7,0x4a9fd0,'edit'))
NETWORK_HOOK=0xd0d326
SERVER_HOOK=0x4a9b15
MAX_CLIENTS_HOOK=0x4a9acb
HOOKS=tuple((site,5)for site,_,_ in CALLBACKS)+((NETWORK_HOOK,10),(SERVER_HOOK,5),(MAX_CLIENTS_HOOK,6))
# Native configuration serializer offsets from Config8bd998. The native Host
# copies Config+28..7f to Server+31..88 at4a9b02..13. Individual-turn fields
# +4e/+4f and match-duration +5c are deliberately outside this fixed policy.
POLICY=((0x30,4,1),(0x38,4,2),(0x4d,1,0),(0x53,4,0),
        (0x57,4,6),(0x5b,1,0),(0x70,1,1),(0x71,1,0),(0x76,1,0))


@lru_cache(maxsize=8)
def code(address=ADDRESS, data=DATA):
    bodies=[]
    for n,(_,target,name) in enumerate(CALLBACKS):
        bodies.append(f'''
{name}:
 pushfd
 cmp dword ptr [0x948000],1
 jne {name}_original
 cmp dword ptr [{flow.DATA+4:#x}],3
 jne {name}_original
 cmp ecx,[{flow.DATA+12:#x}]
 jne {name}_original
 cmp dword ptr [ecx],0x805228
 jne {name}_original
 cmp byte ptr [ecx+0xf8],1
 jne {name}_original
 inc dword ptr [{data+n*4:#x}]
 popfd
 ret 4
{name}_original:
 popfd
 jmp {target:#x}
''')
    native_global=''.join(f' mov {"byte"if size==1 else "dword"} ptr [{0x8bd998+offset:#x}],{value}\n'
                          for offset,size,value in POLICY)
    native_server=''.join(f' mov {"byte"if size==1 else "dword"} ptr [eax+{offset+9:#x}],{value}\n'
                          for offset,size,value in POLICY)
    bodies.append(f'''
network:
 pushfd
 cmp dword ptr [0x948000],1
 jne network_original
{native_global}
 mov dword ptr [0x8bd9b5],2
 inc dword ptr [{data+8:#x}]
network_original:
 popfd
 mov dword ptr [{flow.DATA+12:#x}],0
 jmp {NETWORK_HOOK+10:#x}
server:
 pushfd
 cmp dword ptr [0x948000],1
 jne server_original
 cmp dword ptr [eax],0x825260
 jne server_original
{native_server}
 inc dword ptr [{data+12:#x}]
server_original:
 popfd
 mov ecx,eax
 mov dword ptr [ebp-0x20],eax
 jmp {SERVER_HOOK+5:#x}
max_clients:
 pushfd
 cmp dword ptr [0x948000],1
 jne max_clients_original
 mov eax,2
 inc dword ptr [{data+16:#x}]
max_clients_original:
 popfd
 mov ecx,[ebx+0x100]
 jmp {MAX_CLIENTS_HOOK+6:#x}
''')
    return assemble('.intel_syntax noprefix\n.section .text,"ax"\n.global create,edit,network,server,max_clients\n'+''.join(bodies),address,'create')


def overlay(raw):
    if hashlib.sha256(raw).hexdigest()!=PARENT_SHA:raise ValueError('Exact prior accepted campaign image required')
    machine,symbols=code();out=bytearray(raw)
    if len(machine)>1024:raise ValueError('Bounded existing RX padding required')
    at=flow.offset(raw,ADDRESS,1024)
    if raw[at:at+1024]!=bytes(1024):raise ValueError('Unused existing RX padding required')
    if raw[flow.offset(raw,DATA,20):flow.offset(raw,DATA,20)+20]!=bytes(20):raise ValueError('Unused private diagnostic words required')
    out[at:at+len(machine)]=machine
    for site,target,name in CALLBACKS:
        at=flow.offset(raw,site,5)
        if raw[at:at+5]!=b'\xbf'+struct.pack('<I',target):raise ValueError('Exact native browser callback required')
        out[at:at+5]=b'\xbf'+struct.pack('<I',symbols[name])
    seams=((NETWORK_HOOK,bytes.fromhex('c7050ce0d00000000000'),'network'),
           (SERVER_HOOK,bytes.fromhex('8bc88945e0'),'server'),
           (MAX_CLIENTS_HOOK,bytes.fromhex('8b8b00010000'),'max_clients'))
    for site,expected,name in seams:
        at=flow.offset(raw,site,len(expected))
        if raw[at:at+len(expected)]!=expected:raise ValueError('Exact native co-op initialization seam required')
        out[at:at+len(expected)]=b'\xe9'+struct.pack('<i',symbols[name]-site-5)+b'\x90'*(len(expected)-5)
    return bytes(out),dict(parent_sha256=PARENT_SHA,address=ADDRESS,bytes=len(machine),symbols=symbols,
                          scope='Co-op network initialization and native Host Server creation use fixed campaign settings; live co-op Join suppresses Create/Edit; SP and competitive forward unchanged')
