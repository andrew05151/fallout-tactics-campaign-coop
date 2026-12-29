"""Alpha 3.2 layer 26: the Host chooses the premade protagonist with one of five NEW buttons in the co-op submenu.

Why not the lobby chooser (native evidence, recorder fields ``coop_flow.*`` / ``lobby_words``): the stock LOAD MISSION chooser in the co-op lobby can change the map only to the one the lobby was created with;
picking another premade re-runs the lobby callback ``configure`` (``campaign_coop_lobby``), which fails at its stage 4 (the Host's controller slot stays "Auto-Select", the Start falls into the ordinary multiplayer
RECRUITS screen) for any map but the one already configured, even when the replacement file is byte-identical to the working one.  A choice made BEFORE the lobby exists is the proven default flow
(``new_game`` fills the String D+56 and the lobby is created from it), so this layer makes the co-op submenu (``campaign_coop_flow.open_menu``: a table of (label, handler) pairs, four entries) eight entries:
NEW - MICK, NEW - SNAKE, NEW - PETER, NEW - BETTY, NEW - WILMA, then the unchanged LOAD CAMPAIGN, JOIN CAMPAIGN and BACK.  A NEW handler remembers its premade's map name (``0x15517f0``) and continues at the unchanged ``new_game``,
whose hooked head releases D+56 (so no stale map survives); the default-map push at ``0xd0d2fb`` (``push mission1``, which layer 25 points at the Mick map) then pushes the remembered name (Mick when none).  The Mission chooser stays harmless: in New Campaign mode its store into the global map String (``0x484d19``) is redirected to D+56, so
picking any file there keeps the chosen premade (the lobby callback then re-runs on the same map, which native evidence shows is stable).  Host-only by construction; the Guest follows the advertised name through the
layer-25 lobby table.  The Bunker roster view keeps the protagonist first (its leader slot, which the original UI protects from dismissal) by comparing each squad member's display
key with ``CORE_prefab1``; comparing only the 22-byte prefix ``CORE_prefab`` recognises every premade (recruits use ``CORE_rec_*``).
Patches: that compare length, the table pointer and entry count inside ``open_menu`` (``mov ebx,imm32`` at ``0xd0d0f3``, ``mov edi,4`` at ``0xd0d0f8``), the default-map push and the chooser call.
"""
import struct

from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_hotfix_layer as hotfix
from tools.campaign_session_lifecycle import offset
from tools.mission_preset_registry import VARIANTS

COOP, FLOW = 0x948000, 0xd0e000
TABLE_PATCH, TABLE_OLD = 0xd0d0f4, struct.pack('<I', 0xd0d6fb)          # imm32 of `mov ebx,button_table`
COUNT_PATCH, COUNT_OLD = 0xd0d0f9, b'\x04'                              # imm8 byte of `mov edi,4` (bf 04 00 00 00)
CHOOSER, CHOOSER_OLD = 0x484d19, bytes.fromhex('e862412400')            # call 0x6c8e80: the chooser stores the chosen map String into the global
STRING_ASSIGN = 0x6c8e80
NEW_GAME = 0xd0d2dc                                                      # hooked: releases D+56 (so a stale map never survives) and then runs new_game
NAME_SITE, NAME_CONTINUE = 0xd0d2fb, 0xd0d300                          # `push mission1` (layer 25 points it at the Mick map): the single point where new_game picks the default map
LEADER_COMPARE, LEADER_OLD = 0xd1135c, bytes.fromhex('b91a000000')     # the Bunker roster view's `mov ecx,26` before `repe cmpsb` against 'CORE_prefab1'
LEADER_NEW = bytes.fromhex('b916000000')                                 # 22 bytes: 'CORE_prefab' matches every original premade's display key (CORE_prefab1..5)
CHOSEN = 0x15517f0                                                      # zero-filled writable .bsavdat word (process memory): the pointer to the chosen premade's map name
ORIGINAL_ENTRIES = ((0xd0d728, 0xd0d362), (0xd0d736, 0xd0d30c), (0xd0d744, 0xd0d26b))     # LOAD CAMPAIGN, JOIN CAMPAIGN, BACK (label, handler)
LABELS = tuple(f'NEW - {v["name"].upper()}' for v in VARIANTS)
MICK_NAME = (VARIANTS[0]['base'] + '\0').encode('ascii')
CONTEXT = {
    0xd0d0f3: bytes.fromhex('bbfbd6d000bf04000000'), STRING_ASSIGN: bytes.fromhex('56'), NEW_GAME: bytes.fromhex('e94dbd8f00'), NAME_CONTINUE: bytes.fromhex('b938e0d000'),
    0xd0d6fb: bytes.fromhex('1bd7d000dcd2d000'),
    0xd11357: bytes.fromhex('bfe416d100'), 0xd11361: bytes.fromhex('fcf3a67507'),      # mov edi,leader_key ... cld ; repe cmpsb ; jne
    0xd116e4: 'CORE_prefab1\0'.encode('utf-16-le'),
}
HOOK_SPANS = ((TABLE_PATCH, 4), (COUNT_PATCH, 1), (CHOOSER, 5), (LEADER_COMPARE, 5))     # NAME_SITE is already a verified span of layer 25 (the loaded-image check compares the final bytes)
ENTRY_COUNT = len(VARIANTS) + len(ORIGINAL_ENTRIES)


