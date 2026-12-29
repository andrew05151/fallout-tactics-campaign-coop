"""V1.2: the first entry into Bunker Alpha from the World Map.

The story Mission 1 ends on the World Map without any Bunker, so Bunker Alpha is still named by its original map
(``campaigns/missions/core/bunker01.mis``).  ``campaign_bunker_first_entry`` admits such a first entry for the later
Bunkers only; Alpha was left out because its first entry was the scripted one that followed Mission 1.

Both later-Bunker calls of that layer's page (``0x166b042`` and ``0x166b05f``, ``campaign_bunker_epsilon.CALLS``: the click
admission and the destination classifier, each reached from a World Map click only) now come here: the accepted predicate
(the Bunker Epsilon wrapper) answers first and, when it refuses, Alpha's original map name is accepted as well.  A campaign that has had Alpha names its visited cache there
(``campaign_bunker_load.before_first_bunker``, last clause), so for every existing campaign the answer is unchanged.
"""
from tools import campaign_bunker_epsilon as epsilon
from tools import campaign_bunker_first_entry as first_entry
from tools import campaign_bunker_identity as identity
from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_hotfix_layer as hotfix
from tools import campaign_story_m1620_chain as chain
from tools.campaign_session_lifecycle import offset

CALLS = epsilon.CALLS                       # the two calls of layer 53's page (verified in ``previous``)
HOOK_SPANS = ()                             # inside the accepted pages: the sites are already listed
ALPHA_MAP = identity.MIS.format('1')


def previous(raw):
    """The accepted predicate both calls reach, with its page proved byte for byte (a second application fails here)."""
    if any(raw[offset(raw, site, 5)] != 0xe8 for site in CALLS):
        raise ValueError('Both later-Bunker calls of the first entry page required')
    targets = {hotfix.jump_target(raw, site) for site in CALLS}
    if len(targets) != 1:
        raise ValueError('Both later-Bunker calls of the first entry page required')
    wrapper = targets.pop()
    page = wrapper & ~0xfff
    earlier = chain.recover(raw, page, lambda values: epsilon.build(page, values['earlier'])[0], ('earlier',))['earlier']
    machine, labels = epsilon.build(page, earlier)
    if labels['later_bunkers'] != wrapper:
        raise ValueError('Exact accepted Bunker Epsilon wrapper required')
    chain.exact(raw, page, machine, 'Exact accepted Bunker Epsilon page required')
    return wrapper


def source(earlier):
    length = len(ALPHA_MAP)
    name = ','.join(map(str, identity.wide(ALPHA_MAP)))
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global bunkers
# esi = a native wide string -> eax = 1 for the original map name of an admitted Bunker, Alpha included (layer 53's
# contract: every other register and the flags preserved).
bunkers:
 call {earlier:#x}
 pushfd
 test eax,eax
 jnz answered
 pushad
 cld
 mov ebx,esi
 lea eax,[esi-4]
 mov edx,{4 + 2 * (length + 1):#x}
 call {first_entry.PROBE:#x}
 test eax,eax
 jz refused
 cmp dword ptr [ebx-4],{length}
 jne refused
 mov esi,ebx
 mov edi,offset alpha_map
 mov ecx,{length + 1}
 repe cmpsw
 jne refused
 mov dword ptr [esp+28],1
 jmp compared
refused:
 mov dword ptr [esp+28],0
compared:
 popad
answered:
 popfd
 ret
.balign 2
.global alpha_map
alpha_map: .byte {name}
'''


def build(address, earlier):
    machine, labels = emitter.assemble(source(earlier), address, 'bunkers')
    return chain.padded(machine), labels


def plan(raw):
    wrapper = previous(raw)
    machine, labels = build(hotfix.next_page_address(raw), wrapper)
    return machine, [(site, b'\xe8' + hotfix.rel32(site, labels['bunkers'])) for site in CALLS]


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)
