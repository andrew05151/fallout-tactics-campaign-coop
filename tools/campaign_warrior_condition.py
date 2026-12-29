"""Evaluate a derived Warrior selector without changing original entity tags."""
import struct

from tools import campaign_capture_size as parent
from tools import campaign_runtime_roster as roster
from tools.campaign_freeport_debrief_patch import assemble
from tools.campaign_warrior import SELECTOR_PREFIX


SITE = 0x691bf0
ORIGINAL = bytes.fromhex('6aff68fce27e00')
ALIVE = 0x56df50
WORLD = 0x8bc564
MAP_CONTEXT = 0xd02000
COOP_ACTIVE = 0x948000
ADDRESS = 0x161dc00
IMAGE_SHA = 'f875e8c42a6eec8d4d3f682df325ddf804cb26d075e076044b99dbaf325580ad'


def code(address=ADDRESS, *, resolve=None, readable=None, alive=ALIVE,
         original=SITE+len(ORIGINAL)):
    """Use the shared full-ID resolver and the stock Warrior Alive predicate."""
    _, symbols = roster.code()
    resolve = symbols['resolve_any'] if resolve is None else resolve
    readable = symbols['readable'] if readable is None else readable
    prefix = ','.join(map(str,SELECTOR_PREFIX.encode('utf-16-le')))
    length = len(SELECTOR_PREFIX)+8
    return assemble(f'''.intel_syntax noprefix
.section .text,"ax"
.global condition
condition:
 # The other Quantity - Unit conditions keep the original entire body.
 pushfd
 pushad
 mov ebx,ecx
 mov esi,[ebx+4]
 lea eax,[esi-4]
 mov edx,4
 call {readable:#x}
 test eax,eax
 jz native_condition
 cmp dword ptr [esi-4],{len(SELECTOR_PREFIX)}
 jb native_condition
 mov eax,esi
 mov edx,{2*len(SELECTOR_PREFIX)}
 call {readable:#x}
 test eax,eax
 jz native_condition
 mov edi,offset selector_prefix
 mov ecx,{len(SELECTOR_PREFIX)}
 cld
 repe cmpsw
 jne native_condition

 # A malformed private selector must not be evaluated as an empty tag set.
 cmp dword ptr [esi-{2*len(SELECTOR_PREFIX)+4}],{length}
 jne no_defeat
 mov eax,esi
 mov edx,18
 call {readable:#x}
 test eax,eax
 jz no_defeat
 cmp word ptr [esi+16],0
 jne no_defeat
 cmp byte ptr [ebx+8],2
 jne no_defeat
 cmp dword ptr [ebx+9],0
 jne no_defeat
 cmp dword ptr [{COOP_ACTIVE:#x}],1
 jne no_defeat
 cmp dword ptr [{MAP_CONTEXT:#x}],4
 ja no_defeat
 xor edi,edi
 mov ecx,8
read_digit:
 movzx eax,word ptr [esi]
 sub eax,'0'
 cmp eax,9
 jbe append_digit
 sub eax,'A'-'0'
 cmp eax,5
 ja no_defeat
 add eax,10
append_digit:
 shl edi,4
 or edi,eax
 add esi,2
 dec ecx
 jnz read_digit

 mov ebp,[{WORLD:#x}]
 mov eax,ebp
 mov edx,0x7ca
 call {readable:#x}
 test eax,eax
 jz no_defeat
 cmp byte ptr [ebp+0x7c9],1
 jne no_defeat
 mov eax,edi
 call {resolve:#x}
 test eax,eax
 jz no_defeat
 mov ecx,eax
 mov edx,[ecx+0x163]
 cmp edx,1
 je actor_ready
 cmp edx,38
 jne no_defeat
actor_ready:
 call {alive:#x}
 test al,al
 sete al
 movzx eax,al
 jmp return_condition
no_defeat:
 xor eax,eax
return_condition:
 mov [esp+28],eax
 popad
 popfd
 ret
native_condition:
 popad
 popfd
 .byte {','.join(map(str,ORIGINAL))}
 jmp {original:#x}
selector_prefix: .byte {prefix}
''', address, 'condition')


def overlay(raw):
    """Compose a private condition candidate on the exact reviewed predecessor."""
    pe = parent.speech.PE
    if pe.pe.sha(raw) != parent.IMAGE_SHA:
        raise ValueError('Exact reviewed automatic capture image required')
    at = pe.offset(raw,SITE,len(ORIGINAL))
    if raw[at:at+len(ORIGINAL)] != ORIGINAL:
        raise ValueError('Exact stock Quantity - Unit evaluator required')
    stock_roster, _ = roster.code()
    section = pe.offset(raw,roster.ADDRESS,len(stock_roster))
    if raw[section:section+len(stock_roster)] != stock_roster:
        raise ValueError('Exact shared native roster resolver required')
    machine, _ = code()
    reserved = pe.offset(raw,ADDRESS,0x400)
    if not 0<len(machine)<=0x400 or raw[reserved:reserved+0x400]!=bytes(0x400):
        raise ValueError('Unused executable condition padding required')
    image = bytearray(raw)
    image[at:at+len(ORIGINAL)] = (b'\xe9'+struct.pack('<i',ADDRESS-SITE-5)
                                 +b'\x90'*(len(ORIGINAL)-5))
    image[reserved:reserved+len(machine)] = machine
    image = bytes(image)
    if pe.pe.sha(image) != IMAGE_SHA:
        raise ValueError('Exact Warrior condition test image required')
    return image
