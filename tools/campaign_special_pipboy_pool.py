"""Release V1: in co-op the Pipboy of Z01 never joins in the field; Bunker Delta recruits him.

Z01 decides between two triggers when a soldier talks to him: ``Max Squad`` (Player 1 has exactly six soldiers: the campaign
records ``CVAR_Z01_PIPBOY`` and he walks off) and ``Join Squad`` (fewer than six: he joins on the spot).  A co-op squad of
any size would otherwise gain a seventh member outside the one-squad rule, and Bunker Delta already offers the Pipboy to
a campaign that recorded him without his joining (``CVAR_Z01_PIPBOY`` and not ``CVAR_Z01_PIPJOINED``).  So in co-op Z01
always takes the stock ``Max Squad`` branch: the unit count of Player 1 reads six.

The page stands in front of ``campaign_special_party_count`` at the evaluator's loop exit (``0x6910de``).  It acts only when
the co-op mode word is 1, the unified context is 4 (an encounter), the selected authored special is Z01, the World is a
multiplayer World and the condition's player list holds controller 1; anything else continues at the party-count page with
every register as found.  Both games read the same state.  Z01 holds no other ``Quantity - Player`` condition.
"""
from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_hotfix_layer as hotfix
from tools import campaign_special_party_count as party
from tools.campaign_session_lifecycle import offset

COOP, CONTEXT, AUTHORED, WORLD = party.COOP, party.CONTEXT, party.AUTHORED, party.WORLD
SITE, RESUME = party.SITE, party.RESUME
Z01 = ord('Z') << 8 | 1
SQUAD = 6                          # the stock "Max Squad" size
HOOK_SPANS = ()                    # the site is already the party-count layer's


def verify(raw):
    """The site must enter the unchanged party-count page; returns that page."""
    head = hotfix.jump_target(raw, SITE)
    machine, _ = party.build(head)
    at = offset(raw, head, len(machine))
    if raw[at:at + len(machine)] != machine:
        raise ValueError('Exact special party-count page required in front of Quantity - Player')
    return head


def source(following):
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global pipboy
pipboy:
 pushad
 cmp dword ptr [{COOP:#x}],1
 jne other
 cmp dword ptr [{CONTEXT:#x}],4
 jne other
 cmp dword ptr [{AUTHORED:#x}],{Z01:#x}
 jne other
 mov ebx,[{WORLD:#x}]
 test ebx,ebx
 jz other
 cmp byte ptr [ebx+{party.MULTIPLAYER:#x}],1
 jne other
 mov ebx,[ebx+{party.PLAYERS:#x}]
 test ebx,ebx
 jz other
 add ebx,{party.HOST * party.STRIDE:#x}
 mov ecx,[esp+{party.FRAME + party.LIST:#x}]
 mov edx,[esp+{party.FRAME + party.LIST_END:#x}]
 test ecx,ecx
 jz other
scan:
 cmp ecx,edx
 jae other
 cmp [ecx],ebx
 je host_listed
 add ecx,4
 jmp scan
host_listed:
 popad
 mov ebp,{SQUAD}
 mov edx,dword ptr ds:[0x82ea44]
 jmp {RESUME:#x}
other:
 popad
 jmp {following:#x}
'''


def build(address, following):
    machine, labels = emitter.assemble(source(following), address, 'pipboy')
    if len(machine) > hotfix.PAGE:
        raise ValueError('Bounded Pipboy page exceeded')
    return machine + bytes(hotfix.PAGE - len(machine)), labels


def plan(raw):
    following = verify(raw)
    machine, labels = build(hotfix.next_page_address(raw), following)
    return machine, [(SITE, b'\xe9' + hotfix.rel32(SITE, labels['pipboy']) + b'\x90' * (len(party.OLD) - 5))]


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)
