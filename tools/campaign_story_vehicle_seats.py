"""Alpha 4 layer (Sol review, finding 3): Recruits treats a soldier as aboard only when the vehicle seats that soldier.

``campaign_story_vehicle_passengers`` accepted an unplaced soldier whose vehicle id resolved to a human-owned Vehicle,
without looking at the Vehicle's seats.  The launcher requires the link both ways.  This page makes the same decision and
additionally requires exactly one of the Vehicle's seat handles (driver ``+0x1c5``, gunner ``+0x1cd``, seven seats from
``+0x1d5``: the engine's own occupant walk, ``0x584d10``) to name the soldier (``actor+0x146``).

One site: ``0x15f32e0``, moved from the earlier page to this one.
"""
import struct

from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_hotfix_layer as hotfix
from tools import campaign_story_vehicle_passengers as passengers
from tools.campaign_session_lifecycle import offset

SEATS = (0x1c5, 0x1cd) + tuple(0x1d5 + 4 * i for i in range(7))
HOOK_SPANS = passengers.HOOK_SPANS
P = passengers


def verify(raw):
    at = offset(raw, P.SITE, len(P.OLD))
    piece = raw[at:at + len(P.OLD)]
    if piece[0] != 0xe9 or piece[5:] != b'\x90' * (len(P.OLD) - 5):
        raise ValueError('Exact passenger placement entry required')
    target = P.SITE + 5 + struct.unpack_from('<i', piece, 1)[0]
    if P.build(target & ~(hotfix.PAGE - 1))[1]['placed_box'] != target:
        raise ValueError('Exact passenger placement page required')


def source():
    seats = ''.join(f' cmp dword ptr [ecx+{at:#x}],eax\n jne seat_{at:x}\n inc edx\nseat_{at:x}:\n' for at in SEATS)
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global placed_box
# ESI = the soldier.  EAX, ECX and EDX are free here (both continuations reload them).
placed_box:
 cmp dword ptr [{P.COOP:#x}],1
 jne boxed
 cmp dword ptr [esi+0x193],0
 je boxed
 mov ecx,[{P.WORLD:#x}]
 test ecx,ecx
 jz boxed
 movzx edx,word ptr [esi+0x195]
 shl edx,3
 add edx,[ecx+0x743]
 add edx,8
 cmp edx,[ecx+0x747]
 ja boxed
 mov cx,[esi+0x193]
 cmp [edx-2],cx
 jne boxed
 mov ecx,[edx-8]
 mov eax,ecx
 mov edx,{SEATS[-1] + 4:#x}
 call {P.READABLE:#x}
 test eax,eax
 jz boxed
 cmp dword ptr [ecx],{P.VEHICLE:#x}
 jne boxed
 mov eax,[ecx+0x163]
 cmp eax,1
 je owned
 cmp eax,38
 jne boxed
owned:
 mov eax,[esi+0x146]
 xor edx,edx
{seats} cmp edx,1
 jne boxed
 jmp {P.POSITION_TEST:#x}
boxed:
 mov ecx,4
 lea edx,[esi+0x61]
 jmp {P.BOX_TESTS:#x}
'''


def build(address):
    machine, labels = emitter.assemble(source(), address, 'placed_box')
    if len(machine) > hotfix.PAGE:
        raise ValueError('Bounded page exceeded')
    return machine + bytes(hotfix.PAGE - len(machine)), labels


def plan(raw):
    verify(raw)
    machine, labels = build(hotfix.next_page_address(raw))
    return machine, [(P.SITE, b'\xe9' + hotfix.rel32(P.SITE, labels['placed_box']) + b'\x90' * (len(P.OLD) - 5))]


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)
