"""M16-M20 preparation (stream C): the two story endings that have no debrief (Cheyenne Mountain and Vault 0) give a SILENT consent.

Native finding (pair-b, 2026-12-18, ``poc/missions16-20/CHAIN.md`` section 9b): in a co-op World of ``mission24`` the rows' ``End Mission`` runs but the
story terminal handoff holds it for ever.  In context 3 the ending needs the two-player debrief barrier (``0xc46fc0``: state 1, Done 1, consent 4; every
other accepted story mission reaches it by a ``Display Debrief`` and two Done clicks) and then the original ``All Alive at Exit Grid`` predicate.
``mission24`` (the nuke ending) and ``mission25`` (the elevator) have no debrief at all; ``mission24`` has no exit grid either.

Rule (the lead's design decision 2026-12-18, not yet approved by the owner: no invented window, no synthetic exit grid, no bypass of the pairing).  The barrier is admitted and acknowledged without
a window and everything behind it (``ending_ready``, merge, writer, ``ENDED``, the Guest's follow, the checkpoint) stays as accepted.  Active only in a
co-op multiplayer World of context 3 whose admitted story is 24 or 25 (the story word ``0x1540f64`` the story lobby publishes), whose ending script has
set the chain's TARGET location open (``Set Mission State(Visited)``, ``mission_chain_rows``, just before ``End Mission``: this separates the success
ending from ``FAILURE - vehicle destroyed``, whose target stays closed) and not completed.  Five sites, each continuing at its previous target:

* **End Mission** ``0x6a243e`` (in front of ``campaign_paired_ending``'s gate): the first time the ending runs in such a World the layer records it
  (state 1) and does what the debrief helper's ``opened`` and ``done`` do without the popup test: its own ``context`` and ``members`` routines, the
  candidate words copied to the barrier (+4 World, +8 Game, +12 Client, +20 own member, +24 partner), +16 (the window) 0, +28 (Done) 1, +32 (consent) 0,
  state 1, the own Client record ``+0x104`` = 3 and the helper's own PUBLISH.  A failed ``context`` or ``members`` leaves everything as it is; the ending then
  stays held and the World update retries.  The Guest's gate then holds for ``ENDED``, the Host's handoff for the consent, as for any debrief.
* **World update** ``0x4fbf8e``: state 1 retries the admission (no message window, handoff not started).  On the HOST, with the barrier admitted by this
  layer for this World, Done 1, consent 0, no message window and the handoff not started: the helper's ``complete`` checks (context, same context, members,
  same members; the own record republished if an older snapshot regressed it), and when both records are ready (``+52 = 1``) consent 4 and the End Mission
  timer is armed again exactly as ``campaign_paired_ending``'s consent block arms it (``Game+0x19d``, same pending test, same bound).  The GUEST only
  has its own record repaired, under the same checks (Neon review, finding 1: an older Server list overwrites ``Client+0x103..0x139``, and ``ending_ready`` refuses
  the Guest's handoff while ``+0x104`` is not 2 or 3); the accepted ``ENDED`` path arms its timer and sets its consent.  The record is retired when the handoff has merged (consent 2 or 3).
* **The physical predicate** inside ``qualify`` of the context-3 handoff page (``call 0x15db000``, the extraction condition): true while this layer's
  record is for this World.  The script's own trigger already demanded what the original demands (``mission25``: all at the elevator grid; ``mission24``:
  none exists) and the original ``Goto`` did not test again three seconds later.  Everything else in ``qualify`` stays.
* **The global runtime reset** ``0x16063b8``: clears the record (New, Join, Load).
* **The turn executor's "player left" record** ``0x6360de`` (Sol review 1, F1; the ``call`` of ``campaign_peer_left_screen``'s ``leave_call``, entered by ``call``
  with ECX = the Client and the leaver's DPID on the stack, left by ``jmp`` into that page): when the Guest leaves while this layer's record is in state 1..3 for the live
  World and Game and the handoff has not merged (``B`` 0 or 6, consent ``D+32`` not 2 or 3), the barrier this layer admitted (``D+0`` 1, ``D+4`` the World, ``D+12`` the live
  Client, ``D+16`` 0, ``D+28`` 1) is taken back: its state, Done and consent words are zeroed, the own ready byte ``Client+0x104`` goes from 3 back to the native
  idle value 1, and the record becomes state 5 ("partner left"; nothing here admits again for this World).  Nothing is published: no peer is left.  Why at this
  site: ``competitive`` (``campaign_debrief_patch``) skips the stock last-player check at ``0x4fca10``/``0x4fd320`` while the barrier is admitted and Done, and
  ``0x8abd9d`` is NOT zero there (the game sets it to 1 whenever a text window closes, ``0x4d065f``, and clears it only when the next one opens, ``0x68394b`` /
  ``0x687fd9``; Cheyenne's success text closes just before the ending).  The Host's update needs ``members()``, false for good after the leave.  The tick runs the
  leave (``0x4fc0db`` -> ``0x635e00`` -> ``0x6360de``) BEFORE the rules (``0x4fc230`` ... ``0x4fc48d`` -> ``0x4fca10``), so with the barrier gone the same
  tick's stock check sees one team left and ``campaign_peer_left_screen`` recognises the victory of that tick ("Has left the game." and the menu).  The update hook
  (``0x4fbf8e``, the start of the tick) is too early for this.  A state-1 record (the ending seen, no barrier admitted) is only retired.  A merged handoff, another
  World or Game, an idle or retired record: nothing is touched.  The leaver's DPID is not compared with the recorded partner (``D+24``): two players, and whether
  ``D+24`` (the replica list's member id) is the DirectPlay id the record carries was not proven offline.

``E`` (``0xd2c740``, 64 bytes of the Alpha 5 state block, loader-zeroed, never saved): +0 state (0 idle, 1 ending seen, 2 barrier admitted, 3 consent
given (Host), 4 retired, 5 the partner left), +4 World, +8 Game, +12 timer arms, +16 story, +20 admission attempts.
"""
import struct

