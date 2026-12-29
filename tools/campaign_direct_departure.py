"""M16-M20 preparation (stream C): the automatic departure of the two direct mission changes (M19 -> M20 and M20 -> the Calculator).

The original game changes mission without the world map twice: ``Goto Mission`` at the end of Cheyenne Mountain (``mission24``) and of
Vault 0 (``mission25``).  The stock action (``0x681290``) calls the ending/export routine ``0x6a2410`` straight from the script step and
then re-writes the pending destination and closes the game a second time; in a co-op World that is the context in which the Guest's map
never received a Host update (``campaign_paired_ending``).  The co-op copy of both missions therefore replaces ``Goto Mission(X)`` by
``Set Mission State(X, Visited)`` (exactly the stock action's own first half, ``0x689b70``) and ``End Mission(World Map)``
(``mission_chain_rows``): the accepted mission ending runs (export from the dispatcher timer, nested mission-return map, completion
checkpoint, departure record, the automatic map save ``FOTCoopAuto-Return-M<nn>``), the destination marker is open and selectable, and
this layer takes the one step the original script took without asking: the Host's map presents the destination marker as chosen.

The Host's own world-map tick (``0x6ba780``; Host only, the Guest follows the departure notice as after any Host click) on a mission-return map
(unified context 2 or 3) finds a pair of the table below (location NAMES: a visited location's file is replaced by its cached World) in the campaign manager's location vector (stride ``0x2f``; name at ``+0x1c``, state ``+0x24``, x/z ``+4/+8``) and acts in two steps:

1. **Arm.**  The mission that has just ended is the pair's source (context 3 and the live story number ``STORY``, which keeps the ended mission until the next
   departure is committed; Sol review 2: with Vault 0 still open, the ending of optional Springfield must not lead there).  The source mission is complete (the campaign's own completed list, ``0x6a85d0`` on the location's name), the target is not, the target marker is
   selectable (state non-zero) and the party is not on it: the driver records the pair (state word 1).  Nothing else changes while the automatic return save
   of this ending runs (found natively: moving the party before the save made the native writer fail).
2. **Departure.**  Once that automatic return save has ended **successfully** (its lease frame, ``campaign_mission_return_autosave``, equals the live handoff
   record and its state is 3; a failed or timed out save, state 4, makes the driver give up and leave the normal map), the map is idle (no busy flag, no child
   modal, no message window), the party still stands where it stood when the driver armed (a player who started to travel during the wait is never moved:
   the driver gives up), the launcher has published that save (Sol review 1, F5: the **publication receipt** ``campaign_mission_return_checkpoint.RECEIPT_PATH``,
   read at most four times a second through the game's own file calls as the autosave reads its request, is exactly the live lease frame, 64 bytes; no file,
   a file of another request or a refused or failed publication never departs) and at most 60 s have passed since arming: the party's map position moves onto the target marker (as ``Goto`` did: no travel, no
   random encounter) and the tick calls the stock own-marker entry ``0x6ba580`` once, which selects the marker under the party and calls the stock destination
   selection ``0x6b6580(path, mode 1)`` with the return address the story admission (``campaign_story_m1015_return``: ``MARKER_RETURN``) and the departure
   notice (DEPART / ACK, ``campaign_departure_notice``) already accept.  The checkpoint therefore holds the party on the SOURCE marker, the destination marker
   is open, and a click on it continues the campaign without the driver (the ordinary map travel).
3. A refusal of that admission leaves the normal map and its message; the driver does not try again for this World (state 2).  A Load never fires it (the save
   state of a new process is 0).  A new World or the map leaving its scope clears the state.

State words (``D = BLOCK + 0x700``, 0x40 bytes of the Alpha 5 state block): +0 state, +4 World, +8 GetTickCount at the position step, +12 arm steps, +16 target
location, +20 departure attempts, +24 refused for a closed marker, +28 gave up after the bound.  +32..+39 is the zeroed point passed to ``0x6ba580`` (never written), +40/+44 hold the target's x/z as floats,
+48 GetTickCount of the last receipt read (0 at arming), +52/+56 the party's map position (x, z as floats) when the driver armed, +60 receipt reads.
"""
import struct

from tools import campaign_alpha5_state as alpha5
from tools import campaign_bunker_handoff as handoff
from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_hotfix_layer as hotfix
from tools import campaign_map_autosave as autosave
from tools import campaign_map_transition as maps
from tools import campaign_mission_return_autosave as returned
from tools import campaign_mission_return_checkpoint as published
from tools.campaign_session_lifecycle import offset

