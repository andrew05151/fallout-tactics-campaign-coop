"""Alpha 4 layer: the story lobby knows Springfield too (``campaign_story_set_lobby`` for the wider set).  Its sites move
from the Jefferson page to this one.
"""
from tools import campaign_hotfix_layer as hotfix
from tools import campaign_story_jefferson_lobby as previous
from tools import campaign_story_lobby as accepted
from tools import campaign_story_set as story_set
from tools import campaign_story_set_lobby as earlier
from tools import campaign_story_springfield as springfield

HOOK_SPANS = accepted.HOOK_SPANS
L = accepted


def verify(raw):
    page, targets = story_set.entered_page(raw, L.HOOK_SPANS, 0xe9)
    expected = previous.build(page)[1]
    if targets != tuple(expected[name] for name in L.NAMES):
        raise ValueError('Exact Jefferson lobby page required')
    for story in springfield.chosen():
        if len(story.lobby) != len(L.NAME) or story.guest_team != 1:
            raise ValueError('Story lobby names keep the Rock Falls length and the shared Guest team')


def build(address):
    return earlier.build(address, springfield.chosen())


def plan(raw):
    verify(raw)
    machine, labels = build(hotfix.next_page_address(raw))
    patches = [(site, b'\xe9' + hotfix.rel32(site, labels[name]) + b'\x90' * (len(old) - 5))
               for (site, old), name in zip(L.SITES, L.NAMES)]
    return machine, patches


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)
