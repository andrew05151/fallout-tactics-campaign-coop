"""Alpha 5 Checkpoint 3 PO-21: the loading curtain and the Guest status banner follow the live screen size (1024x768 as well as 800x600).

Symptoms on a 1024x768 game (Track A M4 report section 6 and build15 notes, reproduced on Wine here): the loading curtain is an 800x600
picture in the top-left corner, with the previous frame still visible to the right and below it; the "Saving or Host menu - waiting" and
"Encounter pending - waiting" banner sits at the fixed x = 250 of an 800-pixel screen, left of centre.

Cause: ``campaign_curtain_backbuffer`` paints both into the display's BACK buffer with the origin ``ZERO_RECT`` (0,0), and
``campaign_loading_curtain`` draws its pre-composited 800x600 bitmap and every text at an offset from that origin.  At 800x600 the buffer
is exactly the bitmap.  At 1024x768 the buffer is larger, and the origin never moved.

Where the game keeps its live size (stock ``BOS.exe``, proved by disassembly and by live reads of both games of the Wine pair): the display
object (vtable ``0x835d94``, the object the frame function ``0x778940`` runs on, ESI at the frame hook) stores the client size of its window
at ``+0x1c4`` (width) and ``+0x1c8`` (height); the writers are ``0x777c65`` (``mov [ebp+0x1c4],eax``) and ``0x777c6f`` (``mov [ebp+0x1c8],ecx``) after
``eax = right - left`` and ``ecx = bottom - top`` of the window rectangle from ``0x784a60``.  A game started at 800x600 reads 800 and 600, one
started at 1024x768 reads 1024 and 768 (``poc/alpha5/ALPHA5_CP3_DP_REPORT.md``).  The words at ``+0x28`` and ``+0x2c`` hold the same pair.

Change (one page, display only): the two call sites inside the curtain's frame hook that call the back-buffer wrappers of
``campaign_curtain_backbuffer`` (``draw_back`` for the curtain, ``banner_back`` for the banner) call this layer's wrappers first.  They reuse the
accepted wrappers' own rectangle word pair (``ZERO_RECT``, the draw origin), so no accepted code changes:

* curtain: origin ((width - 800) / 2, (height - 600) / 2), at most 0x2000 each and never negative.  When it is not (0, 0) the whole back
  buffer is first filled black with the display's own ``IDirectDrawSurface7::Blt`` colour fill (``DDBLT_COLORFILL``, whole surface), so the
  800x600 picture is centred on black instead of lying over the previous frame.  The engine repaints the whole frame when the curtain drops
  (as it must after the 800x600 curtain covered all of it) and the Windows front ends' windowed mode keeps its client-size buffer.
* banner: origin ((width - 800) / 2, 0): the text keeps its y = 10 at the top of the screen and its x = 250 within an 800-pixel-wide centred
  strip, so it is centred on the live width.
* at 800x600 (or smaller) the origin is (0, 0), no fill is made and every drawn pixel is identical to the accepted build.

World map (same cause class, found by the 1024x768 Guest test): the world-map window (800x600) is centred in the larger screen (origin 112,84)
and keeps its pointer position in window coordinates, rewritten only by a mouse message.  When the window is created while the pointer rests
where it was, the stored position is the screen position; a Guest whose pointer rested at the lower right of the 1024x768 screen (screen
x >= 799 or y >= 599) therefore counted as resting on the right and bottom edge, the stock edge test (``0x6b6a80``) scrolled the map to the
corner and the Guest saw a blank map.  The call of the accepted edge gate in the world-map tick (``0x6b6a8f``) goes through ``refresh_gate``
first, which rewrites the stored position from the real pointer (``GetCursorPos`` through the gate's cached pointer, ``ClientToScreen`` of
the display window, minus the window's own origin) when the pointer is inside the display's client area, then enters the gate by ``jmp`` so
that its return-address table still sees the stock site.  At 800x600 the window origin is 0 and the value is the one the mouse message wrote.

Neon remediation B, L2 (``poc/alpha5/ALPHA5_NR_B_REPORT.md``): at 800x600 the curtain's detail line "Searching for the Host room, checks: N"
(drawn at x = 507 in the 16 px bold Arial of the curtain) ran past the right edge of the screen, and "Saving and preparing the next area" and
"Ready. Waiting for the Host to start" past the card's right edge.  The accepted curtain page is not changed in its source: its three
``mov esi,offset s_d_*`` operands (the only references to the three strings) are re-pointed to shorter strings held in this layer's page
("Searching for Host, checks: ", "Saving and preparing next area", "Ready. Waiting for Host to start").  The curtain copies the string into its
scratch buffer by its terminator and appends the counter, so no length is fixed anywhere.  Every other detail and footer line fits (measured).

State (``campaign_alpha5_state.DISPLAY_FIT`` ``0xd2c440..0xd2c45f``): +0 curtain paints, +4 curtain paints with a non-zero origin (and a black
fill), +8 banner paints, +12 banner paints with a non-zero origin, +16 last client width, +20 last client height, +24 black fills that
the surface refused (the curtain still paints), +28 world-map ticks that refreshed the pointer, +32 of those that changed the stored position.  No assembler is imported by the launcher.
"""
from tools import campaign_alpha5_state as alpha5
from tools import campaign_curtain_backbuffer as backbuffer
from tools import campaign_edge_gate as edge_gate
from tools import campaign_hotfix_layer as hotfix
from tools.campaign_session_lifecycle import offset