from tools import campaign_alpha5_state as alpha5
from tools import campaign_direct_departure as departure
from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_hotfix_layer as hotfix
from tools.campaign_session_lifecycle import offset

COOP, CONTEXT, WORLD, GAME, POPUP, MULTIPLAYER, CAMPAIGN = 0x948000, 0xd02000, 0x8bc564, 0x8bc384, 0x8bc494, 0x7c9, 0x8bdd2c
STORY = 0x1540f64                  # the admitted story number (``campaign_story_width.STORY``)
J = 0x1581dc0                      # campaign_entry_reconnect.DATA: 3..10 = a co-op transition is running
B = 0x15a3000                      # the ending's handoff record: +0 0 / 6 = not started
BARRIER = 0xc46fc0                 # the context-3 debrief barrier (campaign_runtime_debrief.DATA rebound)
E = alpha5.BLOCK + 0x740
# the context-3 debrief helper page (0x15dc000, campaign_runtime_rockfalls_endings.debrief_code): its own routines, never copied
CONTEXT_ROUTINE, SAME_CONTEXT, SAME_MEMBERS, MEMBERS = 0x15dc3e6, 0x15dc417, 0x15dc43f, 0x15dc46e
PUBLISH = 0x6347a0
EXTRACTION = 0x15db000             # the context-3 extraction condition called by ``qualify``
QUALIFY_CALL = 0x15dd1c8
TIMER, TIMERS, NOW, QUEUE = 0x19d, 0x8be1b5, 0x705b60, 0x426940
END, UPDATE, RESET = 0x6a243e, 0x4fbf8e, 0x16063b8
LEAVE = 0x6360de                   # the turn executor's call of the leave handler (peer_left's ``leave_call`` is its target now)
LEAVE_PRIOR = bytes.fromhex('833d00809400' '01')          # that page's first instruction: cmp dword ptr [0x948000],1
READY_IDLE = 1                     # the native value of ``Client+0x104`` when nothing is being shared (the debrief bytes are 2 and 3)
READABLE = departure.READABLE
COMPLETED = departure.COMPLETED
LENGTH = departure.LENGTH
LIMIT = 2000
STORIES = ((24, departure.PAIRS[0][1]), (25, departure.PAIRS[1][1]))      # story -> the chain's TARGET location name
HOOK_SPANS = ((END, 5), (UPDATE, 5), (RESET, 5), (QUALIFY_CALL, 5), (LEAVE, 5))
HELPERS = (('context', CONTEXT_ROUTINE, 'e8f4c0ffff85c00f84a00100'), ('same_context', SAME_CONTEXT, 'a1e86fc4003b05c86fc4000f'),
           ('same_members', SAME_MEMBERS, '8b0dec6fc4008b8130010000'), ('members', MEMBERS, '8b3dec6fc40083bf46010000'),
           ('publish', PUBLISH, '83ec3c568bd157b90d000000'), ('extraction', EXTRACTION, '9c6089e581ec2002000083e4'))


