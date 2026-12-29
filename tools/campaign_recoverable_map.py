"""Pre-commit first-M1 map admission guard; native retry acceptance is separate."""
from tools.campaign_freeport_debrief_patch import assemble
import hashlib
import struct

HOOK = 0x6b6580
ORIGINAL = 0x1560558
DATA = 0x1561050
PATH = 'campaigns/missions/core/bunker01.mis'
PARENT_SHA='d985419234f535e5161c269ac1651d36a0a271d2d3b00bc009816cac0dd3ae6c'


def snapshot(mem):
    values=struct.unpack('<3I',mem.read(DATA,12))
    result=dict(zip(('refusals','reason','requested_mode'),values))
    result['reason_name']={0:'none',1:'unsupported_native_mode',2:'unsupported_destination',
                           3:'departure_not_ready',4:'unsupported_bunker_destination'}.get(values[1],'unknown')
    return result


def code(address, readable, *, original=ORIGINAL, data=DATA):
    text = f'''.intel_syntax noprefix
.section .text,"ax"
.global admission,check_host,release_string
.equ A,0x1561000
.equ F,0xd0e000
.equ T,0x91f0a0
.equ D,{data:#x}
admission:
 pushfd
 pushad
 mov ebp,esp
 sub esp,544
 and esp,-16
 fxsave [esp]
 fninit
 fldcw [esp]
 cld
 call check_host
 test eax,eax
 jnz refused
 fxrstor [esp]
 mov esp,ebp
 popad
 popfd
 jmp {original:#x}
refused:
 fxrstor [esp]
 mov esp,ebp
 popad
 popfd
 mov al,1
 ret 8

# EBP is the wrapper's saved-register frame. Native arguments remain at+40/+44.
# Return1 only after an exact currently live completed-M1 Host map lease.
check_host:
 cmp dword ptr [0x948000],1
 jne forward
 cmp dword ptr [0xd02000],0
 jne forward
 cmp dword ptr [A],2
 jne forward
 cmp dword ptr [A+4],1
 jne forward
 cmp ecx,[A+12]
 jne forward
 mov esi,ecx
 mov eax,esi
 mov edx,0x1f5
 call {readable:#x}
 test eax,eax
 jz forward
 cmp dword ptr [esi],0x82d2a8
 jne forward
 mov eax,[esi+0x1f1]
 cmp eax,[A+16]
 jne forward
 mov edx,0x18f
 call {readable:#x}
 test eax,eax
 jz forward
 mov eax,[A+16]
 cmp dword ptr [eax],0x82db04
 jne forward
 cmp dword ptr [T],3
 jne forward
 cmp dword ptr [T+8],2
 jne forward
 cmp dword ptr [T+88],1
 jne forward
 mov eax,[0x8bc564]
 cmp eax,[A+28]
 jne forward
 cmp eax,[T+4]
 jne forward
 mov eax,[F+16]
 cmp eax,[A+8]
 jne forward
 mov edx,0x255
 call {readable:#x}
 test eax,eax
 jz forward
 mov edi,[A+8]
 cmp dword ptr [edi],0x824ec0
 jne forward
 cmp dword ptr [edi+9],0x824d34
 jne forward
 cmp byte ptr [edi+0x10b],1
 jne forward
 cmp word ptr [edi+0x138],1
 jne forward
 mov eax,[edi+0x248]
 cmp eax,[A+24]
 jne forward
 cmp eax,[F+104]
 jne forward
 mov edx,0xfb
 call {readable:#x}
 test eax,eax
 jz forward
 mov eax,[A+24]
 cmp dword ptr [eax],0x825260
 jne forward
 mov eax,[0x8bc384]
 mov edx,0x140
 call {readable:#x}
 test eax,eax
 jz forward
 mov eax,[0x8bc384]
 cmp dword ptr [eax],0x801ac8
 jne forward
 cmp edi,[eax+0xfe]
 jne forward
 mov eax,[0x8bdd2c]
 mov edx,0x251
 call {readable:#x}
 test eax,eax
 jz forward
 mov eax,[0x8bdd2c]
 cmp dword ptr [eax+0x14],0
 jne forward
 cmp byte ptr [eax+0x47],0
 jne forward

 mov eax,[ebp+44]
 cmp eax,1
 jne bad_mode
 mov eax,[ebp+40]
 mov edx,4
 call {readable:#x}
 test eax,eax
 jz bad_path
 mov eax,[ebp+40]
 mov edi,[eax]
 mov eax,edi
 sub eax,4
 mov edx,{4+2*(len(PATH)+1)}
 call {readable:#x}
 test eax,eax
 jz bad_path
 cmp dword ptr [edi-4],{len(PATH)}
 jne bad_path
 mov esi,offset supported_path
 mov ecx,{len(PATH)+1}
 repe cmpsw
 jne bad_path
 jmp forward
bad_mode:
 mov edx,1
 jmp show_refusal
bad_path:
 mov edx,2
show_refusal:
 inc dword ptr [D]
 mov [D+4],edx
 mov eax,[ebp+44]
 mov [D+8],eax
 mov esi,[A+12]
 # Exact existing native lifecycle/Load message construction and ownership.
 sub esp,12
 mov dword ptr [esp],0
 mov dword ptr [esp+4],0
 push dword ptr [0x82ea44]
 push offset refusal_text
 lea ecx,[esp+16]
 call 0x6c8bf0
 mov eax,esp
 push eax
 push 4
 lea eax,[esp+16]
 push eax
 push esi
 call 0x65f900
 add esp,16
 lea ecx,[esp+8]
 call release_string
 add esp,12
 mov eax,1
 ret
forward:
 xor eax,eax
 ret
release_string:
 mov eax,[ecx]
 test eax,eax
 jz string_done
 mov dword ptr [ecx],0
 sub eax,12
 dec dword ptr [eax]
 jnz string_done
 push eax
 call 0x6c4e50
 add esp,4
string_done:
 ret
supported_path:
 .byte {','.join(map(str,(PATH+chr(0)).encode('utf-16-le')))}
refusal_text:
 .asciz "This destination is not supported in co-op. Your completed mission is preserved. Choose Bunker Alpha to continue."
'''
    machine, symbols = assemble(text, address, 'admission')
    if len(machine)>4096:
        raise ValueError('Bounded first-M1 admission helper required')
    return machine, symbols, text


