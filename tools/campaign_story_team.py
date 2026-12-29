"""TEST BRANCH layer (story missions).  The Guest-team half of step 3 of
``../ALPHA4_OPUS_STORY_ARCHITECTURE_REPORT.md``: every emitted "the Guest is on team 8" instruction reads a data word
instead, so a mission whose Guest shares the Host's team 1 (preparation branch policy) can be selected at admission.

The preparation branch rewrote these immediates image-wide (``tools/campaign_story_scenery_gate.TEAM1_SITES``), which also
changes Mission 3, encounters and Bunkers.  Here the team is ``8 - DELTA``: ``DELTA`` is a zero-filled word, so nothing
changes until a lobby classifier (step 2, not built) writes 7 for a shared-team mission and 0 for every other lobby, on
both games, **at every classification** (the word is never reset elsewhere).

Sites on the Beta 5 composition: 18 compares of a saved team record ``[reg+0x39]``, 23 compares of the native Client's
team ``[reg+0x138]``, the lobby's store of the Guest team and its header compare.  Each compare keeps exactly the flags
of the original instruction (same operands, the immediate replaced by a register).
"""
import struct

from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_hotfix_layer as hotfix
from tools.campaign_session_lifecycle import offset

DELTA = 0x1540f60                       # zero-fill word of the curtain's data page, unused by the composed image
SHARED_DELTA = 7                        # 8 - 7 = team 1
REG = ('eax', 'ecx', 'edx', 'ebx', 'esp', 'ebp', 'esi', 'edi')
RECORD_SITES = (0xa3048f, 0xa4027f, 0xb3048f, 0xb427c2, 0xc3048f, 0xc427c2, 0xd1a690, 0x155527f, 0x155d68a, 0x15b56c8,
                0x15b5cf5, 0x15bb2b2, 0x15d16ee, 0x15d1d1b, 0x15d223b, 0x15d82b2, 0x1602ae8, 0x165227a)
CLIENT_SITES = (0xd1c0b8, 0x15601f8, 0x15805dc, 0x15a017f, 0x15a0716, 0x15b01a3, 0x15c231f, 0x15c7eca, 0x15cb201,
                0x15cb7cf, 0x15cfeea, 0x15d6f05, 0x15dd201, 0x15dd7cf, 0x15e031f, 0x15ecf11, 0x16026bc, 0x1604f61,
                0x16170b1, 0x161a1ec, 0x161a7c4, 0x161e366, 0x162c2e9)
STORE_SITE, STORE_OLD = 0xd091a7, bytes.fromhex('c70514a0d00008000000')            # mov dword [0xd0a014],8
HEADER_SITE, HEADER_OLD = 0xd09259, bytes.fromhex('833c8f08' '0f8516020000')       # cmp dword [edi+ecx*4],8 ; jne
HEADER_BAD, HEADER_NEXT = 0xd09479, 0xd09263
HOOK_SPANS = (tuple((a, 5) for a in RECORD_SITES) + tuple((a, 8) for a in CLIENT_SITES)
              + ((STORE_SITE, len(STORE_OLD)), (HEADER_SITE, len(HEADER_OLD))))


def operand(raw, site, size):
    """(base register, displacement) of one verified compare ``cmp word [reg+disp], 8``."""
    at = offset(raw, site, size)
    code = raw[at:at + size]
    modrm = code[2]
    base = REG[modrm & 7]
    if code[:2] != b'\x66\x83' or modrm >> 3 & 7 != 7 or base == 'esp' or code[-1] != 8:
        raise ValueError(f'Exact Guest team compare required at {site:#x}')                  # refuses a second application
    if size == 5 and modrm >> 6 == 1 and code[3] == 0x39:
        return base, 0x39
    if size == 8 and modrm >> 6 == 2 and code[3:7] == struct.pack('<I', 0x138):
        return base, 0x138
    raise ValueError(f'Exact Guest team operand required at {site:#x}')


def verify(raw):
    operands = {site: operand(raw, site, 5) for site in RECORD_SITES}
    operands.update({site: operand(raw, site, 8) for site in CLIENT_SITES})
    for site, expected in ((STORE_SITE, STORE_OLD), (HEADER_SITE, HEADER_OLD)):
        at = offset(raw, site, len(expected))
        if raw[at:at + len(expected)] != expected:
            raise ValueError(f'Exact lobby Guest team instruction required at {site:#x}')
    if struct.pack('<I', DELTA) in raw:
        raise ValueError('The Guest team word must be unused by the image')
    return operands


def label(base, disp):
    return f'cmp_{base}_{disp:x}'


def source(operands):
    stubs = ''
    for base, disp in sorted(set(operands.values())):
        scratch = 'ecx' if base == 'eax' else 'eax'
        short = {'eax': 'ax', 'ecx': 'cx'}[scratch]
        stubs += f'''.global {label(base, disp)}
{label(base, disp)}:
 push {scratch}
 mov {short},8
 sub {short},word ptr [{DELTA:#x}]
 cmp word ptr [{base}+{disp:#x}],{short}
 pop {scratch}
 ret
'''
    return f'''.intel_syntax noprefix
.section .text,"ax"
{stubs}
# The lobby's `mov [Guest team],8`: flags and registers preserved.
.global store_team
store_team:
 pushfd
 push eax
 mov eax,8
 sub eax,dword ptr [{DELTA:#x}]
 mov dword ptr [0xd0a014],eax
 pop eax
 popfd
 ret
# The lobby header compare and its branch.
.global header_team
header_team:
 push eax
 mov eax,8
 sub eax,dword ptr [{DELTA:#x}]
 cmp dword ptr [edi+ecx*4],eax
 pop eax
 jne {HEADER_BAD:#x}
 jmp {HEADER_NEXT:#x}
'''


def build(address, operands):
    machine, labels = emitter.assemble(source(operands), address, 'store_team')
    if len(machine) > hotfix.PAGE:
        raise ValueError('Bounded Guest team page exceeded')
    return machine + bytes(hotfix.PAGE - len(machine)), labels


def plan(raw):
    operands = verify(raw)
    machine, labels = build(hotfix.next_page_address(raw), operands)
    patches = []
    for sites, size in ((RECORD_SITES, 5), (CLIENT_SITES, 8)):
        patches += [(site, b'\xe8' + hotfix.rel32(site, labels[label(*operands[site])]) + b'\x90' * (size - 5))
                    for site in sites]
    patches.append((STORE_SITE, b'\xe8' + hotfix.rel32(STORE_SITE, labels['store_team']) + b'\x90' * 5))
    patches.append((HEADER_SITE, b'\xe9' + hotfix.rel32(HEADER_SITE, labels['header_team']) + b'\x90' * 5))
    return machine, patches


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)
