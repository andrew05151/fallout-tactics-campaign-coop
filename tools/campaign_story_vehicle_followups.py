"""TEST BRANCH layer (story missions): two more places that asked the roster to resolve every node of a player's unit list,
where a party vehicle then stopped everything after it.

A. The second copy of the Bunker exit-grid check (``0x1591000``), which the departure handoff asks again after the map's
   trigger has fired.  Native (2026-11-29): the trigger passed, this copy refused because of the Hummer, and both games fell
   through to the stock mission end (``poc/alpha4/ALPHA4_OPUS_BUNKER_EXIT_VEHICLE_REPORT.md``).
B. The camera recovery for a player without living soldiers (``campaign_bunker_empty_view``): with only a vehicle listed it
   gave up instead of centring on the partner (Sol, vehicle follow-up review).

In both, a node whose registry object is a Vehicle with that full id is stepped over, as in ``campaign_story_vehicle_owner``;
every other node is treated exactly as before.
"""
from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_hotfix_layer as hotfix
from tools.campaign_session_lifecycle import offset

RESOLVE, READABLE = 0x1554016, 0x15a286e
VEHICLE, FULL_ID = 0x80db28, 0x146
# A: `mov eax,[edi+8] ; call resolve` and the walk's next node
WALK_SITE, WALK_OLD, WALK_NEXT = 0x15910ce, bytes.fromhex('8b4708e8402ffcff'), 0x15910f4
# B: `je done` after a failed resolve (ESI = node, EBP = World) and the walk's next node
VIEW_SITE, VIEW_OLD, VIEW_NEXT, VIEW_DONE = 0x15fe2c8, bytes.fromhex('0f84a9010000'), 0x15fe327, 0x15fe477
HOOK_SPANS = ((WALK_SITE, len(WALK_OLD)), (VIEW_SITE, len(VIEW_OLD)))


def verify(raw):
    for site, expected in ((WALK_SITE, WALK_OLD), (VIEW_SITE, VIEW_OLD)):
        at = offset(raw, site, len(expected))
        if raw[at:at + len(expected)] != expected:
            raise ValueError(f'Exact vehicle follow-up instruction required at {site:#x}')


def vehicle_test(name, node, otherwise, following):
    """Jump to ``following`` when the node (register ``node``) is a Vehicle; ECX and EDX are preserved."""
    return f''' push ecx
 push edx
 mov ecx,dword ptr [{node}+8]
 mov eax,ecx
 shr eax,16
 mov edx,dword ptr [ebp+0x747]
 sub edx,dword ptr [ebp+0x743]
 sar edx,3
 cmp eax,edx
 jae {name}_other
 mov edx,dword ptr [ebp+0x743]
 mov edx,dword ptr [edx+eax*8]
 mov eax,edx
 push edx
 mov edx,{FULL_ID + 4:#x}
 call {READABLE:#x}
 pop edx
 test eax,eax
 jz {name}_other
 cmp dword ptr [edx],{VEHICLE:#x}
 jne {name}_other
 cmp dword ptr [edx+{FULL_ID:#x}],ecx
 jne {name}_other
 pop edx
 pop ecx
 jmp {following:#x}
{name}_other:
 pop edx
 pop ecx
{otherwise}'''


def source():
    walk = vehicle_test('walk', 'edi', f''' mov eax,dword ptr [edi+8]
 call {RESOLVE:#x}
 jmp {WALK_SITE + len(WALK_OLD):#x}
''', WALK_NEXT)
    view = vehicle_test('view', 'esi', f' jmp {VIEW_DONE:#x}\n', VIEW_NEXT)
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global walk,view
walk:
{walk}
# reached only when the resolver returned nothing
view:
{view}'''


def build(address):
    machine, labels = emitter.assemble(source(), address, 'walk')
    if len(machine) > hotfix.PAGE:
        raise ValueError('Bounded vehicle follow-up page exceeded')
    return machine + bytes(hotfix.PAGE - len(machine)), labels


def plan(raw):
    verify(raw)
    machine, labels = build(hotfix.next_page_address(raw))
    walk = b'\xe9' + hotfix.rel32(WALK_SITE, labels['walk']) + b'\x90' * (len(WALK_OLD) - 5)
    view = b'\x0f\x84' + (labels['view'] - (VIEW_SITE + 6)).to_bytes(4, 'little', signed=True)    # the same `je`, new target
    return machine, [(WALK_SITE, walk), (VIEW_SITE, view)]


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)
