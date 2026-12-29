"""Alpha 3.1 hotfix 3, layer 13: the loading curtain shows the background of its destination (Bunker, Freeport, Rock Falls, random encounter).

The owner's art set has four backgrounds, but the first working curtain shipped only the Bunker one for every transition.  The curtain page draws
from ONE bitmap pointer (``[D+0x2c]``, the buffer ``ensure`` loaded from ``core/gui/coop-curtain/curtain.bmp``).  This layer chains the page's single
``call draw`` (the paint path, inside the display-frame hook) through ``draw2``: it computes an art index for the transition, loads
``core/gui/coop-curtain/curtain_<index>.bmp`` on first use with the same Win32 calls ``ensure`` uses (CreateFileA, GetFileSize, VirtualAlloc, ReadFile,
CloseHandle, the same 800x600x24 BMP checks) into a per-index slot, and points ``[D+0x2c]`` at it.  Index 0 is the original ``curtain.bmp``; an unknown
destination, a missing file or a bad bitmap fall back to it (a failed slot is remembered as -1 so there is no retry per frame).  Nothing is freed: at most
three more 1.4 MB buffers live for the session.

The index rule (``RULE``) reads the destination words that both roles hold while the curtain is up (Opus report E, ``opus/E_REPORT.md``); the table
``DESTINATIONS`` names the art for each index and is the only thing to extend when more missions get art (``tools/build_curtain_art_destinations.py``
produces the images).  Page words used (all inside the curtain's private RW page, free offsets ``0xc8..0xff``): table ``D+0xd0..0xef`` (8 slots),
original pointer ``D+0xf0``, index last SELECTED for painting ``D+0xf4`` (0 when the original is used; recorded before the GDI call), ``D+0xd0`` (slot 0, never a bitmap slot) = the original ``curtain.bmp`` failed validation.
"""
import struct

from tools import campaign_curtain_art_table as art
from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_hotfix_layer as hotfix
from tools import campaign_loading_curtain as curtain
from tools.campaign_session_lifecycle import offset

D = curtain.DATA
O_BMP = curtain.O_BMP
SLOTS, SLOT_COUNT = D + 0xd0, 8
ORIG, LAST = D + 0xf0, D + 0xf4
BAD_ORIG = SLOTS                                   # slot 0 is never a bitmap slot (index 0 is the original buffer): non-zero = the original curtain.bmp is not usable
CURTAIN_BASE = 0x1632000
DESTINATIONS = art.DESTINATIONS                    # index -> art name; index 0 is curtain.bmp
PATH_TEMPLATE = art.ASSET_DIR + 'curtain_0.bmp'    # the digit is replaced by the index (single digit: at most 8 slots)
DIGIT = PATH_TEMPLATE.index('0', len(art.ASSET_DIR))

# Destination words (Opus report E).  Contexts: 0 M1/nothing, 1 Bunker, 2 Freeport, 3 Rock Falls, 4 encounter (landscape and authored), 5 first mission,
# 6 world-map lobby.  CONTEXT_ART maps a context to an art index; extend it (and DESTINATIONS) for later missions.
CONTEXT_ART = (0, 0, 1, 2, 3, 0, 0, 0)
PROVISIONAL = 3                                    # Guest leaving the world map before its lobby header is rebuilt: most map departures are encounters
J = curtain.J
J_ROLE, J_SOURCE, J_TARGET = J + 4, J + 504, J + 508
COMMITTED = 0x15a3280                              # Host: committed map destination (1 / 2 / 3 / 4), written before the Host's session is retired
LOBBY_STATE, LOBBY_COUNTER, LOBBY_CONTEXT = 0xd0a000, 0xd0a004, 0xd0a03c
DEST, DSTATE, LSEQ, LTICK = D + 0xc8, D + 0xcc, D + 0xf8, D + 0xfc    # chosen art, 1 final / 2 provisional, lobby counter at the raise, raise tick latched
RAISE = D + curtain.O_RAISE
BMP_SIZE = 54 + 800 * 600 * 3                    # 1,440,054
FORCE = D + 0x7c                                   # the curtain's own "repaint now" word

