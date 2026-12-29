"""Add the original difficulty choices to the native Co-op Host Game lobby."""

from functools import lru_cache
from hashlib import sha256
import struct

from tools import campaign_coop_flow as flow
from tools import campaign_difficulty as difficulty
from tools import campaign_lobby_controls as lobby
from tools import campaign_session_lifecycle as lifecycle
from tools.campaign_freeport_debrief_patch import assemble
from tools.campaign_roster_format import (DIFFICULTY_CHOICES, NORMAL_DIFFICULTY,
                                         HOST_LOBBY_DIFFICULTY_IMAGE_SHA as IMAGE_SHA)


PARENT_SHA = difficulty.IMAGE_SHA
HOOK = 0x4843ca
DISPLACED = bytes.fromhex('8b4c24508bc6')
SETUP_VTABLE = 0x802e78
SERVER_VTABLE = 0x825260
CLIENT_VTABLE = 0x824ec0
DROPDOWN_VTABLE = 0x830650
CHANGE_EVENT = 0x7fd92c
SERVER_DIFFICULTY = 0x39
LABEL_KEY = 0x89c2e8
CHOICE_KEYS = (0x89c424, 0x89c400, 0x89c3e0, 0x89c3bc)


@lru_cache(maxsize=2)
def code(address):
    release_string = flow.code()[1]['release_string']
    choices = ','.join(hex(key) for key in CHOICE_KEYS)
    return assemble(f'''.intel_syntax noprefix
.section .text,"ax"
.global constructed,host_server,select_difficulty

# The original WGameSetup constructor has created its children and server.
constructed:
 pushfd
 pushad
 cld
 mov ecx,esi
 call host_server
 test eax,eax
 jz setup_return
 mov edi,eax
 call add_selector
setup_return:
 popad
 popfd
 mov ecx,[esp+0x54]
 mov eax,esi
 ret

# ECX is WGameSetup. Return its current server only for an unstarted New.
host_server:
 cmp dword ptr [{lobby.COOP_MODE:#x}],1
 jne unavailable
 cmp dword ptr [{flow.DATA+4:#x}],1
 jne unavailable
 cmp dword ptr [{lifecycle.DATA:#x}],1
 jne unavailable
 mov eax,[{difficulty.EPISODE:#x}]
 cmp eax,[{difficulty.LOCKED+4:#x}]
 jne check_setup
 cmp dword ptr [{difficulty.LOCKED:#x}],0
 jne unavailable
check_setup:
 test ecx,ecx
 jz unavailable
 cmp dword ptr [ecx],{SETUP_VTABLE:#x}
 jne unavailable
 cmp dword ptr [ecx+0x10f],0
 jne unavailable
 mov eax,[ecx+0x10b]
 test eax,eax
 jz unavailable
 cmp dword ptr [eax],{SERVER_VTABLE:#x}
 jne unavailable
 cmp byte ptr [eax+0xa5],0
 jne unavailable
 mov edx,[ecx+0x107]
 test edx,edx
 jz unavailable
 cmp dword ptr [edx],{CLIENT_VTABLE:#x}
 jne unavailable
 cmp [edx+0x248],eax
 jne unavailable
 ret
unavailable:
 xor eax,eax
 ret

# ESI is the native parent and EDI its server. Native WGameSetup owns both
# added children. The dropdown copies the String vector and delegate.
add_selector:
 sub esp,64
 mov ebp,esp
 push 0x12b
 call 0x6c4dd0
 add esp,4
 test eax,eax
 jz selector_done
 mov [ebp+52],eax
 mov dword ptr [ebp+32],0
 push 0
 push offset select_difficulty
 lea eax,[ebp+32]
 push eax
 mov ecx,esi
 call 0x48f520
 push eax
 push offset selector_rectangle
 push esi
 mov ecx,[ebp+52]
 call 0x6df590
 mov [ebp+52],eax
 mov ecx,[ebp+32]
 test ecx,ecx
 je prepare_choices
 lea eax,[ebp+32]
 push eax
 call 0x6c7d40
prepare_choices:
 mov dword ptr [ebp+36],0
 lea eax,[ebp]
 mov [ebp+40],eax
 add eax,16
 mov [ebp+44],eax
 mov [ebp+48],eax
 xor ebx,ebx
read_choices:
 mov eax,[choice_keys+ebx*4]
 lea edx,[ebp+ebx*4]
 call localized_string
 inc ebx
 cmp ebx,{len(DIFFICULTY_CHOICES)}
 jb read_choices
 lea eax,[ebp+36]
 push eax
 mov ecx,[ebp+52]
 call 0x6dfaa0
 mov dword ptr [edi+{SERVER_DIFFICULTY:#x}],{NORMAL_DIFFICULTY}
 push {NORMAL_DIFFICULTY}
 mov ecx,[ebp+52]
 call 0x6df940
 xor ebx,ebx
release_choices:
 lea ecx,[ebp+ebx*4]
 call {release_string:#x}
 inc ebx
 cmp ebx,{len(DIFFICULTY_CHOICES)}
 jb release_choices

 push 0x102
 call 0x6c4dd0
 add esp,4
 test eax,eax
 jz selector_done
 mov [ebp+52],eax
 mov eax,{LABEL_KEY:#x}
 lea edx,[ebp]
 call localized_string
 push 2
 push ebp
 push offset label_rectangle
 push esi
 mov ecx,[ebp+52]
 call 0x6c7e10
 mov ebx,eax
 mov eax,[esi+0xd7]
 lea eax,[eax+0x64]
 push eax
 mov ecx,ebx
 call 0x6c6390
 mov eax,[esi+0xd7]
 push dword ptr [eax+0x18]
 mov ecx,ebx
 call 0x6c8010
 mov ecx,ebp
 call {release_string:#x}
selector_done:
 add esp,64
 ret

# Wrap a native locale lookup so that only the output String remains owned.
# EAX holds the existing key and EDX points to the output.
localized_string:
 push ebx
 mov ebx,edx
 sub esp,4
 push dword ptr [0x82ea44]
 push eax
 lea ecx,[esp+8]
 call 0x6c8bf0
 mov eax,esp
 push eax
 push ebx
 mov ecx,0x8bd8b8
 call 0x420760
 mov ecx,esp
 call {release_string:#x}
 add esp,4
 pop ebx
 ret

select_difficulty:
 push ebx
 call host_server
 test eax,eax
 jz selection_done
 mov ebx,eax
 mov eax,[esp+8]
 test eax,eax
 jz selection_done
 cmp dword ptr [eax],{CHANGE_EVENT:#x}
 jne selection_done
 mov eax,[eax+4]
 test eax,eax
 jz selection_done
 cmp dword ptr [eax],{DROPDOWN_VTABLE:#x}
 jne selection_done
 cmp [eax+0x14],ecx
 jne selection_done
 mov ecx,eax
 call 0x6df9c0
 cmp eax,{len(DIFFICULTY_CHOICES)-1}
 ja selection_done
 mov [ebx+{SERVER_DIFFICULTY:#x}],eax
selection_done:
 pop ebx
 ret 4

.balign 4
choice_keys: .long {choices}
label_rectangle: .long 620,320,750,338
selector_rectangle: .long 620,339,750,364
''', address, 'constructed')


def overlay(raw):
    """Add the New-campaign selector without changing the reviewed start path."""
    if sha256(raw).hexdigest() != PARENT_SHA:
        raise ValueError('Exact reviewed campaign difficulty image required')
    result = _append(raw)
    if sha256(result).hexdigest() != IMAGE_SHA:
        raise ValueError('Exact Co-op Host difficulty lobby image differs')
    return result


def _append(raw):
    position = lobby.offset(raw, HOOK, len(DISPLACED))
    if raw[position:position+len(DISPLACED)] != DISPLACED:
        raise ValueError('Original native lobby constructor epilogue changed')
    address = 0x400000 + lobby.layout.inspect(raw)['size_of_image']
    machine, labels = code(address)
    image = bytearray(raw)
    image[position:position+len(DISPLACED)] = (
        b'\xe8' + struct.pack('<i', labels['constructed']-HOOK-5) + b'\x90')
    return lobby.append_code(image, address, machine)
