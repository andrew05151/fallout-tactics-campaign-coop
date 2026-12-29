"""Alpha 4: every admitted later story, Jefferson included (three tail layers' shared list).  The earlier story pages keep
their bytes.  Each ``campaign_story_jefferson_*`` layer appends a page for this set and re-points exactly the sites that
enter the St. Louis page, after proving that they still do.  Jefferson has 35 original controllers, so the width layer's
39 applies; its story word and file digits are two-digit (10).
"""
from tools import campaign_story_table as stories

STEMS = ('mission04', 'mission05', 'mission06', 'mission07', 'mission09', 'mission10')


def chosen():
    return tuple(stories.BY_STEM[stem] for stem in STEMS)
