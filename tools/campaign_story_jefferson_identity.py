"""Alpha 4 layer: the "this is the story mission" comparisons accept Jefferson too (``campaign_story_identity`` for the
wider set).  Its calls move from the St. Louis page to this one.
"""
from tools import campaign_hotfix_layer as hotfix
from tools import campaign_story_identity as accepted
from tools import campaign_story_jefferson as jefferson
from tools import campaign_story_set as story_set
from tools import campaign_story_stlouis_identity as previous
from tools import campaign_story_set_identity as earlier

HOOK_SPANS = accepted.HOOK_SPANS


def admitted():
    return (accepted.BASE,) + tuple(s.stem[-2:] for s in jefferson.chosen())


def verify(raw):
    page, targets = story_set.entered_page(raw, accepted.HOOK_SPANS, 0xe8)
    expected = accepted.build(page, previous.admitted())[1]
    if targets != tuple(expected[name] for name in earlier._names()):
        raise ValueError('Exact St. Louis identity page required')


def plan(raw):
    verify(raw)
    machine, labels = accepted.build(hotfix.next_page_address(raw), admitted())
    patches = [(site, b'\xe8' + hotfix.rel32(site, labels[name]))
               for (site, _), name in zip(accepted.HOOK_SPANS, earlier._names())]
    return machine, patches


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)
