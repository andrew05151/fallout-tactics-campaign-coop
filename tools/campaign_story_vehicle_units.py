"""Alpha 4 layer: the Recruits subsystem and the scripted recruit Add
count a human player's SOLDIERS, not its unit-list nodes, when that player owns a Vehicle.

The native list rebuild puts a Vehicle in its owner's unit list (sorted last in a human list); the Bunker code written for
Missions 1-3 reads ``Player+0x4f`` as "soldiers" in four places that are still not vehicle-aware on the story branch
(census: ``../vehicle_census.json``; first listed in the Opus Bunker-vehicle report, section 3):

| site | code | with the Hummer in the list |
|---|---|---|
| ``0x15f2e7a`` | Recruits cleanup: units <= 6, records == units*123, then one Actor per unit | records are Actor-only: refuses |
| ``0x15ef450`` | Recruits cache append: units <= 6, records == units*123 | refuses |
| ``0x15f8435`` | dismissal: units <= 6 before the search | refuses a full squad of six that also has the vehicle |
| ``0x15ff570`` | scripted recruit Add: resolves every node, 0 -> stock Add | the vehicle resolves to 0: falls back to the stock Add |

Two of these walkers (cleanup and append) also require the list to END after the last soldier (the next node must be the
ring's head, with a consistent back link): ``0x15f315a`` and ``0x15ef789``.  Found natively: with only the counts corrected
the hire was still refused one stage later (pair run xi6a).  Their cursor is therefore stepped over the player's own
trailing Vehicles first (``skip_own``: same class, owner, registry and back-link checks as the count).

Each site loads the count once and then walks at most that many nodes from the head.  Because vehicles are last, replacing
the count by "units minus the player's own trailing Vehicles" makes every one of these loops see exactly the soldiers and
never reach a vehicle node; nothing else in those functions changes.  One shared helper does the subtraction:

``own_vehicles`` (ESI = player record) returns in EAX the number of nodes at the END of the list that are Vehicles
(class ``0x80db28``) whose owner word equals this controller, for a human controller (1 or 38) in co-op only; anything
unreadable or unexpected stops the count (the callers then judge the list as before and refuse).  Flags and every other
register are preserved.  The hire path (``0x15f0af4``/``0x15f0b15``) compares the raw count before and after a hire, which is
already consistent with a vehicle present, and is left alone.
"""
from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_hotfix_layer as hotfix
from tools.campaign_session_lifecycle import offset

VEHICLE = 0x80db28
COOP, WORLD = 0x948000, 0x8bc564
READABLE = 0x15a286e                               # eax = address, edx = length -> eax != 0 when readable (preserves ecx, edx)
SITES = (
    # label, site, original bytes, continuation
    ('cleanup', 0x15f2e7a, bytes.fromhex('8b4e4f83f906'), 0x15f2e80),               # mov ecx,[esi+0x4f] ; cmp ecx,6
    ('append', 0x15ef450, bytes.fromhex('8b464f83f806'), 0x15ef456),                # mov eax,[esi+0x4f] ; cmp eax,6
    ('dismiss', 0x15f8435, bytes.fromhex('837a4f060f87d2010000'), 0x15f843f),       # cmp dword ptr [edx+0x4f],6 ; ja refuse
    ('scripted', 0x15ff570, bytes.fromhex('8b484f8b704b'), 0x15ff576),              # mov ecx,[eax+0x4f] ; mov esi,[eax+0x4b]
)
DISMISS_REFUSE = 0x15f8611
# End-of-list checks: label, site, original bytes, continuation
ENDS = (
    ('cleanup_end', 0x15f315a, bytes.fromhex('3b2d9830d100'), 0x15f3160),            # cmp ebp,[sentinel]
    ('append_end', 0x15ef789, bytes.fromhex('a13c2ad100'), 0x15ef78e),               # mov eax,[cursor]
)
CLEANUP_PLAYER, CLEANUP_SENTINEL, CLEANUP_PREVIOUS = 0xd13090, 0xd13098, 0xd1309c
APPEND_PLAYERS, APPEND_PREVIOUS, APPEND_CURSOR = 0xd12a10, 0xd12a38, 0xd12a3c
HOOK_SPANS = tuple((site, len(old)) for _, site, old, _ in SITES + ENDS)


def verify(raw):
    for label, site, old, _ in SITES + ENDS:
        at = offset(raw, site, len(old))
        if raw[at:at + len(old)] != old:
            raise ValueError(f'Exact {label} site required at {site:#x}')
    at = offset(raw, READABLE, 8)
    if raw[at:at + 8] != bytes.fromhex('51523d0000010072'):
        raise ValueError('Exact readable helper required')


