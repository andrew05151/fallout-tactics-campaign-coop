"""Alpha 04 Track A Milestone 4 layer: no edge scrolling while the mouse pointer is outside the game window.

Defect (``poc/alpha4/ALPHA4_TRACKA_M4_DISPLAY_INVESTIGATION.md`` section 3, reproduced in co-op and in the stock game): the
engine learns the mouse position only from window messages.  A pointer that leaves across an edge (to a second monitor) sends
no further message, so the last position stays on the edge and the view scrolls until the pointer comes back.

Each scrolling window's per-tick function asks the display whether edge scrolling applies (``mov edx,[ecx] ; call [edx+0x60]``,
true in fullscreen), and when it does, sets or clears four edge flags on the view it scrolls from its stored position
``[window+0xbb/0xbf]``; a false answer skips that whole block.  The four per-tick sites call this gate instead (the fifth site
is the world map's mouse-move handler, which only runs for movement inside):

* the original predicate first; false (windowed) is returned unchanged.
* otherwise ``GetCursorPos`` is compared with the display window's client rectangle.  When the cursor is outside, the gate
  clears the four edge flags with the window's own stock setters and answers false.  The keyboard scroll flags are separate,
  and the stored mouse position, which the same tick also uses for hit testing, is not touched.
* a pointer inside the window, resting on an edge or not, gets the stock test as before.
* any failed or unavailable Windows call leaves the stock behaviour.

Known limit: a virtual machine viewer that stops forwarding the pointer leaves the guest's own cursor on the edge, which cannot
be told apart from a player resting there.
"""
from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_hotfix_layer as hotfix
from tools import campaign_loading_curtain as curtain
from tools.campaign_session_lifecycle import offset

CURSOR_FN = curtain.DATA + 0xfc4        # zero-fill words of the curtain data page that no earlier layer uses; 0 unresolved, 1 unavailable
SUPPRESSED = curtain.DATA + 0xfc8       # diagnostic: ticks that suppressed the edge test
# tactical interface, second tactical class, second map-style window, world map (ESI = the scrolling window at each)
SITES = (0x472fd9, 0x413f2c, 0x6af66f, 0x6b6a8f)
SITE_BYTES = bytes.fromhex('8b11ff5260')          # mov edx,[ecx] ; call dword ptr [edx+0x60]
# thiscall(bool) setters of the left, up, right and down edge flags, one family per kind of view
TACTICAL_SETTERS = (0x659c70, 0x659c30, 0x659c90, 0x659c50)
MAP_SETTERS = (0x6bd060, 0x6bd020, 0x6bd080, 0x6bd040)
SETTER_HEAD = bytes.fromhex('8a4424048881')       # mov al,[esp+4] ; mov byte ptr [ecx+flag],al
# site: (offset in the window of the view it scrolls, that view's setters, address after the stock block)
VIEWS = {0x472fd9: (0x102, TACTICAL_SETTERS, 0x47305c), 0x413f2c: (0x183, TACTICAL_SETTERS, 0x413faf),
         0x6af66f: (0x163, MAP_SETTERS, 0x6af6f2), 0x6b6a8f: (0x1f1, MAP_SETTERS, 0x6b6b12)}
GET_MODULE_HANDLE, GET_PROC_ADDRESS = 0x7fc198, 0x7fc194
GET_CLIENT_RECT, CLIENT_TO_SCREEN = 0x7fc1d4, 0x7fc1d8
DISPLAY_HWND = 0x18
HOOK_SPANS = tuple((site, len(SITE_BYTES)) for site in SITES)


def verify(raw):
    for site in SITES:
        at = offset(raw, site, len(SITE_BYTES))
        if raw[at:at + len(SITE_BYTES)] != SITE_BYTES:
            raise ValueError(f'Exact edge predicate call required at {site:#x}')
    for setter in TACTICAL_SETTERS + MAP_SETTERS:
        at = offset(raw, setter, len(SETTER_HEAD))
        if raw[at:at + len(SETTER_HEAD)] != SETTER_HEAD:
            raise ValueError(f'Exact edge flag setter required at {setter:#x}')


