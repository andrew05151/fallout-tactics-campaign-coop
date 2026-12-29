"""V1.2: a first visit to Mission 2 or 3 from the World Map that follows a mission (review 1, part B, finding 2).

Before V1.2 ``mission02.mis`` and ``mission03.mis`` were only ever selected on a Bunker's World Map (context 1) or on an encounter's
(context 4), and on a loaded one (context 0): Freeport and Rock Falls open in the Bunker.  Entering Mission 1 or 2 again ends on a World Map of
context 3 or 2 (source 3 or 2, lobby target 1), where these two can be selected too.  There the click fell through every departure page to the
single-player selection, and no page parked the World or accepted the Host's lobby.  The launcher already publishes the campaign's stage as
the departure's destination and the Guest already takes slot 2 or 3 from such a map (``campaign_story_revisit``), so this page adds the three
Host steps, and one correction to the classification behind them:

* name (``0x160d5a1``): the comparison with Mission 3's original map uses Mission 3's name while the story word is still 1.  That word names
  the story mission of the third context until the next departure is committed, and it is 1 on the World Map after Mission 1 (and after an
  encounter on the way from it), so the story identity page compared the clicked Rock Falls map with Mission 1's.  Nothing is written;
* click (``0x161c014``): the original map of Mission 2 or 3 goes to the shared departure admission, as the story missions do there;
* park (``0x15b402c``): committed slot 2 or 3 without a story number, of the World that the click was admitted on;
* Host lobby acceptance (``0x16143ac``): slot 2 or 3 equal to the commit, out of source 2 or 3 with target 1.

The remembered World (``N``) is cleared by every selection on a mission-return map, so a Bunker selected afterwards cannot meet a commit word
that an earlier departure left behind.  Everything else goes to the pages before this one, unchanged.
"""
import struct

from tools import campaign_alpha5_state as alpha5
from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_hotfix_layer as hotfix
from tools import campaign_mission_return_encounters as encounters
from tools import campaign_story_departure as accepted
from tools import campaign_story_identity as identity
from tools import campaign_story_revisit as revisit
from tools.campaign_session_lifecycle import offset

CLICK, PARK, HOST_SITE = encounters.CLICK, encounters.PARK, 0x16143ac
STORY, WORLD = accepted.STORY, 0x8bc564
N = alpha5.V12_RETURN                              # the World of an admitted first visit, 0 = none
MAPS = tuple(f'campaigns/missions/core/mission{number:02d}.mis' for number in (2, 3))
FIRST_STORY = 1                                    # the story word of Mission 1
NAME_SITE, _, MISSION3_MAP, _, _ = next(row for row in identity.COMPARES if row[0] == 0x160d5a1)
HOOK_SPANS = ((CLICK, 6), (PARK, 5), (HOST_SITE, 5))                    # NAME_SITE is the story identity layer's span


def verify(raw):
    """The four earlier targets."""
    alpha5.verify_free(raw, N, 4)                  # also refuses a second application
    at = offset(raw, CLICK, 6)
    if raw[at:at + 2] != b'\x0f\x85':
        raise ValueError(f'Exact earlier route required at {CLICK:#x}')
    prior = {CLICK: CLICK + 6 + struct.unpack_from('<i', raw, at + 2)[0]}
    for site in (PARK, HOST_SITE):
        if raw[offset(raw, site, 1)] != 0xe9:
            raise ValueError(f'Exact earlier route required at {site:#x}')
        prior[site] = hotfix.jump_target(raw, site)
    if raw[offset(raw, NAME_SITE, 1)] != 0xe8:
        raise ValueError(f'Exact earlier call required at {NAME_SITE:#x}')
    name = identity.wide(identity.MIS.format(identity.BASE))
    at = offset(raw, MISSION3_MAP, len(name))
    if raw[at:at + len(name)] != name:
        raise ValueError('Exact Mission 3 map name required')
    prior[NAME_SITE] = hotfix.jump_target(raw, NAME_SITE)
    return prior


