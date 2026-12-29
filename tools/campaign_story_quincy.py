"""Alpha 4: the admitted later stories grow to Macomb, Peoria and Quincy (three tail layers' shared list).

The earlier story pages keep their bytes.  Each ``campaign_story_quincy_*`` layer appends a page for this set and
re-points exactly the sites that enter the Macomb-and-Peoria page, after proving that they still do.  The controller
width (49 for story 6) is already chosen by ``campaign_story_width``.
"""
from tools import campaign_story_table as stories

STEMS = ('mission04', 'mission05', 'mission06')


def chosen():
    return tuple(stories.BY_STEM[stem] for stem in STEMS)
