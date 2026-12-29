"""Release V1: a player without living soldiers starts an encounter (and a mission) with the camera on the party (OB-2).

``campaign_bunker_empty_view`` centres such a player's camera on the partner, in the Bunker only (context 1).  In an encounter his camera
started at the map centre (measured natively in Release V1 Stage 0: (320, 320) against the party at (372, 396),
``poc/release-v1/reports/cr.md`` section 3), and with no own soldier there was nothing to click to get back to the party.

This page chains in front of that layer at the viewport's render seam (``0x65ac14``) and always continues into it.  Once per map, when the
local player is first admitted on it (the same gates as the Bunker page: co-op, admitted World, local Client, the player's own viewport and
Player record, no movie or interface lock), it looks at his own squad: with no living soldier it calls the stock CenterView on the partner's
first living soldier, which moves the camera and sets the local Player's view focus (indoor rendering starts from there).  A player with
soldiers is left alone, and later deaths never move anybody's camera.

Missions (contexts 2 and 3) are covered too: at Springfield's entry a Guest without soldiers kept the camera at (256, 256), an empty
corner of the map, with the party at (304, 264) (measured natively in Release V1 development).

A map is the World, the local Player, the viewport and the continuity of the World tick: Wine reuses a World's address for the next map,
so a World tick that goes back or jumps also counts as a new map.

Local presentation only: no order, selection, ownership or simulation state is written.

**State** ``alpha5.V1_VIEW`` (not saved): +0 World, +4 local Player, +8 viewport, +12 World tick last seen, +16 centre calls made, +20 the local role of the current frame.
"""
from tools import campaign_alpha5_state as alpha5
from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_hotfix_layer as hotfix
from tools.campaign_session_lifecycle import offset

V, STATE_BYTES = alpha5.V1_VIEW, 24
COOP, CONTEXT, WORLD, GAME = 0x948000, 0xd02000, 0x8bc564, 0x8bc384
# unified context word -> admission bank (the context 4 encounter is admitted in the context 3 bank)
BANKS = {2: 0xb1fd80, 3: 0xc1fd80, 4: 0xc1fd80}
MULTIPLAYER, TICK_COUNT = 0x7c9, 0x2eb
GAME_VTABLE, CLIENT_VTABLE, VIEW_VTABLE = 0x801ac8, 0x824ec0, 0x804570
MOVIE_HOLDS = (0x1553100, 0x155312c, 0x1553134, 0xd13300)
VALIDATE, RESOLVE, READABLE, CENTRE_VIEW = 0x1554000, 0x1554016, 0x15a286e, 0x49fa10
TICK_GAP = 1000                                   # ticks (about 14 a second): more, or backwards, is another map
SITE = 0x65ac14                                   # jmp <Bunker empty view page>; nop (6 bytes; the nop is never reached)
HOOK_SPANS = ((SITE, 5),)


def previous(raw):
    return hotfix.jump_target(raw, SITE)


def verify(raw):
    alpha5.verify_free(raw, V, STATE_BYTES)
    if raw[offset(raw, SITE, 1)] != 0xe9 or previous(raw) < 0x1500000:
        raise ValueError('Exact chained viewport render seam required')
    for address, expected in ((VALIDATE, b'\x9c\x60'), (RESOLVE, b'\x9c\x60'), (CENTRE_VIEW, bytes.fromhex('56578b7c240c'))):
        at = offset(raw, address, len(expected))
        if raw[at:at + len(expected)] != expected:
            raise ValueError(f'Exact roster routine required at {address:#x}')


