"""Alpha 04 Hotfix 4: the campaign transfer never writes past its own buffer.

The delivery code accepts an envelope of up to ``MAX_ENVELOPE`` bytes at ``0xd30000``; the loading curtain keeps its
function pointers from ``0x1540000``, sixteen bytes short of that.  The emitted receive, export and Host file-read checks
now stop at ``campaign_load_payload.CARRIER_BYTES``, one byte under the buffer: the Host reads one byte more than the
declared size to detect trailing data.  Only the six immediates of those checks change (two copies of the delivery code).
"""
import struct

from tools import campaign_load_payload as payload
from tools.campaign_session_lifecycle import offset

# (address of the 32-bit immediate, the compare's opcode bytes before it)
SITES = ((0xd1e79c, 'cmp-memory'), (0xd1ec63, 'cmp-eax'), (0xd1f057, 'cmp-eax'),
         (0x15be79c, 'cmp-memory'), (0x15bec63, 'cmp-eax'), (0x15bf05f, 'cmp-eax'))
OLD = struct.pack('<I', payload.MAX_ENVELOPE)
NEW = struct.pack('<I', payload.CARRIER_BYTES)
HOOK_SPANS = tuple((va, 4) for va, _ in SITES)


def _append(raw):
    out = bytearray(raw)
    for va, kind in SITES:
        before = 6 if kind == 'cmp-memory' else 1
        at = offset(raw, va - before, before + 4)
        opcode = raw[at:at + (2 if kind == 'cmp-memory' else 1)]
        if opcode != (b'\x81\x3d' if kind == 'cmp-memory' else b'\x3d') or raw[at + before:at + before + 4] != OLD:
            raise ValueError('Exact delivery size check required')
        out[at + before:at + before + 4] = NEW
    return bytes(out)
