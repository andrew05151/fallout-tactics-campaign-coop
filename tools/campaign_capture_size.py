"""Align the exact native capture routes with the existing Load envelope bound."""
import struct

from tools import campaign_tactical_force_speech as speech
from tools.campaign_load_payload import MAX_PACKAGE


PARENT_SHA = speech.IMAGE_SHA
IMAGE_SHA = '56cd43c47e1fbba9ea87761a32c9d6c98bbedd3f9a527ca8887b4e61f917739e'
# The shared capture emitter is copied into the first-Bunker and successive
# entry images. Keep both active and chained versions at the same bound.
SITES = (0x15c4361, 0x15ce3f2, 0x15d5410, 0x15eb410, 0x16013b3)
PREFIX = bytes.fromhex('4018580185c07410')
SUFFIX = bytes.fromhex('7709833d44185801007416')
PREVIOUS = bytes.fromhex('3d00002000')


def overlay(raw):
    """Change the byte-count immediate, retaining zero/high-word rejection."""
    pe = speech.PE
    if pe.pe.sha(raw) != PARENT_SHA:
        raise ValueError('Exact campaign native capture predecessor required')
    result = bytearray(raw)
    expected = PREFIX + PREVIOUS + SUFFIX
    for site in SITES:
        at = pe.offset(raw, site-len(PREFIX), len(expected))
        if raw[at:at+len(expected)] != expected:
            raise ValueError(f'Exact native capture size guard required at {site:#x}')
        struct.pack_into('<I', result, at+len(PREFIX)+1, MAX_PACKAGE)
    result = bytes(result)
    if pe.pe.sha(result) != IMAGE_SHA:
        raise ValueError('Exact campaign native capture-size image required')
    return result
