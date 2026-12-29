"""Alpha 4 layer: a direct Bunker click on a merchant trades through the shared barter session (comprehensive review of ``bi3``, B1).

Original dialogue progression clears some Bunker merchants' click line (Gamma: Hazmat after his first conversation, Tiduk after his third,
the rescued Matriarch after her first).  A later click goes straight to ``Player::barter`` (``0x477240``).  Layer 86 admits that click into the
shared session in story and encounter contexts only; in a Bunker (context 1) it reached the live Bunker gate ``0x1557576``, which can override
the stock owner comparison only for a barter a shared conversation armed.  Every failed test of that gate fell through to the stock comparison,
so the barter window opened on the owning game alone, the World kept running and an Offer changed one game's inventories.

Two corrections:

* **Admission.**  Layer 86's context test also admits context 1 when the Bunker's own record is idle or finished (``0x15569fa``, the test a new
  Bunker conversation makes) and the dialogue epoch is below its original bound.  A conversational barter's "merchant open" call arrives while
  that record is held, so it keeps the established route.  Everything else is layer 86 unchanged: both games admit in the click's tick, the same
  eligibility (a human player's soldier; a living non-player actor with the original barter predicate), the same hold, transaction, Done, and
  FB6's coordinated abort.  The session's context word is already the Bunker's 1, so nothing is borrowed that was not there.
* **No unqualified open.**  In a co-op multiplayer World the live Bunker gate now ends at the function's own refusal epilogue when no shared
  session qualified, instead of the owner comparison.  Single player and the original multiplayer keep the stock comparison.

A Bunker conversation also tests the Client's replicated phase byte against the previous dialogue epoch (setup ``0x155627d``).  A completed
session leaves a byte that passes; a direct barter that FB6 aborted need not, and would refuse every later conversation in this World.  The next
Bunker conversation after a direct admission in the same World therefore uses layer 86's setup, which is the same routine without that
Client-number test.  Both games mark this at the same instruction of the same tick: only where layer 86's admission has bound the session (its
success tail), and the mark is dropped by the global runtime reset and by transitions.

``M`` (``0xf00300``, zero-filled scratch, 64 bytes): +0 World whose next Bunker conversation skips the number test, +4 direct Bunker
admissions that bound the session, +8 unqualified opens refused at the Bunker gate, +12 number tests skipped, +16 context-1 calls left to the
conversational route.
"""
from tools import campaign_field_barter as field
from tools import campaign_field_barter_abort as abort
from tools import campaign_blocking_message_ack as message_ack
from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_hotfix_layer as hotfix
from tools.campaign_session_lifecycle import offset

COOP, CONTEXT, WORLD, MULTIPLAYER, BUNKER = field.COOP, field.CONTEXT, field.WORLD, field.MULTIPLAYER, 1
D, F = field.D, field.F
EPOCH, EPOCH_BOUND = D + 0x100, 0x19             # the dialogue epoch and the bound the Bunker's own record test applies
IDLE = 0x15569fa                                 # the Bunker's "record idle or finished" test: EAX 1 = a new dialogue may start
LIVE_GATE = 0x1557576                            # the live Bunker barter owner gate (reached from the context router through 0xa40d6a)
QUALIFIED, UNQUALIFIED = 0x1557644, 0x155764e    # its success tail and its common failure tail
QUALIFIED_OLD = bytes.fromhex('8944241c' 'ff055c52a400')       # mov [esp+0x1c],eax ; inc dword [0xa4525c]
UNQUALIFIED_OLD = bytes.fromhex('619de9')        # popad ; popfd ; jmp 0x4772d4
COMPARE, REFUSED = 0x4772d4, field.REFUSED       # the stock owner comparison; the function's refusal epilogue
SETUP_CALL = 0x15560e3                           # the Bunker conversation admission's call of the session setup
FIELD_PAGE = abort.FIELD_PAGE
RESET = abort.RESET
M = 0xf00300
WAIVE, ADMITTED, REFUSALS, WAIVED, CONVERSATIONAL = (M + 4 * n for n in range(5))
RECORD_BYTES = 64
# the context test in layer 86's admission: mov eax,[CONTEXT] ; sub eax,2 ; cmp eax,2 ; ja refuse_quiet
CONTEXT_TEST = bytes.fromhex('a100 20d000 83e802 83f802'.replace(' ', ''))
HOOK_SPANS = ((QUALIFIED, 10), (UNQUALIFIED, 7), (SETUP_CALL, 5), (RESET, 5))


