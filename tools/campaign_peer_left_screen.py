"""Alpha 5 Checkpoint 3 (PL, PO-08): the Host's presentation when the Guest leaves a mission.

Stock chain (proved on the stock ``BOS.exe`` by disassembly and on the Wine pair by live reads, report
``poc/alpha5/ALPHA5_CP3_PL_REPORT.md``).  DirectPlay deletes the Guest's player; the Host's Server (vtable ``0x825260``
slot 2, ``0x63da00``) appends a ``$`` (0x24) record to the lock-step turn stream.  The turn executor (``0x635e00``, called
from the World tick at ``0x4fc0db``) runs it at ``0x6360de``: ``0x6361f0(DPID)`` explodes every unit of the leaver
(``Player::ExplodeAllUnits`` ``0x4e0bc0``: the "Explode" String on each living unit, then the Player's active flag
``[+4]`` = 0), and posts the chat line "<name>: <name> / Has left the game." (``net_playerLeft``).  The same tick's
multiplayer rules (``0x4fca10`` at the end of the tick) then see one team left and run the team result ``0x4fcff0``: the
won flags, ``misc_victory`` ("Your team was Victorious!") to the tactical message line (``call 0x507f20`` at ``0x4fd130``)
and the end timer ``[World+0x2d5]`` = tick + 150.  When it runs out ``WGameMain`` slot 22 sets the WIN flag, and the
presentation (``0x637720``) builds ``WMultiEndScreen`` (``0x639bc0``) with the victory caption ``misc_victory``, the
Teams / Score / Frags lists and CLOSE; CLOSE ends the modal and the post-game lobby follows.  The Host therefore sees a
Deathmatch victory for a Guest who merely left (or crashed).

Change (co-op session ``[0x948000] == 1``, the Host only, and only for a victory that this leave caused; single player,
PvP multiplayer, a real co-op victory and a co-op defeat are stock):

* ``0x6360de`` (the call of ``0x6361f0``, entered by ``call`` and left by ``jmp``): a Host (the Client owns a Server,
  ``[Client+0x248]``, vtable ``0x825260``) records the World and its tick.  Nothing else changes: every unit explosion, the
  active flag and the "Has left the game." line are stock.
* ``0x4fd130`` (the victory post): when this World's victory comes in the very tick of that record, the post is not made
  (the poster ``0x507f20`` is thiscall ``ret 8`` and owns neither argument, as for the GO failure line) and the end screen
  is marked pending with ``GetTickCount``.  Any other victory posts as stock and clears the record.
* ``0x639c67`` (GO's end-screen hook, re-pointed here; every other path continues into GO's code unchanged): a pending
  victory that reaches a WIN end screen within two minutes records that window as the "peer left" window.
* ``0x639ca6``: that window's caption key is ``net_playerLeft`` ("Has left the game.", the one stock string that says a
  player left; no new text) instead of ``misc_victory``.  The name is in the message line already; the stock String has
  no room for it.
* ``0x639edd``: that window skips the Teams / Score / Frags lists and goes to CLOSE exactly as GO's defeat window does
  (the score vector ``[esp+0x50..0x58]`` zeroed, ``ebx`` = 0, ``0x63a715``).
* ``0x63a960`` (the window's paint, GO's hook re-pointed): that window draws its background only, without the dark list
  panel, as GO's defeat window does.  The window and CLOSE, the modal, the flag clearing and the lobby are stock.

The background stays the victory art (``winscreen.jpg``, no text): the stock multiplayer end music is none, and choosing
another picture would need the end flags changed on the Host's tick.  Not changed: unit removal and teardown.

State (``campaign_alpha5_state.PEER_LEFT``): +0 the World of the last recorded leave, +4 its tick, +8 leaves recorded, +0xc
victory pending (1), +0x10 its ``GetTickCount``, +0x14 the "peer left" window being shown (0 otherwise), +0x18 victory lines
not posted, +0x1c "peer left" end screens shown.
"""
from tools import campaign_alpha5_state as alpha5
from tools import campaign_coop_end_screen as go
from tools import campaign_hotfix_layer as hotfix
from tools.campaign_session_lifecycle import offset

