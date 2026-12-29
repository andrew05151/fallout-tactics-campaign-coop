"""V1.2: the map ping calls for attention: a mark on the minimap, a pulsing marker in the World and a short sound.

The owner after the Internet playtest: the marker is hard to notice, above all for the partner who is elsewhere on the map.  The ping itself
(``campaign_map_ping``: Alt + left click, the packet, the two slots, the 500 ms throttle) is unchanged.  Four changes, none of which touches
the simulation (display, sound and this layer's own words only):

* **World marker** (site ``0x65aef3``, in place of the accepted drawing, which is no longer reached).  Two thick diamonds that shrink to the
  place on a 500 ms beat, bigger and three rows thick in the first second, a small steady diamond and the white dot at the place.  A place
  outside the view: the marker inside the edge and an arrow head that moves outwards on the same beat, pointing at it.
* **Minimap mark** (the ``WMinimap`` table's paint entry: the stock paint, then the mark).  The place goes through the stock
  world-to-minimap transform (``0x450950``: the player's zoom, the camera as centre), so it is where a soldier there would have his dot.
  Outside the minimap's part of the map the mark stays at the edge in the direction of the place.  Nothing is drawn while the player has
  the minimap switched off (the widget is not painted).  The minimap is repainted with the view while a ping lives.
* **Sound**, once per ping, through the stock interface-sound call (``0x71ccc0``, so the game's sound settings apply): the partner hears the
  game's own count-down beep, the sender the quieter sound of its in-game map button.  The two calls replace the accepted page's ``inc`` of its shown count and of
  its send serial, so a dropped or throttled ping is silent.
* **Life** 6 s.  A marker goes with its World, and both go when a curtain or a film comes up.

A team colour that is dark gets a white line inside its diamonds.

**State** ``alpha5.V12_PING`` (not saved, counters only): +0 beeps for the partner's pings, +4 clicks for one's own, +8 minimap marks drawn,
+12 and +16 the place of the last one (widget pixels), +20 World markers drawn.

No assembler is imported by the launcher.
"""
from tools import campaign_alpha5_state as alpha5
from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_hotfix_layer as hotfix
from tools import campaign_map_ping as ping
from tools.campaign_session_lifecycle import offset

Q, STATE_BYTES = alpha5.V12_PING, 64
BEEPS, CLICKS, MARKS, MARK_X, MARK_Y, WORLD_MARKS = 0, 4, 8, 12, 16, 20
LIFE_MS, BEAT_MS, FIRST_MS = 6000, 500, 1000

# The accepted ping page (layer ``campaign_map_ping``; its address follows from the layer order): the two instructions that become calls.
SERIAL_INC = 0x1710172
SHOWN_INC = 0x1710393
INC_OLD = {SERIAL_INC: b'\xff\x05' + (ping.S + ping.SERIAL).to_bytes(4, 'little'),
           SHOWN_INC: b'\xff\x05' + (ping.S + ping.SHOWN).to_bytes(4, 'little')}
ACCEPTED_DRAW = 0x17103c7                          # where the draw site jumps; pushfd ; pushad ; cmp dword ptr [own time],0
ACCEPTED_DRAW_OLD = bytes.fromhex('9c60833d') + ping.S.to_bytes(4, 'little') + b'\x00'

# stock
PAINT_SLOT, PAINT = 0x7ff0f0, 0x451a40              # WMinimap table (0x7ff0e0) +0x10: paint (thiscall, surface; ret 4)
MINIMAP_VTABLE, GAMEMAIN_VTABLE = 0x7ff0e0, 0x801ac8
GAME_BAR, BAR_MINIMAP, VISIBLE = 0x106, 0x1c3, 0xf9   # [GameMain+0x106] the game bar, [bar+0x1c3] its minimap, widget bit 0
MAP_OBJECT, TO_MINIMAP = 0x147, 0x450950              # widget+0x147; thiscall (out int[2], in int[3] in quarter units); ret 8
TILES = 4                                            # minimap input: World units times four (as 0x451730 centres it)
NEW_STRING, FREE, ALLOCATOR = 0x6c8bf0, 0x6c4e50, 0x82ea44
SOUNDS, PLAY = 0x8be368, 0x71ccc0                     # interface sound: (-1, String*, 0, 0); ret 16
BEEP, CLICK_SOUND = 0x89e900, 0x89a5ac               # the game's own "sound/game/guiCountDown.wav" (partner) and its map button (sender)

