"""Alpha 5 layer: travel from a mission-ending world map straight to another story mission (every admitted story,
Springfield included).

The original opens some missions in pairs (Great Bend and Coldwater, both by Delta 13), so a party can finish one and
drive to the other.  On the mission-return map (context 2 or 3) the accepted encounter layer treats every map arrival
that is not a cached map as a Bunker click, so a not yet entered mission ran as a stock selection: the Host reached the
main menu and the Guest waited for a room (found natively, M10-M15 preparation).  Three branches in front of the accepted
pages, each continuing there unchanged otherwise:

* click: a map arrival at an admitted story's original path goes to the existing departure admission, which checks the
  launcher's mission-return acknowledgment and commits the story as after a Bunker;
* park: that commit (story slot 3 with the story word) takes the Host's parked-World admission;
* both lobby acceptances: slot 3 with the admitted story word from reconnect source 2 or 3, target 1 (the Host also its
  committed 3), through the same binding check, setting target 3.
"""
import struct

from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_hotfix_layer as hotfix
from tools import campaign_mission_return_encounters as encounters
from tools import campaign_story_departure as departure
from tools import campaign_story_m1015 as wider
from tools.campaign_session_lifecycle import offset

CLICK, PARK = encounters.CLICK, encounters.PARK
HOST_SITE, GUEST_SITE = (site for name, site, _ in departure.SITES if name.endswith('accept'))
STORY = departure.STORY
PATH_LENGTH = 37                                   # every original story map path, as the departure page compares it
HOOK_SPANS = ((CLICK, 6), (PARK, 5), (HOST_SITE, 12), (GUEST_SITE, 12))


def click_target(raw):
    at = offset(raw, CLICK, 6)
    if raw[at:at + 2] != b'\x0f\x85':
        raise ValueError('Exact map admission branch required')
    return CLICK + 6 + struct.unpack_from('<i', raw, at + 2)[0]


def entered(raw):
    """The accepted continuations the four sites currently enter."""
    return dict(click=click_target(raw), park=hotfix.jump_target(raw, PARK),
                host=hotfix.jump_target(raw, HOST_SITE), guest=hotfix.jump_target(raw, GUEST_SITE))


def _exact(raw, page, text, entry):
    expected, labels = emitter.assemble(text, page, entry)
    at = offset(raw, page, len(expected))
    if raw[at:at + len(expected)] != expected:
        raise ValueError('Exact accepted continuation page required')       # refuses a second application
    return labels


def verify(raw):
    prior = entered(raw)
    page = prior['click']                          # the encounter page starts with its capture helper, six bytes earlier
    base = prior['park'] & ~(hotfix.PAGE - 1)
    labels = _exact(raw, base, encounters.source(), 'click')
    if (labels['click'], labels['park']) != (page, prior['park']):
        raise ValueError('Exact mission-return encounter page required')
    base = prior['host'] & ~(hotfix.PAGE - 1)
    labels = _exact(raw, base, departure.source(wider.chosen()), 'click')
    if (labels['host_accept'], labels['guest_accept']) != (prior['host'], prior['guest']):
        raise ValueError('Exact preparation departure page required')


