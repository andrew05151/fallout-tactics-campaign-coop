"""V1.2: co-op NEW CAMPAIGN builds the original Mission 1 as single player does and opens it as a Co-op Load.

The co-op character selection's TAKE runs the stock single-player New with the co-op word cleared.  Under that one-shot
lease nothing of the mission may run or show:

* no briefing pane (``0x4712c0`` takes the stock no-briefing branch),
* no start-trigger pass (``0x638b4d``), so every trigger is still unfired and the Load runs them on both games,
* the World does not tick (``0x4fbf76``).

After a few held frames the stock QuickSave writes the World and campaign, its writer given the launcher's staging name
(``0x478671``; the file is emptied first and must come out whole).  Then the Main Menu is built (the game menu's own exit,
as ``campaign_entry_load`` does; the Single Player submenu that would follow is left out), the co-op menu opened and LOAD CAMPAIGN pressed; in place of its chooser the staging file
is selected.  From there it is an ordinary Load: the Host's own dialog, the lobby, the Guest joining, START.  Its lobby
also shows the Host the two choices of a New Campaign (difficulty, Reserve Recruit XP).

The two choices are made after the capture, and a Load carries no New Campaign choice: the variables that hold them are
otherwise written only at a first Save or experience point.  So on both games, once per episode, a World whose option byte
``World+0x7c3`` is set (only such a lobby sets it) writes ``FOTCOOP_GAME_DIFFICULTY`` and ``FOTCOOP_RESERVE_XP`` into the
campaign table once its tick count is 2.  Not earlier: the World update already runs at tick 0 while the save is still
being read, and the Host's campaign table is replaced after that (seen natively).

Ways out: a Main Menu built before the capture (the start failed, or the player left the held World) drops the lease, and
so does a World that has ticked while the start is held (a save loaded during the held frames builds no Main Menu); a
capture that fails or never becomes possible leaves to the co-op menu with a message; a menu button pressed by the player
on the way drops it.  Dropped or finished, the hooks do nothing until the next TAKE.

State ``V12_FIRST+0x40``: +0 stage, +1 failed, +2 writing, +3 busy, +4 tick, +8 Main Menus at TAKE, +12 menu presses at
the exit, +16 the lifecycle episode of the Load, +20 writer calls, +24 name String, +28 writer result, +32 held frames,
+36 starts, +40 captures, +44 failure code, +48 the episode whose choices are written (both games).
"""
from tools import campaign_alpha5_state as alpha5
from tools import campaign_coop_flow as flow
from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_game_over_reload_screens as screens
from tools import campaign_hotfix_layer as hotfix
from tools import campaign_load_host as host
from tools import campaign_reserve_xp as reserve_xp
from tools import campaign_new_campaign_screen as screen
from tools.campaign_roster_format import CAMPAIGN_DIFFICULTY_VARIABLE
from tools.campaign_session_lifecycle import DATA as LIFECYCLE, offset

N, STATE_BYTES = alpha5.V12_FIRST + 0x40, 0x40
(STAGE, FAILED, WRITING, BUSY, AT, MENUS, PRESSED, EPISODE_OF, WRITES, NAME, RESULT, HELD, STARTS, CAPTURES, WHY,
 CHOSEN_OF) = (0, 1, 2, 3, 4, 8, 12, 16, 20, 24, 28, 32, 36, 40, 44, 48)
ARMED_STAGE, HELD_STAGE, LEAVE, MENU_WAIT, SUBMENU_WAIT, PRESSING, LOBBY = 1, 2, 3, 4, 5, 6, 7
HOLD_FRAMES, HELD_MS, ARMED_MS, MENU_MS = 20, 60000, 300000, 30000
MINIMUM_SAVE = 8192
DIFFICULTY, OPTION_BYTE = 0x779, reserve_xp.OPTION_BYTE        # the World's copy of the lobby's two choices
FIRST_TICK = 2                                                  # by then the save's campaign table is in place
TABLE, SET_VARIABLE = 0x27, 0x500620                           # the campaign's variable table and its setter (name, value)
EPISODE = LIFECYCLE + 12
LOADED = LIFECYCLE + 8                              # the lifecycle's "this episode is a Load"

