"""Alpha 4 layer: the four authored encounter merchants speak and trade again (comprehensive review of ``bi3``, B2).

``MissionT01``..``MissionT04`` (Farmer, Hermit, Trader, Merchant) are original actors with ``Can Barter`` whose click line is an original
conversation node.  The stock conversation presenter is skipped in a multiplayer World outside contexts 0-3, so since Alpha 3.2 layer 21 showed
one floating greeting instead: no conversation window, no Barter button, no trade.

The Bunker's shared conversation is not bound to Bunker NPCs: admission, hold, tick agreement, the Barter button with its "merchant open"
message, merchant eligibility, the barter legs, Done and recovery all work from the shared record.  What binds it to a Bunker is its
qualification and the session setup's Client-number test.  This layer runs that same conversation for exactly these four merchants:

* **Route.**  At the click-line dispatch (``0x4fac34``, in front of layer 21) a conversation node continues to the stock conversation only in a
  co-op encounter whose authored special is T01-T04 and whose node name is that special's merchant.  Every other node keeps layer 21's route.
* **Admission.**  At the presenter (``0x477131``), on both games in the click's tick: that route in this same tick; a human player's soldier
  as initiator; a living non-player merchant with the original barter predicate; no window open.  The games then borrow the Bunker's context word
  for the length of the conversation (as layer 86 does for field barter) and continue at the Bunker's own admission.
* **Qualification.**  The Bunker admission's own direct call of the qualification (``0x1556034``) goes through layer 86's dispatcher like every
  other barter call, and that dispatcher's stock leg asks this record first: while it is bound, a twin of layer 86's twin (the same tests, this
  record) answers.  The setup call uses layer 86's setup, without the Bunker Client-number test.
* **End.**  When the Bunker's own test says the record is finished (both closes applied; the barter, if any, is part of the same record) the
  record is reset by the stock reset and the encounter's context is given back.  Transitions and the session reset drop the binding.  An
  automatic transition's stub saves the context word before the reset chain and puts it back after it; while the word it saved is the borrowed
  one, it is handed the encounter's own word instead (as ``campaign_transition_reset_chain`` does for field barter).

Hostile actors, other encounters, other nodes and every other context are untouched: the stock dispatcher decides whether a click talks at all.

``E`` (``0xf00340``, zero-filled scratch, 96 bytes): +0 state (1 bound), +4 World, +8 Game, +12 Client, +16 previous ``[0xa1fd94]``, +20 the
encounter's context word, +24 admissions, +28 ends, +32 frames bound, +36 last refusal (1..) or twin failure (0x100+), +40 the dialogue
admission count found at the bind, +44 refusals, +48 forced ends, +52 admissions the Bunker's own gate refused, +56 route marker, +60 its World,
+64 its tick, +68 clicks routed to the conversation, +72 frames waited after the hold and the windows were gone.
"""
from tools import campaign_authored_click_line as click_line
from tools import campaign_blocking_message_ack as message_ack
from tools import campaign_bunker_direct_barter as direct
from tools import campaign_field_barter as field
from tools import campaign_field_barter_abort as abort
from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_hotfix_layer as hotfix
from tools.campaign_session_lifecycle import offset

COOP, CONTEXT, WORLD, GAME, MULTIPLAYER, J = field.COOP, field.CONTEXT, field.WORLD, field.GAME, field.MULTIPLAYER, field.J
D, F, BUNKER_WORDS = field.D, field.F, field.BUNKER_WORDS
RESOLVE_ACTOR, RESOLVE_NPC, MEMBERS, RESET_D, READABLE = field.RESOLVE_ACTOR, field.RESOLVE_NPC, field.MEMBERS, field.RESET_D, field.READABLE
QUALIFY, SETUP = field.QUALIFY, field.SETUP
AUTHORED = click_line.AUTHORED                   # the selected authored special: ('T' << 8) | number
ENCOUNTER, BUNKER, GUEST = 4, 1, field.GUEST
IDLE, EPOCH, EPOCH_BOUND = direct.IDLE, direct.EPOCH, direct.EPOCH_BOUND
ADMISSIONS = D + 0x104                           # counted by the reset inside the Bunker admission: it moved, so that admission went through
HELD = D + 0x58
CLICK, PRESENT, RETURNED, HEAD, RESET = click_line.SITE, 0x477131, 0x47723b, abort.HEAD, abort.RESET
QUALIFY_CALL, SETUP_CALL = 0x1556034, direct.SETUP_CALL
BUNKER_GATE = 0xa44000                           # what the context router does for context 1 at the presenter
FIELD_PAGE = abort.FIELD_PAGE
E = 0xf00340
(STATE, EWORLD, EGAME, ECLIENT, PREVIOUS_CLIENT, SAVED_CONTEXT, ADMITTED, ENDS, FRAMES, LAST, SEEN_ADMISSIONS, REFUSALS, FORCED, GATE_REFUSED,
 MARK, MARK_WORLD, MARK_TICK, ROUTED, DRAINED) = (E + 4 * n for n in range(19))
