"""Alpha 4 layer 53: the first entry into a later Bunker from the world map (requirement 69, the part reached after an encounter).

Found natively on layers 1-52: after the original stage end the party reaches Bunker Beta, returns from an encounter, clicks
the marker and is refused.  A Bunker that has never been entered is still named by its ORIGINAL map
(``campaigns/missions/core/bunker0N.mis``), while the live co-op entry chain knows a Bunker only as a visited cache
(``user/$$current$$/bunker0N.sav``):

* click admission ``0x16335e8`` (encounter-return map): asks "is the clicked location the cached Bunker?";
* destination classifier ``0x16335ff``: a Bunker destination needs campaign mode 1 and the cached name.  It is asked twice:
  at the click (native trace: mode 1 with the original map name) and again, every tick, on the loaded World.

Each now also accepts an admitted Bunker after Alpha under its original map name.  Native traces show the unvisited original
Bunker map keeps campaign mode 1 at the click, through the load and on the loaded World, so the mode rules are unchanged (the
loaded-World mode gate needs no change).  The launcher's parked-capture reader needs the same names
(``campaign_entry_load_worker.bunker_capture_paths``).  Bunker Alpha is excluded: its first entry is the scripted one after the first mission and always leaves a cache.
Single player and competitive multiplayer never reach these pages.
"""
import struct

from tools import campaign_bunker_identity as identity
from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_hotfix_layer as hotfix
from tools.campaign_session_lifecycle import offset

CLICK_SITE, CLICK_OLD = 0x16335e8, bytes.fromhex('e832000000')            # call 0x163361f (cached-Bunker predicate)
CACHED = 0x163361f
CLASS_SITE, CLASS_OLD = 0x16335ff, bytes.fromhex('837814010f854efcffff')  # cmp [eax+0x14],1 ; jne no
CLASS_CACHED, CLASS_NO = 0x1633609, 0x1633257
PROBE = 0x15a286e                         # eax = address, edx = length -> eax != 0 when readable
# Literal constants (the launcher has no assembler); verified against the layer in the tests.
HOOK_SPANS = ((CLICK_SITE, len(CLICK_OLD)), (CLASS_SITE, len(CLASS_OLD)))
CONTEXT = (
    # click admission: ... mov esi,[eax] ; CLICK ; test eax,eax ; je ; mov ebx,1 ; jmp read_ack
    (0x16335e3, bytes.fromhex('8b45288b30e83200000085c00f84579ffdffbb01000000')),
    # classifier head, the cached comparison and its answer
    (CLASS_SITE, bytes.fromhex('837814010f854efcffff8b7010e80e00000085c00f843efcffffb802000000c3')),
)


def names():
    """Original map names of every admitted Bunker after Alpha."""
    return tuple(identity.MIS.format(digit) for digit in identity.ADMITTED if digit != '1')


def verify(raw):
    for address, expected in CONTEXT:
        at = offset(raw, address, len(expected))
        if raw[at:at + len(expected)] != expected:
            raise ValueError(f'Exact native Bunker entry chain required at {address:#x}')   # also refuses a second application


def source():
    wanted = names()
    if not wanted or len({len(name) for name in wanted}) != 1:
        raise ValueError('At least one admitted later Bunker required')
    length = len(wanted[0])
    compares = ''.join(f''' mov esi,ebx
 mov edi,offset name_{index}
 mov ecx,{length + 1}
 repe cmpsw
 je later_yes
''' for index in range(len(wanted)))
    data = ''.join(f'name_{index}: .byte ' + ','.join(map(str, identity.wide(name))) + '\n'
                   for index, name in enumerate(wanted))
    return f'''.intel_syntax noprefix
.section .text,"ax"
# esi = a native wide string -> eax = 1 when it is an admitted later Bunker's original map name, else 0.
# Every other register and the flags are preserved.
.global later_bunker
later_bunker:
 pushfd
 pushad
 cld
 mov ebx,esi
 lea eax,[esi-4]
 mov edx,{4 + 2 * (length + 1):#x}
 call {PROBE:#x}
 test eax,eax
 jz later_no
 cmp dword ptr [ebx-4],{length}
 jne later_no
{compares}later_no:
 mov dword ptr [esp+28],0
 jmp later_done
later_yes:
 mov dword ptr [esp+28],1
later_done:
 popad
 popfd
 ret

.global admit_click
admit_click:
 call later_bunker
 test eax,eax
 jz click_cached
 ret
click_cached:
 jmp {CACHED:#x}

.global classify
classify:
 cmp dword ptr [eax+0x14],1
 jne {CLASS_NO:#x}
 push eax
 mov esi,dword ptr [eax+0x10]
 call later_bunker
 test eax,eax
 pop eax
 jz {CLASS_CACHED:#x}
 mov eax,2
 ret
.balign 2
{data}'''


def build(address):
    machine, labels = emitter.assemble(source(), address, 'later_bunker')
    if len(machine) > hotfix.PAGE:
        raise ValueError('Bounded first Bunker entry page exceeded')
    return machine + bytes(hotfix.PAGE - len(machine)), labels


def plan(raw):
    verify(raw)
    machine, labels = build(hotfix.next_page_address(raw))
    patches = [(CLICK_SITE, b'\xe8' + hotfix.rel32(CLICK_SITE, labels['admit_click'])),
               (CLASS_SITE, b'\xe9' + hotfix.rel32(CLASS_SITE, labels['classify']) + b'\x90' * (len(CLASS_OLD) - 5))]
    return machine, patches


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)
