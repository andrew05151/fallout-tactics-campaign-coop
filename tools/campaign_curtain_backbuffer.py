"""Alpha 4 layer (from the 2026-11-30 expansion investigation): the loading curtain and the Guest status banner are
painted into the game's BACK buffer and shown by the engine's own full present, instead of being painted through GDI on the
primary surface while the engine's presents are skipped.

Human Beta 5 playtest (``poc/alpha4/expansion/SECTION4_GUEST_TRANSITION.md``): the Windows Guest ran windowed (``BOS.exe -w``) and its curtain
flashed between the artwork and the game, and moving or resizing the window changed what was shown.  The curtain
(``campaign_loading_curtain``) takes a GDI device context from ``[display+0x199]`` (the DirectDraw PRIMARY surface) and skips
the engine's ``Blt`` to it.  In a window on Windows 8 or later the primary surface is the composed desktop: what an
application draws on its device context is not part of the window's own contents, so the compositor shows the window's last
presented frame again whenever it redraws that region, and the next 250 ms repaint puts the artwork back.  Under Wine's
virtual desktop and in exclusive fullscreen the primary surface is the real front buffer, which is why the pair never showed
it.  (Static prediction from the paint path and the launch arguments; not reproduced on Windows in this investigation.)

The Opus integration plan chose "pixels go into the game's own back buffer before the game presents them"; this layer makes
the shipped curtain do that without changing its drawing code:

* ``draw`` and ``draw_banner`` read the surface only as ``[esi+0x199]``.  The two call sites are re-pointed at wrappers that
  pass ``display-4`` (so the same instruction reads ``[display+0x195]``, the back buffer) and a zero-origin rectangle (the
  back buffer is 800x600 at 0,0; the primary needed the window's screen origin).
* After a successful paint the frame hook's ``jmp FRAME_SKIP`` is re-pointed at a stub that presents once through the
  engine's full blit (``FRAME_FULL`` with ECX = the back buffer, the form the engine itself uses when it has no dirty
  list); frames without a paint still skip the present, as before.

State machine, timing (250 ms), input gate, text, art selection, failure handling and the drop are unchanged.  The engine
keeps rendering the scene into the back buffer; it is presented only together with a fresh curtain or banner paint.
"""
from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_hotfix_layer as hotfix
from tools import campaign_loading_curtain as curtain
from tools.campaign_session_lifecycle import offset

D = curtain.DATA
PRESENT, ZERO_RECT = D + 0xf80, D + 0xf90         # zero-fill words no composed layer uses (layer 58 ends at 0xf4b, story words 0xf60/0xf64)
FRAME_SKIP, FRAME_FULL = curtain.FRAME_SKIP, curtain.FRAME_FULL
DRAW_CALL = 0x1632066                             # call draw2 (layer 13), inside the frame hook's paint path
BANNER_CALL = 0x1632125                           # call draw_banner
CURTAIN_SKIP = 0x163208a                          # painted: ... popad ; popfd ; jmp FRAME_SKIP
BANNER_SKIP = 0x1632143                           # banner_shown: popad ; popfd ; jmp FRAME_SKIP
BACK_BUFFER, PRIMARY = 0x195, 0x199
HOOK_SPANS = ((DRAW_CALL, 5), (BANNER_CALL, 5), (CURTAIN_SKIP, 5), (BANNER_SKIP, 5))


def verify(raw):
    for site in (CURTAIN_SKIP, BANNER_SKIP):
        at = offset(raw, site - 2, 7)
        if raw[at:at + 3] != b'\x61\x9d\xe9' or hotfix.jump_target(raw, site) != FRAME_SKIP:
            raise ValueError(f'Exact popad/popfd/jmp FRAME_SKIP required at {site:#x}')
    at = offset(raw, FRAME_FULL, 6)
    if raw[at:at + 6] != bytes.fromhex('8b8699010000'):          # mov eax,[esi+0x199] ; the blit source is ECX
        raise ValueError('Exact engine full-present entry required')
    at = offset(raw, DRAW_CALL - 5, 5)
    if raw[at:at + 5] != bytes.fromhex('8d45785056'):            # lea eax,[ebp+0x78] ; push eax ; push esi
        raise ValueError('Exact curtain draw call arguments required')
    at = offset(raw, BANNER_CALL - 6, 6)
    if raw[at:at + 6] != bytes.fromhex('8d4578535056'):          # lea eax,[ebp+0x78] ; push ebx ; push eax ; push esi
        raise ValueError('Exact banner draw call arguments required')
    return hotfix.jump_target(raw, DRAW_CALL), hotfix.jump_target(raw, BANNER_CALL)


def source(draw, banner):
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global draw_back,banner_back,present
# draw_back(display, rect) cdecl -> EAX = 0 painted
draw_back:
 mov eax,[esp+4]
 sub eax,{PRIMARY - BACK_BUFFER}
 push {ZERO_RECT:#x}
 push eax
 call {draw:#x}
 add esp,8
 test eax,eax
 jnz draw_ret
 mov dword ptr [{PRESENT:#x}],1
draw_ret:
 ret
# banner_back(display, rect, kind) cdecl -> EAX = 0 painted
banner_back:
 mov eax,[esp+4]
 sub eax,{PRIMARY - BACK_BUFFER}
 push dword ptr [esp+12]
 push {ZERO_RECT:#x}
 push eax
 call {banner:#x}
 add esp,12
 test eax,eax
 jnz banner_ret
 mov dword ptr [{PRESENT:#x}],1
banner_ret:
 ret
# Reached where the frame hook jumped to FRAME_SKIP (registers and flags of the frame function restored; ESI = display).
present:
 pushfd
 cmp dword ptr [{PRESENT:#x}],0
 je skip
 mov dword ptr [{PRESENT:#x}],0
 popfd
 mov ecx,[esi+{BACK_BUFFER:#x}]
 jmp {FRAME_FULL:#x}
skip:
 popfd
 jmp {FRAME_SKIP:#x}
'''


def build(address, draw, banner):
    machine, labels = emitter.assemble(source(draw, banner), address, 'draw_back')
    if len(machine) > hotfix.PAGE:
        raise ValueError('Bounded page exceeded')
    return machine + bytes(hotfix.PAGE - len(machine)), labels


def plan(raw):
    draw, banner = verify(raw)
    machine, labels = build(hotfix.next_page_address(raw), draw, banner)
    return machine, [(DRAW_CALL, b'\xe8' + hotfix.rel32(DRAW_CALL, labels['draw_back'])),
                     (BANNER_CALL, b'\xe8' + hotfix.rel32(BANNER_CALL, labels['banner_back'])),
                     (CURTAIN_SKIP, b'\xe9' + hotfix.rel32(CURTAIN_SKIP, labels['present'])),
                     (BANNER_SKIP, b'\xe9' + hotfix.rel32(BANNER_SKIP, labels['present']))]


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)
