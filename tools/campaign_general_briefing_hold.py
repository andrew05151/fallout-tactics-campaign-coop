"""Release V1: a briefing page an event opens (a General in a Bunker) holds the shared World until both players have closed it.

In single player the World stands still while the Pip-Boy is open (the stock code raises the pause counter).  The multiplayer World
update ignores that counter, and neither message hold applies (this page is not the message window), so in co-op the World ran on while
the players read, and one player could walk while the other was still reading.

**Which pages.**  Only the two methods of the local player listener that open the Briefings page: the General's event (``0x477510``, its
call at ``0x47765d``) and the holodisk that is read (``0x476c40``, its call at ``0x476c48``).  Both are reached from a World tick, so
both games open the page on the same tick.  A page a player opens himself (keys, buttons, the objective notice on the screen) goes by
other callers and holds nothing.  The START MISSION briefing has its own hold and its own caller.
The holodisk method belongs to the item class ``Holodisk``; by the map data no shipped map places or references such an item (its two
templates, ``mis03_notebook`` and ``mis09_Holodisk``, are unused), so in the shipped campaign only the General's call opens a page.

**Hold.**  Nothing new: the page is one more occurrence of ``campaign_blocking_message_ack``.  At the event it is counted on both games
exactly as an authored message window is (same words, same tick); that layer then stops the World, refuses orders, waits for the
partner's record, releases when the partner is really gone, and forgets everything in a new World.  This layer only supplies the two
things the message window supplies there: the occurrence, and the moment this game's player is back in play (screen mode 0 or 14: the
Pip-Boy, whichever of its pages he moved to, is closed), which it reports by naming a closed window.  Nothing is stored in a Save.

**The Host's clock.**  The stock update lets the Host's Server issue turns (``0x4fc059``) before it asks whether the World may step
(``0x4fc060``), so refusing the step alone leaves the turns piling up, and both games play the whole held time at once on release.  A
message window stops the Host's update before that (``campaign_popup_pause`` and, while it waits for the partner, the acknowledgement
layer); this page has no window of that kind.  So while the page is the current occurrence and the Host's own page is open, the Host's
update leaves at ``0x4fbf99``: behind every hold and record of the ``0x4fbf8e`` chain, which keeps running, and before the time is taken,
under the conditions of ``campaign_popup_pause``.  The next update's time step is capped by the World (``+0x2bd``).

**Notice.**  While this player is back and the partner is not, the existing notice "Wait for the other player." is posted.

State ``campaign_alpha5_state.V1_GENERAL``: +0 World of the occurrence, +4 its tick, +8 its number (0 none), +12 1 while this game's
page is open, +16 1 once the notice was posted; counters +20 pages counted, +24 closes reported, +28 Host updates held before the Server clock.  No assembler is imported by the
launcher.
"""
from tools import campaign_alpha5_state as alpha5
from tools import campaign_blocking_message_ack as ack
from tools import campaign_hotfix_layer as hotfix
from tools import campaign_refusal_notice as notice
from tools import campaign_transfer_scratch as scratch
from tools.campaign_session_lifecycle import offset

STATE = alpha5.V1_GENERAL
STATE_BYTES = 0x40
G_WORLD, G_TICK, G_NUMBER, G_OPEN, G_POSTED, ARMS, CLOSES, HOLDS = (STATE + 4 * n for n in range(8))
# The acknowledgement layer's words, where ``campaign_transfer_scratch`` moved them (its module constants keep the old addresses).
(W, ARMED, OWN, ACKED, WINDOW, LAST_SEND, POLL, DEBRIEF_NUMBER, ARM_TICK, PREV_TICK, PENDING, PENDING_TICK, GONE_COUNT, RESEND,
 DEBRIEF_WAIT, DEBRIEF_ACK) = (address - scratch.OLD + scratch.NEW for address in (
     ack.W, ack.ARMED, ack.OWN, ack.ACKED, ack.WINDOW, ack.LAST_SEND, ack.POLL, ack.DEBRIEF_NUMBER, ack.ARM_TICK, ack.PREV_TICK,
     ack.PENDING, ack.PENDING_TICK, ack.GONE_COUNT, ack.RESEND, ack.DEBRIEF_WAIT, ack.DEBRIEF_ACK))
OPEN = 0x471ad0                                  # Game: show screen (ECX Game, mode; callee pops)
GAME_VTABLE, MODE = 0x801ac8, 0x156
BRIEFINGS = 0xb
TICK = 0x7fc14c                                  # GetTickCount import
GENERAL_CALL, HOLODISK_CALL = 0x47765d, 0x476c48
CONTEXT = {GENERAL_CALL: bytes.fromhex('8b4c240c' '6a0b' '81c106ffffff'),       # mov ecx,listener ; push 0xb ; add ecx,-0xfa
           HOLODISK_CALL: bytes.fromhex('6a0b' '81c106ffffff')}
