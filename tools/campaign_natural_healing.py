"""Alpha 4 layer 51: campaign co-op uses the original single-player natural healing (owner decision 2026-11-28).

Original code (``poc/alpha4/foundation/evidence/clock``, findings sections 2.1 and 3.6).  The World keeps a healing stamp
(``World+0x44d``) beside its date (``World+0x2fb``).  Two branches depend on the World's multiplayer flag (``World+0x7c9``),
which every co-op World carries:

* the tick ``0x4fc840``: when ``date >= stamp + period`` every living actor receives ``(date - stamp) / period`` healing
  periods and ``stamp := date``.  The period is 3 600 000 units in single player and 30 000 in multiplayer (120 times faster);
* the World start ``0x4f2c10``: in multiplayer ``stamp := date``, so time that passed outside the World never heals.  In single
  player the stored stamp is kept, and the first tick heals for the travel time.

Rule: in the co-op campaign mode only (``[0x948000] == 1``) both branches behave as in single player.  Everything else - the
healing formula, its rates, status recovery, the random roll - is the original shared code.  Single player never takes either
branch; competitive multiplayer (any other mode word) runs the original rule.

Needs the corrected campaign clock (layers 49 and 50): the departure copies the World's date AND stamp into the campaign, and
the original load of the next World seeds both from it.
"""
from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_hotfix_layer as hotfix
from tools.campaign_session_lifecycle import offset

PERIOD_SITE, PERIOD_SIZE = 0x4fc856, 6          # mov cl,[esi+0x7c9]   (the tick's "multiplayer period?" input)
PERIOD_CONTINUE = PERIOD_SITE + PERIOD_SIZE     # mov eax,3600000
START_SITE, START_SIZE = 0x4f2c2f, 6            # cmp byte [esi+0x7c9],bl   (World start: "reset the stamp?")
START_STOCK = START_SITE + START_SIZE           # je START_DONE
START_DONE = 0x4f2c4f                           # first instruction after the reset
COOP = 0x948000
# Literal constants (the launcher has no assembler); verified against the layer in the tests.
HOOK_SPANS = ((PERIOD_SITE, PERIOD_SIZE), (START_SITE, START_SIZE))
CONTEXT = (
    # 0x4fc840: paused test ; mov cl,[esi+0x7c9] ; mov eax,3600000 ; ... test cl,cl ; ... je ; mov eax,30000
    (0x4fc840, bytes.fromhex('a087dd8b0083ec1c84c0535556578bf10f85ae0100008a8ec9070000b880ee360033ff8944241c84c9'
                             '897c2420740db830750000')),
    # 0x4f2c1c: ... je START_SITE ; clear date ; cmp [esi+0x7c9],bl ; je START_DONE ; stamp := date
    (0x4f2c21, bytes.fromhex('740c899efb020000899eff020000389ec907000074188b86fb0200008b8eff02000089864d040000'
                             '898e51040000')),
)


def verify(raw):
    for address, expected in CONTEXT:
        at = offset(raw, address, len(expected))
        if raw[at:at + len(expected)] != expected:
            raise ValueError(f'Exact native healing rule required at {address:#x}')          # also refuses a second application


def source():
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global heal_period
heal_period:
 xor cl,cl
 cmp dword ptr ds:[{COOP:#x}],1
 je period_done
 mov cl,byte ptr [esi+0x7c9]
period_done:
 jmp {PERIOD_CONTINUE:#x}
.global heal_start
heal_start:
 cmp dword ptr ds:[{COOP:#x}],1
 je {START_DONE:#x}
 cmp byte ptr [esi+0x7c9],bl
 jmp {START_STOCK:#x}
'''


def build(address):
    machine, labels = emitter.assemble(source(), address, 'heal_period')
    if len(machine) > hotfix.PAGE:
        raise ValueError('Bounded healing page exceeded')
    return machine + bytes(hotfix.PAGE - len(machine)), labels


def plan(raw):
    verify(raw)
    machine, labels = build(hotfix.next_page_address(raw))
    patches = [(site, b'\xe9' + hotfix.rel32(site, labels[name]) + b'\x90' * (size - 5))
               for (site, size), name in zip(HOOK_SPANS, ('heal_period', 'heal_start'))]
    return machine, patches


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)
