"""Alpha 3.2 layer 21: the Farmer (and every authored encounter trader) answers a click with a floating line instead of staying silent.

Nov 24 playtest (Opus report G and its follow-up, ``poc/alpha32/opus/G_REPORT.md``): the Farmer would not speak in co-op T01.  His Click Speech node ``Farmer`` is a kind-1 (conversation)
node.  The speech dispatcher ``0x4fa870`` (one caller: click command 17 at ``0x54775c``) sends kind 1 to ``0x4fb2b0`` -> the conversation presenter ``0x477120``, whose multiplayer test
(``cmp byte [World+0x7c9],0 / jne 0x47723b``, hooked at ``0x477131`` into the router ``0xd000a8``) skips the conversation: the router only handles contexts 0-3, so in an authored
encounter (context 4) the conversation is dropped on both peers and nothing is drawn.  The Bunker's shared dialogue that makes contexts 0-3 work is hard-wired to the Bunker NPCs, so
reusing it is a protocol change (Opus: not for 3.2), and a purely local modal presentation would stall the other peer.

Kind-0 nodes (``0x4fac72`` -> ``0x4fb020``) show one resolved line as FLOATING text over the speaker (``0x5e6d20``) and play its sound (``0x67a690``): no modal state, no pause, no
barter (command 17 only reaches barter when Click Speech is "None").  Both node kinds store up to six line keys at ``node+5..+0x19`` resolved through the same World string table, and
the kind-1 path already makes the one line-selection RNG step (``0x505b00``) before the presenter call, so the redirect adds no new RNG consumption.

This layer replaces the 6 bytes at ``0x4fac34`` (``cmp byte [ebp],1 ; jne 0x4fac6c``) with a jump to a stub: when the node is kind 1, the co-op mode word is 1, the unified context is 4
and an AUTHORED encounter is selected (``[0xd0a040] != 0``) it continues at the kind-0 sequence (``0x4fac72``); every other case keeps the stock destinations (kind 1 -> ``0x4fac3a``,
kind 0 and others -> ``0x4fac6c``).  Registers and the stack are untouched, contexts 0-3 keep their shared dialogue, single player and PvP are excluded by ``[0x948000]``.
Whether the line also appears on the observing peer needs a native run (safe either way: non-modal, no pause).
"""
from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_hotfix_layer as hotfix
from tools.campaign_session_lifecycle import offset

COOP = 0x948000
CONTEXT = 0xd02000
AUTHORED = 0xd0a040                              # literal: the admission module assembles at import (the tests compare it)
SITE = 0x4fac34
OLD = bytes.fromhex('807d00017532')              # cmp byte [ebp+0],1 ; jne 0x4fac6c
KIND_ONE, KIND_ZERO_TEST, KIND_ZERO = 0x4fac3a, 0x4fac6c, 0x4fac72
CONTEXT_BYTES = {
    0x4fac30: bytes.fromhex('84db745f'),                 # test bl,bl ; je 0x4fac93
    0x4fac3a: bytes.fromhex('51668b4c2446'),             # kind-1 sequence: push ecx ; mov cx,[esp+0x46]
    0x4fac6c: bytes.fromhex('807d00007521'),             # cmp byte [ebp+0],0 ; jne 0x4fac93
    0x4fac72: bytes.fromhex('51668b4c2446'),             # kind-0 sequence
}


def verify(raw):
    for address, expected in ((SITE, OLD), *CONTEXT_BYTES.items()):
        at = offset(raw, address, len(expected))
        if raw[at:at + len(expected)] != expected:
            raise ValueError(f'Exact stock click-speech dispatch bytes required at {address:#x}')


def source():
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global click
click:
 cmp byte ptr [ebp],1
 jne not_one
 cmp dword ptr [{COOP:#x}],1
 jne one
 cmp dword ptr [{CONTEXT:#x}],4
 jne one
 cmp dword ptr [{AUTHORED:#x}],0
 je one
 jmp {KIND_ZERO:#x}
one:
 jmp {KIND_ONE:#x}
not_one:
 jmp {KIND_ZERO_TEST:#x}
'''


def build(address):
    machine, labels = emitter.assemble(source(), address, 'click')
    if len(machine) > hotfix.PAGE:
        raise ValueError('Bounded click-line page exceeded')
    return machine + bytes(hotfix.PAGE - len(machine)), labels


def plan(raw):
    verify(raw)
    machine, labels = build(hotfix.next_page_address(raw))
    return machine, [(SITE, b'\xe9' + hotfix.rel32(SITE, labels['click']) + b'\x90' * (len(OLD) - 5))]


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)


# Literal constant (the launcher has no assembler); verified against the layer in the tests.
HOOK_SPANS = ((SITE, len(OLD)),)
