"""V1.1: the launcher writes one line when ``campaign_message_tick_release`` released a message window whose ticks differed.

Reads three state words of the running game (read only); no game layer and no assembler here.
"""
import struct
import sys

from tools import campaign_alpha5_state as alpha5

STATE = alpha5.BLOCK + 0xac0                        # campaign_message_tick_release's words (0xac0..0xaef)
RELEASES = STATE + 0x18                             # count, this game's tick, the partner's tick
TEXT = 'co-op message window released with different ticks'


def capture(memory):
    return struct.unpack('<III', memory.read(RELEASES, 12))


class Log:
    def __init__(self):
        self.seen = 0

    def service(self, reader):
        count, own, partner = reader()
        if count <= self.seen:
            return None
        self.seen = count
        detail = f'{TEXT}: this game tick {own}, partner tick {partner} (release {count})'
        print('Co-op: ' + detail, file=sys.stderr, flush=True)
        return dict(status='released', detail=detail)
