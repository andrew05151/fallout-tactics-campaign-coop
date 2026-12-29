"""Alpha 3.2 layer 23: authored encounters pay the single-player kill XP (the Farmer's excessive XP), as a TAIL LAYER over Hotfix 3's layer 6.

Nov 24 playtest (Opus report G, ``poc/alpha32/opus/G_REPORT.md``): kills in the Farmer's map (authored T01) paid the stock MULTIPLAYER formula (0.25 x points(victim), killer's
roster only): 603 per brahmin and 4775 for the Farmer, against about 8 and 1-3 in single player (``max(XP Reward,1) x 1.1892^(level-1)``).  Layer 6 (``campaign_encounter_xp``,
accepted in Hotfix 3) sends context 4 to its combat thunk but excludes an authored special encounter (``[0xd0a040] != 0``) at its entry stub, which then takes the previous
target (``0x91e100``, the multiplayer thunk).  The original special T/Z maps carry no script XP action (survey of all 30 maps), so nothing can be paid twice.

Layer 6's page is accepted and must stay byte-identical (Sol, Alpha 3.2 review round 1: an in-place edit changed the Hotfix 3 prefix).  This layer therefore re-points the router's
final default jump (``0xd00214``, currently ``jmp <layer 6 entry>``) at a stub: context 4 jumps straight to layer 6's own combat thunk (``entry + 0x200``), so the same thunk and the same
friendly-kill guard (which stays in layer 6's page) serve authored encounters; every other context continues at layer 6's entry exactly as before (which sends it to ``0x91e100``).
The stub writes no register or memory; at each destination the registers are those of the router's tail jump and the arithmetic flags are those of the intended route (for context 4 the equality flags of
``cmp [context],4``, as layer 6's own entry has after its first compare), and the router has already popped its own frame before this jump.
"""
from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_hotfix_layer as hotfix
from tools.campaign_session_lifecycle import offset

CONTEXT = 0xd02000
ENCOUNTER = 4
SITE = 0xd00214                                   # the router's final default jump (layer 6 re-pointed it at its entry page)
THUNK_AT = 512                                    # layer 6: thunk = page + 512
ENTRY_HEAD = bytes.fromhex('833d0020d00004')      # layer 6 entry: cmp dword ptr [0xd02000],4
ROUTER_HEAD_AT = 0xd00200
ROUTER_HEAD = bytes.fromhex('9c833d0020d00002740f833d0020d00003740c9d')


def entry_of(raw):
    """Layer 6's entry page, found through the router's current default jump (verified)."""
    entry = hotfix.jump_target(raw, SITE)
    if entry & 0xfff:
        raise ValueError('Layer 6 entry must start its page')
    at = offset(raw, entry, len(ENTRY_HEAD))
    if raw[at:at + len(ENTRY_HEAD)] != ENTRY_HEAD:
        raise ValueError('Exact layer 6 encounter-XP entry required')
    thunk_at = offset(raw, entry + THUNK_AT, 8)
    if not any(raw[thunk_at:thunk_at + 8]):
        raise ValueError('Layer 6 combat thunk required')
    return entry


def verify(raw):
    at = offset(raw, ROUTER_HEAD_AT, len(ROUTER_HEAD))
    if raw[at:at + len(ROUTER_HEAD)] != ROUTER_HEAD:
        raise ValueError('Exact combat-XP router head required')
    entry_of(raw)


def source(entry):
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global authored_xp
authored_xp:
 cmp dword ptr [{CONTEXT:#x}],{ENCOUNTER}
 jne other
 jmp {entry + THUNK_AT:#x}
other:
 jmp {entry:#x}
'''


def build(address, entry):
    machine, labels = emitter.assemble(source(entry), address, 'authored_xp')
    if len(machine) > hotfix.PAGE:
        raise ValueError('Bounded authored XP page exceeded')
    return machine + bytes(hotfix.PAGE - len(machine)), labels


def plan(raw):
    verify(raw)
    entry = entry_of(raw)
    machine, labels = build(hotfix.next_page_address(raw), entry)
    return machine, [(SITE, b'\xe9' + hotfix.rel32(SITE, labels['authored_xp']))]


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)


# The router hook site is ALREADY a verified span of layer 6 (``encounter_xp.SITE`` in ``campaign_alpha31_hotfix.hook_spans``): the loaded-image check reads the expected bytes
# from the composed image, so this layer's re-pointed jump is verified through that span and needs no span of its own.
HOOK_SPANS = ()
