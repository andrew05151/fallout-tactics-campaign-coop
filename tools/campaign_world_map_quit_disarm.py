"""Alpha 04 Hotfix 4: "Exit to Main" on the world map ends the pending departure.

Leaving a map arms the Host's transition record (``campaign_entry_reconnect``, state 2) before the world map is shown.
Travelling on, entering a place or accepting an encounter returns the map's modal result 4 and the transition carries
on.  "Exit to Main" returns 16: the campaign is over for this session, but the record stayed armed.  The next time the
Host chose anything in the co-op menu, the loading curtain took it for the rest of that departure and covered the menu
for good ("Saving and preparing the next area"); the game had to be killed.  The Guest, meanwhile, waited for a room
that could not be completed.  Reproduced on the Wine pair with the Hotfix 4 development build (map record result 16,
reconnect state 2; ``poc/alpha4/ALPHA4_HOTFIX4_REPORT.md``).

Every presenter of the world map stores the modal result with the same instruction.  After it, a result of 16 on the
Host with a departure still pending now clears the reconnect state.  The next New, Load or Join already clears the rest
of the departure records (``campaign_session_lifecycle``).  Result 4, the Guest's map, and every other reconnect state
are untouched.
"""
from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_hotfix_layer as hotfix
from tools.campaign_session_lifecycle import offset

MAP_RECORD = 0x1561000                            # campaign_map_transition.DATA: +4 role of the presenter, +20 result
RESULT = MAP_RECORD + 20
ROLE = MAP_RECORD + 4
RECONNECT = 0x1581dc0                             # campaign_entry_reconnect.DATA: +0 state, 2 = departure pending
HOST, QUIT, PENDING = 1, 16, 2
# One per presenter: mission end, Bunker departure, the three later presenters, and the cold-loaded map.
SITES = (0x156034f, 0x15a095b, 0x15cba94, 0x15dda94, 0x161aa89, 0x162c535)
DO_MODAL = bytes.fromhex('ff522c')                # call dword ptr [edx+0x2c]
OLD = bytes.fromhex('a314105601')                 # mov [RESULT],eax


def verify(raw):
    for site in SITES:
        at = offset(raw, site - len(DO_MODAL), len(DO_MODAL) + len(OLD))
        if raw[at:at + len(DO_MODAL) + len(OLD)] != DO_MODAL + OLD:
            raise ValueError(f'Exact world map modal return required at {site:#x}')


def source():
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global returned
# EAX = the world map's modal result.  Takes the place of "mov [RESULT],eax"; every register and flag is preserved.
returned:
 mov dword ptr [{RESULT:#x}],eax
 pushfd
 cmp eax,{QUIT}
 jne done
 cmp dword ptr [{ROLE:#x}],{HOST}
 jne done
 cmp dword ptr [{RECONNECT:#x}],{PENDING}
 jne done
 mov dword ptr [{RECONNECT:#x}],0
done:
 popfd
 ret
'''


def build(address):
    machine, labels = emitter.assemble(source(), address, 'returned')
    if len(machine) > hotfix.PAGE:
        raise ValueError('Bounded world map quit page exceeded')
    return machine + bytes(hotfix.PAGE - len(machine)), labels


def plan(raw):
    verify(raw)
    address = hotfix.next_page_address(raw)
    machine, labels = build(address)
    return machine, [(site, b'\xe8' + hotfix.rel32(site, labels['returned'])) for site in SITES]


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)


# Literal constants (the launcher has no assembler); verified against the layer in the tests.
HOOK_SPANS = tuple((site, 5) for site in SITES)
