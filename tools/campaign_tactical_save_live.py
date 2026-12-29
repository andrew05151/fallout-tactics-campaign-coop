"""Private live-continuation test after a qualified tactical writer completes."""
import struct

from tools import campaign_tactical_save as tactical
from tools.campaign_unified_sources import sha


PARENT_SHA = '305abbc88cca3fd2186b2daf85d21f03f95079000808a86d58c5397a691a1b57'
SUCCESS = 0x161050e
ORIGINAL = b'\xc7\x05' + struct.pack('<II', tactical.DATA+76, 1)


def overlay(raw):
    """Let the original menu close release the hold after a successful write."""
    if sha(raw) != PARENT_SHA:
        raise ValueError('Exact reviewed tactical writer preservation image required')
    at = tactical.lifecycle.offset(raw, SUCCESS, len(ORIGINAL))
    if raw[at:at+len(ORIGINAL)] != ORIGINAL:
        raise ValueError('Exact successful writer hold instruction required')
    # Stop adding a hold on success. A previously latched failure still
    # requires a cold restore even if a subsequent write reports success.
    out = bytearray(raw)
    out[at:at+len(ORIGINAL)] = b'\x90'*len(ORIGINAL)
    return bytes(out)
