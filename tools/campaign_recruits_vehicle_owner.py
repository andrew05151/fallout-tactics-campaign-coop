"""Alpha 04 hotfix 3 (F1): Recruits steps over a party vehicle whose owner word is the OTHER co-op player.

Stock boarding writes ``Vehicle+0x163`` (owner) from the boarding soldier's controller and never moves the vehicle's node between
controller lists.  The two helpers of ``campaign_story_vehicle_units`` (``own_vehicles``, ``skip_own``) subtracted a list's
trailing Vehicle only when owner == walked controller, so one boarding of the partner's vehicle in a Bunker made the Recruits
census count 3 "soldiers" against 2 cache records: the hire was refused and Done parked the Host
(``poc/alpha4/ALPHA4_HOTFIX3_REPORT.md`` section 5.1, runs op1-op3).

The two comparisons now also match when the owner and the walked controller are both one of the two humans (1 and 38), exactly as
the nine tolerances of ``campaign_story_vehicle_owner`` already do.  Both helpers reach these instructions only in co-op, for a
human controller, after the node, registry, class (and for ``skip_own`` back-link) checks.  No list node, owner word or other
check changes.
"""
from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_hotfix_layer as hotfix
from tools.campaign_session_lifecycle import offset

# (name, site, original compare, object register, walked-controller register); each compare is followed by jne
SITES = (
    ('count', 0x16870ae, bytes.fromhex('398263010000'), 'edx', 'eax'),        # own_vehicles: cmp [edx+0x163],eax
    ('skip', 0x1687156, bytes.fromhex('399363010000'), 'ebx', 'edx'),         # skip_own:     cmp [ebx+0x163],edx
)
CONTEXT = {
    0x16870b4: bytes.fromhex('750743'),                                       # jne counted ; inc ebx
    0x168715c: bytes.fromhex('75075a89fa'),                                   # jne skip_stop ; pop edx ; mov edx,edi
}


def verify(raw):
    for address, expected in tuple((site, old) for _, site, old, _, _ in SITES) + tuple(CONTEXT.items()):
        at = offset(raw, address, len(expected))
        if raw[at:at + len(expected)] != expected:
            raise ValueError(f'Exact Recruits vehicle owner instruction required at {address:#x}')


def source():
    stubs = ''.join(f'''
# ZF = the owner matches the walked controller, or both are one of the two humans; every register is preserved.
{name}:
 push ecx
 mov ecx,dword ptr [{holder}+0x163]
 cmp ecx,{walked}
 je {name}_yes
 cmp ecx,1
 je {name}_walked
 cmp ecx,38
 jne {name}_no
{name}_walked:
 cmp {walked},1
 je {name}_yes
 cmp {walked},38
 jne {name}_no
{name}_yes:
 cmp ecx,ecx
 pop ecx
 ret
{name}_no:
 test esp,esp
 pop ecx
 ret
''' for name, _, _, holder, walked in SITES)
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global count,skip
{stubs}'''


def build(address):
    machine, labels = emitter.assemble(source(), address, SITES[0][0])
    if len(machine) > hotfix.PAGE:
        raise ValueError('Bounded Recruits vehicle owner page exceeded')
    return machine + bytes(hotfix.PAGE - len(machine)), labels


def plan(raw):
    verify(raw)
    machine, labels = build(hotfix.next_page_address(raw))
    return machine, [(site, b'\xe8' + hotfix.rel32(site, labels[name]) + b'\x90') for name, site, _, _, _ in SITES]


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)


# Literal constants (the launcher has no assembler); verified against the layer in the tests.
HOOK_SPANS = ((0x16870ae, 6), (0x1687156, 6))
