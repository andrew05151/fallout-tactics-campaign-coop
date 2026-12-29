"""Alpha 4 layer: the later stories' authored forced speech plays in co-op.

The stock ``ActionForceSpeech`` returns at once in a multiplayer World.  ``campaign_tactical_force_speech`` restores it for the
exact unit/node pairs of Freeport and Rock Falls; the pairs of the later stories matched nothing there, so the Macomb pilot
briefing and bandit lines, Quincy's captives and guards, Mardin's confrontation, the St. Louis rescue greeting and the
Jefferson scenes were silently skipped while their triggers' other actions ran (integrated review, 2026-12-01, finding 2).

One tail page in front of that handler: for the admitted lobby story (``campaign_story_lobby.STORY``) in the shared story
context it holds that mission's authored pairs and each node's original presentation type, and applies the accepted
handler's own guards: current multiplayer World, no presentation lease, a readable native action, the story context's World
and membership checks.  A non-modal line runs the stock action body.  A modal one also needs no open window and takes the
same lease, so the accepted close routes and release serve it.  Everything else continues at the accepted handler with every
register and flag as found.  Blocking behaviour stays the action's own.

One site: ``0x684e6e``, re-pointed from the accepted handler.  ``EVENTS`` is checked against the original mission files by
``tests/test_campaign_story_force_speech.py``.
"""
import struct

from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_hotfix_layer as hotfix
from tools.campaign_session_lifecycle import offset

SITE = 0x684e6e
PREVIOUS = 0x161d600               # the accepted Freeport / Rock Falls handler
BODY = 0x684e74                    # the stock Force Speech body behind the multiplayer return
MATCH = 0x161d882                  # that page's string comparison wrapper (EAX string, EDX literal, ECX bytes, EBP World)
READABLE = 0x15bb54b
IN_WORLD, MEMBERS = 0x15d84df, 0x15d8515                 # the story context's World and membership checks
CONTEXT, WORLD, GAME, LEASE = 0xd02000, 0x8bc564, 0x8bc384, 0x94528c
STORY = 0x1540f64                  # campaign_story_lobby.STORY: the admitted later story, else 0
ACTION_VTABLE, MULTIPLAYER, WINDOW, SHARED = 0x82b708, 0x7c9, 0x136, 3
HOOK_SPANS = ((SITE, 6),)
# The accepted handler's guard and comparison code this layer stands in front of and reuses.
PREVIOUS_PAGE = (PREVIOUS, 0x161d8bc - PREVIOUS, '37af914a225cb3c6223f3bc0c5e7e26f9280ca3aa119f45047587763354f8d29')

# story number: (unit tag, speech node, modal), from the original mission file
EVENTS = {
    4: (('Car giving guy', 'nPilot_MainDialogue', 1), ('Phillip', 'Phillip_C00_W', 1),
        ('mystery bandit', 'nKeyBanditOffer', 0), ('mystery bandit', 'nKeyBandit_BlurtsLocation', 0),
        ('mystery bandit', 'nKeyBandit_GetsAngry', 0)),
    6: (('Evita', 'Evita_E', 0), ('Evita_Captor', 'Beastlord01_F', 0), ('Evita_Captor', 'Beastlord01_K', 0),
        ('Evita_Top_Patrol_WP', 'Beastlord02_K', 0), ('Felix_Comm', 'Duff_A00_W', 1),
        ('Gen_Captors', 'Beastlord04_D', 0), ('Hillary', 'HIllary_D03_W', 1), ('Hillary', 'Hillary_D00_W', 1),
        ('Hillary', 'Hillary_D01_W', 1), ('Hillary', 'Hillary_E00_W', 1), ('Hillary', 'Hillary_E02_W', 1),
        ('Hillary', 'Hillary_H00_W', 1), ('Hillary Captor', 'Beastlord03_K', 0),
        ('Hillary Commander', 'Beastlord02_K', 0), ('Hillary Front Guard', 'Beastlord01_K', 0),
        ('Mayor_Front_Patrol_WP', 'Beastlord03_K', 0)),
    7: (('BLMaster', 'Dar_D', 1), ('BLMaster', 'Dar_Greeting', 1), ('BLMaster', 'Dar_Matriarch', 1),
        ('Matriarch', 'Mother_Caged', 1)),
    9: (('CS_Interogator', 'Tocca01', 1), ('CS_Solo', 'Solo_Rescue_WIN', 1), ('NPC_Burke', 'BurkeDying', 1),
        ('SM_Badass', 'Wounded_BOS01_FL', 0)),
    10: (('Erkal', 'Scientist_SitC', 1), ('Thelma', 'Commander_SitA00', 1)),
}


