"""Alpha 5 Checkpoint 3 PO-01: the Guest's "Saving or Host menu - waiting" banner also shows in play after a briefing (interface mode 0).

Symptom (Track A M4 and build14 / build15 notes, ``ALPHA4_TRACKA_FIDELITY_REPORT.md``): in a mission entered from the world map through
its briefing the banner never showed while the Host sat in the save dialog or the game menu, and the Guest just froze; after a cold Load
or an encounter without a briefing it showed.  The Guest's stall detector (``campaign_loading_curtain`` ``banner_eval``, hooked every
frame while no curtain is up) required the Game's interface mode ``[Game+0x156]`` to be 14 ("normal tactical play").

What the mode is (stock ``BOS.exe``, proved by disassembly and by live reads, report "Root cause"):

* ``0x471ad0`` is ``Game::SetMode(mode)``, the only writer of ``[Game+0x156]`` after construction: every native screen opens its mode
  through it (inventory 1, barter 6, Recruits 8, conversation 12, the Pip-Boy briefing 11) and every close calls it with 0 (``0x471aa0``
  toggles back to 0; the briefing's START MISSION is ``0x4b9c7f push 0 ; call 0x471ad0``, the Guest's own scripted close is the same call
  with 0).  Mode 0 therefore means "no native window open": the ordinary play state of single-player Fallout Tactics.
* Mode 14 is set once, when the multiplayer client creates its Game (``0x638b38 push 0xe ; call 0x471ad0``, inside the routine that
  constructs the Game at ``0x638a10``).  A cold Load, an encounter and the New Campaign start therefore begin in mode 14, and a window
  opened and closed afterwards (briefing, inventory, barter) leaves 0, which nothing sets back to 14.  The stock scroll-allowed test
  (``0x472f10``) lists 0, 1, 2, 10, 13 and 14 alike, and the Escape handler (``0x47324f``) treats 0 and 14 alike (the game menu).
* The accepted layers already take 0 and 14 as the ordinary world view (``campaign_alt_refresh``, ``campaign_bunker_empty_view``: "both 14 at
  admission and 0 after original Inventory Done are the ordinary world view").

So the 14-only test was a proxy for "no native window holds this game's World", and it failed for every Guest whose last native window
had been closed, not only after a briefing.  The briefing itself runs in mode 11, which stays excluded.

Change (one site, one page, display only): the compare ``cmp dword ptr [edx+0x156],14`` at ``0x16321cd`` (the ``jne be_off`` behind it
is kept) now jumps to ``play_mode``, which sets the flags as if the mode were 14 when it is 14 or 0 and leaves them "not equal" for every
other mode.  Nothing else of the evaluator changes: the co-op, role, ``J``, World and Game checks before it, the tick watch after it,
the bounds (1800 ms in a mission), the banner kinds, the text chain (RN, BO) and the repaint stay as accepted.  ``EDX`` (the Game) is kept
and ``EAX`` is dead at the site (the evaluator overwrites it two instructions later), so only ``EAX`` is used.

One addition keeps the new acceptance honest.  The evaluator measures "the World tick has not changed for 1800 ms" from the time it
last saw the tick change, and it does not run in an excluded mode, so the measurement is stale when a native window closes: a briefing
holds the World for as long as the Host reads it, and when it closes (mode 0) the very next frame would find the same tick and a stall
"older than 1800 ms" and paint the banner for the frame or two before the World runs again.  In an excluded mode ``play_mode`` therefore
also clears the evaluator's watched kind word (``D+0x98``, the word it compares and stores in ``be_watch`` / ``be_change``), so that the
first evaluation in a play mode starts a new measurement (``be_change``) instead of continuing the old one.  Nothing else is written.

State (``campaign_alpha5_state.BANNER_MODE`` ``0xd2c3c0..0xd2c3df``): +0 evaluations accepted in mode 0, +4 the last mode the evaluator
saw, +8 evaluations refused (any mode other than 0 and 14; each one restarts the stall measurement), +12 evaluations accepted in mode 14.  No assembler is imported by the launcher.
"""
from tools import campaign_alpha5_state as alpha5
from tools import campaign_hotfix_layer as hotfix
from tools.campaign_session_lifecycle import offset

