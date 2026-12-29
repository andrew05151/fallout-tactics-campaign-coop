"""Alpha 4: the admitted later stories grow to Macomb, Peoria, Quincy and Mardin (three tail layers' shared list).

The earlier story pages keep their bytes.  Each ``campaign_story_mardin_*`` layer appends a page for this set and
re-points exactly the sites that enter the Quincy page, after proving that they still do.  The controller width (55 for
story 7) is already chosen by ``campaign_story_width``.
"""
from tools import campaign_story_table as stories

STEMS = ('mission04', 'mission05', 'mission06', 'mission07')


def chosen():
    return tuple(stories.BY_STEM[stem] for stem in STEMS)
