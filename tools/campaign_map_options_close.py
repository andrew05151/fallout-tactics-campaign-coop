"""Release V1: DONE and CANCEL close Game Options when the Host opened it from the World Map's menu.

Game Options has two homes.  From the Main Menu and from the World Map it is a modal window; inside a mission it is a screen of the
running game.  Its common end (``0x4b4c00``) tells them apart by the game object ``0x8bc384``: with one, it asks the game for its play
screen (``0x471ad0``, 2); without one, it closes the window.  In single player no game exists on the World Map.  In co-op the World Map
that follows a mission opens over the mission's game, so the window stayed for good, with the Host caught in it and the Guest waiting.

One site: that test.  A window whose parent is the World Map (vtable ``0x82d2a8``) is closed the stock way; everything else is decided
as before.
"""
from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_hotfix_layer as hotfix
from tools.campaign_session_lifecycle import offset

GAME, MAP_VTABLE, PARENT = 0x8bc384, 0x82d2a8, 0x14
SITE, IN_GAME, CLOSE = 0x4b4c5b, 0x4b4c65, 0x4b4c70
OLD = bytes.fromhex('8b0d84c38b00' '85c9' '740b')           # mov ecx,[GAME] ; test ecx,ecx ; je CLOSE
HOOK_SPANS = ((0x4b4c5b, 10),)
# Stock bytes the page relies on: EBX = the options window, both ends of the test, and the World Map's menu giving its own parent.
CONTEXT = {
    0x4b4c05: bytes.fromhex('53' '85c0' '8bd9'),             # push ebx ; test eax,eax ; mov ebx,ecx
    IN_GAME: bytes.fromhex('6a02' 'e864cefbff' '5b' 'c20400'),
    CLOSE: bytes.fromhex('8b03' '6a10' '8bcb' 'ff5038' '5b' 'c20400'),
    0x6b4b76: bytes.fromhex('8b4e14' '51' '8bc8' 'e87ff0dfff'),
}


def verify(raw):
    for address, expected in ((SITE, OLD), *CONTEXT.items()):
        at = offset(raw, address, len(expected))
        if raw[at:at + len(expected)] != expected:
            raise ValueError(f'Exact Game Options close required at {address:#x}')        # also refuses a second application


def source():
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global options_end
options_end:
 mov ecx,[ebx+{PARENT}]
 test ecx,ecx
 jz stock
 cmp dword ptr [ecx],{MAP_VTABLE:#x}
 je {CLOSE:#x}
stock:
 mov ecx,dword ptr ds:[{GAME:#x}]
 test ecx,ecx
 jz {CLOSE:#x}
 jmp {IN_GAME:#x}
'''


def build(address):
    machine, labels = emitter.assemble(source(), address, 'options_end')
    if len(machine) > hotfix.PAGE:
        raise ValueError('Bounded Game Options page exceeded')
    return machine + bytes(hotfix.PAGE - len(machine)), labels


def plan(raw):
    verify(raw)
    machine, labels = build(hotfix.next_page_address(raw))
    return machine, [(SITE, b'\xe9' + hotfix.rel32(SITE, labels['options_end']) + b'\x90' * (len(OLD) - 5))]


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)
