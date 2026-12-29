"""Alpha 4 layer (Sol review, phase 1 finding 4): a failed co-op New leaves nothing armed.

``campaign_new_campaign_screen`` arms a request and jumps to the single-player New handler; the character selection
constructor consumes it.  If the handler returns without building a window (campaign file or allocation failure, its
early return), the request stayed armed and a later single-player selection would have been treated as co-op.  The
submenu now calls the earlier callback and clears the request when it returns.  Only the submenu's button table moves.
"""
import struct

from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_hotfix_layer as hotfix
from tools import campaign_new_campaign_screen as screen
from tools.campaign_session_lifecycle import offset

HOOK_SPANS = ((screen.TABLE_PATCH, 4),)
ROWS = 4


def verify(raw):
    table = struct.unpack_from('<I', raw, offset(raw, screen.TABLE_PATCH, 4))[0]
    rows = [struct.unpack_from('<II', raw, offset(raw, table, 8 * ROWS) + 8 * i) for i in range(ROWS)]
    labels = screen.build(table & ~(hotfix.PAGE - 1), screen.open_menu_address(raw))[1]
    if labels['button_table'] != table or rows[0][1] != labels['new_campaign'] or raw[offset(raw, screen.COUNT_PATCH, 1)] != ROWS:
        raise ValueError('Exact co-op submenu table required')
    return rows


def source(rows):
    (label, previous), rest = rows[0], rows[1:]
    others = ''.join(f' .long {name:#x},{handler:#x}\n' for name, handler in rest)
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global scoped,button_table
# The submenu callback (thiscall, one argument).
scoped:
 push dword ptr [esp+4]
 call {previous:#x}
 mov dword ptr [{screen.ARMED:#x}],0
 ret 4
.balign 4
button_table:
 .long {label:#x},scoped
{others}'''


def build(address, rows):
    machine, labels = emitter.assemble(source(rows), address, 'scoped')
    if len(machine) > hotfix.PAGE:
        raise ValueError('Bounded page exceeded')
    return machine + bytes(hotfix.PAGE - len(machine)), labels


def plan(raw):
    rows = verify(raw)
    machine, labels = build(hotfix.next_page_address(raw), rows)
    return machine, [(screen.TABLE_PATCH, struct.pack('<I', labels['button_table']))]


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)
