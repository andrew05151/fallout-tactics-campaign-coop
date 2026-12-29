"""Alpha 3.1 hotfix 3, layer 10: co-op campaign setup screens (Guest/Host character buttons, Host Options, PvP settings).

Everything here runs only while the co-op mode word ``[0x948000]`` is 1 (set by the Co-op Campaign main-menu entry, cleared by
Single Player, Multiplayer and every main-menu construction); original Multiplayer forwards to the stock code unchanged.
Opus 5.5 static analysis: ``poc/alpha31-hotfix3/opus/C_REPORT.md``.

1. **Create / Edit Character.**  The two stock multiplayer buttons live on the NETWORK CONFIGURATION screen (``0x4a84a0``), which
   a co-op Host and a co-op Guest both pass through.  Their clicks were already turned into no-ops by ``campaign_join_character_guard``
   but the buttons were still drawn.  The two ``call 0x6c4dd0`` allocations that build them (``0x4a9249``, ``0x4a938a``) now go
   through a wrapper that returns NULL in co-op mode; the stock caller tests for NULL, skips the button and never sets the
   cleanup flag bits, so the editor can no longer be opened by click, hotkey or list row (``0x4a9da0``/``0x4a9fd0`` have no other
   caller).  In-campaign levelling and the in-game character screen are different code and stay.
2. **Host Options.**  The native Done (``0x48ee80``) copies whatever the dialog holds into the live server: the build's co-op policy
   (allow-XP on, custom characters off, respawning off, six squad members, no game time limit, no line-of-sight/observer rules)
   was only applied when the server was created, so the Host could change it with one click.  Done now re-applies the same policy
   plus the competitive scoring/timer fields (number of games, points limit, game points, squad select time) to the dialog block
   before the native copy.  Difficulty (carried by the lobby dropdown) is not touched.
3. **Defaults.**  At server creation Bandwidth is set to High (interval 2) and Violence/Blood to Maximum (3, unless the stock
   ``violenceLocked`` word ``[0x8bdd79]`` is set); the Options dialog reads the server, so both are preselected and stay adjustable.
4. **PvP settings stay unchanged.**  The co-op network hook and Done write the policy into the global configuration block
   (``0x8bd9c0..0x8bda17`` and ``0x8bd9b5``) that the game saves to ``bos.cfg``; after a co-op session the stock Multiplayer host
   screen then started with co-op values (observed in the playtest install: ``allowXP`` true, ``gameTimeLimitOn`` false,
   ``maxClients`` 2 instead of false/true/16).  The block is snapshotted at the co-op network hook and restored when the main
   menu is next constructed.
"""
from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_hotfix_layer as hotfix
from tools.campaign_session_lifecycle import offset

COOP = 0x948000                              # co-op mode word
SNAP_FLAG, SNAP = COOP + 0xf00, COOP + 0xf10  # private words in the co-op state page (the page is 4096 bytes, only +0..0x54 used)
ALLOCATE = 0x6c4dd0
ALLOC_SITES = (0x4a9249, 0x4a938a)
ALLOC_OLD = {0x4a9249: bytes.fromhex('e882bb2100'), 0x4a938a: bytes.fromhex('e841ba2100')}
DONE_SITE, DONE_BACK = 0x48ee80, 0x48ee85
DONE_OLD = bytes.fromhex('538bd95556')       # push ebx ; mov ebx,ecx ; push ebp ; push esi
SERVER_SITE, NETWORK_SITE, MENU_SITE = 0x4a9b15, 0xd0d326, 0x6c0458
VIOLENCE_LOCKED = 0x8bdd79
CONFIG, CONFIG_WORDS, MAX_CLIENTS = 0x8bd9c0, 0x16, 0x8bd9b5   # 0x58-byte server-option block of the global config, and its maxClients dword
DIALOG_FROM_CONFIG = 0xdd                    # Options dialog offset = global config offset (from 0x8bd998) + 0xdd; server = config + 9
SERVER_FROM_CONFIG = 9
SERVER_VTABLE = 0x825260
# (offset from Config8bd998, size, value): the existing fixed co-op policy of campaign_join_character_guard (difficulty at 0x30 excluded
# because the lobby dropdown owns it) plus the competitive scoring/timer fields (stock defaults of bos.cfg).
LOCKED = ((0x38, 4, 2), (0x4d, 1, 0), (0x53, 4, 0), (0x57, 4, 6), (0x5b, 1, 0), (0x70, 1, 1), (0x71, 1, 0), (0x76, 1, 0),
          (0x72, 4, 1), (0x64, 4, 120), (0x6c, 4, 10000), (0x7b, 4, 3))
BANDWIDTH, VIOLENCE = (0x2c, 2), (0x68, 3)   # High (send interval 2) and Maximum blood; also Server+0x9d for the live send interval
LIVE_INTERVAL = 0x9d
CONTEXT = {  # stock bytes after each patched site
    0x4a924e: bytes.fromhex('83c4048944241885c0'),
    0x4a938f: bytes.fromhex('83c4048944241885c0'),
    0x48ee85: bytes.fromhex('8b83010100008b8b09010000'),
    0x4a9b1a: bytes.fromhex('e8e1a82700'),
}


def verify(raw):
    checks = [(site, expected) for site, expected in ALLOC_OLD.items()] + [(DONE_SITE, DONE_OLD)] + list(CONTEXT.items())
    for address, expected in checks:
        at = offset(raw, address, len(expected))
        if raw[at:at + len(expected)] != expected:
            raise ValueError(f'Exact stock co-op setup bytes required at {address:#x}')
    for site, size in ((SERVER_SITE, 5), (NETWORK_SITE, 10), (MENU_SITE, 6)):
        at = offset(raw, site, size)
        if raw[at] != 0xe9 or raw[at + 5:at + size] != b'\x90' * (size - 5):
            raise ValueError(f'Exact inherited co-op router jump required at {site:#x}')


