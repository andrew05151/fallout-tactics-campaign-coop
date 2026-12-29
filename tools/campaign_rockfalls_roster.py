"""Current-ID Rock Falls preparation using the existing native mission adapter.

Pure byte preparation only. This does not yet connect context3 to the combined
native admission/session lifecycle or prove current-lineage M3 gameplay.
"""
from tools import campaign_freeport_roster as shared
from tools import campaign_checkpoint as checkpoint
from tools import mission_rockfalls_continuation as native
from tools import mission_rockfalls_quests as quests

WORLD='mission03.sav'
BASE_NAME=native.BASE_NAME
ROCKFALLS=shared.Mission(3,'rockfalls',WORLD,checkpoint.ROCKFALLS_MAP,
    'campaigns/missions/core/mission03.mis',18,native.CONTROLLERS,
    (0,2)+(1,)*25,native,quests.adapt_roster)


def prepare(raw,ownership):
    return shared.prepare(raw,ownership,mission=ROCKFALLS)


def embedded_ownership(raw):
    return shared.embedded_ownership(raw,mission=ROCKFALLS)
