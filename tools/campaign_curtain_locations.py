"""Alpha 4 layer 58: the loading curtain shows the artwork of the Bunker or mission the party is entering from the map.

Layer 13 chooses the background from the destination session context; every Bunker is context 1, so Beta and Gamma showed
Bunker Alpha's art.  The destination is where the party stands: a location is entered by clicking it with the party on it,
and both games hold the party's world-map position (the Guest's map follows the Host's, layer 9).  This layer re-points
layer 13's ``call select_art``: only while layer 13's final choice is the default background
(``DSTATE`` 1, ``DEST`` 0: a Bunker or an unlisted context, never an encounter, Freeport, Rock Falls or the Guest's
provisional paint) after a map departure (``J+504`` 1, 4 or 6: never a mission's return or a Co-op Load).  The party
position remembered by the frame hook (below) is matched once per raise against the original map locations.  A match loads
``curtain_<key>.bmp`` (installed by the package) with layer 13's own checks and paints it; no match, a missing or bad file,
or an unreadable campaign leave layer 13's choice.  Bunker Alpha keeps the default art.

Private words in the curtain page (zero-fill, unused by earlier layers): ``D+0xf00`` raise decided, ``D+0xf04`` chosen
entry (0 none), ``D+0xf08..`` one bitmap pointer per entry (-1: failed), ``D+0xf40`` bytes read, ``D+0xf44``/``+0xf48`` the remembered
position.
"""
import struct

from tools import campaign_curtain_art_table as art
from tools import campaign_curtain_destination as destination
from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_hotfix_layer as hotfix
from tools import campaign_loading_curtain as curtain
from tools.campaign_session_lifecycle import offset

D = curtain.DATA
O_BMP = curtain.O_BMP
RAISE = D + curtain.O_RAISE
DEST, DSTATE = destination.DEST, destination.DSTATE
MY_RAISE, MY_PICK, SLOTS, GOT = D + 0xf00, D + 0xf04, D + 0xf08, D + 0xf40
SEEN_X, SEEN_Y = D + 0xf44, D + 0xf48               # last real party position (floats)
MINIMUM_BITS = 0x43480000                           # 200.0: original locations are thousands; a reset campaign reads 50
COOP = 0x948000
FRAME = 0x1632000                                   # curtain page frame entry: pushfd ; pushad ; call evaluate
FRAME_SIZE = 7
MANAGER, POSITION = 0x8bdd2c, 0xa5
PROBE = 0x15a286e                                   # eax = address, edx = length -> eax != 0 when readable
BMP_SIZE = destination.BMP_SIZE
REACH = 37                                          # the original mission radius (a Bunker's is 25); boxes stay disjoint
# (art key, party map x, y): the original campaign's location records.
LOCATIONS = (
    ('bunker02', 3791, 1109), ('bunker03', 3967, 1645),
    ('mission04', 3802, 1292), ('mission05', 3978, 1190), ('mission06', 3672, 1458),
    ('mission07', 3820, 1678), ('mission09', 3890, 1756), ('mission10', 3514, 1803),
)
J_SOURCE = destination.J_SOURCE                     # departure of the current transition: 1 Bunker, 4 encounter, 6 cold map
MAP_SOURCES = (1, 4, 6)
# Literal constant (the launcher has no assembler); verified against layer 13's page in the tests: ``draw2`` starts with
# ``call select_art``.
HOOK_SPANS = ((0x1641000, 5), (FRAME, FRAME_SIZE))


def bits(value):
    """The IEEE single bit pattern of a positive coordinate (compared as an integer in the page)."""
    return struct.unpack('<I', struct.pack('<f', float(value)))[0]


def paths():
    return tuple(art.alpha4_asset(key) for key, _, _ in LOCATIONS)


