"""V1.2: the Host's "no Guest has arrived" card after an in-game Load comes at 75 s instead of 120 s.

When the Guest's game is gone at the start of an in-game Load the Host has no channel to him: the old session is closed and he never
joins the new room.  Only the clock can tell.  A Guest who follows a Load searches for the room for ``LOAD_DISCOVERY_MS`` (60 s,
``campaign_seamless_load``), from when its session ended, which is before the Host's room is open.  75 s of an open room with no Guest
therefore leaves at least 15 s of margin for a slow PC, and nobody is searching any more.

Nothing ends here: the card is the curtain's own "Leave the co-op transition?"; Esc keeps waiting and a Guest can still join.  The
clock is unchanged: it starts with the open room (reconnect state 8), starts again when a Guest arrives and leaves, and
``campaign_transfer_progress`` restarts it at every report of a Guest who is receiving.

One constant of ``campaign_seamless_load``'s page changes (``cmp eax,120000`` at ``0x16d08ec``); the page appended holds nothing.
"""
import struct

from tools import campaign_alpha5_state as state
from tools import campaign_hotfix_layer as hotfix
from tools.campaign_session_lifecycle import offset

CARD_MS, DISCOVERY_MS = 75000, 60000
SITE = 0x16d08ec
OLD = b'\x3d' + struct.pack('<I', 120000)                                      # cmp eax,120000
NEW = b'\x3d' + struct.pack('<I', CARD_MS)
HOOK_SPANS = ((SITE, len(OLD)),)
CONTEXT = {
    0x16d08ad: bytes.fromhex('833dc01d580108' '740b'),                          # the open room: cmp [J],8
    0x16d08e6: b'\x2b\x05' + struct.pack('<I', state.SEAMLESS + 172),           # sub eax,[the card's clock]
    0x16d08f1: bytes.fromhex('0f820c020000'),                                   # jb: not yet
    0x16d1308: b'\x3d' + struct.pack('<I', DISCOVERY_MS) + b'\xc3',             # the Guest's search for a Load ends at 60 s
}


def verify(raw):
    for site, expected in ((SITE, OLD), *CONTEXT.items()):
        at = offset(raw, site, len(expected))
        if raw[at:at + len(expected)] != expected:
            raise ValueError(f'Exact lobby card bound required at {site:#x}')


def plan(raw):
    verify(raw)
    return bytes(hotfix.PAGE), [(SITE, NEW)]


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)
