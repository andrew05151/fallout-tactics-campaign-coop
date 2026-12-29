"""Small terminal-state overlay over the preserved Windows-valid WinPE1 image.

The normal mission remains separate from the developer ending scenario. This
composition adds the accepted M1 survivor gate and Bunker camera initialization.
"""
import hashlib
import json
from pathlib import Path

from tools import campaign_m1_survivor_handoff as m1
from tools import campaign_bunker_empty_view as bunker
from tools import campaign_bunker_cache_once as cache_once
from tools import campaign_terminal_recruit_pool as pool
from tools import campaign_bunker_ai_deadline as ai_deadline
from tools import campaign_m1_auto_capture as m1_auto
from tools import campaign_m1_new_session as m1_new
from tools import campaign_m1_auto_pairing as m1_pairing

SOURCE_SHA=m1.SOURCE_SHA
IMAGE_SHA='d8d25ec374178256772ab0e359b238839e6ca9b9f4155c01182661a84255799a'
DATA=m1.DATA
ADDRESS=m1.ADDRESS
HOOKS=((bunker.HOOK,len(bunker.ORIGINAL)),(cache_once.HOOK,len(cache_once.ORIGINAL)),
       (pool.M1_HOOK,len(pool.M1_ORIGINAL)),(pool.POOL_HOOK,len(pool.POOL_ORIGINAL)),
       (ai_deadline.SITE,len(ai_deadline.BEFORE)),*m1_auto.HOOKS,*m1_pairing.HOOKS)


def source_identity():
    files={Path(module.__file__).name:hashlib.sha256(Path(module.__file__).read_bytes()).hexdigest()
           for module in (m1,bunker,cache_once,pool,ai_deadline,m1_auto,m1_new,m1_pairing)}
    files[Path(__file__).name]=hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    return hashlib.sha256(json.dumps(files,sort_keys=True,separators=(',',':')).encode()).hexdigest()


def transform(raw):
    first,one=m1.transform(raw)
    focused,two=bunker.transform(first)
    cached,three=cache_once.transform(focused)
    result,four=pool.transform(cached)
    result,five=ai_deadline.transform(result)
    result,six=m1_auto.transform(result)
    result,seven=m1_pairing.transform(result)
    if hashlib.sha256(result).hexdigest()!=IMAGE_SHA:
        raise ValueError('Exact terminal-state candidate differs')
    return result,dict(image_sha256=IMAGE_SHA,parent_image_sha256=SOURCE_SHA,
        m1_survivor=one,bunker_empty_view=two,bunker_cache_once=three,recruit_pool=four,
        bunker_ai_deadline=five,
        m1_automatic_capture=six,
        m1_automatic_pairing=seven,
        source_identity=source_identity(),
        limits='Native acceptance is separate; Windows/human acceptance is pending.')
