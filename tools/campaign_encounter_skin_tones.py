"""Release V1: random-encounter people have natural skin tones (owner approved).

The routine that dresses a random encounter's units draws one of eight colour presets for the block at ``+0xc7`` (``0x6ae3f4``,
``and ecx,7``).  The first four presets are natural skin (255/200/120, 200/150/90, 125/80/20, 50/30/10); the other four paint people
yellow, pink, green and white (presets at ``0x8bd2e0``, built by ``0x61d8c0``).  The mask becomes ``and ecx,3``: the same random
draw, so the sequence and both games' agreement are unchanged, and only the natural four are picked.  Faces keep their variety,
which the patch item that forces one preset would remove.  The hair block draw (``+0xdb``) is left alone.  In place, no page.
"""
from tools.campaign_session_lifecycle import offset

SITE = 0x6ae3f4
OLD, NEW = bytes.fromhex('83e107'), bytes.fromhex('83e103')            # and ecx,7 -> and ecx,3
HOOK_SPANS = ((SITE, len(OLD)),)
PAGES = 0
# The draw before and the preset read after, as this change relies on them.
CONTEXT_BYTES = {
    0x6ae3e7: bytes.fromhex('81e107000080'),                         # and ecx,0x80000007 (signed rest of eight)
    0x6ae3f7: bytes.fromhex('8d04898b0c85e0d28b00'),                 # lea eax,[ecx+ecx*4] ; mov ecx,[eax*4+0x8bd2e0]
}


def verify(raw):
    for address, expected in ((SITE, OLD), *CONTEXT_BYTES.items()):
        at = offset(raw, address, len(expected))
        if raw[at:at + len(expected)] != expected:
            raise ValueError(f'Exact encounter colour draw required at {address:#x}')


def plan(raw):
    verify(raw)
    return [(SITE, NEW)]


def _append(raw):
    out = bytearray(raw)
    for address, data in plan(raw):
        at = offset(raw, address, len(data))
        out[at:at + len(data)] = data
    return bytes(out)
