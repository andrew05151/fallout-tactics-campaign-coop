"""Release V1: a sound is stopped before its memory is freed (the St. Louis crash in the sound library, backlog 7.7).

The stock routine that ends one sound slot (``0x756690``, ECX = the slot, 13 direct callers, no arguments or result) released the
sound data (``[slot+0x18]``) first and only then told the Miles library to stop the 2D sample (``[slot+0x1c]``) and the 3D sample
(``[slot+0x20]``) that play from it.  A mixer thread can still be reading the freed buffer in between, which faults inside
``Mss32.dll`` (reproduced with the game's own library outside the game, see ``poc/alpha5/ALPHA5_HF1_PLAYTEST_INVESTIGATION.md``
2.3 and 8.4).  The same instructions now run in the other order, in the same 64 bytes: stop the 2D sample, stop the 3D sample and
its position updates, then release the data.  The library's end-of-sound callbacks only mark records, so calling them while
stopping is safe.  Active everywhere, also in Solo Play: there is no co-op condition.

In place, no page.  Literal bytes (the launcher has no assembler); the tests compare them with an assembly of the new order.
"""
from tools.campaign_session_lifecycle import offset

SITE = 0x756690
OLD = bytes.fromhex(
    '56' '8bf1' '8b4e18' '85c9' '740c' '8b01' 'ff5004' 'c7461800000000'          # release the data first
    '8b461c' '85c0' '7407' '50' 'ff15e0c27f00'                                  # then end_sample
    '8b4620' '85c0' '7413' '50' 'ff15dcc27f00' '8b4e20' '6a00' '51' 'ff15a4c27f00'   # end_3D_sample, position updates off
    '5e' 'c3')
NEW = bytes.fromhex(
    '56' '89ce'
    '8b461c' '85c0' '7407' '50' 'ff15e0c27f00'                                  # end_sample
    '8b4620' '85c0' '7413' '50' 'ff15dcc27f00' '8b4e20' '6a00' '51' 'ff15a4c27f00'   # end_3D_sample, position updates off
    '8b4e18' '85c9' '740c' '8b01' 'ff5004' 'c7461800000000'                     # only now release the data
    '5e' 'c3')
assert len(OLD) == len(NEW) == 64
HOOK_SPANS = ((SITE, len(OLD)),)
PAGES = 0


def verify(raw):
    at = offset(raw, SITE, len(OLD))
    if raw[at:at + len(OLD)] != OLD:
        raise ValueError(f'Exact stock sound stop routine required at {SITE:#x}')


def plan(raw):
    verify(raw)
    return [(SITE, NEW)]


def _append(raw):
    out = bytearray(raw)
    for address, data in plan(raw):
        at = offset(raw, address, len(data))
        out[at:at + len(data)] = data
    return bytes(out)
