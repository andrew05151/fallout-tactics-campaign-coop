"""Final campaign content preparation: in an authored special encounter, ``Quantity - Player`` for Player 1 counts the whole co-op party.

The original special maps (``missionZnn``) were written for one player: their conditions on the player's squad name Player 1.  In co-op the
Host's soldiers are controller 1 and the Guest's are controller 38, so every such condition counts the Host's soldiers only:

* Z01 The Pipboy: "Join Squad" needs fewer than six living soldiers of Player 1, "Max Squad" exactly six.  With the shared squad of at most six
  split between the two players the Host has fewer than six whenever the Guest has a soldier, so the Pipboy always joins: a seventh squad
  member, against the one-squad rule (``PROJECT_GOAL.md``).
* Z03 (Deathclaw Pen), Z04 (Moron Perimeter), Z07 (Poker Zone), Z08 (Attack Zones 1-3), Z09 (L33t Talkers Zone), Z18 (Spectator Zone): the
  event of the zone happens only when a Host soldier enters it; the Guest's soldiers are invisible to the script.

The story missions solved the same class with Guest twins in the mission data (``mission_story_quests``).  The authored specials are
normalized back to their original form at every exit for the revisit cache, so this layer does it in the condition instead, for this
condition class only: the stock evaluator ``ConditionQuantityCheckPlayer`` (``0x691060``, vtable ``0x82c02c`` slot 8) resolves its player
field to a list of player records (``0x670050``), adds each record's count of matching units in the condition's zone (``0x4e0e20``, thiscall,
two arguments, callee cleans) and compares the sum (``0x5ec730``).  At the end of that loop (``0x6910de``) the page adds the count of
controller 38's record, once, when the list holds controller 1's record and not controller 38's.  Host and Guest together are the original
single player: an ``Average`` condition keeps its divisor.

Only when the co-op mode word is 1, the unified context is 4 (an encounter), an authored special is selected (``[0xd0a040] != 0``; the
encounter classifier clears it for random landscapes, which have no player conditions anyway), the global World is a multiplayer World and its
player records reach controller 38.  The decision uses only state both games hold identically, so the two games keep evaluating the same.
Story missions (contexts 0-3), the Bunkers, single player and PvP keep the stock count.  Every register is restored except the sum (EBP);
the displaced instruction runs after the page.  One site, one page.
"""
from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_hotfix_layer as hotfix
from tools.campaign_session_lifecycle import offset

COOP, CONTEXT, AUTHORED, WORLD = 0x948000, 0xd02000, 0xd0a040, 0x8bc564
MULTIPLAYER, PLAYERS, PLAYERS_END, STRIDE = 0x7c9, 0x733, 0x737, 0x15d
HOST, GUEST = 1, 38
SITE, RESUME = 0x6910de, 0x6910e4
COUNT = 0x4e0e20                       # per-player record: matching units in the zone (ECX record; type spec, zone; ret 8)
OLD = bytes.fromhex('8b1544ea8200')     # mov edx,[0x82ea44]
FRAME = 0x20                            # pushad
LIST, LIST_END, ZONE, TYPE = 0x18, 0x1c, 0x24, 0xb
HOOK_SPANS = ((SITE, len(OLD)),)
# The evaluator's loop as the page relies on it: list begin/end at [esp+0x18]/[esp+0x1c], zone at [esp+0x24], type spec at [edi+0xb],
# the sum in EBP; the loop exits to the site from both of its tests.
CONTEXT_BYTES = {
    0x6910b1: bytes.fromhex('33f68b44241885c07423'),           # xor esi,esi ; mov eax,[esp+0x18] ; test eax,eax ; je 0x6910de
    0x6910bb: bytes.fromhex('8b4c241c2bc8c1f9023bf17316'),     # mov ecx,[esp+0x1c] ; sub ecx,eax ; sar ecx,2 ; cmp esi,ecx ; jae 0x6910de
    0x6910c8: bytes.fromhex('8d5424248d4f0b52518b0cb0e8'),     # lea edx,[esp+0x24] ; lea ecx,[edi+0xb] ; push edx ; push ecx ; mov ecx,[eax+esi*4] ; call
    0x6910d9: bytes.fromhex('03e846ebd5'),                     # add ebp,eax ; inc esi ; jmp 0x6910b3
    0x6910e4: bytes.fromhex('8d4c2410'),                       # lea ecx,[esp+0x10]
}


def verify(raw):
    for address, expected in ((SITE, OLD), *CONTEXT_BYTES.items()):
        at = offset(raw, address, len(expected))
        if raw[at:at + len(expected)] != expected:
            raise ValueError(f'Exact stock Quantity - Player evaluator bytes required at {address:#x}')
    if hotfix.rel32(0x6910d4, COUNT) != raw[offset(raw, 0x6910d5, 4):offset(raw, 0x6910d5, 4) + 4]:
        raise ValueError('Exact stock per-player count call required at 0x6910d4')


def source():
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global party
party:
 pushad
 cmp dword ptr [{COOP:#x}],1
 jne done
 cmp dword ptr [{CONTEXT:#x}],4
 jne done
 cmp dword ptr [{AUTHORED:#x}],0
 je done
 mov ebx,[{WORLD:#x}]
 test ebx,ebx
 jz done
 cmp byte ptr [ebx+{MULTIPLAYER:#x}],1
 jne done
 mov esi,[ebx+{PLAYERS:#x}]
 test esi,esi
 jz done
 mov eax,[ebx+{PLAYERS_END:#x}]
 sub eax,esi
 cmp eax,{(GUEST + 1) * STRIDE:#x}
 jb done
 lea ebx,[esi+{HOST * STRIDE:#x}]
 add esi,{GUEST * STRIDE:#x}
 mov ecx,[esp+{FRAME + LIST:#x}]
 mov edx,[esp+{FRAME + LIST_END:#x}]
 test ecx,ecx
 jz done
 xor eax,eax
scan:
 cmp ecx,edx
 jae scanned
 cmp [ecx],esi
 je done
 cmp [ecx],ebx
 jne next
 mov al,1
next:
 add ecx,4
 jmp scan
scanned:
 test al,al
 jz done
 lea eax,[esp+{FRAME + ZONE:#x}]
 push eax
 lea eax,[edi+{TYPE:#x}]
 push eax
 mov ecx,esi
 call {COUNT:#x}
 add [esp+8],eax
done:
 popad
 mov edx,dword ptr ds:[0x82ea44]
 jmp {RESUME:#x}
'''


def build(address):
    machine, labels = emitter.assemble(source(), address, 'party')
    if len(machine) > hotfix.PAGE:
        raise ValueError('Bounded party-count page exceeded')
    return machine + bytes(hotfix.PAGE - len(machine)), labels


def plan(raw):
    verify(raw)
    machine, labels = build(hotfix.next_page_address(raw))
    return machine, [(SITE, b'\xe9' + hotfix.rel32(SITE, labels['party']) + b'\x90' * (len(OLD) - 5))]


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)
