"""Release V1: an abandoned co-op New Campaign does not leave its campaign loaded for the next Load or Join.

Co-op NEW CAMPAIGN runs the stock single-player New handler (``campaign_new_campaign_screen``), which loads the original campaign before
the character selection.  BACK there, or cancelling the Host dialog or the lobby, leaves it loaded.  Every co-op Load substitution demands
an empty campaign database (``[campaign+0x1cd] == [campaign+0x1d1]``), so the next LOAD CAMPAIGN failed with "Failed to initialize
mission", and a later join would have found a database its first-mission seed leaves alone.

The place is the start of a player's co-op LOAD and JOIN from the co-op submenu: after the session lifecycle reset accepted the action,
which it does only with no game running.  A filled database is then emptied with the stock routine ``0x69c9b0``, the one the game itself
runs when a Load fails.  NEW CAMPAIGN is not touched (the Host uses the database its character selection loaded), nor are the automatic
rejoin of a Guest (it does not pass the reset), the in-game Load, or single player.
"""
from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_hotfix_layer as hotfix
from tools.campaign_session_lifecycle import offset

CAMPAIGN, CLEAR = 0x8bdd2c, 0x69c9b0
RESET = 0x160613d                                   # campaign_session_lifecycle: reset (EDX = 2 Load, 3 Join), EAX = accepted
JOIN_CALL, LOAD_CALL = 0x160608f, 0x16060ce
KINDS = {JOIN_CALL: 3, LOAD_CALL: 2}
HOOK_SPANS = ((JOIN_CALL, 5), (LOAD_CALL, 5))


def verify(raw):
    for site, kind in KINDS.items():
        expected = b'\xba' + kind.to_bytes(4, 'little') + b'\xe8' + hotfix.rel32(site, RESET)      # mov edx,kind ; call reset
        at = offset(raw, site - 5, len(expected))
        if raw[at:at + len(expected)] != expected:
            raise ValueError(f'Exact session lifecycle reset call required at {site:#x}')
    if raw[offset(raw, CLEAR, 2):][:2] != bytes.fromhex('6aff'):
        raise ValueError('Exact stock campaign clear routine required')


def source():
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global accepted
# In place of the lifecycle reset: EDX = the kind, ECX = the menu.  The caller restores every register but EAX, which it tests.
accepted:
 call {RESET:#x}
 test eax,eax
 jz done
 mov ecx,[{CAMPAIGN:#x}]
 test ecx,ecx
 jz yes
 mov eax,[ecx+0x1cd]
 cmp eax,[ecx+0x1d1]
 je yes
 call {CLEAR:#x}
yes:
 mov eax,1
done:
 ret
'''


def build(address):
    machine, labels = emitter.assemble(source(), address, 'accepted')
    if len(machine) > hotfix.PAGE:
        raise ValueError('Bounded abandoned-New page exceeded')
    return machine + bytes(hotfix.PAGE - len(machine)), labels


def plan(raw):
    verify(raw)
    machine, labels = build(hotfix.next_page_address(raw))
    return machine, [(site, b'\xe8' + hotfix.rel32(site, labels['accepted'])) for site in KINDS]


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)
