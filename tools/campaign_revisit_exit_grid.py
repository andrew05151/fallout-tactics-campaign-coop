"""Alpha 3.2 layer 20: an authored encounter REVISIT starts with its exit grids enabled.

Nov 24 playtest (Opus report G, ``poc/alpha32/opus/G_REPORT.md``): on the second visit of the Farmer's map (T01, authored, mode 1) the players could not leave: the exit grids did
not work, although the first visit's exit worked (03:36:36Z).  The co-op physical-exit gate (``party_placement``, ``campaign_bunker_exit``) starts with ``cmp byte [World+0x1f4],0 / je no``
and any failure there is a silent refusal.  ``World+0x1f4`` is the exit-grid flag: the map script's "Exit Grid On" trigger (Toggle Exit Grids, ``0x681579``) writes it, it is serialized
(``0x4eb6f0``) and restored (``0x4eb1a2``), and stock World start (``0x4f53d0``) forces it to 1 at ``0x4f5496..0x4f54ab`` ONLY when the campaign-mode predicate ``0x6a23f0`` holds
(campaign mode 2, 3 or 4).  A stock mode-1 revisit therefore depends on the serialized flag.  In the real co-op revisit World the trigger manager holds the original "Exit Grid On" with its
fired flag already set, so the trigger can never run again; if the flag was not carried by the co-op return cache the exits stay off.  HYPOTHESIS (ranked first by Opus; the decisive probe
is recorded by the extended observer, see the Alpha 3.2 triage): ``World+0x1f4 == 0`` in the revisit.

This layer hooks the 6-byte ``mov ecx,[0x8bdd2c]`` that starts that stock block.  In co-op mode with context 4, an AUTHORED encounter selected (``[0xd0a040] != 0``) and revisit mode
(``[0xd0a044] == 1``) it sets ``World+0x1f4 = 1`` first; every other case, and the stock block itself, run unchanged.  Persistence is untouched (killed NPCs and loot stay as saved).
If the flag was already 1 nothing changes; if the cause is elsewhere the hook is inert.
"""
from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_hotfix_layer as hotfix
from tools.campaign_session_lifecycle import offset

COOP = 0x948000
CONTEXT = 0xd02000
# literals (the launcher has no assembler and the admission module assembles at import); the tests compare them with ``campaign_encounter_admission``
AUTHORED, AUTHORED_MODE = 0xd0a040, 0xd0a044
WORLD = 0x8bc564
SITE = 0x4f5496
OLD = bytes.fromhex('8b0d2cdd8b00')                  # mov ecx,[0x8bdd2c]
NEXT = 0x4f549c                                     # call 0x6a23f0
CONTEXT_BYTES = {
    0x4f549c: bytes.fromhex('e84fcf1a00'),           # call 0x6a23f0
    0x4f54a5: bytes.fromhex('8b1564c58b00c682f401000001'),   # mov edx,[0x8bc564] ; mov byte [edx+0x1f4],1
}


def verify(raw):
    for address, expected in ((SITE, OLD), *CONTEXT_BYTES.items()):
        at = offset(raw, address, len(expected))
        if raw[at:at + len(expected)] != expected:
            raise ValueError(f'Exact stock World-start exit-grid block required at {address:#x}')


def source():
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global grid
grid:
 cmp dword ptr [{COOP:#x}],1
 jne stock
 cmp dword ptr [{CONTEXT:#x}],4
 jne stock
 cmp dword ptr [{AUTHORED:#x}],0
 je stock
 cmp dword ptr [{AUTHORED_MODE:#x}],1
 jne stock
 push edx
 mov edx,[{WORLD:#x}]
 test edx,edx
 jz restore
 mov byte ptr [edx+0x1f4],1
restore:
 pop edx
stock:
 mov ecx,[0x8bdd2c]
 jmp {NEXT:#x}
'''


def build(address):
    machine, labels = emitter.assemble(source(), address, 'grid')
    if len(machine) > hotfix.PAGE:
        raise ValueError('Bounded revisit exit-grid page exceeded')
    return machine + bytes(hotfix.PAGE - len(machine)), labels


def plan(raw):
    verify(raw)
    machine, labels = build(hotfix.next_page_address(raw))
    return machine, [(SITE, b'\xe9' + hotfix.rel32(SITE, labels['grid']) + b'\x90' * (len(OLD) - 5))]


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)


# Literal constant (the launcher has no assembler); verified against the layer in the tests.
HOOK_SPANS = ((SITE, len(OLD)),)
