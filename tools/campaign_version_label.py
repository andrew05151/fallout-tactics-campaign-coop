"""The main menu line reads "Fallout Tactics: Co-op 1.4 (Dec 28 2026)" (owner decision of 2026-12-25), the build date last.

The stock line at the bottom of the main menu is composed at ``0x6bf017``: the locale text ``title`` + ".  " + the version string (pointer
``0x8aed98``, "v1.27") + ", " + the build date (pointer ``0x8aed9c``), and handed to the label constructor at ``0x6bf0db``.  That one call
goes through a page that hands the constructor our whole line instead; the composed stock line is released by the stock code as before.
The Host, Guest and Solo Play games run the same image, so all show the same line.

Nothing else changes: the title, version and date texts stay where they are.  The multiplayer version check does not read "v1.27" anyway: it
sends and compares the number at ``0x8aed94`` (3; join packet ``0xc8``, built at ``0x63e360``, compared at ``0x6323ee``).

The line is a new game string per call, released after the label took its own reference.  The label's rectangle is ``x`` 10 to 790 (780
pixels); the small menu font takes about 6 pixels a character, so the line is about 300 pixels and also fits a 640 pixel wide screen.
"""
from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_hotfix_layer as hotfix
from tools.campaign_session_lifecycle import offset

DATE = 'Dec 28 2026'                                         # the release build date; set at the freeze (the image is pinned)
TEXT = f'Fallout Tactics: Co-op 1.4 ({DATE})'
SITE, LABEL_CTOR = 0x6bf0db, 0x6c7e10                        # main menu: call label(parent, rect*, String*, 0), ret 16
NEW_STRING, FREE_STRING, LOCALE = 0x6c8bf0, 0x6c4e50, 0x82ea44
HOOK_SPANS = ((SITE, 5),)
# stock instructions the thunk relies on
CONTEXT_BYTES = {
    0x6bf04d: bytes.fromhex('68ace48b00'),                   # push the composed line's version part: this is the menu's line
    0x6bf0b0: bytes.fromhex('6a00'),                         # the label's fourth argument, 0
    0x6bf0bb: bytes.fromhex('52558bce'),                     # push rect* ; push parent ; mov ecx, label
    0x6c7eb0: bytes.fromhex('c21000'),                       # the label constructor pops four arguments
    0x6c8c33: bytes.fromhex('c20800'),                       # the string constructor pops two
}


def verify(raw):
    at = offset(raw, SITE, 5)
    if raw[at:at + 5] != b'\xe8' + hotfix.rel32(SITE, LABEL_CTOR):
        raise ValueError(f'Exact stock menu label call required at {SITE:#x}')       # also refuses a second application
    for address, expected in CONTEXT_BYTES.items():
        at = offset(raw, address, len(expected))
        if raw[at:at + len(expected)] != expected:
            raise ValueError(f'Exact stock main menu context required at {address:#x}')


def source():
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global label
# In place of the call: ECX = the label, [ESP] return, +4 parent, +8 rect*, +12 the stock line's String*, +16 0; ret 16.
label:
 push ecx
 push 0                                  # our String
 mov eax,esp
 push dword ptr [{LOCALE:#x}]
 push offset text
 mov ecx,eax
 call {NEW_STRING:#x}
 mov edx,esp
 push dword ptr [esp+24]                 # 0
 push edx                                # our String*
 push dword ptr [esp+24]                 # rect*
 push dword ptr [esp+24]                 # parent
 mov ecx,[esp+20]                        # the label
 call {LABEL_CTOR:#x}
 mov edx,[esp]                           # release our reference; the label holds its own
 sub edx,12
 dec dword ptr [edx]
 jnz released
 push eax
 push edx
 call {FREE_STRING:#x}
 add esp,4
 pop eax
released:
 add esp,8
 ret 16
text:
 .asciz "{TEXT}"
'''


def build(address):
    machine, labels = emitter.assemble(source(), address, 'label')
    if len(machine) > hotfix.PAGE:
        raise ValueError('Bounded version label page exceeded')
    return machine + bytes(hotfix.PAGE - len(machine)), labels


def _append(raw):
    verify(raw)
    machine, labels = build(hotfix.next_page_address(raw))
    return hotfix.append_page(raw, machine, [(SITE, b'\xe8' + hotfix.rel32(SITE, labels['label']))])