def source(prior):
    compares, data = '', ''
    for story in wider.chosen():
        if len(story.source_path) != PATH_LENGTH:
            raise ValueError('Original story path length required')
        compares += f''' mov esi,ebx
 mov edi,offset p_{story.stem}
 mov ecx,{PATH_LENGTH + 1}
 repe cmpsw
 je path_yes
'''
        data += f'p_{story.stem}: .byte {departure.wide(story.source_path)}\n'

    def acceptance(role, bound, host):
        committed = f''' cmp dword ptr [{encounters.COMMITTED:#x}],3
 jne {role}_prior
''' if host else ''
        return f'''# EAX = the lobby slot
{role}_accept:
 cmp eax,3
 jne {role}_prior
 cmp dword ptr [{encounters.TARGET:#x}],1
 jne {role}_prior
 cmp dword ptr [{encounters.SOURCE:#x}],2
 jb {role}_prior
 cmp dword ptr [{encounters.SOURCE:#x}],3
 ja {role}_prior
 cmp dword ptr [{STORY:#x}],0
 je {role}_prior
{committed} call {encounters.NEW_BINDING:#x}
 test eax,eax
 jz {encounters.FAIL:#x}
 mov dword ptr [{encounters.TARGET:#x}],3
 jmp {bound:#x}
{role}_prior:
 jmp {prior[role]:#x}
'''
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global click,park,host_accept,guest_accept
# The admission frame (EBP: +36 caller, +40 &path String, +44 mode) and ECX (map root) are the original ones.
click:
 cmp dword ptr [{encounters.CONTEXT:#x}],2
 jb click_prior
 cmp dword ptr [{encounters.CONTEXT:#x}],3
 ja click_prior
 cmp dword ptr [{encounters.A:#x}],2
 jne click_prior
 cmp dword ptr [{encounters.A + 4:#x}],1
 jne click_prior
 cmp ecx,[{encounters.A + 12:#x}]
 jne click_prior
 cmp dword ptr [ebp+44],1
 jne click_prior
 cmp dword ptr [ebp+36],{encounters.MARKER_RETURN:#x}
 jne click_prior
 push ecx
 push ebx
 push esi
 push edi
 call story_path
 pop edi
 pop esi
 pop ebx
 pop ecx
 test eax,eax
 jnz {encounters.ADMIT:#x}
click_prior:
 jmp {prior['click']:#x}

# EAX=1 only for a readable, terminated String that is an admitted story's original path.
story_path:
 mov eax,[ebp+40]
 mov edx,4
 call {encounters.READABLE:#x}
 test eax,eax
 jz path_no
 mov eax,[ebp+40]
 mov ebx,[eax]
 lea eax,[ebx-4]
 mov edx,{4 + 2 * (PATH_LENGTH + 1)}
 call {encounters.READABLE:#x}
 test eax,eax
 jz path_no
 cmp dword ptr [ebx-4],{PATH_LENGTH}
 jne path_no
 cld
{compares}path_no:
 xor eax,eax
 ret
path_yes:
 mov eax,1
 ret

park:
 cmp dword ptr [{encounters.CONTEXT:#x}],2
 jb park_prior
 cmp dword ptr [{encounters.CONTEXT:#x}],3
 ja park_prior
 cmp dword ptr [{encounters.COMMITTED:#x}],3
 jne park_prior
 cmp dword ptr [{STORY:#x}],0
 je park_prior
 cmp dword ptr [{encounters.COOP:#x}],1
 jne park_prior
 cmp dword ptr [{encounters.R:#x}],0
 je {encounters.PARK_ADMIT:#x}
 cmp dword ptr [{encounters.R:#x}],3
 je {encounters.PARK_ADMIT:#x}
park_prior:
 jmp {prior['park']:#x}
{acceptance('host', encounters.HOST_ACCEPT, True)}{acceptance('guest', encounters.GUEST_ACCEPT, False)}{data}'''


def build(address, prior):
    machine, labels = emitter.assemble(source(prior), address, 'click')
    if len(machine) > hotfix.PAGE:
        raise ValueError('Bounded story return page exceeded')
    return machine + bytes(hotfix.PAGE - len(machine)), labels


def plan(raw):
    verify(raw)
    machine, labels = build(hotfix.next_page_address(raw), entered(raw))
    patches = [(CLICK, b'\x0f\x85' + struct.pack('<i', labels['click'] - (CLICK + 6))),
               (PARK, b'\xe9' + hotfix.rel32(PARK, labels['park'])),
               (HOST_SITE, b'\xe9' + hotfix.rel32(HOST_SITE, labels['host_accept'])),
               (GUEST_SITE, b'\xe9' + hotfix.rel32(GUEST_SITE, labels['guest_accept']))]
    return machine, patches


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)
