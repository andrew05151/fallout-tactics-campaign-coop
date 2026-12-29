"""TEST BRANCH layer (story missions): a party vehicle in a human unit list (Opus ending investigation,
``poc/alpha4/ALPHA4_OPUS_STORY_ENDING_REPORT.md`` sections 3.1 and 3.2).

A. The exit-grid walks (story / Mission 3, and Bunker / Freeport) asked the roster to resolve every node of a player's unit
   list.  The roster steps over a vehicle without registering it, so one vehicle in a list made the exit condition false for
   good.  A node whose registry object is a Vehicle with that full id is now stepped over, as the walk does for any member
   that needs no check; every other node resolves exactly as before.
B. Nine vehicle tolerances required the vehicle's owner to equal the list being walked.  The stock game writes the owner
   from whoever boarded last, so after a Load one player boarding the other's vehicle made roster validation (Save, Done and
   export) refuse.  Owner and walked controller now also match when both are one of the two humans (1 and 38).
"""
from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_hotfix_layer as hotfix
from tools.campaign_session_lifecycle import offset

RESOLVE, READABLE = 0x1554016, 0x15a286e
VEHICLE, FULL_ID = 0x80db28, 0x146
# (name, site, original bytes, the walk's next node)
WALKS = (
    ('walk_story', 0x15db0d7, bytes.fromhex('8b4708e8378ff7ff'), 0x15db0fd),
    ('walk_bunker', 0x15c90d7, bytes.fromhex('8b4708e837aff8ff'), 0x15c90fd),
)
# `cmp [eax+0x163],ebx` (object EAX, walked EBX) and `cmp [edx+0x163],eax` (object EDX, walked EAX); each is followed by jne
OWNER_AX = bytes.fromhex('399863010000')
OWNER_DX = bytes.fromhex('398263010000')
OWNERS = ((0x1672098, OWNER_AX), (0x16721d8, OWNER_AX), (0x167233b, OWNER_DX), (0x16723df, OWNER_DX),
          (0x1672444, OWNER_DX), (0x16724e8, OWNER_DX), (0x167254d, OWNER_DX), (0x16725f1, OWNER_DX),
          (0x167284f, OWNER_DX))
HOOK_SPANS = tuple((site, len(old)) for _, site, old, _ in WALKS) + tuple((site, len(old)) for site, old in OWNERS)


def verify(raw):
    for site, expected in tuple((site, old) for _, site, old, _ in WALKS) + OWNERS:
        at = offset(raw, site, len(expected))
        if raw[at:at + len(expected)] != expected:
            raise ValueError(f'Exact story vehicle instruction required at {site:#x}')


def source():
    walks = ''.join(f'''
# EBP = the World, EDI = the list node; the resolver changes only EAX, so everything else is preserved.
{name}:
 push ecx
 push edx
 mov ecx,dword ptr [edi+8]
 mov eax,ecx
 shr eax,16
 mov edx,dword ptr [ebp+0x747]
 sub edx,dword ptr [ebp+0x743]
 sar edx,3
 cmp eax,edx
 jae {name}_resolve
 mov edx,dword ptr [ebp+0x743]
 mov edx,dword ptr [edx+eax*8]
 mov eax,edx
 push edx
 mov edx,{FULL_ID + 4:#x}
 call {READABLE:#x}
 pop edx
 test eax,eax
 jz {name}_resolve
 cmp dword ptr [edx],{VEHICLE:#x}
 jne {name}_resolve
 cmp dword ptr [edx+{FULL_ID:#x}],ecx
 jne {name}_resolve
 pop edx
 pop ecx
 jmp {following:#x}
{name}_resolve:
 pop edx
 pop ecx
 mov eax,dword ptr [edi+8]
 call {RESOLVE:#x}
 jmp {site + len(old):#x}
''' for name, site, old, following in WALKS)
    owners = ''.join(f'''
# ZF = the owner matches the walked controller, or both are one of the two humans; every register is preserved.
{name}:
 push {scratch}
 mov {scratch},dword ptr [{holder}+0x163]
 cmp {scratch},{walked}
 je {name}_yes
 cmp {scratch},1
 je {name}_walked
 cmp {scratch},38
 jne {name}_no
{name}_walked:
 cmp {walked},1
 je {name}_yes
 cmp {walked},38
 jne {name}_no
{name}_yes:
 cmp {scratch},{scratch}
 pop {scratch}
 ret
{name}_no:
 test esp,esp
 pop {scratch}
 ret
''' for name, holder, walked, scratch in (('owner_ax', 'eax', 'ebx', 'ecx'), ('owner_dx', 'edx', 'eax', 'ecx')))
    names = ','.join(name for name, *_ in WALKS)
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global {names},owner_ax,owner_dx
{walks}{owners}'''


def build(address):
    machine, labels = emitter.assemble(source(), address, WALKS[0][0])
    if len(machine) > hotfix.PAGE:
        raise ValueError('Bounded story vehicle page exceeded')
    return machine + bytes(hotfix.PAGE - len(machine)), labels


def plan(raw):
    verify(raw)
    machine, labels = build(hotfix.next_page_address(raw))
    patches = [(site, b'\xe9' + hotfix.rel32(site, labels[name]) + b'\x90' * (len(old) - 5))
               for name, site, old, _ in WALKS]
    patches += [(site, b'\xe8' + hotfix.rel32(site, labels['owner_ax' if old == OWNER_AX else 'owner_dx']) + b'\x90')
                for site, old in OWNERS]
    return machine, patches


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)
