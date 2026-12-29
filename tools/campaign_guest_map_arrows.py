"""Alpha 5 Checkpoint 3 PO-05: the Guest's arrow keys scroll its own world map.

Symptom (``ALPHA4_TRACKA_FIDELITY_REPORT.md``, M4 record): the Guest could scroll the co-op world map with the mouse at the screen edge
but not with the arrow keys.

Cause (stock ``BOS.exe`` read with the disassembler, the first-M1 map layer ``campaign_map_transition``, report "Root cause"):

* The map window's key-down handler is ``0x6b6650`` (``this`` in ECX, three stack arguments, ``ret 0xc``).  It looks the key up in a
  jump table (``0x6b68f8`` / ``0x6b6918``): codes ``0x18``, ``0x19``, ``0x1a``, ``0x1b`` call the four scroll-flag setters
  ``0x6bcfe0``, ``0x6bd000``, ``0x6bcfa0``, ``0x6bcfc0`` on the map widget (``[window+0x1f1]``) with 1 (flags ``+0x17c..0x17f`` and the
  sticky ``+0x180..0x183``, then the recompute ``0x6bd0c0``); Escape (``0x0b``) opens the map menu, ``0x4c`` is the Ctrl+L chooser and
  ``0x53`` the Alt+X test.  The key-up handler ``0x6b6970`` calls the same four setters with 0 and is not gated.
* ``campaign_map_transition`` hooks ``0x6b6650`` (``key``) and, while the Guest's map modal is its own (state 2, role 38, ECX equal to
  the modal's root window), counts the key and returns ``al = 1`` without running the stock handler, so that no Guest key can reach a
  map command (RN and ML rely on the Guest menu being inert).  The arrow keys were swallowed with the rest.

Change (one site, one page): the ``jmp key`` at ``0x6b6650`` (5 bytes, followed by two nops) is re-pointed to ``arrow_gate``.  When the
key code (low byte of the first argument) is ``0x18..0x1b`` the stock handler runs, exactly as for a Host or outside the modal: the
seven bytes ``push -1 ; push 0x7f2116`` displaced at the hook are replayed and control continues at ``0x6b6657``.  Every other key goes
on to the accepted ``key`` gate unchanged (Enter, Escape, Ctrl+L, Alt+X and the rest stay swallowed on the Guest).  Nothing is written.
The setters only touch the Guest's own map widget, so the Host's view does not move; the party marker still follows the Host.

No state words.  No assembler is imported by the launcher.
"""
from tools import campaign_hotfix_layer as hotfix
from tools.campaign_session_lifecycle import offset

SITE = 0x6b6650                               # the map window's key-down handler; hooked by campaign_map_transition (jmp key ; nop ; nop)
SITE_BYTES = 7                                # 5 bytes of jmp + the two nops that the original 7-byte entry left
STOCK_ENTRY = bytes.fromhex('6aff6816217f00')  # the stock entry: push -1 ; push 0x7f2116 (the SEH frame)
STOCK_NEXT = 0x6b6657                         # mov eax,fs:0 behind the displaced entry
GATE = 0x156048a                              # campaign_map_transition ``key``: the Guest's swallow gate
GATE_BYTES = bytes.fromhex('9c' '833d00105601' '02' '751d' '833d04105601' '26' '7514' '3b0d0c105601' '750c' 'ff0524105601' '9d' 'b001' 'c20c00')
ARROWS = (0x18, 0x19, 0x1a, 0x1b)             # the four arrow key codes of the handler's jump table
HOOK_SPANS = ((SITE, 5),)
# the stock handler's jump table around the arrow codes, proved by content: index = code - 11 ; table 0x6b6918 -> cases ; cases 0x6b68f8
TABLE = {0x6b6918 + 0x18 - 11: bytes([1, 2, 3, 4])}
CASES = {0x6b68f8: bytes.fromhex('d8686b00' 'ed666b00' 'ff666b00' 'c9666b00' 'db666b00')}
# the four arrow cases: mov ecx,[esi+0x1f1] ; push 1 ; call <setter> ; jmp 0x6b68e1
SETTERS = {0x6b66ed: 0x6bcfe0, 0x6b66ff: 0x6bd000, 0x6b66c9: 0x6bcfa0, 0x6b66db: 0x6bcfc0}


def verify(raw):
    """Prove by content the hook, the Guest gate behind it and the stock arrow cases; refuse an image that already holds this layer."""
    at = offset(raw, SITE, SITE_BYTES)
    if raw[at] != 0xe9 or raw[at + 5:at + 7] != b'\x90\x90' or hotfix.jump_target(raw, SITE) != GATE:
        raise ValueError(f'Exact Guest map key gate hook required at {SITE:#x}')
    at = offset(raw, GATE, len(GATE_BYTES))
    if raw[at:at + len(GATE_BYTES)] != GATE_BYTES:
        raise ValueError(f'Exact Guest map key gate required at {GATE:#x}')
    for address, expected in {**TABLE, **CASES}.items():
        at = offset(raw, address, len(expected))
        if raw[at:at + len(expected)] != expected:
            raise ValueError(f'Exact stock key table required at {address:#x}')
    for case, setter in SETTERS.items():
        at = offset(raw, case, 12)
        if raw[at:at + 7] != bytes.fromhex('8b8ef1010000' '6a') or raw[at + 6:at + 8] != b'\x6a\x01' or hotfix.jump_target(raw, case + 8) != setter:
            raise ValueError(f'Exact stock arrow case required at {case:#x}')
    at = offset(raw, STOCK_NEXT, 6)
    if raw[at:at + 6] != bytes.fromhex('64a100000000'):
        raise ValueError('Exact stock key handler body required')


def source():
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global arrow_gate
# The key-down handler's entry (ECX = the map window, [esp] = return address, [esp+4] = the key code).  EAX is free at the stock entry.
arrow_gate:
 movzx eax,byte ptr [esp+4]
 sub eax,{ARROWS[0]:#x}
 cmp eax,{len(ARROWS) - 1}
 ja gate                                 # not an arrow key: the accepted Guest gate decides (swallows on the Guest's own map modal)
 push -1                                 # the stock entry, replayed
 push 0x7f2116
 jmp {STOCK_NEXT:#x}
gate:
 jmp {GATE:#x}
'''


def build(address):
    from tools.campaign_freeport_debrief_patch import assemble
    machine, labels = assemble(source(), address, 'arrow_gate')
    if len(machine) > hotfix.PAGE:
        raise ValueError('Bounded Guest arrow page exceeded')
    return machine + bytes(hotfix.PAGE - len(machine)), labels


def plan(raw):
    verify(raw)
    machine, labels = build(hotfix.next_page_address(raw))
    return machine, [(SITE, b'\xe9' + hotfix.rel32(SITE, labels['arrow_gate']))]


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)