RULE = f''' push ebx
 push ecx
 push edx
 mov eax,[{RAISE:#x}]
 cmp eax,[{LTICK:#x}]
 je di_have
 mov [{LTICK:#x}],eax                          # a new raise: decide once, never flip between two destinations
 mov eax,[{LOBBY_COUNTER:#x}]
 mov [{LSEQ:#x}],eax
 mov ecx,[{J_SOURCE:#x}]
 cmp ecx,1
 je di_map
 cmp ecx,4
 je di_map
 cmp ecx,6
 je di_map
 mov ecx,[{J_TARGET:#x}]                       # leaving a mission: the Bunker (J+508 = 1) on both roles
 jmp di_final
di_map:
 cmp dword ptr [{J_ROLE:#x}],1
 jne di_pending
 mov ecx,[{COMMITTED:#x}]                      # Host: committed destination
di_final:
 xor eax,eax
 cmp ecx,7
 ja di_store
 movzx eax,byte ptr [ctx_art+ecx]
di_store:
 mov [{DEST:#x}],eax
 mov dword ptr [{DSTATE:#x}],1
 jmp di_have
di_pending:
 mov dword ptr [{DEST:#x}],{PROVISIONAL}
 mov dword ptr [{DSTATE:#x}],2
di_have:
 cmp dword ptr [{DSTATE:#x}],2
 jne di_result
 mov eax,[{J:#x}]                              # Guest, provisional: refine once from the destination it learns during the transition
 cmp eax,9
 je di_target
 cmp eax,8
 jne di_result
 cmp dword ptr [{LOBBY_STATE:#x}],2
 jne di_result
 mov eax,[{LOBBY_COUNTER:#x}]
 cmp eax,[{LSEQ:#x}]
 je di_result
 mov ecx,[{LOBBY_CONTEXT:#x}]
 jmp di_refined
di_target:
 mov ecx,[{J_TARGET:#x}]
di_refined:
 xor eax,eax
 cmp ecx,7
 ja di_store2
 movzx eax,byte ptr [ctx_art+ecx]
di_store2:
 mov [{DEST:#x}],eax
 mov dword ptr [{DSTATE:#x}],1
 mov dword ptr [{FORCE:#x}],1
di_result:
 mov eax,[{DEST:#x}]
 pop edx
 pop ecx
 pop ebx
 ret
ctx_art: .byte {', '.join(str(v) for v in CONTEXT_ART)}
'''


def page():
    return curtain.code(CURTAIN_BASE)


def draw_call_sites(machine, symbols):
    """Addresses of every ``e8 rel32`` that calls the curtain's ``draw`` (must be exactly one, in the paint path)."""
    found = []
    for i in range(len(machine) - 5):
        if machine[i] == 0xe8:
            target = CURTAIN_BASE + i + 5 + struct.unpack_from('<i', machine, i + 1)[0]
            if target == symbols['draw']:
                found.append(CURTAIN_BASE + i)
    return found


def verify(raw):
    """Check only what this layer depends on: layers 11 and 12 already patch other bytes of the curtain page, so the page is not compared whole."""
    machine, symbols = page()
    sites = draw_call_sites(machine, symbols)
    if len(sites) != 1:
        raise ValueError('Exactly one call of the curtain draw routine required')
    site = sites[0]
    regions = ((site - 24, 32), (symbols['draw'], 64))      # the paint code around the call, and the start of draw itself
    for address, size in regions:
        at = offset(raw, address, size)
        start = address - CURTAIN_BASE
        if raw[at:at + size] != machine[start:start + size]:
            raise ValueError(f'Exact stock curtain paint/draw bytes required at {address:#x}')
    if not curtain.data_is_unused(raw):                     # D..D+0xfff is zero-fill (.ldxdat): free words 0xc8..0xff by construction
        raise ValueError('The curtain data page must lie in the zero-fill range')
    if not len(DESTINATIONS) <= SLOT_COUNT:
        raise ValueError('At most eight curtain backgrounds')


