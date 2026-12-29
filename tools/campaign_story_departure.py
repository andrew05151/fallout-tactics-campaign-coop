"""TEST BRANCH layer (story missions): travel from a Bunker to an admitted later story (Opus departure investigation,
``poc/alpha4/ALPHA4_OPUS_STORY_DEPARTURE_REPORT.md``).  After Mission 3 the departure acknowledgment says destination 4
(Missions 1-3 complete) and both lobby acceptances expect target 4, so five sites admit the story without changing any
other route:

A. Host click classification: an exact admitted story map path marks the click (``MARK`` + mission number) before the
   original compares.
B. Acknowledgment: a marked click requires destination 4.
C. Commit: a marked click commits the story slot 3 and sets the story word; every other commit clears the word.
D/E. Host and Guest lobby acceptance: lobby slot 3, target 4, a departure from a Bunker (source 1) or from a map after
   an encounter or a resumed cold map (source 4; Sol, departure review) and the admitted story word (the Host also its
   committed 3) take the original lobby binding and set the target to 3, as the encounter variants do with 4.

Only the marker or an admitted story word reaches a new branch; nothing else produces either.
"""
from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_hotfix_layer as hotfix
from tools import campaign_story_table as stories
from tools.campaign_session_lifecycle import offset

import struct

MARK = 0x100                                    # + the mission number: a click value no other path produces
STORY, COOP = 0x1540f64, 0x948000
COMMITTED, SOURCE, TARGET = 0x15a3280, 0x1581fb8, 0x1581fbc
BINDING, BINDING_FAILED = 0x15ecfa5, 0x15ec901
# (name, site, original bytes)
SITES = (
    ('click', 0x160d57b, bytes.fromhex('837bfc257518')),                    # cmp [ebx-4],37 ; jne 0x160d599
    ('acknowledge', 0x163312e, bytes.fromhex('3b5f180f84bfa5fdffe9eca5fdff')),
    ('commit', 0x160d71a, bytes.fromhex('891d80325a01')),                   # mov [committed],ebx
    ('host_accept', 0x16143ac, bytes.fromhex('3b05bc1f58010f847a8dfdff')),  # cmp eax,[target] ; je accept
    ('guest_accept', 0x1614358, bytes.fromhex('3b05bc1f58010f84db8afdff')),
)
HOOK_SPANS = tuple((site, len(old)) for _, site, old in SITES)
CLICK_COMPARE, CLICK_ELSE, CLICK_MARKED = 0x160d581, 0x160d599, 0x160d5f8
ACK_OK, ACK_REFUSED, COMMIT_NEXT = 0x160d6f6, 0x160d728, 0x160d720
HOST_ACCEPTED, HOST_BOUND, HOST_NEXT = 0x15ed132, 0x15ed13f, 0x16143b8
GUEST_ACCEPTED, GUEST_BOUND, GUEST_NEXT = 0x15ece3f, 0x15ece4c, 0x1614364


# The stories this accepted page was emitted with.  Admitting another story in the table must not change these bytes: a
# further story is added by a later tail layer.
FROZEN = ('mission04',)


def admitted():
    return tuple(stories.BY_STEM[stem] for stem in FROZEN)


def verify(raw):
    for name, site, expected in SITES:
        at = offset(raw, site, len(expected))
        if raw[at:at + len(expected)] != expected:
            raise ValueError(f'Exact story departure instruction required at {site:#x} ({name})')


def wide(text):
    return ','.join(str(b) for b in (text + '\0').encode('utf-16-le'))


def source(chosen=None):
    chosen = admitted() if chosen is None else chosen
    if not chosen:
        raise ValueError('An admitted later story is required')
    clicks, data = '', ''
    for story in chosen:
        # only the original map form: the cache form exists once the mission has been entered, and a core mission is left
        # only through its ending, so clicking it answers "unavailable" (Opus ending report; the launcher would refuse)
        for kind, path, original in (('mis', story.source_path, 37),):
            if len(path) != original:
                raise ValueError('Story paths must keep the original compare lengths')
            label = f'{story.stem}_{kind}'
            clicks += f''' cmp dword ptr [ebx-4],{original}
 jne skip_{label}
 mov esi,ebx
 mov edi,offset {label}
 mov ecx,{original + 1}
 repe cmpsw
 jne skip_{label}
 mov ebx,{MARK + story.number}
 jmp {CLICK_MARKED:#x}
skip_{label}:
'''
            data += f'{label}: .byte {wide(path)}\n'
    marks = ''.join(f''' cmp ebx,{MARK + s.number}
 je marked
''' for s in chosen)
    commits = ''.join(f''' cmp ebx,{MARK + s.number}
 jne commit_skip_{s.stem}
 mov dword ptr [{COMMITTED:#x}],3
 mov dword ptr [{STORY:#x}],{s.number}
 jmp {COMMIT_NEXT:#x}
commit_skip_{s.stem}:
''' for s in chosen)

    def acceptance(role, accepted, bound, following, host):
        words = ''.join(f''' cmp dword ptr [{STORY:#x}],{s.number}
 je {role}_story
''' for s in chosen)
        committed = f''' cmp dword ptr [{COMMITTED:#x}],3
 jne {following:#x}
''' if host else ''
        return f'''# EAX = the lobby slot
{role}_accept:
 cmp eax,dword ptr [{TARGET:#x}]
 je {accepted:#x}
 cmp eax,3
 jne {following:#x}
 cmp dword ptr [{TARGET:#x}],4
 jne {following:#x}
 cmp dword ptr [{SOURCE:#x}],1
 je {role}_source
 cmp dword ptr [{SOURCE:#x}],4
 jne {following:#x}
{role}_source:
{words} jmp {following:#x}
{role}_story:
{committed} call {BINDING:#x}
 test eax,eax
 jz {BINDING_FAILED:#x}
 mov dword ptr [{TARGET:#x}],3
 jmp {bound:#x}
'''
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global click,acknowledge,commit,host_accept,guest_accept
# EBX = the clicked path (probed for 38 UTF-16 units); ESI/EDI/ECX are reloaded by every original compare.
click:
{clicks} cmp dword ptr [ebx-4],37
 jne {CLICK_ELSE:#x}
 jmp {CLICK_COMPARE:#x}
# EBX = the classified click, [EDI+0x18] = the acknowledged destination.
acknowledge:
{marks} cmp ebx,dword ptr [edi+0x18]
 je {ACK_OK:#x}
 jmp {ACK_REFUSED:#x}
marked:
 cmp dword ptr [edi+0x18],4
 je {ACK_OK:#x}
 jmp {ACK_REFUSED:#x}
commit:
{commits} mov dword ptr [{COMMITTED:#x}],ebx
 mov dword ptr [{STORY:#x}],0
 jmp {COMMIT_NEXT:#x}
{acceptance('host', HOST_ACCEPTED, HOST_BOUND, HOST_NEXT, True)}{acceptance('guest', GUEST_ACCEPTED, GUEST_BOUND, GUEST_NEXT, False)}{data}'''


def build(address, chosen=None):
    machine, labels = emitter.assemble(source(chosen), address, 'click')
    if len(machine) > hotfix.PAGE:
        raise ValueError('Bounded story departure page exceeded')
    return machine + bytes(hotfix.PAGE - len(machine)), labels


def plan(raw):
    verify(raw)
    machine, labels = build(hotfix.next_page_address(raw))
    patches = [(site, b'\xe9' + hotfix.rel32(site, labels[name]) + b'\x90' * (len(old) - 5))
               for name, site, old in SITES]
    return machine, patches


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)