def source(raw):
    banks = ''.join(f' cmp eax,{context}\n mov edi,{bank:#x}\n je bank\n' for context, bank in BANKS.items())
    holds = ''.join(f' cmp dword ptr [{at:#x}],0\n jne out\n' for at in MOVIE_HOLDS)
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global entry
.equ V,{V:#x}
# at the seam: EAX = the local Player, ESI = the viewport
entry:
 pushfd
 pushad
 mov ebp,esp
 sub esp,544
 and esp,-16
 fxsave [esp]
 mov [esp+512],ebp
 fninit
 fldcw [esp]
 cld
 call check
 fxrstor [esp]
 mov esp,[esp+512]
 popad
 popfd
 jmp {previous(raw):#x}

check:
 cmp dword ptr [{COOP:#x}],1
 jne out
 mov eax,[{CONTEXT:#x}]
{banks} jmp out
bank:
 cmp dword ptr [edi],3
 jne out
 cmp dword ptr [edi+164],3
 jne out
 mov ebx,[{WORLD:#x}]
 cmp ebx,[edi+16]
 jne out
 mov eax,ebx
 mov edx,0x800
 call {READABLE:#x}
 test eax,eax
 jz out
 cmp byte ptr [ebx+0x60],1
 jne out
 cmp byte ptr [ebx+{MULTIPLAYER:#x}],1
 jne out
 cmp byte ptr [ebx+0x2da],0
 jne out
 mov esi,[{GAME:#x}]
 mov eax,esi
 mov edx,0x160
 call {READABLE:#x}
 test eax,eax
 jz out
 cmp dword ptr [esi],{GAME_VTABLE:#x}
 jne out
 cmp dword ptr [esi+0x156],0
 je mode_ok
 cmp dword ptr [esi+0x156],14
 jne out
mode_ok:
{holds} mov ecx,[esi+0xfe]
 cmp ecx,[edi+20]
 jne out
 mov eax,ecx
 mov edx,0x24c
 push ecx
 call {READABLE:#x}
 pop ecx
 test eax,eax
 jz out
 cmp dword ptr [ecx],{CLIENT_VTABLE:#x}
 jne out
 movzx eax,byte ptr [ecx+0x10b]
 cmp eax,1
 je role_ok
 cmp eax,38
 jne out
role_ok:
 mov [V+20],eax
 # EDI = the viewport of the render call (saved ESI), of this Client and this GameMain
 mov edi,[ebp+4]
 mov eax,edi
 mov edx,0x227
 push ecx
 call {READABLE:#x}
 pop ecx
 test eax,eax
 jz out
 cmp dword ptr [edi],{VIEW_VTABLE:#x}
 jne out
 cmp [edi+0xfa],ecx
 jne out
 cmp [edi+0x14],esi
 jne out
 test byte ptr [edi+0xf9],1
 jz out
 mov eax,[edi+0xcb]
 sub eax,[edi+0xc3]
 jle out
 mov eax,[edi+0xcf]
 sub eax,[edi+0xc7]
 jle out
 # ESI = the local Player record (saved EAX agrees with the Client's role and the viewport)
 mov eax,[V+20]
 imul eax,eax,349
 add eax,[ebx+0x733]
 cmp eax,[ebp+28]
 jne out
 cmp [edi+0xfe],eax
 jne out
 cmp byte ptr [eax+8],0
 jne out
 mov esi,eax
 # once per map
 mov eax,[ebx+{TICK_COUNT:#x}]
 cmp ebx,[V]
 jne decide
 cmp esi,[V+4]
 jne decide
 cmp edi,[V+8]
 jne decide
 mov edx,eax
 sub edx,[V+12]
 cmp edx,{TICK_GAP}
 ja decide
 mov [V+12],eax
 ret
decide:
 mov ebp,ebx
 call {VALIDATE:#x}
 test eax,eax
 jz out
 mov eax,esi
 call living
 test eax,eax
 jnz record
 mov eax,39
 sub eax,[V+20]
 imul eax,eax,349
 add eax,[ebp+0x733]
 cmp byte ptr [eax+8],0
 jne out
 call living
 test eax,eax
 jz out
 push eax
 call record
 mov eax,esp
 push eax
 mov ecx,edi
 call {CENTRE_VIEW:#x}
 add esp,4
 inc dword ptr [V+16]
out:
 ret
record:
 mov [V],ebx
 mov [V+4],esi
 mov [V+8],edi
 mov eax,[ebx+{TICK_COUNT:#x}]
 mov [V+12],eax
 ret

# EAX = a Player record, EBP = World: EAX = the full id of its first living soldier not under suppression, or 0.  Uses ECX, EDX.
living:
 push esi
 push edi
 mov ecx,[eax+0x4f]
 mov esi,[eax+0x4b]
 mov edi,[esi]
living_node:
 test ecx,ecx
 jz living_none
 cmp edi,esi
 je living_none
 mov eax,[edi+8]
 call {RESOLVE:#x}
 test eax,eax
 jz living_next
 cmp dword ptr [eax+0x281],0
 jle living_next
 cmp byte ptr [eax+0x16c],0
 jne living_next
 mov eax,[eax+0x146]
 jmp living_done
living_next:
 mov edi,[edi]
 dec ecx
 jmp living_node
living_none:
 xor eax,eax
living_done:
 pop edi
 pop esi
 ret
'''


def build(raw, address):
    machine, labels = emitter.assemble(source(raw), address, 'entry')
    if len(machine) > hotfix.PAGE:
        raise ValueError('Bounded empty view page exceeded')
    return machine + bytes(hotfix.PAGE - len(machine)), labels


def plan(raw):
    verify(raw)
    machine, labels = build(raw, hotfix.next_page_address(raw))
    return machine, [(SITE, b'\xe9' + hotfix.rel32(SITE, labels['entry']))]


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)
