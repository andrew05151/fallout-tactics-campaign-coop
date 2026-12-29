"""Private native blue indicator for the other owner's original three soldiers.

Recolors only the existing Actor indicator pass; it does not enable a pass,
change visibility/culling, recolor the main sprite, or modify actor state. The
four finite native rosters are bound to the exact accepted composed core image.
Actual visible behavior requires paired Wine observation, not just this hook.
"""
from functools import lru_cache
import struct

from tools import campaign_unified_sources as source
from tools.campaign_freeport_debrief_patch import assemble

CORE_SHA = '6ed14dda8a70aa0edccf5cc1f78cdc5f627629ee1f69cb179eae065923213d13'
ADDRESS,DATA = 0xd03000,0xd04000
HOOK = 0x5e23d2
DISPLACED = bytes.fromhex('8b8fb3000000')
ROSTERS = ((0x051b0000,0x02930012,0x02900016),
           (0x03cb0000,0x03b90000,0x03e20000),
           (0x03ac0000,0x039a0000,0x03c30000),
           (0x05790000,0x05670000,0x05900000))

ASM = f'''.intel_syntax noprefix
.section .text,"ax"
.global indicator
indicator:
 pushfd
 pushad
 # Native Actor::Render has already qualified this object and computed its
 # optional indicator pass. Original selection/effect priorities remain native.
 cmp dword ptr [0x948000],1
 jne unchanged
 inc dword ptr [{DATA:#x}]
 cmp byte ptr [esp+36+0x5c],1
 jne unchanged
 mov eax,[0x8bc564]
 test eax,eax
 jz unchanged
 cmp byte ptr [eax+0x7c9],1
 jne unchanged
 cmp dword ptr [edi],0x80c1d0
 jne unchanged
 mov eax,[0xd02000]
 cmp eax,3
 ja unchanged
 imul eax,eax,12
 lea esi,[eax+rosters]
 mov eax,[edi+0x146]
 cmp eax,[esi]
 je party_member
 cmp eax,[esi+4]
 je party_member
 cmp eax,[esi+8]
 jne unchanged
party_member:
 mov edx,[edi+0x163]
 cmp edx,1
 je human_owner
 cmp edx,38
 jne unchanged
human_owner:
 # This is the original GetPlayer result already captured by native Render,
 # not the temporarily selected actor or a guessed native network ID.
 mov ecx,[esp+36+0x14]
 test ecx,ecx
 jz unchanged
 cmp dword ptr [ecx],0x80942c
 jne unchanged
 mov ecx,[ecx+0x3b]
 cmp ecx,1
 je local_human
 cmp ecx,38
 jne unchanged
local_human:
 cmp ecx,edx
 je unchanged
 # Native saves/restores Actor palette around this optional pass. Change only
 # the three local RGB words fed to that pass; keep its alpha and native sprite.
 mov dword ptr [esp+36+0x40],0
 mov dword ptr [esp+36+0x44],0x3e99999a
 mov dword ptr [esp+36+0x48],0x3f800000
 inc dword ptr [{DATA+4:#x}]
 mov [{DATA+8:#x}],eax
 mov [{DATA+12:#x}],ecx
unchanged:
 popad
 popfd
 mov ecx,[edi+0xb3]
 jmp {HOOK+len(DISPLACED):#x}
rosters:
 .long '''+','.join(hex(v)for roster in ROSTERS for v in roster)+'\n'


@lru_cache(maxsize=1)
def code():
    machine,symbols = assemble(ASM,ADDRESS,'indicator')
    if len(machine)>4096:
        raise ValueError('Finite native indicator RX page exceeded')
    return machine,symbols


def transform(raw):
    if source.sha(raw)!=CORE_SHA:
        raise ValueError('Exact accepted composed core required')
    p,opt,table = source.pe._headers(raw)
    count = struct.unpack_from('<H',raw,p+6)[0]
    header = table+count*40
    if (header+80>struct.unpack_from('<I',raw,opt+60)[0]
            or raw[header:header+80]!=bytes(80)
            or len(raw)%4096
            or struct.unpack_from('<I',raw,opt+56)[0]>ADDRESS-source.BASE
            or raw[HOOK-source.BASE:HOOK-source.BASE+len(DISPLACED)]!=DISPLACED):
        raise ValueError('Native indicator site, finite allocation and spare headers required')
    machine,_ = code()
    out = bytearray(raw)
    start = len(out)
    out += machine+bytes(8192-len(machine))
    for i,(name,address,size,flags) in enumerate(((b'.owner',ADDRESS,len(machine),0x60000020),
                                                (b'.owdata',DATA,4096,0xc0000040))):
        struct.pack_into('<8sIIIIIIHHI',out,header+i*40,name,size,address-source.BASE,
                         4096,start+i*4096,0,0,0,0,flags)
    struct.pack_into('<H',out,p+6,count+2)
    for field in (4,8):
        struct.pack_into('<I',out,opt+field,struct.unpack_from('<I',out,opt+field)[0]+4096)
    struct.pack_into('<I',out,opt+56,DATA-source.BASE+4096)
    out[HOOK-source.BASE:HOOK-source.BASE+6] = b'\xe9'+struct.pack('<i',ADDRESS-HOOK-5)+b'\x90'
    return bytes(out)
