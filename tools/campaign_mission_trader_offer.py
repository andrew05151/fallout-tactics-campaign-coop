"""V1.2 ``campaign_mission_trader_offer``: a trader in a story mission whose script changes his line trades between his talks.

``campaign_mission_trader`` lets a click trade when the trader's present line was heard.  That reaches a trader who keeps his line (Juan), but not
one whose script changes it with every talk: Joe (``mission08``) goes on from his conversation to a floating line, Phillip (``mission04``) through two
conversations to a floating line.  In the original both trade from the Barter button of the conversation window, which co-op has only in Bunkers.

Rule, decided on both games in the tick of the replicated click: once the talk of a trader admitted a shared conversation, every further talk with
that unit (conversation or floating line) leaves an offer, and the next click on it takes the offer: it goes to the dispatcher's own barter test, the
way of ``campaign_mission_trader``.  So talk and trade alternate, no line is lost and the trade can be reached again.  A trader who never had a
conversation stays as in the original.

``campaign_mission_trader`` decides what counts (co-op, story contexts 2 and 3, the original barter predicate): this layer runs in front of it and
reads its pending unit at the return from the speech dispatcher.

State ``V12_OFFER`` (64 bytes, not saved, cleared with every new World and by the session reset): seven unit handles, seven words "offer open", the
next entry to take over, trades opened this way.
"""
from tools import campaign_alpha5_state as alpha5
from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_hotfix_layer as hotfix
from tools import campaign_mission_trader as trader
from tools import campaign_v12_shield as shield
from tools.campaign_session_lifecycle import offset

O, STATE_BYTES, ENTRIES = alpha5.V12_OFFER, 0x40, 7
UNITS, OPEN, NEXT, TRADES = O, O + 0x1c, O + 0x38, O + 0x3c
TALK, SPOKEN, BARTER, CALLS = trader.TALK, trader.SPOKEN, trader.BARTER, trader.CALLS
HOOK_SPANS = ((TALK, 9), (SPOKEN, 5)) + tuple((site, 5) for site in CALLS)


def verify(raw):
    """The trader layer's routes are in place; returns where each of them goes."""
    prior = {}
    for site, opcode in ((TALK, 0xe9), (SPOKEN, 0xe9), *((site, 0xe8) for site in CALLS)):
        if raw[offset(raw, site, 5)] != opcode:
            raise ValueError(f'The mission trader route required at {site:#x}')
        prior[site] = hotfix.jump_target(raw, site)
    at = offset(raw, TALK + 5, 4)
    if raw[at:at + 4] != b'\x90' * 4:
        raise ValueError('The mission trader route required at the click line test')
    # both routes enter the trader's own page, which begins with the stock comparison it took over
    at = offset(raw, prior[TALK], 7)
    if raw[at:at + 7] != trader.TALK_OLD[:7] or not prior[TALK] < prior[SPOKEN] < prior[TALK] + hotfix.PAGE:
        raise ValueError('The mission trader page required')
    at = offset(raw, BARTER, len(trader.CONTEXT_BYTES[BARTER]))
    if raw[at:at + len(trader.CONTEXT_BYTES[BARTER])] != trader.CONTEXT_BYTES[BARTER]:
        raise ValueError('Exact barter test required')
    alpha5.verify_free(raw, O, STATE_BYTES)
    return prior


def source(prior):
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global talk, spoken, new_world, new_world_2, reset

# ---- the dispatcher's "has the target a click line" (SI/DI = the target's handle, BL = 0) ----
talk:
 pushfd
 pushad
 cmp [esp+0x84+36],bl
 je talk_prior
 movzx eax,di
 shl eax,16
 mov ax,si
 test eax,eax
 jz talk_prior
 xor ecx,ecx
look:
 cmp [ecx*4+{UNITS:#x}],eax
 je found
 inc ecx
 cmp ecx,{ENTRIES}
 jb look
talk_prior:
 popad
 popfd
 jmp {prior[TALK]:#x}
found:
 cmp dword ptr [ecx*4+{OPEN:#x}],0
 je talk_prior
 mov dword ptr [ecx*4+{OPEN:#x}],0
 inc dword ptr [{TRADES:#x}]
 popad
 popfd
 mov ebp,[esp+0x26]
 jmp {BARTER:#x}

# ---- back from the speech dispatcher, in front of the trader layer, which clears its pending unit ----
spoken:
 pushfd
 pushad
 mov ebx,[{trader.NPC:#x}]
 test ebx,ebx
 jz spoken_out
 xor ecx,ecx
known:
 cmp [ecx*4+{UNITS:#x}],ebx
 je offer
 inc ecx
 cmp ecx,{ENTRIES}
 jb known
 mov eax,[{trader.ARMED:#x}]
 cmp eax,[{trader.COUNT:#x}]
 je spoken_out
 mov ecx,[{NEXT:#x}]
 lea eax,[ecx+1]
 cmp eax,{ENTRIES}
 jb next_ok
 xor eax,eax
next_ok:
 mov [{NEXT:#x}],eax
 mov [ecx*4+{UNITS:#x}],ebx
offer:
 mov dword ptr [ecx*4+{OPEN:#x}],1
spoken_out:
 popad
 popfd
 jmp {prior[SPOKEN]:#x}

clear:
 pushfd
 pushad
 cld
 mov edi,{O:#x}
 mov ecx,{STATE_BYTES // 4}
 xor eax,eax
 rep stosd
 popad
 popfd
 ret
new_world:
 call clear
 jmp {prior[shield.NEW_WORLD]:#x}
new_world_2:
 call clear
 jmp {prior[shield.NEW_WORLD_2]:#x}
reset:
 call clear
 jmp {prior[shield.RESET]:#x}
'''


def build(address, prior):
    machine, labels = emitter.assemble(source(prior), address, 'talk')
    if len(machine) > hotfix.PAGE:
        raise ValueError('Bounded mission trader offer page exceeded')
    return machine + bytes(hotfix.PAGE - len(machine)), labels


def plan(raw):
    prior = verify(raw)
    machine, labels = build(hotfix.next_page_address(raw), prior)

    def route(site, label, length, opcode=b'\xe9'):
        return site, opcode + hotfix.rel32(site, labels[label]) + b'\x90' * (length - 5)

    return machine, [route(TALK, 'talk', 9), route(SPOKEN, 'spoken', 5),
                     route(shield.NEW_WORLD, 'new_world', 5, b'\xe8'), route(shield.NEW_WORLD_2, 'new_world_2', 5, b'\xe8'),
                     route(shield.RESET, 'reset', 5, b'\xe8')]


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)
