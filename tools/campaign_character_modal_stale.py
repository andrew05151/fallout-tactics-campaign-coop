"""A Character screen that is still open when a shared window opens no longer writes its stale completion over that window.

Found in the Windows verification of ``se3`` (``poc/alpha4/ALPHA4_WINDOWS_VERIFICATION_REPORT.md``, "Character screen, shared barter
and Escape"), reproduced natively on Windows and on Wine, both roles, Bunker conversation and barter.  Owner decision 2026-12-06:
losing the session during ordinary character management is not acceptable.

Root cause (stock code; none of the earlier product layers touches it):

* The Character screen is MODAL INSIDE ``setMode``.  ``setMode(3)`` (``0x471ad0``, case at ``0x47242c``) calls the screen constructor
  ``0x458b40`` (``0x472490``), and the constructor does not return until the screen is dismissed: it runs the game loop itself.  The
  screen object pointer is stored only afterwards (``0x47249b``: ``mov [esi+0x12e],eax``) and the screen is registered with the
  screen manager (``0x4724d1``: ``call 0x47b340``).  Native evidence: while the screen is open GameMain ``+0x12e`` is 0, GameMain's
  mode word is 3, and the stack holds ``setMode``'s frame (return ``0x471abe`` into the screen toggle, ``0x472495`` into the case)
  with the constructor's loop above it.
* The shared window is opened by the partner's message from inside that loop: a NESTED ``setMode(12)`` (conversation) or
  ``setMode(6)`` (barter).  It runs through the whole guard chain (nothing is held yet, so it is admitted), writes its own mode and
  windows and returns, and the Character loop goes on.
* When the loop ends (Escape, or any key the screen treats as a close) the OUTER ``setMode(3)`` completes as if it were still
  current: it stores the screen object in ``+0x12e`` and registers it, while the game mode is the shared window's.  Every later
  check of the shared interaction is then wrong: the screen manager holds a closed Character screen over the conversation or barter,
  and the shared close no longer matches the one on the other machine (the Guest's Done is a native close, the Host's is not).  Twenty
  seconds later the bounded recovery ends both sessions ("Shared dialogue could not recover safely").  In the stock single-player
  game this cannot happen: nothing opens a window under the Character screen.  When the screen closes normally its cancel / OK
  handler has already called ``setMode(0)`` itself, so the mode word is 0 when the constructor returns.
* The guards of ``campaign_barter_native_close`` and ``campaign_story_speech_native_close`` are not involved: this completion is not a
  new call into ``0x471ad0`` (the Escape that ends the loop is consumed by the loop, not by GameMain's key handler).

The fix, one re-pointed call and one page: ``call 0x47b340`` at ``0x4724d1`` becomes ``call guard``.  In co-op, when the constructor
has returned and GameMain's mode word is neither 0 (the screen closed itself) nor 3 (the screen is still the current one), the
Character screen has been replaced by another window while it ran.  Its completion is then dropped: ``+0x12e`` is zeroed (the value
it had before the case) and the registration is skipped (``ret 8`` is the routine's own return).  The finished Character object is
not freed (a few kilobytes at most, once per such event).  In every other case control passes to ``0x47b340`` with every register,
flag and stack word unchanged, so single player and an ordinary co-op Character screen run the stock bytes.
"""
from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_hotfix_layer as hotfix
from tools.campaign_session_lifecycle import offset

SITE = 0x4724d1                                         # call 0x47b340: register the Character screen with the manager
OLD = bytes.fromhex('e86a8e0000')
REGISTER = 0x47b340
COOP, WORLD = 0x948000, 0x8bc564
CONTEXT = {
    0x472490: bytes.fromhex('e8ab66feffeb0233c033c9'),                  # call 0x458b40 (the modal constructor) ; jmp ; xor eax,eax ; xor ecx,ecx
    0x47249b: bytes.fromhex('89862e01000089442468'),                    # mov [esi+0x12e],eax ; mov [esp+0x68],eax
    0x4724d6: bytes.fromhex('e9b0060000'),                              # jmp 0x472b8b: the case's common tail, nothing reads the call's result
    0x472b8b: bytes.fromhex('8bcee89e000000'),                          # mov ecx,esi ; call 0x472c30
    REGISTER: bytes.fromhex('83ec0853558b6c24148bd956'),                # the routine's prologue
    0x47b55e: bytes.fromhex('c20800'),                                  # ... ending in ret 8
}


def verify(raw):
    for address, expected in ((SITE, OLD), *CONTEXT.items()):
        at = offset(raw, address, len(expected))
        if raw[at:at + len(expected)] != expected:
            raise ValueError(f'Exact stock Character-screen case bytes required at {address:#x}')


def source():
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global guard
# Entered by the re-pointed call: [esp] = 0x4724d6, [esp+4] = the manager's list, [esp+8] = the record, ECX = the manager,
# ESI = GameMain.  EDX is free in the stock code here; it is saved anyway.
guard:
 cmp dword ptr [{COOP:#x}],1
 jne live
 push edx
 mov edx,[{WORLD:#x}]
 test edx,edx
 jz live_edx
 cmp byte ptr [edx+0x7c9],1
 jne live_edx
 mov edx,[esi+0x156]
 test edx,edx
 jz live_edx
 cmp edx,3
 je live_edx
 pop edx
 mov dword ptr [esi+0x12e],0
 ret 8
live_edx:
 pop edx
live:
 jmp {REGISTER:#x}
'''


def build(address):
    machine, labels = emitter.assemble(source(), address, 'guard')
    if len(machine) > hotfix.PAGE:
        raise ValueError('Bounded Character-screen stale-completion page exceeded')
    return machine + bytes(hotfix.PAGE - len(machine)), labels


def plan(raw):
    verify(raw)
    machine, labels = build(hotfix.next_page_address(raw))
    return machine, [(SITE, b'\xe8' + hotfix.rel32(SITE, labels['guard']))]


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)


# Literal constant (the launcher has no assembler).
HOOK_SPANS = ((SITE, 5),)