def source():
    back = {label: after for label, _, _, after in SITES + ENDS}
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global own_vehicles,skip_own,cleanup,append,dismiss,scripted,cleanup_end,append_end
# EAX = this human controller's own Vehicles at the end of its unit list (ESI = player record).
own_vehicles:
 pushfd
 push ebx
 push ecx
 push edx
 push edi
 xor ebx,ebx
 cmp dword ptr [{COOP:#x}],1
 jne counted
 mov eax,[esi+0x3b]
 cmp eax,1
 je human
 cmp eax,38
 jne counted
human:
 mov ecx,[esi+0x4f]
 cmp ecx,128
 ja counted
 mov edi,[esi+0x4b]
 mov eax,edi
 mov edx,12
 call {READABLE:#x}
 test eax,eax
 jz counted
 mov edi,[edi+4]                               # the last node
node:
 test ecx,ecx
 jz counted
 cmp edi,[esi+0x4b]
 je counted
 mov eax,edi
 mov edx,12
 call {READABLE:#x}
 test eax,eax
 jz counted
 mov eax,[{WORLD:#x}]
 test eax,eax
 jz counted
 movzx edx,word ptr [edi+0xa]
 shl edx,3
 add edx,[eax+0x743]
 add edx,8
 cmp edx,[eax+0x747]
 ja counted
 mov ax,[edi+8]
 cmp [edx-2],ax
 jne counted
 mov edx,[edx-8]
 push edx
 mov eax,edx
 mov edx,0x168
 call {READABLE:#x}
 pop edx
 test eax,eax
 jz counted
 cmp dword ptr [edx],{VEHICLE:#x}
 jne counted
 mov eax,[esi+0x3b]
 cmp [edx+0x163],eax
 jne counted
 inc ebx
 dec ecx
 mov edi,[edi+4]
 jmp node
counted:
 mov eax,ebx
 pop edi
 pop edx
 pop ecx
 pop ebx
 popfd
 ret
# ESI = player record, EAX = a list node, EDX = the node before it: both are moved past this human controller's own
# Vehicles (class, owner, registry slot and generation, back link), at most 128.  Flags and other registers preserved.
skip_own:
 pushfd
 push ebx
 push ecx
 push edi
 mov ecx,128
 cmp dword ptr [{COOP:#x}],1
 jne skipped
 mov ebx,[esi+0x3b]
 cmp ebx,1
 je skip_node
 cmp ebx,38
 jne skipped
skip_node:
 dec ecx
 js skipped
 cmp eax,[esi+0x4b]
 je skipped
 mov edi,eax                                   # candidate node
 push edx
 mov edx,12
 call {READABLE:#x}
 pop edx
 test eax,eax
 mov eax,edi
 jz skipped
 cmp [edi+4],edx
 jne skipped
 mov ebx,[{WORLD:#x}]
 test ebx,ebx
 jz skipped
 push edx
 movzx edx,word ptr [edi+0xa]
 shl edx,3
 add edx,[ebx+0x743]
 add edx,8
 cmp edx,[ebx+0x747]
 ja skip_stop
 mov bx,[edi+8]
 cmp [edx-2],bx
 jne skip_stop
 mov ebx,[edx-8]                               # the object
 mov eax,ebx
 mov edx,0x168
 call {READABLE:#x}
 test eax,eax
 mov eax,edi
 jz skip_stop
 cmp dword ptr [ebx],{VEHICLE:#x}
 jne skip_stop
 mov edx,[esi+0x3b]
 cmp [ebx+0x163],edx
 jne skip_stop
 pop edx
 mov edx,edi                                   # the vehicle node becomes the previous node
 mov eax,[edi]
 jmp skip_node
skip_stop:
 pop edx
skipped:
 pop edi
 pop ecx
 pop ebx
 popfd
 ret
cleanup_end:                                   # EBP = cursor ; refuses unless it is the ring head with a consistent back link
 push eax
 push edx
 push esi
 mov esi,[{CLEANUP_PLAYER:#x}]
 mov eax,ebp
 mov edx,[{CLEANUP_PREVIOUS:#x}]
 call skip_own
 mov ebp,eax
 mov [{CLEANUP_PREVIOUS:#x}],edx
 pop esi
 pop edx
 pop eax
 cmp ebp,[{CLEANUP_SENTINEL:#x}]
 jmp {back['cleanup_end']:#x}
append_end:                                    # EBX = 0 Host / 1 Guest pass
 push edx
 push esi
 mov esi,[ebx*4+{APPEND_PLAYERS:#x}]
 mov eax,[{APPEND_CURSOR:#x}]
 mov edx,[{APPEND_PREVIOUS:#x}]
 call skip_own
 mov [{APPEND_CURSOR:#x}],eax
 mov [{APPEND_PREVIOUS:#x}],edx
 pop esi
 pop edx
 mov eax,[{APPEND_CURSOR:#x}]
 jmp {back['append_end']:#x}
cleanup:                                       # ESI = player: ECX = soldiers ; flags of ``cmp ecx,6``
 push eax
 call own_vehicles
 mov ecx,[esi+0x4f]
 sub ecx,eax
 pop eax
 cmp ecx,6
 jmp {back['cleanup']:#x}
append:                                        # ESI = player: EAX = soldiers ; flags of ``cmp eax,6``
 call own_vehicles
 neg eax
 add eax,[esi+0x4f]
 cmp eax,6
 jmp {back['append']:#x}
dismiss:                                       # EDX = player
 push eax
 push esi
 mov esi,edx
 call own_vehicles
 neg eax
 add eax,[esi+0x4f]
 cmp eax,6
 pop esi
 pop eax
 ja {DISMISS_REFUSE:#x}
 jmp {back['dismiss']:#x}
scripted:                                      # EAX = player: ECX = soldiers, ESI = list head
 push esi
 mov esi,eax
 call own_vehicles
 pushfd                                        # the two displaced instructions leave the flags alone
 mov ecx,[esi+0x4f]
 sub ecx,eax
 popfd
 mov eax,esi
 pop esi
 mov esi,[eax+0x4b]
 jmp {back['scripted']:#x}
'''


def build(address):
    machine, labels = emitter.assemble(source(), address, 'own_vehicles')
    if len(machine) > hotfix.PAGE:
        raise ValueError('Bounded page exceeded')
    return machine + bytes(hotfix.PAGE - len(machine)), labels


def plan(raw):
    verify(raw)
    machine, labels = build(hotfix.next_page_address(raw))
    return machine, [(site, b'\xe9' + hotfix.rel32(site, labels[label]) + b'\x90' * (len(old) - 5))
                     for label, site, old, _ in SITES + ENDS]


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)
