"""Release V1: the map ping.  Alt + left click on the map view marks a place; the other player sees the marker for four seconds.

Design and native proof of the Release V1 Stage 0 (``poc/release-v1/reports/ui.md``).  The ping changes no simulation state: no order, no
random number, no entity, no selection.  It travels outside the order queue as one reliable 16 unit chat packet that the receive head below
consumes, and it is drawn over the world by each game for itself.

* **Click** (``0x49d981``, the mouse-up's ``call 0x49c730``).  In co-op, a left button release on the mission view with an Alt key down and no
  selection box (the stock rule of ``0x65a470``, in either direction) is a ping and never anything else: the
  stock click handler is not run, also when throttled (one ping every ``THROTTLE_MS``) or when nothing was hit.  Every other click goes to
  the stock handler unchanged.  A targeting cursor (skill, forced attack) stays as it was: the ping swallows the click.
* **Double click** (``0x49d9b7``).  With Alt down the stock double-click selection is skipped too.
* **Receive** (the chat receive chain at ``0x632ed0``).  Our packet is always consumed.  It is shown only when it comes from the partner
  (not the own echo), on the live Client, in a co-op World whose mission view is up, with no curtain or movie, sent within ``TICK_GAP`` World
  ticks of the local one and with finite coordinates.  Otherwise it is dropped: nothing is queued.
* **Draw** (``0x65aef3``, after the world and the selection box).  A thin diamond at the place in the pinging player's team colour, clamped to
  the view's edge when the place is outside.  Its centre is a small white dot (5 x 3 pixels) on every colour, so that a dark team colour is
  still found (owner decision).  It disappears after ``LIFE_MS``, or when the World changes.
* **Colour.**  The one the player picked in the lobby and his soldiers wear: the number at +0x35 (low four bits) of his World player record
  (``World+0x733``, ``RECORD`` bytes each; player 1 is the Host, 38 the Guest) in the stock table ``0x8bd1a0``, as the stock soldier colouring
  reads it (``0x4f56e3``).  Looked up at each drawing, so both games show a ping in the same colour.  Without the record (a World with no
  player 38) the own marker is yellow and the partner's cyan.

**State** ``alpha5.V1_PING`` (not saved): two slots (own at +0, partner at +20: time or 0, x, y, z, World), +40 the send serial, +44 the last
send time, +48 the partner's pings shown, +52 packets not shown, +56 why the last one was not (``REASONS``), +60 its tick difference.
"""
from tools import campaign_alpha5_state as alpha5
from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_hotfix_layer as hotfix
from tools.campaign_session_lifecycle import offset

S, STATE_BYTES = alpha5.V1_PING, 64
OWN, PARTNER, SLOT, SERIAL, SENT_AT, SHOWN, DROPPED, WHY, GAP = 0, 20, 20, 40, 44, 48, 52, 56, 60
REASONS = {1: 'no co-op', 2: 'not the live Client', 3: 'own echo', 4: 'no mission view', 5: 'no co-op World', 6: 'curtain or movie', 7: 'tick difference',
           8: 'coordinates'}
