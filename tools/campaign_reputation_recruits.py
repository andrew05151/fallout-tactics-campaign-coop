"""Alpha 4 layer 45: the recruit master compares recruits with the co-op protagonist (see ``campaign_coop_reputation``; requirements 60-61, owner decision D6)."""
from tools import campaign_coop_reputation as reputation

GROUP = 'recruit'
# Literal data derived from the shared site table (the launcher has no assembler).
HOOK_SPANS = reputation.spans(GROUP)


def _append(raw):
    # Without the rank layer the recruits would be compared with a protagonist whose rank never advances.
    if any(reputation.is_stock(raw, name) for name in reputation.sites('rank')):
        raise ValueError('The recruit gate requires the rank layer first')
    return reputation.append(raw, GROUP)
