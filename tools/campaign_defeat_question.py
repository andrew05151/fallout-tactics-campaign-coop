"""V1.2: after a co-op defeat the Host is asked whether to load the latest save, and the Guest follows that answer.

Until now both players' CLOSE started ``campaign_game_over_return``'s automatic return.  Now CLOSE on a death or failure screen
(kinds 1 and 2) first asks, while the end screen is still up and the session therefore still stands.

* **Host** (``0x63a9e0``, the end screen's CLOSE handler).  The game's own Yes/No box over the end screen.  The answer is sent to
  the Guest in a chat packet (the map ping's pattern: outside the order queue, consumed by the receiver), and the end screen then
  closes from the main pump when the Guest has acknowledged it, or after ``ACK_MS``.  Yes: the automatic return as before, under
  the cover of ``campaign_defeat_cover``.  No: the Main Menu, and nothing opens by itself.  A box closed in any other way leaves
  the end screen up, so CLOSE asks again.
* **Guest**.  With the answer already there, CLOSE acts on it.  Without it CLOSE opens a box with CANCEL (the way out, to the
  Main Menu); the main pump closes that box when the answer arrives or the session is lost.  "No" and a lost session say so
  before the Main Menu.
* **No return** is made by clearing the end screen's kind before ``campaign_game_over_return`` and
  ``campaign_game_over_reload_screens`` look at it (``0x637a40``, chained in front of both).

Victory, a partner who left, Solo Play and ordinary multiplayer are unchanged.

State ``campaign_alpha5_state.V12_QUESTION`` (not saved), offsets below; ``campaign_defeat_cover`` shares it.
"""
from tools import campaign_alpha5_state as alpha5
from tools import campaign_coop_end_screen as go
from tools import campaign_coop_flow as flow
from tools import campaign_curtain_art_table as art
from tools import campaign_end_screen_loss_quiet as quiet
from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_game_over_return as ret
from tools import campaign_hotfix_layer as hotfix
from tools import campaign_loading_curtain as curtain
from tools.campaign_session_lifecycle import offset

B, STATE_BYTES = alpha5.V12_QUESTION, 0x80
# bytes
PENDING, WAITING, ANSWER, LOST, SKIP, COVER, ARMED, ROLE = range(8)
ACK, ACK_DUE, PICTURE, LAST, PICTURE_RX, ASKING, BUSY, COVER_BUSY = range(8, 16)
# words
WINDOW, DEADLINE, CLIENT, SERIAL = 0x10, 0x14, 0x18, 0x1c
RAISED, PROGRESS, SIGNATURE, JOINS, JOINED_AT, BUFFER, SAVED_BMP = 0x20, 0x24, 0x28, 0x2c, 0x30, 0x34, 0x38
HELD, BAD, EAT_CHAR, REASON = 0x3c, 0x3d, 0x3e, 0x3f          # bytes of the cover layer
# counters for the checks
QUESTIONS, YES, NO, WAITS, CANCELS, LOSSES, RECEIVED, ACKED = range(0x40, 0x60, 4)
LIFTS = 0x60

MAGIC = 0x31464544                          # 'DEF1'
ANSWER_PACKET, ACK_PACKET = 1, 2
SAY_YES, SAY_NO = 1, 2
ACK_MS = 3000
PICTURES = len(art.DEFEAT_POOL)

COOP, TICK, READABLE, LOCALE = 0x948000, 0x7fc14c, 0x15a286e, 0x82ea44
RECORD, KIND = quiet.RECORD, go.GAMEOVER + 4
WINDOW_VTABLE, CLIENT_VTABLE, BOX_VTABLE = quiet.WINDOW_VTABLE, 0x824ec0, 0x827ce8
CLIENT_OF_WINDOW = 0xfe                     # the end screen's constructor stores its Client there
MESSAGE_BOX, NEW_STRING, END_DIALOG, SEND = 0x65f900, 0x6c8bf0, 0x6c61f0, 0x6347f0
LOST_BOX, LOST_STRING_VTABLE = 0x660540, 0x7fd5a0      # the connection-lost handler's own message and its key's wrapper
LOST_KEY = 0x8a96dc                         # "net_lostSession"
FORCE_PAINT = curtain.DATA + 0x7c

