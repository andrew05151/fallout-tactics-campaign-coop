"""V1.1: after CLOSE on a co-op game over both players are back in the lobby with the latest save; only READY and START are left.

Release V1's ``campaign_game_over_reload_screens`` opens the co-op menu and presses LOAD CAMPAIGN (Host) and JOIN CAMPAIGN (Guest).
This layer does the rest of the players' presses.  It chains in front of that layer and drives its state words; the presses,
the Load and the Join themselves are the game's own.

Host
* **Which save** is the launcher's answer (``campaign_latest_save``): asked at CLOSE (``B+0`` serial, ``B+4`` tick), read from
  ``core/user/alpha02-load/latest-save.bin``.  Until it arrives V1's press is held (its stage 0).  No answer in ``ANSWER_MS``: V1's
  press goes on and the chooser opens as before.  "No save of this campaign" (or none that can be read): V1's press is taken
  away and a message says so on the co-op menu.  When a newer save could not be read and an older one is loaded, a message in
  the lobby says so.
* **Chooser** (``0x15d10ab``, the live Load button's allocation of it): with a name ready and V1's press (not a player's) the
  name goes into the Load request as the chooser would have put it there.
* **Host dialog** (``0x4a9a72`` built, ``0x4a9abc`` read): its room name and password are remembered at every OK; after an
  automatic Load the same name and password are set and OK is given.  (A map or mission change renames the room to a
  ``Co-op <token>``, which the Host's new room therefore keeps.)

Guest
* **Join screen**: once V1's JOIN opened it, the Host's new room is joined as a click on its row does.  Only the one row that has
  the lost room's name and another DirectPlay instance GUID (both noted at every join, ``0x4a9945``) is taken, so the lost
  password never goes to a room of another name; otherwise the player picks.  It waits as long as the Host needs; BACK leaves
  and ends the waiting.
* **Password** (``0x4a987c``): the one of the lost session is given instead of the stock prompt.  When there is none and the
  stock prompt has been shown, a join that did not happen (CANCEL, a wrong password) ends the automatic join.
* **Loading word**: while the Host's launcher prepares a chosen save (the player's own LOAD CAMPAIGN or the return), the co-op
  menu's LOAD CAMPAIGN button reads ``LOADING_TEXT``.  (The older Load helper meant to write "PREPARING..." there, but it never
  holds the button in the current menu.)  Looked up among the menu window's buttons each time; no pointer is kept.
* **Words**: while the Guest waits, the Join screen's title says so (``WAIT_TITLE``; the old title comes back if the layer gives
  up there).  The Host's lobby title names the save that was loaded.  Both use the title label's own text setter.

Both: the player's team colour of the lost session is set again in the new lobby (the server gives a free one first).  The team
and controller slot are the lobby assigner's, as before.

Every step needs the step before it and ends when the player takes over: any mouse press after the CLOSE (V1's mark), BACK,
another menu choice.  A message box of this layer's own does not count.  Only co-op (``[0x948000] == 1``).

State ``campaign_alpha5_state.V11_DEFEAT`` (not saved), offsets below.
"""
from tools import campaign_alpha5_state as alpha5
from tools import campaign_coop_end_screen as go
from tools import campaign_coop_flow as flow
from tools import campaign_end_screen_loss_quiet as quiet
from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_game_over_reload_screens as screens
from tools import campaign_hotfix_layer as hotfix
from tools import campaign_latest_save as latest
from tools import campaign_rejoin_password as rejoin
from tools.campaign_session_lifecycle import offset

B, STATE_BYTES = alpha5.V11_DEFEAT, 0x80
ASK, ASK_TICK = 0, 4
HOST, GUEST, HELD, OPENED, TRIES, COLOUR_PENDING, BUSY, SEEN = 8, 9, 10, 11, 12, 13, 14, 15
NAME, GUEST_PASSWORD, HOST_PASSWORD, COLOUR = 0x10, 0x14, 0x18, 0x1c
OLD_ROOM, LAST_ROOM = 0x20, 0x30                    # 16-byte DirectPlay instance GUIDs
OLD_NAME, LAST_NAME = 0x6c, 0x70                    # their rooms' names (Strings)
TITLE_KEPT, TITLE_LABEL, SAVE_TITLE = 0x74, 0x78, 0x7c   # the Join screen's own title and its label; Host: name the save
LABEL_VTABLE, SET_TEXT = 0x8008d4, 0x78             # a title label; its vtable slot "set text (&String)"
LABEL_STRING = 0xeb
SET_TEXT_SITE = 0x6c63f0                            # ... that slot's function (checked in CONTEXT)
WAIT_TITLE, NAME_TITLE, NAME_CHARS = 'WAITING FOR HOST - AUTO JOIN', 'SAVE: ', 24
SHOWN = 0x7d                                        # the loading word is on the LOAD CAMPAIGN button
SKIPPED, PROMPTED = 0x7e, 0x7f                      # Host: a newer save could not be read; Guest: the stock prompt was shown
LOADING = 0xd1b000                                  # the Load helper's state: 1 while the launcher prepares the chosen save
BUTTON_VTABLE, BUTTON_LABEL = 0x82681c, 0x14b       # a menu button and its label widget
LAST_CHILD, PREVIOUS = 0x1c, 0x20                   # a window's child list, walked from its end
LOAD_TEXT, LOADING_TEXT = 'LOAD CAMPAIGN', 'LOADING SAVE...'
DIALOG, SCAN, LOBBY_AT, LOBBY, HEADERS, COLOUR_TRIES = 0x40, 0x44, 0x48, 0x4c, 0x50, 0x54
NAMES_USED, AUTO_JOINS, PASSWORDS_USED, FALLBACKS, NONE_SHOWN = 0x58, 0x5c, 0x60, 0x64, 0x68    # counters for the checks
# The launcher needs about 3 s of processor time for a large save and took 11 s on a busy PC.  Both limits count from CLOSE, so
# NONE_MS leaves time for the message after the latest possible answer.
ANSWER_MS, NONE_MS, SCAN_MS, JOIN_AGAIN_MS = 30000, 45000, 500, 3000
JOIN_TRIES, COLOUR_SETS = 3, 5