def verify(raw):
    for address, expected in ((END, 0xe9), (UPDATE, 0xe9), (RESET, 0xe8), (QUALIFY_CALL, 0xe8), (LEAVE, 0xe8)):
        if raw[offset(raw, address, 1)] != expected:
            raise ValueError(f'Exact earlier route required at {address:#x}')
    if hotfix.jump_target(raw, QUALIFY_CALL) != EXTRACTION:
        raise ValueError('Exact extraction call in the context-3 qualify required (also refuses a second application)')
    at = offset(raw, hotfix.jump_target(raw, LEAVE), len(LEAVE_PRIOR))
    if raw[at:at + len(LEAVE_PRIOR)] != LEAVE_PRIOR:
        raise ValueError('Exact peer-left leave stub required at the turn executor leave call')
    for name, address, expected in HELPERS:
        at = offset(raw, address, len(expected) // 2)
        if raw[at:at + len(expected) // 2] != bytes.fromhex(expected):
            raise ValueError(f'Exact context-3 debrief helper required: {name}')
    alpha5.verify_free(raw, E, 0x40)
    if any(len(name) != LENGTH for _, name in STORIES):
        raise ValueError('Original location name length required')
    return {site: hotfix.jump_target(raw, site) for site in (END, UPDATE, RESET, LEAVE)}


def source(prior):
    names = ''.join(f'name_{i}: .byte {departure.wide(name)}\n' for i, (_, name) in enumerate(STORIES))
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global end_hook, update_hook, reset_hook, physical, leave_hook
.equ E,{E:#x}
.equ D,{BARRIER:#x}
.equ B,{B:#x}

# ---- End Mission (0x6a243e): record the ending and admit the barrier silently ---------------------------------------------------------
end_hook:
 pushfd
 pushad
 mov ebp,esp
 sub esp,544
 and esp,-16
 fxsave [esp]
 fninit
 fldcw [esp]
 cld
 push ebp
 call end_work
 pop ebp
 fxrstor [esp]
 mov esp,ebp
 popad
 popfd
 jmp {prior[END]:#x}

end_work:
 call active
 test eax,eax
 jz end_ret
 call fresh
 cmp dword ptr [E],1
 jne end_ret
 jmp admit
end_ret:
 ret

# EAX = 1 when this ending is a chain ending: co-op, context 3, multiplayer World, story 24 or 25, the handoff not started, the TARGET location open
# and not completed.  ESI = the World on success.
active:
 cmp dword ptr [{COOP:#x}],1
 jne no
 cmp dword ptr [{CONTEXT:#x}],3
 jne no
 mov esi,[{WORLD:#x}]
 test esi,esi
 jz no
 cmp byte ptr [esi+{MULTIPLAYER:#x}],0
 je no
 cmp dword ptr [{GAME:#x}],0
 je no
 mov eax,[B]
 test eax,eax
 jz idle
 cmp eax,6
 jne no
idle:
 mov edi,[{CAMPAIGN:#x}]
 test edi,edi
 jz no
 mov eax,[{STORY:#x}]
 mov edx,offset name_0
 cmp eax,{STORIES[0][0]}
 je named
 mov edx,offset name_1
 cmp eax,{STORIES[1][0]}
 jne no
named:
 call locate
 test eax,eax
 jz no
 cmp dword ptr [eax+0x24],0
 je no
 lea eax,[eax+0x1c]
 push edx
 push eax
 mov ecx,edi
 call {COMPLETED:#x}
 pop edx
 test al,al
 jnz no
 mov eax,1
 ret
no:
 xor eax,eax
 ret

# EDI = the campaign manager, EDX = a wide location name of {LENGTH} characters.  EAX = the location with that name, else 0.
locate:
 push esi
 push ebx
 push ebp
 mov ebx,[edi+0x1cd]
 mov ebp,[edi+0x1d1]
 test ebx,ebx
 jz locate_none
locate_next:
 cmp ebx,ebp
 jae locate_none
 mov esi,[ebx+0x1c]
 test esi,esi
 jz locate_advance
 lea eax,[esi-4]
 push edx
 mov edx,{4 + 2 * (LENGTH + 1)}
 call {READABLE:#x}
 pop edx
 test eax,eax
 jz locate_advance
 cmp dword ptr [esi-4],{LENGTH}
 jne locate_advance
 push edi
 push esi
 mov edi,esi
 mov esi,edx
 mov ecx,{LENGTH + 1}
 repe cmpsw
 pop esi
 pop edi
 je locate_found
locate_advance:
 add ebx,0x2f
 jmp locate_next
locate_found:
 mov eax,ebx
 jmp locate_out
locate_none:
 xor eax,eax
locate_out:
 pop ebp
 pop ebx
 pop esi
 ret

# ESI = the World.  The record of this ending: new (state 1) unless it is already this World, Game and story in state 1..3 or 5 (the partner left).
fresh:
 mov eax,[E]
 cmp eax,1
 jb fresh_new
 cmp eax,5
 ja fresh_new
 cmp eax,4
 je fresh_new
 cmp esi,[E+4]
 jne fresh_new
 mov eax,[{GAME:#x}]
 cmp eax,[E+8]
 jne fresh_new
 mov eax,[{STORY:#x}]
 cmp eax,[E+16]
 jne fresh_new
 ret
fresh_new:
 xor eax,eax
 mov edi,E
 mov ecx,16
 rep stosd
 mov [E+4],esi
 mov eax,[{GAME:#x}]
 mov [E+8],eax
 mov eax,[{STORY:#x}]
 mov [E+16],eax
 mov dword ptr [E],1
 ret

# The barrier as the debrief helper's ``opened`` and ``done`` leave it, minus the popup.  ESI = the World.  Failure leaves everything as it is.
admit:
 cmp dword ptr [{POPUP:#x}],0
 jne admit_fail
 inc dword ptr [E+20]
 call {CONTEXT_ROUTINE:#x}
 test eax,eax
 jz admit_fail
 mov eax,[D+36]
 cmp eax,esi
 jne admit_fail
 mov eax,[D+40]
 cmp eax,[{GAME:#x}]
 jne admit_fail
 call {MEMBERS:#x}
 test eax,eax
 jz admit_fail
 mov dword ptr [D+32],0
 mov dword ptr [D],0
 mov eax,[D+36]
 mov [D+4],eax
 mov eax,[D+40]
 mov [D+8],eax
 mov eax,[D+44]
 mov [D+12],eax
 mov ecx,eax
 mov dword ptr [D+16],0
 mov eax,[ecx+0x130]
 mov [D+20],eax
 mov eax,[D+48]
 mov [D+24],eax
 mov dword ptr [D+28],1
 mov dword ptr [D],1
 mov byte ptr [ecx+0x104],3
 call {PUBLISH:#x}
 mov dword ptr [E],2
admit_fail:
 ret

# ---- World update (0x4fbf8e) ---------------------------------------------------------------------------------------------------------
update_hook:
 pushfd
 pushad
 mov eax,[E]
 test eax,eax
 jz update_out
 cmp eax,4
 jae update_out
 cmp esi,[{WORLD:#x}]
 jne update_out
 mov ebp,esp
 sub esp,544
 and esp,-16
 fxsave [esp]
 fninit
 fldcw [esp]
 cld
 push ebp
 call update_work
 pop ebp
 fxrstor [esp]
 mov esp,ebp
update_out:
 popad
 popfd
 jmp {prior[UPDATE]:#x}

update_work:
 mov esi,[{WORLD:#x}]
 cmp esi,[E+4]
 jne update_drop
 mov eax,[{GAME:#x}]
 cmp eax,[E+8]
 jne update_drop
 cmp eax,0
 je update_drop
 mov eax,[{STORY:#x}]
 cmp eax,[E+16]
 jne update_drop
 cmp dword ptr [{COOP:#x}],1
 jne update_drop
 cmp dword ptr [{CONTEXT:#x}],3
 jne update_drop
 cmp byte ptr [esi+{MULTIPLAYER:#x}],0
 je update_drop
 mov eax,[{J:#x}]
 sub eax,3
 cmp eax,7
 jbe update_ret
 cmp dword ptr [E],1
 je update_pending
 # state 2 or 3: the handoff has merged: nothing more for this World
 cmp dword ptr [D],1
 jne update_ret
 cmp esi,[D+4]
 jne update_ret
 mov eax,[D+32]
 cmp eax,2
 je update_retire
 cmp eax,3
 je update_retire
 mov eax,[{GAME:#x}]
 mov ecx,[eax+0xfe]
 cmp ecx,[D+12]
 jne update_ret
 cmp byte ptr [ecx+0x10b],1
 je update_open
 # the Guest only repairs its own record: nothing to do while it stands; consent and timer are the Host's (a Guest's record is never in state 3)
 cmp dword ptr [E],2
 jne update_ret
 cmp dword ptr [D+16],0
 jne update_ret
 cmp byte ptr [ecx+0x104],3
 je update_ret
update_open:
 cmp dword ptr [{POPUP:#x}],0
 jne update_ret
 mov eax,[B]
 test eax,eax
 jz started_no
 cmp eax,6
 jne update_ret
started_no:
 cmp dword ptr [E],3
 je consent
 cmp dword ptr [D+28],1
 jne update_ret
 call {CONTEXT_ROUTINE:#x}
 test eax,eax
 jz update_ret
 call {SAME_CONTEXT:#x}
 test eax,eax
 jz update_ret
 call {MEMBERS:#x}
 test eax,eax
 jz update_ret
 call {SAME_MEMBERS:#x}
 test eax,eax
 jz update_ret
 # An older server snapshot can regress the own record: republish, as the helper's ``complete`` does.
 mov ecx,[D+12]
 cmp byte ptr [ecx+0x104],3
 je ready_check
 mov byte ptr [ecx+0x104],3
 call {PUBLISH:#x}
 ret
ready_check:
 cmp dword ptr [D+52],1
 jne update_ret
 cmp dword ptr [D+32],0
 je latch
 cmp dword ptr [D+32],4
 jne update_ret
latch:
 mov dword ptr [D+32],4
 mov dword ptr [E],3
consent:
 # The game's own End Mission timer (Game+0x19d: +1 delay, +5 due time) still pending: it fires from the main loop.
 mov edx,[{GAME:#x}]
 cmp dword ptr [edx+{TIMER + 1:#x}],0
 jne update_ret
 inc dword ptr [E+12]
 cmp dword ptr [E+12],{LIMIT}
 ja update_retire
 # Exactly what the script action ``End Mission`` does (0x680bfb..0x680c44): delay 1, due = now + 1, queue the timer.
 lea esi,[edx+{TIMER:#x}]
 mov dword ptr [esi+1],1
 call {NOW:#x}
 add eax,1
 adc edx,0
 mov [esi+5],eax
 mov [esi+9],edx
 sub esp,8
 mov [esp],esi
 mov eax,esp
 lea ecx,[esp+4]
 push eax
 push dword ptr [{TIMERS + 4:#x}]
 push ecx
 mov ecx,{TIMERS:#x}
 call {QUEUE:#x}
 add esp,8
 ret
update_pending:
 # the ending ran but the admission failed or was refused: retry with no message window open and the handoff not started
 cmp dword ptr [{POPUP:#x}],0
 jne update_ret
 mov eax,[B]
 test eax,eax
 jz pending_go
 cmp eax,6
 jne update_ret
pending_go:
 jmp admit
update_retire:
 mov dword ptr [E],4
 ret
update_drop:
 mov dword ptr [E],0
update_ret:
 ret

# ---- the physical predicate of qualify (call 0x15db000: thiscall-like, ECX = the two arguments, AL = result) --------------------------------
physical:
 cmp dword ptr [E],2
 jb physical_prior
 cmp dword ptr [E],3
 ja physical_prior
 mov eax,[{WORLD:#x}]
 cmp eax,[E+4]
 jne physical_prior
 mov al,1
 ret
physical_prior:
 jmp {EXTRACTION:#x}

# ---- the turn executor's "player left" record (0x6360de) ---------------------------------------------------------------------------
# Entered by call: ECX = the Client, [esp+4] = the leaver's DPID; the previous target (peer_left's leave_call) is left by jmp, so the caller's
# return address, ECX and the argument reach it unchanged.  Everything is saved; no FPU or string instruction is used.
leave_hook:
 pushfd
 pushad
 cmp dword ptr [{COOP:#x}],1
 jne leave_out
 mov eax,[E]
 dec eax
 cmp eax,2
 ja leave_out
 mov esi,[{WORLD:#x}]
 test esi,esi
 jz leave_out
 cmp esi,[E+4]
 jne leave_out
 mov edx,[{GAME:#x}]
 test edx,edx
 jz leave_out
 cmp edx,[E+8]
 jne leave_out
 # a handoff that has started is left alone (consent 2 or 3 is the merge itself)
 mov eax,[B]
 test eax,eax
 jz leave_free
 cmp eax,6
 jne leave_out
leave_free:
 cmp dword ptr [E],1
 je leave_retire
 cmp dword ptr [D],1
 jne leave_retire
 cmp esi,[D+4]
 jne leave_retire
 mov ecx,[edx+0xfe]
 cmp ecx,[D+12]
 jne leave_retire
 cmp dword ptr [D+16],0
 jne leave_retire
 cmp dword ptr [D+28],1
 jne leave_retire
 mov eax,[D+32]
 cmp eax,2
 je leave_out
 cmp eax,3
 je leave_out
 # the silent barrier of this ending: taken back, so that this tick's stock last-player check runs
 mov dword ptr [D],0
 mov dword ptr [D+28],0
 mov dword ptr [D+32],0
 cmp byte ptr [ecx+0x104],3
 jne leave_retire
 mov byte ptr [ecx+0x104],{READY_IDLE}
leave_retire:
 mov dword ptr [E],5
leave_out:
 popad
 popfd
 jmp {prior[LEAVE]:#x}

# ---- the global runtime reset (call 0x16063b8) -------------------------------------------------------------------------------------------
reset_hook:
 mov dword ptr [E],0
 mov dword ptr [E+4],0
 mov dword ptr [E+8],0
 mov dword ptr [E+12],0
 mov dword ptr [E+16],0
 mov dword ptr [E+20],0
 jmp {prior[RESET]:#x}

.balign 4
{names}'''


def build(address, prior):
    machine, labels = emitter.assemble(source(prior), address, 'end_hook')
    if len(machine) > hotfix.PAGE:
        raise ValueError('Bounded silent ending page exceeded')
    return machine + bytes(hotfix.PAGE - len(machine)), labels


def plan(raw):
    prior = verify(raw)
    machine, labels = build(hotfix.next_page_address(raw), prior)
    return machine, [(END, b'\xe9' + hotfix.rel32(END, labels['end_hook'])),
                     (UPDATE, b'\xe9' + hotfix.rel32(UPDATE, labels['update_hook'])),
                     (RESET, b'\xe8' + hotfix.rel32(RESET, labels['reset_hook'])),
                     (QUALIFY_CALL, b'\xe8' + hotfix.rel32(QUALIFY_CALL, labels['physical'])),
                     (LEAVE, b'\xe8' + hotfix.rel32(LEAVE, labels['leave_hook']))]


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)
