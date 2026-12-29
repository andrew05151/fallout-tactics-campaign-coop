"""Alpha 5 layer: travel to M10-M15 (``campaign_story_departure`` for the wider set).  Its five sites move from
Springfield's page to this one.
"""
from tools import campaign_hotfix_layer as hotfix
from tools import campaign_story_departure as accepted
from tools import campaign_story_m1015 as wider
from tools import campaign_story_set as story_set
from tools import campaign_story_springfield as springfield
from tools.campaign_session_lifecycle import offset

HOOK_SPANS = accepted.HOOK_SPANS


def verify(raw):
    sites = tuple((site, len(old)) for _, site, old in accepted.SITES)
    page, targets = story_set.entered_page(raw, sites, 0xe9)
    machine, expected = accepted.build(page, springfield.chosen())
    at = offset(raw, page, len(machine))
    if (targets != tuple(expected[name] for name, _, _ in accepted.SITES)
            or raw[at:at + len(machine)] != machine):                  # the entry points and the whole page body
        raise ValueError('Exact Springfield departure page required')


def plan(raw):
    verify(raw)
    machine, labels = accepted.build(hotfix.next_page_address(raw), wider.chosen())
    patches = [(site, b'\xe9' + hotfix.rel32(site, labels[name]) + b'\x90' * (len(old) - 5))
               for name, site, old in accepted.SITES]
    return machine, patches


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)
