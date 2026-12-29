"""Alpha 4 layer 43: scripted reputation and the kill penalty reach the co-op protagonist, and either squad's kill qualifies (see ``campaign_coop_reputation``; requirements 60-61, owner decision D6)."""
from tools import campaign_coop_reputation as reputation

GROUP = 'writers'
# Literal data derived from the shared site table (the launcher has no assembler).
HOOK_SPANS = reputation.spans(GROUP)


def _append(raw):
    return reputation.append(raw, GROUP)