def verify(raw):
    for address, old in ((TABLE_PATCH, TABLE_OLD), (COUNT_PATCH, COUNT_OLD), (CHOOSER, CHOOSER_OLD), (LEADER_COMPARE, LEADER_OLD)):
        at = offset(raw, address, len(old))
        if raw[at:at + len(old)] != old:
            raise ValueError(f'Exact live co-op menu / chooser bytes required at {address:#x}')
    for address, expected in CONTEXT.items():
        at = offset(raw, address, len(expected))
        if raw[at:at + len(expected)] != expected:
            raise ValueError(f'Exact live co-op flow bytes required at {address:#x}')
    at = offset(raw, NAME_SITE, 5)
    if raw[at] != 0x68:
        raise ValueError(f'The default-map push is required at {NAME_SITE:#x}')
    name = struct.unpack_from('<I', raw, at + 1)[0]
    text = offset(raw, name, len(MICK_NAME))
    if raw[text:text + len(MICK_NAME)] != MICK_NAME:
        raise ValueError('The default New Campaign map must be the Mick premade (layer 25)')
    for label, handler in ORIGINAL_ENTRIES:
        at = offset(raw, 0xd0d6fb, 0x20)
        if struct.pack('<II', label, handler) not in raw[at:at + 0x20]:
            raise ValueError('The original LOAD / JOIN / BACK table entries are required')


def source():
    stubs = ''.join(f'''new_{v['key']}:
 mov eax,offset name_{v['key']}
 jmp new_common
''' for v in VARIANTS)
    names = ''.join(f'name_{v["key"]}:\n .asciz "{v["base"]}"\n' for v in VARIANTS)
    labels = ''.join(f'label_{v["key"]}:\n .asciz "{LABELS[i]}"\n' for i, v in enumerate(VARIANTS))
    rows = ''.join(f' .long label_{v["key"]},new_{v["key"]}\n' for v in VARIANTS) + ''.join(f' .long {l:#x},{h:#x}\n' for l, h in ORIGINAL_ENTRIES)
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global new_mick,new_snake,new_peter,new_betty,new_wilma,new_common,push_name,chooser,button_table
{stubs}
# A NEW handler: EAX = the premade's map name.  It remembers the choice and continues at new_game with the delegate's stack (return address, one argument) and registers intact; new_game ends with `ret 4`.
new_common:
 mov [{CHOSEN:#x}],eax
 jmp {NEW_GAME:#x}

# new_game's default map push (the String D+56 was just released): the chosen premade, else Mick.
push_name:
 push 0
 push eax
 pushfd
 mov eax,[{CHOSEN:#x}]
 test eax,eax
 jnz pn_have
 mov eax,offset name_mick
pn_have:
 mov [esp+8],eax
 popfd
 pop eax
 jmp {NAME_CONTINUE:#x}

# The Mission chooser's store into the global map String: in New Campaign mode the chosen premade (D+56) is stored instead, so the lobby never leaves the map it was created with.
chooser:
 pushfd
 pushad
 cmp dword ptr [{COOP:#x}],1
 jne c_fwd
 cmp dword ptr [{FLOW + 4:#x}],1
 jne c_fwd
 cmp dword ptr [{FLOW + 56:#x}],0
 je c_fwd
 mov dword ptr [esp+40],{FLOW + 56:#x}
c_fwd:
 popad
 popfd
 jmp {STRING_ASSIGN:#x}

.balign 4
button_table:
{rows}
{labels}{names}'''


def build(address):
    machine, labels = emitter.assemble(source(), address, 'new_mick')
    if len(machine) > hotfix.PAGE:
        raise ValueError('Bounded premade-select page exceeded')
    return machine + bytes(hotfix.PAGE - len(machine)), labels


def plan(raw):
    verify(raw)
    machine, labels = build(hotfix.next_page_address(raw))
    return machine, [(TABLE_PATCH, struct.pack('<I', labels['button_table'])), (COUNT_PATCH, bytes([ENTRY_COUNT])),
                     (LEADER_COMPARE, LEADER_NEW), (NAME_SITE, b'\xe9' + hotfix.rel32(NAME_SITE, labels['push_name'])), (CHOOSER, b'\xe8' + hotfix.rel32(CHOOSER, labels['chooser']))]


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)
