"""Alpha 4 layer: a merchant click that was already queued when the shared barter opened does not open it again after Done (comprehensive
review of ``bi3``, N1).

Cause (static and native, Wine).  A click on a merchant is the 27-byte actor order of type ``0x17`` (+1 the acting actor's entity index, +3 the
target's full handle) appended to the Client's queue by ``0x634880`` and executed on both games, in one World tick, by the order loop
(``0x636118``).  With network latency a second click can be appended before the first one's barter window appears.  That order executes after
Done and the stock interaction opens the barter again: an ordinary, admitted second session.  Natively reproduced on ``mb2`` (``polish``
trials) and recorded on ``bi3`` (``z3br1``).

What can be told apart, exactly and without time limits: the Client's queue, its transport and the order loop keep one sender's orders in the
order they were appended, and a merchant cannot be meaningfully clicked while the shared barter blocks both games.  Every click appended before
the shared session has ended is therefore stale: sent before the window appeared, or released into the World view just as it appeared (natively
seen one tick block behind the admission).  The initiator's own game appends one marker order of type ``0x7e`` when its session has ended;
both games, from the admission until the marker executes, skip an order of type ``0x17`` of that same actor for that same merchant.  Nothing
else is skipped: another soldier, another target, any other order, and every click made after the session ended pass through the stock call
unchanged.  The marker itself never reaches an actor.

* **Arm** (the success tail of layer 86's admission, which every direct click into the shared barter passes: missions, encounters and the
  direct Bunker click of ``campaign_bunker_direct_barter``).  Conversational barter is not a direct click and is not touched.
* **Marker** appended below the order gate of ``campaign_blocking_message_ack`` (it is not a player order), by the game whose role matches
  the initiator's player record (Host: record 1, Guest: record 38), exactly once per admission.  It is polled at the World update head
  (``0x4fbf76``, every frame, also of a held World): sent at the first frame that finds the session of that admission no longer bound, however
  it ended (Done, the coordinated abort, a refused setup), and retried while the Client does not queue orders.
* **Bound**: should a marker never execute, a slot is released after ``BOUND`` skipped orders, so a pair can never lose that merchant.
* **Reset** with the other session records: the global runtime reset (New, Join, Load) and transitions; a slot also names its World.

``N`` (``0xf00400``, zero-filled scratch, 128 bytes): four slots of 16 bytes (+0 World, 0 free; +4 actor entity index; +8 merchant handle;
+12 orders skipped), +64 slots armed, +68 markers appended here, +72 clicks skipped, +76 markers executed, +80 slots released by the bound,
+96 per slot: the admission (``F+20``) whose marker this game still has to send (0 none).
"""
from tools import campaign_blocking_message_ack as message_ack
from tools import campaign_field_barter as field
from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_hotfix_layer as hotfix
from tools.campaign_session_lifecycle import offset

WORLD, GAME, F = field.WORLD, field.GAME, field.F
CLIENT_VTABLE, SERVER = message_ack.CLIENT_VTABLE, message_ack.SERVER
FIELD_PAGE = 0x16a6000                           # layer 86
DISPATCH, DISPATCH_NEXT = 0x636118, 0x636121     # the order loop's call of the actor's order handler (ECX actor, EDX record)
DISPATCH_BEFORE = bytes.fromhex('8b0e')                          # mov ecx,[esi]
DISPATCH_OLD = bytes.fromhex('8b01' '52' 'ff90f8070000')         # mov eax,[ecx] ; push edx ; call [eax+0x7f8]
DISPATCH_AFTER = bytes.fromhex('8b0d64c58b00')                   # mov ecx,[0x8bc564]
ORDER_NEXT = message_ack.ORDER_NEXT              # the stock order append after its first six bytes
CLICK, MARKER, RECORD_SIZE = 0x17, 0x7e, 27
RESET, TRANSITION_PAGE = message_ack.RESET, message_ack.TRANSITION_PAGE
N = 0xf00400
SLOTS, SLOT_BYTES, BOUND = 4, 16, 16
ARMED, APPENDED, SKIPPED, MARKERS, RELEASED = (N + SLOTS * SLOT_BYTES + 4 * n for n in range(5))
PENDING = N + 96
RECORD_BYTES = 128
QUEUES = 0x24d                                    # the stock append queues nothing while this Client byte is zero
HEAD = 0x4fbf76                                   # the World update head (ESI = the World)
HOOK_SPANS = ((HEAD, 6), (DISPATCH, 9), (RESET, 5))


def success_site(raw, labels):
    """The ``jmp`` with which layer 86's admission leaves after it has bound the session (the last instruction before ``abort_reset``),
    as the earlier layers left it (``campaign_bunker_direct_barter`` runs its own tail from there)."""
    site = labels['abort_reset'] - 5
    at = offset(raw, site - 2, 7)
    if raw[at:at + 3] != bytes.fromhex('619de9'):
        raise ValueError('Exact layer 86 admission success tail required')
    return site


