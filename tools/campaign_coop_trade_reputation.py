"""V1.3: in co-op trade prices take the main character's reputation into account, as in Solo Play.

The original price of one item (``0x553b40``, ``Actor`` vtable slot ``+0x4ec``: ``buyer->price(seller, item)``) adds a twentieth of the
main character's reputation (``vt+0x350``, -1000 to 1000, so -50 to +50) to the Barter skill of the human side of the trade: the soldier
selling to a person, or the soldier buying from one, whichever soldier that is, the main character included.  Solo Play takes the first
unit of player record 1, dead or alive.  A multiplayer World (``World+0x7c9``) takes nobody (``0x553ef6``), so a co-op campaign's
reputation changed no price.

In co-op the main character is the **protagonist** of the reputation layers (``campaign_coop_reputation``: the ``COOP_Warrior``-tagged
unit, else the original premade, of the Host's or the Guest's squad), taken verbatim from their routine; without one the original single
player rule applies.  Both games evaluate it on their own World, and the reputation they read is kept equal by the simulation that writes
it, so a price is the same number on both (prices are part of the shared trade's state hash).  Every price comes from this one function:
the box totals of the trade window, the merchant's own adjustment of the boxes, and the values a gambling stake is measured with.

Single player and ordinary multiplayer keep their instructions.
"""
from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_hotfix_layer as hotfix
from tools.campaign_reserve_xp import protagonist_routine
from tools.campaign_session_lifecycle import offset

COOP, MULTIPLAYER = 0x948000, 0x7c9
SITE, OLD = 0x553ef6, bytes.fromhex('8a87c9070000')   # mov al,[edi+0x7c9]  (EDI = World)
RESUME = 0x553efc                                      # test al,al ; jne: nobody ; else the single player rule
FOUND = 0x553f28                                       # the main character's handle is at [esp+0x30]
HOOK_SPANS = ((SITE, len(OLD)),)
CONTEXT_BYTES = {
    RESUME: bytes.fromhex('84c0751e3bf5741a'),         # test al,al ; jne 0x553f1e ; cmp esi,ebp ; je 0x553f1e
    0x553f0f: bytes.fromhex('8d4c2430' '55' '51'),     # lea ecx,[esp+0x30] ; push ebp ; push ecx: where the handle goes
    FOUND: bytes.fromhex('8a442413'),                  # mov al,[esp+0x13]
    0x80c520: (0x56cdd0).to_bytes(4, 'little'),        # Actor vt+0x350: the reputation at +0xfed, held to -1000..1000
    0x80c6bc: (0x553b40).to_bytes(4, 'little'),        # Actor vt+0x4ec: this price function
}


def verify(raw):
    for address, expected in ((SITE, OLD), *CONTEXT_BYTES.items()):
        at = offset(raw, address, len(expected))
        if raw[at:at + len(expected)] != expected:
            raise ValueError(f'Exact trade price bytes required at {address:#x}')   # also refuses a second application


def source():
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global trade_reputation

# 0x553ef6.  EDI = World, ESI = player record 1 or 0, EBP = 0; EAX is free.
trade_reputation:
 mov al,byte ptr [edi+{MULTIPLAYER:#x}]
 test al,al
 jz resume
 cmp dword ptr [{COOP:#x}],1
 jne resume
 call rep_protagonist
 test eax,eax
 jz resume                       # AL = 0: the single player rule
 mov dword ptr [esp+0x30],eax
 jmp {FOUND:#x}
resume:
 jmp {RESUME:#x}
''' + protagonist_routine()


def build(address):
    machine, labels = emitter.assemble(source(), address, 'trade_reputation')
    if len(machine) > hotfix.PAGE:
        raise ValueError('Bounded trade reputation page exceeded')
    return machine + bytes(hotfix.PAGE - len(machine)), labels


def plan(raw):
    verify(raw)
    machine, labels = build(hotfix.next_page_address(raw))
    return machine, [(SITE, (b'\xe9' + hotfix.rel32(SITE, labels['trade_reputation'])).ljust(len(OLD), b'\x90'))]


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)
