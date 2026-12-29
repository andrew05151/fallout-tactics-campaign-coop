"""Release V1: CLOSE on the co-op end screen leaves to the Main Menu instead of building a leftover lobby.

Host and Guest run the loop of ``0x637720`` (lobby, game, end screen).  The game's normal end sets ``Client+0x1f3`` (``0x47a2d0``) and the
loop, at ``0x637a5b``, then builds the lobby again: after a co-op defeat or a lost partner that lobby is dead (the earlier dead-lobby layers
only rescue a press inside it).  Leave Game ends the same loop with that byte 0, through ``0x637a72``.

``0x637a40`` (``mov byte [0x8bddbd],0``, 7 bytes) runs only after an end screen has closed, never for a transition or a seamless Load.  In
co-op (``[0x948000] == 1``) the layer also clears ``Client+0x1f3`` there, so the loop ends exactly as after Leave Game.  Ordinary
multiplayer is unchanged.  One site, one page, no state.
"""
from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_hotfix_layer as hotfix
from tools.campaign_session_lifecycle import offset

COOP = 0x948000
SITE, NEXT = 0x637a40, 0x637a47
OLD = bytes.fromhex('c605bddd8b0000')                  # mov byte [0x8bddbd],0
HOOK_SPANS = ((SITE, len(OLD)),)
CONTEXT_BYTES = {
    0x637a5b: bytes.fromhex('8a86f3010000' '84c0' '740d' 'f6860001000008' '0f841bfdffff'),  # flag set -> rebuild the lobby (0x63778d)
    0x637a72: bytes.fromhex('6a01b968e38b00e8'),       # leave: push 1 ; mov ecx,0x8be368 ; call
}


def verify(raw):
    for address, expected in ((SITE, OLD), *CONTEXT_BYTES.items()):
        at = offset(raw, address, len(expected))
        if raw[at:at + len(expected)] != expected:
            raise ValueError(f'Exact end screen close bytes required at {address:#x}')


def source():
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global closed
closed:
 mov byte ptr ds:[0x8bddbd],0
 cmp dword ptr ds:[{COOP:#x}],1
 jne done
 mov byte ptr [esi+0x1f3],0
done:
 jmp {NEXT:#x}
'''


def build(address):
    machine, labels = emitter.assemble(source(), address, 'closed')
    if len(machine) > hotfix.PAGE:
        raise ValueError('Bounded close page exceeded')
    return machine + bytes(hotfix.PAGE - len(machine)), labels


def plan(raw):
    verify(raw)
    machine, labels = build(hotfix.next_page_address(raw))
    return machine, [(SITE, b'\xe9' + hotfix.rel32(SITE, labels['closed']) + b'\x90' * (len(OLD) - 5))]


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)
