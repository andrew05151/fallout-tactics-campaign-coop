"""Alpha 4 layer: a shared field barter is refused once the session phase banks are used up, instead of breaking the session
(found while verifying review finding N1; present in ``mb2`` and ``bi3``).

Every shared session has a phase bank: the wire byte is ``epoch * 9 + phase`` (phases 19..27), and the stock session reset
``0x160da86`` moves the epoch ``D+0x100`` on.  The dialogue admission, the direct Bunker barter and the encounter merchants stop at
epoch 25 (``25 * 9 + 27 = 252``); layer 86's field admission had no bound.  At epoch 26 the closing phase 22 is wire value 256 = 0:
the barter opens, neither game accepts the other's close, and the stock 20 s story deadline returns **both games to the main menu**.
Natively on ``mb2`` and on the first N1 candidate (the 27th barter of one loaded session; and on ``mb2`` by a disclosed epoch
fixture).  The epoch returns to 0 with the global runtime reset (New, Join, Load, the automatic transitions).

The one site is layer 86's ``call setup``, directly after its session reset, where the new session's epoch is final.  At
``LIMIT`` or above the call answers "no setup": layer 86's own failure path resets, unbinds and leaves the click refused on both
games alike (nothing opens; no window, no hold).  Field sessions therefore use the epochs below ``LIMIT``, and the reset that
ends the last one still leaves a bank the other presentations can use.  No wrap: a bank is not reused.

Counter ``0xf00480`` (zero-filled scratch): refused admissions.
"""
from tools import campaign_field_barter as field
from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_hotfix_layer as hotfix
from tools.campaign_session_lifecycle import offset

D = field.D
EPOCH, LIMIT = D + 0x100, 25                     # the bound of the other session admissions
REFUSED_COUNT = 0xf00480
FIELD_PAGE = 0x16a6000                           # layer 86
HOOK_SPANS = ()                                  # the site lies inside layer 86's page (the pages are covered as RX tail)


def setup_call(raw):
    """Layer 86's one ``call setup`` of its admission (followed by ``test eax,eax ; jz abort_reset``), and the ``setup`` label."""
    labels = field.build(FIELD_PAGE)[1]
    page = offset(raw, FIELD_PAGE, hotfix.PAGE)
    found = [FIELD_PAGE + m for m in range(hotfix.PAGE - 9) if raw[page + m] == 0xe8
             and FIELD_PAGE + m + 5 + int.from_bytes(raw[page + m + 1:page + m + 5], 'little', signed=True) == labels['setup']
             and raw[page + m + 5:page + m + 7] == b'\x85\xc0']
    if len(found) != 1:
        raise ValueError('Exact layer 86 session setup call required')               # also refuses a second application
    at = offset(raw, field.RESET_D, 6)
    if raw[at:at + 2] != b'\xc7\x05':
        raise ValueError('Exact stock session reset required')
    return found[0], labels['setup']


def source(setup):
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global bounded

# EAX = the initiator handle (passed on); the answer 0 is the stock "no setup" of layer 86's admission
bounded:
 cmp dword ptr [{EPOCH:#x}],{LIMIT}
 jae spent
 jmp {setup:#x}
spent:
 inc dword ptr [{REFUSED_COUNT:#x}]
 xor eax,eax
 ret
'''


def build(address, setup):
    machine, labels = emitter.assemble(source(setup), address, 'bounded')
    if len(machine) > hotfix.PAGE:
        raise ValueError('Bounded phase bank page exceeded')
    return machine + bytes(hotfix.PAGE - len(machine)), labels


def plan(raw):
    site, setup = setup_call(raw)
    machine, labels = build(hotfix.next_page_address(raw), setup)
    return machine, [(site, b'\xe8' + hotfix.rel32(site, labels['bounded']))]


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)