def overlay(raw):
    """Compose only the pinned inherited hook and a bounded RX tail."""
    from tools import campaign_fidelity_alpha as current
    if hashlib.sha256(raw).hexdigest()!=PARENT_SHA:
        raise ValueError('Exact accepted C090 parent required')
    pe=current.session.lifecycle.survivor.layout
    meta=pe.inspect(raw);last=meta['sections'][-1]
    address=0x400000+meta['size_of_image']
    if (address!=0x160c000 or last['raw']+last['raw_size']!=len(raw)
            or last['flags']&0xe0000020!=0x60000020):
        raise ValueError('Exact gap-free executable tail required')
    pos=current.session.lifecycle.offset
    at=pos(raw,HOOK,6)
    previous=b'\xe9'+struct.pack('<i',ORIGINAL-HOOK-5)+b'\x90'
    if raw[at:at+6]!=previous:
        raise ValueError('Exact inherited map admission router required')
    dpos=pos(raw,DATA,12)
    if raw[dpos:dpos+12]!=bytes(12):
        raise ValueError('Existing owned map scratch must be initially zero')
    readable=current.alt.parent.cache.code()[1]['readable']
    machine,symbols,_=code(address,readable)
    out=bytearray(raw);out+=machine+bytes(4096-len(machine))
    for field in (8,16):struct.pack_into('<I',out,last['header']+field,last['raw_size']+4096)
    optional=struct.unpack_from('<I',raw,60)[0]+24
    for field in (4,56):struct.pack_into('<I',out,optional+field,struct.unpack_from('<I',raw,optional+field)[0]+4096)
    out[at:at+6]=b'\xe9'+struct.pack('<i',symbols['admission']-HOOK-5)+b'\x90'
    result=bytes(out);pe.inspect(result)
    return result,dict(parent_sha256=PARENT_SHA,image_sha256=hashlib.sha256(result).hexdigest(),
        address=address,bytes=len(machine),data=DATA,readable=readable,symbols=symbols,
        previous_hook=previous.hex(),limits='Native visible refusal and legitimate Bunker retry acceptance remain required')
