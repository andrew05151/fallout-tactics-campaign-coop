"""Native in-process loading curtain for automatic cooperative transitions (Alpha 3.1).

Presentation only.  It reads the existing native state pages (reconnect ``J``, delivery ``Q``) every frame,
never writes them, and never touches networking.  Two hooks, both proven on Wine in the Step 0 spike
(``poc/alpha31-goal10/ACTIVE_GOAL10_RECOVERY.md``):

* ``FRAME_HOOK`` 0x778a6e inside the display frame function 0x778940.  While the curtain is raised the
  engine's present Blts are skipped (jump to 0x778c0a) and the primary surface is painted through GDI
  (pre-composited 800x600 BMP, real text).  When the curtain drops, one full engine blit (0x778bef)
  restores the screen.
* ``INPUT_HOOK`` 0x785893 in Win32Window::Process.  While raised, key-down/char and mouse-button-down
  messages take the native default path (0x785ec9).  Mouse moves, button-ups, system keys and all
  activation/paint messages are untouched.

Raise rule (reads only): cooperative mode (0x948000==1) and reconnect state ``J`` in 3..10 for either role,
or J==2 on the Host once its multiplayer session is retired (World+0x7c9==0) and no native UI mode such
as the original Pip-Boy briefing is open (Game+0x156==0), because that briefing needs a human click.  J==2 alone is the persistent
"qualified on the world map" state and never raises; J==0/1/11/12 (manual lobby, normal play, admitted)
never raise; J==13 only turns an already-raised curtain into the failure card.  J==13 or Q==13 show the failure card, dismissible with Enter/Space/Esc or a click;
a 150 s no-progress or 360 s total watchdog shows the same card.  F12 (after 20 s) hides the curtain for
the rest of the transition.  If the art or GDI cannot be loaded the curtain disables itself.
"""
from functools import lru_cache
import hashlib
import struct

from tools import campaign_pe_layout as layout
from tools.campaign_freeport_debrief_patch import assemble
from tools.campaign_lobby_controls import append_code
from tools.campaign_session_lifecycle import offset

FRAME_HOOK = 0x778a6e
FRAME_DISPLACED = bytes.fromhex('3bc10f8479010000')
FRAME_NORMAL, FRAME_SKIP, FRAME_FULL = 0x778a76, 0x778c0a, 0x778bef
INPUT_HOOK = 0x785893
INPUT_DISPLACED = bytes.fromhex('81fd04010000')
INPUT_REPLAY, INPUT_DEFAULT = 0x785899, 0x785ec9
DATA = 0x1540000                 # zero-fill .ldxdat range no earlier module uses
DATA_BYTES = 0x1000
J = 0x1581dc0                    # campaign_entry_reconnect.DATA
Q = 0xd20000                     # campaign_load_delivery.DATA
REFUSALS = 0x1561050             # campaign_recoverable_map.DATA: native map-admission refusal counter
COOP_MODE = 0x948000
TICK = 0x7fc14c                  # kernel32!GetTickCount IAT slot
ART = 'core/gui/coop-curtain/curtain.bmp'
HOOK_SPANS = ((FRAME_HOOK, 8), (INPUT_HOOK, 6))

# data page layout
O_FN, O_FONT_T, O_FONT_B, O_LOAD, O_BMP = 0x00, 0x20, 0x24, 0x28, 0x2c
O_STATE, O_RAISE, O_STEP, O_DRAW, O_SIG = 0x40, 0x44, 0x48, 0x4c, 0x50
O_FAIL, O_WAS, O_FRAMES, O_BLOCKS, O_RAISES, O_DROPS, O_GOT, O_ROLE = 0x58, 0x5c, 0x60, 0x64, 0x68, 0x6c, 0x74, 0x78
O_BUF = 0x100
STATE_BYTES = 0x400

DEMO_FEED = '''
demo_feed:
 push ebx
 call [0x7fc14c]
 mov ebx,eax
 shr ebx,15
 and ebx,1
 inc ebx
 mov [JJ+4],ebx
 shr eax,11
 and eax,15
 mov dword ptr [QQ],0
 mov dword ptr [QQ+4],2
 mov dword ptr [QQ+68],471040
 mov dword ptr [QQ+72],0
 mov dword ptr [JJ+252],17
 mov ecx,1
 cmp eax,1
 jne df2
 mov ecx,2
 jmp df_set
df2:
 cmp eax,2
 jne df3
 mov ecx,3
 jmp df_set
df3:
 cmp eax,3
 jne df4
 mov ecx,5
 jmp df_set
df4:
 cmp eax,4
 jne df5
 mov ecx,6
 jmp df_set
df5:
 cmp eax,5
 jne df6
 mov ecx,7
 jmp df_set
df6:
 cmp eax,6
 jne df7
 mov ecx,8
 mov dword ptr [QQ],2
 mov dword ptr [QQ+72],102400
 jmp df_set
df7:
 cmp eax,7
 jne df8
 mov ecx,8
 mov dword ptr [QQ],2
 mov dword ptr [QQ+72],307200
 jmp df_set
df8:
 cmp eax,8
 jne df9
 mov ecx,8
 mov dword ptr [QQ],3
 mov dword ptr [QQ+72],471040
 jmp df_set
df9:
 cmp eax,9
 jne df10
 mov ecx,9
 mov dword ptr [QQ],4
 jmp df_set
df10:
 cmp eax,10
 jne df11
 mov ecx,10
 mov dword ptr [QQ],5
 jmp df_set
df11:
 cmp eax,11
 jne df12
 mov ecx,11
 jmp df_set
df12:
 cmp eax,12
 jae df13
 jmp df_set
df13:
 cmp eax,14
 jae df_set
 mov ecx,13
 mov dword ptr [QQ],13
df_set:
 mov [JJ],ecx
 pop ebx
 ret
'''