COOP, CONTEXT, WORLD, GAME, CAMPAIGN, POPUP = 0x948000, 0xd02000, 0x8bc564, 0x8bc384, 0x8bdd2c, 0x8bc494
A, B, C = maps.DATA, handoff.DATA, autosave.STATE         # map objects, the ending's handoff record, the automatic save's state and lease frame
SAVED = C + 32
D = alpha5.BLOCK + 0x700
TICK = 0x6ba780                                           # the map's tick (mov al,[0x8bdfaa] ... displaced by the earlier layers)
TICK_BYTES = 5
ENTER = 0x6ba580                                          # the stock own-marker entry (thiscall on the map child, one argument)
COMPLETED = 0x6a85d0                                      # campaign: is the name String in the completed list (thiscall, one argument)
READABLE = 0x15a286e
GET_TICK = 0x7fc14c
BOUND_MS = 60000
POLL_MS = 250                                             # the publication receipt is read at most this often (four times a second)
RECEIPT_PATH = published.RECEIPT_PATH
# location names (the vector's own, ``loc+0x1c``): a visited location's file (``loc+0x20``) is replaced by its cached World ("user/$$current$$/missionNN.sav"),
# so the source mission is identified by NAME; ``mission_name_19`` Cheyenne Mountain (mission24), ``_20`` Vault 0 (mission25), ``_21`` the Calculator (mission26)
PAIRS = (('mission_name_19', 'mission_name_20'),    # M19 -> M20 (Vault 0, first map)
         ('mission_name_20', 'mission_name_21'))    # M20 -> the Calculator
ENDED = (24, 25)                                          # the live story number of each pair's source
STORY = 0x1540f64                                         # ``campaign_story_departure.STORY``
LENGTH = 15
HOOK_SPANS = ((TICK, TICK_BYTES),)
MAGIC = struct.unpack('<2I', returned.MAGIC)


def wide(text):
    return ','.join(str(b) for b in (text + '\0').encode('utf-16-le'))


def verify(raw):
    at = offset(raw, TICK, TICK_BYTES)
    if raw[at] != 0xe9:
        raise ValueError('Exact earlier map tick route required')
    prior = hotfix.jump_target(raw, TICK)
    alpha5.verify_free(raw, D, 0x40)
    if any(len(path) != LENGTH for pair in PAIRS for path in pair):
        raise ValueError('Original location name length required')
    return prior


