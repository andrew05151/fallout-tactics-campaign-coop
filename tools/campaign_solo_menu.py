"""Release V1: a Solo Play folder shows the original main menu, without the CO-OP CAMPAIGN entry.

Solo Play is the same ``BOS.exe`` as co-op, started without the co-op workers, so a co-op campaign started from its menu could never finish
its first transition.  The entry is added to the original menu by one call (``0x94701c``, ``campaign_coop_menu``).  That call is skipped when
the game folder holds the installer's Solo Play receipt (``coop-solo.json``, the file the launcher requires for Solo Play).  The accepted code
after the call already handles "no button": the original layout is kept.  Every other folder is unchanged.  No state.
"""
from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_hotfix_layer as hotfix
from tools.campaign_session_lifecycle import offset

RECEIPT = 'coop-solo.json'
SITE, ADD_BUTTON = 0x94701c, 0x947043
FILE_ATTRIBUTES, NOT_FOUND = 0x7fc0f0, 0xffffffff              # KERNEL32 GetFileAttributesA import slot
AFTER, AFTER_BYTES = 0x947021, bytes.fromhex('a11480940085c0740c')   # mov eax,[button] ; test eax,eax ; jz unchanged layout
HOOK_SPANS = ((SITE, 5),)


def verify(raw):
    at = offset(raw, SITE, 5)
    if raw[at:at + 5] != b'\xe8' + hotfix.rel32(SITE, ADD_BUTTON):
        raise ValueError(f'Exact co-op menu entry call required at {SITE:#x}')
    at = offset(raw, AFTER, len(AFTER_BYTES))
    if raw[at:at + len(AFTER_BYTES)] != AFTER_BYTES:
        raise ValueError(f'Exact co-op menu layout test required at {AFTER:#x}')


def source():
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global entry
entry:                                       # ESI, EDI: the menu and its Single Player button; the caller keeps every register
 push offset receipt
 call dword ptr ds:[{FILE_ATTRIBUTES:#x}]
 cmp eax,{NOT_FOUND:#x}
 je {ADD_BUTTON:#x}
 ret
receipt:
 .asciz "{RECEIPT}"
'''


def build(address):
    machine, labels = emitter.assemble(source(), address, 'entry')
    if len(machine) > hotfix.PAGE:
        raise ValueError('Bounded Solo Play menu page exceeded')
    return machine + bytes(hotfix.PAGE - len(machine)), labels


def plan(raw):
    verify(raw)
    machine, labels = build(hotfix.next_page_address(raw))
    return machine, [(SITE, b'\xe8' + hotfix.rel32(SITE, labels['entry']))]


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)