S, M, F = screens.S, screens.M, screens.D
LOBBY_STATUS, LOBBY_HEADERS, LOBBY_PTR = 0xd0a000, 0xd0a004, 0xd0a008
TICK, READABLE = screens.TICK, screens.READABLE      # GetTickCount; EAX = address, EDX = size -> EAX nonzero if readable
END_DIALOG = 0x6c61f0                               # thiscall(window, result): a modal window's "Done"
CREATE_FILE, READ_FILE, CLOSE_HANDLE = 0x7fc118, 0x7fc0e4, 0x7fc178
NEW_STRING, ASSIGN = 0x6c8bf0, 0x6c8e80
SEND_PLAYER = 0x6347a0                              # the Client sends its player words (slot, colour +0x134, team)

CLOSE_SITE, CLOSE_BYTES = screens.CLOSE_SITE, screens.CLOSE_BYTES
PUMP_SITE, PUMP_BYTES = screens.PUMP_SITE, screens.PUMP_BYTES
CHOOSER_SITE, CHOOSER_OLD, CHOOSER_NEXT, CHOOSER_TAKEN = 0x15d10ab, bytes.fromhex('6883010000'), 0x15d10b0, 0x15d10f5
DIALOG_SITE, DIALOG_OLD = 0x4a9a72, bytes.fromhex('c6833d01000000')       # mov byte [ebx+0x13d],0 (ESI = the Host dialog)
TYPED_SITE, TYPED_OLD = 0x4a9abc, bytes.fromhex('8b8e08010000')           # mov ecx,[esi+0x108]: name and password are read
DECIDE_SITE, DECIDE_BYTES = rejoin.DECIDE_SITE, len(rejoin.DECIDE_OLD)
JOINED_SITE = rejoin.JOINED_SITE
HOOK_SPANS = ((CLOSE_SITE, CLOSE_BYTES), (PUMP_SITE, PUMP_BYTES), (CHOOSER_SITE, len(CHOOSER_OLD)),
              (DIALOG_SITE, len(DIALOG_OLD)), (TYPED_SITE, len(TYPED_OLD)), (DECIDE_SITE, DECIDE_BYTES), (JOINED_SITE, 5))
CONTEXT = {
    0x65fe9b: bytes.fromhex('ff522c'),                                                        # the message window runs modally
    0x15d1171: bytes.fromhex('c70500b0d10001000000'),                                        # the Load helper: preparing
    0x6c63f0: bytes.fromhex('53' '8bd9' '56' '57' '8b7c2410' '8b83eb000000'),                 # the label's text setter
    # the chooser's result is taken: mov [D+52],eax ; inc dword [eax-12].  No later step uses the chooser.
    CHOOSER_TAKEN: bytes.fromhex('a334e0d000' 'ff40f4'),
    0x15d10a1: bytes.fromhex('b934e0d000'),                                                  # ... released just before
    0x4a9a79: bytes.fromhex('8b06' '8bce' 'c745fcffffffff' 'ff502c' '83f804'),                # ... its modal run, result 4 = OK
    0x4a9a97: bytes.fromhex('8d4de4' '51' '8b8e00010000'),                                    # ... then the name edit
    0x4a9aa6: bytes.fromhex('8b8e04010000' '8d55e8'),                                         # ... and the password edit, [ebp-0x18]
    0x4a9ac2: bytes.fromhex('c645fc02'),
}
# the first bytes of V1's arm at the end window's close: pushfd ; pushad ; cmp dword [M],1.  (Its pump is further down the
# pump chain, behind later layers.)
V1_ARMED = bytes.fromhex('9c60833d0080940001')
MESSAGE = 'There is no save of this campaign yet. Choose NEW CAMPAIGN to start again; the other player joins by itself.'
UNREADABLE = 'No save of this campaign could be read. Choose LOAD CAMPAIGN or NEW CAMPAIGN.'
OLDER = 'The newest save could not be read. An older save was loaded.'
PREFIX = 'user/save/'


def previous(raw):
    """(V1's armed, V1's pump, the password layer's prompt and joined), with the bytes relied on proved."""
    for site, old in ((CHOOSER_SITE, CHOOSER_OLD), (DIALOG_SITE, DIALOG_OLD), (TYPED_SITE, TYPED_OLD), *CONTEXT.items()):
        at = offset(raw, site, len(old))
        if raw[at:at + len(old)] != old:
            raise ValueError(f'Exact native bytes required at {site:#x}')
    targets = [hotfix.jump_target(raw, site) for site in (CLOSE_SITE, PUMP_SITE, DECIDE_SITE, JOINED_SITE)]
    at = offset(raw, targets[0], len(V1_ARMED))
    if raw[at:at + len(V1_ARMED)] != V1_ARMED:
        raise ValueError("Release V1's game over screens layer is required in front")
    for site, size in ((CLOSE_SITE, CLOSE_BYTES), (PUMP_SITE, PUMP_BYTES), (DECIDE_SITE, DECIDE_BYTES)):
        at = offset(raw, site, size)
        if raw[at] != 0xe9 or raw[at + 5:at + size] != b'\x90' * (size - 5):
            raise ValueError(f'Exact chained jump required at {site:#x}')
    return targets


