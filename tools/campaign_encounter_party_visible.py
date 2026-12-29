"""Release V1: in an encounter each player sees the partner's soldiers, as in missions (OB-1).

``campaign_friendly_render_visibility`` lets the renderer draw the partner's soldiers outside a player's own line of sight.  Its helper
picks the admission bank by the unified context word and refuses contexts above 3 (``0x15e60a8``: ``cmp eax,3 ; ja no``).  A random or
authored encounter is context 4 and is admitted in the context 3 bank (``0xc1fd80``), so there the helper refused every query: a player
without soldiers saw nobody at all (proven natively in Release V1 Stage 0: writing 3 into the context word made the Host's soldiers appear,
``poc/release-v1/reports/cr.md`` section 3).

This page replaces the one instruction that loads the context word: 4 is read as 3.  The helper's other checks are untouched: co-op only,
controllers 1 and 38 only (enemies and everything else stay under the stock line-of-sight rules), the admitted World and local Client, both
rosters, and no suppression byte or pending force-visible bit.  It is local renderer state; the simulation, AI, map exploration and packets
are unchanged.
"""
from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_hotfix_layer as hotfix
from tools.campaign_session_lifecycle import offset

CONTEXT = 0xd02000
ENCOUNTER, BANK_CONTEXT = 4, 3
SITE, OLD = 0x15e60a3, bytes.fromhex('a10020d000')          # mov eax,[0xd02000]
RESUME = SITE + len(OLD)                                    # cmp eax,3 ; ja no ; shl eax,20 ; lea edi,[eax+0x91fd80]
CONTEXT_BYTES = {RESUME: bytes.fromhex('83f803' '0f8721020000' 'c1e014' '8db880fd9100')}
HOOK_SPANS = ((SITE, len(OLD)),)


def verify(raw):
    for address, expected in ((SITE, OLD), *CONTEXT_BYTES.items()):
        at = offset(raw, address, len(expected))
        if raw[at:at + len(expected)] != expected:
            raise ValueError(f'Exact renderer visibility context load required at {address:#x}')


def source():
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global visible
visible:
 mov eax,dword ptr ds:[{CONTEXT:#x}]
 cmp eax,{ENCOUNTER}
 jne resume
 mov eax,{BANK_CONTEXT}
resume:
 jmp {RESUME:#x}
'''


def build(address):
    machine, labels = emitter.assemble(source(), address, 'visible')
    if len(machine) > hotfix.PAGE:
        raise ValueError('Bounded encounter visibility page exceeded')
    return machine + bytes(hotfix.PAGE - len(machine)), labels


def plan(raw):
    verify(raw)
    machine, labels = build(hotfix.next_page_address(raw))
    return machine, [(SITE, b'\xe9' + hotfix.rel32(SITE, labels['visible']))]


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)
