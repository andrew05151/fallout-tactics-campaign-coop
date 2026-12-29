"""Alpha 4 layer: the Host's automatic entry into the next World clears the same interaction state as the Guest's
automatic Join (``campaign_guest_transition_reset``).

Found natively on 2026-11-30 while testing the Guest fix: the Host left Bunker Beta and re-entered it from the world map;
the new World had another address and the Host's shared-dialogue page was still bound to the old one (state 2, old World).
A conversation with the Medical Officer then opened on the Guest only.  The Host's transitions do not pass through a
player menu callback (the session reset ran once, at the cold Load), so, as on the Guest, the page was only retired when
Wine happened to reuse the World address.

This layer hooks the one instruction of the entry-Host confirmation that records it as armed (``campaign_entry_host``,
``inc dword ptr [H+20]``, reached once per automatic lobby, after the previous native game is retired and before the new
server exists) and calls the current callee of the global runtime reset's call at ``0x16063b8``, preserving the unified
context word, every register and the flags.
"""
import struct

from tools import campaign_entry_host as entry_host
from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_guest_transition_reset as guest
from tools import campaign_hotfix_layer as hotfix
from tools.campaign_session_lifecycle import offset

SITE = 0x15c6094                                   # inc dword ptr [H+20] (right after "mov dword ptr [H],1")
H = 0x1581d40                                      # campaign_entry_host.DATA
OLD = bytes.fromhex('ff05') + struct.pack('<I', H + 20)
BEFORE = bytes.fromhex('c705') + struct.pack('<II', H, 1)
RESET_CALL, CONTEXT = guest.RESET_CALL, guest.CONTEXT
HOOK_SPANS = ((SITE, len(OLD)),)


def verify(raw):
    if entry_host.DATA != H:
        raise ValueError('Exact entry-Host state page required')
    at = offset(raw, SITE - len(BEFORE), len(BEFORE) + len(OLD))
    if raw[at:at + len(BEFORE) + len(OLD)] != BEFORE + OLD:
        raise ValueError(f'Exact entry-Host confirmation required at {SITE:#x}')
    return hotfix.jump_target(raw, RESET_CALL)


def source(chain):
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global armed
armed:
 pushfd
 pushad
 cld
 push dword ptr [{CONTEXT:#x}]
 call {chain:#x}
 pop dword ptr [{CONTEXT:#x}]
 popad
 popfd
 inc dword ptr [{H + 20:#x}]
 jmp {SITE + len(OLD):#x}
'''


def build(address, chain):
    machine, labels = emitter.assemble(source(chain), address, 'armed')
    if len(machine) > hotfix.PAGE:
        raise ValueError('Bounded page exceeded')
    return machine + bytes(hotfix.PAGE - len(machine)), labels


def plan(raw):
    chain = verify(raw)
    machine, labels = build(hotfix.next_page_address(raw), chain)
    return machine, [(SITE, b'\xe9' + hotfix.rel32(SITE, labels['armed']) + b'\x90' * (len(OLD) - 5))]


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)