M, D = screens.M, screens.D
GAME, WORLD, MANAGER, GUI = 0x8bc384, 0x8bc564, 0x8bdd2c, 0x8bddb8
TICK, CREATE_FILE, CLOSE_HANDLE, FILE_SIZE = 0x7fc14c, 0x7fc118, 0x7fc178, 0x7fc18c
READABLE, NEW_STRING = screens.READABLE, 0x6c8bf0
ALLOCATE, MAIN_MENU, QUICKSAVE, PREDICATE, MESSAGE_BOX = 0x6c4dd0, 0x6bff50, 0x478340, 0x6a2270, 0x65f900

TAKE, TAKE_OLD, TAKE_NEXT = screen.TAKE, screen.ENTRIES[screen.TAKE][0], screen.ENTRIES[screen.TAKE][1]
PANE, PANE_NONE = 0x4712c0, 0x47131c
START_PASS, START_ROUTINE = 0x638b4d, 0x67a500
TICK_SITE, TICK_DONE = 0x4fbf76, 0x4fc178
WRITER, WRITER_NEXT = 0x478671, 0x478676
CHOOSER, CHOOSER_OLD, CHOOSER_NEXT, CHOOSER_TAKEN = 0x15d10ab, bytes.fromhex('6883010000'), 0x15d10b0, 0x15d10f5
PUMP = 0x705370
# TAKE calls the client, which runs the whole game; when that ends TAKE opens the Single Player submenu over the Main Menu.
AFTER_GAME, AFTER_GAME_ROUTINE = 0x4cd4fc, 0x6bf6a0
SELECTORS = 0x1625030                               # the Host selectors' "this episode is a New" test
SELECTORS_OLD = b'\x83\x3d' + LIFECYCLE.to_bytes(4, 'little') + b'\x01'
HOOK_SPANS = ((TAKE, 5), (PANE, 5), (START_PASS, 5), (TICK_SITE, 5), (WRITER, 5), (CHOOSER, 5), (PUMP, 5),
              (SELECTORS, 7), (AFTER_GAME, 5))
CONTEXT = {
    PANE_NONE: bytes.fromhex('891db8cc8900'),                    # mov [0x89ccb8],ebx: the branch of a mission without briefing
    TICK_DONE: bytes.fromhex('5f5e5bc21000'),                    # the World update's epilogue
    WRITER_NEXT: bytes.fromhex('c68424a001000013'),              # behind the QuickSave writer call
    CHOOSER_TAKEN: bytes.fromhex('a334e0d000' 'ff40f4'),         # the chooser's name is taken: mov [D+52],eax ; inc [eax-12]
    screens.LOAD: bytes.fromhex('e9fbbc8f00'),                   # the submenu's LOAD CAMPAIGN handler
    screens.OPEN_MENU: bytes.fromhex('5589e583ec40'),
    SELECTORS + 7: bytes.fromhex('75'),                          # jne "unavailable"
}
SAVE = host.START_SOURCE
SAVE_FILE = 'core/' + SAVE
MESSAGE = 'The new campaign could not be prepared. Please choose NEW CAMPAIGN again.'


