"""V1.3: in co-op the path search may look as far as in Solo Play.

An actor's move order (``0x55d660``, ``Actor`` vtable slot ``+0x464``) gets a factor from its caller (soldiers 4.0, sometimes 2.5; enemies
mostly more), adds 1.5 up to twice and holds the result to 0.5 .. 4.5 in single player and to 0.5 .. 3.0 in a multiplayer World
(``World+0x7c9``).  The held factor is used once (``0x55dc56``): it multiplies clamp(distance x 50, 1200 for a player's unit or 500, 3000),
and the product is the total number of nodes the path search (``0x5346d0``) may visit.  A search that runs out ends without a way or with
the best part of one.  It is NOT a speed: the nodes per update stay at 850 / 300 with either limit and no movement rate reads the factor
(upright walking measured the same, 0.1484 units per tick, in Solo Play and with both limits).

Measured on 2026-12-28 (Kansas City): with the old limit three soldier orders ended exactly at 3600 nodes and two of them did not move
the soldier; with this layer 10 of 64 large enemy searches needed more than two thirds of their budget (up to 6254 of 6300), which the old
limit would have cut short (if their factor was 4.5, the usual one).  Not obtained: one and the same order ending visibly differently side by side.

The one question to the flag at ``0x55d9ea`` now answers no in co-op, for every actor.  Vehicles have their own move function, which asks
nothing of the flag.  The factor follows from the actor and the World alone, so both games compute the same.  Single player and ordinary
multiplayer keep their limits.
"""
from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_hotfix_layer as hotfix
from tools.campaign_session_lifecycle import offset

COOP, MULTIPLAYER = 0x948000, 0x7c9
SITE, OLD = 0x55d9ea, bytes.fromhex('8a82c9070000')   # mov al,[edx+0x7c9]  (EDX = World)
RESUME = 0x55d9f0                                      # test al,al ; je: the single player limits
HOOK_SPANS = ((SITE, len(OLD)),)
CONTEXT_BYTES = {
    0x55d9e4: bytes.fromhex('8b1564c58b00'),           # mov edx,[World]
    RESUME: bytes.fromhex('84c0743d'),                 # test al,al ; je 0x55da31
    0x55d9f4: bytes.fromhex('d905eca68000'),           # fld [0x80a6ec] (multiplayer: 3.0)
    0x55da31: bytes.fromhex('d90590c18000'),           # fld [0x80c190] (single player: 4.5)
    0x80a6ec: bytes.fromhex('00004040'),
    0x80c190: bytes.fromhex('00009040'),
    0x80c634: (0x55d660).to_bytes(4, 'little'),        # Actor vt+0x464: this move function
}


def verify(raw):
    for address, expected in ((SITE, OLD), *CONTEXT_BYTES.items()):
        at = offset(raw, address, len(expected))
        if raw[at:at + len(expected)] != expected:
            raise ValueError(f'Exact path search factor bytes required at {address:#x}')   # also refuses a second application


def source():
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global factor

factor:
 mov al,byte ptr [edx+{MULTIPLAYER:#x}]
 cmp dword ptr [{COOP:#x}],1
 jne resume
 xor al,al
resume:
 jmp {RESUME:#x}
'''


def build(address):
    machine, labels = emitter.assemble(source(), address, 'factor')
    if len(machine) > hotfix.PAGE:
        raise ValueError('Bounded path search budget page exceeded')
    return machine + bytes(hotfix.PAGE - len(machine)), labels


def plan(raw):
    verify(raw)
    machine, labels = build(hotfix.next_page_address(raw))
    return machine, [(SITE, (b'\xe9' + hotfix.rel32(SITE, labels['factor'])).ljust(len(OLD), b'\x90'))]


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)
