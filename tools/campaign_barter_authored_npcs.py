"""Alpha 4 layer 46: every original Bunker barter NPC trades through the shared Bunker barter (owner decision D2, requirement 49).

Layer 22 re-pointed the five live owner checks of the shared barter to admit controller 3 (the Quartermaster) and controller 5
(the Medical Officer) only, so the other authored barter owners of Bunker Alpha stayed silent: the Mechanic (controller 7), the
tribals Shauri and Tiduk (8) and the second medic Timothy (11); Beta and Gamma add merchants on 9, 10 and 14
(``campaign_alpha4_progression.BUNKERS``).  This layer re-points the same five sites, as one transform, to one rule: the
merchant must belong to a non-player controller (not 0, 1 or 38) and, where layer 22 asked the game (the Host's click and the
receive check), the original barter predicate of the actor (``vt+0x3f8``) with hit points above zero.  Controller 3 keeps the
accepted Quartermaster path.  These pages run only inside the shared Bunker dialogue, so mission actors that carry service flags
(Quincy's enemies) are never reached.

* A ``0x15571ae`` Host click / request gate: 3 -> the stock QuarterMaster stream; NPC owner with hp and predicate -> accept.
* B ``0x1557507`` merchant eligibility on receive (both clients): NPC owner -> the original hp + predicate code.
* C ``0x15583fa`` transaction pre/post-state hash and D ``0x15586bf`` clean path: NPC owner continues.
* E ``0x16360c1`` native-close guard: Octavius' id keeps its path; any other NPC owner takes it too.
Layer 22's page is unchanged and no longer entered.  Not verified: BOS-scrip totals after a trade with a scrip merchant (no
co-op code reads that flag; the transaction hash covers inventories and offer windows).
"""
from tools import campaign_celsius_barter as celsius
from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_hotfix_layer as hotfix
from tools.campaign_session_lifecycle import offset

OWNER, HP, PREDICATE_SLOT = celsius.OWNER, celsius.HP, celsius.PREDICATE_SLOT
NPC_ID, WORLD, RESOLVE_NPC = celsius.NPC_ID, celsius.WORLD, celsius.RESOLVE_NPC
GUEST = 38
# Literal constant (the launcher has no assembler); verified against the layer in the tests.
HOOK_SPANS = celsius.HOOK_SPANS
LAYER22_CONTEXT = celsius.CONTEXT


def verify(raw):
    """Every site must hold layer 22's jump (into layer 22's page, with its padding) and the surrounding bytes it relied on."""
    for address, (_, span, letter) in celsius.SITES.items():
        at = offset(raw, address, span)
        if raw[at] != 0xe9 or set(raw[at + 5:at + span]) != {0x90}:
            raise ValueError(f'Exact layer 22 barter hook required at {address:#x}')
        target = hotfix.jump_target(raw, address)
        page = target & ~0xfff
        at_page = offset(raw, page, hotfix.PAGE)
        machine, labels = celsius.build(page)
        if raw[at_page:at_page + hotfix.PAGE] != machine or labels['site_' + letter] != target:
            raise ValueError(f'Exact layer 22 barter page required behind {address:#x}')     # also refuses a second application
    for address, expected in LAYER22_CONTEXT.items():
        if expected is not None:
            at = offset(raw, address, len(expected))
            if raw[at:at + len(expected)] != expected:
                raise ValueError(f'Exact live shared-barter context bytes required at {address:#x}')


def source():
    def npc(register, no):
        # A non-player controller: not scenery (0), not the Host (1), not the Guest (38).
        return f''' cmp dword ptr [{register}+{OWNER:#x}],2
 jb {no}
 cmp dword ptr [{register}+{OWNER:#x}],{GUEST}
 je {no}
'''
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global site_a,site_b,site_c,site_d,site_e
# A: Host click / request gate.  ESI = the NPC actor.  EAX/ECX/EDX are dead (reloaded after the accept target) inside the pushfd/pushad frame.
site_a:
 cmp dword ptr [esi+{OWNER:#x}],3
 je {celsius.A_NEXT:#x}
{npc('esi', hex(celsius.A_REJECT))} cmp dword ptr [esi+{HP:#x}],0
 jle {celsius.A_REJECT:#x}
 mov ecx,esi
 mov eax,[esi]
 call dword ptr [eax+{PREDICATE_SLOT:#x}]
 test al,al
 jz {celsius.A_REJECT:#x}
 jmp {celsius.A_ACCEPT:#x}
# B: merchant eligibility on receive (both clients).  ESI = the NPC actor; the original hp + predicate code follows.
site_b:
{npc('esi', hex(celsius.B_REJECT))} jmp {celsius.B_NEXT:#x}
# C: transaction state hash.  EAX = the actor.
site_c:
{npc('eax', hex(celsius.C_REJECT))} jmp {celsius.C_NEXT:#x}
# D: the clean path (unreachable today).  EAX = the actor.
site_d:
{npc('eax', hex(celsius.D_REJECT))} jmp {celsius.D_NEXT:#x}
# E: native-close guard.  EAX = local phase, EBX = toggle flag, EDX = Game: all preserved.
site_e:
 cmp dword ptr [{NPC_ID:#x}],0x600014
 je {celsius.E_NEXT:#x}
 push eax
 push ebp
 mov ebp,[{WORLD:#x}]
 mov eax,[{NPC_ID:#x}]
 call {RESOLVE_NPC:#x}
 test eax,eax
 jz e_no
{npc('eax', 'e_no')} pop ebp
 pop eax
 jmp {celsius.E_NEXT:#x}
e_no:
 pop ebp
 pop eax
 jmp {celsius.E_REJECT:#x}
'''


def build(address):
    machine, labels = emitter.assemble(source(), address, 'site_a')
    if len(machine) > hotfix.PAGE:
        raise ValueError('Bounded barter page exceeded')
    return machine + bytes(hotfix.PAGE - len(machine)), labels


def plan(raw):
    verify(raw)
    machine, labels = build(hotfix.next_page_address(raw))
    patches = []
    for address, (_, span, letter) in celsius.SITES.items():
        patches.append((address, b'\xe9' + hotfix.rel32(address, labels['site_' + letter]) + b'\x90' * (span - 5)))
    return machine, patches


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)
