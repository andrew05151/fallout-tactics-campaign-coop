"""Alpha 5: the Guest's provisional curtain picture also follows the party to Missions 10-15, Bunker Delta and Springfield.

Until its lobby header names the destination, the Guest paints the place the party stands on (``campaign_curtain_guest_destination``,
layer 73), looked up in a table of the locations layer 58 knew; anywhere else it paints the encounter picture for those seconds.
This layer re-points the same selection call (``0x1641000``) at the same wrapper with exactly one change, the table: it also
lists the seven Alpha 5 destinations as locations (their picture comes from ``campaign_curtain_m1015_art``) and Springfield as a
story destination (layer 13's story-slot choice, which that layer turns into the general background).  The wrapper still calls
the same selector entry, the choice stays provisional, and layer 13 still replaces it with the real destination.
"""
from tools import campaign_alpha4_progression as progression
from tools import campaign_curtain_guest_destination as guest
from tools import campaign_curtain_m1015_art as m1015_art
from tools import campaign_hotfix_layer as hotfix
from tools.campaign_session_lifecycle import offset

SITE = guest.SITE
STORY_SLOT = guest.ART['mission03']                 # layer 13's story-slot background index (Rock Falls)
ART = {**guest.ART, **{key: 0 for key in m1015_art.NEW}, 'mission08': STORY_SLOT}
# Literal constant (the launcher has no assembler); verified against the layers in the tests.
HOOK_SPANS = ((SITE, 5),)


def rows(art):
    table = []
    for stem, index in art.items():
        x, y = progression.MARKER_POSITIONS[stem]
        table.append((guest.locations.bits(x - guest.NEAR), guest.locations.bits(x + guest.NEAR + 1) - 1,
                      guest.locations.bits(y - guest.NEAR), guest.locations.bits(y + guest.NEAR + 1) - 1, index + 1))
    return ''.join(' .long ' + ', '.join(str(v) for v in row) + '\n' for row in table)


def source(previous):
    """Layer 73's source with the longer table."""
    text = guest.source(previous)
    old = f'table:\n{rows(guest.ART)} .long 0, 0, 0, 0, 0\n'
    if text.count(old) != 1 or not text.endswith(old):
        raise ValueError('Layer 73 source differs from the expected wrapper')
    return text[:-len(old)] + f'table:\n{rows(ART)} .long 0, 0, 0, 0, 0\n'


def accepted(raw):
    """The selector the accepted Guest wrapper calls, after proving the wrapper page is exactly layer 73's."""
    guest.verify(raw)
    wrapper = hotfix.jump_target(raw, SITE)
    page = wrapper & ~(hotfix.PAGE - 1)
    previous = hotfix.jump_target(raw, wrapper)
    if previous != m1015_art.ENTRY:
        raise ValueError('Exact Guest curtain wrapper over layer 58 required')
    expected, labels = guest.build(page, previous)
    at = offset(raw, page, hotfix.PAGE)
    if labels['select_guest'] != wrapper or raw[at:at + hotfix.PAGE] != expected:
        raise ValueError('Exact layer 73 Guest curtain wrapper page required')     # also refuses a second application
    return previous


def build(address, previous):
    machine, labels = guest.emitter.assemble(source(previous), address, 'select_guest')
    if len(machine) > hotfix.PAGE:
        raise ValueError('Bounded page exceeded')
    return machine + bytes(hotfix.PAGE - len(machine)), labels


def plan(raw):
    previous = accepted(raw)
    machine, labels = build(hotfix.next_page_address(raw), previous)
    return machine, [(SITE, b'\xe8' + hotfix.rel32(SITE, labels['select_guest']))]


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)