COOP, WORLD = 0x948000, 0x8bc564
WIN = 0x8bddbe
TICK_IMPORT = 0x7fc14c                  # kernel32!GetTickCount IAT slot (stdcall, no arguments)
SERVER_VTABLE = 0x825260
S = alpha5.PEER_LEFT
STATE_BYTES = 0x20
WINDOW_TICKS = 0                        # the leave and the victory it causes are in the same tick call (the rules run at its end):
                                        # plx2 and plk2 read the leave tick equal to the result's (timer - 150).  Sol review of cp3f,
                                        # finding 6: a wider window could take a victory earned just after a leave for the leave's
STALE_MS = 120000                       # a pending victory older than this never reaches an end screen of its own
KEY_VICTORY, KEY_LEFT = 0x89e93c, 0x8a9874      # "misc_victory", "net_playerLeft"

LEAVE_SITE, LEAVE_BYTES, LEAVE_TARGET = 0x6360de, bytes.fromhex('e80d010000'), 0x6361f0           # call 0x6361f0 (ECX = Client, push DPID)
VICTORY_SITE, VICTORY_BYTES, VICTORY_NEXT = 0x4fd130, bytes.fromhex('e8ebad0000'), 0x4fd135       # call post(String, 0)
POST = 0x507f20
SCREEN_SITE, SCREEN_NEXT = go.SCREEN_SITE, go.SCREEN_NEXT          # GO re-points it (e9 rel32 + two nops)
CAPTION_SITE, CAPTION_BYTES, CAPTION_NEXT = 0x639ca6, bytes.fromhex('683ce98900'), 0x639cab       # push misc_victory
LISTS_SITE, LISTS_BYTES, LISTS_NEXT = 0x639edd, bytes.fromhex('6802010000'), 0x639ee2            # push 0x102: the score lists start
CLOSE_BUTTON = go.CLOSE_BUTTON
PAINT_SITE = go.PAINT_SITE                                          # GO re-points it (e9 rel32 + one nop)
HOOK_SPANS = ((LEAVE_SITE, 5), (VICTORY_SITE, 5), (SCREEN_SITE, 7), (CAPTION_SITE, 5), (LISTS_SITE, 5), (PAINT_SITE, 6))
CONTEXT = {
    0x6360d8: bytes.fromhex('8b4831518bcd'),                         # mov ecx,[eax+0x31] ; push ecx ; mov ecx,ebp
    LEAVE_TARGET: bytes.fromhex('64a1000000006aff'),                # the leave handler's SEH prologue
    LEAVE_SITE + 5: bytes.fromhex('8b0d64c58b00eb40'),              # mov ecx,[WORLD] ; jmp (the record's end)
    0x4fd126: bytes.fromhex('6a0050' '8bcf' 'c644242c01'),          # push 0 ; push eax (the String) ; mov ecx,edi ; EH state 1
    VICTORY_NEXT: bytes.fromhex('8b4c2414c644242400'),              # mov ecx,[esp+0x14] (the caller releases its String)
    POST + 0x3b: bytes.fromhex('c20800'),                           # post: ret 8
    0x639c9e: bytes.fromhex('8d8c248800000050'),                    # lea ecx,[esp+0x88] ; push eax (the locale)
    CAPTION_NEXT: bytes.fromhex('e840ef0800'),                      # call String::String(key, locale)
    0x639ed4: bytes.fromhex('50e876af0800'),                        # the caption's String release
    LISTS_NEXT: bytes.fromhex('e8e9ae0800'),                        # call alloc (the first list label)
    CLOSE_BUTTON: bytes.fromhex('685b010000e8b1a60800'),            # push 0x15b ; call alloc
    0x639d86: bytes.fromhex('0f8451010000'),                        # je 0x639edd: the caption path reaches the lists with the flags clear
    KEY_LEFT: b'net_playerLeft\0',
    KEY_VICTORY: b'misc_victory\0',
}


