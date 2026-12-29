"""Local renderer visibility for current admitted human-roster Actors only.

Native53 proved the empty guest's partner is missing with render bit0x10 clear.
Change the renderer's local visibility result, leaving World::visibility, AI,
explored-map data, packet class flags and Actor always-visible bit untouched.
Existing native fade/flag/sprite/depth behavior still executes. Pending native
force-visible promotion is left entirely to the original query path.

Includes the already tested local Insert indicator toggle, default on. No Alt
palette change, campaign publisher, networking or ownership modification.
"""
from functools import lru_cache
import struct

from tools import campaign_recruits_natural_assignment as parent
from tools import campaign_visual_qol as visual
from tools.campaign_freeport_debrief_patch import assemble

pe=parent.pe
cache=parent.view.cache
runtime=parent.natural.runtime
SOURCE_SHA='fba97fe371fbe6e249860af3bb1a7df0a94b0e2a4a36d7e2e476805040cc31ae'
ADDRESS=0x15e6000
DATA=visual.indicator.DATA+32
HOOK=0x6e596d
ORIGINAL=bytes.fromhex('f686b200000008')


@lru_cache(maxsize=1)
def code():
    readable=cache.code()[1]['readable']
    source=f'''.intel_syntax noprefix
.section .text,"ax"
.global visibility
.equ D,{DATA:#x}

visibility:
 pushfd
 pushad
 # ESI is an existing native render entity, already dereferenced by the caller.
 cmp dword ptr [0x948000],1
 jne original
 cmp dword ptr [esi],0x80c1d0
 jne original
 mov eax,[esi+0x163]
 cmp eax,1
 je human
 cmp eax,38
 jne original
human:
 # Preserve the native query's unconditional suppression before fog/LOS.
 # Its higher-level meaning is not assumed; any nonzero byte stays native.
 cmp byte ptr [esi+0x16c],0
 jne original
 # Native state1 can promote pending bit4 to bit8. Do not cause that promotion.
 test byte ptr [esi+0xb2],0x0c
 jnz original
 inc dword ptr [D]
 call eligible
 test eax,eax
 jz original
 inc dword ptr [D+4]
 mov eax,[esi+0x146]
 mov [D+8],eax
 mov eax,[esi+0x163]
 mov [D+12],eax
 mov eax,[0x8bc564]
 mov [D+16],eax
 popad
 popfd
 mov edx,1
 jmp 0x6e5999
original:
 popad
 popfd
 test byte ptr [esi+0xb2],8
 jmp {HOOK+len(ORIGINAL):#x}

eligible_body:
 mov ebx,esi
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
 mov eax,[0x8bc384]
 mov edx,0x160
 call {readable:#x}
 test eax,eax
 jz no
 mov eax,[0x8bc384]
 mov eax,[eax+0xfe]
 cmp eax,[edi+20]
 jne no
 mov edx,0x24c
 call {readable:#x}
 test eax,eax
 jz no
 mov eax,[edi+20]
 cmp dword ptr [eax],0x824ec0
 jne no
 movzx eax,byte ptr [eax+0x10b]
 cmp eax,1
 je client_ok
 cmp eax,38
 jne no
client_ok:
 # Rebind native fullID, generation and pointer to the CURRENT World registry.
 mov esi,[ebp+0x743]
 mov ecx,[ebp+0x747]
 sub ecx,esi
 jbe no
 cmp ecx,8192*8
 ja no
 test ecx,7
 jnz no
 mov eax,esi
 mov edx,ecx
 call {readable:#x}
 test eax,eax
 jz no
 mov edx,[ebx+0x146]
 mov eax,edx
 shr eax,16
 test eax,eax
 jz no
 cmp eax,8192
 jae no
 cmp word ptr [ebx+4],ax
 jne no
 lea edi,[esi+eax*8]
 lea eax,[edi+8]
 cmp eax,[ebp+0x747]
 ja no
 cmp word ptr [edi+6],dx
 jne no
 cmp [edi],ebx
 jne no
 # Native Player array and both bounded human rosters; no fixed Actor IDs.
 mov edi,[ebp+0x733]
 mov edx,[ebp+0x737]
 sub edx,edi
 cmp edx,39*349
 jne no
 mov eax,edi
 call {readable:#x}
 test eax,eax
 jz no
 mov eax,[edi+349+0x4f]
 cmp eax,6
 ja no
 mov ecx,[edi+38*349+0x4f]
 cmp ecx,6
 ja no
 add eax,ecx
 dec eax
 cmp eax,5
 ja no
 mov eax,[ebx+0x163]
 imul eax,eax,349
 add edi,eax
 cmp dword ptr [edi],0x80942c
 jne no
 cmp dword ptr [edi+0x159],2
 jne no
 cmp byte ptr [edi+4],1
 jne no
 cmp byte ptr [edi+8],0
 jne no
 cmp byte ptr [edi+0x12c],1
 jne no
 mov ecx,[edi+0x4f]
 test ecx,ecx
 jz no
 mov edi,[edi+0x4b]
 mov eax,edi
 mov edx,8
 call {readable:#x}
 test eax,eax
 jz no
 mov esi,[edi]
 mov ebp,edi
 xor edx,edx
node:
 cmp esi,edi
 je no
 push edx
 mov eax,esi
 mov edx,12
 call {readable:#x}
 pop edx
 test eax,eax
 jz no
 cmp [esi+4],ebp
 jne no
 mov eax,[ebx+0x146]
 cmp eax,[esi+8]
 jne next
 inc edx
next:
 mov ebp,esi
 mov esi,[esi]
 loop node
 cmp esi,edi
 jne no
 cmp [edi+4],ebp
 jne no
 cmp edx,1
 jne no
 mov eax,1
 ret
no:
 xor eax,eax
 ret
'''
    source+=runtime.fx_wrapper('eligible','eligible_body')
    machine,h=assemble(source,ADDRESS,'visibility')
    if len(machine)>4096:raise ValueError('Finite renderer helper page required')
    return machine,h


