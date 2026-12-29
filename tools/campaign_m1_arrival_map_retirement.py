"""Release V1: the arrival that follows the first mission empties the world-map block too.

A New Campaign's first departure (Mission 1 -> Bunker Alpha, departure source 0) has its own copy of the completed-entry
retirement in the first-mission pairing page.  Its source-0 branch releases the pairing strings, marks the pairing done
and jumps to ``0x16058d7``, past the clears of the Bunker departure records.  Among them is the world-map block
(``0x15b2000``, 128 dwords), which the World Map after Mission 1 had bound to that mission's Client, World and tick.  It
stayed bound, so on the next World Map (after leaving Bunker Alpha) the scope check refused both games, the Guest's
record never left state 1 and the Host travelled on alone.  A Co-op Load empties the block, which hid the defect whenever
a Load was made after Mission 1's World Map (reproduced natively on 2026-12-22 in a campaign that was never loaded).

The jump now passes through one page that empties the block as the other arrivals do: no world map is open at a
completed arrival, whatever it is bound to.  There is deliberately no comparison of the bound Client with the current
one: Windows gives the replacement Client the old Client's address (``campaign_bunker_retire_fresh``).  A held provider
callback (``W+0x50`` = 2) is left alone, and its frame at ``W+512`` is outside the cleared range.  ``B``, ``R`` and the
predecessor record are not written by Mission 1's ending in a way any later reader depends on and are not touched, except
one word of the latter: ``0x1581028``, the latch with which the Guest closes its read-only World Map once when the Host has
left it (``campaign_native_intermission``, ``guest_map``).  The World Map after Mission 1 uses it.  The other Bunker arrivals
empty it with the whole record and an encounter's World Map re-arms it (``campaign_encounter_map_retirement``); after Mission 1
it stayed used, so the next World Map never closed on the Guest and both games stood on the loading picture when the Host
entered Freeport (native, 2026-12-23, never-loaded campaign; writing 0 there in the standing game closed the map at once and
the Guest went on to look for the Host's room, whose waiting time had run out by then).

The same branch also writes the first six characters of the room name, ``Co-op `` (``J+320``).  The name of the next room is
``Co-op `` and 32 hexadecimal digits; every arrival renews the digits (``campaign_runtime_bunker_entry``, ``next_room_hex``)
and builds the String, but only a Load wrote the six characters (``campaign_entry_reconnect``, ``latch``; the session reset
in front of every New and Load empties them), and Mission 1 pairs with the players' own room name.  In a never-loaded
campaign the text therefore began with a zero, the Host opened a room without a name and the Guest, which accepts only a name
of 38 characters, searched for 120 s and gave up (native, 2026-12-23, entry into Freeport: one room listed, 557 searches, no
match).
"""
from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_hotfix_layer as hotfix
from tools.campaign_session_lifecycle import offset

W = 0x15b2000                                       # campaign_map_updates data page
ROOM_TEXT = 0x1581dc0 + 320                        # campaign_entry_reconnect.DATA + 320: the next room's name, 'Co-op ' + 32 digits
GUEST_MAP_CLOSED = 0x1581028                        # campaign_native_intermission.DATA + 40: the Guest's one close of its World Map
SITE = 0x1605820                                    # jmp 0x16058d7: end of the source-0 branch
OLD = bytes.fromhex('e9b2000000')
CONTINUE = 0x16058d7                                # xor eax,eax ; mov edi,N ; the shared tail of the retirement
CONTEXT = {
    0x16057c2: bytes.fromhex('833db81f580100755a'),          # cmp [J+504],0 ; jne (every other departure)
    0x160580c: bytes.fromhex('c705001b580105000000'),        # mov [Z],5: the pairing is retired
    0x16058cb: bytes.fromhex('bf00205b01b980000000f3ab'),    # the Bunker departure's clear of the same block
    CONTINUE: bytes.fromhex('31c0bf001c5801b950000000f3ab'),
}


def verify(raw):
    for address, expected in ((SITE, OLD), *CONTEXT.items()):
        at = offset(raw, address, len(expected))
        if raw[at:at + len(expected)] != expected:
            raise ValueError(f'Exact first-mission retirement bytes required at {address:#x}')


def source():
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global retire_map
retire_map:
 mov dword ptr [{GUEST_MAP_CLOSED:#x}],0
 mov dword ptr [{ROOM_TEXT:#x}],0x6f2d6f43
 mov word ptr [{ROOM_TEXT + 4:#x}],0x2070
 cmp dword ptr [{W + 0x50:#x}],2
 je done
 xor eax,eax
 mov edi,{W:#x}
 mov ecx,128
 rep stosd
done:
 jmp {CONTINUE:#x}
'''


def build(address):
    machine, labels = emitter.assemble(source(), address, 'retire_map')
    if len(machine) > hotfix.PAGE:
        raise ValueError('Bounded first-mission map retirement page exceeded')
    return machine + bytes(hotfix.PAGE - len(machine)), labels


def plan(raw):
    verify(raw)
    machine, labels = build(hotfix.next_page_address(raw))
    return machine, [(SITE, b'\xe9' + hotfix.rel32(SITE, labels['retire_map']))]


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)


# Literal constant (the launcher has no assembler); verified against the layer in the tests.
HOOK_SPANS = ((SITE, len(OLD)),)
