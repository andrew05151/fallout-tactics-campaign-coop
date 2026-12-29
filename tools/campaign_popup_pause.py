"""Alpha 4 layer: a mission message popup pauses the co-op World while the Host has it open.

The original game raises the World pause flag when it opens a script message or debrief window (constructor ``0x4d01a0``
calls ``World::pause`` ``0x4fc800``), and the World update honours that flag only in single player (``0x4fbf80`` skips the
pause when the multiplayer flag is set).  In co-op the enemies therefore kept acting behind the window.

This layer restores the pause for those windows only.  The World update leaves early, as the stock single-player pause
does, when all of these hold: co-op mode; the multiplayer World; the game's own pointer to the open message window
(``0x8bc494``, cleared by its destructor) is set; this game is the Host (its Client holds a server); and no co-op
transition is in progress (reconnect state outside 3..10).  The Host drives the World ticks, so the Guest waits with it
and needs no state of its own; the Guest closing its window changes nothing.  Menus, inventory, Pip-Boy and character
windows never set that pointer and keep running.

One site: ``0x4fbf8e``, the first instruction after the stock pause test.
"""
from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_hotfix_layer as hotfix
from tools.campaign_session_lifecycle import offset

COOP, WORLD, POPUP = 0x948000, 0x8bc564, 0x8bc494
J = 0x1581dc0                      # campaign_entry_reconnect.DATA: 3..10 = a co-op transition is running
CLIENT_VTABLE, SERVER = 0x824ec0, 0x248
MULTIPLAYER = 0x7c9
SITE = 0x4fbf8e
OLD = bytes.fromhex('8a4660' '84c0')            # mov al,[esi+0x60] ; test al,al
NEXT, LEAVE = 0x4fbf93, 0x4fc178
ARGUMENT = 0x18                    # the update's third argument (the Client) after its own three pushes
HOOK_SPANS = ((SITE, len(OLD)),)


def verify(raw):
    at = offset(raw, SITE, len(OLD) + 6)
    if raw[at:at + len(OLD) + 6] != OLD + bytes.fromhex('0f84df010000'):
        raise ValueError('Exact World update continuation required')


def source():
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global update
# ESI = the World.  EAX is free (reloaded here); flags are those of the replayed test.
update:
 cmp dword ptr [{COOP:#x}],1
 jne run
 cmp dword ptr [{POPUP:#x}],0
 je run
 cmp esi,[{WORLD:#x}]
 jne run
 cmp byte ptr [esi+{MULTIPLAYER:#x}],0
 je run
 mov eax,[{J:#x}]
 sub eax,3
 cmp eax,7
 jbe run
 mov eax,[esp+{ARGUMENT:#x}]
 test eax,eax
 jz run
 cmp dword ptr [eax],{CLIENT_VTABLE:#x}
 jne run
 cmp dword ptr [eax+{SERVER:#x}],0
 je run
 jmp {LEAVE:#x}
run:
 mov al,[esi+0x60]
 test al,al
 jmp {NEXT:#x}
'''


def build(address):
    machine, labels = emitter.assemble(source(), address, 'update')
    if len(machine) > hotfix.PAGE:
        raise ValueError('Bounded page exceeded')
    return machine + bytes(hotfix.PAGE - len(machine)), labels


def plan(raw):
    verify(raw)
    machine, labels = build(hotfix.next_page_address(raw))
    return machine, [(SITE, b'\xe9' + hotfix.rel32(SITE, labels['update']))]


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)
