"""Temporary native decline fallback for refused co-op world-map encounters."""
from functools import lru_cache
import hashlib
import struct

from tools import campaign_freeport_terminal_alpha as parent
from tools import campaign_recoverable_map as maps
from tools.campaign_checkpoint import NORMAL_ALPHA_ENCOUNTER_RECOVERY_IMAGE_SHA as IMAGE_SHA
from tools.campaign_freeport_debrief_patch import assemble

ADDRESS = parent.ADDRESS + 4096
NATIVE_ENCOUNTER_RETURNS = (0x6bce1d, 0x6bcc98, 0x6bcd14)
# The installed launcher checks this span without building the native image.
REFUSAL_HOOK = 0x160d27b
REFUSAL_COUNT = b'\xff\x05' + struct.pack('<I', maps.DATA)


@lru_cache(maxsize=2)
def code(address=ADDRESS, readable=None):
    if parent.parent.code()[1]['show_refusal'] != REFUSAL_HOOK:
        raise ValueError('Exact parent refusal symbol differs')
    if readable is None:
        readable = parent.parent.fidelity.alt.parent.cache.code()[1]['readable']
    branches = '\n'.join(f' cmp eax,{site:#x}\n je encounter' for site in NATIVE_ENCOUNTER_RETURNS)
    return assemble(f'''.intel_syntax noprefix
.section .text,"ax"
.global refusal
.equ A,0x1561000
refusal:
 pushfd
 pushad
 mov eax,[ebp+36]
{branches}
 jmp resume
encounter:
 # Match the live native map child and its original owner before restoring
 # the exact travel and encounter fields written by the native Decline path.
 mov esi,[ebp+4]
 cmp esi,[A+16]
 jne resume
 mov eax,esi
 mov edx,0x11e
 call {readable:#x}
 test eax,eax
 jz resume
 cmp dword ptr [esi],0x82db04
 jne resume
 mov eax,[ebp+24]
 cmp eax,[A+12]
 jne resume
 cmp eax,[esi+0x14]
 jne resume
 cmp dword ptr [esi+0x11a],0
 je resume
 mov byte ptr [esi+0x101],1
 mov dword ptr [esi+0x11a],0
resume:
 popad
 popfd
 .byte {','.join(map(str, REFUSAL_COUNT))}
 jmp {REFUSAL_HOOK+len(REFUSAL_COUNT):#x}
''', address, 'refusal')


def overlay(raw):
    if hashlib.sha256(raw).hexdigest() != parent.IMAGE_SHA:
        raise ValueError('Exact WinPE7 parent required')
    layout = parent.parent.layout
    meta = layout.inspect(raw)
    last = meta['sections'][-1]
    if (0x400000 + meta['size_of_image'] != ADDRESS
            or last['raw'] + last['raw_size'] != len(raw)
            or last['flags'] != 0x60000020):
        raise ValueError('Gap-free executable tail required')
    at = parent.parent.fidelity.session.lifecycle.offset(raw, REFUSAL_HOOK, len(REFUSAL_COUNT))
    if raw[at:at + len(REFUSAL_COUNT)] != REFUSAL_COUNT:
        raise ValueError('Exact inherited refusal counter instruction required')
    machine, _ = code()
    if len(machine) > 4096:
        raise ValueError('Bounded native decline fallback required')
    out = bytearray(raw)
    out[at:at + len(REFUSAL_COUNT)] = b'\xe9' + struct.pack('<i', ADDRESS-REFUSAL_HOOK-5) + b'\x90'
    out += machine + bytes(4096-len(machine))
    for field in (8, 16):
        struct.pack_into('<I', out, last['header'] + field, last['raw_size'] + 4096)
    optional = struct.unpack_from('<I', raw, 60)[0] + 24
    for field in (4, 56):
        offset = optional + field
        struct.pack_into('<I', out, offset, struct.unpack_from('<I', raw, offset)[0] + 4096)
    image = bytes(out)
    layout.inspect(image)
    if hashlib.sha256(image).hexdigest() != IMAGE_SHA:
        raise ValueError('Exact encounter recovery development image differs')
    return image