def verify(raw):
    at = offset(raw, SITE, 6)
    if raw[at] != 0xe9 or raw[at + 5] != 0x90 or hotfix.jump_target(raw, SITE) != PREVIOUS:
        raise ValueError(f'Exact accepted Force Speech route required at {SITE:#x}')
    import hashlib
    address, size, digest = PREVIOUS_PAGE
    at = offset(raw, address, size)
    if hashlib.sha256(raw[at:at + size]).hexdigest() != digest:
        raise ValueError('Exact accepted Force Speech handler required')


def tables(events=EVENTS):
    """Rows of ``modal, unit, unit bytes, node, node bytes`` per story, then one copy of each literal."""
    literals, rows = {}, []

    def literal(value):
        if value not in literals:
            literals[value] = (f'text_{len(literals)}', (value + '\0').encode('utf-16-le'))
        label, raw = literals[value]
        return label, len(raw)

    for story, pairs in events.items():
        lines = [f'.balign 4\nstory_{story}:']
        for unit, node, modal in pairs:
            (first, size), (second, length) = literal(unit), literal(node)
            lines.append(f' .long {int(modal)},{first},{size},{second},{length}')
        rows.append('\n'.join(lines))
    rows += [f'{label}: .byte ' + ','.join(map(str, raw)) for label, raw in literals.values()]
    return '\n'.join(rows)


def source(events=EVENTS):
    select = ''.join(f''' cmp dword ptr [{STORY:#x}],{story}
 jne skip_{story}
 mov esi,offset story_{story}
 mov ebx,{len(pairs)}
 jmp next_event
skip_{story}:
''' for story, pairs in events.items())
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global force
# Entry: the flags of the stock multiplayer test, ESI = the World, EDI = the action.
force:
 pushfd
 pushad
 test dword ptr [esp+32],0x40
 jnz previous
 cmp dword ptr [{CONTEXT:#x}],{SHARED}
 jne previous
 cmp esi,[{WORLD:#x}]
 jne previous
 cmp byte ptr [esi+{MULTIPLAYER:#x}],1
 jne previous
 cmp dword ptr [{LEASE:#x}],0
 jne previous
 mov ebp,esi
 mov eax,edi
 mov edx,0x13
 call {READABLE:#x}
 test eax,eax
 jz previous
 cmp dword ptr [edi],{ACTION_VTABLE:#x}
 jne previous
 call {IN_WORLD:#x}
 test eax,eax
 jz previous
 call {MEMBERS:#x}
 test eax,eax
 jz previous
{select} jmp previous
next_event:
 mov eax,[edi+0xb]
 mov edx,[esi+4]
 mov ecx,[esi+8]
 call {MATCH:#x}
 test eax,eax
 jz other
 mov eax,[edi+0xf]
 mov edx,[esi+12]
 mov ecx,[esi+16]
 call {MATCH:#x}
 test eax,eax
 jnz matched
other:
 add esi,20
 dec ebx
 jnz next_event
previous:
 popad
 popfd
 jmp {PREVIOUS:#x}
matched:
 cmp dword ptr [esi],0
 je native
 mov eax,[{GAME:#x}]
 mov edx,0x140
 call {READABLE:#x}
 test eax,eax
 jz previous
 mov eax,[{GAME:#x}]
 cmp dword ptr [eax+{WINDOW:#x}],0
 jne previous
 cmp ebp,[{WORLD:#x}]
 jne previous
 # The lease of the accepted handler: context, World and the Force Speech frame (52 bytes above it, 36 of saved state here).
 mov dword ptr [{LEASE:#x}],{SHARED}
 mov [{LEASE + 4:#x}],ebp
 lea eax,[esp+88]
 mov [{LEASE + 12:#x}],eax
native:
 popad
 popfd
 jmp {BODY:#x}
{tables(events)}
'''


def build(address, events=EVENTS):
    machine, labels = emitter.assemble(source(events), address, 'force')
    if len(machine) > hotfix.PAGE:
        raise ValueError('Bounded story speech page exceeded')
    return machine + bytes(hotfix.PAGE - len(machine)), labels


def plan(raw):
    verify(raw)
    machine, labels = build(hotfix.next_page_address(raw))
    return machine, [(SITE, b'\xe9' + hotfix.rel32(SITE, labels['force']) + b'\x90')]


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)