def source(symbols):
    draw = symbols['draw']
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global draw2,select_art,dest_index,load_art,check_header
draw2:
 call select_art
 pushfd
 cmp dword ptr [{BAD_ORIG:#x}],0
 jne d2_fail
 popfd
 jmp {draw:#x}
d2_fail:                                       # the original curtain.bmp is damaged: report a paint failure, the frame hook then disables the curtain for good
 popfd
 mov eax,1
 ret
# Choose the background for this paint (all registers and flags preserved).
select_art:
 pushfd
 pushad
 cmp dword ptr [{ORIG:#x}],0
 jne sa_have
 mov eax,[{D + O_BMP:#x}]
 mov [{ORIG:#x}],eax
 mov edi,eax                                   # validate what the curtain's own `ensure` loaded (it accepts any size and ignores the read result)
 cmp dword ptr [{D + curtain.O_GOT:#x}],{BMP_SIZE}
 jne sa_bad_orig
 call check_header
 test eax,eax
 jnz sa_have
sa_bad_orig:
 mov dword ptr [{BAD_ORIG:#x}],1
sa_have:
 call dest_index
 mov edi,eax                                   # EDI = requested index (load_art preserves it)
 test eax,eax
 jz sa_orig
 cmp eax,{SLOT_COUNT}
 jae sa_orig
 mov ebx,[{SLOTS:#x}+eax*4]
 cmp ebx,-1
 je sa_orig
 test ebx,ebx
 jnz sa_use
 mov esi,edi
 call load_art
 mov [{SLOTS:#x}+edi*4],eax
 mov ebx,eax
 cmp ebx,-1
 je sa_orig
sa_use:
 mov [{D + O_BMP:#x}],ebx
 mov [{LAST:#x}],edi                           # the index last selected for painting
 jmp sa_done
sa_orig:
 mov eax,[{ORIG:#x}]
 mov [{D + O_BMP:#x}],eax
 mov dword ptr [{LAST:#x}],0
sa_done:
 popad
 popfd
 ret
# EAX = art index for the transition in progress.
dest_index:
{RULE}
# Load curtain_<ESI>.bmp: EAX = VirtualAlloc'ed bitmap, or -1.  Same calls and checks as the curtain's own `ensure`.
load_art:
 push ebp
 mov ebp,esp
 sub esp,72
 push ebx
 push edi
 push esi
 mov edx,esi
 lea edi,[ebp-64]
 mov esi,offset template
 mov ecx,{len(PATH_TEMPLATE) + 1}
 cld
 rep movsb
 add dl,48
 mov [ebp-64+{DIGIT}],dl
 push 0
 push 0
 push 3
 push 0
 push 1
 push 0x80000000
 lea eax,[ebp-64]
 push eax
 call [0x7fc118]
 cmp eax,-1
 je la_fail
 mov ebx,eax
 push 0
 push ebx
 call [0x7fc18c]
 mov esi,eax
 cmp esi,{BMP_SIZE}                             # the shipped files are exactly 800x600x24 with a 54-byte header: a truncated file never gets here
 jne la_fail_close
 push 4
 push 0x3000
 push esi
 push 0
 call [0x7fc090]
 test eax,eax
 jz la_fail_close
 mov edi,eax
 push 0
 push {D + curtain.O_GOT:#x}
 push esi
 push edi
 push ebx
 call [0x7fc0e4]
 mov [ebp-68],eax
 push ebx
 call [0x7fc178]
 cmp dword ptr [ebp-68],0                      # ReadFile must have succeeded and delivered every byte
 je la_fail
 cmp dword ptr [{D + curtain.O_GOT:#x}],esi
 jne la_fail
 call check_header
 test eax,eax
 jz la_fail
 mov eax,edi
 jmp la_done
la_fail_close:
 push ebx
 call [0x7fc178]
la_fail:
 mov eax,-1
la_done:
 pop esi
 pop edi
 pop ebx
 mov esp,ebp
 pop ebp
 ret
# EDI = bitmap buffer: EAX = 1 if the header is the fixed 800x600x24 uncompressed layout `draw` assumes (pixels at +54, no colour table), else 0.
check_header:
 xor eax,eax
 cmp word ptr [edi],0x4d42
 jne ch_done
 cmp dword ptr [edi+10],54                     # pixel data offset
 jne ch_done
 cmp dword ptr [edi+14],40
 jne ch_done
 cmp dword ptr [edi+18],800
 jne ch_done
 cmp dword ptr [edi+22],600
 jne ch_done
 cmp word ptr [edi+26],1                       # planes
 jne ch_done
 cmp word ptr [edi+28],24
 jne ch_done
 cmp dword ptr [edi+30],0                      # BI_RGB
 jne ch_done
 cmp dword ptr [edi+46],0                      # biClrUsed: no colour table that could overlap the pixels
 jne ch_done
 mov eax,1
ch_done:
 ret
template: .asciz "{PATH_TEMPLATE}"
'''


def build(address):
    machine, symbols = page()
    out, labels = emitter.assemble(source(symbols), address, 'draw2')
    if len(out) > hotfix.PAGE:
        raise ValueError('Bounded curtain destination page exceeded')
    return out + bytes(hotfix.PAGE - len(out)), labels


def plan(raw):
    verify(raw)
    machine, symbols = page()
    new, labels = build(hotfix.next_page_address(raw))
    site = draw_call_sites(machine, symbols)[0]
    return new, [(site, b'\xe8' + hotfix.rel32(site, labels['draw2']))]


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)


def computed_spans():
    machine, symbols = page()
    return tuple((site, 5) for site in draw_call_sites(machine, symbols))


# Literal constant (the launcher has no assembler); verified against the derived value in the tests.
HOOK_SPANS = ((0x1632066, 5),)
