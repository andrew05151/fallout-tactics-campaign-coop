"""Alpha 4 layer (from the 2026-11-30 expansion investigation): the controller-table width follows the admitted story.

The co-op chain assumes the native Player vector holds exactly 39 records of 349 bytes.  Peoria and Quincy have 48 original
controllers and Mardin 54; with the Guest at index 38 and the displaced original controller moved to the end
(``tools/mission_story_controllers.py``) they need 49, 49 and 55 records.  The preparation overlay
(``campaign_story_scenery_gate.apply_controllers``) rewrites the immediates for ONE width, which changes every other mission.

Runtime rule: ``width = WIDTHS[story word]`` (``0x1540f64``, the word the story lobby and the Load reply already publish
and clear; Sol-reviewed lifetime).  Story 5 and 6 -> 49, story 7 -> 55, every other value (0 = Missions 1-3, Bunkers,
encounters, competitive play; 4 = Macomb; 9, 10) -> 39.  There is no second word to keep in step with the first.

Every site of the preparation lists is re-pointed at a stub that performs the SAME instruction with the immediate replaced
by the computed value (flags and registers exactly as the original instruction leaves them):

* 37 exact table-size gates ``cmp reg, 39*349``            -> ``cmp reg, width*349``
* 10 whole-table reads ``mov edx, 39*349`` (then readable) -> ``mov edx, width*349``
* 8 per-controller validator loops ``cmp ebx, 39 ; jb``    -> ``cmp ebx, width ; jb``
* 4 controller-index bounds ``cmp reg, 39 ; jae``          -> ``cmp reg, width ; jae``
* the natural-Recruits NPC bound is not touched here (Bunkers are always width 39).

Left at 39, as in the preparation: the range checks that already accept up to 64 records, the terminal pages' 39-entry
victory-flag copies and the first-mission pages.  ``poc/alpha4/expansion/WIDTH_SITES.md`` lists every occurrence with its reachability.
"""
import struct

from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_hotfix_layer as hotfix
from tools import campaign_story_scenery_gate as prep
from tools.campaign_session_lifecycle import offset

STORY = 0x1540f64
RECORD = 349
WIDTHS = {5: 49, 6: 49, 7: 55}                     # story number -> controller records; everything else 39
REG = ('eax', 'ecx', 'edx', 'ebx', 'esp', 'ebp', 'esi', 'edi')
SIZE_SITES = prep.CONTROLLER_SIZE_EXACT + prep.CONTROLLER_SIZE_READ
COUNT_SITES = prep.CONTROLLER_LOOPS + prep.CONTROLLER_BOUNDS
TABLE = struct.pack('<I', 39 * RECORD)


def decode(raw, site):
    """(kind, register, length, branch) of one verified site; ``branch`` = (condition byte, target, next) for a count site."""
    at = offset(raw, site, 12)
    code = raw[at:at + 12]
    if site in SIZE_SITES:
        if code[:1] == b'\x3d' and code[1:5] == TABLE:
            return 'cmp', 'eax', 5, None
        if code[:1] == b'\xba' and code[1:5] == TABLE:
            return 'mov', 'edx', 5, None
        if code[0] == 0x81 and code[1] >> 3 == 0x1f and code[2:6] == TABLE:        # 81 /7 id: cmp r32, imm32
            return 'cmp', REG[code[1] & 7], 6, None
        raise ValueError(f'Exact 39-record table-size instruction required at {site:#x}')
    if code[0] == 0x83 and code[1] >> 3 == 0x1f and code[2] == 39:                  # 83 /7 ib: cmp r32, 39
        reg = REG[code[1] & 7]
        if 0x70 <= code[3] <= 0x7f:                                                # jcc rel8
            rel = struct.unpack_from('<b', code, 4)[0]
            return 'count', reg, 5, (code[3] & 15, site + 5 + rel, site + 5)
        if code[3] == 0x0f and 0x80 <= code[4] <= 0x8f:                            # jcc rel32
            rel = struct.unpack_from('<i', code, 5)[0]
            return 'count', reg, 9, (code[4] & 15, site + 9 + rel, site + 9)
    raise ValueError(f'Exact 39-controller compare and branch required at {site:#x}')


def verify(raw):
    sites = {site: decode(raw, site) for site in SIZE_SITES + COUNT_SITES}
    if len(sites) != len(SIZE_SITES) + len(COUNT_SITES):
        raise ValueError('Duplicate width site')
    return sites