UPDATE = ack.UPDATE
# Behind the whole 0x4fbf8e chain, before the update takes the time: the two stock instructions there, and the stock exit.
SERVER_SITE, SERVER_NEXT = 0x4fbf99, 0x4fbfa3
SERVER_OLD = bytes.fromhex('8b542410' '8b8edf020000')          # mov edx,[esp+0x10] ; mov ecx,[esi+0x2df]
HOOK_SPANS = ((GENERAL_CALL, 5), (HOLODISK_CALL, 5), (UPDATE, 5), (SERVER_SITE, len(SERVER_OLD)))


def verify(raw):
    alpha5.verify_free(raw, STATE, STATE_BYTES)
    for site, before in CONTEXT.items():
        at = offset(raw, site - len(before), len(before) + 5)
        if raw[at:at + len(before)] != before or raw[at + len(before)] != 0xe8 or hotfix.jump_target(raw, site) != OPEN:
            raise ValueError(f'Exact stock briefing page call required at {site:#x}')     # also refuses a second application
    at = offset(raw, ack.ARM, 1)
    if raw[at] != 0xe9:
        raise ValueError('The message acknowledgement layer is required')
    page = offset(raw, hotfix.jump_target(raw, ack.ARM) & ~(hotfix.PAGE - 1), hotfix.PAGE)
    if ARMED.to_bytes(4, 'little') not in raw[page:page + hotfix.PAGE]:
        raise ValueError('The acknowledgement words are not where this layer writes them')
    at = offset(raw, SERVER_SITE, len(SERVER_OLD))
    if raw[at:at + len(SERVER_OLD)] != SERVER_OLD:
        raise ValueError('Exact stock World update time step required')
    at = offset(raw, UPDATE, 5)
    if raw[at] != 0xe9 or hotfix.jump_target(raw, UPDATE) < 0x1000000:
        raise ValueError('Exact earlier World update route required')
    return hotfix.jump_target(raw, UPDATE)


def source(previous):
    clear = ''.join(f' mov dword ptr [{a:#x}],0\n' for a in (
        ARMED, OWN, ACKED, WINDOW, DEBRIEF_NUMBER, ARM_TICK, PREV_TICK, PENDING, PENDING_TICK, GONE_COUNT, RESEND, DEBRIEF_WAIT,
        DEBRIEF_ACK))
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global arm, update, server