def context_test(raw, labels):
    """The one context test inside layer 86's ``admit``: (site, length, continue address, quiet-refusal address)."""
    span = labels['admit_player'] - labels['admit']
    at = offset(raw, labels['admit'], span)
    block = raw[at:at + span]
    found = block.find(CONTEXT_TEST)
    if found < 0 or block.find(CONTEXT_TEST, found + 1) >= 0:
        raise ValueError('Exact layer 86 context test required')                 # also refuses a second application
    site = labels['admit'] + found
    branch = found + len(CONTEXT_TEST)
    if block[branch] == 0x77:                                                    # ja rel8
        length = len(CONTEXT_TEST) + 2
        target = site + length + int.from_bytes(block[branch + 1:branch + 2], 'little', signed=True)
    elif block[branch:branch + 2] == b'\x0f\x87':                                # ja rel32
        length = len(CONTEXT_TEST) + 6
        target = site + length + int.from_bytes(block[branch + 2:branch + 6], 'little', signed=True)
    else:
        raise ValueError('Exact layer 86 context branch required')
    if target != labels['refuse_quiet']:
        raise ValueError('Exact layer 86 quiet refusal required')
    return site, length, site + length, target


def success_tail(raw, labels):
    """The one ``jmp CONTEXT1_GATE`` with which layer 86's admission leaves after it has bound the session."""
    span = labels['abort_reset'] - labels['admit_player']
    at = offset(raw, labels['admit_player'], span)
    found = [labels['admit_player'] + m for m in range(span - 4) if raw[at + m] == 0xe9
             and labels['admit_player'] + m + 5 + int.from_bytes(raw[at + m + 1:at + m + 5], 'little', signed=True) == field.CONTEXT1_GATE]
    if len(found) != 1:
        raise ValueError('Exact layer 86 admission success tail required')
    return found[0]


