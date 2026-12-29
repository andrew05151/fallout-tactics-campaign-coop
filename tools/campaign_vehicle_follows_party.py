"""Alpha 04 Hotfix 4: walking out of a random encounter without the vehicle no longer strands the campaign; the party's
vehicle comes along.

When a map ends, the stock game (``CampaignEnd``, ``0x6a2410``) exports the soldiers to the campaign party, and a
vehicle only if one of them is sitting in it.  Any vehicle still on a random map then makes it save the map as that
vehicle's own file (``vehicle%02d.sav``, with a marker on the world map) *instead of* ``random.sav``.  Co-op carries no
such file: the Host's return was never checkpointed, and every later destination was refused with "Co-op departure is not
ready" until an earlier save was loaded (reproduced on the Wine pair, ``poc/alpha4/ALPHA4_HOTFIX4_REPORT.md`` section V).

On random maps only (campaign mode 2):

* after the soldiers, every vehicle on the map that belongs to the Host or the Guest is exported too, by the same stock
  routine the game itself uses for an empty vehicle (``0x4f668c``).  It travels with the party as after a map that does
  not allow vehicles.  A destroyed vehicle is declined by that routine, as always.
* the map is always saved the ordinary way, also when a vehicle nobody ever used (or a wreck) is still on it.

The one visible difference from single player: a vehicle cannot be abandoned on a random map.  Core missions, special
encounters and Bunkers are unchanged.
"""
from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_hotfix_layer as hotfix
from tools.campaign_session_lifecycle import offset

WORLD = 0x8bc564                  # current World; +0x743/+0x747 bound its 8-byte entity slots (pointer, then serial at +6)
VEHICLE = 0x80db28                # Vehicle vtable
EXPORT = 0x6a31d0                 # thiscall(campaign, &handle), ret 4: one entity to the party list, removed from the map
RANDOM = 2                        # campaign +0x14: 1 core mission, 2 random, 3 special encounter, 4 abandoned vehicle
PARTY = (1, 38)                   # +0x163 Player Index of the Host's and the Guest's units

# Between the soldiers' export and the search for what is left behind: cmp ecx,edi; mov [esp+0x14],ecx; jbe 0x6a2931.
# EBX = World, ECX = slot count, EDI = 0, [ESP+0x20] = campaign.
SITE = 0x6a28dc
OLD = bytes.fromhex('3bcf894c2414764d')
LOOP, AFTER_LOOP = 0x6a28e4, 0x6a2931
# After the search, before "core mission -> save the ordinary way": mov eax,[esi+0x14]; cmp eax,1.  ESI = campaign.
BRANCH_SITE = 0x6a2a0a
BRANCH_OLD = bytes.fromhex('8b461483f801')
BRANCH_NEXT, ORDINARY = 0x6a2a10, 0x6a2f9a


def verify(raw):
    for site, old in ((SITE, OLD), (BRANCH_SITE, BRANCH_OLD)):
        at = offset(raw, site, len(old))
        if raw[at:at + len(old)] != old:
            raise ValueError(f'Exact map ending required at {site:#x}')


def source():
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global take_vehicles, choose_save

take_vehicles:
 pushad
 mov ebp,dword ptr [esp+0x40]
 cmp dword ptr [ebp+0x14],{RANDOM}
 jne taken
 mov esi,1
next_slot:
 mov ebx,dword ptr [{WORLD:#x}]
 mov edx,dword ptr [ebx+0x743]
 mov eax,dword ptr [ebx+0x747]
 sub eax,edx
 sar eax,3
 cmp esi,eax
 jae taken
 mov ecx,dword ptr [edx+esi*8]
 test ecx,ecx
 jz skip
 cmp dword ptr [ecx],{VEHICLE:#x}
 jne skip
 cmp byte ptr [ecx+0x141],0
 jne skip
 cmp dword ptr [ecx+0x163],{PARTY[0]}
 je ours
 cmp dword ptr [ecx+0x163],{PARTY[1]}
 jne skip
ours:
 movzx eax,word ptr [edx+esi*8+6]
 mov edi,esi
 shl edi,16
 or eax,edi
 push eax
 push esp
 mov ecx,ebp
 call {EXPORT:#x}
 add esp,4
skip:
 inc esi
 jmp next_slot
taken:
 popad
 mov ecx,dword ptr [ebx+0x747]
 sub ecx,dword ptr [ebx+0x743]
 sar ecx,3
 cmp ecx,edi
 mov dword ptr [esp+0x14],ecx
 jbe nothing
 jmp {LOOP:#x}
nothing:
 jmp {AFTER_LOOP:#x}

choose_save:
 mov eax,dword ptr [esi+0x14]
 cmp eax,{RANDOM}
 je ordinary
 cmp eax,1
 jmp {BRANCH_NEXT:#x}
ordinary:
 jmp {ORDINARY:#x}
'''


def build(address):
    machine, labels = emitter.assemble(source(), address, 'take_vehicles')
    if len(machine) > hotfix.PAGE:
        raise ValueError('Bounded vehicle page exceeded')
    return machine + bytes(hotfix.PAGE - len(machine)), labels


def plan(raw):
    verify(raw)
    address = hotfix.next_page_address(raw)
    machine, labels = build(address)
    patches = [(site, (b'\xe9' + hotfix.rel32(site, labels[label])).ljust(len(old), b'\x90'))
               for site, old, label in ((SITE, OLD, 'take_vehicles'), (BRANCH_SITE, BRANCH_OLD, 'choose_save'))]
    return machine, patches


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)


# Literal constants (the launcher has no assembler); verified against the layer in the tests.
HOOK_SPANS = ((SITE, len(OLD)), (BRANCH_SITE, len(BRANCH_OLD)))
