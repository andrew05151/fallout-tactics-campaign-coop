"""M16-M20 preparation (stream C): the in-mission film hold follows the admitted story's real controller-table width.

``campaign_cinematic_playback`` (the shared, native, unskippable ``Play Bink Movie`` hold) runs only inside the scope its parent
``campaign_cinematic_containment`` proves.  One test of that scope is a literal: the World's player vector must be exactly
``39 * 349`` bytes (``cmp edx,39*349 ; jne no``), the width of a World with the Guest at controller 38 and nothing after it.  The
Cheyenne Mountain map (``mission24``, M19; the one in-mission film of the first chain, ``nuked_brahmin.bik`` in trigger [30]) has
40 original controllers, so its co-op World keeps 41 records (the original controller 38 moves to index 40 for the Guest:
``mission_story_controllers``): the scope refused it and the film would have played native and unheld on both games.

Change: that one compare asks the story width layer's own ``width`` function (``campaign_story_width``: ``width = WIDTHS[story word
0x1540f64]``, every story the accepted width answer; its entry is re-pointed, never copied, when a later layer widens the table) and
compares with ``width * 349``.  Nothing else of the scope changes: the Host stays at index 1 and the Guest at index 38 in every width.
The stub performs the same instruction, registers and flags as the original leave them (as the story width layer's own stubs do).
Single player, PvP and the stories of width 39 take the same branch as before.
"""
import struct

from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_hotfix_layer as hotfix
from tools import campaign_story_width as width
from tools.campaign_session_lifecycle import offset

RECORD = width.RECORD
SITE = 0x1651344                                   # cmp edx,39*349 in the containment page (``scope_body``), followed by ``jne no``
SITE_BYTES = b'\x81\xfa' + struct.pack('<I', 39 * RECORD) + b'\x0f\x85'
SITE_LENGTH = 6                                    # the compare itself; the branch after it is untouched
WIDTH_PROBE = 0xb401fc                             # a re-pointed site of the story width layer (``call cmp_reg``): its page holds ``width``
HOOK_SPANS = ((SITE, SITE_LENGTH),)


def width_entry(raw):
    """The story width layer's ``width`` function (its page's first label, or the jump a later layer left there), proved by content."""
    page = hotfix.jump_target(raw, WIDTH_PROBE) & ~(hotfix.PAGE - 1)
    at = offset(raw, page, 6)
    if raw[at:at + 6] != b'\x9c\xa1' + struct.pack('<I', width.STORY) and raw[at] != 0xe9:    # pushfd ; mov eax,[story word]  /  a later layer's jmp
        raise ValueError('Exact story width function required')
    return page


def verify(raw):
    at = offset(raw, SITE, len(SITE_BYTES))
    if raw[at:at + len(SITE_BYTES)] != SITE_BYTES:
        raise ValueError('Exact 39-record scope compare required')           # also refuses a second application
    return width_entry(raw)


def source(entry):
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global film_cmp
# ``cmp edx,width*349``: the original instruction's operand and flags; ECX is borrowed and given back, EAX is kept.
film_cmp:
 push ecx
 push eax
 call {entry:#x}
 imul eax,eax,{RECORD}
 mov ecx,eax
 pop eax
 cmp edx,ecx
 pop ecx
 ret
'''


def build(address, entry):
    machine, labels = emitter.assemble(source(entry), address, 'film_cmp')
    if len(machine) > hotfix.PAGE:
        raise ValueError('Bounded page exceeded')
    return machine + bytes(hotfix.PAGE - len(machine)), labels


def plan(raw):
    entry = verify(raw)
    machine, labels = build(hotfix.next_page_address(raw), entry)
    return machine, [(SITE, b'\xe8' + hotfix.rel32(SITE, labels['film_cmp']) + b'\x90')]


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)
