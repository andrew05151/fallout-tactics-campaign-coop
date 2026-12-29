"""Alpha 3.1 hotfix 3, layer 11: Escape never cancels a co-op transition; it opens a Resume / Leave card.

Owner request: while the loading curtain is up Escape must not cancel loading; ideally it opens the game's own menu with Resume and
Exit, only an explicit Exit tears the session down.  Opus 5.5 static analysis (``poc/alpha31-hotfix3/opus/B_REPORT.md``) shows the
stock in-game menu cannot be opened during a transition: the Host (J 6..8) and Guest (J 4..8) have no GameMain/world map at that
time (the reconnect machine requires ``[0x8bc384]==0``), the Guest's Join modal must stay on top for discovery, and a nested
modal from the display-frame hook would re-enter the frame.  The smallest safe equivalent is built on the curtain's existing key gate.

While the curtain is up (state 1 loading, state 2 failure card):
* Escape (non-repeat) opens a confirm card (the two footer lines are replaced) and a second Escape closes it: Resume.  Escape no longer
  dismisses the failure card (Enter, Space and a click still do, as the card text says); auto-repeat is swallowed.
* **X** (non-repeat, at least 750 ms after the card opened) leaves: the curtain goes to state 3 and the stock window-close path
  (``0x78599f``, the same ``Display close`` the engine uses for the close box) closes the top native window, i.e. the native
  Cancel/Leave of the screen underneath.  It is allowed only in the phases where that top window exists and nothing is in flight:
  Guest J 4/5/7/8, Host J 6/8, ``J+220==0``, and not on the failure card while delivery runs (Q 2..5); otherwise the card says Leave is
  not available now.
* WM_CLOSE (Alt+F4 / the close box) opens the same card instead of closing the window.  While the card is open every other key and
  mouse press is swallowed.
Without a curtain (manual co-op Load/Join, where Q 1..5 shows the native lobby) Escape is swallowed while a delivery is in flight, so
an accidental Escape can no longer abandon a Load; the lobby's own buttons are unaffected.  Outside co-op mode nothing changes.
"""
import struct

from tools import campaign_hotfix_layer as hotfix
from tools import campaign_loading_curtain as curtain
from tools import campaign_freeport_debrief_patch as emitter
from tools.campaign_session_lifecycle import offset

D, J, Q, COOP, TICK = curtain.DATA, curtain.J, curtain.Q, curtain.COOP_MODE, curtain.TICK
O_STATE, O_RAISE, O_BLOCKS = curtain.O_STATE, curtain.O_RAISE, curtain.O_BLOCKS
O_CONFIRM, O_COPEN, O_CONFIRMS, O_RESUMES, O_EXITS, O_REFUSED = 0xb0, 0xb4, 0xb8, 0xbc, 0xc0, 0xc4
O_FORCE = 0x7c                                   # the curtain's own "repaint now" word
CLOSE_PATH = 0x78599f                            # WM_CLOSE case of Win32Window::Process (posts the Display close event)
EPILOGUE = 0x785efc                              # Process epilogue after the DefWindowProc call; EAX is the window-procedure result
INPUT_SITE = curtain.INPUT_HOOK
EXIT_DELAY_MS = 750
CURTAIN_BASE = 0x1632000                         # the curtain page of the accepted Alpha 3.1 image
TEXT = {
    's_card1': 'Leave the co-op transition?',
    's_card2_ok': 'Esc: Resume          X: Leave and cancel loading',
    's_card2_no': 'Esc: Resume          (Leave is not available at this moment)',
    # Guest world-map banner, kind 1: shown only when the Host reports an open encounter prompt (layer 12 supplies the explicit flag).
    's_ban_map2': ' Encounter pending - waiting for Host ',
}


def page():
    """Machine code and symbols of the curtain page as linked in the image."""
    return curtain.code(CURTAIN_BASE)


def verify(raw):
    machine, symbols = page()
    at = offset(raw, CURTAIN_BASE, len(machine))
    if raw[at:at + len(machine)] != machine:
        raise ValueError('Exact accepted curtain page required')
    site = offset(raw, INPUT_SITE, 6)
    if raw[site] != 0xe9 or raw[site + 5] != 0x90 or hotfix.jump_target(raw, INPUT_SITE) != symbols['gate']:
        raise ValueError('Exact curtain input gate router required')
    for label in ('footer_ok', 'footer_fail'):
        if len(_call_sites(machine, symbols, label)) != 1:
            raise ValueError(f'Exactly one call of {label} required')


