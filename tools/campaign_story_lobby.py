"""TEST BRANCH layer (story missions).  The lobby half of step 2: a second story lobby name (Macomb) shares the story
slot (lobby index and context 3) with Rock Falls, and the story and Guest-team words follow the lobby actually seen.

* Every lobby configuration first clears the story and Guest-team words, then the exact name match sets them: both games
  derive them from the same lobby name before the header check reads the team (Sol, story port round 2).  A refused lobby,
  the session retirement and every switch to single player or multiplayer clear them again.
* The context classifier accepts the exact Macomb name as context 3 in the co-op route only.
* The name has the same length as Rock Falls', so every original readability probe and comparison length covers it.
* The Host's Load path chooses the Macomb name when the Host's Load reply carries story 4 (the first reserved word of the
  reply record, which every other Load writes as zero); the reply check accepts that word only with context 3 and sets the
  story and team words from it, and the lobby configuration derives them again from the name.  The World-side name check
  follows the story word.  The launcher writes no process memory.

With the words zero every site behaves as before.  The two other literal users (``0x16140ba``, ``0x16140fb``) are dead
copies that nothing jumps to.
"""
from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_hotfix_layer as hotfix
from tools import campaign_story_table as stories
from tools.campaign_session_lifecycle import offset

from tools import campaign_story_team as team

MACOMB = 4                                       # story word: the mission number
STORY = 0x1540f64                                # zero-fill word beside the Guest-team word
REPLY_STORY, REPLY_CONTEXT = 0xd1b11c, 0xd1b118  # first reserved word and context word of the Host's Load reply
NAME = stories.BY_STEM['mission04'].lobby                   # as long as Rock Falls'
CONTEXT, LOBBY_INDEX, ROUTE = 0xd02000, 0xd0a03c, 0xd0a000
COOP = 0x948000                                  # 1 in the co-op route

RESET_SITE, RESET_OLD = 0xd09032, bytes.fromhex('c70500a0d00001000000')   # mov dword [0xd0a000],1
RESET_NEXT = 0xd0903c
CHAIN_SITE, CHAIN_OLD = 0xd09159, bytes.fromhex('e9a21e9200')             # jmp 0x162b000 (after the Rock Falls match)
CHAIN_NEXT, MATCHED = 0x162b000, 0xd0915e
CLASS_SITE, CLASS_OLD = 0xd004db, bytes.fromhex('56bf2a08d000')           # push esi ; mov edi,rockfalls
CLASS_NEXT, CLASS_DONE = 0xd004e1, 0xd004f8
HOST_SITE, HOST_OLD = 0x163387c, bytes.fromhex('bf2e265d01')              # mov edi,rockfalls (ASCII)
HOST_ROCKFALLS, HOST_NEXT = 0x15d262e, 0x15d14bf
WORLD_SITE, WORLD_OLD = 0x16338de, bytes.fromhex('bf8a07c300')            # mov edi,rockfalls (UTF-16)
WORLD_ROCKFALLS, WORLD_NEXT = 0xc3078a, 0x16338e3
# the reply check of the reserved words: mov esi,first ; mov ecx,8 (then the difficulty word)
REPLY_SITE, REPLY_OLD = 0x16241ca, bytes.fromhex('be1cb1d100b908000000')
REPLY_NEXT = 0x16241d4
# the Load reply's acceptance (after every field check) and refusal
ACCEPT_SITE, ACCEPT_OLD, ACCEPT_NEXT = 0x15d1491, bytes.fromhex('c70500b0d10003000000'), 0x15d149b
REJECT_SITE, REJECT_OLD, REJECT_NEXT = 0x15d1504, bytes.fromhex('c70500b0d1000d000000'), 0x15d150e
LOAD_STATE = 0xd1b000
# the lobby refusal, the session retirement's context clear and the co-op route clears (menus, failed entry)
REFUSE_SITE, REFUSE_OLD, REFUSE_NEXT = 0xd09479, bytes.fromhex('c70500a0d0000e000000'), 0xd09483
RETIRE_SITE, RETIRE_OLD, RETIRE_NEXT = 0x160da5b, bytes.fromhex('c7050020d00000000000'), 0x160da65
ROUTE_SITES = (0xd0d1df, 0xd0d22e, 0xd0d25c, 0xd0d289, 0x947002)                 # the last: main-menu constructor
ROUTE_OLD = bytes.fromhex('c7050080940000000000')                       # mov dword [0x948000],0
SITES = (((RESET_SITE, RESET_OLD), (CHAIN_SITE, CHAIN_OLD), (CLASS_SITE, CLASS_OLD), (HOST_SITE, HOST_OLD),
          (WORLD_SITE, WORLD_OLD), (REPLY_SITE, REPLY_OLD), (REFUSE_SITE, REFUSE_OLD), (RETIRE_SITE, RETIRE_OLD),
          (ACCEPT_SITE, ACCEPT_OLD), (REJECT_SITE, REJECT_OLD))
         + tuple((site, ROUTE_OLD) for site in ROUTE_SITES))
NAMES = ('reset', 'chain', 'classify', 'host', 'world', 'reply', 'refuse', 'retire', 'accept', 'reject') + tuple(
    f'route_{n}' for n in range(len(ROUTE_SITES)))
HOOK_SPANS = tuple((site, len(old)) for site, old in SITES)