S = alpha5.DISPLAY_FIT
STATE_BYTES = 0x28
ZERO_RECT = backbuffer.ZERO_RECT                    # the draw origin words (x, y) of the accepted back-buffer wrappers; zero-fill data nobody else writes
DRAW_CALL, BANNER_CALL = backbuffer.DRAW_CALL, backbuffer.BANNER_CALL
WIDTH, HEIGHT = 0x1c4, 0x1c8                         # display object: client size
BACK_BUFFER = 0x195                                  # display object: the back buffer surface
MAP_TICK_CALL = 0x6b6a8f                             # the world-map tick's call of the accepted edge gate (campaign_edge_gate)
GATE_HEAD = bytes.fromhex('518b11ff526059' '84c0')  # push ecx ; mov edx,[ecx] ; call [edx+0x60] ; pop ecx ; test al,al
# the curtain's detail lines that clipped at 800x600: (site of ``mov esi,offset s_d_*`` in the accepted curtain page, the operand it holds, the accepted
# string at that operand, the shorter string this layer holds).  The operand is the 4 bytes after the ``be`` opcode.
CURTAIN_LINES = (
    ('prep_h', 0x1632a22, 0x1632e07, b'Saving and preparing the next area\0', 'Saving and preparing next area'),
    ('search', 0x1632a6e, 0x1632e7f, b'Searching for the Host room, checks: \0', 'Searching for Host, checks: '),
    ('ready', 0x1632ae8, 0x1632eea, b'Ready. Waiting for the Host to start\0', 'Ready. Waiting for Host to start'),
)
HOOK_SPANS = ((DRAW_CALL, 5), (BANNER_CALL, 5), (MAP_TICK_CALL, 5), *((site + 1, 4) for _, site, _, _, _ in CURTAIN_LINES))
MOUSE_X, MOUSE_Y, ORIGIN_X, ORIGIN_Y = 0xbb, 0xbf, 0xc3, 0xc7   # window: stored pointer position and its own origin in the parent
# the accepted wrappers the two call sites reach, proved by content (see campaign_curtain_backbuffer.source)
DRAW_BACK_HEAD = bytes.fromhex('8b4424048' '3e804' '68900f5401' '50e8')                    # mov eax,[esp+4] ; sub eax,4 ; push ZERO_RECT ; push eax ; call draw
BANNER_BACK_HEAD = bytes.fromhex('8b4424048' '3e804' 'ff74240c' '68900f5401' '50e8')       # ... ; push dword ptr [esp+12] ; push ZERO_RECT ; push eax ; call banner
# the stock writers of the display's client size, proved by content
CONTEXT = {
    0x777c65: bytes.fromhex('8985c4010000'),                 # mov [ebp+0x1c4],eax
    0x777c6f: bytes.fromhex('898dc8010000'),                 # mov [ebp+0x1c8],ecx
}


