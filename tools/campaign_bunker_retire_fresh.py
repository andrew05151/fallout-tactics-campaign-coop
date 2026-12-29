"""Alpha 3.2 layer 14: a Bunker entry completes even when Windows hands the replacement Client the old Client's address.

Nov 24 playtest (Hotfix 3 build, ``poc/alpha32/PLAYTEST3_TRIAGE.md``, Opus report F): after an automatic map -> Bunker Join the Guest curtain stayed up for
214 s although the Guest world, the paired members and the audio were all live.  The reconnect state ``J`` stuck at 9 because the shared completed-entry
retirement (``retire_completed_entry``, live copy at ``0x15ed6d8``; for a Bunker target on a Guest it is reached through the warm-Bunker
``retire_source`` at ``0x162804f``) refuses while the departure handoff receipt's Client (``B+12 = [0x15a300c]``) equals the current Client
(``F+16 = [0xd0e010]``).  The test was meant to prove "the Client was replaced", but a Windows Guest's Client object is allocated at the SAME address
after every Join (424492800 in all nine automatic Joins of the session, ``old_client == new_client`` from the second entry on), so the receipt was never
retired, ``J`` never left 9 and the raise rule (``J`` in 3..10) kept the curtain up.  Wine pairs bind a different Client each time, which is why no
native test reproduced it.  Entries whose target is not the Bunker (random encounter, T01, M3) skip that test and always worked.

This layer replaces the 17 bytes ``mov eax,[B+12]; cmp eax,[F+16]; je no`` with a jump to a page that keeps the original rule for distinct pointers and,
for equal pointers only, asks for a LOGICAL freshness witness instead of an address comparison: the bound replacement receipt must exist
(``J+488 == 1``) and its epoch (``J+384``, the copy of the delivery's ``Q+24`` made by ``bind_new_receipt``) must be the successor of the epoch the
session was latched with (``J+16``, not yet advanced).  ``new_binding`` already required exactly that plus a fresh nonce, a fresh package digest and the
same Host PID word before ``J`` could reach 9 or 10; every world, readiness and context check of ``mission_entered`` is untouched, so a load that is genuinely
incomplete still stalls and still reaches the watchdog card.  Nothing here is a timer.  The same site serves the Host and sources 2, 3 and 4.
"""
from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_hotfix_layer as hotfix
from tools import campaign_loading_curtain as curtain
from tools.campaign_session_lifecycle import offset

J = curtain.J                                   # 0x1581dc0
J_EPOCH, J_NEW_EPOCH, J_BOUND = J + 16, J + 384, J + 488
B_CLIENT, F_CLIENT = 0x15a300c, 0xd0e010
SITE = 0x15ed7c7
OLD = bytes.fromhex('a10c305a013b0510e0d0000f843ef1ffff')     # mov eax,[0x15a300c] ; cmp eax,[0xd0e010] ; je 0x15ec916
NO = 0x15ec916                                  # shared "not retired" exit (xor eax,eax ; ret)
CONTINUE = 0x15ed7d8                            # cmp [0x15b2050],2 ... then the clears
CONTEXT = {
    0x15ed7d8: bytes.fromhex('833d50205b0102'),                 # cmp dword ptr [0x15b2050],2
    0x15ec916: bytes.fromhex('31c0c3'),                         # no: xor eax,eax ; ret
    0x15ed7e5: bytes.fromhex('31c0bf00305a01b920000000'),       # the clear of the handoff receipt B
    0x15ed831: bytes.fromhex('b801000000c3'),                   # mov eax,1 ; ret
}


def verify(raw):
    for address, expected in ((SITE, OLD), *CONTEXT.items()):
        at = offset(raw, address, len(expected))
        if raw[at:at + len(expected)] != expected:
            raise ValueError(f'Exact live completed-entry retirement bytes required at {address:#x}')


def source():
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global fresh
fresh:
 mov eax,[{B_CLIENT:#x}]
 cmp eax,[{F_CLIENT:#x}]
 jne {CONTINUE:#x}
 cmp dword ptr [{J_BOUND:#x}],1
 jne {NO:#x}
 mov eax,[{J_EPOCH:#x}]
 cmp eax,-1
 je {NO:#x}
 inc eax
 cmp eax,[{J_NEW_EPOCH:#x}]
 jne {NO:#x}
 jmp {CONTINUE:#x}
'''


def build(address):
    machine, labels = emitter.assemble(source(), address, 'fresh')
    if len(machine) > hotfix.PAGE:
        raise ValueError('Bounded retirement page exceeded')
    return machine + bytes(hotfix.PAGE - len(machine)), labels


def plan(raw):
    verify(raw)
    machine, labels = build(hotfix.next_page_address(raw))
    return machine, [(SITE, b'\xe9' + hotfix.rel32(SITE, labels['fresh']) + b'\x90' * (len(OLD) - 5))]


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)


# Literal constant (the launcher has no assembler); verified against the layer in the tests.
HOOK_SPANS = ((SITE, len(OLD)),)
