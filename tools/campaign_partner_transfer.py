"""V1.2: Steal between the two players' soldiers always succeeds, as it does between soldiers of one player.

The original lets a player move items between his own soldiers with Steal: after the skill roll the transfer code compares the owners of the
two soldiers (``0x559e18``) and equal owners go on to the success path whatever the roll said.  The partner's soldiers have another owner, so
the roll decided and a failure read "Caught".

The project has had this rule since Alpha 2 (``campaign_friendly_transfer``), as a check in front of the roll.  Measured on
``release-v1.2-review2``: it works in missions and Bunkers, recruits included, but not in random encounters (6 of 6 failed).  Its hook at
``0x5599ed`` stays and does what it did.

Here the comparison itself knows the partner: in co-op an owner pair out of {1, 38} (Host, Guest) counts as equal.  The stock path for
one's own soldiers follows, with its own capacity, weight and item rules.  The roll in front has already been made and draws the same random
numbers as before, on both games.  Everybody else (townspeople, enemies, traders) has another owner and keeps the original rules, as do Solo
Play and ordinary multiplayer.

Live at the hook: EBP = the acting soldier, EDI = his owner, ECX = the other one, flags of ``cmp [ecx+0x163],edi``; AX and DX hold the
handle the success path expects.  Both exits overwrite ECX before they read it.  No state word.
"""
from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_hotfix_layer as hotfix
from tools.campaign_session_lifecycle import offset

COOP, OWNER = 0x948000, 0x163
HOST, GUEST = 1, 38
SITE, OLD = 0x559e1e, bytes.fromhex('0f84bd050000')        # je 0x55a3e1
SUCCESS, ROLLED = 0x55a3e1, 0x559e24
HOOK_SPANS = ((SITE, len(OLD)),)
CONTEXT = {
    0x559e12: bytes.fromhex('8bbd63010000' '39b963010000'),       # mov edi,[ebp+0x163] ; cmp [ecx+0x163],edi
    ROLLED: bytes.fromhex('85db' '0f8db5050000' '8b8eb9020000'),  # test ebx,ebx ; jge SUCCESS ; mov ecx,[esi+0x2b9]
    SUCCESS: bytes.fromhex('33c9' '66894c2414'),                  # xor ecx,ecx ; mov [esp+0x14],cx
}


def verify(raw):
    for address, expected in ((SITE, OLD), *CONTEXT.items()):
        at = offset(raw, address, len(expected))
        if raw[at:at + len(expected)] != expected:
            raise ValueError(f'Exact stock transfer code required at {address:#x}')


def source():
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global owners

owners:
 je {SUCCESS:#x}
 cmp dword ptr [{COOP:#x}],1
 jne rolled
 cmp edi,{HOST}
 je other
 cmp edi,{GUEST}
 jne rolled
other:
 mov ecx,[ecx+{OWNER:#x}]
 cmp ecx,{HOST}
 je {SUCCESS:#x}
 cmp ecx,{GUEST}
 je {SUCCESS:#x}
rolled:
 jmp {ROLLED:#x}
'''


def build(address):
    machine, labels = emitter.assemble(source(), address, 'owners')
    if len(machine) > hotfix.PAGE:
        raise ValueError('Bounded transfer page exceeded')
    return machine + bytes(hotfix.PAGE - len(machine)), labels


def plan(raw):
    verify(raw)
    machine, labels = build(hotfix.next_page_address(raw))
    return machine, [(SITE, b'\xe9' + hotfix.rel32(SITE, labels['owners']) + b'\x90')]


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)
