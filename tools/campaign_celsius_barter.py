"""Alpha 3.2 layer 22: the Bunker Medical Officer (Celsius) can barter through the shared Bunker barter.

Nov 24 playtest (Opus reports I and I-follow-up, ``poc/alpha32/opus/I_REPORT.md``): five shared dialogues with Celsius (04:03:33-04:04:35Z) each ended with ``merchant.open_calls = 0``:
the Barter button is enabled (the enable hook ``0x1557000`` is generic and calls the native predicate ``0x57e2a0``), but the click hook then required the NPC to be owner 3 (the
Quartermaster, Octavius) with IsQuarterMaster 1; Celsius is the only actor with Player Index 5 (``CORE_medCelsius``, Can Barter 1, IsQuarterMaster 0), so the click silently returned.  The same
owner-3 rule sits in four more live places of the shared barter (the old ``0xa40000`` pages that still carry Octavius literals are dead code); patching only the click would let the
Host open a barter that the receive checks refuse, or let both clients enter barter and fail the first stage/Offer hash and end in the 20 s recovery, so all five sites change in ONE layer
(one transform: all old bytes verified, all patches written, or nothing; an image with any one of them is refused):
* A ``0x15571ae`` Host click / request gate: owner 3 keeps the original stream (hp, IsQuarterMaster, CanBarter); owner 5 needs hp > 0 and the native predicate ``[vtbl+0x3f8]`` (the same predicate the receive side calls);
* B ``0x1557507`` merchant eligibility on receive (runs on BOTH clients): owner 3 or 5 continue to the original hp + predicate code;
* C ``0x15583fa`` transaction pre/post-state hash (stage, Offer and ACK validation): owner 3 or 5;
* D ``0x15586bf`` the "clean" path (unreachable today, patched for symmetry): owner 3 or 5;
* E ``0x16360c1`` native-close guard (the "Octavius dialogue before Barter" scope, which swallows the observer's Escape): the literal NPC id ``0x600014`` keeps its path, any other NPC is resolved
  with the shared ``resolve_npc`` (``0x1554335``: ``eax`` = full id, ``ebp`` = World, registers and flags preserved, only ``eax`` returned) and owner 5 takes the same path.
For owner 3 every stub's first instruction is the original comparison followed by a jump to the original next instruction, and no register or memory is written before that jump, so Octavius takes
exactly the same instructions as before; every NPC other than Celsius (owner 5) reaches the original failure target.  Owner 5 is deliberately specific: Smith (owner 7), Shauri, Tiduk (owner 8)
and Timothy (owner 11) also have Can Barter set but are not enabled here.  Untested natively: BOS-scrip pricing for Celsius (no co-op code reads ``+0x1057``; the hash covers inventories and offer windows,
not prices).  For Alpha 4: check whether Celsius keeps owner 5 in Bunker 02.
"""
from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_hotfix_layer as hotfix
from tools.campaign_session_lifecycle import offset

CELSIUS_OWNER = 5
OWNER = 0x163
HP = 0x281
PREDICATE_SLOT = 0x3f8
RESOLVE_NPC = 0x1554335
NPC_ID = 0xa45010
WORLD = 0x8bc564
SITES = {                                                        # address: (old bytes, bytes patched, label)
    0x15571ae: (bytes.fromhex('83be6301000003' '7557'), 9, 'a'),      # cmp [esi+0x163],3 ; jne 0x155720e
    0x1557507: (bytes.fromhex('83be6301000003' '751d'), 9, 'b'),      # cmp [esi+0x163],3 ; jne 0x155752d
    0x15583fa: (bytes.fromhex('83b86301000003' '752d'), 9, 'c'),      # cmp [eax+0x163],3 ; jne 0x1558430
    0x15586bf: (bytes.fromhex('83b86301000003' '7546'), 9, 'd'),      # cmp [eax+0x163],3 ; jne 0x155870e
    0x16360c1: (bytes.fromhex('813d1050a40014006000' '0f85d8000000'), 16, 'e'),   # cmp [0xa45010],0x600014 ; jne 0x16361a9
}
CONTEXT = {
    0x15571b7: bytes.fromhex('83be8102000000'),                  # A next: cmp [esi+0x281],0
    0x15571d2: bytes.fromhex('833d00' '52a400' '00'),            # A accept: cmp [0xa45200],0
    0x155720e: bytes.fromhex('619dc20400'),                      # A reject: popad ; popfd ; ret 4
    0x1557510: bytes.fromhex('83be8102000000'),                  # B next
    0x155752d: bytes.fromhex('31c0c3'),                          # B reject: xor eax,eax ; ret
    0x1558403: bytes.fromhex('89c68b8606100000'),                # C next: mov esi,eax ; mov eax,[esi+0x1006]
    0x15586c8: bytes.fromhex('8b800a100000'),                    # D next
    0x16360d1: bytes.fromhex('833dbc50a40001'),                  # E next: cmp [0xa450bc],1
    0x1554335: None,                                             # resolve_npc entry (checked for readability only)
}
A_NEXT, A_ACCEPT, A_REJECT = 0x15571b7, 0x15571d2, 0x155720e
B_NEXT, B_REJECT = 0x1557510, 0x155752d
C_NEXT, C_REJECT = 0x1558403, 0x1558430
D_NEXT, D_REJECT = 0x15586c8, 0x155870e
E_NEXT, E_REJECT = 0x16360d1, 0x16361a9