def _banner_operand(machine, symbols):
    """Address of the 32-bit operand of the single ``mov eax,offset s_ban_map`` in draw_banner."""
    needle = b'\xb8' + struct.pack('<I', symbols['s_ban_map'])
    first = machine.find(needle)
    if first < 0 or machine.find(needle, first + 1) >= 0:
        raise ValueError('Exactly one reference to the map banner text required')
    return CURTAIN_BASE + first + 1


def _call_sites(machine, symbols, label):
    """Addresses of the ``e8 rel32`` calls to ``label`` inside draw_content (the only callers)."""
    start, end = symbols['draw_content'], symbols['draw_content'] + 0x100
    found = []
    for i in range(start - CURTAIN_BASE, min(end - CURTAIN_BASE, len(machine) - 5)):
        if machine[i] == 0xe8:
            target = CURTAIN_BASE + i + 5 + struct.unpack_from('<i', machine, i + 1)[0]
            if target == symbols[label]:
                found.append(CURTAIN_BASE + i)
    return found


def source(symbols):
    gate, T = symbols['gate'], symbols['T']
    strings = ''.join(f'{name}: .asciz "{text}"\n' for name, text in TEXT.items())
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global gate2,footer_ok_hook,footer_fail_hook,exit_ok,card_open,s_ban_map2
# --- is the confirm card open for the CURRENT raise?  (EAX=1/0).  A card left over from an earlier raise is ignored.
card_open:
 cmp dword ptr [{D + O_CONFIRM:#x}],1
 jne co_no
 mov eax,[{D + O_COPEN:#x}]
 sub eax,[{D + O_RAISE:#x}]
 js co_no
 mov eax,1
 ret
co_no:
 xor eax,eax
 ret
# --- may the user leave right now?  Phases where the native top window to close exists and nothing is in flight.
exit_ok:
 cmp dword ptr [{J + 220:#x}],0
 jne eo_no
 cmp dword ptr [{D + O_STATE:#x}],2
 jne eo_phase
 mov eax,[{Q:#x}]
 sub eax,2
 cmp eax,3
 jbe eo_no
eo_phase:
 mov eax,[{J:#x}]
 cmp dword ptr [{J + 4:#x}],1
 je eo_host
 cmp eax,4
 je eo_yes
 cmp eax,5
 je eo_yes
 cmp eax,7
 je eo_yes
 cmp eax,8
 je eo_yes
 jmp eo_no
eo_host:
 cmp eax,6
 je eo_yes
 cmp eax,8
 je eo_yes
eo_no:
 xor eax,eax
 ret
eo_yes:
 mov eax,1
 ret
# --- input gate: EBP = message, EBX = wParam, EDI = lParam (the stock hook's registers); falls through to the stock gate
gate2:
 pushfd
 pushad
 mov eax,[{D + O_STATE:#x}]
 cmp eax,1
 je g_raised
 cmp eax,2
 je g_raised
 mov dword ptr [{D + O_CONFIRM:#x}],0
 cmp ebp,0x100
 jne g_old
 cmp ebx,0x1b
 jne g_old
 cmp dword ptr [{COOP:#x}],1
 jne g_old
 mov eax,[{Q:#x}]
 sub eax,1
 cmp eax,4
 ja g_old
 jmp g_swallow                                # a co-op Load/Join delivery is in flight and no curtain is drawn
g_raised:
 cmp ebp,0x10
 je g_close
 call card_open
 test eax,eax
 jnz g_confirm
 cmp ebp,0x100
 jne g_old
 cmp ebx,0x1b
 jne g_old
 test edi,0x40000000
 jnz g_swallow
 jmp g_open
g_close:
 call card_open
 test eax,eax
 jnz g_swallow_close
g_open:
 mov dword ptr [{D + O_CONFIRM:#x}],1
 call [{TICK:#x}]
 mov [{D + O_COPEN:#x}],eax
 inc dword ptr [{D + O_CONFIRMS:#x}]
 mov dword ptr [{D + O_FORCE:#x}],1
 cmp ebp,0x10
 je g_swallow_close
 jmp g_swallow
g_confirm:
 cmp ebp,0x100
 jne g_confirm_other
 test edi,0x40000000
 jnz g_swallow
 cmp ebx,0x1b
 je g_resume
 cmp ebx,0x58
 je g_exit
 jmp g_swallow
g_confirm_other:
 cmp ebp,0x102
 je g_swallow
 cmp ebp,0x201
 je g_swallow
 cmp ebp,0x203
 je g_swallow
 cmp ebp,0x204
 je g_swallow
 cmp ebp,0x206
 je g_swallow
 cmp ebp,0x207
 je g_swallow
 cmp ebp,0x209
 je g_swallow
 cmp ebp,0x20a
 je g_swallow
 jmp g_old
g_resume:
 mov dword ptr [{D + O_CONFIRM:#x}],0
 inc dword ptr [{D + O_RESUMES:#x}]
 mov dword ptr [{D + O_FORCE:#x}],1
 jmp g_swallow
g_exit:
 call [{TICK:#x}]
 sub eax,[{D + O_COPEN:#x}]
 cmp eax,{EXIT_DELAY_MS}
 jb g_swallow
 call exit_ok
 test eax,eax
 jnz g_exit_go
 inc dword ptr [{D + O_REFUSED:#x}]
 jmp g_swallow
g_exit_go:
 inc dword ptr [{D + O_EXITS:#x}]
 mov dword ptr [{D + O_CONFIRM:#x}],0
 mov dword ptr [{D + O_STATE:#x}],3
 popad
 popfd
 jmp {CLOSE_PATH:#x}
g_swallow:
 inc dword ptr [{D + O_BLOCKS:#x}]
 popad
 popfd
 jmp {curtain.INPUT_DEFAULT:#x}
# An intercepted WM_CLOSE must NOT reach DefWindowProc (its default is DestroyWindow): return 0 through the native epilogue, as the
# stock WM_CLOSE case does after posting its event (0x7859e0: xor eax,eax ; jmp 0x785efc).  Sol review of 04b14da6.
g_swallow_close:
 inc dword ptr [{D + O_BLOCKS:#x}]
 popad
 popfd
 xor eax,eax
 jmp {EPILOGUE:#x}
g_old:
 popad
 popfd
 jmp {gate:#x}
# --- footer replacement while the card is open (the stock footers run otherwise)
footer_ok_hook:
 call card_open
 test eax,eax
 jnz draw_card
 jmp {symbols['footer_ok']:#x}
footer_fail_hook:
 call card_open
 test eax,eax
 jnz draw_card
 jmp {symbols['footer_fail']:#x}
draw_card:
 push 0x2fb8ff
 push offset s_card1
 push 521
 push 40
 call {T:#x}
 add esp,16
 call exit_ok
 mov edx,offset s_card2_no
 test eax,eax
 jz dc_text
 mov edx,offset s_card2_ok
dc_text:
 push 0xd0d0d0
 push edx
 push 545
 push 40
 call {T:#x}
 add esp,16
 ret
{strings}'''


def build(address):
    machine, symbols = page()
    out, labels = emitter.assemble(source(symbols), address, 'gate2')
    if len(out) > hotfix.PAGE:
        raise ValueError('Bounded curtain card page exceeded')
    return out + bytes(hotfix.PAGE - len(out)), labels


def plan(raw):
    verify(raw)
    machine, symbols = page()
    new, labels = build(hotfix.next_page_address(raw))
    patches = [(INPUT_SITE, b'\xe9' + hotfix.rel32(INPUT_SITE, labels['gate2']) + b'\x90'),
               (_banner_operand(machine, symbols), struct.pack('<I', labels['s_ban_map2']))]
    for label, hook in (('footer_ok', 'footer_ok_hook'), ('footer_fail', 'footer_fail_hook')):
        site = _call_sites(machine, symbols, label)[0]
        patches.append((site, b'\xe8' + hotfix.rel32(site, labels[hook])))
    return new, patches


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)


def computed_spans():
    """The patched sites derived from the assembled curtain page (needs the assembler: build/test time only)."""
    machine, symbols = page()
    return (((INPUT_SITE, 6),) + tuple((_call_sites(machine, symbols, label)[0], 5) for label in ('footer_ok', 'footer_fail'))
            + ((_banner_operand(machine, symbols), 4),))


# Literal constants: the launcher verifies the loaded image with these on machines (and a launcher PATH) that have no assembler.
HOOK_SPANS = ((0x785893, 6), (0x16328e9, 5), (0x1632917, 5), (0x1632292, 4))
