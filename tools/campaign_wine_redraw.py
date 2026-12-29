"""Alpha 04 Track A Milestone 4 layer: under Wine, a tactical view whose camera moved is repainted whole.

Defect (``poc/alpha4/ALPHA4_TRACKA_M4_DISPLAY_INVESTIGATION.md`` section 5): the engine scrolls the world view incrementally and
Wine's DirectDraw path draws the shifted image wrongly, leaving diagonal streaks after scrolls and camera jumps.  The unmodified
game does the same under Wine, so this is not co-op code.  A whole repaint of the view is correct.

Correction: the tactical interface's edge-scroll site (already routed to ``campaign_edge_gate``) first compares the camera
``[World+0x4c]`` with its value on the previous tick and, if it moved, invalidates the world view exactly as
``campaign_alt_refresh`` does.  It then continues into the edge gate.

Wine only: ``ntdll!wine_get_version`` is looked up once.  On Windows the word stays 2 and nothing is invalidated, so Windows
rendering is as before.
"""
from tools import campaign_edge_gate as edge
from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_hotfix_layer as hotfix
from tools import campaign_loading_curtain as curtain
from tools.campaign_session_lifecycle import offset

HOST_KIND = curtain.DATA + 0xfd4        # 0 not looked up, 1 Wine, 2 not Wine
CAMERA = curtain.DATA + 0xfd8           # three dwords: the camera on the previous tick
REDRAWS = curtain.DATA + 0xfe4          # diagnostic: invalidations
TICKS = curtain.DATA + 0xfe8            # diagnostic: tactical ticks seen
SITE = 0x472fd9                         # tactical interface tick: ESI = interface, [ESI+0x102] = world view
WORLD = 0x8bc564
WORLD_VIEW_VTABLE = 0x804570
REDRAW = 0x6c7260                       # Window::invalidate, thiscall
GET_MODULE_HANDLE, GET_PROC_ADDRESS = edge.GET_MODULE_HANDLE, edge.GET_PROC_ADDRESS
HOOK_SPANS = ((SITE, 5),)


def verify(raw):
    """The site must be the edge gate's call; returns the gate's address."""
    at = offset(raw, SITE, 5)
    if raw[at] != 0xe8:
        raise ValueError('Exact edge gate call required')
    gate = hotfix.jump_target(raw, SITE)
    for other in edge.SITES:
        if other != SITE and hotfix.jump_target(raw, other) != gate:
            raise ValueError('Exact preceding edge gate required')
    return gate


def source(gate):
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global redraw_gate
# Reached by the call at {SITE:#x} with the edge gate's registers; every one of them is restored before the gate.
redraw_gate:
 pushfd
 pushad
 cld
 inc dword ptr [{TICKS:#x}]
 mov eax,[{HOST_KIND:#x}]
 test eax,eax
 jnz known
 push offset s_ntdll
 call dword ptr [{GET_MODULE_HANDLE:#x}]
 test eax,eax
 jz not_wine
 push offset s_wine_version
 push eax
 call dword ptr [{GET_PROC_ADDRESS:#x}]
 test eax,eax
 jz not_wine
 mov eax,1
 jmp store_kind
not_wine:
 mov eax,2
store_kind:
 mov [{HOST_KIND:#x}],eax
known:
 cmp eax,1
 jne done
 mov esi,[esp+4]                 # saved ESI = tactical interface
 mov eax,[{WORLD:#x}]
 test eax,eax
 jz done
 mov edx,[eax+0x4c]
 mov ebx,[eax+0x50]
 mov edi,[eax+0x54]
 cmp edx,[{CAMERA:#x}]
 jne moved
 cmp ebx,[{CAMERA + 4:#x}]
 jne moved
 cmp edi,[{CAMERA + 8:#x}]
 je done
moved:
 mov [{CAMERA:#x}],edx
 mov [{CAMERA + 4:#x}],ebx
 mov [{CAMERA + 8:#x}],edi
 mov ecx,[esi+0x102]
 test ecx,ecx
 jz done
 cmp dword ptr [ecx],{WORLD_VIEW_VTABLE:#x}
 jne done
 inc dword ptr [{REDRAWS:#x}]
 mov ebp,esp
 sub esp,544
 and esp,-16
 fxsave [esp]
 fninit
 fldcw [esp]
 call {REDRAW:#x}
 fxrstor [esp]
 mov esp,ebp
done:
 popad
 popfd
 jmp {gate:#x}
s_ntdll:
 .asciz "ntdll.dll"
s_wine_version:
 .asciz "wine_get_version"
'''


def build(address, gate):
    machine, labels = emitter.assemble(source(gate), address, 'redraw_gate')
    if len(machine) > hotfix.PAGE:
        raise ValueError('Bounded page exceeded')
    return machine + bytes(hotfix.PAGE - len(machine)), labels


def plan(raw):
    gate = verify(raw)
    machine, labels = build(hotfix.next_page_address(raw), gate)
    return machine, [(SITE, b'\xe8' + hotfix.rel32(SITE, labels['redraw_gate']))]


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)
