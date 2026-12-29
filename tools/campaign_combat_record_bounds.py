"""Alpha 4 layer: a soldier's remembered weapon handle from a larger World cannot crash a smaller one.

An Actor keeps its last combat record (entity handles) in its saved data, and the record travels with the soldier.  The
engine's sound routine resolves the record's weapon handle (``Actor+0x10bd``) without checking the index against the
World's entity registry.  Missions 1-5 Worlds have 2000 or 4000 slots, Bunker Beta and the encounter landscapes 1000: a
soldier who fought with a high slot number and then stood in a smaller World crashed both games (reproduced twice on
2026-11-30 at ``0x56609e`` after Mardin, when General Barnaky gave the stage-end speech; with the records cleared the
speech played).

An index outside the registry now takes the routine's own stale-handle path (``0x56608c``: the registry's first, null
entity, with the index and generation zeroed, which the second resolve of the same handle then reuses).  An index inside
the registry runs the unchanged comparison.

One site: ``0x56607c`` (``and ecx,0xffff``; ``EAX`` is the registry base).
"""
from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_hotfix_layer as hotfix
from tools.campaign_session_lifecycle import offset

SITE, OLD = 0x56607c, bytes.fromhex('81e1ffff0000')
WORLD, END = 0x8bc564, 0x747
COMPARE, STALE = 0x566082, 0x56608c
HOOK_SPANS = ((SITE, len(OLD)),)


def verify(raw):
    at = offset(raw, SITE, len(OLD))
    if raw[at:at + len(OLD)] != OLD:
        raise ValueError('Exact combat record resolve required')


def source():
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global bounded
# EDX is rewritten by the routine before its next use; it is preserved anyway.
bounded:
 and ecx,0xffff
 push edx
 mov edx,[{WORLD:#x}]
 mov edx,[edx+{END:#x}]
 sub edx,eax
 sar edx,3
 cmp ecx,edx
 pop edx
 jae outside
 jmp {COMPARE:#x}
outside:
 jmp {STALE:#x}
'''


def build(address):
    machine, labels = emitter.assemble(source(), address, 'bounded')
    if len(machine) > hotfix.PAGE:
        raise ValueError('Bounded page exceeded')
    return machine + bytes(hotfix.PAGE - len(machine)), labels


def plan(raw):
    verify(raw)
    machine, labels = build(hotfix.next_page_address(raw))
    return machine, [(SITE, b'\xe9' + hotfix.rel32(SITE, labels['bounded']) + b'\x90' * (len(OLD) - 5))]


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)
