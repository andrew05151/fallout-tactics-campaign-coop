"""Alpha 4 layer: Co-op "NEW CAMPAIGN" opens the original character selection screen.

Owner request after the Beta 5 playtest: replace the separate NEW - MICK / NEW - SNAKE entries with New Campaign ->
character and difficulty selection -> lobby, preferring the original presentation.  The co-op submenu becomes
NEW CAMPAIGN, LOAD CAMPAIGN, JOIN CAMPAIGN, BACK.  NEW CAMPAIGN runs the single-player "New" handler (``0x4ca480``:
load ``campaigns/bos.cam``, open ``WCharacterSelection``), so the profiles, portraits, statistics and stories are the
original ones.  On that window only:

* TAKE (``0x4cc2d0``) maps the selected index ``[window+0x112]`` (0..4 = ``prefab1``..``prefab5``, the order of
  ``mission_preset_registry``) to that premade's co-op New Campaign map, remembers it where layer 26 does
  (``0x15517f0``) and continues at the co-op ``new_game`` with the co-op submenu object as ``this`` (its session reset
  admits only that), so the Host dialog follows, then the lobby, whose original GAME DIFFICULTY list chooses the
  difficulty;
* BACK (``0x4cd540``) returns to the co-op submenu;
* CREATE (``0x4cd5a0``) and MODIFY (``0x4cd6b0``) do nothing (custom characters are not supported in co-op yet).

Which window that is: NEW CAMPAIGN arms a request, and the character selection constructor (``0x4ca960``) records the
window it builds while the request is armed; every other construction clears the record.  Single player is unchanged.
"""
import struct

from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_hotfix_layer as hotfix
from tools.campaign_session_lifecycle import offset
from tools.mission_preset_registry import VARIANTS

TABLE_PATCH, COUNT_PATCH = 0xd0d0f4, 0xd0d0f9      # open_menu: mov ebx,button_table ; mov edi,count (layer 26)
NEW_GAME = 0xd0d2dc
SP_NEW = 0x4ca480                                  # the single-player campaign "New" handler (thiscall, ret 4)
CHOSEN = 0x15517f0                                 # layer 26: the chosen premade's map name
ARMED, WINDOW, PICKS = 0x1551d80, 0x1551d84, 0x1551d88
INDEX = 0x112
MENU = 0xd0e008                                    # campaign_coop_flow D+8: the co-op submenu window
CONSTRUCTOR, TAKE, BACK, CREATE, MODIFY = 0x4ca960, 0x4cc2d0, 0x4cd540, 0x4cd5a0, 0x4cd6b0
ENTRIES = {                                        # site: (displaced original instructions, continuation)
    CONSTRUCTOR: (bytes.fromhex('6aff68aeda7c00'), CONSTRUCTOR + 7),
    TAKE: (bytes.fromhex('558bec6aff'), TAKE + 5),
    BACK: (bytes.fromhex('6aff68d0dc7c00'), BACK + 7),
    CREATE: (bytes.fromhex('6aff68e5dc7c00'), CREATE + 7),
    MODIFY: (bytes.fromhex('6aff6834dd7c00'), MODIFY + 7),
}
ORIGINAL_ENTRIES = ((0xd0d728, 0xd0d362), (0xd0d736, 0xd0d30c), (0xd0d744, 0xd0d26b))   # LOAD, JOIN, BACK
LABEL = 'NEW CAMPAIGN'
HOOK_SPANS = ((TABLE_PATCH, 4), (COUNT_PATCH, 1), *((site, len(old)) for site, (old, _) in ENTRIES.items()))


def open_menu_address(raw):
    """The co-op submenu constructor of ``campaign_coop_flow``, which holds the table and count patched here."""
    from tools import campaign_coop_flow as flow
    entry = flow.code()[1]['open_menu']
    at = offset(raw, entry, 6)
    if raw[at:at + 6] != bytes.fromhex('5589e583ec40') or not entry < TABLE_PATCH < entry + 0x180:
        raise ValueError('Exact co-op submenu constructor required')
    return entry