def _store(size, address, value):
    return f' mov {"byte" if size == 1 else "dword"} ptr [{address:#x}],{value}\n'


def source(old_server, old_network, old_menu):
    dialog = ''.join(_store(size, 0, value).replace('[0x0]', f'[ecx+{offset_ + DIALOG_FROM_CONFIG:#x}]')
                     for offset_, size, value in LOCKED)
    server = ''.join(_store(size, 0, value).replace('[0x0]', f'[eax+{offset_ + SERVER_FROM_CONFIG:#x}]')
                     for offset_, size, value in LOCKED)
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global alloc_guard,done_clamp,server_defaults,network_snapshot,menu_restore
alloc_guard:
 cmp dword ptr [{COOP:#x}],1
 jne alloc_forward
 xor eax,eax
 ret
alloc_forward:
 jmp {ALLOCATE:#x}
# Options Done: ECX = dialog; DEFAULT/CANCEL/other callers never reach this entry.
done_clamp:
 push ebx
 mov ebx,ecx
 cmp dword ptr [{COOP:#x}],1
 jne done_resume
 mov eax,[ecx+0x101]
 test eax,eax
 jz done_resume
 cmp dword ptr [eax],{SERVER_VTABLE:#x}
 jne done_resume
{dialog}done_resume:
 push ebp
 push esi
 jmp {DONE_BACK:#x}
# Server creation (EAX = server): defaults that stay adjustable in the Options dialog, then the inherited fixed policy stub.
server_defaults:
 pushfd
 cmp dword ptr [{COOP:#x}],1
 jne server_forward
 cmp dword ptr [eax],{SERVER_VTABLE:#x}
 jne server_forward
{server}{_store(4, 0, BANDWIDTH[1]).replace('[0x0]', f'[eax+{BANDWIDTH[0] + SERVER_FROM_CONFIG:#x}]')}{_store(4, 0, BANDWIDTH[1]).replace('[0x0]', f'[eax+{LIVE_INTERVAL:#x}]')} cmp byte ptr [{VIOLENCE_LOCKED:#x}],0                  # one byte: the stock lock flag (0x8bdd7a.. are other flags; Sol, 04b14da6)
 jne server_forward
{_store(4, 0, VIOLENCE[1]).replace('[0x0]', f'[eax+{VIOLENCE[0] + SERVER_FROM_CONFIG:#x}]')}server_forward:
 popfd
 jmp {old_server:#x}
# Co-op network start: remember the global server-option block once per co-op session, then the inherited policy stub.
network_snapshot:
 pushfd
 cld
 cmp dword ptr [{COOP:#x}],1
 jne snapshot_forward
 cmp dword ptr [{SNAP_FLAG:#x}],0
 jne snapshot_forward
 push eax
 push ecx
 push esi
 push edi
 mov esi,{CONFIG:#x}
 mov edi,{SNAP:#x}
 mov ecx,{CONFIG_WORDS}
 rep movsd
 mov eax,[{MAX_CLIENTS:#x}]
 mov [{SNAP + 4 * CONFIG_WORDS:#x}],eax
 mov dword ptr [{SNAP_FLAG:#x}],1
 pop edi
 pop esi
 pop ecx
 pop eax
snapshot_forward:
 popfd
 jmp {old_network:#x}
# Main menu construction: a finished co-op session gives the global block back to ordinary Multiplayer.
menu_restore:
 pushfd
 cld
 cmp dword ptr [{SNAP_FLAG:#x}],1
 jne restore_forward
 push eax
 push ecx
 push esi
 push edi
 mov esi,{SNAP:#x}
 mov edi,{CONFIG:#x}
 mov ecx,{CONFIG_WORDS}
 rep movsd
 mov eax,[{SNAP + 4 * CONFIG_WORDS:#x}]
 mov [{MAX_CLIENTS:#x}],eax
 mov dword ptr [{SNAP_FLAG:#x}],0
 pop edi
 pop esi
 pop ecx
 pop eax
restore_forward:
 popfd
 jmp {old_menu:#x}
'''


def build(address, old_server, old_network, old_menu):
    machine, labels = emitter.assemble(source(old_server, old_network, old_menu), address, 'alloc_guard')
    if len(machine) > hotfix.PAGE:
        raise ValueError('Bounded co-op setup page exceeded')
    return machine + bytes(hotfix.PAGE - len(machine)), labels


def plan(raw):
    verify(raw)
    old = [hotfix.jump_target(raw, site) for site in (SERVER_SITE, NETWORK_SITE, MENU_SITE)]
    machine, labels = build(hotfix.next_page_address(raw), *old)
    patches = [(site, b'\xe8' + hotfix.rel32(site, labels['alloc_guard'])) for site in ALLOC_SITES]
    patches.append((DONE_SITE, b'\xe9' + hotfix.rel32(DONE_SITE, labels['done_clamp'])))
    patches.append((SERVER_SITE, b'\xe9' + hotfix.rel32(SERVER_SITE, labels['server_defaults'])))
    patches.append((NETWORK_SITE, b'\xe9' + hotfix.rel32(NETWORK_SITE, labels['network_snapshot']) + b'\x90' * 5))
    patches.append((MENU_SITE, b'\xe9' + hotfix.rel32(MENU_SITE, labels['menu_restore']) + b'\x90'))
    return machine, patches


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)


HOOK_SPANS = tuple((site, 5) for site in ALLOC_SITES) + ((DONE_SITE, 5), (SERVER_SITE, 5), (NETWORK_SITE, 10), (MENU_SITE, 6))
