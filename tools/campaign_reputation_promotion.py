"""Alpha 4 layer 46: Mission Complete promotes both human squads on both games (see ``campaign_coop_reputation``; requirement 61)."""
from tools import campaign_coop_reputation as reputation

GROUP = 'promotion'
# Literal data derived from the shared site table (the launcher has no assembler).
HOOK_SPANS = reputation.spans(GROUP)


def _append(raw):
    # The protagonist's certain promotion step comes from the rank layer.
    if any(reputation.is_stock(raw, name) for name in reputation.sites('rank')):
        raise ValueError('The promotion walk requires the rank layer first')
    return reputation.append(raw, GROUP)