def verify(raw):
    """Prove by content every stock byte and GO's two hooks (and GO's whole page); refuse an image that holds this layer.
    Returns (GO's screen hook, GO's paint hook)."""
    for site, expected in ((LEAVE_SITE, LEAVE_BYTES), (VICTORY_SITE, VICTORY_BYTES), (CAPTION_SITE, CAPTION_BYTES),
                           (LISTS_SITE, LISTS_BYTES), *CONTEXT.items()):
        at = offset(raw, site, len(expected))
        if raw[at:at + len(expected)] != expected:
            raise ValueError(f'Exact stock end-screen bytes required at {site:#x}')
    screen, paint = hotfix.jump_target(raw, SCREEN_SITE), hotfix.jump_target(raw, PAINT_SITE)
    for site, size in ((SCREEN_SITE, 7), (PAINT_SITE, 6)):
        at = offset(raw, site, size)
        if raw[at] != 0xe9 or raw[at + 5:at + size] != b'\x90' * (size - 5):
            raise ValueError(f'Exact GO end-screen jump required at {site:#x}')
    page, labels = go.build(screen)                  # GO's page, assembled where its screen hook lands (its first label)
    at = offset(raw, screen, hotfix.PAGE)
    if labels['screen'] != screen or labels['paint'] != paint or raw[at:at + hotfix.PAGE] != page:
        raise ValueError('Exact GO end-screen page required')
    alpha5.verify_free(raw, S, STATE_BYTES)
    return screen, paint