TEXT = {
    'title': 'LOADING',
    'title_fail': 'TRANSITION PROBLEM',
    'rows': ('PREPARING MISSION', 'CONNECTING PLAYERS', 'SYNCHRONIZING SQUAD', 'STARTING MISSION'),
    'footer_ok_host': 'Campaign checkpoints are saved on the Host computer. Please wait.',
    'footer_ok_guest': 'Your Host is loading the campaign. Please wait.',
    'fail1': 'The automatic transition did not complete.',
    'fail_host': 'Press Enter. Then exit both games; Host: Co-op Campaign > Load the newest save.',
    'fail_guest': 'Press Enter. Then exit both games; wait for the Host, then Co-op Campaign > Join.',
    'slow1': 'The transition is taking longer than expected.',
    'slow2': 'Press Enter to show the game screen. Nothing has been changed.',
}


def asm_text():
    t = TEXT
    s = lambda label, value: f'{label}: .asciz "{value}"\n'
    strings = ''.join([
        s('s_title', t['title']), s('s_title_fail', t['title_fail']),
        s('s_row0', t['rows'][0]), s('s_row1', t['rows'][1]), s('s_row2', t['rows'][2]), s('s_row3', t['rows'][3]),
        s('s_foot_host', t['footer_ok_host']), s('s_foot_guest', t['footer_ok_guest']),
        s('s_fail1', t['fail1']), s('s_fail_host', t['fail_host']), s('s_fail_guest', t['fail_guest']),
        s('s_slow1', t['slow1']), s('s_slow2', t['slow2']),
        s('s_pend', '[  ]'), s('s_act', '>>'), s('s_done', 'OK'), s('s_err', 'X'),
        s('s_d_prep_h', 'Saving and preparing the next area'),
        s('s_d_prep_g', 'Waiting for the Host to prepare'),
        s('s_d_room_h', 'Creating the co-op room'),
        s('s_d_wait_h', 'Waiting for the other player'),
        s('s_d_search', 'Searching for the Host room, checks: '),
        s('s_d_joined', 'Joined the Host'),
        s('s_d_sent', 'Sent KB: '), s('s_d_recv', 'Received KB: '), s('s_d_of', ' of '),
        s('s_d_verify', 'Verifying campaign data'),
        s('s_d_ready', 'Ready. Waiting for the Host to start'),
        s('s_d_start', 'Starting the mission'),
        s('s_elapsed', 'ELAPSED '), s('s_slash', ' / '),
        s('gdi_name', 'gdi32.dll'), s('arial', 'Arial'), s('bmp_path', ART),
        s('n0', 'SetDIBitsToDevice'), s('n1', 'SetBkMode'), s('n2', 'SetTextColor'),
        s('n3', 'SelectObject'), s('n4', 'TextOutA'), s('n5', 'CreateFontA'), s('n6', 'SetBkColor'),
        s('s_ban_map', ' Encounter pending - waiting '),
        s('s_ban_save', ' Saving or Host menu - waiting '),
    ])
    return strings


