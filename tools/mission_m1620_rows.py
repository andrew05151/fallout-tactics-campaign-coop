"""Leaf aggregator of the plain-data rows of the five M16-M20 mission files (imports only those files).

``SCRIPTS`` / ``SPEECH`` / ``FIXES`` merge the files (a stem named twice is an error).  The engines ask ``fixes(engine, table)`` for
{stem: rows} of one of their tables; ``mission_story_quests`` asks ``scripts()``; the speech layer asks ``speech()``.
"""
from tools import mission_m16_canyon_city as m16
from tools import mission_m17_buena_vista as m17
from tools import mission_m18_scott_city as m18
from tools import mission_m19_cheyenne_mountain as m19
from tools import mission_m20_vault0 as m20
from tools import mission_bunker_epsilon_rows as epsilon
from tools import mission_m1620_shared_rows as shared

MODULES = (m16, m17, m18, m19, m20)
FIX_MODULES = MODULES + (epsilon,)             # Bunker Epsilon's correction rows (``SCRIPTS`` and ``SPEECH`` belong to the missions)
STEMS = ('mission21', 'mission22', 'mission23', 'mission24', 'mission25', 'mission26')
ENGINES = ('m1015', 'authoring')


def _merged(name, modules=MODULES, stems=STEMS):
    merged = {}
    for module in modules:
        for stem, value in getattr(module, name).items():
            if stem in merged or stem not in stems:
                raise ValueError(f'One row set of an M16-M20 stem required: {name} {stem}')
            merged[stem] = value
    return merged


SCRIPTS, SPEECH = _merged('SCRIPTS'), _merged('SPEECH')
FIXES = _merged('FIXES', FIX_MODULES, STEMS + ('bunker05',))
if set(SCRIPTS) != set(STEMS) or set(SPEECH) != set(STEMS) or set(FIXES) != set(STEMS) | {'bunker05'}:
    raise ValueError('Every M16-M20 stem needs scripts, speech and fix rows')
for _stem, _engines in FIXES.items():
    if set(_engines) - set(ENGINES):
        raise ValueError('Known correction engines required: ' + _stem)


def scripts():
    return dict(SCRIPTS)


def speech():
    """{story number: ((unit, node, modal), ...)} of the stories that author forced speech."""
    return {int(stem[-2:]): tuple(rows) for stem, rows in SPEECH.items() if rows}


def fixes(engine, table):
    """{stem: rows} of one table of one engine (stems without rows are absent)."""
    rows = {stem: tuple(engines[engine][table]) for stem, engines in FIXES.items()
            if engine in engines and engines[engine].get(table)}
    for stem, engines in shared.FIXES.items():           # the rows every map needs (``mission_m1620_shared_rows``), after the mission file's own
        if engines.get(engine, {}).get(table):
            rows[stem] = rows.get(stem, ()) + tuple(engines[engine][table])
    return rows
