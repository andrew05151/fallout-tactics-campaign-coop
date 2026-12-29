"""Bunker Epsilon (``bunker05``): the Unofficial Patch dialogue corrections the foundation stream owns (rows UP-E1, UP-E2).

Plain data like the mission files (``tools/mission_m16_canyon_city.py`` ...): ``FIXES`` is {stem: {engine: {table name: rows}}} and
``mission_m1620_rows`` merges it into ``mission_authoring_fixes`` (engine ``'authoring'``, table ``SPEECH_SWAPS``).  Each row was checked
against the genuine ``bunker05.mis`` and the patch's own source: the node holds the shipped key in that slot, the key that belongs there is
written in the locale file, and the shipped key is a sibling's line.  Nothing else of the node changes; the engine is idempotent and refuses
a node that holds neither the shipped nor the corrected key.

UP-E1 (``fixes_1_3.js``): the second guard's fifth line is the first guard's.
UP-E2 (``fixes_1_8.js``): the second brother's second line repeats his first, and his situation C opens with the first brother's line.
UP-E3 (``centreSleepers``): two of the BOS melee actors (slots 81 and 90) move by one coordinate each (the finished map's values; engine
``FIELD_VALUES`` of ``mission_m1015_fixes``).
UP-6b (``fixes_1_6.js``): the crowbar placed in the Bunker (slot 296) gets the impact sound of its second attack (``NESTED_VALUES``).
UP-E4 (``hideInvisibleTiles``): the 146 placements of the tile named "Invisible Tile" change their flags byte from 00 to a1 (``PLACEMENT_FLAGS``
of ``mission_m1015_fixes``; nothing moves, no length change).
"""
_ROTATION = '2ebd3bb300000000000080bf00000000ffff7f3f000000000000803f000000002ebd3bb3'      # the first 36 bytes of a frame: the rotation matrix, then x, y, z as floats

FIXES = {
    'bunker05': {
        'm1015': {
            # UP-E3: (selector, key, shipped frame, finished frame): x 95.75 -> 96.75 (slot 81), x 100.5 -> 101.5 (slot 90)
            'FIELD_VALUES': (
                ((81, 'bos_03_melee.ent'), 'frame', bytes.fromhex(_ROTATION + '0080bf420000024200401e43'),
                 bytes.fromhex(_ROTATION + '0080c1420000024200401e43')),
                ((90, 'bos_03_melee.ent'), 'frame', bytes.fromhex(_ROTATION + '0000c9420000014200801843'),
                 bytes.fromhex(_ROTATION + '0000cb420000014200801843')),
            ),
            # UP-6b: the crowbar placed in the Bunker (slot 296, generation 20) lacks its second attack's impact sound (the other three weapons of the
            # patch's list are in ``mission_m1620_shared_rows.SOUND_ROWS``): ((slot, generation, template), key, nested key, shipped, corrected)
            'NESTED_VALUES': (((296, 20, 'crowbar.ent'), 'Mode[1]', 'Impact Sound FX', bytes(4), bytes.fromhex('05000000') + b'punch'),),
            # UP-E4: (tile-name part, minimum corner or None, shipped flags, finished flags, placements)
            'PLACEMENT_FLAGS': (('Invisible Tile', None, 0x00, 0xa1, 146),),
        },
        'authoring': {
            'SPEECH_SWAPS': (
                ('Guard02_A00_F', ((4, 'B05_Guard01_A04', 'B05_Guard02_A04'),)),
                ('Brother02_B00_F', ((1, 'B05_Brother02_B00', 'B05_Brother02_B01'),)),
                ('Brother02_C00_F', ((0, 'B05_Brother01_C00', 'B05_Brother02_C00'),)),
            ),
        },
    },
}
