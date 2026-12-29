"""Release V1: Solo Play can add a soldier to the squad at the Recruits window again.

The Recruits window enables its "add to squad" arrow when the squad is below its limit (``0x4d4f64``, ``call 0x6d1350``).
``campaign_recruits_workflow`` sends that call through ``0x15f4178``, which greys the arrow unless a shared co-op Recruits window
is open and this player may use it.  Unlike its other wrappers it has no "is there a shared window at all" test, so outside
co-op the arrow was always grey: in Solo Play (and every release since that layer) no soldier could be added with it.

Outside co-op the call now goes straight to the stock function.  In co-op nothing changes.  One 5-byte call, one page.
"""
import struct

from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_hotfix_layer as hotfix
from tools.campaign_session_lifecycle import offset

COOP = 0x948000
SITE, WRAPPER, SET_ENABLED = 0x4d4f64, 0x15f4178, 0x6d1350
OLD = b'\xe8' + struct.pack('<i', WRAPPER - (SITE + 5))          # the workflow layer's redirected call
HOOK_SPANS = ((SITE, len(OLD)),)


def verify(raw):
    at = offset(raw, SITE, len(OLD))
    if raw[at:at + len(OLD)] != OLD:
        raise ValueError(f'The Recruits workflow call is required at {SITE:#x}')


def source():
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global button

# Reached by the call at {SITE:#x}: ECX = the button, [esp+4] = enable.  Both targets return to the window themselves.
button:
 cmp dword ptr [{COOP:#x}],1
 je {WRAPPER:#x}
 jmp {SET_ENABLED:#x}
'''


def build(address):
    machine, labels = emitter.assemble(source(), address, 'button')
    return machine + bytes(hotfix.PAGE - len(machine)), labels


def plan(raw):
    verify(raw)
    machine, labels = build(hotfix.next_page_address(raw))
    return machine, [(SITE, b'\xe8' + hotfix.rel32(SITE, labels['button']))]


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)
