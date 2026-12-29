"""Refresh the original local world viewport once per qualified Alt edge.

Native03 proves bright native palettes work, but stationary ground sprites stay
cached on both key edges. Use the viewport's original Window redraw method;
never edit entity/world visibility, AI, exploration or simulation fields. Native
cache and visible press/release behavior still require two-Wine qualification.
"""
from functools import lru_cache
import struct
from tools import campaign_friendly_render_visibility as parent
from tools import campaign_alt_highlight as alt
from tools.campaign_freeport_debrief_patch import assemble

pe=parent.pe
SOURCE_SHA='4f80ec3f5529fa53f8d5b8fb51fdb4d86a99b436b983b989042870459b758b02'
ADDRESS,DATA,TICK=0x15e7000,alt.DATA+64,0x4fbf76
REDRAW=0x6c7260


@lru_cache(maxsize=4)
def code(old_tick):
    readable=parent.cache.code()[1]['readable']
    source=f'''.intel_syntax noprefix
.section .text,"ax"
.global tick,refresh
.equ D,{DATA:#x}
tick:
 pushfd
 pushad
 cmp esi,[0x8bc564]
 jne tick_return
 call refresh
tick_return:
 popad
 popfd
 jmp {old_tick:#x}

refresh_body:
 inc dword ptr [D]
 cmp dword ptr [0x948000],1
 jne no
 mov eax,[0xd02000]
 cmp eax,3
 ja no
 shl eax,20
 lea edi,[eax+0x91fd80]
 cmp dword ptr [edi],3
 jne no
 cmp dword ptr [edi+164],3
 jne no
 mov ebp,[0x8bc564]
 cmp ebp,[edi+16]
 jne no
 mov eax,ebp
 mov edx,0x800
 call {readable:#x}
 test eax,eax
 jz no
 cmp byte ptr [ebp+0x7c9],1
 jne no
 cmp byte ptr [ebp+0x60],1
 jne no
 mov ebx,[0x8bc384]
 mov eax,ebx
 mov edx,0x160
 call {readable:#x}
 test eax,eax
 jz no
 cmp dword ptr [ebx],0x801ac8
 jne no
 # Native57: both14 at admission and0 after original Inventory Done are the
 # ordinary world view. Modal inventory/merchant/Recruits/speech stay refused.
 cmp dword ptr [ebx+0x156],0
 je world_mode
 cmp dword ptr [ebx+0x156],14
 jne no
world_mode:
 mov esi,[ebx+0xfe]
 cmp esi,[edi+20]
 jne no
 mov eax,esi
 mov edx,0x24c
 call {readable:#x}
 test eax,eax
 jz no
 cmp dword ptr [esi],0x824ec0
 jne no
 movzx eax,byte ptr [esi+0x10b]
 cmp eax,1
 je local_ok
 cmp eax,38
 jne no
local_ok:
 mov edi,[ebx+0x102]
 mov eax,edi
 mov edx,0x227
 call {readable:#x}
 test eax,eax
 jz no
 cmp dword ptr [edi],0x804570
 jne no
 cmp [edi+0xfa],esi
 jne no
 cmp [edi+0x14],ebx
 jne no
 mov eax,[ebx+0xb7]
 cmp eax,[edi+0xb7]
 jne no
 push eax
 mov edx,0x200
 call {readable:#x}
 pop ecx
 test eax,eax
 jz no
 cmp dword ptr [ecx],0x832878
 jne no
 cmp [ecx+0xb7],ecx
 jne no
 test byte ptr [edi+0xf9],1
 jz no
 mov eax,[edi+0xcb]
 sub eax,[edi+0xc3]
 jle no
 cmp eax,800
 ja no
 mov eax,[edi+0xcf]
 sub eax,[edi+0xc7]
 jle no
 cmp eax,600
 ja no
 mov al,[0x8bdfa4]
 or al,[0x8bdfa5]
 test al,al
 setne al
 movzx eax,al
 cmp ebp,[D+8]
 jne rebound
 cmp ebx,[D+12]
 jne rebound
 cmp edi,[D+16]
 jne rebound
 cmp esi,[D+20]
 jne rebound
 cmp eax,[D+24]
 je no
 jmp changed
rebound:
 mov [D+8],ebp
 mov [D+12],ebx
 mov [D+16],edi
 mov [D+20],esi
 mov dword ptr [D+24],0
 test eax,eax
 jz no
changed:
 mov [D+24],eax
 inc dword ptr [D+4]
 mov ecx,edi
 call {REDRAW:#x}
 mov eax,1
 ret
no:
 xor eax,eax
 ret
'''+parent.runtime.fx_wrapper('refresh','refresh_body')
    machine,h=assemble(source,ADDRESS,'tick')
    if len(machine)>4096:raise ValueError('One bounded local refresh page required')
    return machine,h


