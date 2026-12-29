"""Alpha 04 hotfix 2: a provoked AI side turns on both co-op teams, as it turns on the whole squad in single player.

The engine lowers the relation between a human player's team and an AI player's team after an attack (``0x502200``: thiscall on the
World, arguments player A, player B, amount; reached only for a human/AI pair, from the four damage and offence sites).  In single
player the whole squad is one team, so provoking a neutral turns it against every soldier.  In the co-op maps that seat the Guest on
its own team (Bunkers, Missions 2-3, random encounters: Host team 1, Guest team 8 "Co-op BOS") the penalty lands on the attacking
player's team only.  Reproduced on the Wine pair (Rock Falls, Guest punches a neutral brahmin): the brahmin's team went to -1 toward
team 8 and stayed 0 toward team 1, on both games; the Guest saw them red and hostile, the Host neutral (human playtest 2: hostility
seen on the Guest only).

So when co-op is active (``0x948000`` = 1), players 1 and 38 are both human and on different teams, and exactly one side of the
penalty is player 1 or 38, the engine's own routine also runs once with the partner seat substituted, then runs for the original
arguments.  This happens inside the replicated simulation, so both games compute the same relations.

A penalty whose two sides both belong to the co-op teams is skipped, in every combination: in single player those units are one team,
where the routine does nothing.  Without this a Guest who hits a friendly AI on the Host's team (special encounter Z08, ``Riddock``) would turn team 1 against
team 8, the other player's squad included.  Shared-team maps (Missions 4-10), single player, AI-against-AI relations and scripted
``Set Alignment`` actions are unchanged.
"""
from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_hotfix_layer as hotfix
from tools.campaign_session_lifecycle import offset

SITE = 0x502200                                   # relation penalty: push ebx ; push esi ; mov esi,ecx ; push edi
OLD = bytes.fromhex('53568bf157')
RESUME = SITE + len(OLD)
COOP = 0x948000
HOST, GUEST = 1, 38
RECORD, TEAM, KIND, HUMAN = 0x15d, 0x39, 0x159, 2
CONTEXT = {
    RESUME: bytes.fromhex('8b8633070000'),                        # mov eax,[esi+0x733]  (the player records)
    0x502310: bytes.fromhex('575352' 'e8c8360000'),               # push edi ; push ebx ; push edx ; call setRelation
    0x502318: bytes.fromhex('5f5e5bc20c00'),                      # epilogue, three stack arguments
}


def verify(raw):
    for address, expected in ((SITE, OLD), *CONTEXT.items()):
        at = offset(raw, address, len(expected))
        if raw[at:at + len(expected)] != expected:
            raise ValueError(f'Exact live relation penalty bytes required at {address:#x}')


def source():
    host, guest = HOST * RECORD, GUEST * RECORD
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global penalty
penalty:
 cmp dword ptr [{COOP:#x}],1
 jne original
 mov eax,[ecx+0x733]
 test eax,eax
 jz original
 mov edx,[ecx+0x737]
 sub edx,eax
 cmp edx,{(GUEST + 1) * RECORD}
 jb original
 cmp dword ptr [eax+{host + KIND}],{HUMAN}
 jne original
 cmp dword ptr [eax+{guest + KIND}],{HUMAN}
 jne original
 mov dx,[eax+{host + TEAM}]
 cmp dx,[eax+{guest + TEAM}]
 je original
 push ebx
 push esi
 imul ebx,dword ptr [esp+0xc],{RECORD}
 imul esi,dword ptr [esp+0x10],{RECORD}
 mov bx,[eax+ebx+{TEAM}]
 mov si,[eax+esi+{TEAM}]
 cmp bx,dx
 je first_ours
 cmp bx,[eax+{guest + TEAM}]
 jne apart
first_ours:
 cmp si,dx
 je between
 cmp si,[eax+{guest + TEAM}]
 je between
apart:
 pop esi
 pop ebx
 mov eax,[esp+4]
 mov edx,[esp+8]
 cmp eax,{HOST}
 je first_is_coop
 cmp eax,{GUEST}
 je first_is_coop
 cmp edx,{HOST}
 je second_is_coop
 cmp edx,{GUEST}
 jne original
second_is_coop:
 neg edx
 add edx,{HOST + GUEST}
 jmp partner
first_is_coop:
 cmp edx,{HOST}
 je original
 cmp edx,{GUEST}
 je original
 neg eax
 add eax,{HOST + GUEST}
partner:
 push ecx
 push dword ptr [esp+0x10]
 push edx
 push eax
 call original
 pop ecx
 jmp original
between:
 pop esi
 pop ebx
 ret 12
original:
 push ebx
 push esi
 mov esi,ecx
 push edi
 jmp {RESUME:#x}
'''


def build(address):
    machine, labels = emitter.assemble(source(), address, 'penalty')
    if len(machine) > hotfix.PAGE:
        raise ValueError('Bounded faction penalty page exceeded')
    return machine + bytes(hotfix.PAGE - len(machine)), labels


def plan(raw):
    verify(raw)
    machine, labels = build(hotfix.next_page_address(raw))
    return machine, [(SITE, b'\xe9' + hotfix.rel32(SITE, labels['penalty']))]


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)


# Literal constant (the launcher has no assembler); verified against the layer in the tests.
HOOK_SPANS = ((SITE, len(OLD)),)
