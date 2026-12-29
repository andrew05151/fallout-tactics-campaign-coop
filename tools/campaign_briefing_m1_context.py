"""Alpha 3.2 layer 33: an armed Mission 1 briefing hold ends as soon as the mission context is no longer Mission 1's (Sol's first build32 caveat).

Sol High, build32 verdict (``poc/alpha32/SOL_BUILD32_VERDICT.md``): "An unbound M1 token with an unknown Client role can still hold the World after the mission context changes, up to the
120-second cap."  Layer 24b's drive (``campaign_briefing_present``, ``drive``) handles an ARMED Mission 1 token (state 1, mission key 1) in three steps: the World must be the armed World
(``B+0x190``, a pointer comparison), then the role is looked up, and only the two role branches (``h_m1``, ``g_armed``) require the context word 0.  While the role cannot be resolved (no readable
Game Client yet, or a Client that is neither Player 1 nor Player 38) the third branch holds the World until ``m1_alive`` ends it (J leaves 0, or 120 s after arming) without looking at the
context.  A replacement World that the allocator places at the armed World's address (Windows reuses addresses: the layer 14 finding) in another context would be held for that time.

Layer 24b is accepted and stays byte for byte.  This layer replaces the seven bytes ``cmp dword [B+0x174],0`` that start that third branch (``0x164d851``, reached only by an armed Mission 1
token whose role lookup returned "unknown") with a jump to a stub that keeps the comparison and adds one test:

* a token that already has a bound role (``B+0x174 != 0``): the drive's own ``armed_lost`` (``0x164d8d3``), exactly as before (a bound Host cancels, CANCEL to the bound peer only);
* an unbound token while the context word is 0 (Mission 1, the New Campaign start): the hold continues at the drive's own cap test (``0x164d85a``), exactly as before;
* an unbound token in any other context: the drive's own ``drop_token`` (``0x164d8e0``), the exit the cap test already takes: state 6, the tick is not held, nothing is sent (an unbound
  token has no peer to tell).

The stub writes no memory and no register.  A token whose role resolves is untouched by this layer: both role branches (``h_m1``, ``g_armed``) already require the context word 0 and release in a
coordinated way (the Host sends CANCEL), which a broader test in front of the role lookup would have skipped.  A legitimate Mission 1 briefing always runs in context 0.  Freeport and Rock Falls
tokens (mission keys 2 and 3) never reach the site.
"""
from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_hotfix_layer as hotfix
from tools.campaign_session_lifecycle import offset

CONTEXT_WORD, B = 0xd02000, 0x1551400
SITE, OLD = 0x164d851, bytes.fromhex('833d7415550100')         # layer 24b, drive, unknown role: cmp dword [B+0x174],0
CONTINUE, ARMED_LOST, DROP_TOKEN = 0x164d85a, 0x164d8d3, 0x164d8e0
CONTEXT = {
    0x164d848: bytes.fromhex('e8f7fdffff85c0751d'),            # call get_role ; test eax,eax ; jnz m1_bound   (only an unknown role reaches the site)
    SITE + 7: bytes.fromhex('7579'),                           # jne armed_lost
    CONTINUE: bytes.fromhex('b9c0d40100e85601000085c07478'),   # mov ecx,120000 ; call m1_alive ; test eax,eax ; jz drop_token
    ARMED_LOST: bytes.fromhex('833d7415550101'),               # armed_lost: cmp dword [B+0x174],1
    DROP_TOKEN: bytes.fromhex('a10c145501'),                   # drop_token: mov eax,[B+0xc]
}
HOOK_SPANS = ((SITE, 7),)


def verify(raw):
    at = offset(raw, SITE, len(OLD))
    if raw[at:at + len(OLD)] != OLD:
        raise ValueError('Exact accepted Mission 1 unknown-role hold required')
    for address, expected in CONTEXT.items():
        at = offset(raw, address, len(expected))
        if raw[at:at + len(expected)] != expected:
            raise ValueError(f'Exact accepted briefing drive bytes required at {address:#x}')


def source():
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global m1_context
m1_context:
 cmp dword ptr [{B + 0x174:#x}],0
 jne lost
 cmp dword ptr [{CONTEXT_WORD:#x}],0
 jne drop
 jmp {CONTINUE:#x}
lost:
 jmp {ARMED_LOST:#x}
drop:
 jmp {DROP_TOKEN:#x}
'''


def build(address):
    machine, labels = emitter.assemble(source(), address, 'm1_context')
    if len(machine) > hotfix.PAGE:
        raise ValueError('Bounded briefing context page exceeded')
    return machine + bytes(hotfix.PAGE - len(machine)), labels


def plan(raw):
    verify(raw)
    machine, labels = build(hotfix.next_page_address(raw))
    return machine, [(SITE, b'\xe9' + hotfix.rel32(SITE, labels['m1_context']) + b'\x90\x90')]


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)
