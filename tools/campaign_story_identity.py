"""TEST BRANCH layer (story missions).  Step 1 of ``../ALPHA4_OPUS_STORY_ARCHITECTURE_REPORT.md``: the co-op pages'
"this is Mission 3" tests accept every admitted story mission of the shared story context, chosen by the two digits of the
campaign's current mission name (the method of layer 52 for Bunkers).

Sites (Beta 5 composition, verified by disassembly): eleven live comparisons of a mission path with a Mission 3 literal,
one comparison on a page the Dev3 reach report did not reach (``0xc41060``), and the producer of the staged cache path for
the World-load route (``0x16339d5``, story context only; the Bunker and encounter producers are other instructions).

Rule.  Each comparison loads its literal with a five-byte ``mov edi,imm32``; that becomes a ``call`` to a selector that
returns, in EDI, the literal of the **admitted lobby story** (the story word of ``campaign_story_lobby``, set only by the
Host's Load reply or the lobby name), else Mission 3's own literal bytes.  A campaign path or cache of any other mission
than the admitted lobby's therefore fails the unchanged comparison (Sol, story layers: bind the lobby, the campaign path
and the staged World to one admission).  The producer becomes a ``call`` that leaves that story's staged cache path on the
stack.  With the story word zero, or ``admitted=('03',)``, every site answers as today.

What this does NOT do: classify a lobby, admit a departure, prepare or validate a World, or change team, controller-width,
vehicle or content rules.  A build with a second admitted story is meaningless without steps 2-6.
"""
import struct

from tools import campaign_story_lobby as lobby
from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_hotfix_layer as hotfix
from tools import campaign_story_table as stories
from tools.campaign_session_lifecycle import offset

SAV = 'user/$$current$$/mission{}.sav'               # campaign cache name (UTF-16 in the game)
MIS = 'campaigns/missions/core/mission{}.mis'        # original map and world-map location
STAGED = 'user/alpha02-continuation/mission{}.sav'   # staged cache of the World-load route (ASCII)
BASE = '03'
KNOWN = ('03', '04', '05', '06', '07', '08', '09', '10', '11', '12', '15', '16', '17', '19')   # validation only; emits nothing
SAV_DIGIT, MIS_DIGIT = SAV.index('{'), MIS.index('{')

# (site, template, Mission 3 literal address, count of the following compare, unit)
COMPARES = (
    (0xc301d5, 'sav', 0xc307ec, 0x3e, 1), (0xc40086, 'sav', 0xc40881, 0x3e, 1), (0xc41060, 'sav', 0xc410a4, 0x3e, 1),
    (0xc425fc, 'sav', 0xc42aa6, 0x3e, 1), (0xc430ff, 'sav', 0xc43616, 0x3e, 1), (0x15b4590, 'mis', 0x15b4631, 0x26, 2),
    (0x15b45ca, 'sav', 0x15b46bb, 0x1f, 2), (0x15d311e, 'sav', 0x15d3609, 0x3e, 1), (0x15d80ec, 'sav', 0x15d84a1, 0x3e, 1),
    (0x160d5a1, 'mis', 0x160d85e, 0x26, 2), (0x160d5dd, 'sav', 0x160d8e8, 0x1f, 2), (0x1610127, 'sav', 0x161066d, 0x3e, 1),
)
PUSH_SITE, PUSH_LITERAL = 0x16339d5, 0xc30762
HOOK_SPANS = tuple((site, 5) for site, *_ in COMPARES) + ((PUSH_SITE, 5),)
COMPARE_TAIL = {1: b'\xf3\xa6', 2: b'\x66\xf3\xa7'}


def wide(text):
    return (text + '\0').encode('utf-16-le')


def check(admitted):
    if BASE not in admitted or len(set(admitted)) != len(admitted) or any(n not in KNOWN for n in admitted):
        raise ValueError('Mission 3 must stay admitted and every admitted number must name an original story')


