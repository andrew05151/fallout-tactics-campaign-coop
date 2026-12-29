"""Alpha 4 layer (from the 2026-11-30 expansion investigation): the Guest's curtain shows the place the party is
standing on from its first paint, instead of the encounter artwork.

Human Beta 5 playtest (``poc/alpha4/expansion/SECTION4_GUEST_TRANSITION.md``): every one of the Guest's 10 curtain raises after a map departure
started with background 3 (the encounter picture, ``art_state 2``) and switched to the Bunker picture 8 to 12 seconds later,
2 to 4 seconds before the curtain dropped.  That is layer 13's documented rule: the Guest does not know the destination until
its lobby header is rebuilt (``J == 8``), so it paints ``PROVISIONAL = 3`` ("most map departures are encounters").  Since
direct Bunker entry (layer 57) most map departures in a Bunker-centred session are Bunker entries, so the guess is usually
wrong.  The Host is not affected (it paints its committed destination).

A location is entered with the party standing on its marker, and both games hold the party's map position (layer 58 already
remembers it each frame in ``SEEN_X/SEEN_Y`` and uses it for the final choice).  This layer re-points the single selection call
(``0x1641000``, layer 13's ``call select_art`` already re-pointed by layer 58) at a wrapper that runs the existing selection
and then, only while the choice is still provisional after a map departure: if the remembered position is on a known
location, the provisional background becomes that location's (Bunker Alpha: default; Freeport; Rock Falls; a later Bunker or
mission: layer 58's picture, by running the existing selection once more with the choice marked final for that call only).
The choice stays provisional, so layer 13 still replaces it with the real destination at ``J == 8`` or ``J == 9``: an
encounter that starts while the party stands on a marker shows the location picture for those seconds and then the encounter
picture, the mirror image of today's error and much rarer.  Off a marker the encounter picture is painted as before.

The box is 16 map units (a party that arrived stands within one unit of the marker; layer 58 uses 37, the mission radius,
for its own final match).  No new file, loader or art.
"""
import struct

from tools import campaign_alpha4_progression as progression
from tools import campaign_curtain_destination as destination
from tools import campaign_curtain_locations as locations
from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_hotfix_layer as hotfix
from tools import campaign_loading_curtain as curtain
from tools.campaign_session_lifecycle import offset

D = curtain.DATA
SITE = 0x1641000                                   # draw2: call select_art (re-pointed by layer 58 at its select_location)
DEST, DSTATE, FORCE = destination.DEST, destination.DSTATE, destination.FORCE
RAISE = D + curtain.O_RAISE
J_SOURCE = destination.J_SOURCE
SEEN_X, SEEN_Y = locations.SEEN_X, locations.SEEN_Y
G_RAISE, G_PICK = D + 0xfa0, D + 0xfa4             # zero-fill words no composed layer uses
NEAR = 16
# map stem -> background index of layer 13 (0 default/Bunker, 1 Freeport, 2 Rock Falls); layer 58 refines index 0 by position
ART = {'bunker01': 0, 'mission02': 1, 'mission03': 2,
       **{key: 0 for key, _, _ in locations.LOCATIONS}}
HOOK_SPANS = ((SITE, 5),)


def boxes():
    rows = []
    for stem, art in ART.items():
        x, y = progression.MARKER_POSITIONS[stem]
        rows.append((locations.bits(x - NEAR), locations.bits(x + NEAR + 1) - 1,
                     locations.bits(y - NEAR), locations.bits(y + NEAR + 1) - 1, art + 1))
    return rows


def source(previous):
    departures = ''.join(f' cmp eax,{value}\n je departed\n' for value in locations.MAP_SOURCES)
    table = ''.join(' .long ' + ', '.join(str(v) for v in row) + '\n' for row in boxes())
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global select_guest,classify
# Called where layer 13 called select_art: every register and the flags are preserved.
select_guest:
 call {previous:#x}
 pushfd
 pushad
 cmp dword ptr [{DSTATE:#x}],2
 jne done
 mov eax,[{J_SOURCE:#x}]
{departures} jmp done
departed:
 mov eax,[{RAISE:#x}]
 cmp eax,[{G_RAISE:#x}]
 je decided
 mov [{G_RAISE:#x}],eax
 call classify
 mov [{G_PICK:#x}],eax
decided:
 mov eax,[{G_PICK:#x}]
 test eax,eax
 jz done
 dec eax
 cmp eax,[{DEST:#x}]
 je same
 mov [{DEST:#x}],eax
 mov dword ptr [{FORCE:#x}],1
same:
 mov dword ptr [{DSTATE:#x}],1                 # final for this one selection only: the location layer may pick its picture
 call {previous:#x}
 mov dword ptr [{DSTATE:#x}],2                 # still provisional: layer 13 refines it at J 8 / J 9
done:
 popad
 popfd
 ret
# EAX = background index + 1 of the location under the remembered party position, or 0.
classify:
 mov ecx,[{SEEN_X:#x}]
 mov edx,[{SEEN_Y:#x}]
 mov esi,offset table
next:
 cmp dword ptr [esi+16],0
 je none
 cmp ecx,[esi]
 jl skip
 cmp ecx,[esi+4]
 jg skip
 cmp edx,[esi+8]
 jl skip
 cmp edx,[esi+12]
 jg skip
 mov eax,[esi+16]
 ret
skip:
 add esi,20
 jmp next
none:
 xor eax,eax
 ret
table:
{table} .long 0, 0, 0, 0, 0
'''


def verify(raw):
    at = offset(raw, SITE, 5)
    if raw[at] != 0xe8:
        raise ValueError('Exact selection call required at draw2')
    at = offset(raw, SITE + 5, 7)
    if raw[at:at + 7] != bytes.fromhex('9c833dd0005401'):         # pushfd ; cmp dword ptr [BAD_ORIG],...
        raise ValueError('Exact draw2 continuation required')
    return hotfix.jump_target(raw, SITE)


def build(address, previous):
    machine, labels = emitter.assemble(source(previous), address, 'select_guest')
    if len(machine) > hotfix.PAGE:
        raise ValueError('Bounded page exceeded')
    return machine + bytes(hotfix.PAGE - len(machine)), labels


def plan(raw):
    previous = verify(raw)
    machine, labels = build(hotfix.next_page_address(raw), previous)
    return machine, [(SITE, b'\xe8' + hotfix.rel32(SITE, labels['select_guest']))]


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)
