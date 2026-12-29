"""Reuse the original first-update cache guard for Rock Falls and encounters."""
from functools import lru_cache
import struct

from tools import campaign_bunker_cache_once as bunker
from tools import campaign_encounter_admission as encounter
from tools import campaign_encounter_return_map as parent
from tools import campaign_freeport_terminal_alpha as freeport
from tools import campaign_pe_layout as layout
from tools import campaign_runtime_rockfalls_entry as entry
from tools.campaign_session_lifecycle import offset
from tools import campaign_unified_sources as pe
from tools.campaign_freeport_debrief_patch import assemble, replace_once


ADDRESS = parent.ADDRESS + 4096
IMAGE_SHA = 'fe050e82b7c93ad698cf0f0d57a1c19f341d6bddd8b60351bc3348901fc508ed'


@lru_cache(maxsize=1)
def initializer():
    machine, symbols = entry.code()[0]['cache']
    validate = symbols['validate']
    return validate, machine[validate-entry.PAGES['cache']:]


@lru_cache(maxsize=1)
def code():
    validate, _ = initializer()
    source = bunker.code()[2]
    source = replace_once(source, f'.equ I,{bunker.INIT:#x}', f'.equ I,{entry.DATA:#x}')
    source = replace_once(source, f'.equ S,{bunker.ADMISSION:#x}', f'.equ S,{entry.ADMISSION:#x}')
    source = replace_once(source, 'entry:\n pushfd\n pushad', f'''entry:
 pushfd
 cmp dword ptr [{encounter.WORLD_CONTEXT:#x}],3
 je saved_world
 cmp dword ptr [{encounter.WORLD_CONTEXT:#x}],{encounter.CONTEXT}
 je saved_world
 popfd
 jmp {freeport.ADDRESS:#x}
saved_world:
 pushad''')
    source = replace_once(source, ' cmp dword ptr [0xd02000],1\n jne no\n', '')
    source = replace_once(source, f" call {bunker.initializer()[1]['validate']:#x}",
                          f' call {validate:#x}')
    return assemble(source, ADDRESS, 'entry')


def overlay(raw):
    """Compose the exact private parent without changing existing cache checks."""
    if pe.sha(raw) != parent.IMAGE_SHA:
        raise ValueError('Exact reviewed encounter return parent required')
    meta = layout.inspect(raw)
    tail = meta['sections'][-1]
    if (0x400000 + meta['size_of_image'] != ADDRESS
            or tail['raw'] + tail['raw_size'] != len(raw)
            or tail['flags'] != 0x60000020):
        raise ValueError('Contiguous existing executable tail required')

    def native_call(target):
        return b'\xe8' + struct.pack('<i', target - bunker.HOOK - 5)

    validate, validator = initializer()
    at = offset(raw, validate, len(validator))
    if raw[at:at+len(validator)] != validator:
        raise ValueError('Exact shared saved-World postcondition required')
    hook = offset(raw, bunker.HOOK, 5)
    if raw[hook:hook+5] != native_call(freeport.ADDRESS):
        raise ValueError('Exact preceding first-update cache call required')
    machine, _ = code()
    if not 0 < len(machine) <= 4096:
        raise ValueError('Bounded saved-World cache guard required')
    result = bytearray(raw)
    result[hook:hook+5] = native_call(ADDRESS)
    result += machine + bytes(4096 - len(machine))
    for field in (8, 16):
        struct.pack_into('<I', result, tail['header'] + field, tail['raw_size'] + 4096)
    optional = struct.unpack_from('<I', raw, 60)[0] + 24
    for field in (4, 56):
        previous, = struct.unpack_from('<I', raw, optional + field)
        struct.pack_into('<I', result, optional + field, previous + 4096)
    result = bytes(result)
    layout.inspect(result)
    if pe.sha(result) != IMAGE_SHA:
        raise ValueError('Exact saved-World cache guard image required')
    return result