def verify(raw):
    previous(raw)
    alpha5.verify_free(raw, B, STATE_BYTES)


def source(armed, pumped, prompt, joined_next):
    w = lambda at: f'{B + at:#x}'
    release = flow.code()[1]['release_string']
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global closed,pump,preset,dialog,typed,decide,joined

# 0x637a40: an end window has closed (ESI = the Client).  Release V1's arm follows.
closed:
 pushfd
 pushad
 cmp dword ptr [{M:#x}],1
 jne closed_done
 cmp dword ptr [{quiet.RECORD:#x}],0
 je closed_done
 mov eax,[{go.GAMEOVER + 4:#x}]
 dec eax
 cmp eax,1
 ja closed_done                              # a death (1) or a failure (2) only
 mov eax,[esi+0x134]
 call forget
 mov [{w(COLOUR)}],eax
 cmp dword ptr [esi+0x248],0
 je closed_guest
 call ask
 jmp closed_done
closed_guest:
 call wait_room
closed_done:
 popad
 popfd
 jmp {armed:#x}

# Start a return: nothing pending; V1's press count and the lobby header count of now.  Keeps EAX.
forget:
 mov byte ptr [{w(HOST)}],0
 mov byte ptr [{w(GUEST)}],0
 mov byte ptr [{w(HELD)}],0
 mov byte ptr [{w(SEEN)}],0
 mov byte ptr [{w(COLOUR_PENDING)}],1
 mov byte ptr [{w(SAVE_TITLE)}],0
 mov byte ptr [{w(SKIPPED)}],0
 mov byte ptr [{w(PROMPTED)}],0
 mov dword ptr [{w(TITLE_LABEL)}],0
 mov byte ptr [{w(COLOUR_TRIES)}],0
 mov dword ptr [{w(DIALOG)}],0
 mov dword ptr [{w(LOBBY)}],0
 mov cl,[{S + screens.OPENED:#x}]
 mov [{w(OPENED)}],cl
 mov ecx,[{LOBBY_HEADERS:#x}]
 mov [{w(HEADERS)}],ecx
 ret

# Ask the launcher for the latest save.
ask:
 call [{TICK:#x}]
 mov [{w(ASK_TICK)}],eax
 inc dword ptr [{w(ASK)}]
 mov byte ptr [{w(HOST)}],1
 ret

# The Guest: note the room that is lost (GUID, name) and the password that opened it (the JOIN press's session reset forgets it).
wait_room:
 cld
 mov esi,{B + LAST_ROOM:#x}
 mov edi,{B + OLD_ROOM:#x}
 mov ecx,4
 rep movsd
 mov ecx,{B + OLD_NAME:#x}
 call {release:#x}
 mov eax,[{w(LAST_NAME)}]
 test eax,eax
 jz wait_password
 inc dword ptr [eax-12]
 mov [{w(OLD_NAME)}],eax
wait_password:
 mov ecx,{B + GUEST_PASSWORD:#x}
 call {release:#x}
 mov eax,[{rejoin.KEPT:#x}]
 test eax,eax
 jz wait_armed
 inc dword ptr [eax-12]
 mov [{w(GUEST_PASSWORD)}],eax
wait_armed:
 call [{TICK:#x}]                            # the first scan is due at once, at every tick count (the compare is signed)
 sub eax,{SCAN_MS}
 mov [{w(SCAN)}],eax
 mov byte ptr [{w(TRIES)}],0
 mov byte ptr [{w(GUEST)}],1
 ret

# ---------------------------------------------------------------- the Host's Load chooser
preset:
 cmp byte ptr [{w(HOST)}],2
 jne chooser_stock
 cmp byte ptr [{S + screens.CLICK:#x}],0
 jne chooser_drop                            # the player pressed LOAD CAMPAIGN himself
 mov al,[{S + screens.OPENED:#x}]
 cmp al,[{w(OPENED)}]
 je chooser_drop
 mov eax,[{w(NAME)}]
 test eax,eax
 jz chooser_drop
 mov byte ptr [{w(HOST)}],4
 mov dword ptr [{w(DIALOG)}],0
 inc dword ptr [{w(NAMES_USED)}]
 mov byte ptr [{w(SAVE_TITLE)}],1
 jmp {CHOOSER_TAKEN:#x}
chooser_drop:
 mov byte ptr [{w(HOST)}],0
chooser_stock:
 push 0x183
 jmp {CHOOSER_NEXT:#x}

# ---------------------------------------------------------------- the Host dialog
dialog:
 mov byte ptr [ebx+0x13d],0
 pushfd
 cmp byte ptr [{w(HOST)}],4
 jne dialog_done
 mov [{w(DIALOG)}],esi
dialog_done:
 popfd
 jmp {DIALOG_SITE + len(DIALOG_OLD):#x}

# OK was given: [ebp-0x18] holds the password String.
typed:
 pushfd
 pushad
 cmp dword ptr [{M:#x}],1
 jne typed_done
 mov ecx,{B + LAST_NAME:#x}                  # the room's name: the Host's next room keeps it
 call {release:#x}
 mov eax,[ebp-0x1c]
 test eax,eax
 jz typed_password
 inc dword ptr [eax-12]
 mov [{w(LAST_NAME)}],eax
typed_password:
 mov ecx,{B + HOST_PASSWORD:#x}
 call {release:#x}
 mov eax,[ebp-0x18]
 test eax,eax
 jz typed_done
 inc dword ptr [eax-12]
 mov [{w(HOST_PASSWORD)}],eax
typed_done:
 popad
 popfd
 mov ecx,[esi+0x108]
 jmp {TYPED_SITE + len(TYPED_OLD):#x}

# ---------------------------------------------------------------- the Guest's join
# 0x4a987c: ECX = the room's description, ESI = the Join screen, EBX = 0.
decide:
 cmp byte ptr [{w(GUEST)}],2
 jne decide_stock
 cmp byte ptr [ecx+0xc],bl
 je decide_stock
 cmp dword ptr [{w(GUEST_PASSWORD)}],0
 je decide_asks
 mov byte ptr [{rejoin.WANTS:#x}],1
 mov word ptr [{rejoin.RETRY:#x}],0
 inc dword ptr [{w(PASSWORDS_USED)}]
 push {B + GUEST_PASSWORD:#x}
 lea ecx,[ebp-0x14]
 call {ASSIGN:#x}
 jmp {rejoin.JOIN:#x}
decide_asks:
 mov byte ptr [{w(PROMPTED)}],1              # the player is asked
decide_stock:
 jmp {prompt:#x}

# The join did not throw ([ebp-0x20] = the row): note the room; a waiting return is over.
joined:
 pushfd
 pushad
 cmp dword ptr [{M:#x}],1
 jne joined_done
 mov eax,[ebp-0x20]
 test eax,eax
 jz joined_done
 mov esi,[eax+0x134]
 test esi,esi
 jz joined_count
 mov ecx,{B + LAST_NAME:#x}
 call {release:#x}
 mov eax,[esi+8]
 test eax,eax
 jz joined_guid
 inc dword ptr [eax-12]
 mov [{w(LAST_NAME)}],eax
joined_guid:
 add esi,0x25
 mov edi,{B + LAST_ROOM:#x}
 mov ecx,4
 cld
 rep movsd
joined_count:
 cmp byte ptr [{w(GUEST)}],0
 je joined_done
 cmp byte ptr [{w(GUEST)}],2
 jne joined_manual
 inc dword ptr [{w(AUTO_JOINS)}]
joined_manual:
 mov byte ptr [{w(GUEST)}],0
joined_done:
 popad
 popfd
 jmp {joined_next:#x}

# ---------------------------------------------------------------- the main pump, in front of Release V1's
pump:
 pushfd
 cmp word ptr [{w(HOST)}],0
 jne pump_work
 cmp byte ptr [{w(COLOUR_PENDING)}],0
 jne pump_work
 cmp byte ptr [{w(SHOWN)}],0
 jne pump_work
 cmp dword ptr [{LOADING:#x}],1
 jne pump_on
pump_work:
 cmp byte ptr [{w(BUSY)}],0
 jne pump_on                                 # a window of ours or of the join runs its own pump
 mov byte ptr [{w(BUSY)}],1
 pushad
 mov ebp,esp
 sub esp,544
 and esp,-16
 fxsave [esp]
 fninit
 fldcw [esp]
 cld
 push ebp
 call host_work
 call guest_work
 call colour_work
 call load_word
 pop ebp
 fxrstor [esp]
 mov esp,ebp
 popad
 mov byte ptr [{w(BUSY)}],0
pump_on:
 popfd
 jmp {pumped:#x}

host_work:
 mov al,[{w(HOST)}]
 test al,al
 jz work_done
 cmp byte ptr [{S + screens.CLICK:#x}],0
 jne drop_host                               # the player takes over, whatever was under way
 cmp al,1
 je asking
 cmp al,3
 je none
 cmp al,4
 je confirm
 ret
asking:
 call [{TICK:#x}]
 mov edx,eax
 sub eax,[{w(SCAN)}]
 cmp eax,100
 jb hold
 mov [{w(SCAN)}],edx
 call read_answer
 test eax,eax
 jz hold
 cmp eax,2
 je answered_none
 mov byte ptr [{w(HOST)}],2
 jmp unhold
answered_none:
 mov byte ptr [{w(HOST)}],3
 ret
hold:
 cmp byte ptr [{S + screens.STAGE:#x}],2
 jne hold_time
 mov byte ptr [{S + screens.STAGE:#x}],0     # V1 presses nothing while we wait
 mov byte ptr [{w(HELD)}],1
hold_time:
 call [{TICK:#x}]
 sub eax,[{w(ASK_TICK)}]
 cmp eax,{ANSWER_MS}
 jb work_done
 mov byte ptr [{w(HOST)}],0
 inc dword ptr [{w(FALLBACKS)}]
unhold:
 cmp byte ptr [{w(HELD)}],1
 jne work_done
 mov byte ptr [{w(HELD)}],0
 call [{TICK:#x}]
 mov [{S + screens.AT:#x}],eax
 mov byte ptr [{S + screens.STAGE:#x}],2
work_done:
 ret

# No save of this campaign: V1 opens the co-op menu, presses nothing, and a message says why.
none:
 call [{TICK:#x}]
 sub eax,[{w(ASK_TICK)}]
 cmp eax,{NONE_MS}
 ja none_drop
 cmp byte ptr [{S + screens.STAGE:#x}],2
 jne none_menu
 mov byte ptr [{S + screens.STAGE:#x}],0
 mov byte ptr [{w(HELD)}],1
none_menu:
 cmp byte ptr [{w(HELD)}],1
 jne work_done
 cmp dword ptr [{M:#x}],1
 jne none_drop
 cmp dword ptr [{F:#x}],5
 jne work_done
 mov esi,[{F + 8:#x}]
 mov eax,esi
 mov edx,0xfa
 call {READABLE:#x}
 test eax,eax
 jz work_done
 cmp dword ptr [esi],{screens.SUBMENU_VTABLE:#x}
 jne work_done
 call drop_host
 inc dword ptr [{w(NONE_SHOWN)}]
 mov edi,offset no_save
 cmp byte ptr [{w(SKIPPED)}],1
 jne message
 mov edi,offset unreadable
# The game's own message window over the window ESI, with the text EDI.  It runs until its OK.
message:
 sub esp,12
 mov dword ptr [esp],0
 mov dword ptr [esp+4],0
 push dword ptr [0x82ea44]
 push edi
 lea ecx,[esp+16]
 call {NEW_STRING:#x}
 mov eax,esp
 push eax
 push 4
 lea eax,[esp+16]
 push eax
 push esi
 call 0x65f900
 add esp,16
 lea ecx,[esp+8]
 call {release:#x}
 add esp,12
 ret
none_drop:
drop_host:
 mov byte ptr [{w(HOST)}],0
 mov byte ptr [{w(HELD)}],0
 mov byte ptr [{w(COLOUR_PENDING)}],0
 ret

# A newer save could not be read and an older one is in the lobby (ESI): say so.  The OK of this box is no take-over.
tell_skipped:
 cmp byte ptr [{w(SKIPPED)}],1
 jne work_done
 mov byte ptr [{w(SKIPPED)}],0
 mov edi,offset older
 call message
 mov byte ptr [{S + screens.CLICK:#x}],0
 ret

# After the preset Load the Host dialog: set the password of the lost session and give OK.
confirm:
 cmp dword ptr [{M:#x}],1
 jne drop_host
 mov esi,[{w(DIALOG)}]
 test esi,esi
 jz work_done
 mov eax,esi
 mov edx,0x10c
 call {READABLE:#x}
 test eax,eax
 jz work_done
 cmp dword ptr [esi],0x8053bc
 jne work_done
 call on_top
 jne work_done
 mov byte ptr [{w(HOST)}],0
 cmp dword ptr [{w(LAST_NAME)}],0
 je confirm_password
 mov ecx,[esi+0x100]
 mov eax,[ecx]
 push {B + LAST_NAME:#x}
 call dword ptr [eax+0x78]                   # ... and the name of the lost session's room
confirm_password:
 cmp dword ptr [{w(HOST_PASSWORD)}],0
 je confirm_ok
 mov ecx,[esi+0x104]
 mov eax,[ecx]
 push {B + HOST_PASSWORD:#x}
 call dword ptr [eax+0x78]                   # the edit's own setter, as the reconnect layer uses it
confirm_ok:
 push 4
 mov ecx,esi
 call {END_DIALOG:#x}                          # OK
 ret

# ESI = a window.  ZF set when it is shown, enabled and the window on top (the reconnect's test).
on_top:
 cmp byte ptr [esi+0xf8],1
 jne on_top_no
 mov al,[esi+0xf7]
 and al,0x30
 cmp al,0x30
 jne on_top_no
 mov eax,[esi+0xb7]
 mov edx,0x177
 call {READABLE:#x}
 test eax,eax
 jz on_top_no
 mov eax,[esi+0xb7]
 cmp [eax+0x173],esi
 ret
on_top_no:
 test esp,esp                                # ZF clear
 ret

# -> EAX = 0 nothing yet, 1 the name is in NAME, 2 the answer is "no save"
read_answer:
 push ebx
 push esi
 push edi
 sub esp,600                                 # +0 answer (285), +288 count, +300 name with prefix
 push 0
 push 0x80
 push 3
 push 0
 push 5
 push 0x80000000
 push offset answer_path
 call dword ptr [{CREATE_FILE:#x}]
 cmp eax,-1
 je answer_none
 mov ebx,eax
 mov dword ptr [esp+288],0
 lea ecx,[esp+288]
 mov edx,esp
 push 0
 push ecx
 push {latest.ANSWER_SIZE + 1}
 push edx
 push ebx
 call dword ptr [{READ_FILE:#x}]
 mov esi,eax
 push ebx
 call dword ptr [{CLOSE_HANDLE:#x}]
 test esi,esi
 jz answer_none
 cmp dword ptr [esp+288],{latest.ANSWER_SIZE}
 jne answer_none
 cmp dword ptr [esp],{int.from_bytes(latest.MAGIC[:4], 'little'):#x}
 jne answer_none
 cmp dword ptr [esp+4],{int.from_bytes(latest.MAGIC[4:], 'little'):#x}
 jne answer_none
 mov eax,[esp+8]
 cmp eax,[{w(ASK)}]
 jne answer_none
 mov eax,[esp+12]
 cmp eax,[{w(ASK_TICK)}]
 jne answer_none
 mov eax,[esp+16]                            # 1 a name, 2 none; 3 and 4 the same after a save that could not be read
 dec eax
 cmp eax,3
 ja answer_none
 cmp dword ptr [esp+16],2
 seta byte ptr [{w(SKIPPED)}]
 test eax,1
 jnz answer_no_save                          # 2 and 4
 mov ecx,[esp+20]
 test ecx,ecx
 jz answer_none
 cmp ecx,{latest.NAME_BYTES - 1}
 ja answer_none
 mov byte ptr [esp+24+ecx],0
 lea edi,[esp+300]
 mov esi,offset prefix
 mov ecx,{len(PREFIX)}
 rep movsb
 lea esi,[esp+24]
 mov ecx,[esp+20]
 inc ecx
 rep movsb
 mov ecx,{B + NAME:#x}
 call {release:#x}
 push dword ptr [0x82ea44]
 lea eax,[esp+304]
 push eax
 mov ecx,{B + NAME:#x}
 call {NEW_STRING:#x}
 mov eax,1
 jmp answer_done
answer_no_save:
 mov eax,2
 jmp answer_done
answer_none:
 xor eax,eax
answer_done:
 add esp,600
 pop edi
 pop esi
 pop ebx
 ret

# The Guest waits on the Join screen that Release V1's press opened.
guest_work:
 cmp byte ptr [{w(GUEST)}],1
 jne work_done
 mov al,[{S + screens.OPENED:#x}]
 cmp al,[{w(OPENED)}]
 jne pressed
 cmp byte ptr [{S + screens.STAGE:#x}],0
 jne work_done                               # V1 is on its way
 jmp drop_guest                              # V1 gave up (a press of the player, or too long)
pressed:
 cmp dword ptr [{M:#x}],1
 jne left
 cmp dword ptr [{F + 4:#x}],3
 jne left
 cmp dword ptr [{F:#x}],1
 jne work_done
 mov esi,[{F + 12:#x}]
 mov eax,esi
 mov edx,0x255
 call {READABLE:#x}
 test eax,eax
 jz work_done
 cmp dword ptr [esi],0x805228
 jne work_done
 mov ebx,[{F + 16:#x}]
 cmp [esi+0x100],ebx
 jne work_done
 mov eax,ebx
 mov edx,0x260
 call {READABLE:#x}
 test eax,eax
 jz work_done
 cmp dword ptr [ebx],0x824ec0
 jne work_done
 cmp dword ptr [ebx+9],0x824d34
 jne work_done
 cmp byte ptr [ebx+8],0
 jne work_done                               # already connecting
 mov byte ptr [{w(SEEN)}],1
 call wait_title
 cmp byte ptr [{S + screens.CLICK:#x}],0
 je untouched
 mov byte ptr [{w(GUEST)}],0                 # the player takes over: the screen is his, with its own title
 mov byte ptr [{w(COLOUR_PENDING)}],0
 jmp own_title
untouched:
 call on_top
 jne work_done
 call [{TICK:#x}]
 mov edx,eax
 sub eax,[{w(SCAN)}]
 cmp eax,{SCAN_MS}
 jl work_done                                # signed: SCAN lies ahead after a failed join
 mov [{w(SCAN)}],edx
 mov edi,[esi+0x125]                         # the server list
 mov eax,edi
 mov edx,0x113
 call {READABLE:#x}
 test eax,eax
 jz work_done
 cmp dword ptr [edi],0x800a68
 jne work_done
 mov ecx,[edi+0x107]
 sub ecx,[edi+0x103]
 shr ecx,2
 cmp ecx,64
 ja work_done
 sub esp,24                                  # +0 rows, +8 the chosen one, +12 row, +16 rows of the lost name, +20 one of them
 mov [esp],ecx
 mov dword ptr [esp+16],0
 xor ebx,ebx
row:
 cmp ebx,[esp]
 jae rows_done
 push ebx
 mov ecx,edi
 call 0x6cdf30
 test eax,eax
 jz next_row
 push eax
 mov edx,0x140
 call {READABLE:#x}
 test eax,eax
 pop eax
 jz next_row
 cmp dword ptr [eax],0x8056e4
 jne next_row
 mov [esp+12],eax
 mov eax,[eax+0x134]
 push eax
 mov edx,0x85
 call {READABLE:#x}
 test eax,eax
 pop eax
 jz next_row
 cmp dword ptr [eax],0x833768
 jne next_row
 mov ecx,[eax+0x25]
 or ecx,[eax+0x29]
 or ecx,[eax+0x2d]
 or ecx,[eax+0x31]
 jz next_row
 mov ecx,[eax+0x25]
 cmp ecx,[{w(OLD_ROOM)}]
 jne new_room
 mov ecx,[eax+0x29]
 cmp ecx,[{w(OLD_ROOM + 4)}]
 jne new_room
 mov ecx,[eax+0x2d]
 cmp ecx,[{w(OLD_ROOM + 8)}]
 jne new_room
 mov ecx,[eax+0x31]
 cmp ecx,[{w(OLD_ROOM + 12)}]
 je next_row                                 # the room of the lost session
new_room:
 call same_name
 jne next_row
 inc dword ptr [esp+16]
 mov [esp+20],ebx
next_row:
 inc ebx
 jmp row
rows_done:
 cmp dword ptr [esp+16],1                    # exactly one new room of the lost name; anything else is the player's choice
 jne scan_end
 mov eax,[esp+20]
 mov [esp+8],eax
take:
 push 0
 push dword ptr [esp+12]                     # +8, the chosen index
 mov ecx,edi
 call 0x6cded0                               # select it, as a click on the row does
 mov ecx,edi
 call 0x6cde60
 test eax,eax
 jz scan_end
 mov byte ptr [{w(GUEST)}],2
 push 0
 mov ecx,esi
 call 0x4a9820                               # the JOIN button's routine
 cmp byte ptr [{w(GUEST)}],2
 jne scan_end                                # joined
 cmp byte ptr [{w(PROMPTED)}],0
 jne gave_up                                 # the player was asked for the password and no join came of it
 mov byte ptr [{w(GUEST)}],1
 inc byte ptr [{w(TRIES)}]
 call [{TICK:#x}]
 add eax,{JOIN_AGAIN_MS}
 mov [{w(SCAN)}],eax
 cmp byte ptr [{w(TRIES)}],{JOIN_TRIES}
 jb scan_end
gave_up:
 mov byte ptr [{w(GUEST)}],0                 # it did not get in: the player has the screen
 call own_title
scan_end:
 add esp,24
 ret
left:
 cmp byte ptr [{w(SEEN)}],1
 jne work_done                               # the screen is not up yet
drop_guest:
 mov byte ptr [{w(GUEST)}],0
 mov dword ptr [{w(TITLE_LABEL)}],0
 mov byte ptr [{w(COLOUR_PENDING)}],0
 ret

# The Host's lobby title names the loaded save (NAME = "user/save/X.sav").  ESI = the lobby.
save_title:
 mov byte ptr [{w(SAVE_TITLE)}],0
 mov eax,[esi+0x18]                          # the lobby's panel, its title label
 mov edx,0x28
 call {READABLE:#x}
 test eax,eax
 jz work_done
 mov eax,[esi+0x18]
 mov eax,[eax+0x24]
 call label_ok
 jne work_done
 mov edi,[{w(NAME)}]
 test edi,edi
 jz work_done
 mov ecx,[edi-4]
 sub ecx,{len(PREFIX) + 4}
 jle work_done
 cmp ecx,{NAME_CHARS}
 jbe title_length
 mov ecx,{NAME_CHARS}
title_length:
 sub esp,48
 push eax
 push ecx
 lea edx,[esp+8]
 mov esi,offset name_title
 xor ecx,ecx
title_prefix:
 mov al,[esi+ecx]
 mov [edx+ecx],al
 inc ecx
 cmp ecx,{len(NAME_TITLE)}
 jb title_prefix
 add edx,ecx
 pop ecx
 add edi,{2 * len(PREFIX)}
title_name:
 mov al,[edi]
 mov [edx],al
 add edi,2
 inc edx
 loop title_name
 mov byte ptr [edx],0
 pop eax
 mov edx,esp
 call set_text
 add esp,48
 ret

# The Join screen (ESI) says that the Guest waits; its own title is kept.
wait_title:
 mov eax,[esi+0x18]
 cmp eax,[{w(TITLE_LABEL)}]
 je work_done
 call label_ok
 jne work_done
 push eax
 mov ecx,{B + TITLE_KEPT:#x}
 call {release:#x}
 pop eax
 mov ecx,[eax+{LABEL_STRING:#x}]
 test ecx,ecx
 jz work_done
 inc dword ptr [ecx-12]
 mov [{w(TITLE_KEPT)}],ecx
 mov [{w(TITLE_LABEL)}],eax
 mov edx,offset wait_text
 jmp set_text

# Give the Join screen (ESI, still open) its own title again.
own_title:
 mov eax,[esi+0x18]
 cmp eax,[{w(TITLE_LABEL)}]
 jne work_done
 call label_ok
 jne work_done
 mov dword ptr [{w(TITLE_LABEL)}],0
 mov ecx,eax
 mov eax,[eax]
 push {B + TITLE_KEPT:#x}
 call dword ptr [eax+{SET_TEXT:#x}]
 ret

# EAX = a label?  ZF set when it is.  Keeps EAX.
label_ok:
 push eax
 mov edx,{LABEL_STRING + 4}
 call {READABLE:#x}
 test eax,eax
 pop eax
 jz label_not
 cmp dword ptr [eax],{LABEL_VTABLE:#x}
 ret
label_not:
 test esp,esp
 ret

# EAX = label, EDX = text (ASCII): set it through the label's own setter.
set_text:
 pushad
 mov edi,eax
 sub esp,4
 mov dword ptr [esp],0
 push dword ptr [0x82ea44]
 push edx
 lea ecx,[esp+8]
 call {NEW_STRING:#x}
 mov eax,[edi]
 mov edx,esp
 push edx
 mov ecx,edi
 call dword ptr [eax+{SET_TEXT:#x}]
 mov ecx,esp
 call {release:#x}
 add esp,4
 popad
 ret

# EAX = a room's description: ZF set when its name is the lost room's.
same_name:
 pushad
 mov edi,[{w(OLD_NAME)}]
 test edi,edi
 jz name_differs
 mov esi,[eax+8]
 lea eax,[esi-4]
 mov edx,4
 call {READABLE:#x}
 test eax,eax
 jz name_differs
 mov ecx,[esi-4]
 cmp ecx,[edi-4]
 jne name_differs
 cmp ecx,256
 ja name_differs
 mov eax,esi
 lea edx,[ecx*2+2]
 call {READABLE:#x}
 test eax,eax
 jz name_differs
 cld
 repe cmpsw
 jne name_differs
 cmp eax,eax
 popad
 ret
name_differs:
 test esp,esp                                # ZF clear
 popad
 ret

# The lobby of the new session: take the colour of the lost one, once the assigner has placed this player.
colour_work:
 cmp byte ptr [{w(COLOUR_PENDING)}],1
 jne work_done
 cmp byte ptr [{S + screens.CLICK:#x}],0
 jne colour_off                              # the player takes over
 mov al,[{S + screens.OPENED:#x}]
 cmp al,[{w(OPENED)}]
 je work_done
 cmp dword ptr [{M:#x}],0
 je colour_off                               # back on the Main Menu
 mov eax,[{LOBBY_HEADERS:#x}]
 cmp eax,[{w(HEADERS)}]
 je work_done                                # no new lobby yet
 cmp dword ptr [{LOBBY_STATUS:#x}],2
 jne work_done
 mov esi,[{LOBBY_PTR:#x}]
 mov eax,esi
 mov edx,0x1cb
 call {READABLE:#x}
 test eax,eax
 jz work_done
 cmp dword ptr [esi],0x802e78
 jne work_done
 mov ebx,[esi+0x107]
 cmp ebx,[{F + 16:#x}]
 jne work_done
 cmp byte ptr [ebx+0x10b],0
 je work_done
 call [{TICK:#x}]
 cmp esi,[{w(LOBBY)}]
 je colour_time
 mov [{w(LOBBY)}],esi
 add eax,1500                                # after the assigner's own messages
 mov [{w(LOBBY_AT)}],eax
 cmp byte ptr [{w(SAVE_TITLE)}],1
 jne work_done
 push esi
 call save_title
 pop esi
 jmp tell_skipped
colour_time:
 mov edx,eax
 sub eax,[{w(LOBBY_AT)}]
 js work_done
 add edx,2000
 mov [{w(LOBBY_AT)}],edx
 mov eax,[{w(COLOUR)}]
 cmp eax,[ebx+0x134]
 je colour_off
 cmp byte ptr [{w(COLOUR_TRIES)}],{COLOUR_SETS}
 jae colour_off
 inc byte ptr [{w(COLOUR_TRIES)}]
 mov [ebx+0x134],eax
 mov ecx,ebx
 call {SEND_PLAYER:#x}
 ret
colour_off:
 mov byte ptr [{w(COLOUR_PENDING)}],0
 ret

# The co-op menu's LOAD CAMPAIGN button says that the save is being prepared, and reads as before when that has ended.
load_word:
 cmp dword ptr [{M:#x}],1
 jne word_off
 mov esi,[{F + 8:#x}]                        # the co-op menu window
 mov eax,esi
 mov edx,{LAST_CHILD + 4}
 call {READABLE:#x}
 test eax,eax
 jz word_off
 cmp dword ptr [esi],{screens.SUBMENU_VTABLE:#x}
 jne word_off
 cmp dword ptr [{LOADING:#x}],1
 jne word_end
 cmp byte ptr [{w(SHOWN)}],1
 je work_done
 mov ebx,offset load_text
 mov edx,offset loading_text
 mov byte ptr [{w(SHOWN)}],1
 jmp put_word
word_end:
 cmp byte ptr [{w(SHOWN)}],1
 jne work_done
 mov byte ptr [{w(SHOWN)}],0
 mov ebx,offset loading_text
 mov edx,offset load_text
 jmp put_word
word_off:
 mov byte ptr [{w(SHOWN)}],0
 ret

# Among ESI's buttons the one that reads EBX (ASCII) now reads EDX.
put_word:
 mov edi,[esi+{LAST_CHILD:#x}]
 mov ebp,8
word_child:
 push edx
 mov eax,edi
 mov edx,{BUTTON_LABEL + 4}
 call {READABLE:#x}
 pop edx
 test eax,eax
 jz work_done
 cmp dword ptr [edi],{BUTTON_VTABLE:#x}
 jne word_next
 push edx
 mov eax,[edi+{BUTTON_LABEL:#x}]
 call label_ok
 pop edx
 jne word_next
 push eax
 push edx
 mov eax,[eax+{LABEL_STRING:#x}]
 call reads
 pop edx
 pop eax
 je set_text
word_next:
 mov edi,[edi+{PREVIOUS:#x}]
 dec ebp
 jnz word_child
 ret

# EAX = a String's characters, EBX = ASCII text: ZF set when they are the same.
reads:
 pushad
 mov esi,eax
 lea eax,[esi-4]
 mov edx,4
 call {READABLE:#x}
 test eax,eax
 jz reads_not
 mov ecx,[esi-4]
 cmp ecx,64
 ja reads_not
 mov eax,esi
 lea edx,[ecx*2+2]
 call {READABLE:#x}
 test eax,eax
 jz reads_not
reads_loop:
 movzx eax,byte ptr [ebx]
 cmp ax,word ptr [esi]
 jne reads_done
 test eax,eax
 jz reads_done
 inc ebx
 add esi,2
 jmp reads_loop
reads_done:
 popad
 ret
reads_not:
 test esp,esp                                # ZF clear
 popad
 ret

answer_path: .asciz "{latest.ANSWER}"
prefix: .ascii "{PREFIX}"
no_save: .asciz "{MESSAGE}"
unreadable: .asciz "{UNREADABLE}"
older: .asciz "{OLDER}"
wait_text: .asciz "{WAIT_TITLE}"
name_title: .ascii "{NAME_TITLE}"
load_text: .asciz "{LOAD_TEXT}"
loading_text: .asciz "{LOADING_TEXT}"
'''


def build(address, armed, pumped, prompt, joined_next):
    machine, labels = emitter.assemble(source(armed, pumped, prompt, joined_next), address, 'closed')
    if len(machine) > hotfix.PAGE:
        raise ValueError('Bounded return page exceeded')
    return machine + bytes(hotfix.PAGE - len(machine)), labels


def plan(raw):
    verify(raw)
    armed, pumped, prompt, joined_next = previous(raw)
    machine, labels = build(hotfix.next_page_address(raw), armed, pumped, prompt, joined_next)

    def jump(site, label, size):
        return site, b'\xe9' + hotfix.rel32(site, labels[label]) + b'\x90' * (size - 5)

    return machine, [jump(CLOSE_SITE, 'closed', CLOSE_BYTES), jump(PUMP_SITE, 'pump', PUMP_BYTES),
                     jump(CHOOSER_SITE, 'preset', len(CHOOSER_OLD)), jump(DIALOG_SITE, 'dialog', len(DIALOG_OLD)),
                     jump(TYPED_SITE, 'typed', len(TYPED_OLD)), jump(DECIDE_SITE, 'decide', DECIDE_BYTES),
                     jump(JOINED_SITE, 'joined', 5)]


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)
