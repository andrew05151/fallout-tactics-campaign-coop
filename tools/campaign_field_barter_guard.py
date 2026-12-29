"""Alpha 4 layer: outside a Bunker, a co-op click no longer opens a one-sided barter.

A click on a merchant who has no click line goes straight to ``Player::barter`` (``0x477240``), which opens the barter
window only on the game that owns the clicking soldier.  Inside a Bunker the shared barter takes that route over
(owner gate ``0x4772cc``, context 1).  Everywhere else the stock code ran: the other game saw nothing, the World kept
running, and an accepted offer changed one game's inventories only (native, 2026-12-01: Macomb's librarian after the
glasses clear Phillip's click line; the dagger offered by the Host stayed with the Host's soldier on the Guest).  The
same route serves Peoria's shaman once a conversation clears that click line, and any such trader in an encounter.

In a co-op multiplayer World outside a Bunker the click now ends at the function's own refusal epilogue, so nothing
opens and nothing moves.  Bunker barter, single player and the original multiplayer keep their routes.  Field trading
itself is not provided by this layer (``poc/alpha4/ALPHA4_BLOCKERS.md``, FB3).

One site: ``0x4772cc``, re-pointed from the context router.
"""
from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_hotfix_layer as hotfix
from tools.campaign_session_lifecycle import offset

COOP, CONTEXT, BUNKER, MULTIPLAYER = 0x948000, 0xd02000, 1, 0x7c9
SITE, ROUTER, REFUSED = 0x4772cc, 0xd00139, 0x477324
OLD_REFUSAL = bytes.fromhex('5f5e5d5bc20800')       # pop edi ; pop esi ; pop ebp ; pop ebx ; ret 8
HOOK_SPANS = ((SITE, 8),)


def verify(raw):
    at = offset(raw, SITE, 16)
    if (raw[at] != 0xe9 or raw[at + 5:at + 8] != b'\x90' * 3 or hotfix.jump_target(raw, SITE) != ROUTER
            or raw[at + 8:at + 10] != b'\x3b\xf0'):                  # cmp esi,eax: the stock owner comparison
        raise ValueError(f'Exact routed barter owner gate required at {SITE:#x}')
    at = offset(raw, REFUSED, len(OLD_REFUSAL))
    if raw[at:at + len(OLD_REFUSAL)] != OLD_REFUSAL:
        raise ValueError('Exact original barter refusal epilogue required')


def source():
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global gate
# EDI = the World.  Every register and the flags are passed on unchanged.
gate:
 pushfd
 cmp dword ptr [{COOP:#x}],1
 jne route
 cmp byte ptr [edi+{MULTIPLAYER:#x}],0
 je route
 cmp dword ptr [{CONTEXT:#x}],{BUNKER}
 je route
 popfd
 jmp {REFUSED:#x}
route:
 popfd
 jmp {ROUTER:#x}
'''


def build(address):
    machine, labels = emitter.assemble(source(), address, 'gate')
    if len(machine) > hotfix.PAGE:
        raise ValueError('Bounded field barter guard page exceeded')
    return machine + bytes(hotfix.PAGE - len(machine)), labels


def plan(raw):
    verify(raw)
    machine, labels = build(hotfix.next_page_address(raw))
    return machine, [(SITE, b'\xe9' + hotfix.rel32(SITE, labels['gate']) + b'\x90' * 3)]


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)