BUTTON_SITE, BUTTON_OLD, BUTTON_NEXT = 0x63a9e0, bytes.fromhex('8b016a00ff5034'), 0x63a9e7
ENDED_SITE, ENDED_BYTES = ret.CLOSE_SITE, ret.CLOSE_BYTES
PUMP_SITE, PUMP_BYTES = ret.PUMP_SITE, ret.PUMP_BYTES
RECEIVE_SITE = 0x632ed0
LOSS_SITE = quiet.GATE_SITE
JOIN_SITE = ret.JOINED_SITE
HOOK_SPANS = ((BUTTON_SITE, len(BUTTON_OLD)), (ENDED_SITE, ENDED_BYTES), (PUMP_SITE, PUMP_BYTES),
              (RECEIVE_SITE, 5), (LOSS_SITE, 5), (JOIN_SITE, 5))
CONTEXT = {
    BUTTON_NEXT: bytes.fromhex('c20400'),                                  # the handler's own return
    0x63a770: bytes.fromhex('bee0a96300'),                                 # the end screen gives CLOSE this handler
    0x639c39: bytes.fromhex('8995fe000000'),                               # ... and stores its Client at +0xfe
    0x637a0d: bytes.fromhex('56'),                                         # ... which the client loop passed (ESI)
    0x65eddf: bytes.fromhex('c706') + BOX_VTABLE.to_bytes(4, 'little'),    # the message box's vtable
    0x6320de: bytes.fromhex('8d542408c64424180152' '51' 'e8'),             # the loss message: push &key ; push window ; call
    LOST_KEY: b'net_lostSession\0',
}
ASK_TEXT = 'Load your most recent save? The other player will join you.'
WAIT_TEXT = "Waiting for the other player's decision..."
NO_TEXT = 'The other player chose not to load a save.'


def previous(raw):
    """The next hook at each chained site, with the return layer behind and every stock byte relied on proved."""
    for site, old in ((BUTTON_SITE, BUTTON_OLD), *CONTEXT.items()):        # BUTTON_OLD: a second application fails here
        at = offset(raw, site, len(old))
        if raw[at:at + len(old)] != old:
            raise ValueError(f'Exact native bytes required at {site:#x}')
    targets = {site: hotfix.jump_target(raw, site) for site in (ENDED_SITE, PUMP_SITE, RECEIVE_SITE, LOSS_SITE, JOIN_SITE)}
    for site, size in ((ENDED_SITE, ENDED_BYTES), (PUMP_SITE, PUMP_BYTES), (RECEIVE_SITE, 5), (LOSS_SITE, 5), (JOIN_SITE, 5)):
        at = offset(raw, site, size)
        if raw[at] != 0xe9 or raw[at + 5:at + size] != b'\x90' * (size - 5):
            raise ValueError(f'Exact chained jump required at {site:#x}')
    # The return layer's arm must still be reached at 0x637a40: its choosing of the Host's steps is what "No" disarms.
    at = offset(raw, ret.DECIDE_SITE, 5)
    decide = hotfix.jump_target(raw, ret.DECIDE_SITE)
    expected = b'\x80\x3d' + (ret.B + ret.GUEST).to_bytes(4, 'little') + b'\x02'
    at = offset(raw, decide, len(expected))
    if raw[at:at + len(expected)] != expected:
        raise ValueError('The game over return layer is required')
    return targets


def verify(raw):
    previous(raw)
    alpha5.verify_free(raw, B, STATE_BYTES)


def source(targets):
    w = lambda at: f'{B + at:#x}'
    release = flow.code()[1]['release_string']
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global button,ended,pump,receive,lost,joined