def transform(raw):
    if pe.sha(raw)!=SOURCE_SHA:raise ValueError('Exact reviewed natural assignment image required')
    sections=pe.sections(raw);last=sections[-1]
    _,opt,table=pe.pe._headers(raw)
    if (last.name!='.rtfp' or last.flags!=0x60000020 or last.size!=last.raw_size
            or last.address+last.size!=ADDRESS or last.raw+last.raw_size!=len(raw)
            or struct.unpack_from('<I',raw,opt+56)[0]!=ADDRESS-pe.BASE):
        raise ValueError('Exact final RX tail required')
    at=HOOK-pe.BASE
    if raw[at:at+9]!=ORIGINAL+b'\x75\x23':
        raise ValueError('Exact native renderer visibility test and branch required')
    # Readability helper is the existing immutable cache helper, not an emitter
    # whose new symbol addresses may silently refer to old code in this image.
    cached=next(s for s in sections if s.address==cache.ADDRESS)
    body=cache.code()[0]
    if raw[cached.raw:cached.raw+4096]!=body+bytes(4096-len(body)):
        raise ValueError('Exact inherited readability helper required')
    state=next(s for s in sections if s.address==visual.indicator.DATA)
    if (state.flags!=0xc0000040 or state.raw_size!=4096
            or raw[state.raw:state.raw+state.raw_size]!=bytes(state.raw_size)):
        raise ValueError('Isolated initially zeroed local indicator state required')
    indicator=next(s for s in sections if s.address==visual.indicator.ADDRESS)
    old=visual.indicator.code()[0];new=visual.indicator_code()[0]
    if (indicator.flags!=0x60000020 or indicator.raw_size!=4096
            or raw[indicator.raw:indicator.raw+4096]!=old+bytes(4096-len(old))):
        raise ValueError('Exact inherited indicator page required')
    machine,h=code();out=bytearray(raw)
    out+=machine+bytes(4096-len(machine))
    head=table+(len(sections)-1)*40
    for field in (8,16):struct.pack_into('<I',out,head+field,last.size+4096)
    struct.pack_into('<I',out,opt+4,struct.unpack_from('<I',raw,opt+4)[0]+4096)
    struct.pack_into('<I',out,opt+56,ADDRESS-pe.BASE+4096)
    out[indicator.raw:indicator.raw+4096]=new+bytes(4096-len(new))
    if len(new)>indicator.size:
        struct.pack_into('<I',out,table+sections.index(indicator)*40+8,len(new))
    out[at:at+7]=b'\xe9'+struct.pack('<i',h['visibility']-HOOK-5)+b'\x90\x90'
    hook=dict(address=HOOK,bytes=7,previous_bytes=ORIGINAL.hex(),router=h['visibility'],
              label='current_human_render_visibility')
    return bytes(out),dict(parent_sha256=pe.sha(raw),executable_sha256=pe.sha(out),
        helper=ADDRESS,data=DATA,hooks=[hook],indicator_default_on=True,
        indicator_toggle=visual.DISABLED,indicator_previous=visual.PREVIOUS_KEY,
        limits='Local native renderer state only; no native acceptance yet. Native suppression '
        'byte16c and pending bit4/bit8 '
        'entities retain original behavior. Enemy/fog/minimap/AI and geometry checks remain '
        'native gates. Existing assignment diagnostic and publisher limits remain.'),[hook]
