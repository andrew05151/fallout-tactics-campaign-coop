"""Release V1: in co-op, Host and Guest soldiers are one squad for Team Player, Loner and Leader; Vat Skin also affects enemies.

Every ten seconds of World time each actor scans the living units within ten tiles (``0x57cb90``) and, for each, compares the
controller index ``+0x163`` of the unit and of itself (``0x57ce3a``).  Only equal indices count, so in co-op (Host 1, Guest 38)
a soldier with only the partner's soldiers nearby got no Team Player bonus, kept the Loner bonus and got nothing from the partner's
Leader, and a disarming failure on the partner's trap failed where one's own trap would be disarmed (``0x5d0ac3``).

* A unit of the partner now counts like one's own: the pair 1/38, in co-op only.
* Vat Skin says it affects "friend or foe", but the same test hid it from every other controller.  Units of any other controller now
  reach the Vat Skin check (not the Leader or teammate steps), in co-op and in single player.  Only units with an actor's stats are
  asked (a foreign vehicle is left alone, as it has been).  Competitive multiplayer keeps the stock rule.
* The partner's trap counts as one's own when disarming fails (co-op only).

The controller index is World data and nothing random is drawn, so both games compute the same; the perks are re-evaluated within
ten seconds, so saves need no change.  Two sites, one page.  The stubs keep EAX, EBX, EBP, ESI and EDI, which both callers use.
"""
from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_hotfix_layer as hotfix
from tools.campaign_session_lifecycle import offset

COOP, WORLD, MULTIPLAYER = 0x948000, 0x8bc564, 0x7c9
HOST, GUEST = 1, 38
ACTOR_STATS = 0x57e1e0                                         # the actor classes' ``vt+0x57c``
SITE, OLD = 0x57ce3a, bytes.fromhex('8b8e630100003bd1757d')     # mov ecx,[esi+0x163] ; cmp edx,ecx ; jne 0x57cec1
SAME, VAT_SKIN, NEXT = 0x57ce44, 0x57ce84, 0x57cec1
TRAP, TRAP_OLD = 0x5d0ac3, bytes.fromhex('3b88630100007459')   # cmp ecx,[eax+0x163] ; je 0x5d0b24
TRAP_OWN, TRAP_FOREIGN = 0x5d0b24, 0x5d0acb
HOOK_SPANS = ((SITE, len(OLD)), (TRAP, len(TRAP_OLD)))
# The code the stubs continue into, as they rely on it: the other unit's index was just loaded from ECX (the other unit), the
# same-controller path, the Vat Skin check and the loop step.
CONTEXT_BYTES = {
    0x57ce34: bytes.fromhex('8b9163010000'),                 # mov edx,[ecx+0x163]
    SAME: bytes.fromhex('8bcd81e1ffff0000'),                 # mov ecx,ebp ; and ecx,0xffff
    VAT_SKIN: bytes.fromhex('a164c58b0081e5ffff0000'),       # mov eax,[World] ; and ebp,0xffff
    NEXT: bytes.fromhex('8b4c241c8b442420'),                 # mov ecx,[esp+0x1c] ; mov eax,[esp+0x20]
    0x5d0abd: bytes.fromhex('8b8d63010000'),                 # mov ecx,[ebp+0x163] (the soldier)
    TRAP_FOREIGN: bytes.fromhex('8b1544ea8200'), TRAP_OWN: bytes.fromhex('8b1544ea8200'),
}


def verify(raw):
    for address, expected in ((SITE, OLD), (TRAP, TRAP_OLD), *CONTEXT_BYTES.items()):
        at = offset(raw, address, len(expected))
        if raw[at:at + len(expected)] != expected:
            raise ValueError(f'Exact squad perk bytes required at {address:#x}')


def source():
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global scan,trap

# EDX = the other unit's controller, ECX = the other unit, ESI = the scanning actor.
scan:
 cmp edx,dword ptr [esi+{0x163:#x}]
 je {SAME:#x}
 cmp dword ptr [{COOP:#x}],1
 jne not_coop
 cmp edx,{HOST}
 jne scan_guest
 cmp dword ptr [esi+0x163],{GUEST}
 je {SAME:#x}
 jmp vat
scan_guest:
 cmp edx,{GUEST}
 jne vat
 cmp dword ptr [esi+0x163],{HOST}
 je {SAME:#x}
 jmp vat
not_coop:
 mov edx,dword ptr [{WORLD:#x}]
 cmp byte ptr [edx+{MULTIPLAYER:#x}],0
 jne {NEXT:#x}
vat:
 mov edx,dword ptr [ecx]
 cmp dword ptr [edx+0x57c],{ACTOR_STATS:#x}
 jne {NEXT:#x}
 jmp {VAT_SKIN:#x}

# ECX = the disarming soldier's controller, EAX = the trap.
trap:
 cmp ecx,dword ptr [eax+0x163]
 je {TRAP_OWN:#x}
 cmp dword ptr [{COOP:#x}],1
 jne {TRAP_FOREIGN:#x}
 mov edx,dword ptr [eax+0x163]
 cmp ecx,{HOST}
 jne trap_guest
 cmp edx,{GUEST}
 je {TRAP_OWN:#x}
 jmp {TRAP_FOREIGN:#x}
trap_guest:
 cmp ecx,{GUEST}
 jne {TRAP_FOREIGN:#x}
 cmp edx,{HOST}
 je {TRAP_OWN:#x}
 jmp {TRAP_FOREIGN:#x}
'''


def build(address):
    machine, labels = emitter.assemble(source(), address, 'scan')
    if len(machine) > hotfix.PAGE:
        raise ValueError('Bounded squad-perk page exceeded')
    return machine + bytes(hotfix.PAGE - len(machine)), labels


def plan(raw):
    verify(raw)
    machine, labels = build(hotfix.next_page_address(raw))
    patches = [(site, (b'\xe9' + hotfix.rel32(site, labels[label])).ljust(len(old), b'\x90'))
               for site, old, label in ((SITE, OLD, 'scan'), (TRAP, TRAP_OLD, 'trap'))]
    return machine, patches


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)
