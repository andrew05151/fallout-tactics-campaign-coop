"""Alpha 4: the admitted later stories grow to Macomb, Peoria, Quincy, Mardin and St. Louis (three tail layers' shared
list).  The earlier story pages keep their bytes.  Each ``campaign_story_stlouis_*`` layer appends a page for this set and
re-points exactly the sites that enter the Mardin page, after proving that they still do.  St. Louis has 33 original
controllers, so the width layer's 39 applies.
"""
from tools import campaign_story_table as stories

STEMS = ('mission04', 'mission05', 'mission06', 'mission07', 'mission09')


def chosen():
    return tuple(stories.BY_STEM[stem] for stem in STEMS)