def verify(raw):
    from tools import campaign_coop_flow as flow
    if flow.DATA + 8 != MENU:
        raise ValueError('Exact co-op flow state page required')
    for site, (old, _) in ENTRIES.items():
        at = offset(raw, site, len(old))
        if raw[at:at + len(old)] != old:
            raise ValueError(f'Exact character selection entry required at {site:#x}')
    at = offset(raw, COUNT_PATCH, 1)
    if raw[at] != len(VARIANTS) + len(ORIGINAL_ENTRIES):
        raise ValueError('Exact premade co-op submenu (layer 26) required')
    at = offset(raw, SP_NEW, 5)
    if raw[at:at + 2] != b'\x6a\xff':
        raise ValueError('Exact single-player New handler required')
    table = struct.unpack_from('<I', raw, offset(raw, TABLE_PATCH, 4))[0]
    size = 8 * (len(VARIANTS) + len(ORIGINAL_ENTRIES))
    rows = raw[offset(raw, table, size):][:size]
    for label, handler in ORIGINAL_ENTRIES:
        if struct.pack('<II', label, handler) not in rows:
            raise ValueError('The co-op submenu must keep LOAD, JOIN and BACK')


def source(open_menu):
    def replay(site):
        old, back = ENTRIES[site]
        return f' .byte {",".join(str(b) for b in old)}\n jmp {back:#x}\n'
    names = ''.join(f'name_{i}:\n .asciz "{v["base"]}"\n' for i, v in enumerate(VARIANTS))
    pointers = ', '.join(f'name_{i}' for i in range(len(VARIANTS)))
    rows = ''.join(f' .long {label:#x},{handler:#x}\n' for label, handler in ORIGINAL_ENTRIES)
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global new_campaign,constructed,take,back,create,modify,button_table
# The NEW CAMPAIGN menu callback: arm the request and run the single-player New handler with the same stack.
new_campaign:
 mov dword ptr [{ARMED:#x}],1
 mov dword ptr [{WINDOW:#x}],0
 jmp {SP_NEW:#x}

# Character selection constructor: ECX = the new window.
constructed:
 pushfd
 mov dword ptr [{WINDOW:#x}],0
 cmp dword ptr [{ARMED:#x}],1
 jne built
 mov [{WINDOW:#x}],ecx
built:
 mov dword ptr [{ARMED:#x}],0
 popfd
{replay(CONSTRUCTOR)}
take:
 cmp ecx,[{WINDOW:#x}]
 jne take_stock
 test ecx,ecx
 jz take_stock
 mov eax,[ecx+{INDEX:#x}]
 cmp eax,{len(VARIANTS)}
 jae refused
 mov eax,[name_table+eax*4]
 mov [{CHOSEN:#x}],eax
 mov dword ptr [{WINDOW:#x}],0
 inc dword ptr [{PICKS:#x}]
 # The session reset of New admits only the co-op submenu object (still recorded by campaign_coop_flow).
 mov ecx,[{MENU:#x}]
 jmp {NEW_GAME:#x}
take_stock:
{replay(TAKE)}
back:
 cmp ecx,[{WINDOW:#x}]
 jne back_stock
 test ecx,ecx
 jz back_stock
 mov dword ptr [{WINDOW:#x}],0
 jmp {open_menu:#x}
back_stock:
{replay(BACK)}
create:
 cmp ecx,[{WINDOW:#x}]
 jne create_stock
 test ecx,ecx
 jnz refused
create_stock:
{replay(CREATE)}
modify:
 cmp ecx,[{WINDOW:#x}]
 jne modify_stock
 test ecx,ecx
 jnz refused
modify_stock:
{replay(MODIFY)}
refused:
 ret 4
.balign 4
name_table:
 .long {pointers}
button_table:
 .long label_new,new_campaign
{rows}
label_new:
 .asciz "{LABEL}"
{names}'''


def build(address, open_menu):
    machine, labels = emitter.assemble(source(open_menu), address, 'new_campaign')
    if len(machine) > hotfix.PAGE:
        raise ValueError('Bounded page exceeded')
    return machine + bytes(hotfix.PAGE - len(machine)), labels


def plan(raw):
    verify(raw)
    machine, labels = build(hotfix.next_page_address(raw), open_menu_address(raw))
    patches = [(TABLE_PATCH, struct.pack('<I', labels['button_table'])),
               (COUNT_PATCH, bytes([1 + len(ORIGINAL_ENTRIES)]))]
    for site, name in ((CONSTRUCTOR, 'constructed'), (TAKE, 'take'), (BACK, 'back'), (CREATE, 'create'),
                       (MODIFY, 'modify')):
        old = ENTRIES[site][0]
        patches.append((site, b'\xe9' + hotfix.rel32(site, labels[name]) + b'\x90' * (len(old) - 5)))
    return machine, patches


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)
