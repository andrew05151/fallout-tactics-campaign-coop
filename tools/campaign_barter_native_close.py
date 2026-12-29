"""Alpha 3.1 hotfix: the merchant interaction is owned by its initiator; native screen closes go through the shared Done.

Human playtest 1, native Wine repros and Sol's review of 8e4e21b6: while the shared Octavius dialogue or barter is up,
anything that reaches ``setMode`` (``0x471ad0``) closes or replaces THIS machine's screen without the shared close handshake:
the peer stays paused, the story loses its context (``story.context_lost``) and 20 s later the Game ends
(``recovery_result 2``).  The callers are:
  * GameMain's key handler ``0x473180``: Escape (call ``0x473206``, return ``0x47320b``) and Return (``0x473258``, ``0x47325d``);
  * the screen-command toggle ``0x471aa0`` (skilldex, character, Pip-Boy ...): the same screen again (``setMode(0)``, return
    ``0x471ab5``) or another screen (``setMode(mode != 0)``, return ``0x471abe``).

``0x471ad0`` is already hooked (``jmp 0x15f4068``, the Recruits ``mode`` router).  This layer re-points that jump at a guard
that acts only for those four return addresses, only inside the BOUND Bunker interaction (co-op World/Game, shared story):
  * barter window: merchant state 2, ``[GM+0x156]==6``;
  * Octavius dialogue before Barter: story paused (``[D+88]==1``), target ``[D+16]`` = Octavius, ``[GM+0x156]==12`` and the
    LOCAL phase inside the window's whole lifetime (19 = open ... 27); the PEER's phase is deliberately not consulted (Sol's
    second review: at 19/0 or 19/1 the peer's ready echo has not arrived yet, and at local phase 20 the shared close is
    already in progress).
Rules (both scopes): the OBSERVER (``[D+172]!=1``) never closes or replaces its screen (swallowed, ``story.observer_done``);
screen-switch commands are swallowed for both roles (the initiator exits with Done, Escape or Return); a close already
requested (``[D+180]!=0``) or granted is never raced.  The INITIATOR's FIRST Escape/Return/toggle-off (local phase 19, nothing requested yet; the hooked speech Done records the
request and the shared handshake waits for the peer) tail-jump into the shared Done
(barter: hooked ``0x455880`` with ``ecx`` = barter window; dialogue: hooked speech Done ``0x4cffd0`` with ``ecx`` = speech
window) with the same stack shape as ``setMode(0)``.  In barter, while the transaction has an ACK in flight (pending, applying
or sequence not yet acknowledged) and no error, the initiator's close is DEFERRED (swallowed, counted in ``trade.rejected``) so a
normal delayed ACK cannot turn Escape into a session-ending native teardown; after a transaction ERROR the native close is
allowed as the explicit recovery (the bounded recovery of ``campaign_barter_watchdog`` ends a stuck session anyway).
Everything outside those scopes continues to the previous target unchanged.
"""
from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_hotfix_layer as hotfix

SITE = 0x471ad0                               # existing jmp to the Recruits mode router
KEY_RETURNS = (0x47320b, 0x47325d)            # Escape, Return
TOGGLE_OFF = 0x471ab5                         # 0x471aa0: same screen again -> setMode(0)
SWITCH = 0x471abe                             # 0x471aa0: other screen -> setMode(mode)
DONE = 0x455880                               # hooked barter Done (original entry)
SPEECH_DONE = 0x4cffd0                        # hooked speech-window Done (original entry)
OCTAVIUS = 6291476                            # (96<<16)|20
STORY = 0xa45000
MERCHANT = STORY + 600
TRADE = STORY + 768
BARTER_WINDOW = MERCHANT + 20
BARTER_MODE, SPEECH_MODE = 6, 12


def source(previous):
    keys = ''.join(f' cmp eax,{value:#x}\n je closing\n' for value in KEY_RETURNS)
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global guard
guard:
 pushfd
 pushad
 mov eax,[esp+36]
{keys} cmp eax,{TOGGLE_OFF:#x}
 je closing
 cmp eax,{SWITCH:#x}
 jne original
 cmp dword ptr [esp+40],0
 je original
 mov ebx,1
 jmp scope
closing:
 cmp dword ptr [esp+40],0
 jne original
 xor ebx,ebx
scope:
 mov eax,[0x8bc564]
 test eax,eax
 jz original
 cmp eax,[{STORY + 4:#x}]
 jne original
 cmp byte ptr [eax+0x7c9],1
 jne original
 mov edx,[0x8bc384]
 test edx,edx
 jz original
 cmp edx,[{STORY + 8:#x}]
 jne original
 mov eax,[edx+0x156]
 cmp eax,{BARTER_MODE}
 je barter
 cmp eax,{SPEECH_MODE}
 jne original
speech:
 cmp dword ptr [{STORY + 88:#x}],1
 jne original
 mov eax,[{STORY + 176:#x}]
 cmp eax,19
 jb original
 cmp eax,27
 ja original
 cmp dword ptr [{STORY + 16:#x}],{OCTAVIUS}
 jne original
 cmp dword ptr [{STORY + 188:#x}],1
 je original
 cmp dword ptr [{STORY + 172:#x}],1
 jne observer
 test ebx,ebx
 jnz swallow
 cmp eax,19
 jne swallow
 cmp dword ptr [{STORY + 180:#x}],0
 jne swallow
 mov ecx,[edx+0x136]
 test ecx,ecx
 jz original
 cmp ecx,[{STORY + 36:#x}]
 jne original
 mov [esp+24],ecx
 popad
 popfd
 jmp {SPEECH_DONE:#x}
barter:
 cmp dword ptr [{MERCHANT:#x}],2
 jne original
 cmp dword ptr [{STORY + 188:#x}],1
 je original
 cmp dword ptr [{STORY + 172:#x}],1
 jne observer
 test ebx,ebx
 jnz swallow
 cmp dword ptr [{STORY + 180:#x}],0
 jne swallow
 cmp dword ptr [{TRADE + 28:#x}],0
 jne original
 cmp dword ptr [{TRADE:#x}],0
 jne swallow
 cmp dword ptr [{TRADE + 4:#x}],0
 jne swallow
 mov eax,[{TRADE + 8:#x}]
 cmp eax,[{TRADE + 12:#x}]
 jne swallow
 mov ecx,[{BARTER_WINDOW:#x}]
 test ecx,ecx
 jz original
 mov [esp+24],ecx
 popad
 popfd
 jmp {DONE:#x}
observer:
 inc dword ptr [{STORY + 100:#x}]
 popad
 popfd
 ret 4
swallow:
 inc dword ptr [{TRADE + 44:#x}]
 popad
 popfd
 ret 4
original:
 popad
 popfd
 jmp {previous:#x}
'''


def build(address, previous):
    machine, labels = emitter.assemble(source(previous), address, 'guard')
    if len(machine) > hotfix.PAGE:
        raise ValueError('Bounded barter native-close page exceeded')
    return machine + bytes(hotfix.PAGE - len(machine)), labels['guard']


def plan(raw):
    previous = hotfix.jump_target(raw, SITE)
    machine, guard = build(hotfix.next_page_address(raw), previous)
    return machine, [(SITE, b'\xe9' + hotfix.rel32(SITE, guard))]


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)
