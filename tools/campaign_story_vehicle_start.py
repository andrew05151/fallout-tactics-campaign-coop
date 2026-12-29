"""TEST BRANCH layer (story missions): a saved Bunker World with a party vehicle in a player's unit list starts in co-op
(Opus investigation ``poc/alpha4/ALPHA4_OPUS_BUNKER_VEHICLE_REPORT.md``).

Native defect (2026-11-29, ours): returning to Bunker Beta with the Hummer aboard ended both games while loading.  The
Bunker World-start check (``campaign_bunker_xp_cache`` validator, live copy at ``0x155e1ea``) counts a human Player's units
against the delivered Actor rows and requires every node to be an Actor; the engine's list rebuild files the vehicle in its
owner's list (last).  The engine then showed "Failed to start mission" inside loading and faulted, as in blocker FB2.

Rule, for the two human Players only: their own Vehicle nodes (registry object with the node's full id, the Vehicle class
and this Player as owner; all at the end of the list) are not counted against the Actor rows, have no per-Actor record and
are stepped over.  Every other node, every other Player and a list without vehicles are judged exactly as before.
"""
from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_hotfix_layer as hotfix
from tools.campaign_session_lifecycle import offset

DATA = 0xd08000                      # the validator's scratch page
OWN, SEEN = DATA + 0x100, DATA + 0x104       # words nothing else references: own vehicles of this Player, one stepped over
READABLE, INVALID, NODE_NEXT = 0x155e5da, 0x155e5d7, 0x155e59c
ACTOR, VEHICLE, FULL_ID, OWNER = 0x80c1d0, 0x80db28, 0x146, 0x163
VEHICLE_READ = OWNER + 5             # probed bytes: class, full id and owner
# (name, site, original bytes, resume)
SITES = (
    # human Player's unit count (EAX) before it is compared with the delivered rows
    ('count', 0x155e33a, bytes.fromhex('833d3c80d00001'), 0x155e341),
    # after the build pass: record bytes expected for the Player's units
    ('records', 0x155e3bd, bytes.fromhex('8b564f6bd27b'), 0x155e3c3),
    # a node's class check (EAX = the node's object, ECX = its full id, EBX = the Player)
    ('node', 0x155e4c4, bytes.fromhex('ba00110000' 'e80c010000' '85c0' '0f8401010000' 'a12880d000' '8138d0c18000'
                                      '0f85f0000000'), 0x155e4e7),
)
HOOK_SPANS = tuple((site, len(old)) for _, site, old, _ in SITES)


def verify(raw):
    for name, site, old, _ in SITES:
        at = offset(raw, site, len(old))
        if raw[at:at + len(old)] != old:
            raise ValueError(f'Exact Bunker World-start {name} instruction required at {site:#x}')


def source():
    count, records, node = (resume for _, _, _, resume in SITES)
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global count,records,node
# EBX = human Player index, ESI = Player, EBP = World, EAX = its unit count.  Leaves EAX = units minus own vehicles;
# ECX, EDX and EDI are reloaded by the original code that follows.
count:
 mov dword ptr [{OWN:#x}],0
 mov dword ptr [{SEEN:#x}],0
 push eax
 mov ecx,eax
 mov eax,dword ptr [esi+0x4b]
 mov edx,12
 call {READABLE:#x}
 test eax,eax
 jz count_done
 mov edi,dword ptr [esi+0x4b]
 mov edi,dword ptr [edi]
count_node:
 test ecx,ecx
 jz count_done
 cmp edi,dword ptr [esi+0x4b]
 je count_done
 mov eax,edi
 mov edx,12
 call {READABLE:#x}
 test eax,eax
 jz count_done
 mov eax,dword ptr [edi+8]
 shr eax,16
 mov edx,dword ptr [ebp+0x747]
 sub edx,dword ptr [ebp+0x743]
 shr edx,3
 cmp eax,edx
 jae count_next
 mov edx,dword ptr [ebp+0x743]
 lea edx,[edx+eax*8]
 mov ax,word ptr [edi+8]
 cmp word ptr [edx+6],ax
 jne count_next
 mov eax,dword ptr [edx]
 push eax
 mov edx,{VEHICLE_READ:#x}
 call {READABLE:#x}
 pop edx
 test eax,eax
 jz count_next
 cmp dword ptr [edx],{VEHICLE:#x}
 jne count_next
 mov eax,dword ptr [edi+8]
 cmp dword ptr [edx+{FULL_ID:#x}],eax
 jne count_next
 cmp dword ptr [edx+{OWNER:#x}],ebx
 jne count_next
 inc dword ptr [{OWN:#x}]
count_next:
 mov edi,dword ptr [edi]
 dec ecx
 jmp count_node
count_done:
 pop eax
 sub eax,dword ptr [{OWN:#x}]
 cmp dword ptr [0xd0803c],1
 jmp {count:#x}
# a vehicle has no per-Actor record (the native builder steps over it)
records:
 mov edx,dword ptr [esi+0x4f]
 cmp ebx,1
 je records_human
 cmp ebx,38
 jne records_size
records_human:
 sub edx,dword ptr [{OWN:#x}]
records_size:
 imul edx,edx,123
 jmp {records:#x}
node:
 cmp ebx,1
 je node_human
 cmp ebx,38
 jne node_actor
node_human:
 push eax
 mov edx,4
 call {READABLE:#x}
 test eax,eax
 pop eax
 jz {INVALID:#x}
 cmp dword ptr [eax],{VEHICLE:#x}
 jne node_after
 mov edx,{VEHICLE_READ:#x}
 call {READABLE:#x}
 test eax,eax
 mov eax,dword ptr [{DATA + 40:#x}]
 jz {INVALID:#x}
 cmp dword ptr [eax+{FULL_ID:#x}],ecx
 jne {INVALID:#x}
 cmp dword ptr [eax+{OWNER:#x}],ebx
 jne {INVALID:#x}
 mov dword ptr [{SEEN:#x}],1
 jmp {NODE_NEXT:#x}
node_after:
 # vehicles are last: an Actor behind one would take another Actor's record
 cmp dword ptr [{SEEN:#x}],0
 jne {INVALID:#x}
node_actor:
 mov edx,0x1100
 call {READABLE:#x}
 test eax,eax
 jz {INVALID:#x}
 mov eax,dword ptr [{DATA + 40:#x}]
 cmp dword ptr [eax],{ACTOR:#x}
 jne {INVALID:#x}
 jmp {node:#x}
'''


def build(address):
    machine, labels = emitter.assemble(source(), address, 'count')
    if len(machine) > hotfix.PAGE:
        raise ValueError('Bounded Bunker vehicle start page exceeded')
    return machine + bytes(hotfix.PAGE - len(machine)), labels


def plan(raw):
    verify(raw)
    machine, labels = build(hotfix.next_page_address(raw))
    patches = [(site, b'\xe9' + hotfix.rel32(site, labels[name]) + b'\x90' * (len(old) - 5))
               for name, site, old, _ in SITES]
    return machine, patches


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)