RECORD_BYTES = 96
DRAIN_LIMIT = 1200                               # frames without hold or window after which a record the Bunker never calls finished is dropped
# authored special number -> its merchant's speech node, from the original mission files
MERCHANTS = {1: 'Farmer', 2: 'Hermit', 3: 'Trader', 4: 'Merchant'}
FIRST_CODE = (ord('T') << 8) + 1
HOOK_SPANS = ((CLICK, 6), (PRESENT, 6), (RETURNED, 5), (HEAD, 6), (RESET, 5), (QUALIFY_CALL, 5), (SETUP_CALL, 5))


def stock_leg(raw, labels):
    """Layer 86's ``qualify``: the one ``jmp QUALIFY`` of its stock leg."""
    span = labels['twin'] - labels['qualify']
    at = offset(raw, labels['qualify'], span)
    found = [labels['qualify'] + m for m in range(span - 4) if raw[at + m] == 0xe9
             and labels['qualify'] + m + 5 + int.from_bytes(raw[at + m + 1:at + m + 5], 'little', signed=True) == QUALIFY]
    if len(found) != 1:
        raise ValueError('Exact layer 86 stock qualification leg required')          # also refuses a second application
    return found[0]


def verify(raw):
    labels = field.build(FIELD_PAGE)[1]
    stock = stock_leg(raw, labels)
    previous = {}
    for site, length, opcode in ((CLICK, 6, 0xe9), (PRESENT, 6, 0xe9), (RETURNED, 5, 0xe9), (HEAD, 6, 0xe9), (RESET, 5, 0xe8),
                                 (SETUP_CALL, 5, 0xe8)):
        at = offset(raw, site, length)
        if raw[at] != opcode or raw[at + 5:at + length] != b'\x90' * (length - 5) or hotfix.jump_target(raw, site) < 0x900000:
            raise ValueError(f'Exact earlier route required at {site:#x}')
        previous[site] = hotfix.jump_target(raw, site)
    at = offset(raw, QUALIFY_CALL, 5)
    if raw[at] != 0xe8 or hotfix.jump_target(raw, QUALIFY_CALL) != QUALIFY:
        raise ValueError('Exact Bunker admission qualification call required')
    at = offset(raw, BUNKER_GATE, 5)
    if raw[at] != 0xe9:
        raise ValueError('Exact Bunker conversation admission entry required')
    return previous, labels, stock, message_ack.transition_jump(raw, previous[RESET])


def twin_source():
    """Layer 86's qualification twin, asking this layer's record instead of the field barter's."""
    names = [f'et{n}' for n in range(40)]
    text = field.twin(lambda n: names[n])
    for old, new in ((F + 4, EWORLD), (F + 8, EGAME), (F, STATE)):
        needle = f'[{old}]'
        if needle not in text:
            raise ValueError('Exact layer 86 twin record references required')
        text = text.replace(needle, f'[{new}]')
    text = text.replace('twin_', 'etwin_').replace('\ntwin:', '\netwin:')
    fails = ''.join(f'{label}:\n mov dword ptr [{LAST:#x}],{0x100 + n}\n xor eax,eax\n ret\n' for n, label in enumerate(names))
    return text + fails


def source(previous, theirs):
    names = ''.join(f'name_{n}: .byte ' + ','.join(map(str, (name + '\0').encode('utf-16-le'))) + '\n' for n, name in MERCHANTS.items())
    table = '.balign 4\nmerchants: .long ' + ','.join(f'name_{n},{2 * (len(name) + 1)}' for n, name in MERCHANTS.items()) + '\n'
    clear = ''.join(f' mov dword ptr [{a:#x}],0\n' for a in (STATE, MARK, DRAINED, FRAMES))
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global click, present, returned, head, crossing, reset, qualify, setup

