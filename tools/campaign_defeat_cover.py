"""V1.2: from "Yes" after a defeat until the lobby with the save is up, the loading cover hides the menus on both games.

``campaign_game_over_return`` walks the menus by itself; a player saw them flash by and could click into them.
``campaign_defeat_question`` raises this cover when the Host answers Yes (the Guest: when its game acts on that Yes).  It is the
loading curtain's own paint (``campaign_loading_curtain``), with a picture of its own from ``DEFEAT_POOL`` (the question layer
picks it; the Host's choice travels with the answer), a line of text and "Esc: back to the menu".  The curtain's other uses and
their pictures are not touched: its evaluation, its selection of a picture and its text are only taken over while the cover is up.

While it is up, keys and mouse presses do not reach the menus (input gate).  Esc ends the automatic return (the mark a player's
mouse press leaves, ``screens.CLICK``) and lifts the cover, so the player is at the visible menu.

It lifts by itself (``REASONS``):

* the new lobby is on top;
* any message box is built (no save, unreadable save, a refused preparation, a lost session, "older save was loaded", ...), and
  the Guest's password prompt;
* the return layer gave up or was taken over (no launcher answer and the chooser opens, a join that did not work);
* Host: ``HOST_MS`` without a step of the return.  Guest: ``GUEST_MS`` in all (the Host may need long); the join goes on;
  ``JOINED_MS`` after a join without a lobby;
* the end screen did not close ``UNARMED_MS`` after Yes; the curtain's art cannot be loaded.

State ``campaign_alpha5_state.V12_QUESTION`` with ``campaign_defeat_question``.
"""
from tools import campaign_curtain_art_table as art
from tools import campaign_curtain_destination as destination
from tools import campaign_curtain_pools as pools
from tools import campaign_defeat_question as question
from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_game_over_reload_screens as screens
from tools import campaign_game_over_return as ret
from tools import campaign_hotfix_layer as hotfix
from tools import campaign_loading_curtain as curtain
from tools.campaign_session_lifecycle import offset

B = question.B
D, J = curtain.DATA, curtain.J
BMP_SIZE = destination.BMP_SIZE
POOL = art.DEFEAT_POOL
CURTAIN_BASE = destination.CURTAIN_BASE
LOADING = ret.LOADING
TICK, READABLE = curtain.TICK, question.READABLE

HOST_MS, GUEST_MS, JOINED_MS, UNARMED_MS = 60000, 180000, 60000, 30000
REASONS = {1: 'Esc', 2: 'message box', 3: 'end screen did not close', 4: 'a press', 5: 'lobby', 6: 'return given up', 7: 'no step',
           8: 'password prompt', 9: 'join given up', 10: 'joined, no lobby', 11: 'Guest limit', 12: 'no art'}

EVALUATE_CALL = 0x167009b                      # the frame hook's chain (campaign_curtain_locations) calls the curtain's evaluation
DRAW_CALL = 0x1632066                          # the frame hook paints: draw(display, rect)
SELECT_CALL = pools.SITE                       # 0x1641000: the paint's choice of a picture
CONTENT_CALL = 0x1632882                       # draw: call draw_content
GATE_SITE = curtain.INPUT_HOOK
BOX_SITE, BOX_OLD = 0x65ed60, bytes.fromhex('6aff68e27c7e00')   # the message box's constructor: push -1 ; push handler
PUMP_SITE, PUMP_BYTES = question.PUMP_SITE, question.PUMP_BYTES
HOOK_SPANS = ((EVALUATE_CALL, 5), (DRAW_CALL, 5), (SELECT_CALL, 5), (CONTENT_CALL, 5), (GATE_SITE, 6), (BOX_SITE, len(BOX_OLD)),
              (PUMP_SITE, PUMP_BYTES))

TITLE = 'LOADING'
HOST_TEXT = 'Loading your latest save...'
GUEST_TEXT = 'Waiting for the host...'
ESC_TEXT = 'Esc: back to the menu'


