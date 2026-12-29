"""Rearm the native Guest modal close for a newly returned encounter map."""
import struct

from tools import campaign_map_transition as native_map
from tools import campaign_native_intermission as intermission
from tools import campaign_saved_world_cache_once as parent
from tools.campaign_freeport_debrief_patch import assemble


SITE = 0x161aa72
ORIGINAL = bytes.fromhex('c7050010560102000000')
ADDRESS = parent.ADDRESS + 0x400
RETIRE = intermission.DATA + 40
IMAGE_SHA = '19c3a29534e71c1e6d145feffe9f4220d768af5416a2354b036063f9dda5b7a8'


def code(address=ADDRESS, *, resume=SITE+len(ORIGINAL)):
    """Retain original publication and reset only the new Guest modal's latch."""
    return assemble(f'''.intel_syntax noprefix
.section .text,"ax"
.global publish_map
.equ A,{native_map.DATA:#x}
publish_map:
 pushfd
 cmp dword ptr [A],1
 jne publish
 cmp dword ptr [A+4],38
 jne publish
 mov dword ptr [{RETIRE:#x}],0
publish:
 popfd
 mov dword ptr [A],2
 jmp {resume:#x}
''', address, 'publish_map')


def overlay(raw):
    """Use only the verified post-qualification map publication and RX padding."""
    if parent.pe.sha(raw) != parent.IMAGE_SHA:
        raise ValueError('Exact reviewed encounter cache parent required')
    hook = parent.offset(raw, SITE, len(ORIGINAL))
    if raw[hook:hook+len(ORIGINAL)] != ORIGINAL:
        raise ValueError('Exact encounter map publication instruction required')
    machine, _ = code()
    if not 0 < len(machine) <= 0x100:
        raise ValueError('Bounded encounter map publication helper required')
    at = parent.offset(raw, ADDRESS, len(machine))
    if raw[at:at+len(machine)] != bytes(len(machine)):
        raise ValueError('Unused executable cache-guard padding required')
    result = bytearray(raw)
    result[hook:hook+len(ORIGINAL)] = (
        b'\xe9' + struct.pack('<i', ADDRESS-SITE-5) + b'\x90'*(len(ORIGINAL)-5))
    result[at:at+len(machine)] = machine
    result = bytes(result)
    if parent.pe.sha(result) != IMAGE_SHA:
        raise ValueError('Exact encounter retirement image required')
    return result
