"""Release V1: a shared window's waiting game also finishes when the partner's byte already shows the game's own ready value.

One byte (``Client+0x104``) carries the shared close phases 19-27 and the game's own ready value 0-3, and only its latest value is sent.
Phase 26 ("the initiator is finished") is the one step the waiting game needs and cannot ask for again.  After a field trade the finishing
game ends its session one World update after 26, and an older finished story session then publishes 1 (a debrief that opens right after a
conversation publishes 2 or 3 the same way).  The waiting game, at phase 25, then never sees 26 and its 20 s recovery limit ends the whole
session (reproduced 2026-12-19, Springfield).

Phase 25 is only reached after the partner's phase 24 of the same exchange was seen, and messages arrive in order, so a later native value
1-3 can only come after 26.  The waiting game therefore also completes when its own window is closed (``D+184 == 1``) and cleaned
(``D+208 == 2``) and the partner's raw byte ``D+264`` is 1, 2 or 3.  0 and every other phase keep waiting, so a lost partner still ends
within the 20 s limit.  No protocol, save or byte value changes.

The four live ``observer_complete`` entries (one per shared-session record ``D``) start with ``cmp dword [D+196],26; jne`` (9 bytes).  Each
jumps into the one page, which continues at ``site+9`` on the accepted conditions and returns otherwise (the ``jne`` target is a ``ret``).
EAX is free there: the routine returns at once and its caller reloads it.  The other copies of this routine (``0xa44857``, ``0xb44751``,
``0xc447ab``) are not reached and are left alone.
"""
import struct

from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_hotfix_layer as hotfix
from tools.campaign_session_lifecycle import offset

# record D -> its live observer_complete entry
SITES = {0x945000: 0x944840, 0xa45000: 0x155679d, 0xb45000: 0x15bc6b3, 0xc45000: 0x15d96b3}
PHASE, CLOSED, PEER, CLEANED, RAW = 176, 184, 196, 208, 264
LENGTH = 9
HOOK_SPANS = tuple((site, LENGTH) for site in SITES.values())


def old(record, site):
    """``cmp dword [D+196],26 ; jne <ret>``: the exact entry this layer replaces."""
    return b'\x83\x3d' + struct.pack('<I', record + PEER) + b'\x1a\x75\x32'


def verify(raw):
    for record, site in SITES.items():
        expected = {
            site: old(record, site),
            # what runs at site+9: phase := 27 (the accepted completion)
            site + LENGTH: b'\xc7\x05' + struct.pack('<II', record + PHASE, 27),
            # the jne target is a plain return
            site + LENGTH + 0x32: b'\xc3',
        }
        for address, want in expected.items():
            at = offset(raw, address, len(want))
            if raw[at:at + len(want)] != want:
                raise ValueError(f'Exact shared-close observer completion required at {address:#x}')


def source():
    text = '.intel_syntax noprefix\n.section .text,"ax"\n.global ' + ','.join(f'site{n}' for n in range(len(SITES))) + '\n'
    for n, (record, site) in enumerate(SITES.items()):
        text += f'''
site{n}:
 cmp dword ptr [{record + PEER:#x}],26
 je complete{n}
 cmp dword ptr [{record + CLOSED:#x}],1
 jne wait{n}
 cmp dword ptr [{record + CLEANED:#x}],2
 jne wait{n}
 mov eax,dword ptr [{record + RAW:#x}]
 dec eax
 cmp eax,2
 ja wait{n}
complete{n}:
 jmp {site + LENGTH:#x}
wait{n}:
 ret
'''
    return text


def build(address):
    machine, labels = emitter.assemble(source(), address, 'site0')
    if len(machine) > hotfix.PAGE:
        raise ValueError('Bounded trade-completion page exceeded')
    return machine + bytes(hotfix.PAGE - len(machine)), labels


def plan(raw):
    verify(raw)
    machine, labels = build(hotfix.next_page_address(raw))
    patches = [(site, b'\xe9' + hotfix.rel32(site, labels[f'site{n}']) + b'\x90' * (LENGTH - 5))
               for n, site in enumerate(SITES.values())]
    return machine, patches


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)
