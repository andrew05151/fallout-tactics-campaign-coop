"""M16-M20 preparation layer: the authored forced speech of missions 21-26 plays in co-op.

The accepted ``campaign_story_force_speech`` rules and guards with these missions' (unit tag, node, modal) pairs, on one more page in
front of the M10-M15 page (``campaign_story_m1015_speech``): anything this page does not know continues there with every register and
flag as found.  The pairs are the plain data of ``tools/mission_m16_*.py`` ... ``mission_m20_*.py`` and are compared with the original
map files by ``tests/test_campaign_story_m1620_layers.py``.  Canyon City (21) and Cheyenne Mountain (24) author no forced speech;
Vault 0's ``humanoid_broken`` forces a node the map does not contain (the engine speaks nothing), so it has no row.
"""
from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_hotfix_layer as hotfix
from tools import campaign_story_force_speech as accepted
from tools import campaign_story_m1015_speech as earlier
from tools import campaign_story_m1620_chain as chain
from tools import campaign_story_springfield_speech as springfield
from tools import mission_m1620_rows as rows

HOOK_SPANS = ()      # the one site is already a registered span of the earlier story speech layers
SITE = accepted.SITE
EVENTS = {story: tuple(pairs) for story, pairs in rows.speech().items()}


def entry(raw):
    """The M10-M15 story speech page the site currently enters."""
    return earlier.entry(raw)


def verify(raw):
    page = entry(raw)
    following = chain.recover(raw, page, lambda values: earlier.build(page, values['following'])[0], ('following',))['following']
    machine, labels = earlier.build(page, following)
    chain.exact(raw, page, machine, 'Exact M10-M15 story Force Speech page required')
    expected, base = accepted.build(following, springfield.EVENTS)
    chain.exact(raw, following, expected, 'Exact Springfield story Force Speech page required')
    if labels['force'] != page or base['force'] != following:
        raise ValueError('Exact story Force Speech entry points required')


def build(address, following):
    """``following``: the M10-M15 page's entry, where an unknown story or pair continues."""
    text = accepted.source(EVENTS)
    jump = f' jmp {accepted.PREVIOUS:#x}\n'
    if text.count(jump) != 1:
        raise ValueError('One fall-through jump required')
    machine, labels = emitter.assemble(text.replace(jump, f' jmp {following:#x}\n'), address, 'force')
    return chain.padded(machine), labels


def plan(raw):
    verify(raw)
    machine, labels = build(hotfix.next_page_address(raw), entry(raw))
    return machine, [(SITE, b'\xe9' + hotfix.rel32(SITE, labels['force']) + b'\x90')]


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)
