"""Use the original multiplayer options and campaign difficulty calculation."""

from functools import lru_cache
import hashlib
import struct

from tools import campaign_lobby_controls as lobby
from tools import campaign_coop_load as load
from tools import campaign_session_lifecycle as lifecycle
from tools.campaign_freeport_debrief_patch import assemble
from tools.campaign_roster_format import (CAMPAIGN_DIFFICULTY_VARIABLE, DIFFICULTY_CHOICES,
                                          DIFFICULTY_IMAGE_SHA as IMAGE_SHA, DIFFICULTY_OFFSET,
                                          NORMAL_DIFFICULTY)


OPTIONS_CALL = 0x636e93
INHERITED_OPTIONS = 0xd0052c
COMBAT_BRANCH = 0x61b998
ORIGINAL_COMBAT_BRANCH = bytes.fromhex('8a87c907000084c07409')
PEER_DIFFICULTY = 8
WORLD_DIFFICULTY = 0x779
CONFIG_DIFFICULTY = 0x8bd9c8
VARIABLE_WRITE_CALL = 0x69f5d3
NATIVE_VARIABLE_WRITER = 0x500b50
LOCKED = 0xd0e1a0
EPISODE = lifecycle.DATA + 12
FORCED_NORMAL = (0x1609038, 0x1609052, 0x160906c, 0x1609882)
REPLY_TAIL = 0x15d13bc
ORIGINAL_REPLY_TAIL = bytes.fromhex('be1cb1d100b90900000031c00b0683c604e2f985c0')
REPLY_CHOICE = load.DATA + 128 + DIFFICULTY_OFFSET


@lru_cache(maxsize=8)
def code(address, original_options):
    """Preserve the native options wrapper and its existing failure branch."""
    release_string = lifecycle.flow.code()[1]['release_string']
    return assemble(f'''.intel_syntax noprefix
.section .text,"ax"
.global apply_options,combat_route,host_setting,option_read,option_write,write_campaign_variables
.global validate_reply_tail,option_defaults,defaults_read,restore_sp_difficulty
apply_options:
 pushfd
 cmp dword ptr [{lobby.COOP_MODE:#x}],1
 jne original
 cmp byte ptr [esp+12],0
 je original
 popfd
 push ebx
 push esi
 mov esi,ecx
 mov ebx,[esp+12]
 mov ebx,[ebx+{PEER_DIFFICULTY:#x}]
 cmp ebx,{len(DIFFICULTY_CHOICES)-1}
 ja refused
 push dword ptr [esp+16]
 push dword ptr [esp+16]
 call {original_options:#x}
 test al,al
 jz returned
 cmp [esi+{WORLD_DIFFICULTY:#x}],ebx
 jne refused
 inc ebx
 mov [{LOCKED:#x}],ebx
 mov ebx,[{EPISODE:#x}]
 mov [{LOCKED+4:#x}],ebx
 jmp returned
refused:
 xor eax,eax
returned:
 pop esi
 pop ebx
 ret 8
original:
 popfd
 jmp {original_options:#x}

combat_route:
 mov al,[edi+0x7c9]
 test al,al
 jz campaign_damage
 pushfd
 cmp dword ptr [{lobby.COOP_MODE:#x}],1
 je cooperative_damage
 popfd
 jmp {COMBAT_BRANCH+10:#x}
cooperative_damage:
 popfd
campaign_damage:
 jmp 0x61b9ab

# A real menu New/Load/Join changes the episode. Internal rehosting does not.
locked_choice:
 cmp dword ptr [{lobby.COOP_MODE:#x}],1
 jne unlocked
 mov eax,[{EPISODE:#x}]
 cmp eax,[{LOCKED+4:#x}]
 jne unlocked
 mov eax,[{LOCKED:#x}]
 dec eax
 cmp eax,{len(DIFFICULTY_CHOICES)-1}
 jbe locked
unlocked:
 mov eax,-1
locked:
 ret

host_setting:
 pushfd
 push eax
 push ecx
 call locked_choice
 test eax,eax
 jns use_host_choice
 cmp dword ptr [{load.DATA:#x}],3
 jne new_host_choice
 mov eax,[{REPLY_CHOICE:#x}]
 dec eax
 cmp eax,{len(DIFFICULTY_CHOICES)-1}
 jbe use_host_choice
 mov eax,{NORMAL_DIFFICULTY}
 jmp use_host_choice
new_host_choice:
 mov eax,[{CONFIG_DIFFICULTY:#x}]
 cmp eax,{len(DIFFICULTY_CHOICES)-1}
 jbe use_host_choice
 mov eax,{NORMAL_DIFFICULTY}
use_host_choice:
 mov ecx,[esp+4]
 mov [ecx+0x39],eax
 pop ecx
 pop eax
 popfd
 ret

option_read:
 pushfd
 push eax
 call locked_choice
 mov ecx,eax
 test eax,eax
 jns option_visible
 mov ecx,[{CONFIG_DIFFICULTY:#x}]
option_visible:
 pop eax
 popfd
 ret

# The original Defaults button still resets every other setting it owns.
option_defaults:
 push ecx
 call locked_choice
 pop ecx
 test eax,eax
 js unmodified_defaults
 push ebx
 mov ebx,[{CONFIG_DIFFICULTY:#x}]
 call 0x654ae0
 mov [{CONFIG_DIFFICULTY:#x}],ebx
 pop ebx
 ret
unmodified_defaults:
 jmp 0x654ae0

defaults_read:
 push ecx
 call option_read
 mov edx,ecx
 pop ecx
 ret

option_write:
 pushfd
 push eax
 call locked_choice
 test eax,eax
 js editable
 mov ecx,eax
 pop eax
 mov [eax+0xfa],ecx
 popfd
 jmp 0x4b0322
editable:
 pop eax
 popfd
 mov [{CONFIG_DIFFICULTY:#x}],ecx
 jmp 0x4b0322

# Native options can construct a temporary SP World during a co-op return.
# Once a campaign has started, that World also uses the admitted choice.
restore_sp_difficulty:
 pushfd
 push eax
 call locked_choice
 test eax,eax
 js continue_sp_options
 mov [ebx+{WORLD_DIFFICULTY:#x}],eax
continue_sp_options:
 pop eax
 popfd
 mov ecx,ebx
 jmp 0x505800

# Update the current CAM's table using the original String and variable APIs.
write_campaign_variables:
 pushfd
 pushad
 cld
 mov esi,ecx
 call locked_choice
 test eax,eax
 js forward_cam_write
 lea edi,[digits+eax*2]
 sub esp,8
 mov ebx,esp
 push dword ptr [0x82ea44]
 push offset variable_name
 mov ecx,ebx
 call 0x6c8bf0
 push dword ptr [0x82ea44]
 push edi
 lea ecx,[ebx+4]
 call 0x6c8bf0
 lea eax,[ebx+4]
 push eax
 push ebx
 mov ecx,esi
 call 0x500620
 lea ecx,[ebx+4]
 call {release_string:#x}
 mov ecx,ebx
 call {release_string:#x}
 add esp,8
forward_cam_write:
 popad
 popfd
 jmp {NATIVE_VARIABLE_WRITER:#x}

# The existing request has already matched the current native PID and UTC.
# All remaining reserved words must still be zero. Choice zero reads as a
# legacy reply, while 1 through 4 carry the native indices 0 through 3.
validate_reply_tail:
 mov esi,{load.DATA+284:#x}
 mov ecx,8
 xor eax,eax
reply_reserved:
 or eax,[esi]
 add esi,4
 loop reply_reserved
 cmp dword ptr [esi],{len(DIFFICULTY_CHOICES)}
 jbe reply_tail_done
 or eax,1
reply_tail_done:
 add esi,4
 test eax,eax
 jmp {REPLY_TAIL+len(ORIGINAL_REPLY_TAIL):#x}
digits:.ascii "0\\0" , "1\\0" , "2\\0" , "3\\0"
variable_name:.asciz "{CAMPAIGN_DIFFICULTY_VARIABLE}"
''', address, 'apply_options')