def verify(raw):
    for site, template, literal, count, unit in COMPARES:
        expected = b'\xbf' + struct.pack('<I', literal) + b'\xb9' + struct.pack('<I', count)
        at = offset(raw, site, len(expected) + 4)
        tail = raw[at + len(expected):at + len(expected) + 4]
        if raw[at:at + len(expected)] != expected or not (tail.startswith(COMPARE_TAIL[unit])
                                                          or tail.startswith(b'\xfc' + COMPARE_TAIL[unit])):
            raise ValueError(f'Exact Mission 3 name comparison required at {site:#x}')       # refuses a second application
        name = wide((SAV if template == 'sav' else MIS).format(BASE))
        if count * unit != len(name):
            raise ValueError(f'Comparison length differs at {site:#x}')
        at = offset(raw, literal, len(name))
        if raw[at:at + len(name)] != name:
            raise ValueError(f'Exact Mission 3 literal required behind {site:#x}')
    name = STAGED.format(BASE).encode() + b'\0'
    for address, expected in ((PUSH_SITE, b'\x68' + struct.pack('<I', PUSH_LITERAL)), (PUSH_LITERAL, name)):
        at = offset(raw, address, len(expected))
        if raw[at:at + len(expected)] != expected:
            raise ValueError('Exact staged story cache route required')


def source(admitted):
    check(admitted)

    def selector(template):
        # EDI <- literal of the admitted lobby story, else Mission 3's.  Flags and every other register preserved.
        chosen = ''.join(f''' cmp dword ptr [{lobby.STORY:#x}],{int(n)}
 jne {template}_skip_{n}
 mov edi,offset {template}_{n}
 popfd
 ret
{template}_skip_{n}:
''' for n in admitted if n != BASE)
        return f'''.global sel_{template}
sel_{template}:
 pushfd
{chosen} mov edi,offset {template}_{BASE}
 popfd
 ret
'''

    def data(prefix, template, encode):
        return ''.join(f'{prefix}_{n}: .byte ' + ','.join(map(str, encode(template.format(n)))) + '\n' for n in admitted)

    staged = ''.join(f''' cmp dword ptr [{lobby.STORY:#x}],{int(n)}
 jne staged_skip_{n}
 mov ecx,offset staged_{n}
 jmp staged_done
staged_skip_{n}:
''' for n in admitted if n != BASE)
    return f'''.intel_syntax noprefix
.section .text,"ax"
{selector('sav')}{selector('mis')}
# Replaces `push offset staged Mission 3 cache`: on return the stack holds the staged cache path of the admitted lobby
# story.  Every register and the flags are preserved.
.global stage_path
stage_path:
 xchg eax,dword ptr [esp]
 push eax
 push ecx
 pushfd
 mov ecx,offset staged_{BASE}
{staged}staged_done:
 popfd
 mov eax,dword ptr [esp+8]
 mov dword ptr [esp+8],ecx
 pop ecx
 ret
.balign 2
{data('sav', SAV, wide)}{data('mis', MIS, wide)}{data('staged', STAGED, lambda text: text.encode() + bytes(1))}'''


def build(address, admitted=(BASE,)):
    # (the composition passes the admitted set; the default is the unchanged product behaviour)
    machine, labels = emitter.assemble(source(admitted), address, 'sel_sav')
    if len(machine) > hotfix.PAGE:
        raise ValueError('Bounded story identity page exceeded')
    return machine + bytes(hotfix.PAGE - len(machine)), labels


def product_admitted():
    """Mission 3 plus the later stories this accepted page was emitted with (Macomb).  Frozen: a further story is added by a
    later tail layer, never by changing these bytes."""
    return (BASE, '04')


def plan(raw, admitted=None):
    admitted = product_admitted() if admitted is None else admitted
    verify(raw)
    machine, labels = build(hotfix.next_page_address(raw), admitted)
    patches = [(site, b'\xe8' + hotfix.rel32(site, labels[f'sel_{template}'])) for site, template, *_ in COMPARES]
    patches.append((PUSH_SITE, b'\xe8' + hotfix.rel32(PUSH_SITE, labels['stage_path'])))
    return machine, patches


def _append(raw, admitted=None):
    machine, patches = plan(raw, admitted)
    return hotfix.append_page(raw, machine, patches)
