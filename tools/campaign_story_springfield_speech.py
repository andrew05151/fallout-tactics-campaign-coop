"""Alpha 4 layer: Springfield's two authored forced speeches play in co-op (``campaign_story_force_speech`` for the wider
table).  The one Force Speech site moves from the later-story page to this one, which holds every earlier pair unchanged
plus Withers' confrontation and the Mayor's address.
"""
from tools import campaign_hotfix_layer as hotfix
from tools import campaign_story_force_speech as accepted
from tools.campaign_session_lifecycle import offset

HOOK_SPANS = accepted.HOOK_SPANS
SPRINGFIELD = (('Avellone', 'Avellone_D_W', 1), ('Withers', 'Withers_A_W', 1))
EVENTS = {**accepted.EVENTS, 8: SPRINGFIELD}


def verify(raw):
    at = offset(raw, accepted.SITE, 6)
    if raw[at] != 0xe9 or raw[at + 5] != 0x90:
        raise ValueError(f'Exact later-story Force Speech route required at {accepted.SITE:#x}')
    page = hotfix.jump_target(raw, accepted.SITE) & ~(hotfix.PAGE - 1)
    machine, labels = accepted.build(page)
    at = offset(raw, page, hotfix.PAGE)
    if hotfix.jump_target(raw, accepted.SITE) != labels['force'] or raw[at:at + hotfix.PAGE] != machine:
        raise ValueError('Exact later-story Force Speech page required')


def plan(raw):
    verify(raw)
    machine, labels = accepted.build(hotfix.next_page_address(raw), EVENTS)
    return machine, [(accepted.SITE, b'\xe9' + hotfix.rel32(accepted.SITE, labels['force']) + b'\x90')]


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)