def source(prior, pairs=PAIRS):
    table = ''.join(f' .long source_{i}\n .long target_{i}\n .long {ENDED[i]}\n' for i in range(len(pairs)))
    strings = ''.join(f'source_{i}: .byte {wide(a)}\ntarget_{i}: .byte {wide(b)}\n' for i, (a, b) in enumerate(pairs))
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global tick
.equ D,{D:#x}
.equ A,{A:#x}
.equ B,{B:#x}
.equ C,{C:#x}
.equ S,{SAVED:#x}
tick:
 pushfd
 pushad
 mov ebp,esp
 sub esp,544
 and esp,-16
 fxsave [esp]
 fninit
 fldcw [esp]
 cld
 mov esi,[ebp+24]
 call guarded
 fxrstor [esp]
 mov esp,ebp
 popad
 popfd
 jmp {prior:#x}

# The tick's own ECX is not used: the live map child is the one the map objects name (``[A+16]``, the object the autosave scope proves).  Every register but EBP (the tick's frame) is free.
guarded:
 push ebp
 call work
 pop ebp
 ret

work:
 cmp dword ptr [{COOP:#x}],1
 jne reset
 cmp dword ptr [{CONTEXT:#x}],2
 jb reset
 cmp dword ptr [{CONTEXT:#x}],3
 ja reset
 cmp dword ptr [A],2
 jne reset
 cmp dword ptr [A+4],1
 jne reset
 mov esi,[A+16]
 mov eax,[A+12]
 test eax,eax
 jz reset
 test esi,esi
 jz reset
 mov edx,0x1f5
 call {READABLE:#x}
 test eax,eax
 jz reset
 mov eax,[A+12]
 cmp dword ptr [eax],0x82d2a8
 jne reset
 mov eax,esi
 mov edx,0x120
 call {READABLE:#x}
 test eax,eax
 jz reset
 cmp dword ptr [esi],0x82db04
 jne reset
 mov eax,[A+12]
 cmp [esi+0x14],eax
 jne reset
 mov eax,[{GAME:#x}]
 test eax,eax
 jz reset
 mov ebx,[eax+0xfe]
 test ebx,ebx
 jz reset
 cmp dword ptr [ebx+0x248],0
 je out
 cmp byte ptr [ebx+0x10b],1
 jne out
 mov eax,[{WORLD:#x}]
 test eax,eax
 jz out
 cmp eax,[D+4]
 je bound
 mov [D+4],eax
 mov dword ptr [D],0
bound:
 cmp dword ptr [D],2
 jae out
 mov edi,[{CAMPAIGN:#x}]
 test edi,edi
 jz out
 cmp dword ptr [D],1
 je waiting
 call find_pair
 test eax,eax
 jz out
 mov [D+16],eax
 inc dword ptr [D+12]
 call dword ptr [{GET_TICK:#x}]
 mov [D+8],eax
 mov dword ptr [D+48],0
 mov dword ptr [D+60],0
 mov eax,[edi+0xa5]
 mov [D+52],eax
 mov eax,[edi+0xa9]
 mov [D+56],eax
 mov dword ptr [D],1
 ret
waiting:
 call dword ptr [{GET_TICK:#x}]
 sub eax,[D+8]
 cmp eax,{BOUND_MS}
 ja give_up
 cmp dword ptr [C],4
 je give_up
 # the party is where it stood when the driver armed, else a player has started to travel: never move it
 mov eax,[edi+0xa5]
 cmp eax,[D+52]
 jne give_up
 mov eax,[edi+0xa9]
 cmp eax,[D+56]
 jne give_up
 cmp dword ptr [C],3
 jne out
saved:
 cmp dword ptr [S],{MAGIC[0]:#x}
 jne out
 cmp dword ptr [S+4],{MAGIC[1]:#x}
 jne out
 mov eax,[{CONTEXT:#x}]
 cmp eax,[S+20]
 jne out
 mov eax,[B+4]
 test eax,eax
 jz out
 cmp eax,[S+24]
 jne out
 cmp eax,[{WORLD:#x}]
 jne out
 mov eax,[B+8]
 cmp eax,[S+28]
 jne out
 cmp eax,[{GAME:#x}]
 jne out
 mov eax,[B+12]
 cmp eax,[S+32]
 jne out
 mov eax,[B+64]
 cmp eax,[S+36]
 jne out
 mov eax,[B+20]
 cmp eax,[S+40]
 jne out
 mov eax,[A+12]
 cmp byte ptr [eax+0x102],0
 jne out
 cmp byte ptr [esi+0x101],0
 jne out
 cmp dword ptr [esi+0x11a],0
 jne out
 cmp dword ptr [{POPUP:#x}],0
 jne out
 # the launcher has published the save: read its receipt (at most four times a second)
 call dword ptr [{GET_TICK:#x}]
 mov edx,eax
 sub eax,[D+48]
 cmp eax,{POLL_MS}
 jb out
 mov [D+48],edx
 inc dword ptr [D+60]
 call receipt
 test eax,eax
 jz out
 mov ebp,[D+16]
 mov ecx,[edi+0x1cd]
 mov edx,[edi+0x1d1]
 cmp ebp,ecx
 jb give_up
 cmp ebp,edx
 jae give_up
 mov eax,[ebp+0x24]
 test eax,eax
 jnz attempt
 inc dword ptr [D+24]
 jmp give_up
attempt:
 fild dword ptr [ebp+4]
 fstp dword ptr [edi+0xa5]
 fild dword ptr [ebp+8]
 fstp dword ptr [edi+0xa9]
 mov dword ptr [D],2
 inc dword ptr [D+20]
 push D+32
 mov ecx,esi
 call {ENTER:#x}
 ret
give_up:
 mov dword ptr [D],2
 inc dword ptr [D+28]
 ret
reset:
 mov dword ptr [D],0
 mov dword ptr [D+4],0
out:
 ret

# EAX = 1 when the file ``receipt_path`` holds exactly the live lease frame (S, 64 bytes), else 0.  The read is the autosave's request read
# (CreateFileA, ReadFile of one byte more than the frame, CloseHandle): a missing, shorter or longer file or any other content is no receipt.
# ESI, EDI and EBP are kept.
receipt:
 push esi
 push edi
 push ebp
 push ebx
 sub esp,96
 mov ebp,esp
 push 0
 push 0x80
 push 3
 push 0
 push 5
 push 0x80000000
 push offset receipt_path
 call dword ptr [0x7fc118]
 cmp eax,-1
 je receipt_no
 mov esi,eax
 mov dword ptr [ebp+80],0
 push 0
 lea eax,[ebp+80]
 push eax
 push {returned.FRAME.size + 1}
 push ebp
 push esi
 call dword ptr [0x7fc0e4]
 mov ebx,eax
 push esi
 call dword ptr [0x7fc178]
 test eax,eax
 jz receipt_no
 test ebx,ebx
 jz receipt_no
 cmp dword ptr [ebp+80],{returned.FRAME.size}
 jne receipt_no
 mov esi,ebp
 mov edi,S
 mov ecx,{returned.FRAME.size // 4}
 cld
 repe cmpsd
 jne receipt_no
 mov eax,1
 jmp receipt_out
receipt_no:
 xor eax,eax
receipt_out:
 add esp,96
 pop ebx
 pop ebp
 pop edi
 pop esi
 ret

# EDI = the campaign manager.  EAX = the target location of the first pair that is due, else 0.
find_pair:
 cmp dword ptr [{CONTEXT:#x}],3
 jne no_pair
 mov ebx,offset pairs
next_pair:
 cmp ebx,offset pairs_end
 jae no_pair
 mov eax,[ebx+8]
 cmp eax,[{STORY:#x}]
 jne skip_pair
 mov edx,[ebx+4]
 call locate
 test eax,eax
 jz skip_pair
 mov ebp,eax
 cmp dword ptr [ebp+0x24],0
 je skip_pair
 lea eax,[ebp+0x1c]
 call completed
 test al,al
 jnz skip_pair
 mov edx,[ebx]
 call locate
 test eax,eax
 jz skip_pair
 lea eax,[eax+0x1c]
 call completed
 test al,al
 jz skip_pair
 fild dword ptr [ebp+4]
 fstp dword ptr [D+40]
 fild dword ptr [ebp+8]
 fstp dword ptr [D+44]
 mov eax,[D+40]
 cmp eax,[edi+0xa5]
 jne found_pair
 mov eax,[D+44]
 cmp eax,[edi+0xa9]
 je skip_pair
found_pair:
 mov eax,ebp
 ret
skip_pair:
 add ebx,12
 jmp next_pair
no_pair:
 xor eax,eax
 ret

# EAX = the address of a location's name String; AL = 1 when it is in the campaign's completed list (stock, thiscall, one argument).
completed:
 push edx
 push eax
 mov ecx,edi
 call {COMPLETED:#x}
 pop edx
 ret

# EDI = the campaign manager, EDX = a wide location name of {LENGTH} characters.  EAX = the location with that name, else 0.
locate:
 push esi
 push ebx
 push ebp
 mov ebx,[edi+0x1cd]
 mov ebp,[edi+0x1d1]
 test ebx,ebx
 jz locate_none
locate_next:
 cmp ebx,ebp
 jae locate_none
 mov esi,[ebx+0x1c]
 test esi,esi
 jz locate_advance
 lea eax,[esi-4]
 push edx
 mov edx,{4 + 2 * (LENGTH + 1)}
 call {READABLE:#x}
 pop edx
 test eax,eax
 jz locate_advance
 cmp dword ptr [esi-4],{LENGTH}
 jne locate_advance
 push edi
 push esi
 mov edi,esi
 mov esi,edx
 mov ecx,{LENGTH + 1}
 repe cmpsw
 pop esi
 pop edi
 je locate_found
locate_advance:
 add ebx,0x2f
 jmp locate_next
locate_found:
 mov eax,ebx
 jmp locate_out
locate_none:
 xor eax,eax
locate_out:
 pop ebp
 pop ebx
 pop esi
 ret

receipt_path: .asciz "{RECEIPT_PATH}"
.balign 4
pairs:
{table}pairs_end:
{strings}'''


def build(address, prior):
    machine, labels = emitter.assemble(source(prior), address, 'tick')
    if len(machine) > hotfix.PAGE:
        raise ValueError('Bounded page exceeded')
    return machine + bytes(hotfix.PAGE - len(machine)), labels


def plan(raw):
    prior = verify(raw)
    machine, labels = build(hotfix.next_page_address(raw), prior)
    return machine, [(TICK, b'\xe9' + hotfix.rel32(TICK, labels['tick']))]


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)
