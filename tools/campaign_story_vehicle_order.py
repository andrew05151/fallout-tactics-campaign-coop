"""Alpha 4 layer (``poc/alpha4/ALPHA4_OPUS_RECRUIT_VEHICLE_REPORT.md``): a soldier who joins a human unit list
that holds a Vehicle is placed before the Vehicle, as a soldier joining earlier was.

Native defect (2026-11-30, xi7a): with ``campaign_story_vehicle_units`` the Host's native hire adds the recruit, then the
Recruits append commit (stage 65, ``0x15ef036`` -> census ``0x15ef41e``) refuses and the hire page parks in state 14.

Cause (static, emulated): the native unit-list insert ``0x4df940`` keeps a human list ordered by the key ``vt+0x644``
(Actor: ``[actor+0x1f2]``, ``0x570bd0``; Vehicle: the constant ``0x7fffffff``, ``0x58f920``).  A unit whose key is 0 (every
recruit that was never in a human list: the Actor constructor clears it at ``0x56a845``) is not sorted: it is appended at the
end of the ring (``0x4dfa5a`` -> ``0x4e2ab0``) and then numbered "largest key in the list + 2" (``0x4dfab8``-``0x4dfb91``).
With the Hummer in the list that is (a) AFTER the Hummer and (b) ``0x7fffffff + 2 = 0x80000001``, a negative key that is
saved with the soldier (``0x572dbd``) and keeps sending him behind the vehicle at every later list rebuild.  The Recruits
append census requires the new soldier to be the node after the old soldiers and the list to end after it (with the
vehicle prototype: after the trailing own vehicles), so it refuses.

Rule (co-op, human controllers 1 and 38, only when the list holds a unit with the always-last key ``0x7fffffff``): a unit
whose key is not positive first receives "largest key below ``0x7fffffff`` in the list (at least 0) + 2" through its own
``vt+0x640`` setter and then takes the original SORTED insert, which places it before the first unit with a key at least as
large, i.e. before the first Vehicle.  Without such a unit the original append and numbering run unchanged (they give the
same position and key).  Positive keys, Vehicles, NPC and non-human lists and single player are untouched.

One site: ``0x4df9a4`` ``call [edx+0x644] ; test eax,eax ; jle 0x4dfa5a`` (14 bytes).  Registers at the site: ECX = the
unit, EDX = its vtable, EBX = the Player, EBP = 0; the original continues at ``0x4df9b2`` (sorted) or ``0x4dfa5a`` (append)
with only EBX, EBP and the stack live, so the stub preserves those and the stack.
"""
from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_hotfix_layer as hotfix
from tools.campaign_session_lifecycle import offset

COOP, WORLD = 0x948000, 0x8bc564
LAST = 0x7fffffff
SITE, OLD = 0x4df9a4, bytes.fromhex('ff9244060000' '85c0' '0f8ea8000000')
SORTED, APPEND = 0x4df9b2, 0x4dfa5a
HOOK_SPANS = ((SITE, len(OLD)),)


def verify(raw):
    at = offset(raw, SITE, len(OLD))
    if raw[at:at + len(OLD)] != OLD:
        raise ValueError(f'Exact unit-list key test required at {SITE:#x}')


def source():
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global order_key
order_key:
 call dword ptr [edx+0x644]
 test eax,eax
 jg sorted
 cmp dword ptr [{COOP:#x}],1
 jne append
 mov eax,[ebx+0x3b]
 cmp eax,1
 je human
 cmp eax,38
 jne append
human:
 push ecx                                      # [esp+20] the unit being added
 push edx
 push esi
 push edi
 push 0                                        # [esp+4] the list holds an always-last unit
 push 129                                      # [esp]   node bound
 xor edi,edi                                   # largest key below LAST, at least 0
 mov esi,[ebx+0x4b]
 mov esi,[esi]
walk:
 cmp esi,[ebx+0x4b]
 je walked
 dec dword ptr [esp]
 jz unchanged
 mov edx,[{WORLD:#x}]
 movzx ecx,word ptr [esi+0xa]
 mov eax,[edx+0x743]
 lea eax,[eax+ecx*8]
 lea ecx,[eax+8]
 cmp ecx,[edx+0x747]
 ja next
 mov cx,[eax+6]
 cmp cx,[esi+8]
 jne next                                      # stale node: no key (the original walks re-point it themselves)
 mov ecx,[eax]
 test ecx,ecx
 jz next
 mov eax,[ecx]
 call dword ptr [eax+0x644]
 cmp eax,{LAST:#x}
 jne below
 mov dword ptr [esp+4],1
 jmp next
below:
 cmp eax,edi
 jle next
 mov edi,eax
next:
 mov esi,[esi]
 jmp walk
walked:
 cmp dword ptr [esp+4],0
 je unchanged                                  # no Vehicle: the original append gives the same place and key
 cmp edi,0x7ffffff0
 jg unchanged
 add edi,2
 mov ecx,[esp+20]
 mov eax,[ecx]
 push edi
 call dword ptr [eax+0x640]                    # thiscall setter, pops its argument
 add esp,8
 pop edi
 pop esi
 pop edx
 pop ecx
sorted:
 jmp {SORTED:#x}
unchanged:
 add esp,8
 pop edi
 pop esi
 pop edx
 pop ecx
append:
 jmp {APPEND:#x}
'''


def build(address):
    machine, labels = emitter.assemble(source(), address, 'order_key')
    if len(machine) > hotfix.PAGE:
        raise ValueError('Bounded page exceeded')
    return machine + bytes(hotfix.PAGE - len(machine)), labels


def plan(raw):
    verify(raw)
    machine, labels = build(hotfix.next_page_address(raw))
    return machine, [(SITE, b'\xe9' + hotfix.rel32(SITE, labels['order_key']) + b'\x90' * (len(OLD) - 5))]


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)
