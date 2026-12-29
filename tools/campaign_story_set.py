"""Alpha 4: the admitted later stories grow from Macomb to Macomb and Peoria (three tail layers' shared helpers).

The accepted story pages (``campaign_story_departure``, ``campaign_story_identity``, ``campaign_story_lobby``) keep their
bytes.  Each ``campaign_story_set_*`` layer appends a page for the wider set and re-points exactly the sites that enter
the accepted page, after proving that they still do.
"""
import struct

from tools import campaign_story_table as stories
from tools.campaign_hotfix_layer import PAGE
from tools.campaign_session_lifecycle import offset

STEMS = ('mission04', 'mission05')


def chosen():
    return tuple(stories.BY_STEM[stem] for stem in STEMS)


def entered_page(raw, sites, opcode):
    """The page every ``(site, length)`` currently enters through ``opcode rel32`` (plus NOP filler), else an error."""
    targets = []
    for site, length in sites:
        at = offset(raw, site, length)
        piece = raw[at:at + length]
        if piece[0] != opcode or piece[5:] != b'\x90' * (length - 5):
            raise ValueError(f'Exact accepted story entry required at {site:#x}')
        targets.append(site + 5 + struct.unpack_from('<i', piece, 1)[0])
    page = min(targets) & ~(PAGE - 1)
    if any(not page <= target < page + PAGE for target in targets):
        raise ValueError('The accepted story sites must enter one page')
    return page, tuple(targets)
