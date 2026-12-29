"""V1.3: in the first three days of a co-op campaign enemies hit critically no more than in single player.

The original's World start (``0x4f2c10``) sets the early-days byte ``[World+0x42b]`` and both critical checks read it (``0x61a8aa``: an
ordinary critical lands only on a target run by the computer; ``0x61b4ea``: a melee or unarmed one is refused when the attacker is run by the
computer).  The byte is 1 when the World is not multiplayer and fewer than three days have passed::

    4f2d7b  mov al,[esi+0x7c9]          ; the multiplayer byte
    4f2d81  cmp al,bl (BL = 0)
    4f2d83  jne 0x4f2d9b                ; multiplayer: byte 0
    4f2d85  days of the World clock     ; more than 0 days high, or 3 or more: 0, otherwise 1

A co-op campaign is a multiplayer World, so the protection was missing there.  This page takes co-op (mode word 1) to the day test as single
player takes it; every other World gets the original's multiplayer test.  AL keeps the multiplayer byte, which the original tests again behind
the byte's store (``0x4f2d9d``, the light of a single player load), so co-op stays on the multiplayer side there.

``0x4f2c10`` runs at every mission start, a Co-op Load included, after the saved byte was read; a save made without the protection gets the byte
from its own clock.  One site (the 6-byte load of the multiplayer byte), one page.
"""
from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_hotfix_layer as hotfix
from tools.campaign_session_lifecycle import offset

COOP, MULTIPLAYER = 0x948000, 0x7c9
SITE, STOCK_TEST, DAYS = 0x4f2d7b, 0x4f2d81, 0x4f2d85
OLD = bytes.fromhex('8a86c9070000')                                          # mov al,[esi+0x7c9]
HOOK_SPANS = ((SITE, len(OLD)),)
# The stock function as the page relies on it.
CONTEXT_BYTES = {
    STOCK_TEST: bytes.fromhex('3ac3' '7516'),                                # cmp al,bl ; jne 0x4f2d9b
    DAYS: bytes.fromhex('395c2438' '7f10' '7c07' '837c243403' '7307' 'b901000000' 'eb02' '33c9'),  # fewer than 3 days: ecx = 1, otherwise 0
    0x4f2d9d: bytes.fromhex('3ac3' '888e2b040000' '751a'),                   # cmp al,bl ; mov [esi+0x42b],cl ; jne 0x4f2dc1
}


def verify(raw):
    for address, expected in ((SITE, OLD), *CONTEXT_BYTES.items()):
        at = offset(raw, address, len(expected))
        if raw[at:at + len(expected)] != expected:
            raise ValueError(f'Exact stock early-days flag bytes required at {address:#x}')


def source():
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global early
early:
 mov al,byte ptr [esi+{MULTIPLAYER:#x}]
 cmp dword ptr ds:[{COOP:#x}],1
 je {DAYS:#x}
 jmp {STOCK_TEST:#x}
'''


def build(address):
    machine, labels = emitter.assemble(source(), address, 'early')
    if len(machine) > hotfix.PAGE:
        raise ValueError('Bounded early-criticals page exceeded')
    return machine + bytes(hotfix.PAGE - len(machine)), labels


def plan(raw):
    verify(raw)
    machine, labels = build(hotfix.next_page_address(raw))
    return machine, [(SITE, b'\xe9' + hotfix.rel32(SITE, labels['early']) + b'\x90' * (len(OLD) - 5))]


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)
