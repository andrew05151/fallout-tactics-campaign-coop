"""Release V1: the map views no longer ask for the observers of a Player that was deleted with its World.

A map window keeps the local Player it once found (``0x65af20``, ``[view+0xfe]``) and never checks it again.  Building the main menu deletes the
World and its Players, but the game screen and its timers go on until the single-player loop ends.  A minimap refresh in between hands the
deleted Player to ``0x5093b0``, whose walk ``0x4e0830`` reads through the empty list of freed memory: page fault at ``0x4e0848`` (native Wine,
2026-12-24, Host, 2 of 2: the partner lost while an in-game Load was still loading the mission).

Two earlier guards cover this window only while they are engaged: ``campaign_minimap_player_guard`` during an automatic area change
(``[0x1581c00]``) and ``campaign_seamless_load`` during the Host's own exit for a Load (state 4).  An exit that neither of them started had none.

Rules, in every kind of game; a Player of the current World is handled exactly as before:

* ``0x65af20`` forgets a remembered Player that is not in the current World's list, then goes on as before (it finds the present one or answers
  none).  That is the older guard's rule without its condition.  106 of 109 callers accept none; the other three (``0x476caa``, ``0x476e0d``,
  ``0x477afc``) run only in a live mission.  The minimap and the map drawing read more of the Player than the walk (``0x450e31``, ``0x6e1a54``).
* ``0x5093b0`` already returns at once when it gets no Player; a Player that is not in the list of the World it is asked about is treated the same.
  Its three callers are the map view (``0x65ac22``), the tactical view (``0x4c0103``) and the minimap (``0x450e24``).
"""
from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_hotfix_layer as hotfix
from tools.campaign_minimap_player_guard import BEGIN, DROPS, END, STRIDE, WORLD
from tools.campaign_minimap_player_guard import SITE as GETTER       # the getter's first instruction, a jump to the older guard
from tools.campaign_session_lifecycle import offset

METHOD = 0x5093b0                                # World::observers(Player *, vector *), ret 8 ; EBX = the World after its first instructions
SITE = 0x5093b7                                  # test ecx,ecx ; je none
OLD = bytes.fromhex('85c9' '0f84b4000000')
CONTINUE, NONE = 0x5093bf, 0x509473              # mov al,[ecx+8] ...  ; pop ebx ; ret 8
CONTEXT = ((METHOD, bytes.fromhex('538bd98b4c2408') + OLD + bytes.fromhex('8a4108')), (NONE, bytes.fromhex('5bc20800')))
CALLERS = (0x450e24, 0x4c0103, 0x65ac22)
HOOK_SPANS = ((SITE, len(OLD)), (GETTER, 5))


def verify(raw):
    for address, expected in CONTEXT:
        at = offset(raw, address, len(expected))
        if raw[at:at + len(expected)] != expected:
            raise ValueError(f'Exact native observer method required at {address:#x}')
    for site in CALLERS:
        if hotfix.jump_target(raw, site) != METHOD:
            raise ValueError(f'Native observer call required at {site:#x}')
    if raw[offset(raw, GETTER, 1)] != 0xe9 or hotfix.jump_target(raw, GETTER) < 0x1000000:
        raise ValueError(f'Exact earlier Player getter guard required at {GETTER:#x}')
    return hotfix.jump_target(raw, GETTER)


def source(guarded):
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global player,getter
# EBX the World, ECX the Player asked about; EAX, EDX and the flags are free here.
player:
 test ecx,ecx
 jz none
 mov eax,ecx
 mov edx,ebx
 call member
 je {CONTINUE:#x}
 inc dword ptr [{DROPS:#x}]
none:
 jmp {NONE:#x}

# ECX the map view; EAX and the flags are free at the getter's entry.
getter:
 mov eax,[ecx+0xfe]
 test eax,eax
 jz remembered
 push edx
 mov edx,[{WORLD:#x}]
 call member
 pop edx
 je remembered
 mov dword ptr [ecx+0xfe],0
 inc dword ptr [{DROPS:#x}]
remembered:
 jmp {guarded:#x}

# EAX a Player, EDX a World or 0: ZF = the Player is in the World's list.  EDX clobbered.
member:
 push esi
 test edx,edx
 jz absent
 mov esi,[edx+{BEGIN:#x}]
 mov edx,[edx+{END:#x}]
element:
 cmp esi,edx
 jae absent
 cmp esi,eax
 je found
 add esi,{STRIDE:#x}
 jmp element
absent:
 or edx,-1
found:
 pop esi
 ret
'''


def build(address, guarded):
    machine, labels = emitter.assemble(source(guarded), address, 'player')
    if len(machine) > hotfix.PAGE:
        raise ValueError('Bounded deleted-Player page exceeded')
    return machine + bytes(hotfix.PAGE - len(machine)), labels


def plan(raw):
    guarded = verify(raw)
    machine, labels = build(hotfix.next_page_address(raw), guarded)
    return machine, [(SITE, b'\xe9' + hotfix.rel32(SITE, labels['player']) + b'\x90' * (len(OLD) - 5)),
                     (GETTER, b'\xe9' + hotfix.rel32(GETTER, labels['getter']))]


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)