def source():
    table = ''.join(f' .long {site + len(SITE_BYTES):#x},{view:#x},' + ','.join(f'{a:#x}' for a in setters) + '\n'
                    for site, (view, setters, _) in VIEWS.items())
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global edge_gate
# ECX = display, ESI = scrolling window; AL = whether the window's edge test runs.
edge_gate:
 push ecx
 mov edx,[ecx]
 call dword ptr [edx+0x60]
 pop ecx
 test al,al
 jnz gate_check
 ret
gate_check:
 pushad
 cld
 sub esp,32                      # [esp] cursor point, [esp+8] client rectangle, [esp+24] client origin
 mov eax,[{CURSOR_FN:#x}]
 test eax,eax
 jnz gate_resolved
 push offset s_user32
 call dword ptr [{GET_MODULE_HANDLE:#x}]
 test eax,eax
 jz gate_unavailable
 push offset s_getcursorpos
 push eax
 call dword ptr [{GET_PROC_ADDRESS:#x}]
 test eax,eax
 jnz gate_store
gate_unavailable:
 mov eax,1
gate_store:
 mov [{CURSOR_FN:#x}],eax
gate_resolved:
 cmp eax,1
 je gate_done
 push esp
 call eax                        # GetCursorPos(&point)
 test eax,eax
 jz gate_done
 mov ecx,[esp+32+24]             # saved ECX = display
 mov ebx,[ecx+{DISPLAY_HWND:#x}]
 test ebx,ebx
 jz gate_done
 lea eax,[esp+8]
 push eax
 push ebx
 call dword ptr [{GET_CLIENT_RECT:#x}]
 test eax,eax
 jz gate_done
 mov dword ptr [esp+24],0
 mov dword ptr [esp+28],0
 lea eax,[esp+24]
 push eax
 push ebx
 call dword ptr [{CLIENT_TO_SCREEN:#x}]
 test eax,eax
 jz gate_done
 mov eax,[esp]
 sub eax,[esp+24]                # cursor x inside the client area
 js gate_outside
 cmp eax,[esp+16]                # client right
 jge gate_outside
 mov eax,[esp+4]
 sub eax,[esp+28]
 js gate_outside
 cmp eax,[esp+20]                # client bottom
 jl gate_done
gate_outside:
 mov eax,[esp+64]                # the return address: which window is asking
 mov ebx,offset sites
 mov ecx,{len(VIEWS)}
gate_find:
 cmp eax,[ebx]
 je gate_found
 add ebx,24
 dec ecx
 jnz gate_find
 jmp gate_done
gate_found:
 mov esi,[esp+32+4]              # saved ESI = scrolling window
 add esi,[ebx+4]
 mov esi,[esi]                   # the view it scrolls
 test esi,esi
 jz gate_done
 inc dword ptr [{SUPPRESSED:#x}]
 mov edi,8
gate_clear:
 push 0
 mov ecx,esi
 call dword ptr [ebx+edi]        # stock setter(false); keeps EBX, ESI, EDI
 add edi,4
 cmp edi,24
 jb gate_clear
 add esp,32
 popad
 mov al,0                        # skip the stock edge test
 ret
gate_done:
 add esp,32
 popad
 mov al,1
 ret
sites:
{table}s_user32:
 .asciz "user32.dll"
s_getcursorpos:
 .asciz "GetCursorPos"
'''


def build(address):
    machine, labels = emitter.assemble(source(), address, 'edge_gate')
    if len(machine) > hotfix.PAGE:
        raise ValueError('Bounded page exceeded')
    return machine + bytes(hotfix.PAGE - len(machine)), labels


def plan(raw):
    verify(raw)
    machine, labels = build(hotfix.next_page_address(raw))
    return machine, [(site, b'\xe8' + hotfix.rel32(site, labels['edge_gate'])) for site in SITES]


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)
