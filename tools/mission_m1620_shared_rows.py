"""Correction rows every M16-M20 map needs, kept out of the five mission files (the mission streams own those).

Plain data in the shape of ``FIXES`` of the mission files ({stem: {engine: {table: rows}}}); ``mission_m1620_rows.fixes`` appends these rows
to the rows of the mission files, so a mission file never repeats them.  The rules are fail-closed and idempotent (they are the engine's
own insertion rule, see ``mission_m1015_fixes.ENTITIES``).

UP-6a (Unofficial Patch ``fixes_1_6.js``, "item copies brought in line with their item files"): the placed copies of ``ammo2mmEC`` and
``ammoFlamer`` lack the ``Ammo Variant`` the item file the game loads (the loose copy in ``core/entities/items/Ammo``) has.  The rows insert
it in front of ``esbin`` after ``Effect`` (the item file's own property order), with the item file's own value, in the six maps that hold
such copies: mission21 x1, mission22 flamer x2, mission23 x1, mission24 x4, mission25 x3, mission26 x1 (the stems are the patch's list; the
earlier maps' flamer copies of mission10/12/17/19 belong to the accepted baseline and are not touched).  See
``poc/missions16-20/FOUNDATION.md`` for what BOS.exe does with the field.
"""


def _text(value):
    value = value.encode('latin-1')
    return len(value).to_bytes(4, 'little') + value        # the string property layout: u32 length, bytes (no terminator)


def _row(template, value):
    return ((template,), 'Ammo Variant', 9, _text(value), ('esbin',), ('Effect',))


AMMO_ROWS = (_row('ammo2mmEC.ent', 'Full Metal Jacket'), _row('ammoFlamer.ent', 'Flame'))

# UP-6b (the same patch file): the second attack of four placed melee weapons ("thrust"/"claw", ``Mode[1]``) has an empty ``Impact Sound FX``
# while the first attack's is ``punch``.  Exact data rows of ``NESTED_VALUES`` (``(slot, generation, template)``, key, nested key, shipped, corrected):
# only that nested string changes.  The patch's finished maps hold exactly these four (``poc/missions16-20/evidence/unofficial_patch_map_diff.txt``;
# the fourth, Bunker Epsilon's, is in ``mission_bunker_epsilon_rows.py``); the generations are the original maps'.
SOUND_ROWS = {'mission23': (((425, 90, 'crowbar.ent'), 'Mode[1]', 'Impact Sound FX', _text(''), _text('punch')),),
              'mission25': (((717, 46, 'microSledge.ent'), 'Mode[1]', 'Impact Sound FX', _text(''), _text('punch')),
                            ((1962, 46, 'clawHammer.ent'), 'Mode[1]', 'Impact Sound FX', _text(''), _text('punch')))}

FIXES = {stem: {'m1015': {'ENTITIES': AMMO_ROWS}}
         for stem in ('mission21', 'mission22', 'mission23', 'mission24', 'mission25', 'mission26')}
for _stem, _rows in SOUND_ROWS.items():
    FIXES[_stem]['m1015']['NESTED_VALUES'] = _rows
