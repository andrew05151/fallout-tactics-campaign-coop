"""M16-M20 preparation layer: travel to missions 21-26, both from a Bunker (``campaign_story_departure`` for the wider set) and
straight from a mission-ending world map (``campaign_story_m1015_return`` for the wider set).  One layer, two pages, because the
accepted return page sits between the departure page and two of its sites: the host and guest acceptance sites currently enter the
M10-M15 return page, whose fall-through is the M10-M15 departure page.  Both pages are rebuilt for all nineteen later stories; the
return page's three other continuations (the encounter page's click, park and the original acceptance code) are recovered from the
page being superseded, which is byte-verified whole.  The departure page needs 3504 bytes, the return page about 2300.
"""
import struct

from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_hotfix_layer as hotfix
from tools import campaign_mission_return_encounters as encounters
from tools import campaign_story_departure as accepted
from tools import campaign_story_m1015 as previous
from tools import campaign_story_m1015_return as earlier
from tools import campaign_story_m1620 as wider
from tools import campaign_story_m1620_chain as chain
from tools import campaign_story_set as story_set
from tools.campaign_session_lifecycle import offset

CLICK, PARK, HOST_SITE, GUEST_SITE = earlier.CLICK, earlier.PARK, earlier.HOST_SITE, earlier.GUEST_SITE
STORY = earlier.STORY
PATH_LENGTH = earlier.PATH_LENGTH
HOOK_SPANS = ()      # every site this layer re-points is already a registered span of the earlier story departure layers (re-registering would count them twice)
KEYS = ('click', 'park', 'host', 'guest')


def return_source(prior, chosen):
    compares, data = '', ''
    for story in chosen:
        if len(story.source_path) != PATH_LENGTH:
            raise ValueError('Original story path length required')
        compares += f''' mov esi,ebx
 mov edi,offset p_{story.stem}
 mov ecx,{PATH_LENGTH + 1}
 repe cmpsw
 je path_yes
'''
        data += f'p_{story.stem}: .byte {accepted.wide(story.source_path)}\n'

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


def build_return(address, prior):
    machine, labels = emitter.assemble(return_source(prior, wider.chosen()), address, 'click')
    return chain.padded(machine), labels


def _earlier_machine(address, prior):
    machine, labels = emitter.assemble(earlier.source(prior), address, 'click')
    return chain.padded(machine), labels


def verify(raw):
    """The M10-M15 pair this layer supersedes: both pages whole, every continuation named."""
    sites = tuple((site, len(old)) for _, site, old in accepted.SITES[:3])
    dep, targets = story_set.entered_page(raw, sites, 0xe9)
    machine, expected = accepted.build(dep, previous.chosen())
    chain.exact(raw, dep, machine, 'Exact M10-M15 departure page required')
    if targets != tuple(expected[name] for name, _, _ in accepted.SITES[:3]):
        raise ValueError('Exact M10-M15 departure entry points required')
    entered = earlier.entered(raw)
    page = entered['park'] & ~(hotfix.PAGE - 1)
    prior = chain.recover(raw, page, lambda values: _earlier_machine(page, values)[0], KEYS)
    machine, labels = _earlier_machine(page, prior)
    chain.exact(raw, page, machine, 'Exact M10-M15 return page required')
    if (labels['click'], labels['park'], labels['host_accept'], labels['guest_accept']) != tuple(
            entered[name] for name in ('click', 'park', 'host', 'guest')):
        raise ValueError('Exact M10-M15 return entry points required')
    if (prior['host'], prior['guest']) != (expected['host_accept'], expected['guest_accept']):
        raise ValueError('The M10-M15 return page must fall through to the M10-M15 departure page')
    base = prior['park'] & ~(hotfix.PAGE - 1)
    encounter, encounter_labels = emitter.assemble(encounters.source(), base, 'click')
    chain.exact(raw, base, encounter, 'Exact mission-return encounter page required')
    if (encounter_labels['click'], encounter_labels['park']) != (prior['click'], prior['park']):
        raise ValueError('Exact mission-return encounter page required')
    return prior


def plan(raw):
    """``(departure page, return page, patches)``; the pages are the next two in the image."""
    prior = verify(raw)
    for story in wider.chosen():
        if len(story.source_path) != PATH_LENGTH:
            raise ValueError('Original story path length required')
    first = hotfix.next_page_address(raw)
    departure, labels = accepted.build(first, wider.chosen())
    second, returned = build_return(first + hotfix.PAGE, dict(prior, host=labels['host_accept'], guest=labels['guest_accept']))
    patches = [(site, b'\xe9' + hotfix.rel32(site, labels[name]) + b'\x90' * (len(old) - 5))
               for name, site, old in accepted.SITES[:3]]
    patches += [(CLICK, b'\x0f\x85' + struct.pack('<i', returned['click'] - (CLICK + 6))),
                (PARK, b'\xe9' + hotfix.rel32(PARK, returned['park'])),
                (HOST_SITE, b'\xe9' + hotfix.rel32(HOST_SITE, returned['host_accept'])),
                (GUEST_SITE, b'\xe9' + hotfix.rel32(GUEST_SITE, returned['guest_accept']))]
    return departure, second, patches


def _append(raw):
    departure, returned, patches = plan(raw)
    return hotfix.append_page(hotfix.append_page(raw, departure, patches), returned, [])