def source(go_screen, go_paint):
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global leave_call,victory_line,screen,caption_key,lists,paint
# 0x6360de: the turn executor's "player left" record (entered by call: ECX = the Client, [esp+4] = the leaver's DPID).  A Host
# (the Client owns a Server) records this World and its tick; the stock handler follows by jmp and returns to the caller.
leave_call:
 cmp dword ptr [{COOP:#x}],1
 jne leave_go
 push eax
 mov eax,[ecx+0x248]
 test eax,eax
 jz leave_pop
 cmp dword ptr [eax],{SERVER_VTABLE:#x}
 jne leave_pop
 mov eax,[{WORLD:#x}]
 test eax,eax
 jz leave_pop
 mov [{S:#x}],eax
 mov eax,[eax+0x2eb]
 mov [{S + 4:#x}],eax
 inc dword ptr [{S + 8:#x}]
leave_pop:
 pop eax
leave_go:
 jmp {LEAVE_TARGET:#x}

# 0x4fd130: the multiplayer team result posts "Your team was Victorious!" (ECX = the poster, [esp] = the String, [esp+4] = 0; ret 8).
# A victory in the very tick of the recorded leave of this World (WINDOW_TICKS = 0) is not posted, and is marked pending.
victory_line:
 cmp dword ptr [{COOP:#x}],1
 jne victory_stock
 mov edx,[{WORLD:#x}]
 test edx,edx
 jz victory_clear
 cmp edx,[{S:#x}]
 jne victory_clear
 mov edx,[edx+0x2eb]
 sub edx,[{S + 4:#x}]
 cmp edx,{WINDOW_TICKS}
 ja victory_clear
 mov dword ptr [{S:#x}],0
 mov dword ptr [{S + 0xc:#x}],1
 call dword ptr [{TICK_IMPORT:#x}]
 mov [{S + 0x10:#x}],eax
 add esp,8
 inc dword ptr [{S + 0x18:#x}]
 jmp {VICTORY_NEXT:#x}
victory_clear:
 mov dword ptr [{S:#x}],0
 mov dword ptr [{S + 0xc:#x}],0
victory_stock:
 call {POST:#x}
 jmp {VICTORY_NEXT:#x}

# 0x639c67: WMultiEndScreen constructor, after its base window (EBP = the window, body-level ESP: the win argument at +0x88; GO's
# hook, re-pointed).  A pending victory that arrives as a WIN end screen in time marks the window; GO's code follows in every case.
screen:
 cmp dword ptr [{COOP:#x}],1
 jne screen_go
 mov dword ptr [{S + 0x14:#x}],0
 cmp dword ptr [{S + 0xc:#x}],0
 je screen_go
 mov dword ptr [{S + 0xc:#x}],0
 cmp byte ptr [esp+0x88],0
 je screen_go
 cmp byte ptr [{WIN:#x}],0
 je screen_go
 push ecx
 push edx
 call dword ptr [{TICK_IMPORT:#x}]
 pop edx
 pop ecx
 sub eax,[{S + 0x10:#x}]
 cmp eax,{STALE_MS}
 ja screen_go
 mov [{S + 0x14:#x}],ebp
 inc dword ptr [{S + 0x1c:#x}]
screen_go:
 jmp {go_screen:#x}

# 0x639ca6: the victory caption's key (the window is in EBP).  The window that follows a leave says what happened.
caption_key:
 cmp dword ptr [{COOP:#x}],1
 jne caption_stock
 cmp ebp,[{S + 0x14:#x}]
 jne caption_stock
 push {KEY_LEFT:#x}
 jmp {CAPTION_NEXT:#x}
caption_stock:
 push {KEY_VICTORY:#x}
 jmp {CAPTION_NEXT:#x}

# 0x639edd: the Teams / Score / Frags lists start.  That window goes straight to CLOSE as GO's defeat window does (the score
# vector the list code fills, [esp+0x50..0x58], freed at 0x63a8c5, is empty; the string flags in EBX are clear).
lists:
 cmp dword ptr [{COOP:#x}],1
 jne lists_stock
 cmp ebp,[{S + 0x14:#x}]
 jne lists_stock
 xor eax,eax
 mov [esp+0x50],eax
 mov [esp+0x54],eax
 mov [esp+0x58],eax
 xor ebx,ebx
 jmp {CLOSE_BUTTON:#x}
lists_stock:
 push 0x102
 jmp {LISTS_NEXT:#x}

# 0x63a960: the window's paint (vtable slot 4; thiscall ECX = the window, one argument: the surface; ret 4; GO's hook, re-pointed).
# That window draws its background exactly as the stock first call does and skips the list panel; every other window is GO's.
paint:
 cmp dword ptr [{COOP:#x}],1
 jne paint_go
 test ecx,ecx
 jz paint_go
 cmp ecx,[{S + 0x14:#x}]
 jne paint_go
 mov eax,[ecx+0xfa]
 sub esp,0x10
 push ebx
 xor ebx,ebx
 push esi
 mov esi,[esp+0x1c]
 cmp eax,ebx
 je paint_end
 mov edx,[esi]
 push ebx
 lea ecx,[esp+0xc]
 push ebx
 push ecx
 push eax
 mov ecx,esi
 mov [esp+0x18],ebx
 mov [esp+0x1c],ebx
 call dword ptr [edx+0x28]
paint_end:
 pop esi
 pop ebx
 add esp,0x10
 ret 4
paint_go:
 jmp {go_paint:#x}
'''


def build(address, go_screen, go_paint):
    from tools.campaign_freeport_debrief_patch import assemble
    machine, labels = assemble(source(go_screen, go_paint), address, 'leave_call')
    if len(machine) > hotfix.PAGE:
        raise ValueError('Bounded peer-left page exceeded')
    return machine + bytes(hotfix.PAGE - len(machine)), labels


def plan(raw):
    go_screen, go_paint = verify(raw)
    machine, labels = build(hotfix.next_page_address(raw), go_screen, go_paint)
    return machine, [
        (LEAVE_SITE, b'\xe8' + hotfix.rel32(LEAVE_SITE, labels['leave_call'])),
        (VICTORY_SITE, b'\xe9' + hotfix.rel32(VICTORY_SITE, labels['victory_line'])),
        (SCREEN_SITE, b'\xe9' + hotfix.rel32(SCREEN_SITE, labels['screen']) + b'\x90\x90'),
        (CAPTION_SITE, b'\xe9' + hotfix.rel32(CAPTION_SITE, labels['caption_key'])),
        (LISTS_SITE, b'\xe9' + hotfix.rel32(LISTS_SITE, labels['lists'])),
        (PAINT_SITE, b'\xe9' + hotfix.rel32(PAINT_SITE, labels['paint']) + b'\x90')]


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)
