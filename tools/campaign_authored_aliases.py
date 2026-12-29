"""Original-derived lobby alias bases for the authored special encounters the Alpha 3.1 builder supports.

Both players need the alias terrain base of a special *before* joining its temporary room, so the installer
generates them from the user's original campaign archive (never shipped).  Supported: every original special
whose lobby metadata `_authored_base` accepts: T01-T04 and Z01-Z27 except Z13 (not an original encounter) and
Z18 (its own script uses team eight, which the co-op seat reserves).  Z18 is refused by the admission and keeps
the Alpha 3 decline behavior.  It stays in ``campaign_checkpoint.SPECIAL_LOCATION_NAMES`` on purpose: that set says which discovered
special rows a campaign file may carry, and the original game records Z18's row on the map before the click is refused (Neon final
review L7; ``tests/test_alpha5_nr_c_special_registry.py``).
"""
from tools import mission_random_encounter_continuation as continuation

CODES = tuple(['T01', 'T02', 'T03', 'T04'] + [f'Z{n:02d}' for n in range(1, 28) if n not in (13, 18)])


def names():
    return tuple('core/' + continuation.authored_base_name(continuation.checkpoint.special_cache_name(code), authored_mode=mode)
                 for code in CODES for mode in (3, 1))


def files(archive):
    result = {}
    for code in CODES:
        raw = continuation._original_base(archive, f'campaigns/missions/special/Mission{code}.mis')
        base, _ = continuation._authored_base(raw)
        for mode in (3, 1):
            result['core/' + continuation.authored_base_name(continuation.checkpoint.special_cache_name(code), authored_mode=mode)] = base
    return result
