"""Alpha 4 layer 57: a Bunker is entered straight from a Bunker departure or a cold-loaded world map (requirement 69).

Until this layer the co-op entry chain admitted a Bunker only on the return from an encounter (reconnect source 4): after
leaving a Bunker, or after loading a world-map save, a click on any Bunker answered "destination is unavailable".  The
original lets the party enter any open Bunker from the map.  Six accepted instructions restricted the Bunker route to
encounter returns; each is widened here, and only to the two other departures the shared map gate already admits (Bunker
departure, campaign context 1; cold-loaded map, context 0):

* A ``0x16335b4`` Host click: Bunker locations are also recognised in contexts 1 and 0.  The same instruction records the
  direct origin (the departing World in ``B+0x290``), or clears it for an encounter return.
* B ``0x1627000`` Host parked Bunker lease: the warm route also accepts source 1 when the committed destination is the
  Bunker and the direct origin names the departing World.
* C ``0x1627116`` the lease's map-writer frame: a direct origin has no encounter map write; its immutable departure
  record (checked by the launcher against the committed digest) takes that frame's place.  An encounter return still
  requires the writer frame byte for byte.
* D ``0x162800a`` Guest lobby: a delivered Bunker lobby is also accepted by a Guest whose departure source is 1.
* E ``0x162804f`` completed-entry retirement: source 1 entering a Bunker (target 1) retires like an encounter return.
* F ``0x16313f6`` cold-map Host resume: the committed destination range starts at 1 (the Bunker), not 2.

The Host's choice reaches the Guest as before: through the delivered lobby, which the Guest accepts only when it matches
one of the destinations its own departure admits.  Single player and competitive multiplayer never reach these pages.
"""
from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_hotfix_layer as hotfix
from tools.campaign_session_lifecycle import offset

CONTEXT_WORD = 0xd02000
TERMINAL = 0x15a3000                       # Host departure receipt B
WORLD = TERMINAL + 4                       # B+4: the departing World
COMMITTED = TERMINAL + 0x280               # committed destination chosen at the click
DIRECT = TERMINAL + 0x290                  # new: departing World of a direct Bunker entry, else 0 (unused before)
J = 0x1581dc0
SOURCE, TARGET = J + 504, J + 508
WRITER = 0x15a8600

CLICK_SITE, CLICK_SIZE, CLICK_PASS, CLICK_STORY = 0x16335b4, 13, 0x16335c1, 0x160d54c
LEASE_SITE, LEASE_SIZE, LEASE_WARM, LEASE_OTHER = 0x1627000, 9, 0x1627015, 0x1627009
WRITER_SITE, WRITER_SIZE, WRITER_BACK, WRITER_ACCEPT = 0x1627116, 7, 0x162711d, 0x16272e5
GUEST_SITE, GUEST_SIZE, GUEST_PASS, GUEST_OTHER = 0x162800a, 9, 0x1628013, 0x1628045
RETIRE_SITE, RETIRE_SIZE, RETIRE_ENCOUNTER, RETIRE_OTHER = 0x162804f, 9, 0x1628064, 0x1628058
COLD_SITE, COLD_IMMEDIATE = 0x16313f6, 0x16313fc
SITES = (   # site, size, label, the exact accepted bytes
    (CLICK_SITE, CLICK_SIZE, 'click', bytes.fromhex('833d0020d000040f858b9ffdff')),
    (LEASE_SITE, LEASE_SIZE, 'lease', bytes.fromhex('833db81f580104740c')),
    (WRITER_SITE, WRITER_SIZE, 'writer', bytes.fromhex('833d00865a0103')),
    (GUEST_SITE, GUEST_SIZE, 'guest', bytes.fromhex('833db81f5801047532')),
    (RETIRE_SITE, RETIRE_SIZE, 'retire', bytes.fromhex('833db81f580104740c')),
)
COLD_OLD, COLD_NEW = b'\x02', b'\x01'
CONTEXT = (
    (CLICK_PASS, bytes.fromhex('817d2456a76b00')),                 # the marker caller test after the click context
    (LEASE_OTHER, bytes.fromhex('833db81f580103' 'e92146fcff')),
    (WRITER_BACK, bytes.fromhex('752da104865a01')),
    (WRITER_ACCEPT, bytes.fromhex('b801000000c3')),
    (GUEST_PASS, bytes.fromhex('833dc41d580102' '7529')),
    (RETIRE_OTHER, bytes.fromhex('833db81f580102' 'e93857fcff')),
    (COLD_SITE, bytes.fromhex('833d80325a0102' '7261' '833d80325a0104')),
)
# Literal constant (the launcher has no assembler); verified against the layer in the tests.
HOOK_SPANS = tuple((site, size) for site, size, _, _ in SITES) + ((COLD_IMMEDIATE, 1),)


