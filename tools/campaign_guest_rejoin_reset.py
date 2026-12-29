"""Alpha 04 Hotfix 4: a Guest who dismisses a failed transition can simply join again.

When an automatic transition fails, the reconnect record stays in state 13.  Joining through the main menu runs the
session reset, which clears it.  But dismissing the "TRANSITION PROBLEM" card leaves the Guest on the join screen, and
its JOIN button does not run that reset.  The Guest could join and play, but with state 13 the new session was never
recorded, so at the next departure it dropped to the main menu (reproduced on the Wine pair; the card's text asks the
players to exit both games, which hides it).

Dismissing the card on a Guest whose transition failed (Enter, Space, a click, or the F12 key that hides a card that
has been up for 20 seconds) now runs the same session reset as the main-menu Join.  The reset keeps its own guards
(a menu with no game alive, nothing in flight); if one fails it changes nothing.  The Host and every other card are
untouched.  ``poc/alpha4/ALPHA4_HOTFIX4_REPORT.md``, finding E.
"""
from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_hotfix_layer as hotfix
from tools.campaign_session_lifecycle import offset

CARD_STATE = 0x1540040                            # campaign_loading_curtain: 2 = card shown, 3 = dismissed
RECONNECT = 0x1581dc0                             # campaign_entry_reconnect.DATA: +0 state, +4 role
MENU = 0xd0e008                                   # campaign_coop_flow.DATA+8: the co-op menu the reset expects in ECX
RESET = 0x160613d                                 # campaign_session_lifecycle "reset": ECX menu, EDX episode kind
FAILED, GUEST, JOIN = 13, 2, 3
SITE = 0x1632389                                  # the card's Enter / Space / click dismissal
OLD = bytes.fromhex('c7054000540103000000')       # mov dword ptr [CARD_STATE],3
AFTER = bytes.fromhex('ff0564005401619d')         # inc dword ptr [blocked inputs]; popad; popfd
F12_SITE = 0x163235a                              # F12 after 20 s: the same instruction, on a loading or a failed card
F12_AFTER = bytes.fromhex('eb2d')                 # jmp to the shared input swallow
RESET_ENTRY = bytes.fromhex('89159ce0d000c70598e0d00001000000')      # mov [E+28],edx; mov dword ptr [E+24],1


def verify(raw):
    for site, after in ((SITE, AFTER), (F12_SITE, F12_AFTER)):
        at = offset(raw, site, len(OLD) + len(after))
        if raw[at:at + len(OLD) + len(after)] != OLD + after:
            raise ValueError('Exact loading card dismissal required')
    at = offset(raw, RESET, len(RESET_ENTRY))
    if raw[at:at + len(RESET_ENTRY)] != RESET_ENTRY:
        raise ValueError('Exact session reset routine required')


def source():
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global dismissed
# Takes the place of "mov dword ptr [CARD_STATE],3"; every register, flag and the FPU state are preserved.
dismissed:
 mov dword ptr [{CARD_STATE:#x}],3
 pushfd
 cmp dword ptr [{RECONNECT:#x}],{FAILED}
 jne done
 cmp dword ptr [{RECONNECT + 4:#x}],{GUEST}
 jne done
 pushad
 mov ebp,esp
 sub esp,544
 and esp,-16
 fxsave [esp]
 fninit
 fldcw [esp]
 cld
 mov ecx,dword ptr [{MENU:#x}]
 mov edx,{JOIN}
 call {RESET:#x}
 fxrstor [esp]
 mov esp,ebp
 popad
done:
 popfd
 ret
'''


def build(address):
    machine, labels = emitter.assemble(source(), address, 'dismissed')
    if len(machine) > hotfix.PAGE:
        raise ValueError('Bounded rejoin page exceeded')
    return machine + bytes(hotfix.PAGE - len(machine)), labels


def plan(raw):
    verify(raw)
    address = hotfix.next_page_address(raw)
    machine, labels = build(address)
    patches = []
    for site in (SITE, F12_SITE):
        call = b'\xe8' + hotfix.rel32(site, labels['dismissed'])
        patches.append((site, call + b'\x90' * (len(OLD) - len(call))))
    return machine, patches


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)


# Literal constants (the launcher has no assembler); verified against the layer in the tests.
HOOK_SPANS = ((SITE, len(OLD)), (F12_SITE, len(OLD)))
