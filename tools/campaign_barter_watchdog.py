"""Alpha 3.1 hotfix: a stuck merchant transaction arms the shared dialogue's bounded 20 s recovery.

Sol's review of 8e4e21b6 ran the packaged ``story_progress`` under qemu: with both peers in phase 19 and no close request it
resets its deadline (``[WDG+12]=0``) on every tick and NEVER reads the transaction state, so a genuinely stuck transaction
(``trade.error``, or an ACK that never arrives: ``trade.pending``) keeps the World paused behind the modal barter window
indefinitely; only after a context loss does the 20 s ``story_deadline`` end the Game.

This layer replaces that single reset (10 bytes at the ``mov [WDG+12],0`` of the "both peers admitted, nothing requested"
branch) with a jump to a stub that, only while the merchant window is open (``[M]==2``):
  * transaction ERROR (``[T+28]!=0``): arms ``story_deadline`` with key 2;
  * ACK IN FLIGHT (``[T+4]==1``, pending): arms it with key 3 (a different key from the healthy 0 restarts the interval, and the
    healthy path clears it again as soon as the ACK settles, so a normal delayed ACK never terminates the session);
and otherwise keeps the original reset.  On expiry it jumps to the unchanged ``terminate_dialogue`` (exact-Game checks, End
Game, ``recovery_result 2``); before expiry it continues with the unchanged ``story_advance``.  Everything else, including
the 20,000 ms bound itself, is the existing code.
"""
import struct

from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_hotfix_layer as hotfix
from tools.campaign_session_lifecycle import offset

STORY = 0xa45000
WDG_FLAG = 0xa4550c                           # [WDG+12]: deadline interval armed
MERCHANT = STORY + 600
TRADE = STORY + 768
RESET = bytes.fromhex('c7050c55a4000000000000'[:20])    # mov dword ptr [0xa4550c],0 (10 bytes)
LIVE_FLOOR = 0x1555000


def _va(raw, file_offset):
    pe = struct.unpack_from('<I', raw, 60)[0]
    count = struct.unpack_from('<H', raw, pe + 6)[0]
    optional = pe + 24
    table = optional + struct.unpack_from('<H', raw, pe + 20)[0]
    base = struct.unpack_from('<I', raw, optional + 28)[0]
    for i in range(count):
        header = table + 40 * i
        _, virtual, raw_size, raw_at = struct.unpack_from('<IIII', raw, header + 8)
        if raw_at <= file_offset < raw_at + raw_size:
            return base + virtual + file_offset - raw_at
    return None


def sites(raw):
    marker = RESET + bytes.fromhex('eb69')
    hits, start = [], 0
    while True:
        at = raw.find(marker, start)
        if at < 0:
            break
        start = at + 1
        va = _va(raw, at)
        if va is not None and va >= LIVE_FLOOR:
            hits.append(va)
    if len(hits) != 1:
        raise ValueError(f'Exactly one live story_progress healthy-branch reset required, found {len(hits)}')
    site = hits[0]

    def read(va, size):
        at = offset(raw, va, size)
        return raw[at:at + size]
    # the branch is "cmp [S+176],19 .. cmp [S+196],19 .. cmp [S+180],0 .. jne progress_deadline" immediately before the reset
    if read(site - 9, 9) != bytes.fromhex('833db450a40000750c'):     # cmp [S+180],0 ; jne progress_deadline
        raise ValueError('Exact story_progress request check required before the reset')
    deadline = (site - 2) + 2 + read(site - 1, 1)[0]                      # target of the 'jne progress_deadline'
    if read(deadline, 3) != bytes.fromhex('31dbe8'):
        raise ValueError('Exact progress_deadline entry required')
    story_deadline = deadline + 2 + 5 + struct.unpack_from('<i', read(deadline + 3, 4))[0]
    advance = site + 10 + 2 + read(site + 11, 1)[0]
    probe = deadline + 0x1f
    if read(probe, 2) != bytes.fromhex('0f83'):
        raise ValueError('Exact progress_deadline termination branch required')
    terminate = probe + 6 + struct.unpack_from('<i', read(probe + 2, 4))[0]
    return dict(site=site, back=site + 10, advance=advance, story_deadline=story_deadline, terminate=terminate)


def source(s):
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global quiet
quiet:
 cmp dword ptr [{MERCHANT:#x}],2
 jne healthy
 cmp dword ptr [{TRADE + 28:#x}],0
 jne arm_error
 cmp dword ptr [{TRADE + 4:#x}],1
 je arm_pending
healthy:
 mov dword ptr [{WDG_FLAG:#x}],0
 jmp {s['back']:#x}
arm_error:
 mov ebx,2
 jmp armed
arm_pending:
 mov ebx,3
armed:
 call {s['story_deadline']:#x}
 test eax,eax
 jz advance
 jmp {s['terminate']:#x}
advance:
 jmp {s['advance']:#x}
'''


def build(address, s):
    machine, labels = emitter.assemble(source(s), address, 'quiet')
    if len(machine) > hotfix.PAGE:
        raise ValueError('Bounded barter watchdog page exceeded')
    return machine + bytes(hotfix.PAGE - len(machine)), labels['quiet']


def plan(raw):
    s = sites(raw)
    machine, quiet = build(hotfix.next_page_address(raw), s)
    return machine, [(s['site'], b'\xe9' + hotfix.rel32(s['site'], quiet) + b'\x90' * 5)]


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)
