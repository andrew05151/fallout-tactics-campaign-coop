"""Alpha 5 Checkpoint 2: campaign M10-M15 (original files 11, 12, 15, 16, 17, 19) join the admitted later stories after
Springfield.  The ``campaign_story_m1015_*`` tail layers each append one page after the composed image and re-point the
sites that enter Springfield's pages (re-derived from the Track B preparation, which followed Jefferson's); the accepted
pages keep their bytes.  All six have fewer than 38 controllers (the width layer answers 39) and use the shared Guest
team 1.
"""
from tools import campaign_story_springfield as springfield
from tools import campaign_story_table as stories

NEW = ('mission11', 'mission12', 'mission15', 'mission16', 'mission17', 'mission19')
STEMS = springfield.STEMS + NEW


def chosen():
    return tuple(stories.BY_STEM[stem] for stem in STEMS)