# The listener is about to show the Briefings page (inside a World tick, on both games).  Every register and the flags are kept.
arm:
 pushfd
 pushad
 cld
 cmp dword ptr [{ack.COOP:#x}],1
 jne arm_out
 mov esi,[{ack.WORLD:#x}]
 test esi,esi
 jz arm_out
 cmp byte ptr [esi+{ack.MULTIPLAYER:#x}],0
 je arm_out
 # a second page in the same tick (both soldiers talk at once): one occurrence covers both.  Judged by lockstep facts only.
 mov edx,[esi+{ack.COUNTER:#x}]
 cmp esi,[{G_WORLD:#x}]
 jne arm_new
 cmp edx,[{G_TICK:#x}]
 jne arm_new
 mov eax,[{G_NUMBER:#x}]
 cmp eax,[{ARMED:#x}]
 je arm_out
arm_new:
 # the acknowledgement record belongs to one World, as its own arming does it
 cmp esi,[{W:#x}]
 je arm_bound
 mov [{W:#x}],esi
{clear}arm_bound:
 mov eax,[{ARMED:#x}]
 cmp dword ptr [{WINDOW:#x}],0
 je arm_count
 mov [{OWN:#x}],eax          # a tracked message window: replaced, as a new window replaces it (identical on both games)
 mov dword ptr [{WINDOW:#x}],0
arm_count:
 inc eax
 mov [{ARMED:#x}],eax
 mov ecx,[{ARM_TICK:#x}]
 mov [{PREV_TICK:#x}],ecx
 mov [{ARM_TICK:#x}],edx
 mov dword ptr [{DEBRIEF_WAIT:#x}],0
 mov dword ptr [{DEBRIEF_ACK:#x}],0
 cmp [{PENDING:#x}],eax
 jne arm_timer
 cmp [{PENDING_TICK:#x}],edx
 jne arm_timer
 mov [{ACKED:#x}],eax         # the partner's record arrived first
arm_timer:
 mov ecx,[{POLL:#x}]
 sub ecx,{ack.REFRESH}
 mov [{LAST_SEND:#x}],ecx
 mov dword ptr [{GONE_COUNT:#x}],0
 mov [{G_WORLD:#x}],esi
 mov [{G_TICK:#x}],edx
 mov [{G_NUMBER:#x}],eax
 mov dword ptr [{G_OPEN:#x}],1
 mov dword ptr [{G_POSTED:#x}],0
 inc dword ptr [{ARMS:#x}]
arm_out:
 popad
 popfd
 jmp {OPEN:#x}

# World update, in front of the acknowledgement layer's.  ESI = the World.  Every register and the flags are passed on.
update:
 pushfd
 pushad
 cld
 mov ebx,[{G_NUMBER:#x}]
 test ebx,ebx
 jz update_out
 cmp esi,[{G_WORLD:#x}]
 jne update_drop
 cmp esi,[{W:#x}]            # zeroed by a session reset or a transition
 jne update_drop
 cmp ebx,[{ARMED:#x}]
 jne update_over                 # a later message window covers this page
 cmp dword ptr [{G_OPEN:#x}],0
 je update_closed
 mov eax,[{ack.GAME:#x}]
 test eax,eax
 jz update_out
 cmp dword ptr [eax],{GAME_VTABLE:#x}
 jne update_out
 mov eax,[eax+{MODE:#x}]
 test eax,eax
 jz update_close
 cmp eax,14
 jne update_out
update_close:
 mov dword ptr [{G_OPEN:#x}],0
 mov dword ptr [{WINDOW:#x}],1   # no window has this address: that layer takes it as dismissed here and sends its record
 inc dword ptr [{CLOSES:#x}]
 jmp update_out
update_closed:
 cmp [{ACKED:#x}],ebx
 jae update_over
 call dword ptr [{TICK:#x}]
 mov [{notice.POST_TICK:#x}],eax
 mov dword ptr [{notice.KIND:#x}],{notice.WAIT}
 mov dword ptr [{G_POSTED:#x}],1
 jmp update_out
update_over:
 cmp dword ptr [{G_POSTED:#x}],0
 je update_drop
 cmp dword ptr [{notice.KIND:#x}],{notice.WAIT}
 jne update_drop
 mov dword ptr [{notice.KIND:#x}],0
update_drop:
 mov dword ptr [{G_NUMBER:#x}],0
update_out:
 popad
 popfd
 jmp {previous:#x}

# Behind every hold of the update, before the Server clock.  ESI = the World.  Only EAX and the flags are used, both free here
# (the stock code loads EAX and sets the flags again before it reads either).  The update above has already noted a closed page.
server:
 cmp dword ptr [{ack.COOP:#x}],1
 jne server_run
 cmp dword ptr [{G_NUMBER:#x}],0
 je server_run
 cmp dword ptr [{G_OPEN:#x}],0
 je server_run
 cmp esi,[{ack.WORLD:#x}]
 jne server_run
 cmp esi,[{G_WORLD:#x}]
 jne server_run
 cmp esi,[{W:#x}]
 jne server_run
 mov eax,[{G_NUMBER:#x}]
 cmp eax,[{ARMED:#x}]
 jne server_run
 cmp byte ptr [esi+{ack.MULTIPLAYER:#x}],0
 je server_run
 mov eax,[{ack.J:#x}]
 sub eax,3
 cmp eax,7
 jbe server_run
 mov eax,[esp+{ack.ARGUMENT:#x}]
 test eax,eax
 jz server_run
 cmp dword ptr [eax],{ack.CLIENT_VTABLE:#x}
 jne server_run
 cmp dword ptr [eax+{ack.SERVER:#x}],0
 je server_run
 inc dword ptr [{HOLDS:#x}]
 jmp {ack.LEAVE:#x}
server_run:
 mov edx,[esp+0x10]
 mov ecx,[esi+0x2df]
 jmp {SERVER_NEXT:#x}
'''


def build(address, previous):
    from tools import campaign_freeport_debrief_patch as emitter
    machine, labels = emitter.assemble(source(previous), address, 'arm')
    if len(machine) > hotfix.PAGE:
        raise ValueError(f'Bounded page exceeded ({len(machine)})')
    return machine + bytes(hotfix.PAGE - len(machine)), labels


def plan(raw):
    previous = verify(raw)
    machine, labels = build(hotfix.next_page_address(raw), previous)
    patches = [(GENERAL_CALL, b'\xe8' + hotfix.rel32(GENERAL_CALL, labels['arm'])),
               (HOLODISK_CALL, b'\xe8' + hotfix.rel32(HOLODISK_CALL, labels['arm'])),
               (UPDATE, b'\xe9' + hotfix.rel32(UPDATE, labels['update'])),
               (SERVER_SITE, b'\xe9' + hotfix.rel32(SERVER_SITE, labels['server']) + b'\x90' * (len(SERVER_OLD) - 5))]
    return machine, patches


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)
