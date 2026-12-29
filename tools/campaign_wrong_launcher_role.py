"""Release V1: a game started with the other launcher button says so at the co-op menu, before a lobby.

The launcher gives Host and Guest different services (``packaging/alpha02/alpha02_workers.py``), so a game started as Guest cannot host (no worker
prepares its Load or its mission entries) and a game started as Host cannot join (its delivery worker cannot keep the campaign cache reversible).
Either half fails later without a reason on screen.  The launcher therefore names its role in the game's environment variable ``FOT_COOP_ROLE``, and
the three buttons of the co-op submenu check it: a Guest-started game refuses NEW CAMPAIGN and LOAD CAMPAIGN, a Host-started game refuses JOIN
CAMPAIGN, each with the menu's own message box.  Only the submenu's button table is gated: code that continues a session calls the handlers
directly, and ordinary Multiplayer, Solo Play and single player never reach the table.  Any other value, and no variable (a game started without the
launcher), leave every button as it was.  No state.
"""
import struct

from tools import campaign_coop_flow as flow
from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_hotfix_layer as hotfix
from tools import campaign_new_campaign_screen as screen
from tools.campaign_session_lifecycle import offset

VARIABLE, HOST, GUEST = 'FOT_COOP_ROLE', 'host', 'guest'
ENVIRONMENT = 0x7fc0a4                             # KERNEL32 GetEnvironmentVariableA import slot
BUTTONS = 0x168d018                                # the submenu's (label, handler) table, the page of campaign_new_campaign_scope
SUBMENU_VTABLE = 0x807868                          # the co-op submenu window, `this` of its button callbacks
STRING_NEW, MESSAGE_BOX, LOCALE = 0x6c8bf0, 0x65f900, 0x82ea44
ROWS = 4                                           # NEW, LOAD, JOIN, BACK
NEW_ROW, LOAD_ROW, JOIN_ROW = 0, 1, 2
REFUSED = {NEW_ROW: GUEST, LOAD_ROW: GUEST, JOIN_ROW: HOST}       # button row: the launcher role that may not press it
TEXT = {GUEST: 'This game was started as Guest. To host, close the game and choose "Launch Co-op as Host" in the launcher.',
        HOST: 'This game was started as Host. To join your partner, close the game and choose "Launch Co-op as Guest" in the launcher.'}


HOOK_SPANS = tuple((BUTTONS + 8 * row + 4, 4) for row in REFUSED)


def table(raw):
    """The address of the co-op submenu's button table and its (label, handler) rows, as the composed image holds them."""
    address = struct.unpack_from('<I', raw, offset(raw, screen.TABLE_PATCH, 4))[0]
    return address, [struct.unpack_from('<II', raw, offset(raw, address + 8 * i, 8)) for i in range(ROWS)]


def verify(raw):
    screen.open_menu_address(raw)
    if raw[offset(raw, screen.COUNT_PATCH, 1)] != ROWS:
        raise ValueError('Exact co-op submenu of four buttons required')
    address, rows = table(raw)
    if address != BUTTONS:
        raise ValueError('Exact co-op submenu table of campaign_new_campaign_scope required')
    name = screen.LABEL.encode() + b'\0'
    if raw[offset(raw, rows[NEW_ROW][0], len(name)):][:len(name)] != name:
        raise ValueError('Exact NEW CAMPAIGN button required')
    if tuple(rows[1:]) != screen.ORIGINAL_ENTRIES:
        raise ValueError('Exact LOAD, JOIN and BACK buttons required')


def quoted(text):
    return text.replace('\\', '\\\\').replace('"', '\\"')


def source(raw):
    _, rows = table(raw)
    release = flow.code()[1]['release_string']
    gates = ''.join(f'''gate_{row}:
 push {rows[row][1]:#x}                       # the button's own handler
 push offset role_{role}
 push offset text_{role}
 jmp check
''' for row, role in REFUSED.items())
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global gate_0,gate_1,gate_2
{gates}check:                                        # ECX: the submenu.  [esp]: message, role, handler, then the callback's own frame
 pushfd
 pushad
 cmp dword ptr [ecx],{SUBMENU_VTABLE:#x}
 jne allowed
 sub esp,8
 mov dword ptr [esp],0                        # zero filled: an exact value leaves the rest zero
 mov dword ptr [esp+4],0
 mov eax,esp
 push 8
 push eax
 push offset variable
 call dword ptr ds:[{ENVIRONMENT:#x}]
 pop ecx
 pop edx
 mov esi,[esp+40]                             # the refused role
 cmp eax,[esi+8]                              # its length: unset, empty, longer and too long all differ
 jne allowed
 cmp ecx,[esi]
 jne allowed
 cmp edx,[esi+4]
 jne allowed
 mov ebx,[esp+24]                             # the submenu (PUSHAD's ECX)
 mov edi,[esp+36]                             # the message
 cld
 sub esp,12                                   # the menu message box of campaign_coop_load
 mov dword ptr [esp],0
 mov dword ptr [esp+4],0
 push dword ptr ds:[{LOCALE:#x}]
 push edi
 lea ecx,[esp+16]
 mov eax,{STRING_NEW:#x}
 call eax
 mov eax,esp
 push eax
 push 4
 lea eax,[esp+16]
 push eax
 push ebx
 mov eax,{MESSAGE_BOX:#x}
 call eax
 add esp,16
 lea ecx,[esp+8]
 mov eax,{release:#x}
 call eax
 add esp,12
 popad
 popfd
 lea esp,[esp+12]                             # message, role, handler
 ret 4                                        # the callback ends here: nothing was armed or opened
allowed:
 popad
 popfd
 lea esp,[esp+8]
 ret                                          # into the handler, with the callback's own frame
.balign 4
role_{GUEST}:
 .ascii "{GUEST}"
 .zero {8 - len(GUEST)}
 .long {len(GUEST)}
role_{HOST}:
 .ascii "{HOST}"
 .zero {8 - len(HOST)}
 .long {len(HOST)}
variable:
 .asciz "{VARIABLE}"
text_{GUEST}:
 .asciz "{quoted(TEXT[GUEST])}"
text_{HOST}:
 .asciz "{quoted(TEXT[HOST])}"
'''


def build(raw, address):
    machine, labels = emitter.assemble(source(raw), address, 'gate_0')
    if len(machine) > hotfix.PAGE:
        raise ValueError('Bounded launcher role page exceeded')
    return machine + bytes(hotfix.PAGE - len(machine)), labels


def plan(raw):
    verify(raw)
    machine, labels = build(raw, hotfix.next_page_address(raw))
    return machine, [(site, struct.pack('<I', labels[f'gate_{row}'])) for row, (site, _) in zip(REFUSED, HOOK_SPANS)]


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)