COOP, WORLD, GAME, TICK = 0x948000, 0x8bc564, 0x8bc384, 0x7fc14c
MULTIPLAYER, TICK_COUNT = 0x7c9, 0x2eb
CLIENT_VTABLE, VIEW_VTABLE = 0x824ec0, 0x804570
ALT_LEFT, ALT_RIGHT = 0x8bdfa4, 0x8bdfa5
MODE = 0x156  # GameMain: 0 or 14 in play; the game menu is 2 (measured natively)
CURTAIN, MOVIE_HOLDS = 0x1540040, (0x1553100, 0x155312c, 0x1553134)
PICK, NO_HIT, PROJECT, REPAINT, SEND, READABLE = 0x49bd80, 0x8bc3f8, 0x6e14f0, 0x6c7260, 0x6347f0, 0x15a286e
MAGIC = 0x31474e50                                      # 'PNG1'
LIFE_MS, THROTTLE_MS, TICK_GAP = 4000, 500, 300
OWN_COLOUR, PARTNER_COLOUR, SHADOW = 0xffffff00, 0xff00ffff, 0xff000000      # yellow, cyan, black (ARGB); the first two without a record
CENTRE, DOT_X, DOT_Y = 0xffffffff, 2, 1                                     # white centre dot: half width and half height
PLAYERS, RECORD, COLOUR_AT, COLOURS = 0x733, 349, 0x35, 0x8bd1a0             # player records; colour table: 16 x 20 bytes, floats r, g, b first
HOST, GUEST = 1, 38                                                          # player numbers
RADIUS, EDGE_X, EDGE_Y = 12, 16, 12
EDGE_BOTTOM = 36  # a marker pushed to the bottom edge stays above the Level/Objective buttons, which cover the view
EDGE_TOP = 32     # and one pushed to the top edge stays below the status plates (Blinded, Concussed, ...)

CLICK, CLICK_OLD = 0x49d981, bytes.fromhex('e8aaedffff')            # call 0x49c730
CLICK_HANDLER = 0x49c730
DOUBLE, DOUBLE_OLD = 0x49d9b7, bytes.fromhex('0f8581020000')        # jne 0x49dc3e
DOUBLE_SKIP, DOUBLE_NEXT = 0x49dc3e, 0x49d9bd
DRAW, DRAW_OLD = 0x65aef3, bytes.fromhex('a164c58b00')              # mov eax,[World]
DRAW_NEXT = 0x65aef8
RECEIVE = 0x632ed0                                                  # chained jump (thiscall ECX = Client, packet, x; ret 8)
# stock instructions the thunks rely on
CONTEXT_BYTES = {
    0x49d972: bytes.fromhex('8a86d401000084c0750a6a005553' '57'),     # the double-click flag, then the click call's arguments
    0x65a489: bytes.fromhex('8b86c60100008b96be0100002bc283f80f'),  # stock selection box rule (x)
    0x65aef8: bytes.fromhex('8b4830'),                              # mov ecx,[eax+0x30] after the draw hook
    0x4f56e3: bytes.fromhex('8b4635'),                              # soldier colouring: mov eax,[player record+0x35]
    0x4f56ec: bytes.fromhex('83e00f'),                              # and eax,15
    0x4f56fa: bytes.fromhex('8d0c80'),                              # lea ecx,[eax+eax*4] (20 byte entries)
    0x4f5702: bytes.fromhex('8b148da0d18b00'),                      # mov edx,[ecx*4+0x8bd1a0]
}
HOOK_SPANS = ((CLICK, len(CLICK_OLD)), (DOUBLE, len(DOUBLE_OLD)), (DRAW, len(DRAW_OLD)), (RECEIVE, 5))


def previous(raw):
    return hotfix.jump_target(raw, RECEIVE)


def verify(raw):
    alpha5.verify_free(raw, S, STATE_BYTES)
    for address, expected in ((CLICK, CLICK_OLD), (DOUBLE, DOUBLE_OLD), (DRAW, DRAW_OLD)):
        at = offset(raw, address, len(expected))
        if raw[at:at + len(expected)] != expected:
            raise ValueError(f'Exact stock map view bytes required at {address:#x}')
    for address, expected in CONTEXT_BYTES.items():
        at = offset(raw, address, len(expected))
        if raw[at:at + len(expected)] != expected:
            raise ValueError(f'Exact stock map view context required at {address:#x}')
    if raw[offset(raw, RECEIVE, 1)] != 0xe9 or previous(raw) < 0x1500000:
        raise ValueError('Exact chained chat receive head required')


