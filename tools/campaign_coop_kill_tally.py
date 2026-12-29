"""Alpha 04 hotfix 3 (F3): campaign co-op keeps the computer players' kill tallies, as single player does.

The stock multiplayer-only update ``0x4fd320`` (single caller ``0x4fcaff``, inside an update that returns at once unless the World
is multiplayer) empties the kill tally of every player record that is not a participant.  Campaign co-op runs the missions in
multiplayer mode with only players 1 and 38 participating, so every campaign computer player below 38 lost its kills in the same
tick: Peoria's turret rule (kills by player 30 of player 3) could never fire and the Elder gave the fourth fusion cell although
the turrets had killed villagers (``poc/alpha4/ALPHA4_HOTFIX3_REPORT.md`` section 5.2, causal test pm2).

At the head of the per-record reset (``0x4fd3b7``) co-op (``0x948000`` = 1) now continues with the next record.  Outside campaign
co-op the displaced store runs and the stock path is unchanged.  Single player never reaches this function.  The skipped block
leaves EBX, EBP, EDI and the loop locals alone and the loop head reloads EAX, ESI, ECX and EDX.
"""
from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_hotfix_layer as hotfix
from tools.campaign_session_lifecycle import offset

SITE = 0x4fd3b7                                   # mov dword ptr [eax+0x123],esi
OLD = bytes.fromhex('89b023010000')
RESUME, NEXT = SITE + len(OLD), 0x4fd444
COOP = 0x948000
CONTEXT = {
    0x4fd37f: bytes.fromhex('8a480484c97431'),                    # mov cl,[eax+4] ; test cl,cl ; je SITE
    0x4fd342: bytes.fromhex('8b873307000033f6'),                  # loop head: mov eax,[edi+0x733] ; xor esi,esi
    RESUME: bytes.fromhex('8bb01b0100008b9017010000'),            # mov esi,[eax+0x11b] ; mov edx,[eax+0x117]
    NEXT: bytes.fromhex('8b442414450 55d010000'.replace(' ', '')),  # mov eax,[esp+0x14] ; inc ebp ; add eax,0x15d
}


def verify(raw):
    for address, expected in ((SITE, OLD), *CONTEXT.items()):
        at = offset(raw, address, len(expected))
        if raw[at:at + len(expected)] != expected:
            raise ValueError(f'Exact multiplayer record reset bytes required at {address:#x}')


def source():
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global keep
keep:
 cmp dword ptr [{COOP:#x}],1
 je {NEXT:#x}
 mov dword ptr [eax+0x123],esi
 jmp {RESUME:#x}
'''


def build(address):
    machine, labels = emitter.assemble(source(), address, 'keep')
    if len(machine) > hotfix.PAGE:
        raise ValueError('Bounded kill tally page exceeded')
    return machine + bytes(hotfix.PAGE - len(machine)), labels


def plan(raw):
    verify(raw)
    machine, labels = build(hotfix.next_page_address(raw))
    return machine, [(SITE, b'\xe9' + hotfix.rel32(SITE, labels['keep']) + b'\x90')]


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)


# Literal constant (the launcher has no assembler); verified against the layer in the tests.
HOOK_SPANS = ((SITE, len(OLD)),)
