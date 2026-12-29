"""V1.2: the raider leader's two authored speeches of Mission 1 play in co-op.

The accepted ``campaign_story_force_speech`` rules and guards with Mission 1's pairs (unit tag, node, modal, from the original
map file), on one more page in front of the newest Force Speech page (``campaign_special_janet_line``): any other story, pair
or mode continues there with every register and flag as found.
"""
from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_hotfix_layer as hotfix
from tools import campaign_special_janet_line as earlier
from tools import campaign_story_force_speech as accepted
from tools import campaign_story_m1620_chain as chain

HOOK_SPANS = ()      # the one site is already a registered span of the earlier story speech layers
SITE = accepted.SITE
EVENTS = {1: (('Leader', 'Horus_A00_W', 1), ('Leader', 'Horus_A01_W', 1))}


def verify(raw):
    """The Force Speech site must enter the unchanged page of the layer before; returns that page."""
    page = hotfix.jump_target(raw, SITE)
    following = chain.recover(raw, page, lambda values: earlier.build(page, values['following'])[0], ('following',))['following']
    chain.exact(raw, page, earlier.build(page, following)[0], 'Exact newest Force Speech page required')
    return page


def build(address, following):
    """``following``: the earlier page's entry, where an unknown story or pair continues."""
    text = accepted.source(EVENTS)
    jump = f' jmp {accepted.PREVIOUS:#x}\n'
    if text.count(jump) != 1:
        raise ValueError('One fall-through jump required')
    machine, labels = emitter.assemble(text.replace(jump, f' jmp {following:#x}\n'), address, 'force')
    return chain.padded(machine), labels


def plan(raw):
    following = verify(raw)
    machine, labels = build(hotfix.next_page_address(raw), following)
    return machine, [(SITE, b'\xe9' + hotfix.rel32(SITE, labels['force']) + b'\x90')]


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)
