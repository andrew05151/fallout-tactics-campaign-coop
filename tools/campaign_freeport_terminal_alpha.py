"""Suppress the second native cache append on an already initialized Freeport Load."""
from functools import lru_cache
import hashlib
from pathlib import Path
import struct

from tools import campaign_bunker_cache_once as bunker
from tools import campaign_checkpoint as checkpoint
from tools import campaign_freeport_roster_image as freeport
from tools import campaign_transition_alpha as parent
from tools.campaign_freeport_debrief_patch import assemble, replace_once

ADDRESS = parent.ADDRESS + 4096
IMAGE_SHA = checkpoint.NORMAL_ALPHA_FREEPORT_TERMINAL_IMAGE_SHA
HOOKS = parent.HOOKS + ((bunker.HOOK, len(bunker.ORIGINAL)),)


@lru_cache(maxsize=1)
def initializer():
    # The inherited Freeport dispatch forwards other contexts to this target.
    return assemble(freeport.cache_source(0xd1121a), freeport.CACHE, 'dispatch')


@lru_cache(maxsize=1)
def code():
    text = bunker.code()[2]
    text = replace_once(text, f'.equ I,{bunker.INIT:#x}', f'.equ I,{freeport.DATA:#x}')
    text = replace_once(text, f'.equ S,{bunker.ADMISSION:#x}', f'.equ S,{freeport.ADMISSION:#x}')
    text = replace_once(text, 'entry:\n pushfd\n pushad', f'''entry:
 pushfd
 cmp dword ptr [0xd02000],2
 je freeport_entry
 popfd
 jmp {bunker.ADDRESS:#x}
freeport_entry:
 pushad''')
    text = replace_once(text, ' cmp dword ptr [0xd02000],1\n jne no\n', '')
    text = replace_once(text, f" call {bunker.initializer()[1]['validate']:#x}",
                             f" call {initializer()[1]['validate']:#x}")
    return assemble(text, ADDRESS, 'entry')


def overlay(raw):
    if hashlib.sha256(raw).hexdigest() != parent.IMAGE_SHA:
        raise ValueError('Exact WinPE6 Freeport cache parent required')
    meta = parent.layout.inspect(raw)
    last = meta['sections'][-1]
    if (0x400000 + meta['size_of_image'] != ADDRESS
            or last['raw'] + last['raw_size'] != len(raw)
            or last['flags'] != 0x60000020):
        raise ValueError('Gap-free transition code tail required')
    position = parent.fidelity.session.lifecycle.offset
    init, _ = initializer()
    at = position(raw, freeport.CACHE, len(init))
    if raw[at:at + len(init)] != init:
        raise ValueError('Exact Freeport saved-roster initializer required')
    old = b'\xe8' + struct.pack('<i', bunker.ADDRESS - bunker.HOOK - 5)
    at = position(raw, bunker.HOOK, len(old))
    if raw[at:at + len(old)] != old:
        raise ValueError('Exact inherited first-tick append call required')
    machine, symbols = code()
    if len(machine) > 4096:
        raise ValueError('Bounded Freeport cache guard page required')
    image = bytearray(raw)
    image[at:at + len(old)] = b'\xe8' + struct.pack('<i', ADDRESS - bunker.HOOK - 5)
    image += machine + bytes(4096 - len(machine))
    for field in (8, 16):
        struct.pack_into('<I', image, last['header'] + field, last['raw_size'] + 4096)
    optional = struct.unpack_from('<I', raw, 60)[0] + 24
    for field in (4, 56):
        previous = struct.unpack_from('<I', raw, optional + field)[0]
        struct.pack_into('<I', image, optional + field, previous + 4096)
    result = bytes(image)
    parent.layout.inspect(result)
    return result, dict(image_sha256=hashlib.sha256(result).hexdigest(), symbols=symbols)


def source_identity():
    authored = hashlib.sha256(Path(__file__).read_bytes()).digest()
    return hashlib.sha256(bytes.fromhex(parent.source_identity()) + authored).hexdigest()


def transform(raw):
    base, before = parent.transform(raw)
    image, after = overlay(base)
    if after['image_sha256'] != IMAGE_SHA:
        raise ValueError('Exact Freeport terminal candidate differs')
    return image, dict(image_sha256=IMAGE_SHA, transition=before, freeport_cache=after,
                       source_identity=source_identity())