def verify(raw):
    """Prove by content the two accepted call sites, the accepted wrappers behind them and the stock size writers; refuse an image that already holds this layer."""
    for site, head, expected in ((DRAW_CALL, DRAW_BACK_HEAD, 'draw_back'), (BANNER_CALL, BANNER_BACK_HEAD, 'banner_back')):
        target = hotfix.jump_target(raw, site)
        if raw[offset(raw, site, 1)] != 0xe8:
            raise ValueError(f'Exact accepted {expected} call required at {site:#x}')
        at = offset(raw, target, len(head))
        if raw[at:at + len(head)] != head:
            raise ValueError(f'Exact accepted {expected} wrapper required at {target:#x}')
    for address, expected in CONTEXT.items():
        at = offset(raw, address, len(expected))
        if raw[at:at + len(expected)] != expected:
            raise ValueError(f'Exact stock display client-size writer required at {address:#x}')
    if raw[offset(raw, MAP_TICK_CALL, 1)] != 0xe8:
        raise ValueError(f'Exact accepted edge gate call required at {MAP_TICK_CALL:#x}')
    gate = hotfix.jump_target(raw, MAP_TICK_CALL)
    at = offset(raw, gate, len(GATE_HEAD))
    if raw[at:at + len(GATE_HEAD)] != GATE_HEAD:
        raise ValueError(f'Exact accepted edge gate required at {gate:#x}')
    for name, site, operand, text, _ in CURTAIN_LINES:
        at = offset(raw, site, 5)
        if raw[at:at + 5] != b'\xbe' + operand.to_bytes(4, 'little'):
            raise ValueError(f'Exact accepted curtain string load required at {site:#x}')
        at = offset(raw, operand, len(text))
        if raw[at:at + len(text)] != text:
            raise ValueError(f'Exact accepted curtain string required at {operand:#x}')
    alpha5.verify_free(raw, S, STATE_BYTES)
    return hotfix.jump_target(raw, DRAW_CALL), hotfix.jump_target(raw, BANNER_CALL), gate


