"""TEST BRANCH layer (story missions).  The team-independent tolerances of step 3 as one tail layer: the narrowed
Scenery exemption plus the preparation branch's human-owned Vehicle support (validator, admission read, runtime party
roster node, unit-list order, assignment cache).  None of them acts without the units it names:
Missions 1-3, the encounters and the Bunkers hold no Vehicles and no ownerless units.

The code is the preparation's own generator text (``tools/campaign_story_scenery_gate``), assembled into the new page
instead of the validator page's zero tail.  Its team-dependent rewrites (record, client, register, XP, relation and
terminal "team 8" instructions) are deliberately **not** here: they follow the Guest-team word
(``campaign_story_team``).

The preparation's one-team rule is team-dependent and lives in ``campaign_story_team_rules``.  The unit-list order hook
additionally requires the skipped node to be a Vehicle owned by that controller (Sol, story layers); the preparation
skipped any node the native class predicate refused.
"""
from contextlib import contextmanager
import re
import struct

from tools import campaign_story_scenery as scenery
from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_hotfix_layer as hotfix
from tools import campaign_story_scenery_gate as prep
from tools.campaign_session_lifecycle import offset

# Page layout: each code block keeps its distance from the preparation's first block.
# TEAM_RULE_CODE is moved too: the preparation bounds the vehicle block by it (its one-team rule is not applied here).
RELOCATED = ('TRAMPOLINE', 'VEHICLE_CODE', 'TEAM_RULE_CODE', 'ROSTER_NODE_CODE', 'ORDER_CODE', 'CACHE_CODE',
             'ADMIT_READ_CODE')
ORIGIN = 0x15d3700
HOOK_SPANS = (
    (0x1554217, 8),                                                                  # runtime roster node
    (0x15d32f6, 5), (0x15d3314, 7), (0x15d33c5, 6), (0x15d34e3, 6), (0x15d3580, 6),  # validator
    (0x15d34cc, 5),                                                                  # admission object read
    (0x4e2364, 6), (0x1554128, 6), (0x1554134, 6),                                   # unit-list order (builder, cap, sum)
    (0xd0f47d, 6), (0xd0f593, 5), (0xd0f5ba, 12), (0xd0f6f6, 11),                    # assignment cache, three copies
    (0x15a247d, 6), (0x15a2593, 5), (0x15a25ba, 12), (0x15a26f6, 11),
    (0x15fa4e6, 6), (0x15fa5fc, 5), (0x15fa623, 12), (0x15fa76b, 11),
)


@contextmanager
def relocated(page):
    saved = {name: getattr(prep, name) for name in RELOCATED + ('TAIL_END',)}
    try:
        for name in RELOCATED:
            setattr(prep, name, page + saved[name] - ORIGIN)
        prep.TAIL_END = page + hotfix.PAGE
        yield
    finally:
        for name, value in saved.items():
            setattr(prep, name, value)


def _write(image, address, data):
    at = offset(image, address, len(data))
    return image[:at] + data + image[at + len(data):]


def _roster_node(image):
    """The node half of ``prep.apply_runtime_roster`` (its register-form team rewrite is team-dependent)."""
    machine, _ = prep.roster_node_code()
    code = offset(image, prep.ROSTER_NODE_CODE, len(machine))
    site = offset(image, prep.ROSTER_NODE_SITE, len(prep.ROSTER_NODE_DISPLACED))
    if image[code:code + len(machine)] != bytes(len(machine)) or image[site:site + 8] != prep.ROSTER_NODE_DISPLACED:
        raise ValueError('Exact runtime roster node site required')
    image = _write(image, prep.ROSTER_NODE_CODE, machine)
    jump = b'\xe9' + struct.pack('<i', prep.ROSTER_NODE_CODE - prep.ROSTER_NODE_SITE - 5) + b'\x90' * 3
    return _write(image, prep.ROSTER_NODE_SITE, jump)


def guard_source(accepted, end, preparation):
    """Runs before the preparation's unit-list order hook: a refused node is skipped only if it is this controller's own
    Vehicle ([esp+0x14] = the current node, [esp+0x24] = the controller record; the stock path made the node's object)."""
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global guard
guard:
 jnz {accepted:#x}
 mov ecx,[esp+0x14]
 mov eax,[0x8bc564]
 movzx edx,word ptr [ecx+0xa]
 shl edx,3
 add edx,[eax+0x743]
 add edx,8
 cmp edx,[eax+0x747]
 ja {end:#x}
 mov ax,[ecx+8]
 cmp [edx-2],ax
 jne {end:#x}
 mov edx,[edx-8]
 cmp dword ptr [edx],{prep.VEHICLE_VTABLE:#x}
 jne {end:#x}
 mov eax,[esp+0x24]
 mov eax,[eax+0x3b]
 cmp [edx+0x163],eax
 jne {end:#x}
 xor eax,eax
 jmp {preparation:#x}
'''


GUARD_OFFSET = 0x800                                              # past the preparation's blocks in the page
ACCEPTED, END = 0x4e236a, 0x4e2538


def _vehicle_only(image, page):
    site = offset(image, prep.BUILDER_SITE, 5)
    preparation = prep.BUILDER_SITE + 5 + struct.unpack_from('<i', image, site + 1)[0]
    machine, _ = emitter.assemble(guard_source(ACCEPTED, END, preparation), page + GUARD_OFFSET, 'guard')
    at = offset(image, page + GUARD_OFFSET, len(machine))
    if image[at:at + len(machine)] != bytes(len(machine)):
        raise ValueError('Unused tolerance page space required')
    image = _write(image, page + GUARD_OFFSET, machine)
    return _write(image, prep.BUILDER_SITE, b'\xe9' + hotfix.rel32(prep.BUILDER_SITE, page + GUARD_OFFSET))


def _append(raw):
    scenery.verify(raw)
    page = hotfix.next_page_address(raw)
    image = hotfix.append_page(raw, bytes(hotfix.PAGE), [])
    machine, entry = scenery.build(page)
    code = machine.rstrip(b'\0')
    if len(code) > prep.VEHICLE_CODE - ORIGIN:
        raise ValueError('Scenery block exceeds its slot')
    with relocated(page):
        image = prep.apply_owned_vehicles(image)
        image = _roster_node(image)
        image = prep.apply_vehicle_order(image)
        image = prep.apply_cache_vehicles(image)
    image = _write(image, page, code)
    image = _vehicle_only(image, page)
    return _write(image, scenery.SITE, b'\xe9' + hotfix.rel32(scenery.SITE, entry))


def hook_spans():
    return HOOK_SPANS
