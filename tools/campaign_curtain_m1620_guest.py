"""M16-M20 preparation: the Guest's provisional curtain picture also follows the party to missions 21-26 and Bunker Epsilon.

``campaign_curtain_m1015_guest`` re-pointed the Guest's selection call at layer 73's wrapper with a longer location table.  This layer
does the same once more: its table also lists the six new stories and Epsilon at their original marker positions
(``campaign_alpha4_progression.MARKER_POSITIONS``) with the story-slot index, the choice every destination without art of its own has
(layer 13's story-slot choice, which the Host-side curtain layer turns into the general background; no artwork exists for them, and a
position that matched no row showed the encounter picture).  The wrapper still calls the same selector entry, the choice stays
provisional, and layer 13 still replaces it with the real destination.  Everything else is the M10-M15 table's.
"""
from tools import campaign_curtain_guest_destination as guest
from tools import campaign_curtain_m1015_art as m1015_art
from tools import campaign_curtain_m1015_guest as earlier
from tools import campaign_hotfix_layer as hotfix
from tools import campaign_story_m1620 as wider
from tools.campaign_session_lifecycle import offset

SITE = earlier.SITE
NEW = wider.NEW + ('bunker05',)
ART = {**earlier.ART, **{key: 0 for key in NEW}}
HOOK_SPANS = ((SITE, 5),)


def source(previous):
    """The M10-M15 wrapper's source with the longer table."""
    text = earlier.source(previous)
    old = f'table:\n{earlier.rows(earlier.ART)} .long 0, 0, 0, 0, 0\n'
    if text.count(old) != 1 or not text.endswith(old):
        raise ValueError('The M10-M15 wrapper source differs from the expected one')
    return text[:-len(old)] + f'table:\n{earlier.rows(ART)} .long 0, 0, 0, 0, 0\n'


def accepted(raw):
    """The selector the M10-M15 Guest wrapper calls, after proving that wrapper page is exactly that layer's."""
    wrapper = hotfix.jump_target(raw, SITE)
    page = wrapper & ~(hotfix.PAGE - 1)
    previous = hotfix.jump_target(raw, wrapper)
    if previous != m1015_art.ENTRY:
        raise ValueError('Exact M10-M15 Guest curtain wrapper over the story art selector required')
    expected, labels = earlier.build(page, previous)
    at = offset(raw, page, hotfix.PAGE)
    if labels['select_guest'] != wrapper or raw[at:at + hotfix.PAGE] != expected:
        raise ValueError('Exact M10-M15 Guest curtain wrapper page required')     # also refuses a second application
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
