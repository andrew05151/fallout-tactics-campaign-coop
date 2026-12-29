"""Alpha 04 hotfix: a completed arrival spends the departure's transition records, whatever the destination is.

First human Internet playtest (2026-12-06, ``se4`` image ``3447412e``, Bunker Beta -> Mission 4 -> map), reproduced natively on Wine with the
owner's own Bunker Beta autosave (``poc/alpha4/ALPHA4_HUMAN_PLAYTEST_FINDINGS.md``).

The shared completed-entry retirement (``retire_completed_entry``, live copy ``0x15ed6d8``, only caller ``0x15ed23b``) clears the departure
handoff record ``B`` (``0x15a3000``) only when the destination is a Bunker (``0x15ed765``), and never clears the parked-entry deadline clock (``0x15a3284`` start, ``0x15a3288`` armed).  A mission reached by leaving a Bunker therefore
ran with the departure's leftovers, with two separate effects at its ending:

* Guest: the paired ending (layer 85) restarts the Guest's held ``End Mission`` only while ``B`` reads 0.  The old state 6 read as "already
  started", so the Guest stayed in the finished mission although the Host's ``ENDED`` had arrived (received 1, held 1, timer arms 0).
* Host: the 90 s deadline of the next destination found the clock armed by the earlier wait and reported "Mission entry timed out" (entry
  state 13, error 8) a few seconds after the map choice.

Clearing only ``B`` and the clock was not enough (first candidate ``8ed31967``, same route): both games reached the world map, but on the
way back into the Bunker the Guest's departure record stayed 3 and both waited for ever.  A Bunker arrival also retires the mission lease
(``0x1581100``, 256 dwords), its predecessor (``0x1581000``, 51 dwords) and the world-map block (``0x15b2000``, 128 dwords); a mission
arrival left all three, and a player Load, which recovered the playtest, clears them.

Every test of the ending until then loaded the mission directly, so none of this state existed.

The layer joins the retirement's success tail (``0x15ed817``, reached by every successful arrival on both roles).  It unarms the clock, and
if ``B`` still reads 6 (a completed departure that the Bunker-only branch did not retire) it zeroes the same four blocks with the same
guards as that branch: an active lease (``R`` not 0 or 3) or a held provider callback (``W+0x50`` 2) is never reset.  The committed
destination ``0x15a3280`` is left (own readers, every departure rewrites it).  A Bunker arrival has already cleared ``B`` when it gets
here, so only the clock changes for it.
"""
from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_hotfix_layer as hotfix
from tools.campaign_session_lifecycle import offset

B, DEADLINE_ARMED = 0x15a3000, 0x15a3288
R, PRIOR, W = 0x1581100, 0x1581000, 0x15b2000        # mission lease, its predecessor, world-map block
ENTRY = 0x1581c00                                   # entry-load receipt: the first record the retirement tail clears
SITE = 0x15ed817                                    # xor eax,eax ; mov edi,0x1581c00
OLD = bytes.fromhex('31c0bf001c5801')
CONTINUE = SITE + len(OLD)                          # mov ecx,0x50 ; rep stosd ; ...
CONTEXT = {
    0x15ed765: bytes.fromhex('833dbc1f5801010f85a5000000'),    # cmp [J+508],1 ; jne SITE (every non-Bunker destination)
    CONTINUE: bytes.fromhex('b950000000f3ab'),
    0x15ed831: bytes.fromhex('b801000000c3'),                  # mov eax,1 ; ret
    0x15ed23b: bytes.fromhex('e898040000'),                    # the retirement's only call
    0x15ed7e5: bytes.fromhex('31c0bf00305a01b920000000f3abbf00115801b900010000f3abbf00105801b933000000f3abbf00205b01b980000000f3ab'),    # the Bunker branch's four blocks
}


def verify(raw):
    for address, expected in ((SITE, OLD), *CONTEXT.items()):
        at = offset(raw, address, len(expected))
        if raw[at:at + len(expected)] != expected:
            raise ValueError(f'Exact live completed-entry retirement bytes required at {address:#x}')


def source():
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global retire
retire:
 mov dword ptr [{DEADLINE_ARMED:#x}],0
 cmp dword ptr [{B:#x}],6
 jne resume
 cmp dword ptr [{R:#x}],0
 je lease_retired
 cmp dword ptr [{R:#x}],3
 jne resume
lease_retired:
 cmp dword ptr [{W + 0x50:#x}],2
 je resume
 xor eax,eax
 mov edi,{B:#x}
 mov ecx,32
 rep stosd
 mov edi,{R:#x}
 mov ecx,256
 rep stosd
 mov edi,{PRIOR:#x}
 mov ecx,51
 rep stosd
 mov edi,{W:#x}
 mov ecx,128
 rep stosd
resume:
 xor eax,eax
 mov edi,{ENTRY:#x}
 jmp {CONTINUE:#x}
'''


def build(address):
    machine, labels = emitter.assemble(source(), address, 'retire')
    if len(machine) > hotfix.PAGE:
        raise ValueError('Bounded arrival retirement page exceeded')
    return machine + bytes(hotfix.PAGE - len(machine)), labels


def plan(raw):
    verify(raw)
    machine, labels = build(hotfix.next_page_address(raw))
    return machine, [(SITE, b'\xe9' + hotfix.rel32(SITE, labels['retire']) + b'\x90' * (len(OLD) - 5))]


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)


# Literal constant (the launcher has no assembler); verified against the layer in the tests.
HOOK_SPANS = ((SITE, len(OLD)),)