safe_readable:
 pushad
 call {READABLE:#x}
 mov [esp+0x1c],eax
 popad
 ret
safe_actor:
 pushad
 mov ebp,[{WORLD:#x}]
 call {RESOLVE_ACTOR:#x}
 mov [esp+0x1c],eax
 popad
 ret
safe_npc:
 pushad
 mov ebp,[{WORLD:#x}]
 call {RESOLVE_NPC:#x}
 mov [esp+0x1c],eax
 popad
 ret
safe_predicate:
 pushad
 mov ecx,esi
 mov eax,[esi]
 call dword ptr [eax+0x3f8]
 movzx eax,al
 mov [esp+0x1c],eax
 popad
 ret
safe_twin:
 pushad
 call etwin
 mov [esp+0x1c],eax
 popad
 ret
safe_members:
 pushad
 call {MEMBERS:#x}
 mov [esp+0x1c],eax
 popad
 ret
safe_idle:
 pushad
 call {IDLE:#x}
 mov [esp+0x1c],eax
 popad
 ret
{twin_source()}

# ---- the click-line dispatch (EBP = the speech node, matched by the stock loop): the merchant's own node goes to the stock conversation ----
click:
 pushfd
 pushad
 cld
 mov dword ptr [{MARK:#x}],0
 cmp dword ptr [{COOP:#x}],1
 jne click_prior
 cmp dword ptr [{CONTEXT:#x}],{ENCOUNTER}
 jne click_prior
 mov eax,[{AUTHORED:#x}]
 sub eax,{FIRST_CODE}
 cmp eax,{len(MERCHANTS) - 1}
 ja click_prior
 mov ebx,eax
 cmp byte ptr [ebp],1
 jne click_prior
 mov esi,[ebp+1]
 mov edi,[merchants+ebx*8]
 mov ecx,[merchants+ebx*8+4]
 mov eax,esi
 mov edx,ecx
 call safe_readable
 test eax,eax
 jz click_prior
 repe cmpsb
 jne click_prior
 mov eax,[{WORLD:#x}]
 test eax,eax
 jz click_prior
 cmp byte ptr [eax+{MULTIPLAYER:#x}],0
 je click_prior
 mov [{MARK_WORLD:#x}],eax
 mov eax,[eax+0x2eb]
 mov [{MARK_TICK:#x}],eax
 mov dword ptr [{MARK:#x}],1
 inc dword ptr [{ROUTED:#x}]
 popad
 popfd
 jmp {click_line.KIND_ONE:#x}
click_prior:
 popad
 popfd
 jmp {previous[CLICK]:#x}

# ---- the presenter (stack as the context router finds it: initiator [esp+0xc], NPC [esp+0x10]; EDI = the listener) ----
present:
 pushfd
 pushad
 cld
 cmp dword ptr [{MARK:#x}],1
 jne present_prior
 mov dword ptr [{MARK:#x}],0
 mov dword ptr [{LAST:#x}],1
 cmp dword ptr [{COOP:#x}],1
 jne present_refuse
 cmp dword ptr [{CONTEXT:#x}],{ENCOUNTER}
 jne present_refuse
 mov dword ptr [{LAST:#x}],2
 mov ebp,[{WORLD:#x}]
 cmp ebp,[{MARK_WORLD:#x}]
 jne present_refuse
 mov eax,[ebp+0x2eb]
 cmp eax,[{MARK_TICK:#x}]
 jne present_refuse
 cmp byte ptr [ebp+{MULTIPLAYER:#x}],0
 je present_refuse
 mov dword ptr [{LAST:#x}],3
 cmp dword ptr [{STATE:#x}],0
 jne present_refuse
 cmp dword ptr [{F:#x}],0
 jne present_refuse
 mov eax,[{J:#x}]
 sub eax,3
 cmp eax,7
 jbe present_refuse
 # a record another World left behind is not a conversation: the stock reset, as the Bunker's own admission would then apply
 cmp dword ptr [{D:#x}],0
 je present_fresh
 cmp [{D + 4:#x}],ebp
 je present_fresh
 call {RESET_D:#x}
present_fresh:
 cmp dword ptr [{EPOCH:#x}],{EPOCH_BOUND}
 jae present_refuse
 mov dword ptr [{LAST:#x}],4
 mov eax,[{GAME:#x}]
 test eax,eax
 jz present_refuse
 lea ecx,[eax+0xfa]
 cmp ecx,[esp]
 jne present_refuse
 cmp dword ptr [eax+0x136],0
 jne present_refuse
 mov dword ptr [{LAST:#x}],5
 mov eax,[esp+0x30]
 call safe_actor
 test eax,eax
 jz present_refuse
 mov eax,[eax+0x163]
 cmp eax,1
 je present_merchant
 cmp eax,{GUEST}
 jne present_refuse
present_merchant:
 mov dword ptr [{LAST:#x}],6
 mov eax,[esp+0x34]
 call safe_npc
 test eax,eax
 jz present_refuse
 mov esi,eax
 cmp dword ptr [esi+0x163],2
 jb present_refuse
 cmp dword ptr [esi+0x163],{GUEST}
 je present_refuse
 cmp dword ptr [esi+0x281],0
 jle present_refuse
 call safe_predicate
 test eax,eax
 jz present_refuse
 # bind: from here the qualification answers from this record
 mov eax,[{GAME:#x}]
 mov ecx,[eax+0xfe]
 mov [{EWORLD:#x}],ebp
 mov [{EGAME:#x}],eax
 mov [{ECLIENT:#x}],ecx
 mov dword ptr [{STATE:#x}],1
 mov eax,[{BUNKER_WORDS:#x}]
 mov [{PREVIOUS_CLIENT:#x}],eax
 mov [{BUNKER_WORDS:#x}],ecx
 mov eax,[{CONTEXT:#x}]
 mov [{SAVED_CONTEXT:#x}],eax
 mov dword ptr [{CONTEXT:#x}],{BUNKER}
 mov dword ptr [{LAST:#x}],7
 call safe_twin
 test eax,eax
 jz present_unbind
 mov dword ptr [{LAST:#x}],8
 call safe_members
 test eax,eax
 jz present_unbind
 mov eax,[{ADMISSIONS:#x}]
 mov [{SEEN_ADMISSIONS:#x}],eax
 mov dword ptr [{FRAMES:#x}],0
 mov dword ptr [{DRAINED:#x}],0
 mov dword ptr [{LAST:#x}],0
 inc dword ptr [{ADMITTED:#x}]
 popad
 popfd
 jmp {BUNKER_GATE:#x}
present_unbind:
 call unbind
present_refuse:
 inc dword ptr [{REFUSALS:#x}]
present_prior:
 popad
 popfd
 jmp {previous[PRESENT]:#x}

# give back what the conversation took, once, and only what is still ours (a transition may already have written the next session's values)
unbind:
 cmp dword ptr [{STATE:#x}],1
 jne unbind_out
 mov dword ptr [{STATE:#x}],0
 push eax
 mov eax,[{BUNKER_WORDS:#x}]
 cmp eax,[{ECLIENT:#x}]
 jne unbind_context
 mov eax,[{PREVIOUS_CLIENT:#x}]
 mov [{BUNKER_WORDS:#x}],eax
unbind_context:
 cmp dword ptr [{CONTEXT:#x}],{BUNKER}
 jne unbind_done
 mov eax,[{SAVED_CONTEXT:#x}]
 mov [{CONTEXT:#x}],eax
unbind_done:
 pop eax
unbind_out:
 ret

# ---- the presenter's return (every exit of the Bunker admission passes here): an admission the Bunker's gate refused leaves nothing behind.
# Admitted means the reset inside the admission ran AND the record it started is there (the session setup can still refuse after the reset) ----
returned:
 pushfd
 cmp dword ptr [{STATE:#x}],1
 jne returned_prior
 push eax
 mov eax,[{ADMISSIONS:#x}]
 cmp eax,[{SEEN_ADMISSIONS:#x}]
 pop eax
 je returned_refused
 cmp dword ptr [{D:#x}],0
 jne returned_prior
returned_refused:
 inc dword ptr [{GATE_REFUSED:#x}]
 call unbind
returned_prior:
 popfd
 jmp {previous[RETURNED]:#x}

# ---- layer 86's stock qualification leg (the flags are free): this record first, else the Bunker's own routine ----
qualify:
 cmp dword ptr [{STATE:#x}],1
 je etwin
 jmp {QUALIFY:#x}

# ---- the Bunker conversation admission's setup call (EAX = the initiator; EBP = the World) ----
setup:
 pushfd
 cmp dword ptr [{STATE:#x}],1
 jne setup_prior
 cmp ebp,[{EWORLD:#x}]
 jne setup_prior
 popfd
 jmp {theirs['setup']:#x}
setup_prior:
 popfd
 jmp {previous[SETUP_CALL]:#x}

# ---- World update head (ESI = the World), every frame, also of a held World.  Every register and the flags are passed on. ----
head:
 pushfd
 pushad
 cld
 cmp dword ptr [{STATE:#x}],1
 jne head_out
 cmp esi,[{WORLD:#x}]
 jne head_out
 cmp esi,[{EWORLD:#x}]
 jne head_gone
 mov eax,[{GAME:#x}]
 cmp eax,[{EGAME:#x}]
 jne head_gone
 inc dword ptr [{FRAMES:#x}]
 cmp dword ptr [{D:#x}],0
 je head_end
 # still held, or a conversation / barter window still up: the conversation goes on
 cmp dword ptr [{HELD:#x}],0
 jne head_busy
 cmp dword ptr [eax+0x136],0
 jne head_busy
 cmp dword ptr [eax+0x156],6
 je head_busy
 cmp dword ptr [eax+0x156],0xc
 je head_busy
 call safe_idle
 cmp eax,1
 je head_end
 inc dword ptr [{DRAINED:#x}]
 cmp dword ptr [{DRAINED:#x}],{DRAIN_LIMIT}
 jb head_out
 inc dword ptr [{FORCED:#x}]
head_end:
 call {RESET_D:#x}
 inc dword ptr [{ENDS:#x}]
 call unbind
 jmp head_out
head_busy:
 mov dword ptr [{DRAINED:#x}],0
 jmp head_out
head_gone:
 call unbind
head_out:
 popad
 popfd
 jmp {previous[HEAD]:#x}

# ---- the transition stub's jump ([esp] = return into the stub, [esp+4] = the context word it saved and will put back) ----
crossing:
 pushfd
 cmp dword ptr [{STATE:#x}],1
 jne crossing_go
 cmp dword ptr [esp+8],{BUNKER}
 jne crossing_go
 push eax
 mov eax,[{BUNKER_WORDS:#x}]
 cmp eax,[{ECLIENT:#x}]
 jne crossing_keep
 mov eax,[{SAVED_CONTEXT:#x}]
 mov [esp+12],eax
crossing_keep:
 pop eax
crossing_go:
 popfd

# Called by the global runtime reset (New, Join, Load); the transition jump falls into it from above.
reset:
 call unbind
{clear} jmp {previous[RESET]:#x}
{table}{names}'''


def build(address, previous, theirs):
    machine, labels = emitter.assemble(source(previous, theirs), address, 'click')
    if len(machine) > hotfix.PAGE:
        raise ValueError(f'Bounded encounter merchant page exceeded ({len(machine)})')
    return machine + bytes(hotfix.PAGE - len(machine)), labels


def plan(raw):
    previous, theirs, stock, transition = verify(raw)
    machine, labels = build(hotfix.next_page_address(raw), previous, theirs)
    patches = [(CLICK, b'\xe9' + hotfix.rel32(CLICK, labels['click']) + b'\x90'),
               (PRESENT, b'\xe9' + hotfix.rel32(PRESENT, labels['present']) + b'\x90'),
               (RETURNED, b'\xe9' + hotfix.rel32(RETURNED, labels['returned'])),
               (HEAD, b'\xe9' + hotfix.rel32(HEAD, labels['head']) + b'\x90'),
               (RESET, b'\xe8' + hotfix.rel32(RESET, labels['reset'])),
               (transition, b'\xe9' + hotfix.rel32(transition, labels['crossing'])),
               (QUALIFY_CALL, b'\xe8' + hotfix.rel32(QUALIFY_CALL, theirs['qualify'])),
               (stock, b'\xe9' + hotfix.rel32(stock, labels['qualify'])),
               (SETUP_CALL, b'\xe8' + hotfix.rel32(SETUP_CALL, labels['setup']))]
    return machine, patches


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)
