"""M16-M20 preparation: campaign missions 21-26 (original files; story numbers 16-20 plus the Calculator) join the admitted later
stories after M10-M15.  The ``campaign_story_m1620_*`` tail layers each append one page after the composed image and re-point the
sites that enter the M10-M15 layers' pages; the accepted pages keep their bytes.  Controller tables: Canyon City, Vault 0 and the
Calculator have fewer than 38 controllers (width 39), Buena Vista and Cheyenne Mountain 40 (width 41) and Scott City 75 (width 76);
the Guest takes the shared team 1 everywhere.  ``campaign_story_m1620_width`` answers these widths.
"""
from tools import campaign_story_m1015 as previous
from tools import campaign_story_table as stories

NEW = ('mission21', 'mission22', 'mission23', 'mission24', 'mission25', 'mission26')
STEMS = previous.STEMS + NEW


def chosen():
    return tuple(stories.BY_STEM[stem] for stem in STEMS)