CONTEXT_BYTES = {
    PAINT: bytes.fromhex('a164c58b00'),                                        # the minimap paint: mov eax,[World]
    TO_MINIMAP: bytes.fromhex('83ec148b115383c20856'),                        # the transform's prologue
    0x451806: bytes.fromhex('8dbe47010000'),                                   # lea edi,[esi+0x147]: the widget's map object
    0x47fb49: bytes.fromhex('8b89c3010000' 'f681f900000001'),                  # [bar+0x1c3] and its visible bit
    0x4fcb5f: bytes.fromhex('8d4c240c' 'e888c01c00' '6a00' '8d542408' '6a00' '52' '6aff' 'b968e38b00'),   # stock sound call
    BEEP: b'sound/game/guiCountDown.wav\x00',
    CLICK_SOUND: b'sound/game/BUTN_InGameMap.wav\x00',
}

RADIUS_FIRST, RADIUS, RADIUS_MIN = 52, 32, 10         # World marker: the diamonds start at this half width and shrink to the minimum
OFF_RADIUS_FIRST, OFF_RADIUS, OFF_RADIUS_MIN = 24, 18, 8   # the same for a place outside the view (the arrow is around them)
ARROW_FROM, ARROW_TRAVEL, ARROW_ARM = 25, 10, 9      # arrow tip: distance from the marker, how far it moves in a beat, arm length
OFF_X, OFF_TOP, OFF_BOTTOM = 40, 58, 70              # margins of an outside marker: the arrow stays clear of plates and buttons
MAP_FIRST, MAP_RADIUS, MAP_MIN = 30, 22, 6           # minimap mark
MAP_X, MAP_Y = 15, 11                                # margins of a minimap mark that is clamped to the edge
DARK = 96                                            # luma below this gets the white inner line
CORE, WHITE, SHADOW = 6, ping.CENTRE, ping.SHADOW

HOOK_SPANS = ((ping.DRAW, len(ping.DRAW_OLD)), (PAINT_SLOT, 4), (SERIAL_INC, 6), (SHOWN_INC, 6))


def verify(raw):
    alpha5.verify_free(raw, Q, STATE_BYTES)
    for address, expected in {**CONTEXT_BYTES, **INC_OLD, ACCEPTED_DRAW: ACCEPTED_DRAW_OLD,
                              PAINT_SLOT: PAINT.to_bytes(4, 'little')}.items():
        at = offset(raw, address, len(expected))
        if raw[at:at + len(expected)] != expected:
            raise ValueError(f'Exact stock or accepted ping bytes required at {address:#x}')
    if hotfix.jump_target(raw, ping.DRAW) != ACCEPTED_DRAW:
        raise ValueError('The accepted ping drawing is required at the view draw site')