def source(prior):
    length = len(MAPS[0])
    compares = ''.join(f''' mov esi,ebx
 mov edi,offset map_{index}
 mov ecx,{length + 1}
 repe cmpsw
 je click_first
''' for index in range(len(MAPS)))
    data = ''.join(f'map_{index}: .byte {accepted.wide(path)}\n' for index, path in enumerate(MAPS))
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global click, park, host_accept, map_name
# Entered by call: EDI <- the map name the clicked path is compared with.  Every other register and the flags are kept.
map_name:
 pushfd
 cmp dword ptr [{STORY:#x}],{FIRST_STORY}
 jne name_prior
 mov edi,{MISSION3_MAP:#x}
 popfd
 ret
name_prior:
 popfd
 jmp {prior[NAME_SITE]:#x}

# The admission frame (EBP: +36 caller, +40 &path String, +44 mode) and ECX (map root) are the original ones.
click:
 pushad
 cmp dword ptr [{encounters.COOP:#x}],1
 jne click_other
 cmp dword ptr [{encounters.CONTEXT:#x}],2
 jb click_other
 cmp dword ptr [{encounters.CONTEXT:#x}],3
 ja click_other
 mov dword ptr [{N:#x}],0
 cmp dword ptr [{encounters.A:#x}],2
 jne click_other
 cmp dword ptr [{encounters.A + 4:#x}],1
 jne click_other
 cmp ecx,[{encounters.A + 12:#x}]
 jne click_other
 cmp dword ptr [ebp+44],1
 jne click_other
 cmp dword ptr [ebp+36],{encounters.MARKER_RETURN:#x}
 jne click_other
 mov eax,[ebp+40]
 mov edx,4
 call {encounters.READABLE:#x}
 test eax,eax
 jz click_other
 mov eax,[ebp+40]
 mov ebx,[eax]
 lea eax,[ebx-4]
 mov edx,{4 + 2 * (length + 1):#x}
 call {encounters.READABLE:#x}
 test eax,eax
 jz click_other
 cmp dword ptr [ebx-4],{length}
 jne click_other
 cld
{compares}click_other:
 popad
 jmp {prior[CLICK]:#x}
click_first:
 mov eax,[{WORLD:#x}]
 mov [{N:#x}],eax
 popad
 jmp {encounters.ADMIT:#x}

park:
 cmp dword ptr [{encounters.CONTEXT:#x}],2
 jb park_prior
 cmp dword ptr [{encounters.CONTEXT:#x}],3
 ja park_prior
 mov eax,[{N:#x}]
 test eax,eax
 jz park_prior
 cmp eax,[{WORLD:#x}]
 jne park_prior
 cmp dword ptr [{encounters.COMMITTED:#x}],2
 jb park_prior
 cmp dword ptr [{encounters.COMMITTED:#x}],3
 ja park_prior
 cmp dword ptr [{STORY:#x}],0
 jne park_prior
 cmp dword ptr [{revisit.STATE:#x}],0
 jne park_prior
 cmp dword ptr [{encounters.COOP:#x}],1
 jne park_prior
 cmp dword ptr [{encounters.R:#x}],0
 je {encounters.PARK_ADMIT:#x}
 cmp dword ptr [{encounters.R:#x}],3
 je {encounters.PARK_ADMIT:#x}
park_prior:
 jmp {prior[PARK]:#x}

# EAX = the lobby slot
host_accept:
 cmp dword ptr [{encounters.COOP:#x}],1
 jne host_prior
 cmp dword ptr [{N:#x}],0
 je host_prior
 cmp eax,2
 jb host_prior
 cmp eax,3
 ja host_prior
 cmp eax,dword ptr [{encounters.COMMITTED:#x}]
 jne host_prior
 cmp dword ptr [{STORY:#x}],0
 jne host_prior
 cmp dword ptr [{revisit.STATE:#x}],0
 jne host_prior
 cmp dword ptr [{encounters.TARGET:#x}],1
 jne host_prior
 cmp dword ptr [{encounters.SOURCE:#x}],2
 jb host_prior
 cmp dword ptr [{encounters.SOURCE:#x}],3
 ja host_prior
 push eax
 call {encounters.NEW_BINDING:#x}
 test eax,eax
 pop eax
 jz {encounters.FAIL:#x}
 mov dword ptr [{N:#x}],0
 mov [{encounters.TARGET:#x}],eax
 jmp {encounters.HOST_ACCEPT:#x}
host_prior:
 jmp {prior[HOST_SITE]:#x}
.balign 2
{data}'''


def build(address, prior):
    machine, labels = emitter.assemble(source(prior), address, 'click')
    if len(machine) > hotfix.PAGE:
        raise ValueError('Bounded return first visit page exceeded')
    return machine + bytes(hotfix.PAGE - len(machine)), labels


def plan(raw):
    prior = verify(raw)
    machine, labels = build(hotfix.next_page_address(raw), prior)
    patches = [(CLICK, b'\x0f\x85' + struct.pack('<i', labels['click'] - (CLICK + 6))),
               (PARK, b'\xe9' + hotfix.rel32(PARK, labels['park'])),
               (HOST_SITE, b'\xe9' + hotfix.rel32(HOST_SITE, labels['host_accept'])),
               (NAME_SITE, b'\xe8' + hotfix.rel32(NAME_SITE, labels['map_name']))]
    return machine, patches


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)
