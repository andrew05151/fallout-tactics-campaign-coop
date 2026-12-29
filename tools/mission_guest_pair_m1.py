"""Alpha 3.2 New Campaign stage A: the co-op Brahmin Wood (M1) map in which BOTH of the Guest's soldiers (Farsight and Stitch) are owned by Player 38.

Owner decision (2026-11-24): a NEW co-op campaign starts with the Host owning only its protagonist and the Guest owning Stitch and Farsight.  The shipped co-op M1 map
(``BrahminWood-Alpha02-Unified.mis``, sha256 ``aa5baef5...``) gives Stitch to Player 1 together with Mick.  This module produces the sibling map that differs in ONE payload
byte: the ``Player Index`` of the native Actor ``COOP_Stitch`` (entity slot 659, generation 18) becomes 38 (Opus report O, ``poc/alpha32/opus/O_REPORT.md``).  Nothing else in the
mission changes (controller and team records, triggers, zones and every other actor stay byte for byte).  The executable layer ``campaign_guest_pair_m1`` makes the fixed M1 code
accept that ownership and swaps Stitch back to Player 1 at the handoff so the Bunker export (which requires every living party actor to be Player 1) works as before.
"""
import struct

from tools import mission_mode_probe as mode
from tools import mission_original_squad as original
from tools import mission_preservation as m

from tools.mission_preset_registry import BY_KEY as _VARIANTS  # noqa: E402
NAME = _VARIANTS['mick']['file']                 # BrahminWood-NewCampaign-Mick.mis (the default New Campaign map)
STITCH_SLOT, STITCH_GENERATION, STITCH_TAG = 659, 18, 'COOP_Stitch'
HOST_OWNER, GUEST_OWNER = 1, 38
GUEST_PAIR_SHA = 'e4dc508772cc01d0124b71d77a2657f7e444b7a84edba1107e1116b50e53e8ad'


def _stitch(parsed):
    entities = original.entity_file(parsed)
    actor = entities.slots[STITCH_SLOT]
    fields = actor.table.fields
    if (actor.generation != STITCH_GENERATION or fields['Tag Name'].string() != STITCH_TAG
            or fields['Player Index'].integer() not in (HOST_OWNER, GUEST_OWNER)):
        raise ValueError('The native COOP_Stitch actor (slot 659, generation 18, owner 1 or 38) is required')
    return fields['Player Index']


def owner_form(normal):
    """normal: a co-op M1 map whose Stitch is owned by Player 1.  Returns the same map with Stitch owned by Player 38 (exactly one payload byte changes)."""
    before = m.parse(normal)
    field = _stitch(before)
    if field.integer() != HOST_OWNER:
        raise ValueError('The shipped co-op M1 map must give Stitch to Player 1')
    payload = bytearray(before.payload)
    struct.pack_into('<i', payload, field.offset, GUEST_OWNER)
    result = before.header[:-8] + struct.pack('<II', len(payload), len(payload)) + mode._stored_zlib(bytes(payload))
    after = m.parse(result)
    after_field = _stitch(after)
    changed = [i for i in range(len(before.payload)) if before.payload[i] != after.payload[i]] if len(before.payload) == len(after.payload) else None
    if after_field.integer() != GUEST_OWNER or changed != [field.offset]:
        raise ValueError('Exactly the Stitch owner byte must change')
    return result


def build_bytes(normal):
    """The Mick (default) New Campaign map: the shipped normal M1, Stitch given to the Guest, and the co-op story changes (``mission_m1_story.apply``)."""
    from tools import mission_m1_story as story
    result = story.apply(owner_form(normal))
    if m.sha256(result) != GUEST_PAIR_SHA:
        raise ValueError('Unexpected guest-pair map hash (the shipped co-op M1 map differs)')
    return result
