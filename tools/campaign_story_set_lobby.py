"""Alpha 4 layer: the story lobby knows Macomb and Peoria (``campaign_story_lobby`` for the wider set).

The accepted page's rules, with every Macomb-only test made a choice among the admitted stories: the exact lobby name
sets that story's word and the shared Guest team; the context classifier accepts either name in the co-op route; the
Host's Load path and the loaded-World name check follow the reply's or the word's story; the reply check and acceptance
admit either number in the first reserved word with context 3.  Every clearing stub is the accepted one.  Its sites move
from the accepted page to this one.
"""
from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_hotfix_layer as hotfix
from tools import campaign_story_lobby as accepted
from tools import campaign_story_set as story_set
from tools import campaign_story_team as team

HOOK_SPANS = accepted.HOOK_SPANS
L = accepted


def verify(raw):
    page, targets = story_set.entered_page(raw, L.HOOK_SPANS, 0xe9)
    expected = L.build(page)[1]
    if targets != tuple(expected[name] for name in L.NAMES):
        raise ValueError('Exact accepted story lobby page required')
    for story in story_set.chosen():
        if len(story.lobby) != len(L.NAME) or story.guest_team != 1:
            raise ValueError('Story lobby names keep the Rock Falls length and the shared Guest team')


def source(chosen=None):
    chosen = story_set.chosen() if chosen is None else chosen
    exact = 2 * (len(L.NAME) + 1)
    clear = f''' mov dword ptr [{L.STORY:#x}],0
 mov dword ptr [{team.DELTA:#x}],0
'''
    routes = ''.join(f'''.global route_{n}
route_{n}:
{clear} mov dword ptr [{L.COOP:#x}],0
 jmp {site + len(L.ROUTE_OLD):#x}
''' for n, site in enumerate(L.ROUTE_SITES))
    chain = ''.join(f''' cmp dword ptr [ebx-4],{len(s.lobby)}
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
host_skip_{s.number}:
''' for s in chosen)
    world = ''.join(f''' cmp dword ptr [{L.STORY:#x}],{s.number}
 jne world_skip_{s.number}
 mov edi,offset exact_name_{s.number}
world_skip_{s.number}:
''' for s in chosen)
    reply = ''.join(f''' cmp dword ptr [{L.REPLY_STORY:#x}],{s.number}
 je reply_story
''' for s in chosen)
    accept = ''.join(f''' cmp dword ptr [{L.REPLY_STORY:#x}],{s.number}
 je accept_story
''' for s in chosen)
    names = ''.join(f'exact_name_{s.number}: .byte {L.wide(s.lobby)}\nascii_name_{s.number}: .asciz "{s.lobby}"\n'
                    for s in chosen)
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global reset,chain,classify,host,world,reply,refuse,retire,accept,reject
reset:
{clear} mov dword ptr [{L.ROUTE:#x}],1
 jmp {L.RESET_NEXT:#x}
# EBX = the lobby name, [EBX-4] its length.  EAX/ECX/ESI/EDI are reloaded by every later comparison.  Exact bytes.
chain:
{chain} jmp {L.CHAIN_NEXT:#x}
# ESI = the lobby name (probed for the Rock Falls length).  Co-op route only.
classify:
 cmp dword ptr [{L.COOP:#x}],1
 jne classify_next
{classify} jmp classify_next
classified:
 mov dword ptr [{L.CONTEXT:#x}],3
 jmp {L.CLASS_DONE:#x}
classify_next:
 push esi
 mov edi,{0xd0082a:#x}
 jmp {L.CLASS_NEXT:#x}
host:
 mov edi,{L.HOST_ROCKFALLS:#x}
{host} jmp {L.HOST_NEXT:#x}
world:
 mov edi,{L.WORLD_ROCKFALLS:#x}
 cmp dword ptr [{L.CONTEXT:#x}],3
 jne world_next
{world}world_next:
 jmp {L.WORLD_NEXT:#x}
# The reserved reply words must be zero, except an admitted story number in the first with context 3.
reply:
{clear} mov esi,{L.REPLY_STORY:#x}
 mov ecx,8
{reply} jmp reply_next
reply_story:
 cmp dword ptr [{L.REPLY_CONTEXT:#x}],3
 jne reply_next
 add esi,4
 dec ecx
reply_next:
 jmp {L.REPLY_NEXT:#x}
accept:
{clear}{accept} jmp accept_next
accept_story:
 cmp dword ptr [{L.REPLY_CONTEXT:#x}],3
 jne accept_next
 push eax
 mov eax,dword ptr [{L.REPLY_STORY:#x}]
 mov dword ptr [{L.STORY:#x}],eax
 pop eax
 mov dword ptr [{team.DELTA:#x}],{team.SHARED_DELTA}
accept_next:
 mov dword ptr [{L.LOAD_STATE:#x}],3
 jmp {L.ACCEPT_NEXT:#x}
reject:
{clear} mov dword ptr [{L.LOAD_STATE:#x}],0xd
 jmp {L.REJECT_NEXT:#x}
refuse:
{clear} mov dword ptr [{L.ROUTE:#x}],0xe
 jmp {L.REFUSE_NEXT:#x}
retire:
{clear} mov dword ptr [{L.CONTEXT:#x}],0
 jmp {L.RETIRE_NEXT:#x}
{routes}{names}'''


def build(address, chosen=None):
    machine, labels = emitter.assemble(source(chosen), address, 'reset')
    if len(machine) > hotfix.PAGE:
        raise ValueError('Bounded story lobby page exceeded')
    return machine + bytes(hotfix.PAGE - len(machine)), labels


def plan(raw):
    verify(raw)
    machine, labels = build(hotfix.next_page_address(raw))
    patches = [(site, b'\xe9' + hotfix.rel32(site, labels[name]) + b'\x90' * (len(old) - 5))
               for name, (site, old) in zip(L.NAMES, L.SITES)]
    return machine, patches


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)