def symbols():
    """Routines of the accepted curtain page and layer 13's header check."""
    _, page = curtain.code(CURTAIN_BASE)
    _, layer13 = destination.build(SELECT_CALL)
    return page, layer13['check_header']


def previous(raw):
    """The targets of the sites this layer chains, with the question layer in front and every byte relied on proved."""
    page, check = symbols()
    at = offset(raw, BOX_SITE, len(BOX_OLD))
    if raw[at:at + len(BOX_OLD)] != BOX_OLD:                  # also refuses a second application
        raise ValueError('Exact message box constructor required')
    targets = {site: hotfix.jump_target(raw, site) for site in (EVALUATE_CALL, DRAW_CALL, SELECT_CALL, CONTENT_CALL, GATE_SITE, PUMP_SITE)}
    if targets[EVALUATE_CALL] != page['evaluate'] or targets[CONTENT_CALL] != page['draw_content']:
        raise ValueError('Exact curtain evaluation and content calls required')
    at = offset(raw, check, 5)
    if raw[at:at + 5] != bytes.fromhex('31c066813f'):          # xor eax,eax ; cmp word [edi],...
        raise ValueError('Exact bitmap header check required')
    for label, head in (('ensure', '5356'), ('T', '5589e556'), ('F', '8b442404')):
        at = offset(raw, page[label], len(head) // 2)
        if raw[at:at + len(head) // 2] != bytes.fromhex(head):
            raise ValueError(f'Exact curtain routine required: {label}')
    # the question layer's pump is at the head of the chain: cmp byte [PENDING],0 after pushfd
    expected = b'\x9c\x80\x3d' + (B + question.PENDING).to_bytes(4, 'little') + b'\x00'
    at = offset(raw, targets[PUMP_SITE], len(expected))
    if raw[at:at + len(expected)] != expected:
        raise ValueError('The defeat question layer is required in front')
    return targets, page, check


def verify(raw):
    previous(raw)


def source(targets, page, check):
    w = lambda at: f'{B + at:#x}'
    r = lambda at: f'{ret.B + at:#x}'
    names = ''.join(f'pic_{i}: .asciz "{path}"\n' for i, path in enumerate(POOL))
    rows = ''.join(f' .long offset pic_{i}\n' for i in range(len(POOL)))
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global evaluate,draw,select,content,gate,box,pump

# ---------------------------------------------------------------- is the curtain up? (EAX)
evaluate:
 cmp byte ptr [{w(question.COVER)}],0
 je {targets[EVALUATE_CALL]:#x}
 call {page['ensure']:#x}
 test eax,eax
 jz no_art
 mov eax,1
 ret
no_art:
 mov byte ptr [{w(question.COVER)}],0
 mov byte ptr [{w(question.REASON)}],12
 jmp {targets[EVALUATE_CALL]:#x}

# ---------------------------------------------------------------- draw(display, rect): the curtain's picture pointer is put back
draw:
 cmp byte ptr [{w(question.COVER)}],0
 je {targets[DRAW_CALL]:#x}
 mov eax,[{D + curtain.O_BMP:#x}]
 mov [{w(question.SAVED_BMP)}],eax
 push dword ptr [esp+8]
 push dword ptr [esp+8]
 call {targets[DRAW_CALL]:#x}
 add esp,8
 mov ecx,[{w(question.SAVED_BMP)}]
 mov [{D + curtain.O_BMP:#x}],ecx
 ret

# ---------------------------------------------------------------- the paint's choice of a picture (all registers kept)
select:
 cmp byte ptr [{w(question.COVER)}],0
 je {targets[SELECT_CALL]:#x}
 pushfd
 pushad
 cld
 call picture
 test eax,eax
 jnz use
 mov eax,[{destination.ORIG:#x}]              # the general background
 test eax,eax
 jnz use
 mov eax,[{w(question.SAVED_BMP)}]
use:
 mov [{D + curtain.O_BMP:#x}],eax
 popad
 popfd
 ret

# EAX = the bitmap of picture PICTURE (1..N) in this layer's own buffer, or 0.
picture:
 movzx eax,byte ptr [{w(question.PICTURE)}]
 dec eax
 cmp eax,{len(POOL)}
 jae none
 inc eax
 cmp [{w(question.HELD)}],al
 jne fill
 mov eax,[{w(question.BUFFER)}]
 ret
fill:
 bt dword ptr [{w(question.BAD)}],eax
 jc none
 mov esi,[eax*4+pictures-4]
 push eax
 call load
 pop ecx
 test eax,eax
 jz failed
 mov [{w(question.HELD)}],cl
 mov eax,[{w(question.BUFFER)}]
 ret
failed:
 bts dword ptr [{w(question.BAD)}],ecx
none:
 xor eax,eax
 ret

# ESI = file: EAX = 1 when the buffer holds a good 800x600x24 bitmap (the checks of campaign_curtain_pools).
load:
 push ebx
 push edi
 mov byte ptr [{w(question.HELD)}],0           # a failed read may leave the buffer half written
 push 0
 push 0
 push 3
 push 0
 push 1
 push 0x80000000
 push esi
 call [0x7fc118]                               # CreateFileA
 cmp eax,-1
 je ld_fail
 mov ebx,eax
 push 0
 push ebx
 call [0x7fc18c]                               # GetFileSize
 cmp eax,{BMP_SIZE}
 jne ld_close
 cmp dword ptr [{w(question.BUFFER)}],0
 jne ld_read
 push 4
 push 0x3000
 push {BMP_SIZE}
 push 0
 call [0x7fc090]                               # VirtualAlloc
 test eax,eax
 jz ld_close
 mov [{w(question.BUFFER)}],eax
ld_read:
 mov dword ptr [{D + curtain.O_GOT:#x}],0
 push 0
 push {D + curtain.O_GOT:#x}
 push {BMP_SIZE}
 push dword ptr [{w(question.BUFFER)}]
 push ebx
 call [0x7fc0e4]                               # ReadFile
 mov edi,eax
 push ebx
 call [0x7fc178]                               # CloseHandle
 test edi,edi
 jz ld_fail
 cmp dword ptr [{D + curtain.O_GOT:#x}],{BMP_SIZE}
 jne ld_fail
 mov edi,[{w(question.BUFFER)}]
 call {check:#x}
 jmp ld_done
ld_close:
 push ebx
 call [0x7fc178]
ld_fail:
 xor eax,eax
ld_done:
 pop edi
 pop ebx
 ret

# ---------------------------------------------------------------- the panel's text (ESI and EDI are draw's)
content:
 cmp byte ptr [{w(question.COVER)}],0
 je {targets[CONTENT_CALL]:#x}
 push {curtain.O_FONT_T}
 call {page['F']:#x}
 add esp,4
 push 0x2fb8ff
 push offset title
 push 101
 push 475
 call {page['T']:#x}
 add esp,16
 push {curtain.O_FONT_B}
 call {page['F']:#x}
 add esp,4
 mov eax,offset host_text
 cmp byte ptr [{w(question.ROLE)}],1
 je told
 mov eax,offset guest_text
told:
 push 0xffffff
 push eax
 push 186
 push 480
 call {page['T']:#x}
 add esp,16
 push 0xd0d0d0
 push offset esc_text
 push 533
 push 40
 call {page['T']:#x}
 add esp,16
 ret

# ---------------------------------------------------------------- input gate (EBP = message, EBX = wParam, EDI = lParam)
gate:
 pushfd
 cmp byte ptr [{w(question.COVER)}],0
 jne covered
 cmp byte ptr [{w(question.EAT_CHAR)}],0
 je passed
 cmp ebp,0x102                                 # the character of the Esc that lifted the cover
 jne passed
 cmp ebx,0x1b
 jne passed
 mov byte ptr [{w(question.EAT_CHAR)}],0
 jmp swallow
passed:
 popfd
 jmp {targets[GATE_SITE]:#x}
covered:
 cmp ebp,0x100
 je key
 cmp ebp,0x102
 je swallow
 cmp ebp,0x201
 je swallow
 cmp ebp,0x203
 je swallow
 cmp ebp,0x204
 je swallow
 cmp ebp,0x206
 je swallow
 cmp ebp,0x207
 je swallow
 cmp ebp,0x209
 je swallow
 cmp ebp,0x20a
 je swallow
 jmp passed
key:
 cmp ebx,0x1b
 jne swallow
 test edi,0x40000000                           # auto-repeat
 jnz swallow
 mov byte ptr [{w(question.EAT_CHAR)}],1
 cmp byte ptr [{w(question.ARMED)}],0
 jne armed_esc
 mov byte ptr [{w(question.SKIP)}],1           # before the end screen has closed: no return is armed at all
 jmp esc_lift
armed_esc:
 mov byte ptr [{screens.S + screens.CLICK:#x}],1
esc_lift:
 mov byte ptr [{w(question.COVER)}],0
 mov byte ptr [{w(question.REASON)}],1
 inc dword ptr [{w(question.LIFTS)}]
swallow:
 popfd
 jmp {curtain.INPUT_DEFAULT:#x}

# ---------------------------------------------------------------- a message box is built: it must be seen and answered
box:
 cmp byte ptr [{w(question.COVER)}],0
 je box_on
 mov byte ptr [{w(question.COVER)}],0
 mov byte ptr [{w(question.REASON)}],2
 inc dword ptr [{w(question.LIFTS)}]
box_on:
 push -1
 push {int.from_bytes(BOX_OLD[3:7], 'little'):#x}
 jmp {BOX_SITE + len(BOX_OLD):#x}

# ---------------------------------------------------------------- the lifting, on every pass of the pump
pump:
 pushfd
 cmp byte ptr [{w(question.COVER)}],0
 je pump_on
 cmp byte ptr [{w(question.COVER_BUSY)}],0
 jne pump_on
 mov byte ptr [{w(question.COVER_BUSY)}],1
 pushad
 cld
 call lift_reason
 test eax,eax
 jz kept
 mov byte ptr [{w(question.COVER)}],0
 mov [{w(question.REASON)}],al
 inc dword ptr [{w(question.LIFTS)}]
kept:
 popad
 mov byte ptr [{w(question.COVER_BUSY)}],0
pump_on:
 popfd
 jmp {targets[PUMP_SITE]:#x}

# EAX = 0 keep the cover, else why it goes.
lift_reason:
 call [{TICK:#x}]
 mov ebp,eax
 cmp byte ptr [{w(question.ARMED)}],0
 jne armed
 sub eax,[{w(question.RAISED)}]
 cmp eax,{UNARMED_MS}
 jb keep
 mov eax,3
 ret
armed:
 cmp byte ptr [{screens.S + screens.CLICK:#x}],0
 je lobby
 mov eax,4
 ret
lobby:
 call lobby_up
 jne by_role
 mov eax,5
 ret
by_role:
 cmp byte ptr [{w(question.ROLE)}],1
 jne guest
 cmp byte ptr [{r(ret.HOST)}],0
 jne stepping
 cmp dword ptr [{r(ret.DIALOG)}],0             # the automatic OK of the Host dialog was given: the lobby is coming
 jne stepping
 mov eax,6
 ret
stepping:
 movzx eax,byte ptr [{r(ret.HOST)}]
 movzx ecx,byte ptr [{screens.S + screens.STAGE:#x}]
 shl ecx,8
 or eax,ecx
 mov ecx,[{LOADING:#x}]
 shl ecx,16
 xor eax,ecx
 mov ecx,[{ret.LOBBY_HEADERS:#x}]
 shl ecx,24
 xor eax,ecx
 xor eax,[{r(ret.DIALOG)}]
 cmp eax,[{w(question.SIGNATURE)}]
 je same
 mov [{w(question.SIGNATURE)}],eax
 mov [{w(question.PROGRESS)}],ebp
 jmp keep
same:
 mov eax,ebp
 sub eax,[{w(question.PROGRESS)}]
 cmp eax,{HOST_MS}
 jb keep
 mov eax,7
 ret
guest:
 cmp byte ptr [{r(ret.PROMPTED)}],0
 je unprompted
 mov eax,8
 ret
unprompted:
 cmp byte ptr [{r(ret.GUEST)}],0
 jne limit
 mov eax,[{r(ret.AUTO_JOINS)}]
 cmp eax,[{w(question.JOINS)}]
 jne joined
 mov eax,9
 ret
joined:
 cmp dword ptr [{w(question.JOINED_AT)}],0
 jne waited
 mov [{w(question.JOINED_AT)}],ebp
waited:
 mov eax,ebp
 sub eax,[{w(question.JOINED_AT)}]
 cmp eax,{JOINED_MS}
 jb keep
 mov eax,10
 ret
limit:
 mov eax,ebp
 sub eax,[{w(question.RAISED)}]
 cmp eax,{GUEST_MS}
 jb keep
 mov eax,11
 ret
keep:
 xor eax,eax
 ret

# ZF set when the lobby of the new session is the window on top.
lobby_up:
 mov al,[{screens.S + screens.OPENED:#x}]
 cmp al,[{r(ret.OPENED)}]
 je not_up
 mov eax,[{ret.LOBBY_HEADERS:#x}]
 cmp eax,[{r(ret.HEADERS)}]
 je not_up
 cmp dword ptr [{ret.LOBBY_STATUS:#x}],2
 jne not_lobby
 mov esi,[{ret.LOBBY_PTR:#x}]
 mov eax,esi
 mov edx,0x1cb
 call {READABLE:#x}
 test eax,eax
 jz not_up
 cmp dword ptr [esi],0x802e78
 jne not_lobby
 cmp byte ptr [esi+0xf8],1
 jne not_lobby
 mov al,[esi+0xf7]
 and al,0x30
 cmp al,0x30
 jne not_lobby
 mov eax,[esi+0xb7]
 mov edx,0x177
 call {READABLE:#x}
 test eax,eax
 jz not_up
 mov eax,[esi+0xb7]
 cmp [eax+0x173],esi
not_lobby:
 ret
not_up:
 test esp,esp
 ret

.balign 4
pictures:
{rows}{names}title: .asciz "{TITLE}"
host_text: .asciz "{HOST_TEXT}"
guest_text: .asciz "{GUEST_TEXT}"
esc_text: .asciz "{ESC_TEXT}"
'''


def build(address, targets, page, check):
    machine, labels = emitter.assemble(source(targets, page, check), address, 'evaluate')
    if len(machine) > hotfix.PAGE:
        raise ValueError('Bounded defeat cover page exceeded')
    return machine + bytes(hotfix.PAGE - len(machine)), labels


def plan(raw):
    targets, page, check = previous(raw)
    machine, labels = build(hotfix.next_page_address(raw), targets, page, check)

    def call(site, label):
        return site, b'\xe8' + hotfix.rel32(site, labels[label])

    def jump(site, label, size):
        return site, b'\xe9' + hotfix.rel32(site, labels[label]) + b'\x90' * (size - 5)

    return machine, [call(EVALUATE_CALL, 'evaluate'), call(DRAW_CALL, 'draw'), call(SELECT_CALL, 'select'),
                     call(CONTENT_CALL, 'content'), jump(GATE_SITE, 'gate', 6), jump(BOX_SITE, 'box', len(BOX_OLD)),
                     jump(PUMP_SITE, 'pump', PUMP_BYTES)]


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)
