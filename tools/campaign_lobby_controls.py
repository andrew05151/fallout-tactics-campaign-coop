"""Keep the original Team and Player selectors read-only in campaign co-op."""

from functools import lru_cache
import hashlib
import struct

from tools import campaign_pe_layout as layout
from tools.campaign_freeport_debrief_patch import assemble
from tools.campaign_roster_format import (ALPHA3_LOBBY_INPUT_IMAGE_SHA,
                                         ALPHA3_WARM_BUNKER_RESET_IMAGE_SHA)
from tools.campaign_session_lifecycle import offset


PARENT_SHA = '07bc56a91a4bccb29e367d294031eec967b6bc4414a495e3e16e536d484ec7aa'
IMAGE_SHA = '835f6fd1b76ca1c00bbcfa5a2d201b642489d48b78dcfac54d5d9ce2d9ddf392'
COOP_MODE = 0x948000
DROPDOWN_VTABLE = 0x802ce0
BUTTON_VTABLE = 0x82f280
NATIVE_ENABLE_BUTTON = 0x6d1350
GAME_SETUP_VTABLE = 0x802e78
OPEN_SELECTOR_SLOT = DROPDOWN_VTABLE + 0x188
NATIVE_OPEN_SELECTOR = 0x663410
FIELDS = (
    (0x483061, 0x1a3, 'team'),
    (0x4831d9, 0x19f, 'player'),
)


@lru_cache(maxsize=2)
def code(address):
    assignments = ''.join(f'''
{name}:
 mov [esi+{field:#x}],edi
 jmp lock_dropdown
''' for _, field, name in FIELDS)
    return assemble(f'''.intel_syntax noprefix
.section .text,"ax"
.global team,player
{assignments}
lock_dropdown:
 pushfd
 cmp dword ptr [{COOP_MODE:#x}],1
 jne done
 test edi,edi
 jz done
 cmp dword ptr [edi],{DROPDOWN_VTABLE:#x}
 jne done
 pushad
 mov ecx,[edi+0x10e]
 test ecx,ecx
 jz restore
 cmp dword ptr [ecx],{BUTTON_VTABLE:#x}
 jne restore
 push 0
 call {NATIVE_ENABLE_BUTTON:#x}
restore:
 popad
done:
 popfd
 ret
''', address, 'team')


def overlay(raw):
    """Stage only the two original lobby selector constructors."""
    if hashlib.sha256(raw).hexdigest() != PARENT_SHA:
        raise ValueError('Exact reviewed campaign composition required')
    result = _append(raw)
    if hashlib.sha256(result).hexdigest() != IMAGE_SHA:
        raise ValueError('Exact lobby controls image differs')
    return result


def _append(raw):
    address = 0x400000 + layout.inspect(raw)['size_of_image']
    machine, symbols = code(address)
    out = bytearray(raw)
    for site, field, name in FIELDS:
        original = b'\x89\xbe' + struct.pack('<I', field)
        position = offset(raw, site, len(original))
        if raw[position:position+len(original)] != original:
            raise ValueError('Original lobby selector assignment changed')
        out[position:position+len(original)] = b'\xe8' + struct.pack('<i', symbols[name]-site-5) + b'\x90'

    return append_code(out, address, machine)


@lru_cache(maxsize=2)
def selector_input_code(address):
    return assemble(f'''.intel_syntax noprefix
.section .text,"ax"
.global open_selector
open_selector:
 # ECX is the original dropdown. Only the two children owned by the current
 # WGameSetup are read-only. The programmatic selection methods stay native.
 pushfd
 cmp dword ptr [{COOP_MODE:#x}],1
 jne native
 push eax
 mov eax,[ecx+0x14]
 test eax,eax
 jz other_control
 cmp dword ptr [eax],{GAME_SETUP_VTABLE:#x}
 jne other_control
 cmp ecx,[eax+0x1a3]
 je locked
 cmp ecx,[eax+0x19f]
 je locked
other_control:
 pop eax
native:
 popfd
 jmp {NATIVE_OPEN_SELECTOR:#x}
locked:
 pop eax
 popfd
 ret
''', address, 'open_selector')


def selector_input_overlay(raw):
    """Close the original role popup on both native Co-op lobby controls."""
    if hashlib.sha256(raw).hexdigest() != ALPHA3_WARM_BUNKER_RESET_IMAGE_SHA:
        raise ValueError('Exact Alpha 3 warm Bunker predecessor required')
    slot = offset(raw, OPEN_SELECTOR_SLOT, 4)
    if struct.unpack_from('<I', raw, slot)[0] != NATIVE_OPEN_SELECTOR:
        raise ValueError('Original dropdown opener differs')
    address = 0x400000 + layout.inspect(raw)['size_of_image']
    machine, symbols = selector_input_code(address)
    out = bytearray(raw)
    struct.pack_into('<I', out, slot, symbols['open_selector'])
    result = append_code(out, address, machine)
    if hashlib.sha256(result).hexdigest() != ALPHA3_LOBBY_INPUT_IMAGE_SHA:
        raise ValueError('Exact Alpha 3 lobby input image differs')
    return result


def append_code(out, address, machine):
    tail = layout.inspect(out)['sections'][-1]
    if (tail['flags'] != 0x60000020 or tail['raw'] + tail['raw_size'] != len(out)
            or tail['raw_size'] != tail['virtual_size']
            or 0x400000 + tail['rva'] + tail['virtual_size'] != address):
        raise ValueError('Contiguous native code section required')
    page = 4096
    if not 0 < len(machine) <= page:
        raise ValueError('Campaign settings exceed the code page')
    out += machine.ljust(page, b'\0')
    for field in (8, 16):
        struct.pack_into('<I', out, tail['header']+field, tail['raw_size']+page)
    optional = struct.unpack_from('<I', out, 60)[0] + 24
    for field in (4, 56):
        value, = struct.unpack_from('<I', out, optional+field)
        struct.pack_into('<I', out, optional+field, value+page)
    result = bytes(out)
    layout.inspect(result)
    return result
