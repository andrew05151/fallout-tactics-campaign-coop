"""Alpha 5 layer: M10-M15's authored forced speech plays in co-op.

The accepted ``campaign_story_force_speech`` rules and guards with these missions' (unit tag, node, modal) pairs, on one
more page in front of Springfield's (``campaign_story_springfield_speech``, which holds every earlier pair): anything
this page does not know continues there with every register and flag as found.  The pairs are checked against the original mission files by ``tests/test_campaign_story_m1015_layers.py``.
Great Bend (mission16) authors no forced speech.
"""
from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_hotfix_layer as hotfix
from tools import campaign_story_force_speech as accepted
from tools import campaign_story_springfield_speech as springfield

HOOK_SPANS = accepted.HOOK_SPANS
SITE = accepted.SITE


def _lines(unit, *nodes):
    return tuple((unit, node, 0) for node in nodes)


EVENTS = {
    11: _lines('Commander', 'Juggo_Sight')
    + _lines('North', 'Ghoul_Victory', 'North_Incoming', 'South_Death', 'South_Incoming', 'West_Death', 'West_Incoming')
    + _lines('Random', 'Ghoul_Victory')
    + _lines('South', 'Ghoul_Victory', 'North_Death', 'North_Incoming', 'South_Incoming', 'West_Death', 'West_Incoming')
    + _lines('West', 'Ghoul_Victory', 'North_Death', 'North_Incoming', 'South_Death', 'South_Incoming', 'West_Incoming'),
    12: (('gammorin_areaM', 'Gammorin_A_01_CO', 1), ('gammorin_areaM', 'Gammorin_A_02_CO', 1)),
    15: (('Casey', 'Casey_A00', 1), ('Casey', 'Casey_J01', 1)),
    17: (('NPC_Adele', 'Adele_FL_Help', 0), ('NPC_Leader', 'Guldo_CO01', 1), ('NPC_Leader', 'Guldo_CO02', 1),
         ('NPC_Rapist', 'Jeff_Sight', 0), ('NPC_Simon', 'Simon_FL_FollowMe', 0), ('NPC_Simon', 'Simon_FL_Outside', 0),
         ('Thief_BBQ', 'Thief02_Sight', 0), ('Thief_Casino', 'Thief01_Sight', 0), ('Thief_GenRoom', 'Elite01_FL', 0)),
    19: (('Elder A', 'Peste_C', 1), ('Elder B', 'Gaire_C', 1), ('Elder C', 'Close_C', 1), ('Elder D', 'Lamore_C', 1)),
}


def entry(raw):
    """The accepted story speech page the site currently enters."""
    at = accepted.offset(raw, SITE, 6)
    if raw[at] != 0xe9 or raw[at + 5] != 0x90:
        raise ValueError('Exact story Force Speech route required')
    return hotfix.jump_target(raw, SITE)


def verify(raw):
    page = entry(raw)
    expected, labels = accepted.build(page, springfield.EVENTS)
    at = accepted.offset(raw, page, hotfix.PAGE)
    if labels['force'] != page or raw[at:at + hotfix.PAGE] != expected:
        raise ValueError('Exact Springfield story Force Speech page required')


def build(address, following):
    """``following``: the accepted page's entry, where an unknown story or pair continues."""
    text = accepted.source(EVENTS)
    jump = f' jmp {accepted.PREVIOUS:#x}\n'
    if text.count(jump) != 1:
        raise ValueError('One fall-through jump required')
    machine, labels = emitter.assemble(text.replace(jump, f' jmp {following:#x}\n'), address, 'force')
    if len(machine) > hotfix.PAGE:
        raise ValueError('Bounded story speech page exceeded')
    return machine + bytes(hotfix.PAGE - len(machine)), labels


def plan(raw):
    verify(raw)
    machine, labels = build(hotfix.next_page_address(raw), entry(raw))
    return machine, [(SITE, b'\xe9' + hotfix.rel32(SITE, labels['force']) + b'\x90')]


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)