def verify(raw):
    labels = field.build(FIELD_PAGE)[1]
    context = context_test(raw, labels)
    success = success_tail(raw, labels)
    at = offset(raw, RESET, 5)
    if raw[at] != 0xe8 or hotfix.jump_target(raw, RESET) < 0x1000000:
        raise ValueError('Exact earlier runtime reset call required')
    head = hotfix.jump_target(raw, RESET)
    at = offset(raw, QUALIFIED, len(QUALIFIED_OLD) + 7)
    if raw[at:at + len(QUALIFIED_OLD)] != QUALIFIED_OLD or raw[at + 10:at + 13] != UNQUALIFIED_OLD:
        raise ValueError('Exact live Bunker barter gate tails required')
    if hotfix.jump_target(raw, UNQUALIFIED + 2) != COMPARE:
        raise ValueError('Exact stock owner comparison return required')
    at = offset(raw, SETUP_CALL, 5)
    if raw[at] != 0xe8 or hotfix.jump_target(raw, SETUP_CALL) != field.SETUP:
        raise ValueError('Exact Bunker conversation setup call required')
    for address, expected in ((LIVE_GATE, '8b4b08e8'), (IDLE, '833d0050a40000'), (REFUSED, 'e9')):
        at = offset(raw, address, len(expected) // 2)
        if raw[at:at + len(expected) // 2] != bytes.fromhex(expected):
            raise ValueError(f'Exact Bunker barter seam required at {address:#x}')
    return labels, context, (success, head, message_ack.transition_jump(raw, head))


def source(labels, context, head):
    _, _, proceed, quiet = context
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global context, admitted, qualified, unqualified, setup, reset

# ---- layer 86's context test (inside its pushfd/pushad frame: EDI = the World; EAX is free) ----
context:
 mov eax,[{CONTEXT:#x}]
 cmp eax,{BUNKER}
 je context_bunker
 sub eax,2
 cmp eax,2
 ja context_quiet
 jmp {proceed:#x}
context_bunker:
 mov dword ptr [{F + 36}],0x84
 cmp dword ptr [{EPOCH:#x}],{EPOCH_BOUND}
 jae context_quiet
 call {IDLE:#x}
 cmp eax,1
 jne context_talk
 jmp {proceed:#x}
context_talk:
 inc dword ptr [{CONVERSATIONAL:#x}]
context_quiet:
 jmp {quiet:#x}

# ---- layer 86's success tail (registers restored: EDI = the World).  Only a bound Bunker session arms the one skipped number test ----
admitted:
 pushfd
 cmp dword ptr [{F + 28}],{BUNKER}
 jne admitted_out
 mov [{WAIVE:#x}],edi
 inc dword ptr [{ADMITTED:#x}]
admitted_out:
 popfd
 jmp {field.CONTEXT1_GATE:#x}

# Called by the global runtime reset (New, Join, Load) and jumped to from the transition stub: the mark does not outlive its session
reset:
 mov dword ptr [{WAIVE:#x}],0
 jmp {head:#x}

# ---- the live Bunker gate: the success tail, then every failed test ----
qualified:
 mov [esp+0x1c],eax
 inc dword ptr [0xa4525c]
 popad
 popfd
 jmp {COMPARE:#x}
unqualified:
 cmp dword ptr [{COOP:#x}],1
 jne stock
 mov eax,[{WORLD:#x}]
 test eax,eax
 jz stock
 cmp byte ptr [eax+{MULTIPLAYER:#x}],0
 je stock
 inc dword ptr [{REFUSALS:#x}]
 popad
 popfd
 jmp {REFUSED:#x}
stock:
 popad
 popfd
 jmp {COMPARE:#x}

# ---- the Bunker conversation admission's setup call (EAX = the initiator; EBP = the World) ----
setup:
 pushfd
 cmp [{WAIVE:#x}],ebp
 jne setup_stock
 cmp dword ptr [{CONTEXT:#x}],{BUNKER}
 jne setup_stock
 mov dword ptr [{WAIVE:#x}],0
 inc dword ptr [{WAIVED:#x}]
 popfd
 jmp {labels['setup']:#x}
setup_stock:
 popfd
 jmp {field.SETUP:#x}
'''


def build(address, labels, context, head):
    machine, mine = emitter.assemble(source(labels, context, head), address, 'context')
    if len(machine) > hotfix.PAGE:
        raise ValueError('Bounded Bunker direct barter page exceeded')
    return machine + bytes(hotfix.PAGE - len(machine)), mine


def plan(raw):
    labels, context, (success, head, transition) = verify(raw)
    machine, mine = build(hotfix.next_page_address(raw), labels, context, head)
    site, length = context[:2]
    patches = [(site, b'\xe9' + hotfix.rel32(site, mine['context']) + b'\x90' * (length - 5)),
               (QUALIFIED, b'\xe9' + hotfix.rel32(QUALIFIED, mine['qualified']) + b'\x90' * (len(QUALIFIED_OLD) - 5)),
               (UNQUALIFIED, b'\xe9' + hotfix.rel32(UNQUALIFIED, mine['unqualified']) + b'\x90\x90'),
               (SETUP_CALL, b'\xe8' + hotfix.rel32(SETUP_CALL, mine['setup'])),
               (success, b'\xe9' + hotfix.rel32(success, mine['admitted'])),
               (RESET, b'\xe8' + hotfix.rel32(RESET, mine['reset'])),
               (transition, b'\xe9' + hotfix.rel32(transition, mine['reset']))]
    return machine, patches


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)
