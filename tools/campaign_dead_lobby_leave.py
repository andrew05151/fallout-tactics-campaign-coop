"""Alpha 3.2 layer 19: in the dead post-defeat lobby, Ready / Start leaves to the Main Menu instead of doing nothing.

Nov 24 playtest (Opus report H1, ``poc/alpha32/opus/H_REPORT.md``): after a defeat in M3 stock returns both players to the multiplayer Game Setup lobby (World destructor, ``0x637720`` ->
NETWORK CONFIGURATION and WGameSetup), but the co-op delivery record ``Q`` has been reset while the Host's ``coop_load_host`` state is still 3 (Guest intent 3).  ``campaign_load_delivery``
therefore still hooks Start (``0x484850``) and Ready (``0x484ae0``), its ``permit`` finds no matching delivery and ``permit_no`` swallows the button (``button_blocks`` 0 -> 1 at 04:15:15Z Host,
7 -> 8 Guest) while Team shows Auto-Select (the lobby header was not re-qualified).  Nothing in that lobby can proceed, and the players had to Leave Game, rebuild the Main Menu, Co-op ->
Load / Join again (every one of eight defeat cycles).

The dead lobby is recognisable without touching any working flow: in a normal Co-op Load / New Campaign / Join lobby the campaign manager's mode (``[[0x8bdd2c]+0x14]``) is 0 (the logs show
``change_campaign`` 0/0 whenever a fresh lobby is up), and during every automatic transition the reconnect state ``J`` is 2 or more; after a defeat the mode is still 1 (the mission is still the
current campaign state until the players leave) and ``J`` is still 1 (it only drops to 0 after Leave, 04:15:23Z).  This layer re-routes the shared swallow exit of the Start / Ready stubs
(``button_blocked`` at ``0xd1efd5``: ``popad; popfd; ret 4``): when the co-op mode word is 1, ``ECX`` is a WGameSetup (vtable ``0x802e78``), the campaign mode is non-zero and ``J <= 1`` it
runs the native Leave Game body (``0x4849f0``: ``mov eax,[ecx]; push 0x10; call [eax+0x34]; ret 4``, the Leave button's own click callback, so it takes one stack argument) and then returns
as before.  Every other case is the original ``popad; popfd; ret 4``.  Because it only changes what an already-swallowed click does, it cannot affect a Ready / Start that is permitted.
Limitation: it is player-initiated (the first Ready or Start press leaves that player's lobby; the players are no longer stuck, but it is not an automatic return).
"""
from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_hotfix_layer as hotfix
from tools import campaign_loading_curtain as curtain
from tools.campaign_session_lifecycle import offset

COOP = 0x948000
J = curtain.J
MANAGER = 0x8bdd2c
LOBBY_VTABLE = 0x802e78
LEAVE_GAME = 0x4849f0
SITE = 0xd1efd5
OLD = bytes.fromhex('619dc20400')                          # popad ; popfd ; ret 4
CONTEXT = {
    LEAVE_GAME: bytes.fromhex('8b016a10ff5034c20400'),     # mov eax,[ecx] ; push 0x10 ; call [eax+0x34] ; ret 4
    0xd1efc0: bytes.fromhex('85c07411619d'),               # (ready stub) test eax,eax ; je button_blocked ; popad ; popfd
}


def verify(raw):
    for address, expected in ((SITE, OLD), *CONTEXT.items()):
        at = offset(raw, address, len(expected))
        if raw[at:at + len(expected)] != expected:
            raise ValueError(f'Exact live Start/Ready swallow exit bytes required at {address:#x}')


def source():
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global blocked
# Entered inside the Start/Ready stubs' pushfd + pushad frame ([esp+24] = the ECX they were entered with: the lobby object).  All checks run inside that frame, so the
# ordinary path restores EVERY register and the flags exactly as the original ``popad; popfd; ret 4`` did (Sol, round 1: the first version reloaded EAX before exiting).
blocked:
 cmp dword ptr [{COOP:#x}],1
 jne plain
 mov eax,[esp+24]
 test eax,eax
 jz plain
 cmp dword ptr [eax],{LOBBY_VTABLE:#x}
 jne plain
 mov eax,[{MANAGER:#x}]
 test eax,eax
 jz plain
 cmp dword ptr [eax+0x14],0
 je plain
 cmp dword ptr [{J:#x}],1
 ja plain
 popad
 popfd
 push 0
 call {LEAVE_GAME:#x}
 ret 4
plain:
 popad
 popfd
 ret 4
'''


def build(address):
    machine, labels = emitter.assemble(source(), address, 'blocked')
    if len(machine) > hotfix.PAGE:
        raise ValueError('Bounded dead-lobby page exceeded')
    return machine + bytes(hotfix.PAGE - len(machine)), labels


def plan(raw):
    verify(raw)
    machine, labels = build(hotfix.next_page_address(raw))
    return machine, [(SITE, b'\xe9' + hotfix.rel32(SITE, labels['blocked']))]


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)


# Literal constant (the launcher has no assembler); verified against the layer in the tests.
HOOK_SPANS = ((SITE, 5),)