def source(select, check, evaluate, back):
    departures = (f' mov eax,[{J_SOURCE:#x}]\n'
                  + ''.join(f' cmp eax,{value}\n je departed\n' for value in MAP_SOURCES)
                  + ' jmp done\ndeparted:\n')
    entries = ''.join(f' .long {bits(x - REACH)}, {bits(x + REACH + 1) - 1}, {bits(y - REACH)}, {bits(y + REACH + 1) - 1}\n'
                      for _, x, y in LOCATIONS)
    table = ''.join(f' .long offset path_{index}\n' for index in range(len(LOCATIONS)))
    names = ''.join(f'path_{index}: .asciz "{path}"\n' for index, path in enumerate(paths()))
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global select_location,locate,load_art
# Called where layer 13 called select_art: every register and the flags are preserved.
select_location:
 call {select:#x}
 pushfd
 pushad
 cld
{departures} cmp dword ptr [{DSTATE:#x}],1
 jne done
 cmp dword ptr [{DEST:#x}],0
 jne done
 mov eax,[{RAISE:#x}]
 cmp eax,[{MY_RAISE:#x}]
 je decided
 mov [{MY_RAISE:#x}],eax
 call locate
 mov [{MY_PICK:#x}],eax
decided:
 mov edi,[{MY_PICK:#x}]
 test edi,edi
 jz done
 cmp edi,{len(LOCATIONS)}
 ja done
 mov ebx,[{SLOTS - 4:#x}+edi*4]
 cmp ebx,-1
 je done
 test ebx,ebx
 jnz use
 mov esi,dword ptr [edi*4+path_table-4]
 push edi                                      # load_art uses EDI for the buffer
 call load_art
 pop edi
 mov [{SLOTS - 4:#x}+edi*4],eax
 mov ebx,eax
 cmp ebx,-1
 je done
use:
 mov [{D + O_BMP:#x}],ebx
done:
 popad
 popfd
 ret

# The curtain's frame entry (every displayed frame), re-pointed here: in co-op remember the last real world-map
# position, then run the displaced instructions.  The Guest's campaign is reset to the default point (50, 50) before its
# curtain first paints (native), so a location is matched against this remembered point.
.global track,record
track:
 pushfd
 pushad
 call record
 popad
 popfd
 pushfd
 pushad
 call {evaluate:#x}
 jmp {back:#x}

record:
 cmp dword ptr [{COOP:#x}],1
 jne record_done
 mov eax,[{MANAGER:#x}]
 test eax,eax
 jz record_done
 add eax,{POSITION:#x}
 mov ebx,eax
 mov edx,8
 call {PROBE:#x}
 test eax,eax
 jz record_done
 # Positive floats order like their bit patterns (a negative one reads as a negative integer): no FPU or SSE use.
 cmp dword ptr [ebx],{MINIMUM_BITS}
 jl record_done
 mov eax,[ebx]
 mov [{SEEN_X:#x}],eax
 mov eax,[ebx+4]
 mov [{SEEN_Y:#x}],eax
record_done:
 ret

# EAX = 1-based location entry under the remembered party position, or 0.
locate:
 mov ecx,[{SEEN_X:#x}]
 mov edx,[{SEEN_Y:#x}]
 mov esi,offset boxes
 mov eax,1
next_box:
 cmp ecx,[esi]
 jl skip
 cmp ecx,[esi+4]
 jg skip
 cmp edx,[esi+8]
 jl skip
 cmp edx,[esi+12]
 jg skip
 ret
skip:
 add esi,16
 inc eax
 cmp eax,{len(LOCATIONS)}
 jbe next_box
none:
 xor eax,eax
 ret

# ESI = path -> EAX = VirtualAlloc'ed 800x600x24 bitmap, or -1.  The same calls and checks as layer 13's loader.
load_art:
 push ebp
 push 0
 push 0
 push 3
 push 0
 push 1
 push 0x80000000
 push esi
 call [0x7fc118]
 cmp eax,-1
 je load_fail
 mov ebx,eax
 push 0
 push ebx
 call [0x7fc18c]
 mov esi,eax
 cmp esi,{BMP_SIZE}
 jne load_close
 push 4
 push 0x3000
 push esi
 push 0
 call [0x7fc090]
 test eax,eax
 jz load_close
 mov edi,eax
 mov dword ptr [{GOT:#x}],0
 push 0
 push {GOT:#x}
 push esi
 push edi
 push ebx
 call [0x7fc0e4]
 mov ebp,eax
 push ebx
 call [0x7fc178]
 test ebp,ebp
 je load_fail
 cmp dword ptr [{GOT:#x}],esi
 jne load_fail
 call {check:#x}
 test eax,eax
 jz load_fail
 mov eax,edi
 pop ebp
 ret
load_close:
 push ebx
 call [0x7fc178]
load_fail:
 mov eax,-1
 pop ebp
 ret
.balign 4
boxes:
{entries}path_table:
{table}{names}'''


def layer13(raw):
    """(call site, select_art, check_header) of layer 13's page, found through its patched draw call and verified byte
    for byte against its source."""
    machine, symbols = destination.page()
    site = destination.draw_call_sites(machine, symbols)[0]
    entry = hotfix.jump_target(raw, site)
    page = entry & ~0xfff
    expected, labels = destination.build(page)
    at = offset(raw, page, hotfix.PAGE)
    if raw[at:at + hotfix.PAGE] != expected or labels['draw2'] != entry:
        raise ValueError('Exact layer 13 curtain destination page required')     # also refuses a second application
    if hotfix.jump_target(raw, entry) != labels['select_art']:
        raise ValueError('Exact layer 13 art selection call required')
    at = offset(raw, FRAME, FRAME_SIZE)
    if raw[at:at + 3] != b'\x9c\x60\xe8':
        raise ValueError('Exact curtain frame entry required')
    evaluate = hotfix.jump_target(raw, FRAME + 2)
    return entry, labels['select_art'], labels['check_header'], evaluate


def build(address, select, check, evaluate):
    machine, labels = emitter.assemble(source(select, check, evaluate, FRAME + FRAME_SIZE), address, 'select_location')
    if len(machine) > hotfix.PAGE:
        raise ValueError('Bounded curtain location page exceeded')
    return machine + bytes(hotfix.PAGE - len(machine)), labels


def plan(raw):
    site, select, check, evaluate = layer13(raw)
    machine, labels = build(hotfix.next_page_address(raw), select, check, evaluate)
    return machine, [(site, b'\xe8' + hotfix.rel32(site, labels['select_location'])),
                     (FRAME, b'\xe9' + hotfix.rel32(FRAME, labels['track']) + b'\x90' * (FRAME_SIZE - 5))]


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)