def source(raw):
    movies = ''.join(f' cmp dword ptr [{at:#x}],0\n jne {{to}}\n' for at in (CURTAIN, *MOVIE_HOLDS))
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global click,double,draw,receive
.equ S,{S:#x}
.equ M,{COOP:#x}
.equ WORLD,{WORLD:#x}
.equ GAME,{GAME:#x}
.equ TICK,{TICK:#x}

# ---------------- click (in place of call 0x49c730; ECX = view; pos*, button, flags, 0; ret 16) ----------------
click:
 cmp dword ptr [M],1
 jne click_stock
 cmp byte ptr [esp+8],1
 jne click_stock
 mov al,byte ptr [{ALT_LEFT:#x}]
 or al,byte ptr [{ALT_RIGHT:#x}]
 jz click_stock
 cmp dword ptr [ecx],{VIEW_VTABLE:#x}
 jne click_stock
 mov eax,[WORLD]
 test eax,eax
 jz click_stock
 cmp byte ptr [eax+{MULTIPLAYER:#x}],0
 je click_stock
 # not while the game menu or another panel owns the screen (GameMain mode 0 or 14 is plain play)
 mov eax,[{GAME:#x}]
 test eax,eax
 jz click_stock
 mov eax,[eax+{MODE:#x}]
 test eax,eax
 jz click_mode
 cmp eax,14
 jne click_stock
click_mode:
 # a selection box (either direction) is left to the stock handlers
 mov eax,[ecx+0x1c6]
 sub eax,[ecx+0x1be]
 cdq
 xor eax,edx
 sub eax,edx
 cmp eax,15
 jg click_stock
 mov eax,[ecx+0x1ca]
 sub eax,[ecx+0x1c2]
 cdq
 xor eax,edx
 sub eax,edx
 cmp eax,15
 jg click_stock
 pushad
 cld
 mov edi,ecx
 call dword ptr [TICK]
 mov ebx,eax
 sub eax,[S+{SENT_AT}]
 cmp eax,{THROTTLE_MS}
 jb click_done
 mov eax,[esp+36]
 sub esp,12
 mov esi,esp
 push eax
 push esi
 mov ecx,edi
 call {PICK:#x}
 mov eax,[esi]
 cmp eax,[{NO_HIT:#x}]
 jne hit
 mov eax,[esi+4]
 cmp eax,[{NO_HIT + 4:#x}]
 jne hit
 add esp,12
 jmp click_done
hit:
 mov eax,[esi]
 mov [S+{OWN}+4],eax
 mov eax,[esi+4]
 mov [S+{OWN}+8],eax
 mov eax,[esi+8]
 mov [S+{OWN}+12],eax
 add esp,12
 mov eax,[WORLD]
 mov [S+{OWN}+16],eax
 mov [S+{SENT_AT}],ebx
 mov eax,ebx                             # 0 means "no marker": then one back, never a time in the future
 test eax,eax
 jnz own_set
 dec eax
own_set:
 mov [S+{OWN}],eax
 call send
 mov ecx,edi
 call {REPAINT:#x}
click_done:
 popad
 ret 16
click_stock:
 jmp {CLICK_HANDLER:#x}

# The packet is built on the stack: the serializer copies it (pointer, then the length in UTF-16 units just before the text).
send:
 mov ecx,[GAME]
 test ecx,ecx
 jz send_ret
 mov ecx,[ecx+0xfe]
 test ecx,ecx
 jz send_ret
 cmp dword ptr [ecx],{CLIENT_VTABLE:#x}
 jne send_ret
 sub esp,48
 mov eax,esp
 add eax,8
 mov [esp],eax
 mov dword ptr [esp+4],16
 mov dword ptr [esp+8],{MAGIC:#x}
 inc dword ptr [S+{SERIAL}]
 mov eax,[S+{SERIAL}]
 mov [esp+12],eax
 xor eax,eax
 cmp dword ptr [ecx+0x248],0
 setne al
 mov [esp+16],eax
 mov eax,[S+{OWN}+4]
 mov [esp+20],eax
 mov eax,[S+{OWN}+8]
 mov [esp+24],eax
 mov eax,[S+{OWN}+12]
 mov [esp+28],eax
 mov eax,[WORLD]
 mov eax,[eax+{TICK_COUNT:#x}]
 mov [esp+32],eax
 mov dword ptr [esp+36],0
 mov eax,esp
 push 0
 push 0
 push eax
 call {SEND:#x}
 add esp,48
send_ret:
 ret

# ---------------- double click (in place of jne 0x49dc3e; ESI = view) ----------------
double:
 jne {DOUBLE_SKIP:#x}
 cmp dword ptr [M],1
 jne double_next
 mov al,byte ptr [{ALT_LEFT:#x}]
 or al,byte ptr [{ALT_RIGHT:#x}]
 jz double_next
 cmp dword ptr [esi],{VIEW_VTABLE:#x}
 jne double_next
 mov eax,[{GAME:#x}]
 test eax,eax
 jz double_next
 mov eax,[eax+{MODE:#x}]
 test eax,eax
 jz double_mode
 cmp eax,14
 jne double_next
double_mode:
 jmp {DOUBLE_SKIP:#x}
double_next:
 jmp {DOUBLE_NEXT:#x}

# ---------------- chat receive head ----------------
receive:
 pushfd
 pushad
 cld
 mov esi,[esp+40]
 mov eax,esi
 mov edx,48
 call {READABLE:#x}
 test eax,eax
 jz receive_prior
 cmp dword ptr [esi],0x12e
 jne receive_prior
 cmp dword ptr [esi+8],0x100000
 jne receive_prior
 cmp dword ptr [esi+12],0
 jne receive_prior
 cmp dword ptr [esi+16],{MAGIC:#x}
 jne receive_prior
 # ours from here on: always consumed, shown only when every check below passes
 mov ebp,1
 cmp dword ptr [M],1
 jne consumed
 mov ebp,2
 mov ecx,[esp+24]
 mov eax,[GAME]
 test eax,eax
 jz consumed
 cmp [eax+0xfe],ecx
 jne consumed
 mov ebp,3
 mov edi,[eax+0x102]
 xor eax,eax
 cmp dword ptr [ecx+0x248],0
 setne al
 cmp eax,[esi+24]
 je consumed
 mov ebp,4
 test edi,edi
 jz consumed
 cmp dword ptr [edi],{VIEW_VTABLE:#x}
 jne consumed
 mov ebp,5
 mov edx,[WORLD]
 test edx,edx
 jz consumed
 cmp byte ptr [edx+{MULTIPLAYER:#x}],0
 je consumed
 mov ebp,6
{movies.format(to='consumed')} mov ebp,7
 mov eax,[edx+{TICK_COUNT:#x}]
 sub eax,[esi+40]
 mov ebx,eax
 sar ebx,31
 xor eax,ebx
 sub eax,ebx
 cmp eax,{TICK_GAP}
 ja late
 mov ebp,8
 mov eax,[esi+28]
 call finite
 jz consumed
 mov [S+{PARTNER}+4],eax
 mov eax,[esi+32]
 call finite
 jz consumed
 mov [S+{PARTNER}+8],eax
 mov eax,[esi+36]
 call finite
 jz consumed
 mov [S+{PARTNER}+12],eax
 mov [S+{PARTNER}+16],edx
 call dword ptr [TICK]
 test eax,eax                            # as for the own marker
 jnz partner_set
 dec eax
partner_set:
 mov [S+{PARTNER}],eax
 mov ecx,edi
 call {REPAINT:#x}
 inc dword ptr [S+{SHOWN}]
 jmp done
late:
 mov [S+{GAP}],eax
consumed:
 inc dword ptr [S+{DROPPED}]
 mov [S+{WHY}],ebp
done:
 popad
 popfd
 ret 8
receive_prior:
 popad
 popfd
 jmp {previous(raw):#x}
# ZF set when EAX is not a finite float
finite:
 mov ebx,eax
 and ebx,0x7f800000
 cmp ebx,0x7f800000
 ret

# ---------------- draw (in place of mov eax,[World]; ESI = surface, EDI = view) ----------------
draw:
 pushfd
 pushad
 cmp dword ptr [S+{OWN}],0
 jne draw_on
 cmp dword ptr [S+{PARTNER}],0
 je draw_off
draw_on:
 cmp dword ptr [M],1
 jne draw_off
 cmp dword ptr [edi],{VIEW_VTABLE:#x}
 jne draw_off
 cmp dword ptr [WORLD],0
 je draw_off
{movies.format(to='draw_off')} mov ebp,esp
 sub esp,624
 and esp,-16
 fxsave [esp]
 fninit
 cld
 # who is who, as in send and receive: the Client with a Server object is the Host's; 0 = unknown
 xor eax,eax
 xor edx,edx
 mov ecx,[GAME]
 test ecx,ecx
 jz who
 mov ecx,[ecx+0xfe]
 test ecx,ecx
 jz who
 cmp dword ptr [ecx],{CLIENT_VTABLE:#x}
 jne who
 mov eax,{HOST}
 mov edx,{GUEST}
 cmp dword ptr [ecx+0x248],0
 jne who
 xchg eax,edx
who:
 mov [ebp-48],edx
 mov ebx,S+{OWN}
 mov dword ptr [ebp-4],{OWN_COLOUR:#x}
 call tint
 call slot
 mov eax,[ebp-48]
 mov ebx,S+{PARTNER}
 mov dword ptr [ebp-4],{PARTNER_COLOUR:#x}
 call tint
 call slot
 # repaint while a marker shows, and once more for the frame that erases it
 mov ecx,edi
 call {REPAINT:#x}
 fxrstor [esp]
 mov esp,ebp
draw_off:
 popad
 popfd
 mov eax,[WORLD]
 jmp {DRAW_NEXT:#x}

# EAX = player number (0: none).  [ebp-4] gets the team colour of that player as opaque ARGB; without his record it keeps what it holds.
tint:
 test eax,eax
 jz tint_ret
 mov ecx,[WORLD]
 mov edx,[ecx+{PLAYERS:#x}]
 test edx,edx
 jz tint_ret
 mov ecx,[ecx+{PLAYERS + 4:#x}]
 sub ecx,edx
 imul eax,eax,{RECORD}
 add eax,{RECORD}
 cmp eax,ecx
 ja tint_ret
 mov eax,[edx+eax-{RECORD - COLOUR_AT}]
 and eax,15
 lea eax,[eax+eax*4]
 lea edx,[eax*4+{COLOURS:#x}]
 mov dword ptr [ebp-4],0xff
 mov dword ptr [ebp-52],255
 xor ecx,ecx
tint_channel:
 fld dword ptr [edx+ecx*4]
 fimul dword ptr [ebp-52]
 fistp dword ptr [ebp-56]
 shl dword ptr [ebp-4],8
 mov al,[ebp-56]
 mov [ebp-4],al
 inc ecx
 cmp ecx,3
 jb tint_channel
tint_ret:
 ret

# EBX = slot.  Locals below EBP: -4 colour, -8 x, -12 y, -16 radius, -20 line colour, -28 point 1, -36 point 2, -44 projected,
# -48 the partner's player number, -52 and -56 the colour conversion.
slot:
 cmp dword ptr [ebx],0
 je slot_ret
 mov eax,[WORLD]
 cmp [ebx+16],eax
 jne slot_drop
 call dword ptr [TICK]
 sub eax,[ebx]
 cmp eax,{LIFE_MS}
 jb slot_alive
slot_drop:
 mov dword ptr [ebx],0
slot_ret:
 ret
slot_alive:
 lea eax,[ebx+4]
 push eax
 lea eax,[ebp-44]
 push eax
 mov ecx,[WORLD]
 add ecx,0x34
 call {PROJECT:#x}
 mov ecx,[WORLD]
 mov ecx,[ecx+0x30]
 mov eax,[ebp-44]
 add eax,[ecx+0x1c]
 mov [ebp-8],eax
 mov eax,[ebp-40]
 add eax,[ecx+0x20]
 mov [ebp-12],eax
 # clamp to the view, so a place outside it shows at the edge in its direction
 mov edx,[edi+0xcb]
 sub edx,[edi+0xc3]
 sub edx,{EDGE_X}
 mov eax,[ebp-8]
 cmp eax,{EDGE_X}
 jge clamp_right
 mov eax,{EDGE_X}
clamp_right:
 cmp eax,edx
 jle clamp_x
 mov eax,edx
clamp_x:
 mov [ebp-8],eax
 mov edx,[edi+0xcf]
 sub edx,[edi+0xc7]
 sub edx,{EDGE_Y}
 mov eax,[ebp-12]
 cmp eax,{EDGE_Y}
 jge clamp_bottom
 mov eax,{EDGE_TOP}
clamp_bottom:
 cmp eax,edx
 jle clamp_y
 mov eax,edx
 sub eax,{EDGE_BOTTOM - EDGE_Y}
clamp_y:
 mov [ebp-12],eax
 # a dark outline one pixel below, then two thin rings in the colour and a white centre dot
 mov dword ptr [ebp-20],{SHADOW:#x}
 mov dword ptr [ebp-16],{RADIUS}
 inc dword ptr [ebp-12]
 call ring
 dec dword ptr [ebp-12]
 mov eax,[ebp-4]
 mov [ebp-20],eax
 call ring
 dec dword ptr [ebp-16]
 call ring
 mov dword ptr [ebp-20],{CENTRE:#x}
 mov eax,[ebp-8]
 sub eax,{DOT_X}
 mov [ebp-28],eax
 add eax,{2 * DOT_X}
 mov [ebp-36],eax
 mov eax,[ebp-12]
 sub eax,{DOT_Y}
 mov [ebp-24],eax
 mov [ebp-32],eax
dot_row:
 call line
 inc dword ptr [ebp-24]
 inc dword ptr [ebp-32]
 mov eax,[ebp-12]
 add eax,{DOT_Y}
 cmp [ebp-24],eax
 jle dot_row
 ret

# A flat (ground shaped) diamond of half width [ebp-16] around ([ebp-8], [ebp-12]).
ring:
 mov ecx,[ebp-16]
 mov eax,[ebp-8]
 sub eax,ecx
 mov [ebp-28],eax
 mov eax,[ebp-12]
 mov [ebp-24],eax
 mov eax,[ebp-8]
 mov [ebp-36],eax
 mov edx,ecx
 shr edx,1
 mov eax,[ebp-12]
 sub eax,edx
 mov [ebp-32],eax
 call line
 mov eax,[ebp-8]
 add eax,[ebp-16]
 mov [ebp-28],eax
 call line
 mov edx,[ebp-16]
 shr edx,1
 mov eax,[ebp-12]
 add eax,edx
 mov [ebp-32],eax
 call line
 mov eax,[ebp-8]
 sub eax,[ebp-16]
 mov [ebp-28],eax
 call line
 ret
line:
 push 0
 lea eax,[ebp-20]
 push eax
 lea eax,[ebp-36]
 push eax
 lea eax,[ebp-28]
 push eax
 mov ecx,esi
 mov eax,[esi]
 call dword ptr [eax+0x18]
 ret
'''


def build(raw, address):
    machine, labels = emitter.assemble(source(raw), address, 'click')
    if len(machine) > hotfix.PAGE:
        raise ValueError('Bounded map ping page exceeded')
    return machine + bytes(hotfix.PAGE - len(machine)), labels


def plan(raw):
    verify(raw)
    machine, labels = build(raw, hotfix.next_page_address(raw))
    patches = [(CLICK, b'\xe8' + hotfix.rel32(CLICK, labels['click'])),
               (DOUBLE, b'\xe9' + hotfix.rel32(DOUBLE, labels['double']) + b'\x90'),
               (DRAW, b'\xe9' + hotfix.rel32(DRAW, labels['draw'])),
               (RECEIVE, b'\xe9' + hotfix.rel32(RECEIVE, labels['receive']))]
    return machine, patches


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)
