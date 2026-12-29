"""Alpha 4 layer: the minimap no longer reads a destroyed Player while a co-op automatic entry retires a World
(``poc/alpha4/ALPHA4_OPUS_RETIREMENT_CRASH_REPORT.md``).

Defect (native, 2026-11-30, 1 of 5 Bunker entries; the code is stock): ``WMapWindow::GetPlayer`` (``0x65af20``) caches the
local Player in ``[view+0xfe]`` and never checks it again.  The co-op entry helper builds the native main menu while the
single-player loop is still running; that constructor deletes the World with its player vector.  A tick of the game bar's
300 ms minimap timer before the loop returns passes the freed Player to ``0x4e0830``, which faults on its null list head.

Rule, only while the entry helper is engaged (``[0x1581c00] != 0``; single player and competitive play never set it): a
cached pointer that is not an element of the current World's player vector is dropped before the stock getter runs, so the
stock lookup resolves the current local Player or answers none.  A live cached element behaves exactly as before.  Each
drop is counted at ``0x1551d90`` (test observation only).

The page is the earlier reverted Player-cache guard with a narrower gate.
"""
from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_hotfix_layer as hotfix
from tools.campaign_session_lifecycle import offset

SITE = 0x65af20                          # mov eax,[ecx+0xfe]   (first instruction of the getter)
SITE_SIZE = 6
CONTINUE = SITE + SITE_SIZE              # push ebx
HELPER, WORLD, DROPS = 0x1581c00, 0x8bc564, 0x1551d90
BEGIN, END, STRIDE = 0x733, 0x737, 0x15d
HOOK_SPANS = ((SITE, SITE_SIZE),)
CONTEXT = (
    # getter head: load cache ; push ebx/ebp/esi ; test ; push edi ; jne return ; load World ...
    (SITE, bytes.fromhex('8b81fe00000053555685c0570f85fa0000008b3564c58b00')),
    # its two cache writes
    (0x65b015, bytes.fromhex('8981fe000000')),
    (0x65b022, bytes.fromhex('8981fe000000')),
)


def verify(raw):
    for address, expected in CONTEXT:
        at = offset(raw, address, len(expected))
        if raw[at:at + len(expected)] != expected:
            raise ValueError(f'Exact native map-view Player getter required at {address:#x}')     # also refuses a second application


def source():
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global player_cache
player_cache:
 cmp dword ptr ds:[{HELPER:#x}],0
 je stock
 mov eax,dword ptr [ecx+0xfe]
 test eax,eax
 jz stock
 push edx
 push esi
 mov edx,dword ptr ds:[{WORLD:#x}]
 test edx,edx
 jz drop
 mov esi,dword ptr [edx+{BEGIN:#x}]
 mov edx,dword ptr [edx+{END:#x}]
element:
 cmp esi,edx
 jae drop
 cmp esi,eax
 je keep
 add esi,{STRIDE:#x}
 jmp element
drop:
 mov dword ptr [ecx+0xfe],0
 inc dword ptr ds:[{DROPS:#x}]
keep:
 pop esi
 pop edx
stock:
 mov eax,dword ptr [ecx+0xfe]
 jmp {CONTINUE:#x}
'''


def build(address):
    machine, labels = emitter.assemble(source(), address, 'player_cache')
    if len(machine) > hotfix.PAGE:
        raise ValueError('Bounded Player cache page exceeded')
    return machine + bytes(hotfix.PAGE - len(machine)), labels


def plan(raw):
    verify(raw)
    machine, labels = build(hotfix.next_page_address(raw))
    return machine, [(SITE, b'\xe9' + hotfix.rel32(SITE, labels['player_cache']) + b'\x90' * (SITE_SIZE - 5))]


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)
