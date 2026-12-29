"""Alpha 04 Track A Milestone 4 layer: removing the Guest status banner (or the loading curtain) repaints the screen.

Defect (``poc/alpha4/ALPHA4_TRACKA_M4_DISPLAY_INVESTIGATION.md`` section 2, reproduced on the Wine pair): since
``campaign_curtain_backbuffer`` the banner text is drawn into the game's back buffer.  Its removal only presents that buffer
once more, and the GUI repaints only invalidated regions into it, so " Saving or Host menu - waiting " stayed on screen after
the Host had finished saving and the Guest's simulation was running again.  The curtain's drop and paint-failure exits have the
same shape.

Correction: the repaint follows the pixels.

* the two "shown" exits record that banner or curtain pixels are on the back buffer, when a paint succeeded on that frame.
* the exits that take them away (banner off, curtain drop or banner draw failure, curtain paint failure) go through a stub
  that, if pixels are recorded, consumes the record, invalidates the whole GUI root window, and takes the same full present.
  The region is queued in the GUI manager and repainted on its next frame.

A banner whose drawing keeps failing therefore repaints once, not on every present.  A curtain paint failure disables the
curtain for good, so it repaints unconditionally (the failed attempt may itself have left pixels).  When the banner or curtain
shows, and everything that blocks input or simulation, is unchanged.
"""
from tools import campaign_curtain_backbuffer as backbuffer
from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_hotfix_layer as hotfix
from tools import campaign_loading_curtain as curtain
from tools.campaign_session_lifecycle import offset

REPAINTS = curtain.DATA + 0xfc0         # diagnostic: zero-fill words of the curtain data page that no earlier layer uses
PAINTED = curtain.DATA + 0xfec          # banner or curtain pixels are on the back buffer and not yet repainted over
BANNER_OFF_EXIT = 0x163215d             # banner_off:    popad ; popfd ; jmp FRAME_FULL
DROP_EXIT = 0x163216e                   # inactive_drop: popad ; popfd ; jmp FRAME_FULL
FAILED_EXIT = 0x16320af                 # paint_failed:  popad ; popfd ; jmp FRAME_FULL
EXITS = (BANNER_OFF_EXIT, DROP_EXIT, FAILED_EXIT)
SHOWN_EXITS = (backbuffer.CURTAIN_SKIP, backbuffer.BANNER_SKIP)     # popad ; popfd ; jmp backbuffer present
FRAME_FULL = curtain.FRAME_FULL
ROOT = 0x8bddb8                         # GUI root window; vtable slot +0x0c invalidates its whole rectangle
INVALIDATE = 0x0c
HOOK_SPANS = tuple((site, 5) for site in EXITS + SHOWN_EXITS)


def verify(raw):
    """Returns the address of the back-buffer layer's present stub, which both "shown" exits jump to."""
    for site in EXITS + SHOWN_EXITS:
        at = offset(raw, site - 2, 7)
        if raw[at:at + 3] != b'\x61\x9d\xe9':
            raise ValueError(f'Exact popad/popfd/jmp required at {site:#x}')
    for site in EXITS:
        if hotfix.jump_target(raw, site) != FRAME_FULL:
            raise ValueError(f'Exact jmp FRAME_FULL required at {site:#x}')
    present, other = (hotfix.jump_target(raw, site) for site in SHOWN_EXITS)
    if present != other or present in (FRAME_FULL, curtain.FRAME_SKIP):
        raise ValueError('Exact back-buffer present exits required')
    return present


def source(present):
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global shown,failed,repaint
# A banner or curtain frame is about to be presented.  PRESENT is set only by a paint that succeeded this frame.
shown:
 pushfd
 cmp dword ptr [{backbuffer.PRESENT:#x}],0
 je shown_go
 mov dword ptr [{PAINTED:#x}],1
shown_go:
 popfd
 jmp {present:#x}
failed:
 mov dword ptr [{PAINTED:#x}],1
repaint:
 pushfd
 pushad
 cmp dword ptr [{PAINTED:#x}],0
 je repaint_done
 mov dword ptr [{PAINTED:#x}],0
 mov ecx,[{ROOT:#x}]
 test ecx,ecx
 jz repaint_done
 inc dword ptr [{REPAINTS:#x}]
 mov ebp,esp
 sub esp,544
 and esp,-16
 fxsave [esp]
 fninit
 fldcw [esp]
 cld
 mov eax,[ecx]
 call dword ptr [eax+{INVALIDATE:#x}]
 fxrstor [esp]
 mov esp,ebp
repaint_done:
 popad
 popfd
 jmp {FRAME_FULL:#x}
'''


def build(address, present):
    machine, labels = emitter.assemble(source(present), address, 'shown')
    if len(machine) > hotfix.PAGE:
        raise ValueError('Bounded page exceeded')
    return machine + bytes(hotfix.PAGE - len(machine)), labels


def plan(raw):
    present = verify(raw)
    machine, labels = build(hotfix.next_page_address(raw), present)
    targets = {BANNER_OFF_EXIT: 'repaint', DROP_EXIT: 'repaint', FAILED_EXIT: 'failed', **dict.fromkeys(SHOWN_EXITS, 'shown')}
    return machine, [(site, b'\xe9' + hotfix.rel32(site, labels[name])) for site, name in targets.items()]


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)
