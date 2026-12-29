"""Tile placements of a native World payload (read only): the tile-name table and the 56-byte placement records of the map regions.

Layout (verified on the original and finished maps of bunker05 and mission21, and on a genuine saved Bunker World):

* the tile-name table: ``<u32 length><path>`` entries (``tiles/...``) in front of the first ``<tile>`` definition; as many entries as
  ``<tile>`` definitions;
* the maps's regions: ``<region>\\0`` ``8\\0`` ``<u32 count>`` and ``count`` records of 56 bytes (back to back; the next ``<region>`` follows
  the last record).  A record: ``u16 tile`` (the tile-name table index + 1), ``u8 flags`` (offset 2), ``u8`` (a second byte, 0 to 8 seen), the minimum corner
  ``x, y, z`` (``i32`` at 4, 8, 12), the maximum corner (16, 20, 24) and 32 more bytes.

Nothing is written here; ``tools/mission_m1015_fixes.py`` edits the flags byte (``PLACEMENT_FLAGS``) through this reader.  Fail-closed: any
deviation from the layout above raises ``ValueError``.
"""
import re
import struct

RECORD = 56
FLAGS_AT = 2
MIN_AT = 4


class Placement:
    __slots__ = ('offset', 'tile', 'flags', 'minimum', 'maximum')

    def __init__(self, offset, tile, flags, minimum, maximum):
        self.offset, self.tile, self.flags, self.minimum, self.maximum = offset, tile, flags, minimum, maximum


def tile_names(payload):
    """The tile paths in table order (checked against the number of ``<tile>`` definitions)."""
    definitions = [m.start() for m in re.finditer(rb'<tile>\x00', payload)]
    at = payload.find(b'tiles/')
    if not definitions or at < 4:
        raise ValueError('Native tile table required')
    at -= 4
    names = []
    while at + 4 < len(payload):
        length = struct.unpack_from('<I', payload, at)[0]
        if not 4 < length < 400 or payload[at + 4:at + 10] != b'tiles/':
            break
        names.append(payload[at + 4:at + 4 + length].decode('latin-1'))
        at += 4 + length
    if at != definitions[0] or len(names) != len(definitions):
        raise ValueError('Native tile table required')
    return names


def placements(payload):
    """Every placement of every region, in file order.  A saved World (``<sgd>``) holds no tile table and no regions (the map geometry
    is loaded from the map file): it returns ``([], [])``."""
    if b'<tile>\x00' not in payload and b'<region>\x00' not in payload:
        return [], []
    names = tile_names(payload)
    found = []
    regions = list(re.finditer(rb'<region>\x00', payload))
    if not regions:
        raise ValueError('Native map regions required')
    for match in regions:
        at = match.end()
        if payload[at:at + 2] != b'8\x00':
            raise ValueError('Native region version required')
        count = struct.unpack_from('<I', payload, at + 2)[0]
        at += 6
        if at + RECORD * count > len(payload):
            raise ValueError('Native region records required')
        for index in range(count):
            offset = at + RECORD * index
            tile, flags, _ = struct.unpack_from('<HBB', payload, offset)
            if not 1 <= tile <= len(names):
                raise ValueError('Native placement record required')
            found.append(Placement(offset, tile - 1, flags, struct.unpack_from('<3i', payload, offset + MIN_AT),
                                   struct.unpack_from('<3i', payload, offset + 16)))
    return names, found
