"""M16-M20 preparation: shared helpers of the ``campaign_story_m1620_*`` tail layers (pure functions on image bytes).

A page chained in front of an accepted page ends in ``jmp <that page's entry>``; to prove that the page a site enters is the
accepted one, the layer needs the targets the page was built with.  ``recover`` reads them back from the page itself: it
assembles the page once with a base set of targets and once per target shifted by 0x01010101 (every byte of the ``rel32``
operand differs), so the four differing bytes locate the operand; the target is the operand plus the address of the next
instruction.  The caller then rebuilds the page with the recovered targets and compares the WHOLE page, so a recovered value
that is not the one the page was built with cannot pass.
"""
import struct

from tools import campaign_hotfix_layer as hotfix
from tools.campaign_session_lifecycle import offset

SHIFT = 0x01010101


def recover(raw, page, build, keys):
    """``build(targets: dict) -> machine bytes`` for a page at ``page``; returns ``{key: target}`` read from the image."""
    base = {key: 0x1500000 + 0x10000 * n for n, key in enumerate(keys)}
    reference = build(base)
    at = offset(raw, page, len(reference))
    held = raw[at:at + len(reference)]
    found = {}
    for key in keys:
        shifted = dict(base)
        shifted[key] += SHIFT
        other = build(shifted)
        diff = [p for p in range(len(reference)) if reference[p] != other[p]]
        if len(diff) != 4 or diff[-1] - diff[0] != 3:
            raise ValueError('One external jump operand per target required: ' + key)
        start = diff[0]
        found[key] = page + start + 4 + struct.unpack_from('<i', held, start)[0]
    return found


def exact(raw, page, machine, message):
    at = offset(raw, page, len(machine))
    if raw[at:at + len(machine)] != machine:
        raise ValueError(message)


def padded(machine):
    if len(machine) > hotfix.PAGE:
        raise ValueError('Bounded story page exceeded')
    return machine + bytes(hotfix.PAGE - len(machine))
