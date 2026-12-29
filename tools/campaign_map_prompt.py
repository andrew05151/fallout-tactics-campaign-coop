"""Alpha 3.1 hotfix 3, layer 12: the Guest is told, explicitly and truthfully, when the Host has an encounter prompt or menu open.

Nov 23 playtest: the Guest saw no notification while the Host handled an encounter prompt.  The curtain's Guest banner (kind 1 on the
world map) was driven by a stall heuristic (no new map packet for 1.5 s), but a native two-client run of the layer-9 image showed the
Host keeps streaming map updates while the prompt is open (a stock ``WBOSMessageBox`` run in a nested RunLoop under the map window,
Opus 5.5 report D in ``poc/alpha31-hotfix3/opus/D_REPORT.md``): the Guest's applied sequence rose about five times a second during the
whole prompt, the stall never fired, and the banner never painted.

Host: the reserved payload word (``W+152``, payload+56, formerly always 0) now carries two bits read from live Host state in ``poll``:
bit 0 = the encounter prompt is open (top of the window-manager modal stack is a ``WBOSMessageBox`` parented to the map root, the
world window's encounter notice counter is at least 8 and travel is off), bit 1 = the Host world-map menu or quick-save is open
(``child+0xff`` pause byte set).  ``validate`` accepts 0..3 (was exactly 0) and the payload version becomes 3 so a build mix fails
closed.  Guest: ``apply`` stores the received word at ``W+220`` and the map banner evaluator shows kind 1 (" Encounter pending -
waiting for Host ") for bit 0 and kind 2 (the existing " Saving or Host menu - waiting ") for bit 1.  The old 1.5 s silence fallback
on the world map is removed: it could only claim "encounter pending" for causes the Guest cannot know, so a banner now appears only
when the Host reports it.
"""
import struct

from tools import campaign_bunker_handoff as terminal
from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_hotfix_layer as hotfix
from tools import campaign_loading_curtain as curtain
from tools.campaign_session_lifecycle import offset

W = 0x15b2000
SEND_SITE, SEND_OLD = 0x15b03f6, bytes.fromhex('c70598205b0100000000')            # mov dword ptr [W+152],0
VALIDATE_SITE, VALIDATE_OLD = 0x15b051b, bytes.fromhex('837e38000f85')             # cmp dword ptr [esi+0x38],0 ; jne bad
APPLY_SITE, APPLY_OLD = 0x15b0536, bytes.fromhex('a334205b01')                     # mov [W+52],eax
CURTAIN_BASE = 0x1632000
BANNER_SITE, BANNER_OLD = 0x16321e8, bytes.fromhex('a134205b0185c07447bbdc050000')  # be_map: mov eax,[W+52] ; test ; jz be_off ; mov ebx,1500
BANNER_OFF = 0x1632238                                                              # be_off: xor eax,eax ; pop ebx ; ret
STAMP_VERSION, VALIDATE_VERSION = 0x15b0373, 0x15b04a0                              # layer 9 raised these to 2
FLAG_WORD = W + 220                                                                 # free words of the map-update data page:
FLAG_TICK = W + 224                                                                 # GetTickCount of the last apply that stored the word
EXPIRY_MS = 2500                                                                    # the Host streams every ~200 ms; older flags are stale
TICK = 0x7fc14c                                                                     # kernel32!GetTickCount IAT slot (as the map-update page uses it)
MESSAGE_BOX, WINDOW_MANAGER, WORLD_WINDOW = 0x827ce8, 0x832878, 0x82db04
CONTEXT = {
    0x15b0400: bytes.fromhex('be60205b01'),                                         # mov esi,0x15b2060 (after the stamp)
    0x15b0525: bytes.fromhex('b801000000c3'),                                       # validate: mov eax,1 ; ret
    0x15b053b: bytes.fromhex('83c614'),                                             # add esi,0x14
    0x16321f1: bytes.fromhex('bbdc050000ba01'),                                     # be_map continued: mov ebx,1500 ; mov edx,1
}


def readable():
    """The page's own IsBadReadPtr-style helper (EAX=pointer, EDX=size -> EAX 0/1), as the map-update page calls it."""
    return terminal.cache_code()[1]['readable']


