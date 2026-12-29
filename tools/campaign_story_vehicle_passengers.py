"""Alpha 4 layer: Recruits closes while a soldier is inside a party vehicle.

After the original cleanup the Recruits page requires every soldier to occupy a map box (``placed``, ``0x15f32cb``).  A
passenger has an empty box, so the Host's cleanup was refused and both games stayed on ASSIGNING (native, Beta with the
Hummer: the third soldier checked was the Guest's passenger).

One site: ``0x15f32e0`` ``mov ecx,4 ; lea edx,[esi+0x61]``.  In co-op, a soldier whose vehicle id (``actor+0x193``)
resolves through the registry (index and generation) to a Vehicle owned by controller 1 or 38 skips the box tests and
goes on to the original position test.  Every other soldier is judged exactly as before.  The census still requires the
passenger's box and position to be unchanged by the cleanup.
"""
from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_hotfix_layer as hotfix
from tools.campaign_session_lifecycle import offset

VEHICLE = 0x80db28
COOP, WORLD = 0x948000, 0x8bc564
READABLE = 0x15a286e                               # eax = address, edx = length -> eax != 0 when readable (preserves ecx, edx)
SITE, OLD = 0x15f32e0, bytes.fromhex('b904000000' '8d5661')
BOX_TESTS, POSITION_TEST = 0x15f32e8, 0x15f331a
HOOK_SPANS = ((SITE, len(OLD)),)


def verify(raw):
    at = offset(raw, SITE, len(OLD))
    if raw[at:at + len(OLD)] != OLD:
        raise ValueError(f'Exact soldier placement test required at {SITE:#x}')
    at = offset(raw, READABLE, 8)
    if raw[at:at + 8] != bytes.fromhex('51523d0000010072'):
        raise ValueError('Exact readable helper required')


def source():
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global placed_box
# ESI = the soldier.  EAX, ECX and EDX are free here (both continuations reload them).
placed_box:
 cmp dword ptr [{COOP:#x}],1
 jne boxed
 cmp dword ptr [esi+0x193],0
 je boxed
 mov ecx,[{WORLD:#x}]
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
 mov edx,0x168
 call {READABLE:#x}
 test eax,eax
 jz boxed
 cmp dword ptr [ecx],{VEHICLE:#x}
 jne boxed
 mov eax,[ecx+0x163]
 cmp eax,1
 je passenger
 cmp eax,38
 jne boxed
passenger:
 jmp {POSITION_TEST:#x}
boxed:
 mov ecx,4
 lea edx,[esi+0x61]
 jmp {BOX_TESTS:#x}
'''


def build(address):
    machine, labels = emitter.assemble(source(), address, 'placed_box')
    if len(machine) > hotfix.PAGE:
        raise ValueError('Bounded page exceeded')
    return machine + bytes(hotfix.PAGE - len(machine)), labels


def plan(raw):
    verify(raw)
    machine, labels = build(hotfix.next_page_address(raw))
    return machine, [(SITE, b'\xe9' + hotfix.rel32(SITE, labels['placed_box']) + b'\x90' * (len(OLD) - 5))]


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)