def source():
    movies = ''.join(f' cmp dword ptr [{at:#x}],0\n jne {{to}}\n' for at in (ping.CURTAIN, *ping.MOVIE_HOLDS))
    own, partner = ping.S + ping.OWN, ping.S + ping.PARTNER
    # Both drawings keep their locals below EBP and leave ESI = surface for ``line``; the FPU state is saved around them.
    frame = ''' mov ebp,esp
 sub esp,720
 and esp,-16
 fxsave [esp]
 fninit
 cld'''
    unframe = ''' fxrstor [esp]
 mov esp,ebp'''
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global draw,paint,own_sound,partner_sound
.equ P,{ping.S:#x}
.equ Q,{Q:#x}
.equ M,{ping.COOP:#x}
.equ WORLD,{ping.WORLD:#x}
.equ GAME,{ping.GAME:#x}
.equ TICK,{ping.TICK:#x}

# ---------------- the sounds (in place of "inc" in the accepted page; every register and the flags stay) ----------------
own_sound:
 inc dword ptr [P+{ping.SERIAL}]
 pushfd
 pushad
 cld
 mov eax,{CLICK_SOUND:#x}
 call sound
 inc dword ptr [Q+{CLICKS}]
 popad
 popfd
 ret

partner_sound:
 inc dword ptr [P+{ping.SHOWN}]
 pushfd
 pushad
 cld
 mov eax,{BEEP:#x}
 call sound
 inc dword ptr [Q+{BEEPS}]
 popad
 popfd
 ret

# EAX = path.  The stock sequence of an interface sound: a String, the sound manager's call, the String's reference dropped.
sound:
 sub esp,4
 mov ecx,esp
 push dword ptr [{ALLOCATOR:#x}]
 push eax
 call {NEW_STRING:#x}
 mov eax,esp
 push 0
 push 0
 push eax
 push -1
 mov ecx,{SOUNDS:#x}
 call {PLAY:#x}
 mov eax,[esp]
 add eax,-12
 dec dword ptr [eax]
 jnz sound_kept
 push eax
 call {FREE:#x}
 add esp,4
sound_kept:
 add esp,4
 ret

# ---------------- the mission view (in place of mov eax,[World]; ESI = surface, EDI = view) ----------------
draw:
 pushfd
 pushad
 cmp dword ptr [{own:#x}],0
 jne draw_on
 cmp dword ptr [{partner:#x}],0
 je draw_off
draw_on:
 cmp dword ptr [M],1
 jne draw_off
 cmp dword ptr [edi],{ping.VIEW_VTABLE:#x}
 jne draw_off
 cmp dword ptr [WORLD],0
 je draw_off
{movies.format(to='draw_drop')}{frame}
 call players
 mov ebx,{own:#x}
 mov dword ptr [ebp-4],{ping.OWN_COLOUR:#x}
 call tint
 call view_marker
 mov eax,[ebp-48]
 mov ebx,{partner:#x}
 mov dword ptr [ebp-4],{ping.PARTNER_COLOUR:#x}
 call tint
 call view_marker
 # both pictures again while a marker shows, and once more for the frame that erases it
 mov ecx,edi
 call {ping.REPAINT:#x}
 mov eax,[GAME]
 test eax,eax
 jz draw_done
 cmp dword ptr [eax],{GAMEMAIN_VTABLE:#x}
 jne draw_done
 mov eax,[eax+{GAME_BAR:#x}]
 test eax,eax
 jz draw_done
 mov ecx,[eax+{BAR_MINIMAP:#x}]
 test ecx,ecx
 jz draw_done
 cmp dword ptr [ecx],{MINIMAP_VTABLE:#x}
 jne draw_done
 test byte ptr [ecx+{VISIBLE:#x}],1
 jz draw_done
 call {ping.REPAINT:#x}
draw_done:
{unframe}
 jmp draw_off
draw_drop:
 mov dword ptr [{own:#x}],0              # a curtain or a film: the markers are gone
 mov dword ptr [{partner:#x}],0
draw_off:
 popad
 popfd
 mov eax,[WORLD]
 jmp {ping.DRAW_NEXT:#x}

# ---------------- the minimap's paint (table entry; thiscall ECX = widget; surface; ret 4) ----------------
paint:
 push esi
 push edi
 mov edi,ecx
 mov esi,[esp+12]
 push esi
 call {PAINT:#x}
 pushfd
 pushad
 cmp dword ptr [{own:#x}],0
 jne paint_on
 cmp dword ptr [{partner:#x}],0
 je paint_off
paint_on:
 cmp dword ptr [M],1
 jne paint_off
 cmp dword ptr [edi],{MINIMAP_VTABLE:#x}
 jne paint_off
 cmp dword ptr [edi+{MAP_OBJECT:#x}],0
 je paint_off
 cmp dword ptr [WORLD],0
 je paint_off
{movies.format(to='paint_off')}{frame}
 call players
 mov ebx,{own:#x}
 mov dword ptr [ebp-4],{ping.OWN_COLOUR:#x}
 call tint
 call map_mark
 mov eax,[ebp-48]
 mov ebx,{partner:#x}
 mov dword ptr [ebp-4],{ping.PARTNER_COLOUR:#x}
 call tint
 call map_mark
{unframe}
paint_off:
 popad
 popfd
 pop edi
 pop esi
 ret 4

# EAX = this game's player number (0: unknown), [ebp-48] = the partner's.  As the accepted page: a Client with a Server is the Host's.
players:
 xor eax,eax
 xor edx,edx
 mov ecx,[GAME]
 test ecx,ecx
 jz players_set
 mov ecx,[ecx+0xfe]
 test ecx,ecx
 jz players_set
 cmp dword ptr [ecx],{ping.CLIENT_VTABLE:#x}
 jne players_set
 mov eax,{ping.HOST}
 mov edx,{ping.GUEST}
 cmp dword ptr [ecx+0x248],0
 jne players_set
 xchg eax,edx
players_set:
 mov [ebp-48],edx
 ret

# EAX = player number (0: none).  [ebp-4] gets that player's team colour; without his record it keeps what it holds.
tint:
 test eax,eax
 jz tint_ret
 mov ecx,[WORLD]
 mov edx,[ecx+{ping.PLAYERS:#x}]
 test edx,edx
 jz tint_ret
 mov ecx,[ecx+{ping.PLAYERS + 4:#x}]
 sub ecx,edx
 imul eax,eax,{ping.RECORD}
 add eax,{ping.RECORD}
 cmp eax,ecx
 ja tint_ret
 mov eax,[edx+eax-{ping.RECORD - ping.COLOUR_AT}]
 and eax,15
 lea eax,[eax+eax*4]
 lea edx,[eax*4+{ping.COLOURS:#x}]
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

# EBX = slot.  EAX = its age and ZF clear while it lives in this World; ZF set otherwise.
alive:
 cmp dword ptr [ebx],0
 je alive_ret
 mov eax,[WORLD]
 cmp [ebx+16],eax
 jne alive_no
 call dword ptr [TICK]
 sub eax,[ebx]
 cmp eax,{LIFE_MS}
 jae alive_no
 mov [ebp-76],eax
 test esp,esp                           # ZF clear
alive_ret:
 ret
alive_no:
 xor eax,eax
 ret

# Locals: -4 colour, -8 x, -12 y, -16 diamond's half width, -20 line colour, -28/-24 and -36/-32 the two ends of a line,
# -44/-40 projected place, -48 partner, -52/-56 colour conversion, -60 width, -64 height, -68/-72 where outside (-1, 0, 1),
# -76 age, -80 room, -84/-88 largest and smallest half width, -92 row, -96 last row, -100 base y, -104 diamonds left,
# -112/-108 minimap place, -124/-120/-116 minimap input, -128 the number 4, -132 arrow distance.

size:                                    # EDI = view or widget
 mov eax,[edi+0xcb]
 sub eax,[edi+0xc3]
 mov [ebp-60],eax
 mov eax,[edi+0xcf]
 sub eax,[edi+0xc7]
 mov [ebp-64],eax
 ret

# [ebp-80] = the largest half width that keeps a diamond (half as high) inside the picture around the place.
room:
 mov eax,[ebp-8]
 mov edx,[ebp-60]
 dec edx
 sub edx,eax
 cmp eax,edx
 jle room_x
 mov eax,edx
room_x:
 mov edx,[ebp-12]
 add edx,edx
 cmp eax,edx
 jle room_top
 mov eax,edx
room_top:
 mov edx,[ebp-64]
 sub edx,4                              # the dark line is drawn up to three rows lower
 sub edx,[ebp-12]
 add edx,edx
 cmp eax,edx
 jle room_bottom
 mov eax,edx
room_bottom:
 mov [ebp-80],eax
 ret

view_marker:
 call alive
 jnz view_live
 mov dword ptr [ebx],0                   # over, or another World
 ret
view_live:
 lea eax,[ebx+4]
 push eax
 lea eax,[ebp-44]
 push eax
 mov ecx,[WORLD]
 add ecx,0x34
 call {ping.PROJECT:#x}
 mov ecx,[WORLD]
 mov ecx,[ecx+0x30]
 mov eax,[ebp-44]
 add eax,[ecx+0x1c]
 mov [ebp-8],eax
 mov eax,[ebp-40]
 add eax,[ecx+0x20]
 mov [ebp-12],eax
 call size
 mov dword ptr [ebp-68],0
 mov dword ptr [ebp-72],0
 mov eax,[ebp-8]
 test eax,eax
 jns view_right
 mov dword ptr [ebp-68],-1
view_right:
 cmp eax,[ebp-60]
 jl view_above
 mov dword ptr [ebp-68],1
view_above:
 mov eax,[ebp-12]
 test eax,eax
 jns view_below
 mov dword ptr [ebp-72],-1
view_below:
 cmp eax,[ebp-64]
 jl view_where
 mov dword ptr [ebp-72],1
view_where:
 mov eax,[ebp-68]
 or eax,[ebp-72]
 jz view_inside
 # outside: well inside the edge, so that the arrow around it shows too
 mov eax,[ebp-8]
 mov edx,[ebp-60]
 sub edx,{OFF_X}
 cmp eax,{OFF_X}
 jge off_x1
 mov eax,{OFF_X}
off_x1:
 cmp eax,edx
 jle off_x2
 mov eax,edx
off_x2:
 mov [ebp-8],eax
 mov eax,[ebp-12]
 mov edx,[ebp-64]
 sub edx,{OFF_BOTTOM}
 cmp eax,{OFF_TOP}
 jge off_y1
 mov eax,{OFF_TOP}
off_y1:
 cmp eax,edx
 jle off_y2
 mov eax,edx
off_y2:
 mov [ebp-12],eax
 jmp view_clamped
view_inside:                             # as the accepted page: inside the margins, above the buttons over the view
 mov eax,[ebp-8]
 mov edx,[ebp-60]
 sub edx,{ping.EDGE_X}
 cmp eax,{ping.EDGE_X}
 jge in_x1
 mov eax,{ping.EDGE_X}
in_x1:
 cmp eax,edx
 jle in_x2
 mov eax,edx
in_x2:
 mov [ebp-8],eax
 mov eax,[ebp-12]
 mov edx,[ebp-64]
 sub edx,{ping.EDGE_Y}
 cmp eax,{ping.EDGE_Y}
 jge in_y1
 mov eax,{ping.EDGE_TOP}
in_y1:
 cmp eax,edx
 jle in_y2
 mov eax,edx
 sub eax,{ping.EDGE_BOTTOM - ping.EDGE_Y}
in_y2:
 mov [ebp-12],eax
view_clamped:
 inc dword ptr [Q+{WORLD_MARKS}]
 call room
 mov dword ptr [ebp-84],{RADIUS}
 mov dword ptr [ebp-88],{RADIUS_MIN}
 cmp dword ptr [ebp-76],{FIRST_MS}
 jae view_sized
 mov dword ptr [ebp-84],{RADIUS_FIRST}
view_sized:
 mov eax,[ebp-68]
 or eax,[ebp-72]
 jz view_rings
 mov dword ptr [ebp-84],{OFF_RADIUS}
 mov dword ptr [ebp-88],{OFF_RADIUS_MIN}
 cmp dword ptr [ebp-76],{FIRST_MS}
 jae view_rings
 mov dword ptr [ebp-84],{OFF_RADIUS_FIRST}
view_rings:
 call rings
 call core
 mov eax,[ebp-68]
 or eax,[ebp-72]
 jz view_done
 call arrow
view_done:
 ret

# Two diamonds, half a beat apart, each shrinking from [ebp-84] to [ebp-88] in one beat.
rings:
 mov dword ptr [ebp-104],0
ring_next:
 mov eax,[ebp-76]
 add eax,[ebp-104]
 xor edx,edx
 mov ecx,{BEAT_MS}
 div ecx                                 # EDX = how far into the beat
 mov eax,{BEAT_MS - 1}
 sub eax,edx
 mov ecx,[ebp-84]
 sub ecx,[ebp-88]
 imul eax,ecx
 xor edx,edx
 mov ecx,{BEAT_MS - 1}
 div ecx
 add eax,[ebp-88]
 call band
 add dword ptr [ebp-104],{BEAT_MS // 2}
 cmp dword ptr [ebp-104],{BEAT_MS}
 jb ring_next
 ret

# EAX = half width.  A thick diamond: a dark line below it, then the team colour two wide, in the first second on three rows; a dark
# colour gets a white line inside.
band:
 cmp eax,[ebp-80]
 jle band_fits
 mov eax,[ebp-80]
band_fits:
 cmp eax,4
 jl band_ret
 mov [ebp-16],eax
 mov eax,[ebp-12]
 mov [ebp-100],eax
 mov dword ptr [ebp-92],0
 mov dword ptr [ebp-96],0
 cmp dword ptr [ebp-76],{FIRST_MS}
 jae band_shadow
 mov dword ptr [ebp-92],-1
 mov dword ptr [ebp-96],1
band_shadow:
 mov dword ptr [ebp-20],{SHADOW:#x}
 mov eax,[ebp-96]
 inc eax
 add [ebp-12],eax
 call diamond
 mov eax,[ebp-4]
 mov [ebp-20],eax
band_row:
 mov eax,[ebp-100]
 add eax,[ebp-92]
 mov [ebp-12],eax
 call diamond
 dec dword ptr [ebp-16]
 call diamond
 inc dword ptr [ebp-16]
 inc dword ptr [ebp-92]
 mov eax,[ebp-92]
 cmp eax,[ebp-96]
 jle band_row
 mov eax,[ebp-100]
 mov [ebp-12],eax
 call dark
 jae band_ret
 mov dword ptr [ebp-20],{WHITE:#x}
 sub dword ptr [ebp-16],2
 call diamond
band_ret:
 ret

# CF set for a dark team colour.
dark:
 movzx eax,byte ptr [ebp-2]              # red
 movzx edx,byte ptr [ebp-3]              # green
 lea edx,[edx+edx*4]
 lea eax,[edx+eax*2]
 movzx edx,byte ptr [ebp-4]              # blue
 add eax,edx
 shr eax,3
 cmp eax,{DARK}
 ret

# The place itself: a small steady diamond and the white dot.
core:
 mov dword ptr [ebp-16],{CORE}
 mov dword ptr [ebp-20],{SHADOW:#x}
 inc dword ptr [ebp-12]
 call diamond
 dec dword ptr [ebp-12]
 mov eax,[ebp-4]
 mov [ebp-20],eax
 call diamond
 dec dword ptr [ebp-16]
 call diamond
 mov eax,{ping.DOT_X}
 mov edx,{ping.DOT_Y}
 cmp dword ptr [ebp-76],{FIRST_MS}
 jae core_dot
 inc eax
 inc edx
core_dot:
 mov dword ptr [ebp-20],{WHITE:#x}
 jmp block

# A filled block of half width EAX and half height EDX around the place, in the line colour.
block:
 mov [ebp-104],edx
 mov edx,[ebp-8]
 sub edx,eax
 mov [ebp-28],edx
 add edx,eax
 add edx,eax
 mov [ebp-36],edx
 mov eax,[ebp-12]
 sub eax,[ebp-104]
 mov [ebp-24],eax
 mov [ebp-32],eax
block_row:
 call line
 inc dword ptr [ebp-24]
 inc dword ptr [ebp-32]
 mov eax,[ebp-12]
 add eax,[ebp-104]
 cmp [ebp-24],eax
 jle block_row
 ret

# The arrow head of a place outside the view: its tip moves outwards once a beat.  Three lines wide over a dark one.
arrow:
 mov eax,[ebp-76]
 xor edx,edx
 mov ecx,{BEAT_MS}
 div ecx
 imul eax,edx,{ARROW_TRAVEL}
 xor edx,edx
 div ecx
 add eax,{ARROW_FROM}
 mov [ebp-132],eax
 mov dword ptr [ebp-20],{SHADOW:#x}
 mov eax,[ebp-132]
 mov edx,2
 call chevron
 mov eax,[ebp-4]
 mov [ebp-20],eax
 mov dword ptr [ebp-104],0
arrow_next:
 mov eax,[ebp-132]
 sub eax,[ebp-104]
 xor edx,edx
 call chevron
 inc dword ptr [ebp-104]
 cmp dword ptr [ebp-104],3
 jb arrow_next
 call dark
 jae arrow_done
 mov dword ptr [ebp-20],{WHITE:#x}
 mov eax,[ebp-132]
 sub eax,3
 xor edx,edx
 call chevron
arrow_done:
 ret

# EAX = distance of the tip from the place, EDX = rows below.  The arms go back from the tip, both at 45 degrees to the direction.
chevron:
 mov ecx,[ebp-68]
 imul ecx,eax
 add ecx,[ebp-8]
 mov [ebp-28],ecx
 mov ecx,[ebp-72]
 imul ecx,eax
 add ecx,[ebp-12]
 add ecx,edx
 mov [ebp-24],ecx
 mov ecx,[ebp-72]
 sub ecx,[ebp-68]
 imul ecx,ecx,{ARROW_ARM}
 add ecx,[ebp-28]
 mov [ebp-36],ecx
 mov ecx,[ebp-68]
 add ecx,[ebp-72]
 imul ecx,ecx,-{ARROW_ARM}
 add ecx,[ebp-24]
 mov [ebp-32],ecx
 call line
 mov ecx,[ebp-68]
 add ecx,[ebp-72]
 imul ecx,ecx,-{ARROW_ARM}
 add ecx,[ebp-28]
 mov [ebp-36],ecx
 mov ecx,[ebp-68]
 sub ecx,[ebp-72]
 imul ecx,ecx,{ARROW_ARM}
 add ecx,[ebp-24]
 mov [ebp-32],ecx
 jmp line

map_mark:
 call alive
 jz map_ret
 mov dword ptr [ebp-128],{TILES}
 fld dword ptr [ebx+4]
 fimul dword ptr [ebp-128]
 fistp dword ptr [ebp-124]
 mov dword ptr [ebp-120],0
 fld dword ptr [ebx+12]
 fimul dword ptr [ebp-128]
 fistp dword ptr [ebp-116]
 lea eax,[ebp-124]
 push eax
 lea eax,[ebp-112]
 push eax
 lea ecx,[edi+{MAP_OBJECT:#x}]
 call {TO_MINIMAP:#x}
 call size
 # outside the part that is kept: along the straight line from the middle to the place (ECX, EBX = the offset from the middle)
 push ebx
 mov ecx,[ebp-60]
 shr ecx,1
 neg ecx
 add ecx,[ebp-112]
 mov ebx,[ebp-64]
 shr ebx,1
 neg ebx
 add ebx,[ebp-108]
 mov eax,[ebp-60]
 shr eax,1
 sub eax,{MAP_X}
 mov [ebp-84],eax                       # farthest offset across
 mov eax,[ebp-64]
 shr eax,1
 sub eax,{MAP_Y}
 mov [ebp-88],eax                       # farthest offset down
 mov eax,ecx
 call absolute
 mov [ebp-92],eax
 mov eax,ebx
 call absolute
 mov [ebp-96],eax
 mov eax,[ebp-92]
 cmp eax,[ebp-84]
 jg map_clamp
 mov eax,[ebp-96]
 cmp eax,[ebp-88]
 jle map_placed
map_clamp:
 mov eax,[ebp-92]
 imul eax,[ebp-88]
 mov edx,[ebp-96]
 imul edx,[ebp-84]
 cmp eax,edx
 jl map_steep
 mov eax,ebx                            # across decides: down = down * farthest / across
 imul dword ptr [ebp-84]
 idiv dword ptr [ebp-92]
 mov ebx,eax
 mov eax,ecx
 mov ecx,[ebp-84]
 test eax,eax
 jns map_placed
 neg ecx
 jmp map_placed
map_steep:
 mov eax,ecx
 imul dword ptr [ebp-88]
 idiv dword ptr [ebp-96]
 mov ecx,eax
 mov eax,ebx
 mov ebx,[ebp-88]
 test eax,eax
 jns map_placed
 neg ebx
map_placed:
 mov eax,[ebp-60]
 shr eax,1
 add eax,ecx
 mov [ebp-8],eax
 mov [Q+{MARK_X}],eax
 mov eax,[ebp-64]
 shr eax,1
 add eax,ebx
 mov [ebp-12],eax
 mov [Q+{MARK_Y}],eax
 pop ebx
 inc dword ptr [Q+{MARKS}]
 call room
 mov dword ptr [ebp-84],{MAP_RADIUS}
 mov dword ptr [ebp-88],{MAP_MIN}
 cmp dword ptr [ebp-76],{FIRST_MS}
 jae map_rings
 mov dword ptr [ebp-84],{MAP_FIRST}
map_rings:
 call rings
 # the place: a filled block with a dark edge and a white middle
 mov dword ptr [ebp-20],{SHADOW:#x}
 mov eax,4
 mov edx,3
 call block
 mov eax,[ebp-4]
 mov [ebp-20],eax
 mov eax,3
 mov edx,2
 call block
 mov dword ptr [ebp-20],{WHITE:#x}
 mov eax,1
 xor edx,edx
 call block
map_ret:
 ret

absolute:
 cdq
 xor eax,edx
 sub eax,edx
 ret

# A flat (ground shaped) diamond of half width [ebp-16] around the place.
diamond:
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
 jmp line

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


def build(address):
    machine, labels = emitter.assemble(source(), address, 'draw')
    if len(machine) > hotfix.PAGE:
        raise ValueError('Bounded ping attention page exceeded')
    return machine + bytes(hotfix.PAGE - len(machine)), labels


def plan(raw):
    verify(raw)
    address = hotfix.next_page_address(raw)
    machine, labels = build(address)
    patches = [(ping.DRAW, b'\xe9' + hotfix.rel32(ping.DRAW, labels['draw'])),
               (PAINT_SLOT, labels['paint'].to_bytes(4, 'little')),
               (SERIAL_INC, b'\xe8' + hotfix.rel32(SERIAL_INC, labels['own_sound']) + b'\x90'),
               (SHOWN_INC, b'\xe8' + hotfix.rel32(SHOWN_INC, labels['partner_sound']) + b'\x90')]
    return machine, patches


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)
