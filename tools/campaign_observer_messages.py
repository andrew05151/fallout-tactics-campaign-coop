"""Release V1: in co-op the messages of a player in Observer Mode reach the other player.

The game's server passes a chat packet on in ``0x63e1a0``.  In a running game it looks up the sender's player record; a sender who is
out of the game (record ``+8`` set, Observer Mode) is heard by other such players only, so that the dead tell the living nothing.  The
co-op layers send their agreements between the two games as such packets (in-game Load, departures, endings, shared windows).  With
the Guest's last soldier dead its answers never arrived: the Host's in-game Load ended after 6 s with "no answer from the other player".

One site: the store that marks the packet for the dead only.  In a co-op game it is left out; competitive multiplayer keeps the rule.
"""
from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_hotfix_layer as hotfix
from tools.campaign_session_lifecycle import offset

COOP = 0x948000                                             # 1 in a co-op session
SITE, SEND_ON = 0x63e205, 0x63e21c
OLD = bytes.fromhex('c644241001' 'eb10')                    # mov byte [esp+0x10],1 ; jmp SEND_ON
HOOK_SPANS = ((0x63e205, 7),)
# Stock bytes the page relies on: the flag starts at 0, the record's test in front, the flag's use behind, and the broadcast's own test.
CONTEXT = {
    0x63e1d0: bytes.fromhex('c644241000'),                  # mov byte [esp+0x10],0
    0x63e1fa: bytes.fromhex('85c0' '7407' '8a4808' '84c9' '7417'),
    SEND_ON: bytes.fromhex('8b0e' '81f92e010000' '7449'),   # mov ecx,[esi] ; cmp ecx,0x12e ; je
    0x63e8b7: bytes.fromhex('8a4c2428' '84c9' '740d' '8a4808' '84c9' '741c'),
}


def verify(raw):
    for address, expected in ((SITE, OLD), *CONTEXT.items()):
        at = offset(raw, address, len(expected))
        if raw[at:at + len(expected)] != expected:
            raise ValueError(f'Exact chat relay required at {address:#x}')                # also refuses a second application


def source():
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global observer
observer:
 cmp dword ptr ds:[{COOP:#x}],1
 je {SEND_ON:#x}
 mov byte ptr [esp+0x10],1
 jmp {SEND_ON:#x}
'''


def build(address):
    machine, labels = emitter.assemble(source(), address, 'observer')
    if len(machine) > hotfix.PAGE:
        raise ValueError('Bounded observer page exceeded')
    return machine + bytes(hotfix.PAGE - len(machine)), labels


def plan(raw):
    verify(raw)
    machine, labels = build(hotfix.next_page_address(raw))
    return machine, [(SITE, b'\xe9' + hotfix.rel32(SITE, labels['observer']) + b'\x90' * (len(OLD) - 5))]


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)