def previous(raw):
    """The hops this page chains in front of, with every byte it relies on proved (a second application fails here)."""
    for site, old in ((START_PASS, b'\xe8' + hotfix.rel32(START_PASS, START_ROUTINE)), (SELECTORS, SELECTORS_OLD),
                      (AFTER_GAME, b'\xe8' + hotfix.rel32(AFTER_GAME, AFTER_GAME_ROUTINE)),
                      *CONTEXT.items()):
        at = offset(raw, site, len(old))
        if raw[at:at + len(old)] != old:
            raise ValueError(f'Exact native bytes required at {site:#x}')
    hops = {name: hotfix.jump_target(raw, site) for name, site in
            (('take', TAKE), ('pane', PANE), ('tick', TICK_SITE), ('writer', WRITER), ('pump', PUMP))}
    own = b'\x3b\x0d' + screen.WINDOW.to_bytes(4, 'little')          # cmp ecx,[WINDOW]: campaign_new_campaign_screen's TAKE
    at = offset(raw, hops['take'], len(own))
    if raw[at:at + len(own)] != own:
        raise ValueError('The co-op New Campaign TAKE is required')
    at = offset(raw, CHOOSER, len(CHOOSER_OLD))
    hops['chooser'] = None if raw[at:at + len(CHOOSER_OLD)] == CHOOSER_OLD else hotfix.jump_target(raw, CHOOSER)
    return hops


def verify(raw):
    previous(raw)
    alpha5.verify_free(raw, N, STATE_BYTES)


def source(hops):
    s = lambda at: f'{N + at:#x}'
    release = flow.code()[1]['release_string']
    chooser = (f' push 0x183\n jmp {CHOOSER_NEXT:#x}' if hops['chooser'] is None else f' jmp {hops["chooser"]:#x}')
    # ZF set while the lease holds: stage 1..3 and no co-op word.  Changes flags only.
    lease = f''' cmp byte ptr [{s(STAGE)}],{ARMED_STAGE}
 jb {{no}}
 cmp byte ptr [{s(STAGE)}],{LEAVE}
 ja {{no}}
 cmp dword ptr [{M:#x}],0
 jne {{no}}'''
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global take,pane,start_pass,tick,writer,chooser,selectors,pump,after_game

