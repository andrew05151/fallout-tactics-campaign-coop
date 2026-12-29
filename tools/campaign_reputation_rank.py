"""Alpha 4 layer 44: the co-op protagonist is the main character for the stock rank rules (see ``campaign_coop_reputation``; requirements 60-61, owner decision D6)."""
from tools import campaign_coop_reputation as reputation

GROUP = 'rank'
# Literal data derived from the shared site table (the launcher has no assembler).
HOOK_SPANS = reputation.spans(GROUP)


def _append(raw):
    return reputation.append(raw, GROUP)