def source(draw_back, banner_back, gate):
    strings = ''.join(f'd_{name}: .asciz "{text}"\n' for name, _, _, _, text in CURTAIN_LINES)
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global draw_fit,banner_fit,refresh_gate,d_prep_h,d_search,d_ready
# measure(ESI = display) -> ECX = (width - 800) / 2, EDX = (height - 600) / 2, each 0 when the screen is not larger (or implausibly large).
measure:
 xor ecx,ecx
 xor edx,edx
 mov eax,[esi+{WIDTH:#x}]
 mov [{S + 16:#x}],eax
 sub eax,800
 jle m_height
 cmp eax,0x2000
 ja m_height
 shr eax,1
 mov ecx,eax
m_height:
 mov eax,[esi+{HEIGHT:#x}]
 mov [{S + 20:#x}],eax
 sub eax,600
 jle m_done
 cmp eax,0x2000
 ja m_done
 shr eax,1
 mov edx,eax
m_done:
 ret
# fill_black(ESI = display): colour-fill the whole back buffer black (IDirectDrawSurface7::Blt, DDBLT_WAIT | DDBLT_COLORFILL).  A refusal is counted.
fill_black:
 push ebx
 push edi
 mov ebx,[esi+{BACK_BUFFER:#x}]
 test ebx,ebx
 jz fb_done
 sub esp,100                                  # DDBLTFX: dwSize 100, dwFillColor at +0x50 (zero: black in every pixel format)
 mov edi,esp
 xor eax,eax
 mov ecx,25
 cld
 rep stosd
 mov dword ptr [esp],100
 mov eax,esp
 push eax                                     # lpDDBltFx
 push 0x1000400                               # DDBLT_WAIT | DDBLT_COLORFILL
 push 0                                       # lpSrcRect
 push 0                                       # lpDDSrcSurface
 push 0                                       # lpDestRect: the whole surface
 push ebx
 mov eax,[ebx]
 call [eax+0x14]                              # IDirectDrawSurface7::Blt (stdcall)
 add esp,100
 test eax,eax
 jz fb_done
 inc dword ptr [{S + 24:#x}]
fb_done:
 pop edi
 pop ebx
 ret
# draw_fit(display, rect) cdecl: the curtain.  Replaces the call of draw_back at the frame hook; the arguments go on unchanged.
draw_fit:
 push esi
 mov esi,[esp+8]
 inc dword ptr [{S:#x}]
 call measure
 mov [{ZERO_RECT:#x}],ecx
 mov [{ZERO_RECT + 4:#x}],edx
 mov eax,ecx
 or eax,edx
 jz df_go
 inc dword ptr [{S + 4:#x}]
 call fill_black
df_go:
 pop esi
 jmp {draw_back:#x}
# banner_fit(display, rect, kind) cdecl: the Guest banner.  Centred on the width, at the top of the screen.
banner_fit:
 push esi
 mov esi,[esp+8]
 inc dword ptr [{S + 8:#x}]
 call measure
 mov [{ZERO_RECT:#x}],ecx
 mov dword ptr [{ZERO_RECT + 4:#x}],0
 test ecx,ecx
 jz bf_go
 inc dword ptr [{S + 12:#x}]
bf_go:
 pop esi
 jmp {banner_back:#x}
# refresh_gate: ECX = display, ESI = the world-map window; replaces the call of the accepted edge gate in the world-map tick.  The window's stored
# pointer position [+0xbb/+0xbf] is relative to the window, and is only rewritten by a mouse message.  A window that is centred in a larger
# screen (origin 112,84 at 1024x768) is created while the pointer rests where it was, and its stored position is then the screen position,
# not the window position: a pointer resting in the lower right of the screen counted as the right and bottom edge and the map scrolled to the
# corner (blank map).  Before the gate and the stock edge test, the stored position is refreshed from the real pointer (GetCursorPos through
# the gate's own cached pointer, ClientToScreen of the display window, minus the window's origin) when the pointer is inside the display's
# client area; outside, or with any call unavailable, nothing changes.  At 800x600 the origin is 0 and the value equals the stock one.
# The gate is entered by jmp so its return-address table (which window is asking) still sees the stock call site.
refresh_gate:
 pushad
 cld
 mov eax,[{edge_gate.CURSOR_FN:#x}]
 cmp eax,1
 jbe rg_done
 sub esp,16
 push esp
 call eax
 test eax,eax
 jz rg_pop
 mov ecx,[esp+16+24]
 mov ebx,[ecx+{edge_gate.DISPLAY_HWND:#x}]
 test ebx,ebx
 jz rg_pop
 mov dword ptr [esp+8],0
 mov dword ptr [esp+12],0
 lea eax,[esp+8]
 push eax
 push ebx
 call dword ptr [{edge_gate.CLIENT_TO_SCREEN:#x}]
 test eax,eax
 jz rg_pop
 mov ecx,[esp+16+24]
 mov eax,[esp]
 sub eax,[esp+8]
 js rg_pop
 mov edx,[esp+4]
 sub edx,[esp+12]
 js rg_pop
 cmp eax,[ecx+{WIDTH:#x}]
 jge rg_pop
 cmp edx,[ecx+{HEIGHT:#x}]
 jge rg_pop
 mov esi,[esp+16+4]
 sub eax,[esi+{ORIGIN_X:#x}]
 sub edx,[esi+{ORIGIN_Y:#x}]
 inc dword ptr [{S + 28:#x}]
 cmp eax,[esi+{MOUSE_X:#x}]
 jne rg_write
 cmp edx,[esi+{MOUSE_Y:#x}]
 je rg_pop
rg_write:
 inc dword ptr [{S + 32:#x}]
 mov [esi+{MOUSE_X:#x}],eax
 mov [esi+{MOUSE_Y:#x}],edx
rg_pop:
 add esp,16
rg_done:
 popad
 jmp {gate:#x}
# the shorter curtain detail lines (the accepted curtain copies a string up to its terminator)
{strings}
'''


def build(address, draw_back, banner_back, gate):
    from tools.campaign_freeport_debrief_patch import assemble
    machine, labels = assemble(source(draw_back, banner_back, gate), address, 'draw_fit')
    if len(machine) > hotfix.PAGE:
        raise ValueError('Bounded display-fit page exceeded')
    return machine + bytes(hotfix.PAGE - len(machine)), labels


def plan(raw):
    draw_back, banner_back, gate = verify(raw)
    machine, labels = build(hotfix.next_page_address(raw), draw_back, banner_back, gate)
    return machine, [(DRAW_CALL, b'\xe8' + hotfix.rel32(DRAW_CALL, labels['draw_fit'])),
                     (BANNER_CALL, b'\xe8' + hotfix.rel32(BANNER_CALL, labels['banner_fit'])),
                     (MAP_TICK_CALL, b'\xe8' + hotfix.rel32(MAP_TICK_CALL, labels['refresh_gate'])),
                     *((site + 1, labels[f'd_{name}'].to_bytes(4, 'little')) for name, site, _, _, _ in CURTAIN_LINES)]


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)