def transform(raw):
    if pe.sha(raw)!=SOURCE_SHA:raise ValueError('Exact native-qualified friendly render parent required')
    sections=pe.sections(raw);last=sections[-1]
    _,opt,table=pe.pe._headers(raw)
    if (last.name!='.rtfp' or last.flags!=0x60000020 or last.size!=last.raw_size
            or last.address+last.size!=ADDRESS or last.raw+last.raw_size!=len(raw)
            or struct.unpack_from('<I',raw,opt+56)[0]!=ADDRESS-pe.BASE):
        raise ValueError('Exact final RX tail required')
    at=TICK-pe.BASE
    if raw[at]!=0xe9 or raw[at+5]!=0x90:raise ValueError('Current whole-instruction tick chain required')
    old_tick=TICK+5+struct.unpack_from('<i',raw,at+1)[0]
    if not parent.parent.UI<=old_tick<parent.parent.UI+4096:
        raise ValueError('Current assignment tick must remain predecessor')
    palette=next(s for s in sections if s.address==alt.ADDRESS)
    old=alt.code()[0];new=alt.code(native_palette=True,bright_default=True)[0]
    if (palette.flags!=0x60000020 or palette.raw_size!=4096
            or raw[palette.raw:palette.raw+4096]!=old+bytes(4096-len(old))):
        raise ValueError('Exact unchanged historical Alt page required')
    state=next(s for s in sections if s.address==alt.DATA)
    if state.flags!=0xc0000040 or state.raw_size!=4096 or raw[state.raw:state.raw+4096]!=bytes(4096):
        raise ValueError('Existing zero-initialized local Alt data page required')
    # Exact native viewport constructor/vtable establish parent/client lifetime
    # fields and its original zero-argument thiscall redraw slot+0x0c.
    for address,expected in ((0x47107f,bytes.fromhex('e86cee0200')),
            (0x471088,bytes.fromhex('898602010000')),
            (0x65966a,bytes.fromhex('898efa000000')),
            (0x4a0013,bytes.fromhex('c70670458000')),
            (0x4a0164,bytes.fromhex('e8b7ac1b00')),
            (0x65ae75,bytes.fromhex('e816950800')),
            (0x6c5193,bytes.fromhex('8b4614')),
            (0x6c519a,bytes.fromhex('8b80b70000008986b7000000')),
            (0x725198,bytes.fromhex('89b6b7000000')),
            (0x80457c,struct.pack('<I',REDRAW))):
        if raw[address-pe.BASE:address-pe.BASE+len(expected)]!=expected:
            raise ValueError('Native viewport identity/redraw ABI changed')
    machine,h=code(old_tick);out=bytearray(raw);out+=machine+bytes(4096-len(machine))
    head=table+(len(sections)-1)*40
    for field in (8,16):struct.pack_into('<I',out,head+field,last.size+4096)
    struct.pack_into('<I',out,opt+4,struct.unpack_from('<I',raw,opt+4)[0]+4096)
    struct.pack_into('<I',out,opt+56,ADDRESS-pe.BASE+4096)
    out[palette.raw:palette.raw+4096]=new+bytes(4096-len(new))
    if len(new)>palette.size:struct.pack_into('<I',out,table+sections.index(palette)*40+8,len(new))
    out[at:at+6]=b'\xe9'+struct.pack('<i',h['tick']-TICK-5)+b'\x90'
    hook=dict(address=TICK,bytes=6,previous_bytes=raw[at:at+6].hex(),router=h['tick'],label='local_alt_edge_refresh')
    return bytes(out),dict(parent_sha256=pe.sha(raw),executable_sha256=pe.sha(out),
        helper=ADDRESS,data=DATA,predecessor=old_tick,palette='3,3,.6,1,1',
        limits='Local redraw candidate; stationary press/release and native cache behavior unqualified. '
        'No World/entity visibility, simulation, networking, assignment or publication authority.'),[hook]