def transition_jump(raw, reset):
    """The one ``jmp`` of layer 88's page into the page that heads the runtime reset chain (the last layer that took the transition)."""
    page = offset(raw, TRANSITION_PAGE, hotfix.PAGE)
    found = [TRANSITION_PAGE + m for m in range(hotfix.PAGE - 5) if raw[page + m] == 0xe9
             and (TRANSITION_PAGE + m + 5 + int.from_bytes(raw[page + m + 1:page + m + 5], 'little', signed=True)) & ~0xfff == reset & ~0xfff]
    if len(found) != 1:
        raise ValueError('Exact transition reset jump required')
    return found[0]


def verify(raw):
    at = offset(raw, DISPATCH - 2, 2 + len(DISPATCH_OLD) + len(DISPATCH_AFTER))
    if raw[at:at + 17] != DISPATCH_BEFORE + DISPATCH_OLD + DISPATCH_AFTER:
        raise ValueError('Exact stock order dispatch required')                  # also refuses a second application
    at = offset(raw, ORDER_NEXT - 6, 6 + len(message_ack.ORDER_BEFORE))
    if raw[at] != 0xe9 or raw[at + 6:at + 6 + len(message_ack.ORDER_BEFORE)] != message_ack.ORDER_BEFORE:
        raise ValueError('Exact gated Client order append required')
    at = offset(raw, RESET, 5)
    if raw[at] != 0xe8 or hotfix.jump_target(raw, RESET) < 0x1000000:
        raise ValueError('Exact earlier runtime reset call required')
    reset = hotfix.jump_target(raw, RESET)
    labels = field.build(FIELD_PAGE)[1]
    success = success_site(raw, labels)
    tail = hotfix.jump_target(raw, success)
    if tail < 0x1000000 or tail & ~0xfff == FIELD_PAGE:
        raise ValueError('Exact earlier admission success route required')
    transition = transition_jump(raw, reset)
    at = offset(raw, HEAD, 6)
    if raw[at] != 0xe9 or raw[at + 5] != 0x90 or hotfix.jump_target(raw, HEAD) < 0x1000000:
        raise ValueError('Exact earlier World update head route required')
    previous = dict(success=tail, reset=reset, transition=hotfix.jump_target(raw, transition), head=hotfix.jump_target(raw, HEAD))
    return previous, success, transition


def source(previous):
    clear = ''.join(f' mov dword ptr [{N + SLOT_BYTES * n:#x}],0\n mov dword ptr [{PENDING + 4 * n:#x}],0\n' for n in range(SLOTS))
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global armed, head, dispatch, reset, crossing, append