def verify(raw):
    for site, size, label, old in SITES:
        at = offset(raw, site, size)
        if raw[at:at + size] != old:
            raise ValueError(f'Exact Bunker {label} instruction required at {site:#x}')   # refuses a second application
    for address, expected in CONTEXT:
        at = offset(raw, address, len(expected))
        if raw[at:at + len(expected)] != expected:
            raise ValueError(f'Exact native Bunker route context required at {address:#x}')


def source():
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global click,lease,writer,guest,retire
# A.  EAX is dead on both continuations (each reloads it).
click:
 cmp dword ptr [{CONTEXT_WORD:#x}],4
 je click_encounter
 cmp dword ptr [{CONTEXT_WORD:#x}],1
 je click_direct
 cmp dword ptr [{CONTEXT_WORD:#x}],0
 je click_direct
 jmp {CLICK_STORY:#x}
click_direct:
 mov eax,[{WORLD:#x}]
 mov [{DIRECT:#x}],eax
 jmp {CLICK_PASS:#x}
click_encounter:
 mov dword ptr [{DIRECT:#x}],0
 jmp {CLICK_PASS:#x}

# ZF = 1 exactly when a direct Bunker origin names the departing World.  Preserves every register.
direct_origin:
 push eax
 mov eax,[{DIRECT:#x}]
 test eax,eax
 jz direct_no
 cmp eax,[{WORLD:#x}]
 pop eax
 ret
direct_no:
 inc eax
 pop eax
 ret

# B.
lease:
 cmp dword ptr [{SOURCE:#x}],4
 je {LEASE_WARM:#x}
 cmp dword ptr [{SOURCE:#x}],1
 jne lease_other
 cmp dword ptr [{COMMITTED:#x}],1
 jne lease_other
 call direct_origin
 je {LEASE_WARM:#x}
lease_other:
 jmp {LEASE_OTHER:#x}

# C.  The warm origin has already required Host role, committed Bunker and a completed departure export.
writer:
 call direct_origin
 je {WRITER_ACCEPT:#x}
 cmp dword ptr [{WRITER:#x}],3
 jmp {WRITER_BACK:#x}

# D.
guest:
 cmp dword ptr [{SOURCE:#x}],4
 je {GUEST_PASS:#x}
 cmp dword ptr [{SOURCE:#x}],1
 je {GUEST_PASS:#x}
 jmp {GUEST_OTHER:#x}

# E.
retire:
 cmp dword ptr [{SOURCE:#x}],4
 je {RETIRE_ENCOUNTER:#x}
 cmp dword ptr [{SOURCE:#x}],1
 jne retire_other
 cmp dword ptr [{TARGET:#x}],1
 je {RETIRE_ENCOUNTER:#x}
retire_other:
 jmp {RETIRE_OTHER:#x}
'''


def build(address):
    machine, labels = emitter.assemble(source(), address, 'click')
    if len(machine) > hotfix.PAGE:
        raise ValueError('Bounded direct Bunker page exceeded')
    return machine + bytes(hotfix.PAGE - len(machine)), labels


def plan(raw):
    verify(raw)
    machine, labels = build(hotfix.next_page_address(raw))
    patches = [(site, b'\xe9' + hotfix.rel32(site, labels[label]) + b'\x90' * (size - 5))
               for site, size, label, _ in SITES]
    patches.append((COLD_IMMEDIATE, COLD_NEW))
    return machine, patches


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)
