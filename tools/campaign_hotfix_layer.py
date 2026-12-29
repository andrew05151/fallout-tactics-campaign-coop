"""Shared helper for the Alpha 3.1 hotfix tail layers: append one 4 KiB native code page and patch hook sites."""
import struct

from tools import campaign_pe_layout as layout
from tools.campaign_session_lifecycle import offset

PAGE = 4096


def jump_target(raw, site):
    """Target of the ``e9 rel32`` or ``e8 rel32`` at ``site`` (verifying the opcode)."""
    at = offset(raw, site, 5)
    if raw[at] not in (0xe8, 0xe9):
        raise ValueError(f'Exact native jump or call required at {site:#x}')
    return site + 5 + struct.unpack_from('<i', raw, at + 1)[0]


def rel32(site, target):
    return struct.pack('<i', target - (site + 5))


def next_page_address(raw):
    return 0x400000 + layout.inspect(raw)['size_of_image']


def append_page(raw, machine, patches):
    """``machine`` is exactly one page; ``patches`` is [(virtual address, new bytes)]."""
    if len(machine) != PAGE:
        raise ValueError('One bounded native page required')
    meta = layout.inspect(raw)
    tail = meta['sections'][-1]
    address = 0x400000 + meta['size_of_image']
    if (tail['flags'] != 0x60000020 or tail['raw'] + tail['raw_size'] != len(raw)
            or tail['raw_size'] != tail['virtual_size']
            or 0x400000 + tail['rva'] + tail['virtual_size'] != address):
        raise ValueError('Contiguous native code tail required')
    out = bytearray(raw)
    for site, data in patches:
        at = offset(raw, site, len(data))
        out[at:at + len(data)] = data
    out += machine
    for field in (8, 16):
        struct.pack_into('<I', out, tail['header'] + field, tail['raw_size'] + len(machine))
    optional = struct.unpack_from('<I', raw, 60)[0] + 24
    for field in (4, 56):
        value, = struct.unpack_from('<I', out, optional + field)
        struct.pack_into('<I', out, optional + field, value + len(machine))
    result = bytes(out)
    layout.inspect(result)
    return result
