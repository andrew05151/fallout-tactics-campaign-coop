"""Alpha 04 Hotfix 4: move the interaction scratch out of the campaign transfer buffer.

The Load delivery carries the campaign envelope in a native buffer at ``0xd30000`` (up to ``MAX_ENVELOPE``, 8 MB).  The
later interaction layers (window hold, Bunker and field barter, queued clicks, encounter merchants) took ``0xf00000``
to ``0xf00548`` as unused scratch: it is byte 1,900,544 of that buffer.  A larger envelope is overwritten while it waits to
be verified, the Guest refuses it silently and stays at "Verifying campaign data" (found natively by the Track B preparation review entering Newton with a 1,909,972 byte envelope; 38 bytes differed, all in
that range).  Not specific to any mission: every campaign whose compressed envelope grows past the offset meets it, and the
Alpha 04 human campaign was already at 1,320,428 bytes at Mardin.

Every reference to the scratch in the accepted pages is rebased by one constant to ``0xd28000``: zero-filled writable
memory of the same section, below the buffer and above everything the delivery code uses.  The sites are found in the
composed image and pinned by their digest, so any other layout is refused.  The appended page is empty.
"""
import hashlib
import struct

from tools import campaign_hotfix_layer as hotfix
from tools.campaign_session_lifecycle import offset

BUFFER = 0xd30000
OLD, SPAN, NEW = 0xf00000, 0x1000, 0xd28000
PAGES = tuple(range(0x16a7000, 0x16b3000, hotfix.PAGE))       # the accepted pages that hold the interaction layers
COUNT = 457
DIGEST = '027bc1ad3c54e5c4932253779bfe59c93985ccbed16f7d4f7e0519bc3bfb13d6'


def sites(raw):
    """(virtual address, referenced address) of every 32-bit word in ``PAGES`` that points into the old scratch."""
    found = []
    for page in PAGES:
        at = offset(raw, page, hotfix.PAGE)
        body = raw[at:at + hotfix.PAGE]
        index = 0
        while index <= hotfix.PAGE - 4:
            value, = struct.unpack_from('<I', body, index)
            if OLD <= value < OLD + SPAN:
                found.append((page + index, value))
                index += 4
            else:
                index += 1
    return found


def digest(found):
    return hashlib.sha256(b''.join(struct.pack('<II', *site) for site in found)).hexdigest()


def verify(raw):
    found = sites(raw)
    if len(found) != COUNT or digest(found) != DIGEST:
        raise ValueError('Exact accepted interaction scratch references required')     # refuses a second application
    return found


def plan(raw):
    patches = [(address, struct.pack('<I', value - OLD + NEW)) for address, value in verify(raw)]
    return bytes(hotfix.PAGE), patches


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)


HOOK_SPANS = ()