def verify(raw):
    for site, expected in SITES:
        at = offset(raw, site, len(expected))
        if raw[at:at + len(expected)] != expected:
            raise ValueError(f'Exact story lobby instruction required at {site:#x}')
    at = offset(raw, HOST_SITE + 5, 5)                                     # jmp the Host path continuation
    if raw[at:at + 5] != b'\xe9' + hotfix.rel32(HOST_SITE + 5, HOST_NEXT):
        raise ValueError('Exact Host lobby path continuation required')
    if STORY.to_bytes(4, 'little') in raw:
        raise ValueError('The story word must be unused by the image')


assert len(NAME) == len('missions/alpha02-continuation/RockFalls-Base.mis')


def wide(text):
    return ','.join(str(b) for b in (text + '\0').encode('utf-16-le'))


def source():
    exact = 2 * (len(NAME) + 1)
    clear = f''' mov dword ptr [{STORY:#x}],0
 mov dword ptr [{team.DELTA:#x}],0
'''
    routes = ''.join(f'''.global route_{n}
route_{n}:
{clear} mov dword ptr [{COOP:#x}],0
 jmp {site + len(ROUTE_OLD):#x}
''' for n, site in enumerate(ROUTE_SITES))
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global reset,chain,classify,host,world,reply,refuse,retire,accept,reject
# Each lobby configuration starts with Rock Falls' values (MOV leaves the flags, here and in every clearing stub).
reset:
{clear} mov dword ptr [{ROUTE:#x}],1
 jmp {RESET_NEXT:#x}
# EBX = the lobby name, [EBX-4] its length.  EAX/ECX/ESI/EDI are reloaded by every later comparison.  Exact bytes.
chain:
 cmp dword ptr [ebx-4],{len(NAME)}
 jne chain_next
 mov esi,ebx
 mov edi,offset exact_name
 mov ecx,{2 * len(NAME)}
 cld
 repe cmpsb
 jne chain_next
 mov dword ptr [{STORY:#x}],{MACOMB}
 mov dword ptr [{team.DELTA:#x}],{team.SHARED_DELTA}
 mov dword ptr [{LOBBY_INDEX:#x}],3
 jmp {MATCHED:#x}
chain_next:
 jmp {CHAIN_NEXT:#x}
# ESI = the lobby name (probed for the Rock Falls length): exact bytes, as the original compares.  Co-op route only.
classify:
 cmp dword ptr [{COOP:#x}],1
 jne classify_next
 push esi
 mov edi,offset exact_name
 mov ecx,{exact}
 cld
 repe cmpsb
 pop esi
 jne classify_next
 mov dword ptr [{CONTEXT:#x}],3
 jmp {CLASS_DONE:#x}
classify_next:
 push esi
 mov edi,{0xd0082a:#x}
 jmp {CLASS_NEXT:#x}
# The Host's Load lobby path (ASCII).  Only the story slot keeps EDI; the continuation overrides it for contexts 1 and 2.
host:
 mov edi,{HOST_ROCKFALLS:#x}
 cmp dword ptr [{REPLY_STORY:#x}],{MACOMB}
 jne host_next
 mov edi,offset ascii_name
host_next:
 jmp {HOST_NEXT:#x}
# The loaded World's lobby name check (shared by context 3 and encounters).
world:
 mov edi,{WORLD_ROCKFALLS:#x}
 cmp dword ptr [{CONTEXT:#x}],3
 jne world_next
 cmp dword ptr [{STORY:#x}],{MACOMB}
 jne world_next
 mov edi,offset exact_name
world_next:
 jmp {WORLD_NEXT:#x}
# The reserved reply words must be zero, except story 4 in the first with context 3.  Nothing is published here: the
# words are cleared, and set only once every reply field has been accepted.
reply:
{clear} mov esi,{REPLY_STORY:#x}
 mov ecx,8
 cmp dword ptr [{REPLY_STORY:#x}],{MACOMB}
 jne reply_next
 cmp dword ptr [{REPLY_CONTEXT:#x}],3
 jne reply_next
 add esi,4
 dec ecx
reply_next:
 jmp {REPLY_NEXT:#x}
accept:
{clear} cmp dword ptr [{REPLY_STORY:#x}],{MACOMB}
 jne accept_next
 cmp dword ptr [{REPLY_CONTEXT:#x}],3
 jne accept_next
 mov dword ptr [{STORY:#x}],{MACOMB}
 mov dword ptr [{team.DELTA:#x}],{team.SHARED_DELTA}
accept_next:
 mov dword ptr [{LOAD_STATE:#x}],3
 jmp {ACCEPT_NEXT:#x}
reject:
{clear} mov dword ptr [{LOAD_STATE:#x}],0xd
 jmp {REJECT_NEXT:#x}
refuse:
{clear} mov dword ptr [{ROUTE:#x}],0xe
 jmp {REFUSE_NEXT:#x}
retire:
{clear} mov dword ptr [{CONTEXT:#x}],0
 jmp {RETIRE_NEXT:#x}
{routes}exact_name: .byte {wide(NAME)}
ascii_name: .asciz "{NAME}"
'''


def build(address):
    machine, labels = emitter.assemble(source(), address, 'reset')
    if len(machine) > hotfix.PAGE:
        raise ValueError('Bounded story lobby page exceeded')
    return machine + bytes(hotfix.PAGE - len(machine)), labels


def plan(raw):
    verify(raw)
    machine, labels = build(hotfix.next_page_address(raw))
    patches = [(site, b'\xe9' + hotfix.rel32(site, labels[name]) + b'\x90' * (len(old) - 5))
               for name, (site, old) in zip(NAMES, SITES)]
    return machine, patches


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)
