"""V1.4: in co-op a player whose soldiers are all dead sees nobody for the mission scripts.

When the last living unit of a player dies in a multiplayer World, the original makes that player an observer: byte ``+8`` of the player's
record (``0x54d944``).  Its visibility test (``0x508ff0``) then answers "seen" for every unit on the map, so that the observer's screen shows
them.  The script condition "Can See" asks the same test (the call at ``0x694fd8``), so a wiped Guest "saw" a unit at the other end of the map.
One script of the co-op campaign asks for the Guest's sight: the General's speech in Mission 26 opened at once and was missing at the real
meeting.  In single player a squad without living soldiers sees nobody.

This page stands at that one call.  In co-op (mode word 1) an observer's answer is 0; everything else is the original's test, reached with the
stack and registers it had.  The other callers (screen and minimap) are not touched, so the observer keeps the free view.

At the call EDX is the seer's record and the first of four arguments (``ret 0x10``); ECX is the World.  One site, one page.
"""
from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_hotfix_layer as hotfix
from tools.campaign_session_lifecycle import offset

COOP = 0x948000                                                              # the co-op mode word
OBSERVER = 8                                                                 # player record: byte set when the last unit has died
SITE, SEES = 0x694fd8, 0x508ff0
OLD = b'\xe8' + hotfix.rel32(SITE, SEES)                                     # call 0x508ff0
HOOK_SPANS = ((SITE, len(OLD)),)
# The stock code the page relies on.
CONTEXT_BYTES = {
    0x694fcf: bytes.fromhex('8b10' '8b0d64c58b00' '52'),                     # mov edx,[eax] (the record) ; mov ecx,[World] ; push edx
    0x694fdd: bytes.fromhex('83f801' '7434'),                                # cmp eax,1 ; je seen
    0x509078: bytes.fromhex('8a4208' '84c0' '740e'),                         # mov al,[edx+8] ; test al,al ; je: not an observer
    0x5093a8: bytes.fromhex('83c408' 'c21000'),                              # add esp,8 ; ret 0x10
    0x54d944: bytes.fromhex('c6470801'),                                     # mov byte [edi+8],1
}


def verify(raw):
    for address, expected in ((SITE, OLD), *CONTEXT_BYTES.items()):
        at = offset(raw, address, len(expected))
        if raw[at:at + len(expected)] != expected:
            raise ValueError(f'Exact stock script sight bytes required at {address:#x}')


def source():
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global sight
sight:
 cmp dword ptr ds:[{COOP:#x}],1
 jne stock
 test edx,edx
 je stock
 cmp byte ptr [edx+{OBSERVER}],0
 je stock
 xor eax,eax
 ret 0x10
stock:
 jmp {SEES:#x}
'''


def build(address):
    machine, labels = emitter.assemble(source(), address, 'sight')
    if len(machine) > hotfix.PAGE:
        raise ValueError('Bounded observer-sight page exceeded')
    return machine + bytes(hotfix.PAGE - len(machine)), labels


def plan(raw):
    verify(raw)
    machine, labels = build(hotfix.next_page_address(raw))
    return machine, [(SITE, b'\xe8' + hotfix.rel32(SITE, labels['sight']))]


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)
