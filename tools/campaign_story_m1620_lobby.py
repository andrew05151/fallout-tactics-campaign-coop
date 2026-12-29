"""M16-M20 preparation layer: the story lobby knows missions 21-26.

The accepted lobby page rules are written for every admitted story in ONE 4 KiB page, which holds thirteen stories (4016 bytes);
nineteen need about 5700.  This page is therefore chained in front of the M10-M15 page and knows only the six new stories; any
other name, reply or story word continues into the M10-M15 page with every register and flag as found, and the six hooks that do
not depend on the story (reset, refuse, retire, reject and the five route clears) keep entering that page.  For each hook the new
page performs, for its own six stories only, exactly the instructions the accepted page performs for any story, then the
accepted continuation:

* chain (name set, shared Guest team): the same compare; no match -> the M10-M15 chain;
* classify: the co-op route only; an exact name -> context 3; otherwise the M10-M15 classifier;
* host / world: the lobby-name literal of the reply's or the word's story in EDI, straight to the accepted continuation (the
  M10-M15 page would first load Rock Falls' literal into EDI);
* reply / accept: the accepted clears, then an admitted number in the first reserved word with context 3.
"""
from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_hotfix_layer as hotfix
from tools import campaign_story_lobby as L
from tools import campaign_story_m1015_lobby as earlier
from tools import campaign_story_m1620 as wider
from tools import campaign_story_m1620_chain as chain
from tools import campaign_story_set as story_set
from tools import campaign_story_team as team

CHAINED = ('chain', 'classify', 'host', 'world', 'reply', 'accept')
HOOK_SPANS = ()      # the sites are already registered spans of the M10-M15 lobby layer
NEW = tuple(stem for stem in wider.NEW)


def new_stories():
    from tools import campaign_story_table as stories
    return tuple(stories.BY_STEM[stem] for stem in NEW)


def source(prior, chosen=None):
    """``prior``: {hook name: address of the M10-M15 page's label}."""
    chosen = new_stories() if chosen is None else chosen
    exact = 2 * (len(L.NAME) + 1)
    clear = f''' mov dword ptr [{L.STORY:#x}],0
 mov dword ptr [{team.DELTA:#x}],0
'''
    chain_code = ''.join(f''' cmp dword ptr [ebx-4],{len(s.lobby)}
 jne chain_skip_{s.number}
 mov esi,ebx
 mov edi,offset exact_name_{s.number}
 mov ecx,{2 * len(s.lobby)}
 cld
 repe cmpsb
 jne chain_skip_{s.number}
 mov dword ptr [{L.STORY:#x}],{s.number}
 mov dword ptr [{team.DELTA:#x}],{team.SHARED_DELTA}
 mov dword ptr [{L.LOBBY_INDEX:#x}],3
 jmp {L.MATCHED:#x}
chain_skip_{s.number}:
''' for s in chosen)
    classify = ''.join(f''' push esi
 mov edi,offset exact_name_{s.number}
 mov ecx,{exact}
 cld
 repe cmpsb
 pop esi
 je classified
''' for s in chosen)
    host = ''.join(f''' cmp dword ptr [{L.REPLY_STORY:#x}],{s.number}
 jne host_skip_{s.number}
 mov edi,offset ascii_name_{s.number}
 jmp {L.HOST_NEXT:#x}
host_skip_{s.number}:
''' for s in chosen)
    world = ''.join(f''' cmp dword ptr [{L.STORY:#x}],{s.number}
 jne world_skip_{s.number}
 mov edi,offset exact_name_{s.number}
 jmp {L.WORLD_NEXT:#x}
world_skip_{s.number}:
''' for s in chosen)
    reply = ''.join(f''' cmp dword ptr [{L.REPLY_STORY:#x}],{s.number}
 je reply_new
''' for s in chosen)
    accept = ''.join(f''' cmp dword ptr [{L.REPLY_STORY:#x}],{s.number}
 je accept_new
''' for s in chosen)
    names = ''.join(f'exact_name_{s.number}: .byte {L.wide(s.lobby)}\nascii_name_{s.number}: .asciz "{s.lobby}"\n'
                    for s in chosen)
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global chain,classify,host,world,reply,accept
# EBX = the lobby name, [EBX-4] its length.
chain:
{chain_code} jmp {prior['chain']:#x}
# ESI = the lobby name.  Co-op route only.
classify:
 cmp dword ptr [{L.COOP:#x}],1
 jne {prior['classify']:#x}
{classify} jmp {prior['classify']:#x}
classified:
 mov dword ptr [{L.CONTEXT:#x}],3
 jmp {L.CLASS_DONE:#x}
host:
{host} jmp {prior['host']:#x}
world:
 cmp dword ptr [{L.CONTEXT:#x}],3
 jne {prior['world']:#x}
{world} jmp {prior['world']:#x}
reply:
{reply} jmp {prior['reply']:#x}
reply_new:
{clear} mov esi,{L.REPLY_STORY:#x}
 mov ecx,8
 cmp dword ptr [{L.REPLY_CONTEXT:#x}],3
 jne {L.REPLY_NEXT:#x}
 add esi,4
 dec ecx
 jmp {L.REPLY_NEXT:#x}
accept:
{accept} jmp {prior['accept']:#x}
accept_new:
{clear} cmp dword ptr [{L.REPLY_CONTEXT:#x}],3
 jne accept_tail
 push eax
 mov eax,dword ptr [{L.REPLY_STORY:#x}]
 mov dword ptr [{L.STORY:#x}],eax
 pop eax
 mov dword ptr [{team.DELTA:#x}],{team.SHARED_DELTA}
accept_tail:
 mov dword ptr [{L.LOAD_STATE:#x}],3
 jmp {L.ACCEPT_NEXT:#x}
{names}'''


def build(address, prior):
    machine, labels = emitter.assemble(source(prior), address, 'chain')
    return chain.padded(machine), labels


def verify(raw):
    """The M10-M15 lobby page, whole, entered by every lobby site."""
    page, targets = story_set.entered_page(raw, L.HOOK_SPANS, 0xe9)
    machine, labels = earlier.build(page)
    chain.exact(raw, page, machine, 'Exact M10-M15 story lobby page required')
    if targets != tuple(labels[name] for name in L.NAMES):
        raise ValueError('Exact M10-M15 story lobby entry points required')
    for story in new_stories():
        if len(story.lobby) != len(L.NAME) or story.guest_team != 1:
            raise ValueError('Story lobby names keep the Rock Falls length and the shared Guest team')
    return {name: labels[name] for name in CHAINED}


def plan(raw):
    prior = verify(raw)
    machine, labels = build(hotfix.next_page_address(raw), prior)
    sites = dict(zip(L.NAMES, L.SITES))
    patches = [(sites[name][0], b'\xe9' + hotfix.rel32(sites[name][0], labels[name]) + b'\x90' * (len(sites[name][1]) - 5))
               for name in CHAINED]
    return machine, patches


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)
