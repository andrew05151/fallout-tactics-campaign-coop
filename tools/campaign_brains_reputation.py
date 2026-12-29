"""Release V1: destroying the brains in the last mission costs no reputation (patch item P-01, owner approved).

Mission 26 (The Calculator) needs all its brains destroyed (triggers #21 and #27), but they are neutral to the Brotherhood, so the
stock kill penalty (``0x54cf8a``, the victim team's attitude towards the killer's team) charges each of them: -100 when it was the
target, else -10.  Triggers #35/#36 then show the good film only with reputation above zero, so doing what the mission demands could
push the campaign to the bad film.  A kill of a unit of team 3 named "Brains" now takes the no-penalty exit.  Only mission 26 of all
103 original maps has a team of that name, so the name is also how single player (Solo Play) knows the mission, where no story
number is published; co-op and single player, competitive multiplayer keeps the stock rule.  The team table is World data, so both
games compute the same; no save or map change (valid for saved games at once).  One site, one page; the team's attitude and the
brains' behaviour are not touched.
"""
from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_hotfix_layer as hotfix
from tools.campaign_session_lifecycle import offset

COOP, MULTIPLAYER = 0x948000, 0x7c9
BRAINS_TEAM, BRAINS = 3, 'Brains'
TEAMS, TEAM_SIZE = 0x46d, 18                   # World+0x46d: the nine Team records, the name (a wide CString) first
SITE, OLD = 0x54cf8a, bytes.fromhex('8a842a20050000')      # mov al,[edx+ebp+0x520] (the victim team's attitude)
RESUME, NO_PENALTY = 0x54cf91, 0x54d075
HOOK_SPANS = ((SITE, len(OLD)),)
CONTEXT_BYTES = {
    0x54cf7c: bytes.fromhex('668b4339'),                     # mov ax,[ebx+0x39] (the victim controller's team)
    RESUME: bytes.fromhex('84c00f8cdc000000'),               # test al,al ; jl 0x54d075
    NO_PENALTY: bytes.fromhex('33ed'),                       # xor ebp,ebp (no reputation)
    0x4fedd4: bytes.fromhex('8d84416d040000'),               # lea eax,[World+team*18+0x46d]: the name of a team
}


def verify(raw):
    for address, expected in ((SITE, OLD), *CONTEXT_BYTES.items()):
        at = offset(raw, address, len(expected))
        if raw[at:at + len(expected)] != expected:
            raise ValueError(f'Exact kill-penalty bytes required at {address:#x}')


def source():
    text = BRAINS.encode('utf-16-le')
    compare = ''.join(f' cmp dword ptr [eax+{at}],{int.from_bytes(text[at:at + 4], "little"):#x}\n jne stock\n'
                      for at in range(0, len(text), 4))
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global brains

# EBX = the victim's controller record, ECX = the World; EDX + EBP index the alliance table.  EAX is free here.
brains:
 cmp word ptr [ebx+0x39],{BRAINS_TEAM}
 jne stock
 cmp dword ptr [{COOP:#x}],1
 je named
 cmp byte ptr [ecx+{MULTIPLAYER:#x}],0
 jne stock
named:
 mov eax,dword ptr [ecx+{TEAMS + BRAINS_TEAM * TEAM_SIZE:#x}]
 cmp dword ptr [eax-4],{len(BRAINS)}
 jne stock
{compare} jmp {NO_PENALTY:#x}
stock:
 mov al,byte ptr [edx+ebp+0x520]
 jmp {RESUME:#x}
'''


def build(address):
    machine, labels = emitter.assemble(source(), address, 'brains')
    if len(machine) > hotfix.PAGE:
        raise ValueError('Bounded brains page exceeded')
    return machine + bytes(hotfix.PAGE - len(machine)), labels


def plan(raw):
    verify(raw)
    machine, labels = build(hotfix.next_page_address(raw))
    return machine, [(SITE, (b'\xe9' + hotfix.rel32(SITE, labels['brains'])).ljust(len(OLD), b'\x90'))]


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)
