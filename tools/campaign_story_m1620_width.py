"""M16-M20 preparation layer: the controller-table width follows missions 21-26 as well, and the emitted range validators accept the
wide Scott City table.

The accepted ``campaign_story_width`` page answers ``width = WIDTHS[story word]`` for the story words 0..15 and 39 for any larger one,
so the new story numbers (21-26) would take 39 and every emitted 39-record gate would refuse Buena Vista (40 original controllers: the
Guest at index 38 pushes the displaced controller to the end, 41 records), Cheyenne Mountain (41) and Scott City (75 original: 76).
This layer

* re-points the entry of the accepted ``width`` function (its first six bytes, ``pushfd`` + ``mov eax,[story]``) to a function on
  this page that answers the same widths for the stories 0..15 (byte for byte the accepted table) and 41, 76, 41 for the stories 22,
  23, 24 (39 for every other value); flags and registers exactly as the accepted function leaves them;
* raises the upper bound of the ten emitted range validators ``cmp edx,39*349 / jb ... cmp edx,64*349 / ja`` (each: a table of 39 to
  64 records, two human controllers at 1 and 38) from 64 to 96 records, the only other place the 64-record limit is built into the image
  (the exact-size gates, whole-table reads and per-controller loops all follow ``width``; their per-controller counters have room for
  112 records).  A table of 39 records is accepted exactly as before.
"""
import struct

from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_hotfix_layer as hotfix
from tools import campaign_story_width as accepted
from tools.campaign_session_lifecycle import offset

WIDTHS = {**accepted.WIDTHS, 22: 41, 23: 76, 24: 41}
LAST = 26
BOUND = 64 * accepted.RECORD
LIMIT = 96 * accepted.RECORD
# the immediate of ``cmp edx, 64*349`` (81 fa imm32) in the ten range validators of the composed image
RANGE_SITES = (0x91e861, 0xa401af, 0xb426f2, 0xc426f2, 0x15551af, 0x15bb1e2, 0x15d81e2, 0x1602a18, 0x16a614a, 0x16ad19f)
# Literal constants (the launcher has no assembler); the accepted width function's page in the composed image and the ten immediates.
ENTRY_SITE = 0x1686000
HOOK_SPANS = ((ENTRY_SITE, 6),) + tuple((site, 4) for site in RANGE_SITES)


def head_source():
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global width
width:
 pushfd
 mov eax,[{accepted.STORY:#x}]
 cmp eax,15
 ja plain
 movzx eax,byte ptr [widths+eax]
 popfd
 ret
plain:
 mov eax,39
 popfd
 ret
widths: .byte {', '.join(str(accepted.WIDTHS.get(story, 39)) for story in range(16))}
'''


def source():
    table = ', '.join(str(WIDTHS.get(story, 39)) for story in range(LAST + 1))
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global width
# EAX = controller records of the admitted story (flags preserved); the accepted function's first six bytes jump here.
width:
 pushfd
 mov eax,[{accepted.STORY:#x}]
 cmp eax,{LAST}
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


def entry_page(raw):
    """The accepted width page and its ``width`` entry, from any re-pointed gate (the page starts with that function)."""
    site = accepted.SIZE_SITES[0]
    stub = hotfix.jump_target(raw, site)
    page = stub & ~(hotfix.PAGE - 1)
    machine, labels = emitter.assemble(head_source(), page, 'width')
    at = offset(raw, page, len(machine))
    if raw[at:at + len(machine)] != machine or labels['width'] != page:
        raise ValueError('Exact accepted width function required')
    return page


def verify(raw):
    page = entry_page(raw)
    for site in RANGE_SITES:
        at = offset(raw, site - 2, 6)
        if raw[at:at + 2] != b'\x81\xfa' or raw[at + 2:at + 6] != struct.pack('<I', BOUND):
            raise ValueError(f'Exact 64-record range validator required at {site:#x}')
    return page


def plan(raw):
    page = verify(raw)
    machine, labels = emitter.assemble(source(), hotfix.next_page_address(raw), 'width')
    if len(machine) > hotfix.PAGE:
        raise ValueError('Bounded width page exceeded')
    machine += bytes(hotfix.PAGE - len(machine))
    patches = [(page, b'\xe9' + hotfix.rel32(page, labels['width']) + b'\x90')]
    patches += [(site, struct.pack('<I', LIMIT)) for site in RANGE_SITES]
    return machine, patches


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)
