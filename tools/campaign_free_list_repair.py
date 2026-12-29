"""V1.1: saves that V1 wrote with a destroyed vehicle on the map are corrected in the copy that is loaded.

Before ``campaign_vehicle_save_pure`` the game made a new wreck overlay while it was writing the World: the file's header names as
free head a slot that the same file writes as that overlay.  The rest of the table is complete.  The game loads such a file but
loses hundreds of slots, and the launcher refuses it.

Exactly this contradiction is corrected, and only when the correction is fully determined by the file: the head slot is written as
an overlay attached to a vehicle of the file; all empty slots lie on one chain that starts at the only empty slot no empty slot
points to and ends at 0; and the header's live count equals the occupied slots or one less.  Then the head becomes that start and
the live count the number of occupied slots (four bytes of the World's payload).  Every other file is returned as it is, so the
usual checks refuse it.  The player's file is never written: ``campaign_bunker_load.members`` uses this for the Worlds it hands
on, so both PCs receive the same corrected bytes.
"""
import hashlib
import struct
import zlib

from tools import mission_original_squad as native

HEADER = b'<saveh>\x002\0'
WORLD = b'<world>\0'
_DONE = {}                               # SHA-256 of a World file -> its corrected bytes, or None when it is not the shape above
_NOTES = []                              # corrections not yet told to the launcher's log
LIMIT = 256
LAYER = 'campaign_vehicle_save_load'


def drain():
    """The corrections made since the last call, one line each (each file once per run)."""
    notes = _NOTES[:]
    del _NOTES[:len(notes)]
    return notes


def _correct(raw):
    """(corrected bytes, old head, new head, old live, new live), else None."""
    if not raw.startswith(HEADER) or raw.count(WORLD) != 1:
        return None
    try:
        world = native.saved_world(raw)
        classes, header, limit, live, head, slots, _ = native.slot_table(world)
        overlay = slots.get(head)
        if overlay is None or overlay.table is None or classes[overlay.kind] != 'Overlay':
            return None                  # a sound head, or other damage
        attached = overlay.table.fields.get('Attached')
        if attached is None or len(attached.raw) != 4:
            return None
        index, generation = struct.unpack('<HH', attached.raw)
        vehicle = slots.get(index)
        if vehicle is None or vehicle.table is None or vehicle.generation != generation or classes[vehicle.kind] != 'Vehicle':
            return None
        empty = {i for i, slot in slots.items() if slot.table is None}
        occupied = len(slots) - len(empty)
        starts = empty - {slots[i].link for i in empty}
        if occupied - live not in (0, 1) or len(starts) != 1:
            return None
        start = current = next(iter(starts))
        chain = set()
        while current:
            if current not in empty or current in chain:
                return None
            chain.add(current)
            current = slots[current].link
        if chain != empty:
            return None
        payload = bytearray(world.payload)
        payload[header:header + 6] = struct.pack('<HHH', limit, occupied, start)
        at = raw.index(WORLD)
        lengths_end = raw.index(b'\0', at + len(WORLD)) + 9          # version, then the two payload lengths (unchanged)
        corrected = raw[:lengths_end] + zlib.compress(bytes(payload), 9)
        native.entity_file(native.saved_world(corrected))            # the usual strict check, on the result
    except (ValueError, KeyError, IndexError, struct.error):
        return None
    return corrected, head, start, live, occupied


def _loader_fixed():
    """A corrected World can have its free head anywhere: only the game with ``campaign_vehicle_save_load`` reads it soundly.

    The repair therefore exists only together with that layer (they ship together or not at all); without it the file stays refused.
    """
    from tools import campaign_release_v1 as release      # lazy: the registry imports the layers
    return LAYER in release.NAMES


def mend(name, raw):
    """``raw`` (the save file of one World, member ``name``), corrected if and only if it has the shape above."""
    if not _loader_fixed():
        return raw
    key = hashlib.sha256(raw).digest()
    if key in _DONE:
        return _DONE[key] or raw
    result = _correct(raw)
    while len(_DONE) >= LIMIT:
        del _DONE[next(iter(_DONE))]
    _DONE[key] = None if result is None else result[0]
    if result is None:
        return raw
    corrected, head, start, live, occupied = result
    _NOTES.append(f'repaired the entity free list of {name} in the loaded copy (saved with a destroyed vehicle): '
                  f'head {head} -> {start}, live {live} -> {occupied}; your save file is unchanged')
    return corrected
