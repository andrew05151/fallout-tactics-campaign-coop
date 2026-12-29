"""V1.1: in co-op, a V1 game and a V1.1 game do not play together; the one who joins is told so.

Both games run one image in lockstep: two different images that got as far as a shared World would drift apart.  Nothing outside the game
compares the two (each launcher checks only its own folder), so the check has to be the game's.  The original has one: the Host answers a join
with packet ``0xc8`` (built at ``0x63e360``), which carries the number at ``0x8aed94``; the joining game compares it with its own number at
``0x6323ee`` and, when they differ, shows ``net_incorrectVersion`` and leaves the join (``0x63248c``).  Release V1 and the original game use
3.  Co-op V1.1 uses 11, the playtest candidate of V1.2 (review1, review2) 12, review3 13, the Junction City hotfix (review4 as first handed out) 14, V1.2 15, V1.3 16 and V1.4 17, so every mixture of them ends at that comparison, in both directions.  The released
images need no change for it.  **Every later release whose image differs takes the next number** (after V1.4: 17).

Only co-op.  The number in the data stays 3; the two instructions that read it take 17 while the co-op mode word ``[0x948000]`` is 1, so the
ordinary multiplayer games stay as in V1 and the original.  The word is set by the co-op menu (``0xd0d000``, the Host's New / Load route) and by
the co-op join (``0xd0d31c``) before either instruction can run, and is cleared when the main menu is built and by its Single Player and
Multiplayer buttons.

Only the joining side learns why.  The stock line is the key ``net_incorrectVersion``, for which the shipped locale has no text, so the original
game shows the key itself; in co-op V1.1 names a sentence of its own in that call (a key without a line is shown as it is).  A V1 game that
joins a V1.1 Host still shows the bare key: its text is V1's own and V1 is not changed.  Nobody can tell the Host: the joining game leaves
without sending why.

State ``campaign_alpha5_state.V11_REST`` (not saved; nothing reads it, for tests and diagnosis): +0 welcomes sent with 17, +4 with 3,
+8 comparisons made with 17, +12 with 3, +16 own line shown.
"""
import struct

from tools import campaign_alpha5_state as alpha5
from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_hotfix_layer as hotfix
from tools.campaign_session_lifecycle import offset

COOP = 0x948000                                     # the co-op mode word
NUMBER = 0x8aed94                                   # the multiplayer version number (.data), stays STOCK_VERSION
STOCK_VERSION, COOP_VERSION = 3, 17
STATE, STATE_BYTES = alpha5.V11_REST, 0x20
WELCOME, COMPARE, PUSH = 0x63e367, 0x6323e8, 0x632401
STOCK_LINE = 0x8a96ec                               # 'net_incorrectVersion'
TEXT = b'Different game versions. Both players need the same version of Fallout Tactics Co-op.\x00'
READ = bytes.fromhex('8b1594ed8a00')                # mov edx,[0x8aed94]
PAGES = 1
HOOK_SPANS = ((WELCOME, len(READ)), (COMPARE, len(READ)), (PUSH, 5))
CONTEXT_BYTES = {
    WELCOME: READ,                                  # into the Host's welcome packet
    0x63e38c: bytes.fromhex('c7442410c8000000'),    # packet type 0xc8
    COMPARE: READ,                                  # the joining game's own number
    0x6323ee: bytes.fromhex('3b5008' '0f84b2000000'),   # cmp edx,[packet+8] ; je accept
    PUSH: b'\x68' + struct.pack('<I', STOCK_LINE),
    NUMBER: struct.pack('<I', STOCK_VERSION),
    STOCK_LINE: b'net_incorrectVersion\x00',
}


def verify(raw):
    for address, expected in CONTEXT_BYTES.items():
        at = offset(raw, address, len(expected))
        if raw[at:at + len(expected)] != expected:
            raise ValueError(f'Exact stock join version check required at {address:#x}')
    alpha5.verify_free(raw, STATE, STATE_BYTES)


def source():
    text = ','.join(str(byte) for byte in TEXT)
    number = lambda label, counter, back: f'''
{label}:
 pushfd
 mov edx,[{NUMBER:#x}]
 cmp dword ptr [{COOP:#x}],1
 jne {label}_stock
 mov edx,{COOP_VERSION}
 inc dword ptr [{STATE + counter:#x}]
 jmp {label}_back
{label}_stock:
 inc dword ptr [{STATE + counter + 4:#x}]
{label}_back:
 popfd
 jmp {back:#x}
'''
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global welcome,compare,line,sentence
{number('welcome', 0, WELCOME + len(READ))}{number('compare', 8, COMPARE + len(READ))}
line:
 cmp dword ptr [{COOP:#x}],1
 jne line_stock
 inc dword ptr [{STATE + 16:#x}]
 push offset sentence
 jmp {PUSH + 5:#x}
line_stock:
 push {STOCK_LINE:#x}
 jmp {PUSH + 5:#x}
sentence:
 .byte {text}
'''


def build(address):
    machine, labels = emitter.assemble(source(), address, 'welcome')
    if len(machine) > hotfix.PAGE:
        raise ValueError('One native page required')
    return machine + bytes(hotfix.PAGE - len(machine)), labels


def _append(raw):
    verify(raw)                                     # also refuses a second application
    machine, labels = build(hotfix.next_page_address(raw))
    jump = lambda site, label, width: (site, b'\xe9' + hotfix.rel32(site, labels[label]) + b'\x90' * (width - 5))
    return hotfix.append_page(raw, machine, [jump(WELCOME, 'welcome', len(READ)), jump(COMPARE, 'compare', len(READ)),
                                             jump(PUSH, 'line', 5)])
