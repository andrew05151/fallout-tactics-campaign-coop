"""Alpha 4 Track A: the optional Springfield mission joins the admitted later stories (four tail layers' shared list).  The
earlier story pages keep their bytes.  Each ``campaign_story_springfield_*`` layer appends a page for this set and re-points
exactly the sites that enter the Jefferson page (or, for forced speech, the later-story speech page), after proving that
they still do.  Springfield has 34 original controllers, so the width layer's 39 applies; its story word and file digits
are 8.
"""
from tools import campaign_story_table as stories

STEMS = ('mission04', 'mission05', 'mission06', 'mission07', 'mission09', 'mission10', 'mission08')


def chosen():
    return tuple(stories.BY_STEM[stem] for stem in STEMS)