def verify(raw):
    for address, expected in ((SEND_SITE, SEND_OLD), (VALIDATE_SITE, VALIDATE_OLD), (APPLY_SITE, APPLY_OLD),
                              (BANNER_SITE, BANNER_OLD), (STAMP_VERSION, b'\x02'), (VALIDATE_VERSION, b'\x02'), *CONTEXT.items()):
        at = offset(raw, address, len(expected))
        if raw[at:at + len(expected)] != expected:
            raise ValueError(f'Exact hotfix-3 map-update bytes required at {address:#x}')
    for word in (FLAG_WORD, FLAG_TICK):
        at = offset(raw, word, 4)
        if raw[at:at + 4] != bytes(4):
            raise ValueError('Unused map-update flag words required')
    helper = readable()
    start = offset(raw, 0x15b0000, 0x2000)
    page = raw[start:start + 0x2000]
    calls = {0x15b0000 + i + 5 + struct.unpack_from('<i', page, i + 1)[0] for i in range(len(page) - 5) if page[i] == 0xe8}
    if helper not in calls:
        raise ValueError('The map-update page must call the readable helper used by the stub')


def source():
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global host_modal_word,store_flag,banner_flag
# Host poll: store the modal bits for payload word 14.  Registers: EBX preserved, EAX/ECX/EDX dead after the site.
host_modal_word:
 push ebx
 xor ebx,ebx
 mov ecx,[{W + 20:#x}]
 cmp byte ptr [ecx+0xff],0
 je hm_prompt
 mov ebx,2
 jmp hm_store
hm_prompt:
 cmp dword ptr [ecx+0x11a],8
 jl hm_store
 cmp byte ptr [ecx+0x101],0
 jne hm_store
 mov eax,[{W + 16:#x}]
 mov ecx,[eax+0xb7]
 mov eax,ecx
 mov edx,0x177
 call {readable():#x}
 test eax,eax
 jz hm_store
 cmp dword ptr [ecx],{WINDOW_MANAGER:#x}
 jne hm_store
 mov ecx,[ecx+0x173]
 mov eax,ecx
 mov edx,0x18
 call {readable():#x}
 test eax,eax
 jz hm_store
 cmp dword ptr [ecx],{MESSAGE_BOX:#x}
 jne hm_store
 mov eax,[{W + 16:#x}]
 cmp [ecx+0x14],eax
 jne hm_store
 mov ebx,1
hm_store:
 mov [{W + 152:#x}],ebx
 pop ebx
 ret
# Guest apply: the displaced 'mov [W+52],eax' plus the received modal bits and their arrival time (ESI = payload; EAX/ECX/EDX dead).
store_flag:
 mov [{W + 52:#x}],eax
 mov edx,[esi+0x38]
 mov [{FLAG_WORD:#x}],edx
 call [{TICK:#x}]
 mov [{FLAG_TICK:#x}],eax
 ret
# Guest banner evaluator, world-map branch (entered from be_map with the curtain's 'push ebx' frame): explicit bits only.
banner_flag:
 mov eax,[{W + 52:#x}]
 test eax,eax
 jz banner_off
 mov ebx,[{FLAG_WORD:#x}]
 test ebx,3
 jz banner_off
 call [{TICK:#x}]
 sub eax,[{FLAG_TICK:#x}]
 cmp eax,{EXPIRY_MS}
 ja banner_off                          # stale: the Host stopped reporting (never hold the Guest's screen on an old flag)
 test ebx,1
 jnz banner_encounter
 jmp banner_menu
banner_off:
 jmp {BANNER_OFF:#x}
banner_encounter:
 mov eax,1
 pop ebx
 ret
banner_menu:
 mov eax,2
 pop ebx
 ret
'''


def build(address):
    machine, labels = emitter.assemble(source(), address, 'host_modal_word')
    if len(machine) > hotfix.PAGE:
        raise ValueError('Bounded map-prompt page exceeded')
    return machine + bytes(hotfix.PAGE - len(machine)), labels


def plan(raw):
    verify(raw)
    machine, labels = build(hotfix.next_page_address(raw))
    call = lambda site, name: b'\xe8' + hotfix.rel32(site, labels[name])
    return machine, [
        (SEND_SITE, call(SEND_SITE, 'host_modal_word') + b'\x90' * 5),
        (VALIDATE_SITE + 3, b'\x03'),                      # cmp dword ptr [esi+0x38],3
        (VALIDATE_SITE + 5, b'\x87'),                      # jne -> ja
        (APPLY_SITE, call(APPLY_SITE, 'store_flag')),
        (BANNER_SITE, b'\xe9' + hotfix.rel32(BANNER_SITE, labels['banner_flag'])),
        (STAMP_VERSION, b'\x03'),
        (VALIDATE_VERSION, b'\x03'),
    ]


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)


# Literal constants (the launcher has no assembler); verified against the plan in tests.  The two version bytes are layer 9's spans.
HOOK_SPANS = ((0x15b03f6, 10), (0x15b051e, 1), (0x15b0520, 1), (0x15b0536, 5), (0x16321e8, 5))
