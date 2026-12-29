"""Alpha 3.2 layer 16: a click on the party's own marker at an empty world-map point does nothing in co-op instead of raising a refusal dialog.

Nov 24 playtest (Opus report G, ``poc/alpha32/opus/G_REPORT.md``): the Host stopped at an arbitrary empty point of the world map and clicked the triangular marker of
the party's own position.  Stock single player handles that click in the map mouse handler (``0x6ba2a0`` -> ``0x6ba32d``) by calling ``0x6ba580``, which scans the
locations (``mgr+0x1cd..+0x1d1``); with none under the party it appends ``"empty_landscape"``, takes the terrain landscape path from ``0x6bab20`` and calls
``0x6b6580(path, mode 2)`` (return ``0x6ba6d4``), i.e. stock ENTERS an empty local landscape.  A co-op map cannot admit that destination (``map_selection`` admits mode 2
only for the generated-encounter return ``0x6bce1d``), so the click ended in ``map_refuse`` -> "This destination is unavailable for the current co-op transition"
(the 03:45:11Z record: ``reason 4, requested_mode 2``).  The refusal itself was harmless, but the dialog raised the curtain's refusal latch (layer 15) and the click went
through the co-op selection bookkeeping for a destination that can never be admitted.

This layer replaces the 6-byte ``mov ecx,[0x82ea44]`` that starts the "no location found" branch (``0x6ba657``) with a jump to a stub: when the co-op mode word is 1,
the world-map modal record ``[0x1561000]`` is 2 (the modal is running) and the handler's receiver ``[ebp+0x14]`` is the co-op map root ``[0x156100c]``, the handler
returns through its own epilogue (``0x6ba6ef``) before anything is appended, selected or refused; every other case (single player, original Multiplayer, a location under
the party, any other map object) continues at the stock instruction unchanged.  Location clicks and every admission check are untouched.  The stack is consistent at the
jump: there are no pushes between ``0x6ba5fe`` and ``0x6ba657`` and the SEH state word is already -1 from ``0x6ba5e3``.
"""
from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_hotfix_layer as hotfix
from tools.campaign_session_lifecycle import offset

COOP = 0x948000
A = 0x1561000                                   # world-map modal record: [A] == 2 while the modal runs
A_ROOT = A + 12                                 # the co-op map root
SITE = 0x6ba657
OLD = bytes.fromhex('8b0d44ea8200')             # mov ecx,[0x82ea44]
STOCK_NEXT = 0x6ba65d                           # push ecx (stock continuation)
EPILOGUE = 0x6ba6ef                             # mov ecx,[esp+0x18] ; pop edi/esi/ebp/ebx ; restore SEH ; ret
CONTEXT = {
    0x6ba612: bytes.fromhex('7443'),            # je 0x6ba657 (no locations at all)
    0x6ba655: bytes.fromhex('75bd'),            # jne loop ; falls through to 0x6ba657
    0x6ba65d: bytes.fromhex('5168e4ec8a00'),    # push ecx ; push 0x8aece4
    0x6ba6ef: bytes.fromhex('8b4c2418'),        # mov ecx,[esp+0x18]
}


def verify(raw):
    for address, expected in ((SITE, OLD), *CONTEXT.items()):
        at = offset(raw, address, len(expected))
        if raw[at:at + len(expected)] != expected:
            raise ValueError(f'Exact stock world-map click handler bytes required at {address:#x}')


def source():
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global marker
marker:
 cmp dword ptr [{COOP:#x}],1
 jne stock
 cmp dword ptr [{A:#x}],2
 jne stock
 mov eax,[ebp+0x14]
 cmp eax,[{A_ROOT:#x}]
 jne stock
 jmp {EPILOGUE:#x}
stock:
 mov ecx,[0x82ea44]
 jmp {STOCK_NEXT:#x}
'''


def build(address):
    machine, labels = emitter.assemble(source(), address, 'marker')
    if len(machine) > hotfix.PAGE:
        raise ValueError('Bounded marker-click page exceeded')
    return machine + bytes(hotfix.PAGE - len(machine)), labels


def plan(raw):
    verify(raw)
    machine, labels = build(hotfix.next_page_address(raw))
    return machine, [(SITE, b'\xe9' + hotfix.rel32(SITE, labels['marker']) + b'\x90' * (len(OLD) - 5))]


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)


# Literal constant (the launcher has no assembler); verified against the layer in the tests.
HOOK_SPANS = ((SITE, len(OLD)),)
