"""V1.3: in co-op friendly fire, action point regeneration, real time and the time of day do not depend on the Host's multiplayer options.

A multiplayer World copies its match settings from the server (``0x4f4dae``), and the server copies them from the options in ``bos.cfg``
(``0x4a9b02``).  Single player calls ``0x654b80`` instead, which always sets action point regeneration to 1.0 and friendly fire to 0.25.
Co-op fixed most of these settings (``campaign_coop_setup.LOCKED``) but not these three, so whatever the Host had once chosen for an
ordinary multiplayer game came along; the time of day, which single player ignores (``0x4f4ee9``), did too.  Measured on 2026-12-28 (Host's options: friendly fire 100 %, regeneration 200 %, turn-based):
both co-op games ran with 1.0, 2.0 and turn-based combat (turn state 1, "Your Turn" / END TURN on the screen).

* At server creation (``0x4a9b15``) the four values are written into the co-op Host's server, so the Options read-outs and the Guest get them.
* Where a multiplayer World takes over its settings (``0x4f4dbf``, both games) they are written again, whatever server they came from.

The turn mode is real time because turn-based play is not supported in co-op.  Time of day 0 means the map's and the campaign's own clock:
any other value moves the World's clock at the start of a map.  The other two are single player's values.  ``bos.cfg`` is not
written.  Single player and ordinary multiplayer keep their options.
"""
from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_hotfix_layer as hotfix
from tools.campaign_session_lifecycle import offset

COOP, SERVER_VTABLE = 0x948000, 0x825260
SERVER, WORLD = 0x4a9b15, 0x4f4dbf
WORLD_CALL = 0x505800
WORLD_OLD = bytes.fromhex('8bcbe83a0a0100')                    # mov ecx,ebx ; call 0x505800  (EBX = World)
SERVER_SETTINGS, WORLD_SETTINGS = 0x31, 0x771
# (offset in the settings, value): action point regeneration 1.0, friendly fire 0.25, turnBasedMulti 0 = real time, timeOfDay 0.0 = the campaign's
RULES = ((0x14, 0x3f800000), (0x18, 0x3e800000), (0x20, 0), (0x38, 0))
HOOK_SPANS = ((SERVER, 5), (WORLD, len(WORLD_OLD)))
CONTEXT_BYTES = {
    0x4a9b1a: bytes.fromhex('e8e1a82700'),
    0x4f4dae: bytes.fromhex('8b7424108dbb71070000b916000000f3a5'),   # the World's settings copied from the caller's
    0x4f4ed2: bytes.fromhex('d986a9070000'),                         # fld [World+0x7a9]: the time of day is used only behind this
    0x4f4dc6: bytes.fromhex('5f5eb0015bc20800'),
    0x654b80: bytes.fromhex('33c0c7410401000000884124c741140000803fc741180000803e'),    # single player: +0x14 = 1.0, +0x18 = 0.25
}


def verify(raw):
    """The previous hook at server creation; everything else exact."""
    def at(address, size):
        position = offset(raw, address, size)
        return raw[position:position + size]
    if at(SERVER, 1) != b'\xe9':
        raise ValueError(f'Exact chained server creation hook required at {SERVER:#x}')
    for address, expected in ((WORLD, WORLD_OLD), *CONTEXT_BYTES.items()):
        if at(address, len(expected)) != expected:
            raise ValueError(f'Exact match settings bytes required at {address:#x}')     # also refuses a second application
    return hotfix.jump_target(raw, SERVER)


def source(server_prior):
    def write(register, base):
        return ''.join(f' mov dword ptr [{register}+{base + at:#x}],{value:#x}\n' for at, value in RULES)
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global server
.global world

server:                          # EAX = the new server or 0
 pushfd
 cmp dword ptr [{COOP:#x}],1
 jne server_done
 test eax,eax
 jz server_done
 cmp dword ptr [eax],{SERVER_VTABLE:#x}
 jne server_done
{write('eax', SERVER_SETTINGS)}server_done:
 popfd
 jmp {server_prior:#x}

world:                           # EBX = the World, its settings just copied; called in place of 0x505800
 cmp dword ptr [{COOP:#x}],1
 jne world_done
{write('ebx', WORLD_SETTINGS)}world_done:
 mov ecx,ebx
 jmp {WORLD_CALL:#x}
'''


def build(address, server_prior):
    machine, labels = emitter.assemble(source(server_prior), address, 'server')
    if len(machine) > hotfix.PAGE:
        raise ValueError('Bounded match rules page exceeded')
    return machine + bytes(hotfix.PAGE - len(machine)), labels


def plan(raw):
    prior = verify(raw)
    machine, labels = build(hotfix.next_page_address(raw), prior)
    return machine, [(SERVER, b'\xe9' + hotfix.rel32(SERVER, labels['server'])),
                     (WORLD, b'\xe8' + hotfix.rel32(WORLD, labels['world']) + b'\x90\x90')]


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)