# ---------------------------------------------------------------- CLOSE on an end screen (ECX = the window; ret 4)
button:
 cmp dword ptr [{COOP:#x}],1
 jne stock
 cmp dword ptr [{RECORD:#x}],ecx
 jne stock
 mov eax,[{KIND:#x}]
 dec eax
 cmp eax,1
 ja stock                                    # a death (1) or a failure (2) only
 cmp dword ptr [ecx],{WINDOW_VTABLE:#x}
 jne stock
 pushad
 mov esi,ecx
 mov ebx,[esi+{CLIENT_OF_WINDOW:#x}]
 call client_ok
 jne unknown
 mov [{w(CLIENT)}],ebx
 cmp byte ptr [{w(PENDING)}],0
 jne unknown_done                            # an answer is on its way: the pump closes the screen
 cmp byte ptr [{w(ASKING)}],0
 jne unknown_done
 mov byte ptr [{w(ASKING)}],1
 cmp dword ptr [ebx+0x248],0
 je guest

 mov edi,offset ask_text
 mov edx,3                                   # Yes | No
 call box
 cmp dword ptr [{RECORD:#x}],esi
 jne done
 mov ebx,{SAY_NO}
 cmp eax,{SAY_NO}
 je host_no
 cmp eax,{SAY_YES}
 jne done                                    # closed in another way: the screen stays and CLOSE asks again
 mov ebx,{SAY_YES}
 inc dword ptr [{w(YES)}]
 call pick
 mov byte ptr [{w(ROLE)}],1
 call raise
 jmp answer
host_no:
 inc dword ptr [{w(NO)}]
 mov byte ptr [{w(SKIP)}],1
 mov byte ptr [{w(PICTURE)}],0
answer:
 mov byte ptr [{w(ACK)}],0
 mov eax,{ANSWER_PACKET}
 call send
 mov [{w(WINDOW)}],esi
 call [{TICK:#x}]
 add eax,{ACK_MS}
 mov [{w(DEADLINE)}],eax
 mov byte ptr [{w(PENDING)}],1
 jmp done

guest:
 call have_answer
 jnz act
 inc dword ptr [{w(WAITS)}]
 mov byte ptr [{w(WAITING)}],1
 mov edi,offset wait_text
 mov edx,0x10                                # CANCEL
 call box
 mov byte ptr [{w(WAITING)}],0
 call have_answer
 jnz act
 inc dword ptr [{w(CANCELS)}]                # the player's way out: the Main Menu, nothing opens by itself
 mov byte ptr [{w(SKIP)}],1
 call close_end
 jmp done
act:
 cmp byte ptr [{w(ANSWER)}],{SAY_YES}
 jne refused
 call take_picture
 mov byte ptr [{w(ROLE)}],2
 call raise
 call close_end
 jmp done
refused:
 mov byte ptr [{w(SKIP)}],1
 cmp byte ptr [{w(ANSWER)}],{SAY_NO}
 jne gone
 mov edi,offset no_text
 mov edx,4                                   # OK
 call box
 call close_end
 jmp done
gone:
 inc dword ptr [{w(LOSSES)}]
 call lost_message
 call close_end
done:
 mov byte ptr [{w(ASKING)}],0
unknown_done:
 popad
 ret 4
unknown:
 popad
stock:
 mov eax,[ecx]
 push 0
 call dword ptr [eax+0x34]
 ret 4

# ZF clear when the answer or the loss of the session is known.
have_answer:
 cmp byte ptr [{w(ANSWER)}],0
 jne have_done
 cmp byte ptr [{w(LOST)}],0
have_done:
 ret

# End the end screen ESI as its CLOSE does, if it is still the one shown.
close_end:
 cmp dword ptr [{RECORD:#x}],esi
 jne close_done
 mov ecx,esi
 mov eax,[esi]
 push 0
 call dword ptr [eax+0x34]
close_done:
 ret

# EBX = an object: ZF set when it is a readable Client.
client_ok:
 mov eax,ebx
 mov edx,0x260
 call {READABLE:#x}
 test eax,eax
 jz client_no
 cmp dword ptr [ebx],{CLIENT_VTABLE:#x}
 ret
client_no:
 test esp,esp
 ret

# The game's own message box over the window ESI: EDI = text, EDX = buttons -> EAX = the button pressed.
box:
 sub esp,16
 mov dword ptr [esp],0
 mov dword ptr [esp+4],0
 mov [esp+12],edx
 push dword ptr [{LOCALE:#x}]
 push edi
 lea ecx,[esp+16]
 call {NEW_STRING:#x}
 mov eax,esp
 push eax
 push dword ptr [esp+16]
 lea eax,[esp+16]
 push eax
 push esi
 call {MESSAGE_BOX:#x}
 add esp,16
 push eax
 lea ecx,[esp+12]
 call {release:#x}
 pop eax
 add esp,16
 ret

# "Connection to server was lost", as the game's own handler shows it (EBX = the Client).
lost_message:
 sub esp,8
 mov dword ptr [esp],{LOST_STRING_VTABLE:#x}
 mov dword ptr [esp+4],0
 push dword ptr [{LOCALE:#x}]
 push {LOST_KEY:#x}
 lea ecx,[esp+12]
 call {NEW_STRING:#x}
 mov eax,esp
 lea ecx,[ebx+9]
 push eax
 push ecx
 call {LOST_BOX:#x}
 add esp,8
 lea ecx,[esp+4]
 call {release:#x}
 add esp,8
 ret

# PICTURE = a defeat picture 1..N, not the one of the last recovery.  Not the World's random numbers.
pick:
 call [{TICK:#x}]
 shr eax,4
 xor edx,edx
 mov ecx,{PICTURES}
 div ecx
 lea eax,[edx+1]
 cmp al,[{w(LAST)}]
 jne picked
 inc eax
 cmp eax,{PICTURES}
 jbe picked
 mov eax,1
picked:
 mov [{w(PICTURE)}],al
 mov [{w(LAST)}],al
 ret
# The Guest takes the Host's picture; without a good number it picks its own.
take_picture:
 movzx eax,byte ptr [{w(PICTURE_RX)}]
 dec eax
 cmp eax,{PICTURES}
 jae pick
 inc eax
 jmp picked

# Raise the cover (campaign_defeat_cover draws it and lifts it).
raise:
 mov byte ptr [{w(ARMED)}],0
 mov byte ptr [{w(REASON)}],0
 mov dword ptr [{w(JOINED_AT)}],0
 call [{TICK:#x}]
 mov [{w(RAISED)}],eax
 mov [{w(PROGRESS)}],eax
 mov dword ptr [{FORCE_PAINT:#x}],1
 mov byte ptr [{w(COVER)}],1
 ret

# Send one packet (EAX = type, EBX = the answer).  The serializer copies it (pointer, then the length in UTF-16 units).
send:
 push ebx
 push eax
 mov ebx,[{w(CLIENT)}]
 call client_ok
 jne send_none
 mov ecx,ebx
 sub esp,48
 mov eax,esp
 add eax,8
 mov [esp],eax
 mov dword ptr [esp+4],16
 mov dword ptr [esp+8],{MAGIC:#x}
 inc dword ptr [{w(SERIAL)}]
 mov eax,[{w(SERIAL)}]
 mov [esp+12],eax
 xor eax,eax
 cmp dword ptr [ecx+0x248],0
 setne al
 mov [esp+16],eax
 mov eax,[esp+48]                            # the type
 mov [esp+20],eax
 mov eax,[esp+52]                            # the answer
 mov [esp+24],eax
 movzx eax,byte ptr [{w(PICTURE)}]
 mov [esp+28],eax
 mov dword ptr [esp+32],0
 mov dword ptr [esp+36],0
 mov eax,esp
 push 0
 push 0
 push eax
 call {SEND:#x}
 add esp,48
send_none:
 pop eax
 pop ebx
 ret

# ---------------------------------------------------------------- 0x637a40: an end screen has closed, in front of the return
ended:
 pushfd
 pushad
 cmp dword ptr [{COOP:#x}],1
 jne ended_reset
 cmp dword ptr [{RECORD:#x}],0
 je ended_reset
 mov eax,[{KIND:#x}]
 dec eax
 cmp eax,1
 ja ended_reset
 cmp byte ptr [{w(SKIP)}],0
 je ended_cover
 mov dword ptr [{KIND:#x}],0                  # neither layer behind arms a return
 mov byte ptr [{w(COVER)}],0
 jmp ended_reset
ended_cover:
 cmp byte ptr [{w(COVER)}],0
 je ended_reset
 mov eax,[{ret.B + ret.AUTO_JOINS:#x}]
 mov [{w(JOINS)}],eax
 call [{TICK:#x}]
 mov [{w(PROGRESS)}],eax
 mov byte ptr [{w(ARMED)}],1
ended_reset:
 call forget
 popad
 popfd
 jmp {targets[ENDED_SITE]:#x}

forget:
 mov byte ptr [{w(PENDING)}],0
 mov byte ptr [{w(SKIP)}],0
session:
 mov byte ptr [{w(ANSWER)}],0
 mov byte ptr [{w(LOST)}],0
 mov byte ptr [{w(ACK_DUE)}],0
 mov byte ptr [{w(PICTURE_RX)}],0
 ret

# ---------------------------------------------------------------- a session was joined: nothing of an earlier one is left
joined:
 pushfd
 pushad
 call session
 popad
 popfd
 jmp {targets[JOIN_SITE]:#x}

# ---------------------------------------------------------------- the session is lost (in front of the quiet handler)
lost:
 pushfd
 cmp dword ptr [{COOP:#x}],1
 jne lost_on
 mov byte ptr [{w(LOST)}],1
lost_on:
 popfd
 jmp {targets[LOSS_SITE]:#x}

# ---------------------------------------------------------------- chat receive head (ECX = Client, the packet; ret 8)
receive:
 pushfd
 pushad
 cld
 mov esi,[esp+40]
 mov eax,esi
 mov edx,48
 call {READABLE:#x}
 test eax,eax
 jz prior
 cmp dword ptr [esi],0x12e
 jne prior
 cmp dword ptr [esi+8],0x100000
 jne prior
 cmp dword ptr [esi+12],0
 jne prior
 cmp dword ptr [esi+16],{MAGIC:#x}
 jne prior
 cmp dword ptr [{COOP:#x}],1                  # ours: always consumed
 jne consumed
 mov ebx,[esp+24]
 call client_ok
 jne consumed
 xor eax,eax
 cmp dword ptr [ebx+0x248],0
 setne al
 cmp eax,[esi+24]
 je consumed                                  # our own echo
 cmp dword ptr [esi+28],{ACK_PACKET}
 je got_ack
 cmp dword ptr [esi+28],{ANSWER_PACKET}
 jne consumed
 test eax,eax
 jnz consumed                                 # only the Host answers
 mov eax,[esi+32]
 dec eax
 cmp eax,1
 ja consumed
 inc eax
 mov [{w(ANSWER)}],al
 mov eax,[esi+36]
 mov [{w(PICTURE_RX)}],al
 mov [{w(CLIENT)}],ebx
 mov byte ptr [{w(ACK_DUE)}],1
 inc dword ptr [{w(RECEIVED)}]
 jmp consumed
got_ack:
 test eax,eax
 jz consumed
 mov byte ptr [{w(ACK)}],1
 inc dword ptr [{w(ACKED)}]
consumed:
 popad
 popfd
 ret 8
prior:
 popad
 popfd
 jmp {targets[RECEIVE_SITE]:#x}

# ---------------------------------------------------------------- the main pump (also run by every modal box)
pump:
 pushfd
 cmp byte ptr [{w(PENDING)}],0
 jne work
 cmp byte ptr [{w(ACK_DUE)}],0
 jne work
 cmp byte ptr [{w(WAITING)}],0
 jne work
pump_on:
 popfd
 jmp {targets[PUMP_SITE]:#x}
work:
 cmp byte ptr [{w(BUSY)}],0
 jne pump_on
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
 call pending_work
 call waiting_work
 pop ebp
 fxrstor [esp]
 mov esp,ebp
 popad
 mov byte ptr [{w(BUSY)}],0
 jmp pump_on

# The Guest acknowledges first (its session is still up); the Host closes its end screen on the acknowledgement or in time.
pending_work:
 cmp byte ptr [{w(ACK_DUE)}],0
 je pending_host
 mov byte ptr [{w(ACK_DUE)}],0
 mov eax,{ACK_PACKET}
 mov ebx,{SAY_YES}
 call send
pending_host:
 cmp byte ptr [{w(PENDING)}],0
 je work_done
 mov esi,[{w(WINDOW)}]
 cmp dword ptr [{RECORD:#x}],esi
 jne pending_gone
 cmp byte ptr [{w(ACK)}],0
 jne pending_close
 call [{TICK:#x}]
 sub eax,[{w(DEADLINE)}]
 js work_done
pending_close:
 call on_top
 jne work_done
 mov byte ptr [{w(PENDING)}],0
 jmp close_end
pending_gone:
 mov byte ptr [{w(PENDING)}],0
work_done:
 ret

# The answer (or the loss) is there while the Guest's box waits: close the box; CLOSE's handler goes on.
waiting_work:
 cmp byte ptr [{w(WAITING)}],1
 jne work_done
 call have_answer
 jz work_done
 cmp byte ptr [{w(ACK_DUE)}],0
 jne work_done
 mov esi,[{RECORD:#x}]
 test esi,esi
 jz work_done
 mov eax,esi
 mov edx,0xfa
 call {READABLE:#x}
 test eax,eax
 jz work_done
 mov eax,[esi+0xb7]
 mov edx,0x177
 call {READABLE:#x}
 test eax,eax
 jz work_done
 mov eax,[esi+0xb7]
 mov esi,[eax+0x173]                          # the window on top
 mov eax,esi
 mov edx,0x100
 call {READABLE:#x}
 test eax,eax
 jz work_done
 cmp dword ptr [esi],{BOX_VTABLE:#x}
 jne work_done
 mov byte ptr [{w(WAITING)}],2                # once
 push 0
 mov ecx,esi
 call {END_DIALOG:#x}
 ret

# ESI = a window: ZF set when it is shown, enabled and on top.
on_top:
 mov eax,esi
 mov edx,0xfa
 call {READABLE:#x}
 test eax,eax
 jz on_top_no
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
 test esp,esp
 ret

ask_text: .asciz "{ASK_TEXT}"
wait_text: .asciz "{WAIT_TEXT}"
no_text: .asciz "{NO_TEXT}"
'''


def build(address, targets):
    machine, labels = emitter.assemble(source(targets), address, 'button')
    if len(machine) > hotfix.PAGE:
        raise ValueError('Bounded defeat question page exceeded')
    return machine + bytes(hotfix.PAGE - len(machine)), labels


def plan(raw):
    verify(raw)
    targets = previous(raw)
    machine, labels = build(hotfix.next_page_address(raw), targets)

    def jump(site, label, size):
        return site, b'\xe9' + hotfix.rel32(site, labels[label]) + b'\x90' * (size - 5)

    return machine, [jump(BUTTON_SITE, 'button', len(BUTTON_OLD)), jump(ENDED_SITE, 'ended', ENDED_BYTES),
                     jump(PUMP_SITE, 'pump', PUMP_BYTES), jump(RECEIVE_SITE, 'receive', 5), jump(LOSS_SITE, 'lost', 5),
                     jump(JOIN_SITE, 'joined', 5)]


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)