def overlay(raw):
    """Stage the engine paths for focused tests on the current lobby build."""
    if hashlib.sha256(raw).hexdigest() != lobby.IMAGE_SHA:
        raise ValueError('Exact campaign lobby composition required')
    image = _append(raw)
    if hashlib.sha256(image).hexdigest() != IMAGE_SHA:
        raise ValueError('Exact campaign difficulty image differs')
    return image


def _append(raw):
    lock_position = lobby.offset(raw, LOCKED, 8)
    if raw[lock_position:lock_position+8] != bytes(8):
        raise ValueError('Empty native campaign difficulty state required')
    address = 0x400000 + lobby.layout.inspect(raw)['size_of_image']
    machine, symbols = code(address, INHERITED_OPTIONS)
    original_call = b'\xe8' + struct.pack('<i', INHERITED_OPTIONS-OPTIONS_CALL-5)
    cam_write = b'\xe8' + struct.pack('<i', NATIVE_VARIABLE_WRITER-VARIABLE_WRITE_CALL-5)
    changes = ((OPTIONS_CALL, original_call, 'apply_options', b'\xe8'),
               (COMBAT_BRANCH, ORIGINAL_COMBAT_BRANCH, 'combat_route', b'\xe9'),
               (0x16098ff, bytes.fromhex('c7403901000000'), 'host_setting', b'\xe8'),
               (0x4ae09c, bytes.fromhex('8b0dc8d98b00'), 'option_read', b'\xe8'),
               (0x4b031c, bytes.fromhex('e9df8c150190'), 'option_write', b'\xe9'),
               (0x4b0402, bytes.fromhex('e8d9461a00'), 'option_defaults', b'\xe8'),
               (0x4b042a, bytes.fromhex('8b15c8d98b00'), 'defaults_read', b'\xe8'),
               (0x4f4de9, bytes.fromhex('8bcbe8100a0100'), 'restore_sp_difficulty', b'\xe8'),
               (VARIABLE_WRITE_CALL, cam_write, 'write_campaign_variables', b'\xe8'),
               (REPLY_TAIL, ORIGINAL_REPLY_TAIL, 'validate_reply_tail', b'\xe9'))
    result = bytearray(raw)
    for site, before, name, opcode in changes:
        start = lobby.offset(raw, site, len(before))
        if raw[start:start+len(before)] != before:
            raise ValueError('Original native difficulty path changed')
        result[start:start+len(before)] = (opcode + struct.pack('<i', symbols[name]-site-5)
                                          + b'\x90'*(len(before)-5))
    initial_normal = bytes.fromhex('c705c8d98b0001000000')
    for site in FORCED_NORMAL:
        start = lobby.offset(raw, site, len(initial_normal))
        if raw[start:start+len(initial_normal)] != initial_normal:
            raise ValueError('Prior fixed Normal initialization changed')
        result[start:start+len(initial_normal)] = b'\x90'*len(initial_normal)
    return lobby.append_code(result, address, machine)