STATE = alpha5.BANNER_MODE
STATE_BYTES = 0x20
SITE = 0x16321cd                                      # banner_eval: cmp dword ptr [edx+0x156],14
SITE_BYTES = bytes.fromhex('83ba560100000e')
NEXT = 0x16321d4                                      # the jne be_off behind it, which decides on the flags this layer leaves
HOOK_SPANS = ((SITE, len(SITE_BYTES)),)
WATCH_KIND = 0x1540098                                # the evaluator's watched kind word (campaign_loading_curtain DATA + 0x98)
# the accepted evaluator around the site, proved by content: the Game checks before it and the tick watch after it
CONTEXT = {
    0x16321b1: bytes.fromhex('8b0d64c58b00' '85c9' '747d' '8b1584c38b00' '85d2' '7473'),   # ecx = [World] ; test ; je be_off ; edx = [Game] ; test ; je be_off
    0x16321c5: bytes.fromhex('813ac81a8000' '756b'),                                      # cmp [edx],0x801ac8 (the Game's vtable) ; jne be_off
    NEXT: bytes.fromhex('7562' '8b81eb020000' 'bb08070000' 'ba02000000' 'eb13'),          # jne be_off ; mov eax,[ecx+0x2eb] ; mov ebx,1800 ; mov edx,2 ; jmp be_watch
    0x16321fb: bytes.fromhex('3b0590005401' '751f' '3b1598005401' '7517'),                # be_watch: cmp eax,[D+0x90] ; jne be_change ; cmp edx,[D+0x98] ; jne be_change
    0x1632222: bytes.fromhex('a390005401' '891598005401' 'ff154cc17f00' 'a394005401'),     # be_change: [D+0x90],eax ; [D+0x98],edx ; call GetTickCount ; [D+0x94],eax
}


def verify(raw):
    """Prove by content the accepted banner evaluator and refuse an image that already holds this layer."""
    for address, expected in ((SITE, SITE_BYTES), *CONTEXT.items()):
        at = offset(raw, address, len(expected))
        if raw[at:at + len(expected)] != expected:
            raise ValueError(f'Exact accepted Guest banner evaluator required at {address:#x}')
    alpha5.verify_free(raw, STATE, STATE_BYTES)


def source():
    s = STATE
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global play_mode
# The displaced ``cmp dword ptr [edx+0x156],14`` of the Guest banner evaluator (EDX = the Game, vtable already checked).  The flags it
# leaves feed the evaluator's own ``jne be_off``: equal for mode 14 and for mode 0 (no native window open), not equal otherwise.
play_mode:
 mov eax,[edx+0x156]
 mov [{s + 4:#x}],eax
 cmp eax,14
 je mode14
 test eax,eax
 jne refused
 inc dword ptr [{s:#x}]                  # mode 0: the ordinary play state after a briefing or any closed native window
 cmp dword ptr [edx+0x156],0             # ZF = 1 again (the inc cleared it)
 jmp {NEXT:#x}
mode14:
 inc dword ptr [{s + 12:#x}]
 cmp dword ptr [edx+0x156],14            # ZF = 1
 jmp {NEXT:#x}
refused:
 inc dword ptr [{s + 8:#x}]
 mov dword ptr [{WATCH_KIND:#x}],0       # a native window is open: the next play-mode evaluation starts a new stall measurement
 cmp dword ptr [edx+0x156],14            # ZF = 0 (the mode is neither 14 nor 0)
 jmp {NEXT:#x}
'''


def build(address):
    from tools.campaign_freeport_debrief_patch import assemble
    machine, labels = assemble(source(), address, 'play_mode')
    if len(machine) > hotfix.PAGE:
        raise ValueError('Bounded banner play-mode page exceeded')
    return machine + bytes(hotfix.PAGE - len(machine)), labels


def plan(raw):
    verify(raw)
    machine, labels = build(hotfix.next_page_address(raw))
    return machine, [(SITE, b'\xe9' + hotfix.rel32(SITE, labels['play_mode']) + b'\x90\x90')]


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)
