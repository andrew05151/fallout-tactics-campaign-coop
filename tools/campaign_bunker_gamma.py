"""Alpha 4 layer 59: the shared Bunker runtime admits Bunker Gamma (``bunker03``).

Layers 52 and 53 admit the Bunkers their pages were built with (Alpha and Beta).  Their pages are accepted and unchanged
except for the words this layer re-points:

* layer 52's three selector tables (cache name, original map name, staged path) are indexed by the Bunker digit; the entry
  for ``3``, empty so far, now points at Gamma's literals in this page;
* layer 53's two ``call later_bunker`` instructions (click admission and destination classifier) call a wrapper here that
  also accepts Gamma's original map name (a first visit).

The launcher admits the same set (``campaign_alpha4_progression.ADMITTED_BUNKERS``).  Alpha and Beta take exactly the same
instructions and data as before; digits 4 and 5 stay refused.
"""
import struct

from tools import campaign_bunker_first_entry as first_entry
from tools import campaign_bunker_identity as identity
from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_hotfix_layer as hotfix
from tools.campaign_session_lifecycle import offset

DIGIT = '3'
INDEX = identity.DIGITS.index(DIGIT)
TABLES = ('sav_table', 'mis_table', 'staged_table')
# Literal constants (the launcher has no assembler); verified against the earlier pages in the tests.
HOOK_SPANS = ((0x166a0a4, 4), (0x166a0b8, 4), (0x166a0cc, 4), (0x166b042, 5), (0x166b05f, 5))


def pages(raw):
    """Locate and byte-verify layer 52's and layer 53's pages through their patched sites."""
    selector = hotfix.jump_target(raw, identity.COMPARES[0][0])
    page52 = selector & ~0xfff
    machine52, labels52 = identity.build(page52)
    at = offset(raw, page52, hotfix.PAGE)
    if raw[at:at + hotfix.PAGE] != machine52 or labels52['sel_sav_edi'] != selector:
        raise ValueError('Exact unchanged Bunker identity page required')            # also refuses a second application
    click = hotfix.jump_target(raw, first_entry.CLICK_SITE)
    page53 = click & ~0xfff
    machine53, labels53 = first_entry.build(page53)
    at = offset(raw, page53, hotfix.PAGE)
    if raw[at:at + hotfix.PAGE] != machine53 or labels53['admit_click'] != click:
        raise ValueError('Exact unchanged first Bunker entry page required')
    calls = []
    for position in range(len(machine53) - 5):
        if machine53[position] == 0xe8:
            target = page53 + position + 5 + struct.unpack_from('<i', machine53, position + 1)[0]
            if target == labels53['later_bunker']:
                calls.append(page53 + position)
    if len(calls) != 2:
        raise ValueError('Both later-Bunker calls of the first entry page required')
    return page52, labels52, labels53, tuple(calls)


def source(earlier):
    name = identity.wide(identity.MIS.format(DIGIT))
    length = len(identity.MIS.format(DIGIT))

    def data(label, blob):
        return f'{label}: .byte ' + ','.join(map(str, blob)) + '\n'

    return f'''.intel_syntax noprefix
.section .text,"ax"
.global later_bunkers
# esi = a native wide string -> eax = 1 for the original map name of an admitted Bunker after Alpha (layer 53's contract:
# every other register and the flags preserved).
later_bunkers:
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
 mov edi,offset gamma_map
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
.global sav_name,mis_name,staged_name
{data('sav_name', identity.wide(identity.SAV.format(DIGIT)))}{data('mis_name', identity.wide(identity.MIS.format(DIGIT)))}{data('staged_name', identity.STAGED.format(DIGIT).encode() + bytes(1))}{data('gamma_map', name)}'''


def build(address, earlier):
    machine, labels = emitter.assemble(source(earlier), address, 'later_bunkers')
    if len(machine) > hotfix.PAGE:
        raise ValueError('Bounded Bunker Gamma page exceeded')
    return machine + bytes(hotfix.PAGE - len(machine)), labels


def plan(raw):
    page52, labels52, labels53, calls = pages(raw)
    machine, labels = build(hotfix.next_page_address(raw), labels53['later_bunker'])
    patches = []
    for table, literal in zip(TABLES, ('sav_name', 'mis_name', 'staged_name')):
        entry = labels52[table] + 4 * INDEX
        at = offset(raw, entry, 4)
        if raw[at:at + 4] != bytes(4):
            raise ValueError('Gamma must still be absent from the identity tables')
        patches.append((entry, struct.pack('<I', labels[literal])))
    patches += [(site, b'\xe8' + hotfix.rel32(site, labels['later_bunkers'])) for site in calls]
    return machine, patches


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)
