"""Place the Guest controller at index 38 in missions that already define an original controller there.

M5 Peoria and M6 Quincy define 48 original controllers and M7 Mardin 54, so player index 38 (the project-wide Guest seat)
is an original NPC controller in them.  The original controller is *moved* to index ``count`` (the first free index after
the originals) and every reference to it is rewritten, then the Guest takes index 38.  References are exactly:
``Player Index`` integer properties (type 3) equal to 38 and type-17 player selectors ``01 26`` and ``02 26`` (M7's
``Free Prisoners`` trigger repeats the same three controller commands once per selector mode for the same controller
``(P) Fodder C1 (I)``); everything else is carried byte for byte.  Same-length rewrites only, plus the controller record move and the controller count.
"""
import struct

from tools import mission_freeport_continuation as f

m = f.m
GUEST = 38


def references(tables):
    """Every (offset, length, kind) of a reference to player 38 in the given property tables."""
    found = []
    for table in tables:
        for key, field in table.fields.items():
            if key == 'Player Index' and field.kind == 3 and len(field.raw) == 4 and field.integer() == GUEST:
                found.append((field.offset, 4, 'index'))
            elif field.kind == 17 and len(field.raw) == 2 and field.raw[0] in (1, 2) and field.raw[1] == GUEST:
                found.append((field.offset + 1, 1, 'selector'))
    return found


# Scott City (M18) has 75 original controllers (76 with the Guest); the emitted range checks accept up to 96 records
# (``campaign_story_m1620_width``).  Earlier stories need at most 55.
MAXIMUM = 96


def relocation_edits(payload, tables, rows, end, count_at, guest_record):
    """Edit list that moves original controller 38 to index ``len(rows)`` and installs ``guest_record`` at 38.

    ``rows``/``end``/``count_at`` come from ``mission_freeport_continuation.players`` over the original controllers.
    Returns ``(edits, new_index, rewritten)`` for ``mission_freeport_continuation.replace``.
    """
    count = len(rows)
    if count <= GUEST:
        raise ValueError('No original controller at the Guest index to relocate')
    if count + 1 > MAXIMUM:
        raise ValueError('Controller table would exceed the native player bound')
    old = rows[GUEST]
    moved = payload[old['start']:old['end']]
    edits = [(count_at, count_at + 4, struct.pack('<I', count + 1)),
             (old['start'], old['end'], guest_record),
             (end, end, moved)]
    rewritten = {'index': 0, 'selector': 0}
    for offset, length, kind in references(tables):
        value = struct.pack('<I', count) if kind == 'index' else bytes([count])
        edits.append((offset, offset + length, value))
        rewritten[kind] += 1
    return edits, count, rewritten
