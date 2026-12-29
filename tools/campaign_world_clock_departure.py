"""Alpha 4 layer 50: leaving a co-op World for the world map adds the time spent there to the campaign date.

Original behaviour (native stock trace, ``poc/alpha4/foundation/evidence/clock/stock-sp-trace.txt``).  ``0x636de0`` runs one
tactical session: it loads the World, seeds the World clock from the campaign when the party arrives from the map
(``0x636f09``), runs the whole session inside the call, and when the squad leaves copies the World's two time fields back into
the campaign (``0x636f9b``): the campaign date (``manager+0x48`` <- ``World+0x2fb``) and the natural-healing stamp
(``manager+0x50`` <- ``World+0x44d``).  The world map opens after that copy.

Co-op (native Dev3 trace, ``poc/alpha4/foundation/evidence/clock/coop-dev3-host-trace.txt``).  The world map opens inside the
session, so the copy does not run at the departure; it runs when the map is left, with the stale World.  Layer 49 stops that
late copy from rewinding the travelled date.  This layer adds the missing copy at the departure itself (measured loss without
it: 290 111 ms inside one encounter).

Rule: at the entry of the campaign export ``0x6a2410`` (reached only by the tactical-to-map transitions: ``0x47a66a``, the
scripted exit ``0x6812ff`` and layer 41's tail jump from the exit-grid block ``0x47a8de``), in the co-op engine mode only
(``[0x948000] == 1``): when the World time is later than the campaign time, copy both fields exactly as the stock exit does.
Single player and competitive multiplayer run the original bytes.

Requires layer 49 (``campaign_world_clock``) in the image: without it the late copy would rewind the date again.
"""
from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_hotfix_layer as hotfix
from tools.campaign_session_lifecycle import offset

SITE = 0x6a2410                          # push 0xffffffff ; push 0x7f033b   (first two instructions of the campaign export)
SITE_SIZE = 7
CONTINUE = SITE + SITE_SIZE              # mov eax,fs:0
HANDLER = 0x7f033b                       # the function's exception handler record (pushed by the displaced instruction)
COOP = 0x948000
WORLD, MANAGER = 0x8bc564, 0x8bdd2c
# Literal constants (the launcher has no assembler); verified against the layer in the tests.
HOOK_SPANS = ((SITE, SITE_SIZE),)
# push -1 ; push handler ; mov eax,fs:0 ; push eax ; mov fs:0,esp ; sub esp,0x1bc ; push ebx ; mov [esp+0x14],ecx ; mov ecx,[World]
CONTEXT = (SITE, bytes.fromhex('6aff683b037f0064a1000000005064892500000000' '81ecbc01000053894c24148b0d64c58b00'))
LAYER49_SITE, LAYER49_OLD = 0x636f9b, bytes.fromhex('8b0d64c58b00')


def verify(raw):
    address, expected = CONTEXT
    at = offset(raw, address, len(expected))
    if raw[at:at + len(expected)] != expected:
        raise ValueError('Exact native campaign export entry required')            # also refuses a second application
    at = offset(raw, LAYER49_SITE, len(LAYER49_OLD))
    if raw[at] != 0xe9 or raw[at:at + len(LAYER49_OLD)] == LAYER49_OLD:
        raise ValueError('The World clock exit rule (layer 49) must be composed first')


def source():
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global clock_departure
clock_departure:
 cmp dword ptr ds:[{COOP:#x}],1
 jne stock
 push eax
 push edx
 push ebx
 mov eax,dword ptr ds:[{WORLD:#x}]
 mov edx,dword ptr ds:[{MANAGER:#x}]
 test eax,eax
 jz done
 test edx,edx
 jz done
 mov ebx,dword ptr [eax+0x2ff]
 cmp ebx,dword ptr [edx+0x4c]
 ja copy
 jb done
 mov ebx,dword ptr [eax+0x2fb]
 cmp ebx,dword ptr [edx+0x48]
 jbe done
copy:
 mov ebx,dword ptr [eax+0x2fb]
 mov dword ptr [edx+0x48],ebx
 mov ebx,dword ptr [eax+0x2ff]
 mov dword ptr [edx+0x4c],ebx
 mov ebx,dword ptr [eax+0x44d]
 mov dword ptr [edx+0x50],ebx
 mov ebx,dword ptr [eax+0x451]
 mov dword ptr [edx+0x54],ebx
done:
 pop ebx
 pop edx
 pop eax
stock:
 push 0xffffffff
 push {HANDLER:#x}
 jmp {CONTINUE:#x}
'''


def build(address):
    machine, labels = emitter.assemble(source(), address, 'clock_departure')
    if len(machine) > hotfix.PAGE:
        raise ValueError('Bounded departure clock page exceeded')
    return machine + bytes(hotfix.PAGE - len(machine)), labels


def plan(raw):
    verify(raw)
    machine, labels = build(hotfix.next_page_address(raw))
    return machine, [(SITE, b'\xe9' + hotfix.rel32(SITE, labels['clock_departure']) + b'\x90' * (SITE_SIZE - 5))]


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)