CONDITION = ('o', 'no', 'b', 'ae', 'e', 'ne', 'be', 'a', 's', 'ns', 'p', 'np', 'l', 'ge', 'le', 'g')


def source(sites):
    table = ', '.join(str(WIDTHS.get(story, 39)) for story in range(16))
    text = f'''.intel_syntax noprefix
.section .text,"ax"
.global width
# EAX = controller records of the admitted story (flags preserved).
width:
 pushfd
 mov eax,[{STORY:#x}]
 cmp eax,15
 ja plain
 movzx eax,byte ptr [widths+eax]
 popfd
 ret
plain:
 mov eax,39
 popfd
 ret
widths: .byte {table}
'''
    for (kind, reg) in sorted({(k, r) for k, r, _, _ in sites.values() if k in ('cmp', 'mov')}):
        scratch = 'edx' if reg == 'ecx' else 'ecx'             # never EAX (the width comes back in it) and never the operand
        if kind == 'cmp':
            text += f'''.global cmp_{reg}
cmp_{reg}:
 push {scratch}
 push eax
 call width
 imul eax,eax,{RECORD}
 mov {scratch},eax
 pop eax
 cmp {reg},{scratch}
 pop {scratch}
 ret
'''
        else:
            text += f'''.global mov_{reg}
mov_{reg}:
 push eax
 call width
 pushfd
 imul eax,eax,{RECORD}
 popfd
 mov {reg},eax
 pop eax
 ret
'''
    for site, (kind, reg, _, branch) in sorted(sites.items()):
        if kind != 'count':
            continue
        condition, target, following = branch
        scratch = 'edx' if reg == 'ecx' else 'ecx'             # never EAX (the width comes back in it) and never the operand
        text += f'''.global count_{site:x}
count_{site:x}:
 push {scratch}
 push eax
 call width
 mov {scratch},eax
 pop eax
 cmp {reg},{scratch}
 pop {scratch}
 j{CONDITION[condition]} {target:#x}
 jmp {following:#x}
'''
    return text


def build(address, sites):
    machine, labels = emitter.assemble(source(sites), address, 'width')
    if len(machine) > hotfix.PAGE:
        raise ValueError('Bounded page exceeded')
    return machine + bytes(hotfix.PAGE - len(machine)), labels


def plan(raw):
    sites = verify(raw)
    machine, labels = build(hotfix.next_page_address(raw), sites)
    patches = []
    for site, (kind, reg, length, _) in sorted(sites.items()):
        if kind == 'count':
            patches.append((site, b'\xe9' + hotfix.rel32(site, labels[f'count_{site:x}']) + b'\x90' * (length - 5)))
        else:
            patches.append((site, b'\xe8' + hotfix.rel32(site, labels[f'{kind}_{reg}']) + b'\x90' * (length - 5)))
    return machine, patches


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)


# Literal (the launcher has no assembler and no image at import); the test compares it with ``verify``.
HOOK_SPANS = (tuple((site, 5) for site in (0xb401fc, 0xb4020d, 0xc401fc, 0xc4020d, 0xd0719a, 0xd07251, 0xd07262, 0xd0f0c8, 0xd1a6de, 0x1554348, 0x155d6d8, 0x155e19a, 0x155e25e, 0x155e26f, 0x155e7fe, 0x15a20c8, 0x15b5716, 0x15b5d43, 0x15b719a, 0x15b7266, 0x15b7277, 0x15d173c, 0x15d1d69, 0x15d2289, 0x15d319a, 0x15d3266, 0x15d3277, 0x15ef36c, 0x15ef379, 0x15fa0cd, 0x160e100, 0x161d109)) + tuple((site, 6) for site in (0xd0f07a, 0x1550210, 0x15540b9, 0x1554367, 0x155f214, 0x15a207a, 0x15b921c, 0x15c220f, 0x15c81d3, 0x15d01fb, 0x15d7216, 0x15e020f, 0x15e30fc, 0x15e61f8, 0x15e8243, 0x15ed222, 0x15f2dea, 0x15f604e, 0x15fa07f, 0x15fc244, 0x160527f, 0x1610231, 0x161e256)) + tuple((site, 9) for site in (0xd075c4, 0x155e5c8, 0x15b75d0, 0x15d35d0)))
