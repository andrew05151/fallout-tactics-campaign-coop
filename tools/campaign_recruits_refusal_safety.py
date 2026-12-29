"""Alpha 04 hotfix 3 (F2): a Recruits refusal that happens before anything changed returns control instead of parking.

Two parts, both from ``poc/alpha4/ALPHA4_HOTFIX3_REPORT.md`` section 5.1 (runs op1-op3):

A. The cache growth ``prepare`` only reads and snapshots, yet every refusal of it latched its state word ``G`` (``0xd12a00``) at 14
   (poisoned).  A retry then did nothing and the next Done could not qualify.  Its five precondition failures now return false with
   ``G`` still 0.  The re-entry refusal (``G`` != 0 on entry) and every ``commit``/``cancel`` refusal still latch.

B. The Host's CLOSE application calls the original Done (``0x4d7090``), which only requests ``setMode(0)``.  When the cleanup capture
   refuses, that request is swallowed by the Recruits mode router: the window, rosters and cache are untouched.  The workflow took
   this for corruption and parked the Host game thread.  Now, only when the Host is the applier, nothing was captured (cleanup state
   ``L`` = 0), the workflow is still applying (``W`` = 4) and the same Recruits window is still open (mode 8), the workflow returns
   to ``W`` = 3 and takes its ordinary refusal exit.  The protocol's existing ``host_abort`` then cancels on both peers (``Q`` = 13,
   "Assignment refused"); the window stays open on both and Done can be pressed again.

Every other state keeps the original park: a refusal on the Guest comes after the Host committed, and any partial cleanup,
changed window or post-mutation check is a genuinely unsafe state.
"""
from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_hotfix_layer as hotfix
from tools.campaign_session_lifecycle import offset

G, L, V, W, Q = 0xd12a00, 0xd13000, 0xd12000, 0xd13300, 0xd18000
GAME = 0x8bc384
# A: the five precondition branches of growth prepare_body (name, site, opcode); each targets GROWTH_POISON
GROWTH_POISON = 0x15ef2fc
GROWTH = (
    (0x15ef0db, b'\x0f\x84'),          # context refused
    (0x15ef10c, b'\x0f\x84'),          # census refused
    (0x15ef120, b'\x0f\x87'),          # more than five soldiers
    (0x15ef128, b'\x0f\x84'),          # no soldier
    (0x15ef183, b'\x0f\x82'),          # cache banks alias
)
# B: `jne poison` after `cmp dword ptr [L],6` in apply_close
CLOSE_SITE, CLOSE_POISON, REFUSED = 0x15f48fb, 0x15f4cc5, 0x15f4777
CONTEXT = {
    0x15ef0c2: bytes.fromhex('833d002ad100000f852d020000'),          # cmp [G],0 ; jne poison (kept)
    GROWTH_POISON: bytes.fromhex('c705002ad1000e00000031c0c3'),      # G = 14 ; return false
    0x15f48dc: bytes.fromhex('e8af27ee fe'.replace(' ', '')),        # call 0x4d7090 (original Done)
    0x15f48f4: bytes.fromhex('833d0030d10006'),                      # cmp [L],6
    REFUSED: bytes.fromhex('ff053433d100c7050060d1000d000000'),      # inc [W+52] ; A = 13
    CLOSE_POISON: bytes.fromhex('c7050033d1000e000000'),             # W = 14
}


def _branch(site, opcode, target):
    return opcode + hotfix.rel32(site + 1, target)


def verify(raw):
    expected = dict(CONTEXT)
    for site, opcode in GROWTH:
        expected[site] = _branch(site, opcode, GROWTH_POISON)
    expected[CLOSE_SITE] = _branch(CLOSE_SITE, b'\x0f\x85', CLOSE_POISON)
    for address, data in expected.items():
        at = offset(raw, address, len(data))
        if raw[at:at + len(data)] != data:
            raise ValueError(f'Exact Recruits refusal instruction required at {address:#x}')


def source():
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global declined,close_check
# growth prepare: nothing was written to a native object; the state stays virgin
declined:
 xor eax,eax
 ret
# apply_close, cleanup state neither 4 nor 6: refuse only a provably untouched Host close
close_check:
 cmp dword ptr [{Q + 116:#x}],1
 jne {CLOSE_POISON:#x}
 cmp dword ptr [{L:#x}],0
 jne {CLOSE_POISON:#x}
 cmp dword ptr [{W:#x}],4
 jne {CLOSE_POISON:#x}
 mov eax,[{GAME:#x}]
 test eax,eax
 jz {CLOSE_POISON:#x}
 cmp dword ptr [eax+0x156],8
 jne {CLOSE_POISON:#x}
 mov eax,[eax+0x122]
 cmp eax,[{V + 8:#x}]
 jne {CLOSE_POISON:#x}
 mov dword ptr [{L + 124:#x}],0
 mov dword ptr [{W:#x}],3
 jmp {REFUSED:#x}
'''


def build(address):
    machine, labels = emitter.assemble(source(), address, 'declined')
    if len(machine) > hotfix.PAGE:
        raise ValueError('Bounded Recruits refusal safety page exceeded')
    return machine + bytes(hotfix.PAGE - len(machine)), labels


def plan(raw):
    verify(raw)
    machine, labels = build(hotfix.next_page_address(raw))
    patches = [(site, _branch(site, opcode, labels['declined'])) for site, opcode in GROWTH]
    patches.append((CLOSE_SITE, _branch(CLOSE_SITE, b'\x0f\x85', labels['close_check'])))
    return machine, patches


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)


# Literal constants (the launcher has no assembler); verified against the layer in the tests.
HOOK_SPANS = ((0x15ef0db, 6), (0x15ef10c, 6), (0x15ef120, 6), (0x15ef128, 6), (0x15ef183, 6), (0x15f48fb, 6))
