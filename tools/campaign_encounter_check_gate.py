"""Alpha 3.1 hotfix: the world-map travel check no longer runs on every frame because of a never-consumed timer backlog.

Opus 5.5 static analysis, re-verified against the stock bytes: ``WWorldWindow::Update`` calls ``0x6bad60`` every frame while the
party travels.  Its time gate is ``now = [this+0x106]`` (milliseconds since the process started: the clock ``0x705b60`` returns
``GetTickCount`` plus an offset set to ``-GetTickCount`` at start), ``if next >= now: return``, then
``next = ftol(1000.0/10.0 + (double)next)`` with ``next`` the signed qword at ``0x8bdd50`` (never written elsewhere, starts at 0).
The new value is ``old next + 100`` rather than ``now + 100``, so a ``next`` that trails ``now`` (a backlog equal to the process uptime)
runs the check on EVERY frame until it has been consumed, i.e. roughly one check per frame for the first minutes of a session at the
playtest machines' 200-590 frames per second, against the intended 10 per second.

Sol's review of the first in-place variant (``next = now + 100`` always) showed that it also lowered the stock steady-state cadence
(late frames shifted the schedule: 99 -> 74 checks at 30 fps), which would change the intended frequency.  This version keeps the stock
schedule exactly and only repairs a large backlog: at the single instruction that reads the old value (``fild qword [0x8bdd50]``, six
bytes at ``0x6badb3``, replaced by a jump to a stub) the stub RESYNCHRONISES the base to ``now`` only when ``next`` is more than
1000 ms behind ``now`` (so ``next = now + 100``); otherwise it executes the original ``fild qword [0x8bdd50]`` unchanged.  Near and
beyond the signed 32-bit clock boundary (``now >= 0x7ffff000``) and whenever ``next`` is ahead of ``now`` it also keeps the stock
behaviour, so the layer is never worse than stock there.  Ordinary frame lateness (under a second) keeps the stock catch-up.
"""
from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_hotfix_layer as hotfix
from tools.campaign_session_lifecycle import offset

SITE = 0x6badb3
BACK = 0x6badb9                                     # faddp st(1),st
OLD = bytes.fromhex('df2d50dd8b00')                 # fild qword ptr [0x8bdd50]
NEXT = 0x8bdd50
BEHIND_MS = 1000
BOUNDARY = 0x7ffff000
CONTEXT = {  # the stock bytes around the site, verified before patching
    0x6bad84: bytes.fromhex('8b8606010000'),        # mov eax,[esi+0x106]   (now)
    0x6bad99: bytes.fromhex('8b1550dd8b00'),        # mov edx,[0x8bdd50]    (next, low)
    0x6bada7: bytes.fromhex('d905609580'),          # fld dword [0x809560]  (1000.0) ...
    0x6badb9: bytes.fromhex('dec1e858810e00'),      # faddp st(1),st ; call ftol
    0x6badc2: bytes.fromhex('a350dd8b00'),          # mov [0x8bdd50],eax
}


def verify(raw):
    for address, expected in ((SITE, OLD), *CONTEXT.items()):
        at = offset(raw, address, len(expected))
        if raw[at:at + len(expected)] != expected:
            raise ValueError(f'Exact stock travel-check gate bytes required at {address:#x}')


def source():
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global gate
gate:
 mov eax,[esi+0x106]
 cmp eax,{BOUNDARY:#x}
 jae keep
 cdq
 sub eax,[{NEXT:#x}]
 sbb edx,[{NEXT + 4:#x}]
 js keep
 jnz resync
 cmp eax,{BEHIND_MS}
 jbe keep
resync:
 fild dword ptr [esi+0x106]
 jmp {BACK:#x}
keep:
 fild qword ptr [{NEXT:#x}]
 jmp {BACK:#x}
'''


def build(address):
    machine, labels = emitter.assemble(source(), address, 'gate')
    if len(machine) > hotfix.PAGE:
        raise ValueError('Bounded travel-check gate page exceeded')
    return machine + bytes(hotfix.PAGE - len(machine)), labels['gate']


def plan(raw):
    verify(raw)
    machine, gate = build(hotfix.next_page_address(raw))
    return machine, [(SITE, b'\xe9' + hotfix.rel32(SITE, gate) + b'\x90')]


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)