# ---- layer 86's success tail (registers restored: EDI = the World, ESI = the initiator's player record; F holds both handles) ----
armed:
 pushfd
 pushad
 cld
 mov eax,[{F + 56:#x}]
 shr eax,16
 mov ebx,[{F + 60:#x}]
 # this session's slot, else a free one (or one another World left), else the first
 mov edx,{N:#x}
 mov ecx,{SLOTS}
armed_same:
 cmp [edx],edi
 jne armed_same_next
 cmp [edx+4],eax
 jne armed_same_next
 cmp [edx+8],ebx
 je armed_take
armed_same_next:
 add edx,{SLOT_BYTES}
 dec ecx
 jnz armed_same
 mov edx,{N:#x}
 mov ecx,{SLOTS}
armed_free:
 cmp [edx],edi
 jne armed_take
 add edx,{SLOT_BYTES}
 dec ecx
 jnz armed_free
 mov edx,{N:#x}
armed_take:
 mov [edx],edi
 mov [edx+4],eax
 mov [edx+8],ebx
 mov dword ptr [edx+12],0
 inc dword ptr [{ARMED:#x}]
 sub edx,{N:#x}
 shr edx,2
 mov dword ptr [edx+{PENDING:#x}],0
 # the marker is this game's to send only when the initiator is its own player
 mov ecx,[{GAME:#x}]
 test ecx,ecx
 jz armed_out
 mov ecx,[ecx+0xfe]
 test ecx,ecx
 jz armed_out
 cmp dword ptr [ecx],{CLIENT_VTABLE:#x}
 jne armed_out
 mov eax,[edi+0x733]
 add eax,0x15d
 cmp esi,eax
 je armed_by_host
 cmp dword ptr [ecx+{SERVER:#x}],0
 jne armed_out
 jmp armed_send
armed_by_host:
 cmp dword ptr [ecx+{SERVER:#x}],0
 je armed_out
armed_send:
 mov eax,[{F + 20:#x}]
 mov [edx+{PENDING:#x}],eax
armed_out:
 popad
 popfd
 jmp {previous['success']:#x}

# ---- World update head (ESI = the World), every frame, also of a held World: send the marker of a session that has ended ----
head:
 pushfd
 pushad
 cld
 xor ebp,ebp
head_slot:
 cmp dword ptr [ebp*4+{PENDING:#x}],0
 je head_next
 mov edi,ebp
 shl edi,4
 add edi,{N:#x}
 cmp [edi],esi
 jne head_drop
 cmp dword ptr [{F:#x}],1
 jne head_send
 cmp [{F + 4:#x}],esi
 jne head_send
 mov eax,[{F + 20:#x}]
 cmp [ebp*4+{PENDING:#x}],eax
 je head_next
head_send:
 mov ecx,[{GAME:#x}]
 test ecx,ecx
 jz head_next
 mov ecx,[ecx+0xfe]
 test ecx,ecx
 jz head_next
 cmp dword ptr [ecx],{CLIENT_VTABLE:#x}
 jne head_next
 cmp byte ptr [ecx+{QUEUES:#x}],0
 je head_next
 # a handle whose high word is the actor's entity index (all the append reads of it), then the 27-byte record
 mov eax,[edi+4]
 shl eax,16
 push eax
 mov ebx,esp
 sub esp,28
 xor eax,eax
 mov [esp],eax
 mov [esp+4],eax
 mov [esp+8],eax
 mov [esp+12],eax
 mov [esp+16],eax
 mov [esp+20],eax
 mov [esp+24],eax
 mov byte ptr [esp],{MARKER}
 mov eax,[edi+8]
 mov [esp+3],eax
 mov edx,esp
 push edx
 push ebx
 call append
 add esp,32
 inc dword ptr [{APPENDED:#x}]
head_drop:
 mov dword ptr [ebp*4+{PENDING:#x}],0
head_next:
 inc ebp
 cmp ebp,{SLOTS}
 jb head_slot
 popad
 popfd
 jmp {previous['head']:#x}

# the stock order append (ECX = Client ; handle pointer, record ; ret 8), entered below the gate that holds back player orders
append:
 push ecx
 push ebx
 push ebp
 push esi
 mov esi,ecx
 jmp {ORDER_NEXT:#x}

# ---- the order loop's dispatch (ECX = the actor, EDX = the 27-byte record).  Both games run it for the same record in the same tick ----
dispatch:
 pushfd
 cmp byte ptr [edx],{MARKER}
 je dispatch_look
 cmp byte ptr [edx],{CLICK}
 jne dispatch_pass
dispatch_look:
 pushad
 movzx eax,word ptr [edx+1]
 mov ebx,[edx+3]
 mov esi,{N:#x}
 mov ecx,{SLOTS}
 mov ebp,[{WORLD:#x}]
dispatch_slot:
 cmp dword ptr [esi],0
 je dispatch_next
 cmp [esi],ebp
 jne dispatch_next
 cmp [esi+4],eax
 jne dispatch_next
 cmp [esi+8],ebx
 jne dispatch_next
 cmp byte ptr [edx],{MARKER}
 je dispatch_closed
 inc dword ptr [{SKIPPED:#x}]
 inc dword ptr [esi+12]
 cmp dword ptr [esi+12],{BOUND}
 jb dispatch_skip
 mov dword ptr [esi],0
 inc dword ptr [{RELEASED:#x}]
 jmp dispatch_skip
dispatch_closed:
 mov dword ptr [esi],0
 jmp dispatch_marker
dispatch_next:
 add esi,{SLOT_BYTES}
 dec ecx
 jnz dispatch_slot
 cmp byte ptr [edx],{MARKER}
 je dispatch_marker
 popad
dispatch_pass:
 popfd
 mov eax,[ecx]
 push edx
 call dword ptr [eax+0x7f8]
 jmp {DISPATCH_NEXT:#x}
dispatch_marker:
 inc dword ptr [{MARKERS:#x}]
dispatch_skip:
 popad
 popfd
 jmp {DISPATCH_NEXT:#x}

# ---- the transition's jump (the stack is the stub's own): no slot outlives its session, then the previous route ----
crossing:
{clear} jmp {previous['transition']:#x}

# ---- called by the global runtime reset (New, Join, Load) ----
reset:
{clear} jmp {previous['reset']:#x}
'''


def build(address, previous):
    machine, labels = emitter.assemble(source(previous), address, 'armed')
    if len(machine) > hotfix.PAGE:
        raise ValueError(f'Bounded queued click page exceeded ({len(machine)})')
    return machine + bytes(hotfix.PAGE - len(machine)), labels


def plan(raw):
    previous, success, transition = verify(raw)
    machine, labels = build(hotfix.next_page_address(raw), previous)
    patches = [(success, b'\xe9' + hotfix.rel32(success, labels['armed'])),
               (HEAD, b'\xe9' + hotfix.rel32(HEAD, labels['head']) + b'\x90'),
               (DISPATCH, b'\xe9' + hotfix.rel32(DISPATCH, labels['dispatch']) + b'\x90' * (len(DISPATCH_OLD) - 5)),
               (RESET, b'\xe8' + hotfix.rel32(RESET, labels['reset'])),
               (transition, b'\xe9' + hotfix.rel32(transition, labels['crossing']))]
    return machine, patches


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)
