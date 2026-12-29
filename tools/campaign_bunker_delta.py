"""PREPARATION ONLY: the shared Bunker runtime admits Bunker Delta (``bunker04``).

Same method as the accepted Gamma layer (``campaign_bunker_gamma``), applied on top of it.  The accepted pages are unchanged
except for the words this layer re-points:

* layer 52's three selector tables (cache name, original map name, staged path): the entry for ``4``, empty so far, points at
  Delta's literals in this page;
* the two ``call`` instructions of layer 53 (click admission and destination classifier) that Gamma re-pointed to its wrapper
  now call a wrapper here, which asks Gamma's first and then accepts Delta's original map name (a first visit).

The launcher admits the same set (``campaign_alpha4_progression.ADMITTED_BUNKERS``).  Alpha, Beta and Gamma take exactly the
same instructions and data as before; digit 5 (Epsilon) stays refused.
"""
import struct

from tools import campaign_bunker_first_entry as first_entry
from tools import campaign_bunker_gamma as gamma
from tools import campaign_bunker_identity as identity
from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_hotfix_layer as hotfix
from tools.campaign_session_lifecycle import offset

DIGIT = '4'
INDEX = identity.DIGITS.index(DIGIT)
CALLS = (0x166b042, 0x166b05f)                              # literal constants; verified against layer 53 in ``pages``
HOOK_SPANS = ((0x166a0a4 + 4, 4), (0x166a0b8 + 4, 4), (0x166a0cc + 4, 4), (0x166b042, 5), (0x166b05f, 5))


def _page(raw, address, expected, message):
    at = offset(raw, address, hotfix.PAGE)
    if raw[at:at + hotfix.PAGE] != expected:
        raise ValueError(message)


def pages(raw):
    """Byte-verify layer 52's and layer 53's pages as Gamma left them, and Gamma's own page."""
    selector = hotfix.jump_target(raw, identity.COMPARES[0][0])
    page52 = selector & ~0xfff
    machine52, labels52 = identity.build(page52)
    if labels52['sel_sav_edi'] != selector:
        raise ValueError('Exact unchanged Bunker identity page required')
    click = hotfix.jump_target(raw, first_entry.CLICK_SITE)
    page53 = click & ~0xfff
    machine53, labels53 = first_entry.build(page53)
    if labels53['admit_click'] != click:
        raise ValueError('Exact unchanged first Bunker entry page required')
    if any(raw[offset(raw, site, 5)] != 0xe8 for site in CALLS):
        raise ValueError('Both later-Bunker calls of the first entry page required')
    targets = {hotfix.jump_target(raw, site) for site in CALLS}
    if len(targets) != 1:
        raise ValueError('Both later-Bunker calls of the first entry page required')
    wrapper = targets.pop()
    page59 = wrapper & ~0xfff
    machine59, labels59 = gamma.build(page59, labels53['later_bunker'])
    if labels59['later_bunkers'] != wrapper:
        raise ValueError('Exact accepted Bunker Gamma wrapper required')                  # also refuses a second application
    _page(raw, page59, machine59, 'Exact accepted Bunker Gamma page required')
    expected52 = bytearray(machine52)
    for table, literal in zip(gamma.TABLES, ('sav_name', 'mis_name', 'staged_name')):
        struct.pack_into('<I', expected52, labels52[table] - page52 + 4 * gamma.INDEX, labels59[literal])
        if any(expected52[labels52[table] - page52 + 4 * INDEX:][:4]):
            raise ValueError('Delta must still be absent from the identity tables')
    _page(raw, page52, bytes(expected52), 'Bunker identity page as Gamma left it required')
    expected53 = bytearray(machine53)
    for site in CALLS:
        expected53[site - page53:site - page53 + 5] = b'\xe8' + hotfix.rel32(site, wrapper)
    _page(raw, page53, bytes(expected53), 'First Bunker entry page as Gamma left it required')
    return labels52, wrapper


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
 mov edi,offset delta_map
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
{data('sav_name', identity.wide(identity.SAV.format(DIGIT)))}{data('mis_name', identity.wide(identity.MIS.format(DIGIT)))}{data('staged_name', identity.STAGED.format(DIGIT).encode() + bytes(1))}{data('delta_map', name)}'''


def build(address, earlier):
    machine, labels = emitter.assemble(source(earlier), address, 'later_bunkers')
    if len(machine) > hotfix.PAGE:
        raise ValueError('Bounded Bunker Delta page exceeded')
    return machine + bytes(hotfix.PAGE - len(machine)), labels


def plan(raw):
    labels52, wrapper = pages(raw)
    machine, labels = build(hotfix.next_page_address(raw), wrapper)
    patches = [(labels52[table] + 4 * INDEX, struct.pack('<I', labels[literal]))
               for table, literal in zip(gamma.TABLES, ('sav_name', 'mis_name', 'staged_name'))]
    patches += [(site, b'\xe8' + hotfix.rel32(site, labels['later_bunkers'])) for site in CALLS]
    return machine, patches


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)