# ---------------------------------------------------------------- TAKE on the co-op character window (ECX = the window)
take:
 pushfd
 cmp ecx,[{screen.WINDOW:#x}]
 jne take_other
 test ecx,ecx
 jz take_other
 cmp dword ptr [{M:#x}],1
 jne take_other
 cmp dword ptr [ecx+{screen.INDEX:#x}],5
 jae take_other
 pushad
 mov byte ptr [{s(STAGE)}],{ARMED_STAGE}
 mov byte ptr [{s(FAILED)}],0
 mov byte ptr [{s(WRITING)}],0
 mov dword ptr [{s(HELD)}],0
 mov eax,[{M + 4:#x}]
 mov [{s(MENUS)}],eax
 inc dword ptr [{s(STARTS)}]
 call [{TICK:#x}]
 mov [{s(AT)}],eax
 popad
 mov dword ptr [{screen.WINDOW:#x}],0
 mov dword ptr [{M:#x}],0                       # an ordinary single-player New from here
 popfd
 .byte {",".join(str(v) for v in TAKE_OLD)}
 jmp {TAKE_NEXT:#x}
take_other:
 popfd
 jmp {hops['take']:#x}

# ---------------------------------------------------------------- the leased World: no pane, no start pass, no tick
pane:
 pushfd
{lease.format(no='pane_other')}
 popfd
 jmp {PANE_NONE:#x}
pane_other:
 popfd
 jmp {hops['pane']:#x}

start_pass:
 pushfd
{lease.format(no='start_run')}
 popfd
 ret
start_run:
 popfd
 jmp {START_ROUTINE:#x}

# ESI = the World; EBX, ESI, EDI are pushed and {TICK_DONE:#x} pops them.
tick:
 pushfd
 pushad
{lease.format(no='tick_other')}
 cmp esi,[{WORLD:#x}]
 jne tick_other
 cmp dword ptr [esi+0x2eb],0
 jne tick_ticked
 mov eax,[{MANAGER:#x}]
 test eax,eax
 jz tick_other
 cmp dword ptr [eax+0x14],1                     # a single-player campaign
 jne tick_other
 mov ebp,esp
 sub esp,544
 and esp,-16
 fxsave [esp]
 fninit
 fldcw [esp]
 cld
 push ebp
 call held
 pop ebp
 fxrstor [esp]
 mov esp,ebp
 popad
 popfd
 mov al,0
 jmp {TICK_DONE:#x}
# A World with ticks behind it while the start is held: the held one never ticks, so the player has loaded a save.
# The start is over; otherwise the next single-player mission would be taken for the co-op one.
tick_ticked:
 cmp byte ptr [{s(STAGE)}],{HELD_STAGE}
 jne tick_other
 mov byte ptr [{s(STAGE)}],0
# both games, once per episode: a lobby with New Campaign selectors leaves their two choices in the campaign table
tick_other:
 cmp dword ptr [{M:#x}],1
 jne tick_on
 cmp esi,[{WORLD:#x}]
 jne tick_on
 cmp dword ptr [esi+0x2eb],{FIRST_TICK}
 jb tick_on
 movzx eax,byte ptr [esi+{OPTION_BYTE:#x}]
 dec eax
 cmp eax,1
 ja tick_on
 mov eax,[{EPISODE:#x}]
 cmp eax,[{s(CHOSEN_OF)}]
 je tick_on
 cmp dword ptr [{MANAGER:#x}],0
 je tick_on
 mov [{s(CHOSEN_OF)}],eax
 mov ebp,esp
 sub esp,544
 and esp,-16
 fxsave [esp]
 fninit
 fldcw [esp]
 cld
 push ebp
 call choices
 pop ebp
 fxrstor [esp]
 mov esp,ebp
tick_on:
 popad
 popfd
 jmp {hops['tick']:#x}

# ESI = the World
choices:
 mov eax,[esi+{DIFFICULTY:#x}]
 cmp eax,3
 ja choice_reserve
 mov ebx,offset difficulty_name
 lea ebp,[digits+eax*2]
 call store
choice_reserve:
 mov ebx,offset reserve_name
 mov ebp,offset digits+2                        # '1' Enabled, '0' Disabled
 cmp byte ptr [esi+{OPTION_BYTE:#x}],1
 je store
 mov ebp,offset digits
# EBX = the variable's name, EBP = its value (C strings): the current campaign's table, by the native writer.
store:
 sub esp,8
 mov dword ptr [esp],0
 mov dword ptr [esp+4],0
 push dword ptr [0x82ea44]
 push ebx
 lea ecx,[esp+8]
 call {NEW_STRING:#x}
 push dword ptr [0x82ea44]
 push ebp
 lea ecx,[esp+12]
 call {NEW_STRING:#x}
 lea eax,[esp+4]
 push eax
 lea eax,[esp+4]
 push eax
 mov ecx,[{MANAGER:#x}]
 add ecx,{TABLE:#x}
 call {SET_VARIABLE:#x}
 lea ecx,[esp+4]
 call {release:#x}
 mov ecx,esp
 call {release:#x}
 add esp,8
 ret

held:
 cmp byte ptr [{s(STAGE)}],{ARMED_STAGE}
 jne held_wait
 mov byte ptr [{s(STAGE)}],{HELD_STAGE}
 call [{TICK:#x}]
 mov [{s(AT)}],eax
held_wait:
 cmp byte ptr [{s(STAGE)}],{HELD_STAGE}
 jne held_done                                  # captured: only hold until the pump leaves
 inc dword ptr [{s(HELD)}]
 cmp dword ptr [{s(HELD)}],{HOLD_FRAMES}
 jb held_done
 # campaign_entry_capture's scope: nothing open, nothing paused, the ordinary World writer
 mov esi,[{WORLD:#x}]
 cmp dword ptr [esi+0x2db],0
 jne held_busy
 mov eax,[{GAME:#x}]
 test eax,eax
 jz held_busy
 cmp dword ptr [eax+0x156],0
 jne held_busy
 cmp byte ptr [eax+0x15a],0
 jne held_busy
 cmp dword ptr [eax+0x15c],0
 jne held_busy
 mov ecx,[{MANAGER:#x}]
 call {PREDICATE:#x}
 test al,al
 jnz held_busy
 call capture
 mov byte ptr [{s(STAGE)}],{LEAVE}
held_done:
 ret
held_busy:
 call [{TICK:#x}]
 sub eax,[{s(AT)}]
 cmp eax,{HELD_MS}
 jb held_done
 mov byte ptr [{s(FAILED)}],1
 mov dword ptr [{s(WHY)}],1
 mov byte ptr [{s(STAGE)}],{LEAVE}
 ret

capture:
 # empty the staging file first: an earlier one must not pass for this campaign's
 push 0
 push 0x80
 push 2
 push 0
 push 0
 push 0x40000000
 push offset save_file
 call dword ptr [{CREATE_FILE:#x}]
 mov ecx,2
 cmp eax,-1
 je capture_failed
 push eax
 call dword ptr [{CLOSE_HANDLE:#x}]
 mov ecx,{N + NAME:#x}
 call {release:#x}
 push dword ptr [0x82ea44]
 push offset save_name
 mov ecx,{N + NAME:#x}
 call {NEW_STRING:#x}
 mov dword ptr [{s(WRITES)}],0
 mov dword ptr [{s(RESULT)}],0
 mov byte ptr [{s(WRITING)}],1
 mov ecx,[{GAME:#x}]
 call {QUICKSAVE:#x}
 mov byte ptr [{s(WRITING)}],0
 mov ecx,3
 cmp dword ptr [{s(WRITES)}],1
 jne capture_failed
 mov ecx,4
 cmp dword ptr [{s(RESULT)}],1
 jne capture_failed
 push 0
 push 0x80
 push 3
 push 0
 push 1
 push 0x80000000
 push offset save_file
 call dword ptr [{CREATE_FILE:#x}]
 mov ecx,5
 cmp eax,-1
 je capture_failed
 mov esi,eax
 push 0
 mov eax,esp
 push eax
 push esi
 call dword ptr [{FILE_SIZE:#x}]
 pop edi
 push eax
 push esi
 call dword ptr [{CLOSE_HANDLE:#x}]
 pop eax
 mov ecx,6
 test edi,edi
 jnz capture_failed
 cmp eax,-1
 je capture_failed
 cmp eax,{MINIMUM_SAVE}
 jb capture_failed
 inc dword ptr [{s(CAPTURES)}]
 ret
capture_failed:
 mov byte ptr [{s(FAILED)}],1
 mov [{s(WHY)}],ecx
 ret

# The QuickSave writer (thiscall, five arguments, the first the path String): ours while we capture.
writer:
 cmp byte ptr [{s(WRITING)}],1
 jne writer_other
 cmp dword ptr [esp],{WRITER_NEXT:#x}
 jne writer_other
 cmp ecx,[{MANAGER:#x}]
 jne writer_other
 inc dword ptr [{s(WRITES)}]
 push dword ptr [esp+20]
 push dword ptr [esp+20]
 push dword ptr [esp+20]
 push dword ptr [esp+20]
 push {N + NAME:#x}
 call {hops['writer']:#x}
 push eax
 movzx eax,al
 mov [{s(RESULT)}],eax
 pop eax
 ret 20
writer_other:
 jmp {hops['writer']:#x}

# ---------------------------------------------------------------- the Load chooser of the pressed LOAD CAMPAIGN
chooser:
 cmp byte ptr [{s(STAGE)}],{PRESSING}
 jne chooser_other
 mov eax,[{s(NAME)}]
 test eax,eax
 jz chooser_other
 mov byte ptr [{s(STAGE)}],{LOBBY}
 mov ecx,[{EPISODE:#x}]                         # the episode this Load began
 mov [{s(EPISODE_OF)}],ecx
 jmp {CHOOSER_TAKEN:#x}
chooser_other:
{chooser}

# ---------------------------------------------------------------- the two New Campaign choices in that Load's lobby
selectors:
 cmp byte ptr [{s(STAGE)}],{LOBBY}
 jne selectors_stock
 push eax
 mov eax,[{EPISODE:#x}]
 cmp eax,[{s(EPISODE_OF)}]
 pop eax
 jne selectors_stock
 cmp dword ptr [{LOADED:#x}],1
 jne selectors_stock
 cmp eax,eax                                    # equal: go on to the other tests
 jmp {SELECTORS + 7:#x}
selectors_stock:
 cmp dword ptr [{LIFECYCLE:#x}],1
 jmp {SELECTORS + 7:#x}

# ---------------------------------------------------------------- the leased game has ended
after_game:
 cmp byte ptr [{s(STAGE)}],{MENU_WAIT}                  # our own exit: the Main Menu stays, no submenu over it
 jne after_game_stock
 ret
after_game_stock:
 jmp {AFTER_GAME_ROUTINE:#x}

# ---------------------------------------------------------------- the main pump
pump:
 pushfd
 cmp byte ptr [{s(STAGE)}],0
 je pump_on
 cmp byte ptr [{s(STAGE)}],{LOBBY}
 je pump_on
 cmp byte ptr [{s(BUSY)}],0
 jne pump_on                                    # a window built below runs its own pump
 mov byte ptr [{s(BUSY)}],1
 pushad
 mov ebp,esp
 sub esp,544
 and esp,-16
 fxsave [esp]
 fninit
 fldcw [esp]
 cld
 push ebp
 call poll
 pop ebp
 fxrstor [esp]
 mov esp,ebp
 popad
 mov byte ptr [{s(BUSY)}],0
pump_on:
 popfd
 jmp {hops['pump']:#x}

buttons:                                        # EAX = the main menu's co-op, single player and multiplayer presses
 mov eax,[{M + 8:#x}]
 add eax,[{M + 12:#x}]
 add eax,[{M + 16:#x}]
 ret

age:                                            # EAX = ms since AT
 call [{TICK:#x}]
 sub eax,[{s(AT)}]
 ret

poll:
 mov al,[{s(STAGE)}]
 cmp al,{ARMED_STAGE}
 je starting
 cmp al,{HELD_STAGE}
 je starting
 cmp al,{LEAVE}
 je leave
 cmp al,{MENU_WAIT}
 je menu_wait
 cmp al,{SUBMENU_WAIT}
 je submenu_wait
 ret
# a Main Menu built before the capture: the start failed, or the player left the held World
starting:
 mov eax,[{M + 4:#x}]
 cmp eax,[{s(MENUS)}]
 jne drop
 cmp byte ptr [{s(STAGE)}],{ARMED_STAGE}
 jne done                                       # a held World times itself out
 call age
 cmp eax,{ARMED_MS}
 ja drop
done:
 ret
drop:
 mov byte ptr [{s(STAGE)}],0
 ret
# build the Main Menu: the game menu's own exit, which retires the campaign and its windows
leave:
 mov eax,[{M + 4:#x}]
 cmp eax,[{s(MENUS)}]
 jne drop
 cmp dword ptr [{GAME:#x}],0
 je drop
 call buttons
 mov [{s(PRESSED)}],eax
 call [{TICK:#x}]
 mov [{s(AT)}],eax
 push 0x124
 call {ALLOCATE:#x}
 add esp,4
 test eax,eax
 jz drop
 mov byte ptr [{s(STAGE)}],{MENU_WAIT}
 push dword ptr [{GUI:#x}]
 mov ecx,eax
 call {MAIN_MENU:#x}
 ret
menu_wait:
 call age
 cmp eax,{MENU_MS}
 ja drop
 cmp dword ptr [{GAME:#x}],0
 jne done
 cmp dword ptr [{M:#x}],0
 jne drop
 mov eax,[{M + 4:#x}]
 cmp eax,[{s(MENUS)}]
 jbe done
 call buttons
 cmp eax,[{s(PRESSED)}]
 jne drop                                       # the player takes over
 mov eax,[{M + 24:#x}]
 mov edx,0x124
 call {READABLE:#x}
 test eax,eax
 jz done
 mov ecx,[{M + 24:#x}]
 cmp dword ptr [ecx],{screens.MAIN_MENU_VTABLE:#x}
 jne done
 mov byte ptr [{s(STAGE)}],{SUBMENU_WAIT}
 push 0
 call {screens.OPEN_MENU:#x}
 ret
submenu_wait:
 call age
 cmp eax,{MENU_MS}
 ja drop
 cmp dword ptr [{M:#x}],1
 jne drop
 cmp dword ptr [{D:#x}],5
 jne done
 cmp dword ptr [{D + 4:#x}],0
 jne drop
 call buttons
 mov edx,[{s(PRESSED)}]
 inc edx                                        # our own open_menu counted one
 cmp eax,edx
 jne drop
 mov eax,[{D + 8:#x}]
 mov edx,0xfa
 call {READABLE:#x}
 test eax,eax
 jz done
 mov esi,[{D + 8:#x}]
 cmp dword ptr [esi],{screens.SUBMENU_VTABLE:#x}
 jne done
 cmp byte ptr [{s(FAILED)}],0
 jne message
 mov byte ptr [{s(STAGE)}],{PRESSING}
 push 0
 mov ecx,esi
 call {screens.LOAD:#x}                          # LOAD CAMPAIGN; its chooser takes the staging file
 cmp byte ptr [{s(STAGE)}],{PRESSING}
 je drop                                        # refused before the chooser
 ret
# the game's own message window over the co-op menu (ESI)
message:
 mov byte ptr [{s(STAGE)}],0
 sub esp,12
 mov dword ptr [esp],0
 mov dword ptr [esp+4],0
 push dword ptr [0x82ea44]
 push offset refused
 lea ecx,[esp+16]
 call {NEW_STRING:#x}
 mov eax,esp
 push eax
 push 4
 lea eax,[esp+16]
 push eax
 push esi
 call {MESSAGE_BOX:#x}
 add esp,16
 lea ecx,[esp+8]
 call {release:#x}
 add esp,12
 ret

digits: .asciz "0"
 .asciz "1"
 .asciz "2"
 .asciz "3"
difficulty_name: .asciz "{CAMPAIGN_DIFFICULTY_VARIABLE}"
reserve_name: .asciz "{reserve_xp.VARIABLE}"
save_name: .asciz "{SAVE}"
save_file: .asciz "{SAVE_FILE}"
refused: .asciz "{MESSAGE}"
'''


def build(address, hops):
    machine, labels = emitter.assemble(source(hops), address, 'take')
    if len(machine) > hotfix.PAGE:
        raise ValueError('Bounded New Campaign start page exceeded')
    return machine + bytes(hotfix.PAGE - len(machine)), labels


def plan(raw):
    verify(raw)
    hops = previous(raw)
    machine, labels = build(hotfix.next_page_address(raw), hops)

    def patch(site, label, size=5, opcode=b'\xe9'):
        return site, opcode + hotfix.rel32(site, labels[label]) + b'\x90' * (size - 5)

    return machine, [patch(TAKE, 'take'), patch(PANE, 'pane'), patch(START_PASS, 'start_pass', opcode=b'\xe8'),
                     patch(TICK_SITE, 'tick'), patch(WRITER, 'writer', opcode=b'\xe8'), patch(CHOOSER, 'chooser'),
                     patch(PUMP, 'pump'), patch(SELECTORS, 'selectors', size=7),
                     patch(AFTER_GAME, 'after_game', opcode=b'\xe8')]


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)
