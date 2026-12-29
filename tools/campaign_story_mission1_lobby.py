"""V1.2: the story lobby knows Mission 1 (story number 1).

The same six rules the M16-M20 page holds for its own stories (``campaign_story_m1620_lobby.source``), written for Mission 1
alone and chained in front of that page: the lobby name ``Brahma-01-Base.mis`` sets story 1 and the shared Guest team, the
co-op classifier puts it in context 3, the Host's Load lobby and the World's name check use it, and the Load reply may carry
story 1.  Any other name, reply or story word continues into the M16-M20 page with every register and flag as found; the
hooks that do not depend on the story keep entering the M10-M15 page.
"""
from types import SimpleNamespace

from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_freeport_roster as shared
from tools import campaign_hotfix_layer as hotfix
from tools import campaign_story_lobby as L
from tools import campaign_story_m1620_chain as chain
from tools import campaign_story_m1620_lobby as earlier

CHAINED = earlier.CHAINED
HOOK_SPANS = ()      # the sites are already registered spans of the M10-M15 lobby layer
STORY = 1
ROW = SimpleNamespace(number=STORY, lobby=shared.FIRST_MISSION_LOBBY)


def build(address, prior):
    """``prior``: {hook name: address of the M16-M20 page's label}."""
    machine, labels = emitter.assemble(earlier.source(prior, chosen=(ROW,)), address, 'chain')
    return chain.padded(machine), labels


def verify(raw):
    """Both accepted lobby pages, whole, and every chained site entering the M16-M20 one."""
    sites = dict(zip(L.NAMES, (site for site, _ in L.SITES)))
    older = hotfix.jump_target(raw, sites['reset'])                    # the M10-M15 page begins with ``reset``
    machine, labels = earlier.earlier.build(older)
    chain.exact(raw, older, machine, 'Exact M10-M15 story lobby page required')
    page = hotfix.jump_target(raw, sites['chain'])                     # the M16-M20 page begins with ``chain``
    machine, labels = earlier.build(page, {name: labels[name] for name in CHAINED})
    chain.exact(raw, page, machine, 'Exact M16-M20 story lobby page required')
    if any(hotfix.jump_target(raw, sites[name]) != labels[name] for name in CHAINED):
        raise ValueError('Exact M16-M20 story lobby entry points required')
    if len(ROW.lobby) != len(L.NAME):
        raise ValueError('Story lobby names keep the Rock Falls length')
    return {name: labels[name] for name in CHAINED}


def plan(raw):
    prior = verify(raw)
    machine, labels = build(hotfix.next_page_address(raw), prior)
    sites = dict(zip(L.NAMES, L.SITES))
    return machine, [(sites[name][0], b'\xe9' + hotfix.rel32(sites[name][0], labels[name])
                      + b'\x90' * (len(sites[name][1]) - 5)) for name in CHAINED]


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)