def source(demo=False):
    D = DATA
    J = DATA + 0x800 if demo else globals()['J']
    Q = DATA + 0xa00 if demo else globals()['Q']
    coop_check = '' if demo else f' cmp dword ptr [{COOP_MODE:#x}],1\n jne ev_off\n'
    feed = DEMO_FEED.replace('JJ', f'{J:#x}').replace('QQ', f'{Q:#x}') if demo else ''
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global frame,gate
.equ D,{D:#x}
.equ J,{J:#x}
.equ Q,{Q:#x}
.equ REFUSALS,{REFUSALS:#x}

# ---------------------------------------------------------------- frame hook
frame:
 pushfd
 pushad
{('call demo_feed' if demo else '')}
 call evaluate
 test eax,eax
 jz inactive
 # raised: repaint on change or every 250 ms
 mov esi,[esp+4]
 call [{TICK:#x}]
 mov edx,eax
 sub edx,[D+{O_DRAW:#x}]
 cmp edx,250
 jae paint
 cmp dword ptr [D+{O_WAS:#x}],0
 je paint
 cmp dword ptr [D+0x7c],0
 jne paint
 jmp painted
paint:
 mov [D+{O_DRAW:#x}],eax
 mov dword ptr [D+0x7c],0
 mov ebp,esp
 sub esp,544
 and esp,-16
 fxsave [esp]
 fninit
 fldcw [esp]
 cld
 lea eax,[ebp+36+0x54]
 push eax
 push esi
 call draw
 add esp,8
 fxrstor [esp]
 mov esp,ebp
 test eax,eax
 jnz paint_failed
 inc dword ptr [D+{O_FRAMES:#x}]
painted:
 mov dword ptr [D+{O_WAS:#x}],1
 popad
 popfd
 jmp {FRAME_SKIP:#x}
paint_failed:
 # The primary surface could not give a DC (for example a different display mode): disable the curtain
 # permanently and let the engine present normally instead of freezing the screen.
 mov dword ptr [D+{O_LOAD:#x}],2
 mov dword ptr [D+{O_STATE:#x}],0
 mov dword ptr [D+{O_WAS:#x}],0
 popad
 popfd
 jmp {FRAME_FULL:#x}
inactive:
 cmp dword ptr [D+{O_WAS:#x}],0
 jne inactive_drop
 call banner_eval                # Guest-only status banner: 0 none, 1 map prompt pending, 2 Host stalled in a mission
 test eax,eax
 jz banner_off
 mov ebx,eax
 call [{TICK:#x}]
 cmp dword ptr [D+0xa0],0
 je banner_paint
 mov edx,eax
 sub edx,[D+0xa4]
 cmp edx,250
 jb banner_shown
banner_paint:
 mov [D+0xa4],eax
 inc dword ptr [D+0xa8]
 mov byte ptr [D+0xa0],0         # owned only after a successful paint (a failed repaint must not leave it set)
 call ensure
 test eax,eax
 jz normal                       # assets unavailable: the optional banner never takes the frame
 mov esi,[esp+4]
 mov ebp,esp
 sub esp,544
 and esp,-16
 fxsave [esp]
 fninit
 fldcw [esp]
 cld
 lea eax,[ebp+36+0x54]
 push ebx
 push eax
 push esi
 call draw_banner
 add esp,12
 fxrstor [esp]
 mov esp,ebp
 test eax,eax
 jnz inactive_drop               # draw failed: repaint the whole screen (an older banner may remain), never skip
 mov dword ptr [D+0xa0],1
banner_shown:
 popad
 popfd
 jmp {FRAME_SKIP:#x}             # the engine would repaint the whole screen over the banner
banner_off:
 cmp dword ptr [D+0xa0],0
 je normal
 mov dword ptr [D+0xa0],0        # erase: let the engine repaint the whole screen once
 popad
 popfd
 jmp {FRAME_FULL:#x}
inactive_drop:
 mov dword ptr [D+{O_WAS:#x}],0
 popad
 popfd
 jmp {FRAME_FULL:#x}
normal:
 popad
 popfd
normal2:
 cmp eax,ecx
 je to_full
 jmp {FRAME_NORMAL:#x}
to_full:
 jmp {FRAME_FULL:#x}

# Guest-only stall detector. The Host streams a map packet about every 200 ms (applied sequence at the map-update page)
# and its simulation counter advances in a mission; both stop while the Host holds a modal prompt or its Save pause.
banner_eval:
 push ebx
 cmp dword ptr [{COOP_MODE:#x}],1
 jne be_off
 cmp dword ptr [J+4],2
 jne be_off
 mov eax,[J]
 cmp eax,2
 je be_map
 cmp eax,1
 jne be_off
 mov ecx,[0x8bc564]
 test ecx,ecx
 jz be_off
 mov edx,[0x8bc384]
 test edx,edx
 jz be_off
 cmp dword ptr [edx],0x801ac8
 jne be_off
 cmp dword ptr [edx+0x156],14        # normal tactical play (briefings and other UI modes differ)
 jne be_off
 mov eax,[ecx+0x2eb]
 mov ebx,1800
 mov edx,2
 jmp be_watch
be_map:
 mov eax,[0x15b2034]
 test eax,eax
 jz be_off
 mov ebx,1500
 mov edx,1
be_watch:
 cmp eax,[D+0x90]
 jne be_change
 cmp edx,[D+0x98]
 jne be_change
 call [{TICK:#x}]
 sub eax,[D+0x94]
 cmp eax,ebx
 jb be_off
 mov eax,[D+0x98]
 pop ebx
 ret
be_change:
 mov [D+0x90],eax
 mov [D+0x98],edx
 call [{TICK:#x}]
 mov [D+0x94],eax
be_off:
 xor eax,eax
 pop ebx
 ret

# draw_banner(surface, RECT*, kind) cdecl: one opaque text line at the top of the client area
draw_banner:
 push ebp
 mov ebp,esp
 sub esp,16
 push ebx
 push esi
 push edi
 mov esi,[ebp+8]
 mov edi,[ebp+12]
 mov ecx,[esi+0x199]
 test ecx,ecx
 jz db_fail
 mov edx,[ecx]
 lea eax,[ebp-4]
 push eax
 push ecx
 call [edx+0x44]                 # IDirectDrawSurface7::GetDC
 test eax,eax
 jnz db_fail
 mov ebx,[ebp-4]
 mov [D+0x80],ebx
 mov [D+0x84],edi
 push 2
 push ebx
 call [D+4]                      # SetBkMode(OPAQUE)
 push 0x201810
 push ebx
 call [D+24]                     # SetBkColor
 push {O_FONT_B}
 call F
 add esp,4
 mov eax,offset s_ban_map
 cmp dword ptr [ebp+16],2
 jne db_text
 mov eax,offset s_ban_save
db_text:
 push 0x2fb8ff
 push eax
 push 10
 push 250
 call T
 add esp,16
 mov edi,eax                     # TextOutA result
 mov ecx,[esi+0x199]
 mov edx,[ecx]
 push dword ptr [D+0x80]
 push ecx
 call [edx+0x68]                 # IDirectDrawSurface7::ReleaseDC
 xor eax,eax
 test edi,edi
 sete al                         # 1 = nothing was drawn
 jmp db_done
db_fail:
 mov eax,1
db_done:
 pop edi
 pop esi
 pop ebx
 mov esp,ebp
 pop ebp
 ret

# ---------------------------------------------------------------- input gate (EBP=msg, EBX=wParam)
gate:
 pushfd
 pushad
 mov eax,[D+{O_STATE:#x}]
 cmp eax,1
 je gate_active
 cmp eax,2
 jne gate_replay
gate_active:
 cmp ebp,0x100
 je gate_key
 cmp ebp,0x102
 je gate_swallow
 cmp ebp,0x201
 je gate_mouse
 cmp ebp,0x203
 je gate_mouse
 cmp ebp,0x204
 je gate_swallow
 cmp ebp,0x206
 je gate_swallow
 cmp ebp,0x207
 je gate_swallow
 cmp ebp,0x209
 je gate_swallow
 cmp ebp,0x20a
 je gate_swallow
 jmp gate_replay
gate_key:
 cmp ebx,0x7b                    # F12 escape after 20 s of curtain
 jne gate_dismiss_key
 call [{TICK:#x}]
 sub eax,[D+{O_RAISE:#x}]
 cmp eax,20000
 jb gate_swallow
 mov dword ptr [D+{O_STATE:#x}],3
 jmp gate_swallow
gate_dismiss_key:
 cmp dword ptr [D+{O_STATE:#x}],2
 jne gate_swallow
 cmp ebx,0x0d
 je gate_dismiss
 cmp ebx,0x20
 je gate_dismiss
 cmp ebx,0x1b
 je gate_dismiss
 jmp gate_swallow
gate_mouse:
 cmp dword ptr [D+{O_STATE:#x}],2
 jne gate_swallow
gate_dismiss:
 mov dword ptr [D+{O_STATE:#x}],3
gate_swallow:
 inc dword ptr [D+{O_BLOCKS:#x}]
 popad
 popfd
 jmp {INPUT_DEFAULT:#x}
gate_replay:
 popad
 popfd
 cmp ebp,0x104
 jmp {INPUT_REPLAY:#x}

# ---------------------------------------------------------------- evaluator (EAX=1 raised/failed visible)
evaluate:
 push ebx
 cmp dword ptr [D+{O_STATE:#x}],0
 jne ev_after_coop             # an already-raised curtain ignores transient co-op flag changes
{coop_check}ev_after_coop: cmp dword ptr [D+{O_LOAD:#x}],2
 je ev_off                       # assets unavailable: never hide the game
 # A refused destination ("unavailable for the current co-op transition") raises its own native modal dialog
 # that needs a click. Never raise over it or swallow its input: remember a new refusal (the original map
 # admission guard counter) and stay down until the reconnect state J leaves the persistent map state 2.
 mov eax,[REFUSALS]
 cmp eax,[D+0x88]
 je ev_refusal_seen
 mov [D+0x88],eax
 mov dword ptr [D+0x8c],1
ev_refusal_seen:
 mov eax,[J]
 cmp eax,2
 je ev_refusal_keep
 mov dword ptr [D+0x8c],0
ev_refusal_keep:
 cmp eax,13
 je ev_native_fail
 cmp eax,2
 jb ev_off
 cmp eax,10
 ja ev_off
 cmp eax,2
 jne ev_range
 cmp dword ptr [D+0x8c],0
 jne ev_off
 # J==2 is the persistent "qualified on the world map" state. Only the Host after it retired its
 # multiplayer session (World+0x7c9 == 0) is mid-transition; the Guest raises from J==3 (session lost).
 cmp dword ptr [J+4],1
 jne ev_off
 mov ecx,[0x8bc564]
 test ecx,ecx
 jz ev_j2_true
 cmp byte ptr [ecx+0x7c9],0
 je ev_j2_true
 # World flag says multiplayer again: keep an already-raised curtain for a 3 s grace so the World swap
 # during the Host's session retirement cannot flash the screen underneath.
 cmp dword ptr [D+{O_STATE:#x}],1
 jne ev_off
 call [{TICK:#x}]
 sub eax,[D+0x70]
 cmp eax,3000
 ja ev_off
 jmp ev_range
ev_j2_true:
 # The Host's original Pip-Boy briefing (START MISSION) is shown while its session is retired and
 # needs a human click: Game+0x156 != 0 means a native UI mode is open, so never cover it.
 mov ecx,[0x8bc384]
 test ecx,ecx
 jz ev_j2_go
 cmp dword ptr [ecx],0x801ac8
 jne ev_j2_go
 cmp dword ptr [ecx+0x156],0
 jne ev_off
ev_j2_go:
 call [{TICK:#x}]
 mov [D+0x70],eax
 jmp ev_range
ev_native_fail:
 # A native error only matters to a curtain that is already up (never raise from idle on J==13).
 cmp dword ptr [D+{O_STATE:#x}],0
 je ev_off
ev_range:
 mov ebx,[D+{O_STATE:#x}]
 cmp ebx,3
 je ev_hidden
 call [{TICK:#x}]
 test ebx,ebx
 jnz ev_have
 # raise: load assets first so a failed load never blanks the screen
 push eax
 call ensure
 test eax,eax
 pop eax
 jz ev_off
 call [{TICK:#x}]
 mov [D+{O_RAISE:#x}],eax
 mov [D+{O_STEP:#x}],eax
 mov dword ptr [D+{O_STATE:#x}],1
 mov dword ptr [D+0x7c],1
 mov dword ptr [D+{O_FAIL:#x}],0
 mov dword ptr [D+{O_SIG:#x}],-1
 inc dword ptr [D+{O_RAISES:#x}]
 mov ebx,1
ev_have:
 # progress signature: J, Q.state, Q.offset/4096
 mov ecx,[J]
 mov edx,[Q]
 shl edx,8
 add ecx,edx
 mov edx,[Q+72]
 shr edx,12
 shl edx,16
 add ecx,edx
 cmp ecx,[D+{O_SIG:#x}]
 je ev_same
 mov [D+{O_SIG:#x}],ecx
 mov [D+{O_STEP:#x}],eax
 mov dword ptr [D+0x7c],1
ev_same:
 cmp ebx,2
 je ev_visible
 cmp dword ptr [J],13
 je ev_fail_native
 cmp dword ptr [Q],13
 je ev_fail_native
 mov edx,eax
 sub edx,[D+{O_STEP:#x}]
 cmp edx,150000
 ja ev_fail_slow
 mov edx,eax
 sub edx,[D+{O_RAISE:#x}]
 cmp edx,360000
 ja ev_fail_slow
 jmp ev_visible
ev_fail_native:
 mov dword ptr [D+{O_FAIL:#x}],1
 jmp ev_fail
ev_fail_slow:
 mov dword ptr [D+{O_FAIL:#x}],2
ev_fail:
 mov dword ptr [D+{O_STATE:#x}],2
 mov dword ptr [D+0x7c],1
ev_visible:
 mov eax,1
 pop ebx
 ret
ev_hidden:
 xor eax,eax
 pop ebx
 ret
ev_off:
 # J left the transition window: reset to idle, count the drop once
 cmp dword ptr [D+{O_STATE:#x}],0
 je ev_off_done
 mov dword ptr [D+{O_STATE:#x}],0
 inc dword ptr [D+{O_DROPS:#x}]
ev_off_done:
 xor eax,eax
 pop ebx
 ret

# ---------------------------------------------------------------- asset/GDI loader (EAX=1 ready)
ensure:
 push ebx
 push esi
 cmp dword ptr [D+{O_LOAD:#x}],1
 je ensure_ok
 cmp dword ptr [D+{O_LOAD:#x}],2
 je ensure_fail
 mov dword ptr [D+{O_LOAD:#x}],2
 push offset gdi_name
 call [0x7fc064]                 # LoadLibraryA
 test eax,eax
 jz ensure_fail
 mov ebx,eax
 xor esi,esi
fn_loop:
 push dword ptr [fn_names+esi*4]
 push ebx
 call [0x7fc194]                 # GetProcAddress
 test eax,eax
 jz ensure_fail
 mov [D+esi*4],eax
 inc esi
 cmp esi,7
 jb fn_loop
 # CreateFontA(height,0,0,0,weight,0,0,0,0,0,0,4,0,"Arial") title 22 bold, body 17 bold
 push offset arial
 push 0
 push 4
 push 0
 push 0
 push 0
 push 0
 push 0
 push 0
 push 700
 push 0
 push 0
 push 0
 push -22
 call [D+20]
 mov [D+{O_FONT_T:#x}],eax
 push offset arial
 push 0
 push 4
 push 0
 push 0
 push 0
 push 0
 push 0
 push 0
 push 700
 push 0
 push 0
 push 0
 push -16
 call [D+20]
 mov [D+{O_FONT_B:#x}],eax
 push 0
 push 0
 push 3
 push 0
 push 1
 push 0x80000000
 push offset bmp_path
 call [0x7fc118]                 # CreateFileA
 cmp eax,-1
 je ensure_fail
 mov ebx,eax
 push 0
 push ebx
 call [0x7fc18c]                 # GetFileSize
 mov esi,eax
 cmp esi,0x20000
 jb ensure_fail_close
 cmp esi,0x400000
 ja ensure_fail_close
 push 4
 push 0x3000
 push esi
 push 0
 call [0x7fc090]                 # VirtualAlloc
 test eax,eax
 jz ensure_fail_close
 mov [D+{O_BMP:#x}],eax
 push 0
 lea edx,[D+{O_GOT:#x}]
 push edx
 push esi
 push eax
 push ebx
 call [0x7fc0e4]                 # ReadFile
 push ebx
 call [0x7fc178]                 # CloseHandle
 mov eax,[D+{O_BMP:#x}]
 cmp word ptr [eax],0x4d42       # BM
 jne ensure_fail
 cmp dword ptr [eax+14],40
 jne ensure_fail
 cmp dword ptr [eax+18],800
 jne ensure_fail
 cmp dword ptr [eax+22],600
 jne ensure_fail
 cmp word ptr [eax+28],24
 jne ensure_fail
 mov dword ptr [D+{O_LOAD:#x}],1
ensure_ok:
 mov eax,1
 pop esi
 pop ebx
 ret
ensure_fail_close:
 push ebx
 call [0x7fc178]
ensure_fail:
 xor eax,eax
 pop esi
 pop ebx
 ret

# ---------------------------------------------------------------- text helpers
# puts(EDI=dst, ESI=src): copy asciz, leave EDI at the NUL
puts:
 lodsb
 test al,al
 jz puts_done
 stosb
 jmp puts
puts_done:
 mov byte ptr [edi],0
 ret
# putu(EDI=dst, EAX=value): decimal, leave EDI at the NUL
putu:
 push ebx
 push ecx
 push edx
 mov ebx,10
 xor ecx,ecx
putu_div:
 xor edx,edx
 div ebx
 add dl,48
 push edx
 inc ecx
 test eax,eax
 jnz putu_div
putu_out:
 pop edx
 mov [edi],dl
 inc edi
 loop putu_out
 mov byte ptr [edi],0
 pop edx
 pop ecx
 pop ebx
 ret
# putms(EDI=dst, EAX=milliseconds): m:ss
putms:
 push ebx
 push edx
 xor edx,edx
 mov ebx,1000
 div ebx
 xor edx,edx
 mov ebx,60
 div ebx
 push edx
 call putu
 mov byte ptr [edi],58
 inc edi
 pop eax
 cmp eax,10
 jae putms_two
 mov byte ptr [edi],48
 inc edi
putms_two:
 call putu
 pop edx
 pop ebx
 ret

# T(x, y, ptr, color) cdecl; uses HDC [D+0x80] and RECT* [D+0x84]
T:
 push ebp
 mov ebp,esp
 push esi
 push ebx
 mov ebx,[D+0x80]
 push dword ptr [ebp+20]
 push ebx
 call [D+8]                      # SetTextColor
 mov esi,[ebp+16]
 xor ecx,ecx
T_len:
 cmp byte ptr [esi+ecx],0
 je T_go
 inc ecx
 jmp T_len
T_go:
 mov eax,[D+0x84]
 mov edx,[eax+4]
 add edx,[ebp+12]
 mov eax,[eax]
 add eax,[ebp+8]
 push ecx
 push esi
 push edx
 push eax
 push ebx
 call [D+16]                     # TextOutA
 pop ebx
 pop esi
 pop ebp
 ret

# F(font slot offset) cdecl
F:
 mov eax,[esp+4]
 push dword ptr [D+eax]
 push dword ptr [D+0x80]
 call [D+12]                     # SelectObject
 ret

# ---------------------------------------------------------------- draw(display, rect)
draw:
 push ebp
 mov ebp,esp
 sub esp,16
 push ebx
 push esi
 push edi
 mov esi,[ebp+8]
 mov edi,[ebp+12]
 mov ecx,[esi+0x199]
 test ecx,ecx
 jz draw_fail
 mov edx,[ecx]
 lea eax,[ebp-4]
 push eax
 push ecx
 call [edx+0x44]                 # IDirectDrawSurface7::GetDC
 test eax,eax
 jnz draw_fail
 mov ebx,[ebp-4]
 mov [D+0x80],ebx
 mov [D+0x84],edi
 mov eax,[D+{O_BMP:#x}]
 mov edx,[eax+10]
 add edx,eax
 lea ecx,[eax+14]
 push 0
 push ecx
 push edx
 push 600
 push 0
 push 0
 push 0
 push 600
 push 800
 push dword ptr [edi+4]
 push dword ptr [edi]
 push ebx
 call [D+0]                      # SetDIBitsToDevice
 push 1
 push ebx
 call [D+4]                      # SetBkMode(TRANSPARENT)
 call draw_content
 mov ecx,[esi+0x199]
 mov edx,[ecx]
 push dword ptr [D+0x80]
 push ecx
 call [edx+0x68]                 # IDirectDrawSurface7::ReleaseDC
 xor eax,eax
 jmp draw_done
draw_fail:
 mov eax,1
draw_done:
 pop edi
 pop esi
 pop ebx
 mov esp,ebp
 pop ebp
 ret

draw_content:
 push {O_FONT_T}
 call F
 add esp,4
 cmp dword ptr [D+{O_STATE:#x}],2
 je dc_fail
 push 0x2fb8ff
 push offset s_title
 push 101
 push 475
 call T
 add esp,16
 push {O_FONT_B}
 call F
 add esp,4
 call rows
 call inner_bar
 call footer_ok
 ret
dc_fail:
 push 0x505aff
 push offset s_title_fail
 push 101
 push 475
 call T
 add esp,16
 push {O_FONT_B}
 call F
 add esp,4
 call rows
 call footer_fail
 ret

# current row index -> EAX (0..3), from real native state only
cur_row:
 mov eax,[J]
 cmp eax,5
 jbe crow0
 cmp eax,8
 ja crow3
 mov ecx,[Q]
 cmp ecx,1
 jb crow1
 mov eax,2
 ret
crow1:
 mov eax,1
 ret
crow3:
 cmp eax,13
 jne crow3b
 cmp dword ptr [Q],1
 jb crow1
 mov eax,2
 ret
crow3b:
 mov eax,3
 ret
crow0:
 xor eax,eax
 ret

rows:
 push ebx
 push esi
 push edi
 call cur_row
 mov esi,eax
 xor edi,edi
rl:
 cmp edi,4
 jae rows_done
 imul ebx,edi,70
 add ebx,176
 mov eax,offset s_pend
 mov edx,0x909090
 cmp edi,esi
 jb rg_done
 ja rg_draw
 mov eax,offset s_act
 mov edx,0x2fb8ff
 cmp dword ptr [D+{O_STATE:#x}],2
 jne rg_draw
 mov eax,offset s_err
 mov edx,0x505aff
 jmp rg_draw
rg_done:
 mov eax,offset s_done
 mov edx,0x78dc78
rg_draw:
 push edx
 push eax
 push ebx
 push 467
 call T
 add esp,16
 push 0xffffff
 push dword ptr [row_names+edi*4]
 push ebx
 push 507
 call T
 add esp,16
 cmp edi,esi
 jne rl_next
 mov eax,edi
 call detail
 test eax,eax
 jz rl_next
 push 0xd0d0d0
 push eax
 lea edx,[ebx+22]
 push edx
 push 507
 call T
 add esp,16
rl_next:
 inc edi
 jmp rl
rows_done:
 pop edi
 pop esi
 pop ebx
 ret

# detail(EAX=row) -> EAX = pointer to text, built in the scratch buffer
detail:
 push esi
 push edi
 mov edi,{D+0x100:#x}
 mov ecx,[J+4]                   # role: 1 Host, 2 Guest
 test eax,eax
 jnz d_row1
 mov esi,offset s_d_prep_h
 cmp ecx,1
 je d_copy
 mov esi,offset s_d_prep_g
 jmp d_copy
d_row1:
 cmp eax,1
 jne d_row2
 cmp ecx,1
 jne d_g1
 mov esi,offset s_d_wait_h
 cmp dword ptr [J],6
 jne d_copy
 mov esi,offset s_d_room_h
 jmp d_copy
d_g1:
 mov esi,offset s_d_joined
 cmp dword ptr [J],7
 jne d_copy
 mov esi,offset s_d_search
 call puts
 mov eax,[J+252]
 call putu
 jmp d_have
d_row2:
 cmp eax,2
 jne d_row3
 mov esi,offset s_d_verify
 cmp dword ptr [Q],3
 je d_copy
 mov esi,offset s_d_recv
 cmp dword ptr [Q+4],1
 jne d_xfer
 mov esi,offset s_d_sent
d_xfer:
 call puts
 mov eax,[Q+72]
 shr eax,10
 call putu
 mov esi,offset s_d_of
 call puts
 mov eax,[Q+68]
 shr eax,10
 call putu
 jmp d_have
d_row3:
 mov esi,offset s_d_start
 cmp ecx,1
 je d_copy
 cmp dword ptr [J],9
 jne d_copy
 mov esi,offset s_d_ready
d_copy:
 call puts
d_have:
 mov eax,{D+0x100:#x}
 pop edi
 pop esi
 ret

inner_bar:
 push edi
 push esi
 mov edi,{D+0x100:#x}
 mov esi,offset s_elapsed
 call puts
 call [{TICK:#x}]
 sub eax,[D+{O_RAISE:#x}]
 call putms
 push 0xd0d0d0
 push {D+0x100:#x}
 push 455
 push 470
 call T
 add esp,16
 pop esi
 pop edi
 ret

footer_ok:
 mov eax,offset s_foot_guest
 cmp dword ptr [J+4],1
 jne fo_go
 mov eax,offset s_foot_host
fo_go:
 push 0xd0d0d0
 push eax
 push 533
 push 40
 call T
 add esp,16
 ret

footer_fail:
 mov eax,offset s_fail1
 mov edx,offset s_fail_guest
 cmp dword ptr [J+4],1
 jne ff_pick
 mov edx,offset s_fail_host
ff_pick:
 cmp dword ptr [D+{O_FAIL:#x}],2
 jne ff_go
 mov eax,offset s_slow1
 mov edx,offset s_slow2
ff_go:
 push edx
 push 0xd0d0d0
 push eax
 push 521
 push 40
 call T
 add esp,16
 pop edx
 push 0xd0d0d0
 push edx
 push 545
 push 40
 call T
 add esp,16
 ret

.align 4
fn_names: .long n0,n1,n2,n3,n4,n5,n6
row_names: .long s_row0,s_row1,s_row2,s_row3
{asm_text()}
{feed}
'''


@lru_cache(maxsize=4)
def code(address, demo=False):
    machine, symbols = assemble(source(demo), address, 'frame')
    if not 0 < len(machine) <= 4096:
        raise ValueError('Curtain code exceeds one page')
    return machine, symbols


def _append(raw, demo=False):
    """Link the curtain after the exact installed Alpha 3 image."""
    address = 0x400000 + layout.inspect(raw)['size_of_image']
    machine, symbols = code(address, demo)
    out = bytearray(raw)
    for hook, displaced, label, size in ((FRAME_HOOK, FRAME_DISPLACED, 'frame', 8),
                                         (INPUT_HOOK, INPUT_DISPLACED, 'gate', 6)):
        at = offset(raw, hook, len(displaced))
        if raw[at:at+len(displaced)] != displaced:
            raise ValueError(f'Exact native curtain hook site required at {hook:#x}')
        out[at:at+size] = (b'\xe9' + struct.pack('<i', symbols[label] - hook - 5)
                          + b'\x90' * (size - 5))
    return append_code(out, address, machine)


def data_is_unused(raw):
    """The curtain's RW page must lie inside the zero-fill .ldxdat range."""
    sections = {s['name']: s for s in layout.inspect(raw)['sections']}
    ldx = sections['.ldxdat']
    start = 0x400000 + ldx['rva']
    return start <= DATA and DATA + DATA_BYTES <= start + ldx['virtual_size']


SNAPSHOT_FIELDS = ('state', 'raise_tick', 'step_tick', 'draw_tick', 'signature', 'unused5', 'fail_code',
                   'was_drawn', 'frames_drawn', 'input_blocks', 'raises', 'drops', 'unused12', 'asset_bytes')
REPORTED = ('state', 'fail_code', 'input_blocks', 'raises', 'drops')


def snapshot(mem):
    """Fixed numeric receipt of the curtain page (no strings, no payloads, no per-frame counters)."""
    values = dict(zip(SNAPSHOT_FIELDS, struct.unpack('<14I', mem.read(DATA + O_STATE, 56))))
    result = {name: values[name] for name in REPORTED}
    result['assets_state'] = struct.unpack('<I', mem.read(DATA + O_LOAD, 4))[0]
    result['reconnect_state'] = struct.unpack('<I', mem.read(J, 4))[0]
    result['delivery_state'] = struct.unpack('<I', mem.read(Q, 4))[0]
    result['banner_seq'], _, result['banner_kind'] = struct.unpack('<III', mem.read(DATA + 0x90, 12))
    result['banner_paints'] = struct.unpack('<I', mem.read(DATA + 0xa8, 4))[0]
    # hotfix 3 (campaign_curtain_confirm): the Resume/Leave card words at DATA+0xb0 (open flag, open tick, opens, resumes, leaves, refused
    # leaves); all zero in builds without that layer
    flag, _opened_tick, opens, resumes, leaves, refused = struct.unpack('<6I', mem.read(DATA + 0xb0, 24))
    result['card_open'], result['card_opens'], result['card_resumes'], result['card_leaves'], result['card_refused'] = (
        flag, opens, resumes, leaves, refused)
    # hotfix 3 (campaign_curtain_destination): chosen background index, 1 final / 2 provisional (0 = layer absent), and the last index selected for painting
    result['art_index'], result['art_state'] = struct.unpack('<2I', mem.read(DATA + 0xc8, 8))
    # art_last: the art index last SELECTED for painting (0 = original or fallback); recorded before the GDI call
    result['art_last'] = struct.unpack('<I', mem.read(DATA + 0xf4, 4))[0]
    return result
