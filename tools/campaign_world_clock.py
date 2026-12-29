"""Alpha 4 layer 49: leaving a co-op World no longer rewinds the campaign date.

Defect (found natively 2026-11-28; the code involved predates Alpha 4): after a Bunker departure, the co-op world map runs
*inside* the Bunker's World session.  Travel advances the campaign clock (``[manager+0x48]``), the Bunker World keeps the time it
was loaded with (``World+0x2fb``).  When that session ends - the Host accepts an encounter - the native session exit
(``0x636f8c``) copies the World's two time fields back into the campaign, so all travel time disappeared (observed: 18 February
at the prompt, 1 January in the encounter and ever after).  The stock copy of the opposite direction (campaign to World,
``0x636f09``) is skipped while the engine's flag ``[0x8bd851]`` is set, as it is during the co-op session start.

Rule added, for the co-op engine mode only (``[0x948000] == 1``): when the campaign time is later than the World time, keep the
campaign's two time fields (take the stock "nothing to copy" exit).  In every other case, and in single-player and competitive
multiplayer, the original copy runs unchanged.  Time spent inside a World whose clock was already behind is not added.
"""
from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_hotfix_layer as hotfix
from tools.campaign_session_lifecycle import offset

SITE = 0x636f9b                          # mov ecx,[World]   (first instruction of the copy)
SITE_SIZE = 6
CONTINUE = SITE + SITE_SIZE              # mov eax,[manager]
SKIP = 0x636fde                          # the stock exit taken when the party list is empty
COOP = 0x948000
WORLD, MANAGER = 0x8bc564, 0x8bdd2c
# Literal constants (the launcher has no assembler); verified against the layer in the tests.
HOOK_SPANS = ((SITE, SITE_SIZE),)
# mov ecx,[manager] ; call 0x6a2270 ; test al,al ; jne SKIP ; <SITE> ; mov eax,[manager] ; add ecx,0x2fb ; ... ; mov [ecx+0x54],eax
CONTEXT = (0x636f8c, bytes.fromhex(
    '8b0d2cdd8b00e8d9b2060084c075438b0d64c58b00a12cdd8b0081c1fb0200008b118950488b152cdd8b008b4904894a4ca164c58b008b152c'
    'dd8b00054d0400008b08894a508b0d2cdd8b008b4004894154'))


def verify(raw):
    address, expected = CONTEXT
    at = offset(raw, address, len(expected))
    if raw[at:at + len(expected)] != expected:
        raise ValueError('Exact native World session exit copy required')     # also refuses a second application


def source():
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global world_clock
world_clock:
 cmp dword ptr ds:[{COOP:#x}],1
 jne stock
 mov ecx,dword ptr ds:[{WORLD:#x}]
 mov eax,dword ptr ds:[{MANAGER:#x}]
 mov edx,dword ptr [eax+0x4c]
 cmp edx,dword ptr [ecx+0x2ff]
 ja {SKIP:#x}
 jb stock
 mov edx,dword ptr [eax+0x48]
 cmp edx,dword ptr [ecx+0x2fb]
 ja {SKIP:#x}
stock:
 mov ecx,dword ptr ds:[{WORLD:#x}]
 jmp {CONTINUE:#x}
'''


def build(address):
    machine, labels = emitter.assemble(source(), address, 'world_clock')
    if len(machine) > hotfix.PAGE:
        raise ValueError('Bounded World clock page exceeded')
    return machine + bytes(hotfix.PAGE - len(machine)), labels


def plan(raw):
    verify(raw)
    machine, labels = build(hotfix.next_page_address(raw))
    return machine, [(SITE, b'\xe9' + hotfix.rel32(SITE, labels['world_clock']) + b'\x90' * (SITE_SIZE - 5))]


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)
