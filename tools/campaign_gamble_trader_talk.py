"""V1.3 ``campaign_gamble_trader_talk``: a trader who also gambles talks and trades in turns.

In a story mission co-op has no conversation window with a Barter button, so ``campaign_mission_trader`` opens the trade on a click once the
person's line was heard.  A trader who keeps his line (Juan) then trades on every click, and his conversation window, the only place of its
GAMBLE button, is gone until a Load.  In Solo Play it is there every time.

Rule, decided on both games in the tick of the replicated click: where the line heard before would open the trade and the person answers the
original gambling predicate (vtable ``+0x400``), the click talks instead, as with a line not heard yet.  The conversation then leaves the offer
of ``campaign_mission_trader_offer``, which the next click takes: talk, trade, talk, trade.  Everyone who does not gamble trades as before.

The route is the trader layer's own first instruction of "open the trade" (``inc dword ptr [TRADES]``); EBP is the person, EBX its handle and EDX
the line's hash there, and the two ways on are the trader layer's own.  No state.
"""
from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_hotfix_layer as hotfix
from tools import campaign_mission_trader as trader
from tools.campaign_session_lifecycle import offset

TALK, GAMBLES = trader.TALK, 0x400                  # the dispatcher's click line test; the vtable's gambling predicate
COUNTED = b'\xff\x05' + trader.TRADES.to_bytes(4, 'little')
OPENING = COUNTED + b'\x61\x9d\x8b\x6c\x24\x26\xe9'     # inc [TRADES] ; popad ; popfd ; mov ebp,[esp+0x26] ; jmp barter
STORE = b'\x89\x1d' + trader.NPC.to_bytes(4, 'little') + b'\x89\x15' + trader.HASH.to_bytes(4, 'little')   # the pending unit and line


def sites(raw):
    """The trader page's "open the trade" instruction and its "talk, and note the line" way, found through the present route of the click."""
    at = offset(raw, TALK, 1)
    if raw[at] != 0xe9:
        raise ValueError('The mission trader route required')
    offer = hotfix.jump_target(raw, TALK)
    at = offset(raw, offer, 0x100)
    back = raw[at:at + 0x100].find(b'\x61\x9d\xe9')
    if back < 0:
        raise ValueError('The mission trader offer route required')
    talk = hotfix.jump_target(raw, offer + back + 2)
    at = offset(raw, talk, 0x200)
    page = raw[at:at + 0x200]
    for pattern, name in ((OPENING, 'the trade opening'), (STORE, 'the noted line')):
        if page.count(pattern) != 1:
            raise ValueError(f'Exact mission trader page required ({name})')
    return talk + page.index(OPENING), talk + page.index(STORE)


HOOK_SPANS = ((0x174f0e5, 6),)                       # literal (the launcher has no assembler): that instruction in the trader's page


def source(site, store):
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global opening

# ---- "open the trade" (EBP = the person, EBX = its handle, EDX = the line's hash; the trader layer's pushfd and pushad are open) ----
opening:
 mov esi,edx
 mov ecx,ebp
 mov eax,[ecx]
 call dword ptr [eax+{GAMBLES:#x}]
 mov edx,esi
 test al,al
 jnz talk_first
 inc dword ptr [{trader.TRADES:#x}]
 jmp {site + len(COUNTED):#x}
talk_first:
 jmp {store:#x}
'''


def build(address, site, store):
    machine, labels = emitter.assemble(source(site, store), address, 'opening')
    if len(machine) > hotfix.PAGE:
        raise ValueError('Bounded gambling trader page exceeded')
    return machine + bytes(hotfix.PAGE - len(machine)), labels


def plan(raw):
    site, store = sites(raw)
    machine, labels = build(hotfix.next_page_address(raw), site, store)
    return machine, [(site, b'\xe9' + hotfix.rel32(site, labels['opening']) + b'\x90')]


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)
