"""V1.2: the World Map's terrain picture is released when the campaign database is emptied.

The campaign database (``0x8bdd2c``) owns, at +0x1a5, the terrain picture of ``campaigns/bos.cam``: 2450 x 1292 bytes, one heap block
of 3,165,408 bytes.  Its release routine (``0x69cf60``, reached through ``0x6a1dd0``) frees the tiles and then this picture.  The stock
reset ``0x69c9b0`` stores 0 over the pointer *before* it calls that routine, so the picture is never freed: one more stays in the heap
every time the database is read again (measured natively: one block per return to the World Map, none referenced but the newest).

This layer releases the picture at that store, with the release routine's own call (the object's vtable +4), and then stores 0 as
before.  The picture is a reference counted image (``Image8Pal``, constructed with one reference): the call drops the database's
reference and frees object and pixels only when it was the last, so a holder that took its own reference keeps a live picture.  The constructor calls the reset on memory that was never written, so it now stores 0 there first; it is the only constructor
(``0x69c2c0``).  Nothing else holds the pointer: its readers take it from the database each time and test it for 0, which is also what
they find after a stock reset.
"""
from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_hotfix_layer as hotfix
from tools.campaign_session_lifecycle import offset

PICTURE = 0x1a5
RESET, CLEAR_SITE, CLEAR_OLD = 0x69c9b0, 0x69ca6c, bytes.fromhex('899ea5010000')          # mov [esi+0x1a5],ebx
CONSTRUCT_SITE, CONSTRUCT_OLD = 0x69c5e6, bytes.fromhex('e8c5030000')                     # call 0x69c9b0
HOOK_SPANS = ((CLEAR_SITE, len(CLEAR_OLD)), (CONSTRUCT_SITE, len(CONSTRUCT_OLD)))
CONTEXT = {
    0x69c9cb: bytes.fromhex('8bf1'),                        # the reset: ESI = the database ...
    0x69c9ce: bytes.fromhex('33db'),                        # ... and EBX = 0
    0x69c5df: bytes.fromhex('8bce'),                        # the constructor: ECX = the database
    0x69d0ab: bytes.fromhex('8b86a5010000'),                # the release routine takes the picture ...
    0x69d0bd: bytes.fromhex('8bc8' '3bcf' '740b' '8b11' 'ff5204' '89bea5010000'),     # ... releases it by vtable +4 and stores 0
}


def verify(raw):
    for site, expected in ((CLEAR_SITE, CLEAR_OLD), (CONSTRUCT_SITE, CONSTRUCT_OLD), *CONTEXT.items()):
        at = offset(raw, site, len(expected))
        if raw[at:at + len(expected)] != expected:
            raise ValueError(f'Exact stock bytes required at {site:#x}')


def source():
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global clear,construct
# the reset's store: ESI = the database, EBX = 0.  No register and no flag changes.
clear:
 pushfd
 pushad
 mov ecx,[esi+{PICTURE:#x}]
 test ecx,ecx
 jz released
 mov edx,[ecx]
 call dword ptr [edx+4]
released:
 popad
 popfd
 mov [esi+{PICTURE:#x}],ebx
 ret
# the constructor's call of the reset: ECX = the database, its picture never written yet.
construct:
 mov dword ptr [ecx+{PICTURE:#x}],0
 jmp {RESET:#x}
'''


def build(address):
    machine, labels = emitter.assemble(source(), address, 'clear')
    if len(machine) > hotfix.PAGE:
        raise ValueError('Bounded World Map picture page exceeded')
    return machine + bytes(hotfix.PAGE - len(machine)), labels


def plan(raw):
    verify(raw)
    machine, labels = build(hotfix.next_page_address(raw))
    return machine, [(CLEAR_SITE, b'\xe8' + hotfix.rel32(CLEAR_SITE, labels['clear']) + b'\x90'),
                     (CONSTRUCT_SITE, b'\xe8' + hotfix.rel32(CONSTRUCT_SITE, labels['construct']))]


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)
