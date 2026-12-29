"""Alpha 4 layer: a soldier hired again joins the end of the squad like a new one.

A co-op human unit list is kept ordered by each soldier's saved list key (``Actor+0x1f2``).  A candidate who was never in
a squad has key 0 and is appended; one who was dismissed keeps his positive key, so the native hire sorts him into the
middle of the list, where the Recruits append check refuses and the hire screen never finishes (static and emulated
analysis, ``poc/alpha4/ALPHA4_OPUS_RECRUIT_VEHICLE_REPORT.md`` section 6.3).

The native hire's own insert call (``0x4d6fd1``; run by the Host and mirrored by the Guest) now clears the candidate's key
first in co-op, so every hire takes the append path (before a party vehicle, via ``campaign_story_vehicle_order``).
Loading, list rebuilds and assignment keep the saved order; single player is unchanged.
"""
from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_hotfix_layer as hotfix
from tools.campaign_session_lifecycle import offset

COOP, WORLD, ACTOR, KEY = 0x948000, 0x8bc564, 0x80c1d0, 0x1f2
SITE, INSERT = 0x4d6fd1, 0x4df940
OLD = bytes.fromhex('e86a890000')
HOOK_SPANS = ((SITE, len(OLD)),)


def verify(raw):
    at = offset(raw, SITE, len(OLD))
    if raw[at:at + len(OLD)] != OLD:
        raise ValueError('Exact native hire insert call required')


def source():
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global hired
# thiscall passthrough: ECX = the Player, [ESP+4] = the soldier's handle (generation, index).
hired:
 pushfd
 pushad
 cmp dword ptr [{COOP:#x}],1
 jne done
 mov ecx,[{WORLD:#x}]
 test ecx,ecx
 jz done
 movzx edx,word ptr [esp+42]
 mov ebx,[ecx+0x743]
 mov eax,[ecx+0x747]
 sub eax,ebx
 sar eax,3
 cmp edx,eax
 jae done
 lea ebx,[ebx+edx*8]
 mov ax,[esp+40]
 cmp [ebx+6],ax
 jne done
 mov eax,[ebx]
 test eax,eax
 jz done
 cmp dword ptr [eax],{ACTOR:#x}
 jne done
 mov dword ptr [eax+{KEY:#x}],0
done:
 popad
 popfd
 jmp {INSERT:#x}
'''


def build(address):
    machine, labels = emitter.assemble(source(), address, 'hired')
    if len(machine) > hotfix.PAGE:
        raise ValueError('Bounded page exceeded')
    return machine + bytes(hotfix.PAGE - len(machine)), labels


def plan(raw):
    verify(raw)
    machine, labels = build(hotfix.next_page_address(raw))
    return machine, [(SITE, b'\xe8' + hotfix.rel32(SITE, labels['hired']))]


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)