def verify(raw):
    for address, (expected, span, _) in SITES.items():
        at = offset(raw, address, len(expected))
        if raw[at:at + len(expected)] != expected:
            raise ValueError(f'Exact live shared-barter owner check required at {address:#x}')
    for address, expected in CONTEXT.items():
        at = offset(raw, address, len(expected) if expected else 1)
        if expected and raw[at:at + len(expected)] != expected:
            raise ValueError(f'Exact live shared-barter context bytes required at {address:#x}')


def source():
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global site_a,site_b,site_c,site_d,site_e
# A: Host click / request gate.  ESI = the NPC actor.  EAX/ECX/EDX are dead (reloaded at 0x15571e5 / 0x15571fe) inside the pushfd/pushad frame.
site_a:
 cmp dword ptr [esi+{OWNER:#x}],3
 je {A_NEXT:#x}
 cmp dword ptr [esi+{OWNER:#x}],{CELSIUS_OWNER}
 jne {A_REJECT:#x}
 cmp dword ptr [esi+{HP:#x}],0
 jle {A_REJECT:#x}
 mov ecx,esi
 mov eax,[esi]
 call dword ptr [eax+{PREDICATE_SLOT:#x}]
 test al,al
 jz {A_REJECT:#x}
 jmp {A_ACCEPT:#x}
# B: merchant eligibility on receive (both clients).  ESI = the NPC actor; the original hp + predicate code follows.
site_b:
 cmp dword ptr [esi+{OWNER:#x}],3
 je {B_NEXT:#x}
 cmp dword ptr [esi+{OWNER:#x}],{CELSIUS_OWNER}
 je {B_NEXT:#x}
 jmp {B_REJECT:#x}
# C: transaction state hash.  EAX = the actor.
site_c:
 cmp dword ptr [eax+{OWNER:#x}],3
 je {C_NEXT:#x}
 cmp dword ptr [eax+{OWNER:#x}],{CELSIUS_OWNER}
 je {C_NEXT:#x}
 jmp {C_REJECT:#x}
# D: the clean path (unreachable today).  EAX = the actor.
site_d:
 cmp dword ptr [eax+{OWNER:#x}],3
 je {D_NEXT:#x}
 cmp dword ptr [eax+{OWNER:#x}],{CELSIUS_OWNER}
 je {D_NEXT:#x}
 jmp {D_REJECT:#x}
# E: native-close guard.  EAX = local phase, EBX = toggle flag, EDX = Game: all preserved.
site_e:
 cmp dword ptr [{NPC_ID:#x}],0x600014
 je {E_NEXT:#x}
 push eax
 push ebp
 mov ebp,[{WORLD:#x}]
 mov eax,[{NPC_ID:#x}]
 call {RESOLVE_NPC:#x}
 test eax,eax
 jz e_no
 cmp dword ptr [eax+{OWNER:#x}],{CELSIUS_OWNER}
 jne e_no
 pop ebp
 pop eax
 jmp {E_NEXT:#x}
e_no:
 pop ebp
 pop eax
 jmp {E_REJECT:#x}
'''


def build(address):
    machine, labels = emitter.assemble(source(), address, 'site_a')
    if len(machine) > hotfix.PAGE:
        raise ValueError('Bounded Celsius barter page exceeded')
    return machine + bytes(hotfix.PAGE - len(machine)), labels


def plan(raw):
    verify(raw)
    machine, labels = build(hotfix.next_page_address(raw))
    patches = []
    for address, (expected, span, letter) in SITES.items():
        patches.append((address, b'\xe9' + hotfix.rel32(address, labels['site_' + letter]) + b'\x90' * (span - 5)))
    return machine, patches


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)


# Literal constants (the launcher has no assembler); verified against the layer in the tests.
HOOK_SPANS = ((0x15571ae, 9), (0x1557507, 9), (0x15583fa, 9), (0x15586bf, 9), (0x16360c1, 16))
