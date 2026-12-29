"""Release V1: a partner lost during a mission's shared debriefing no longer leaves the Host in the finished mission.

The debriefing is a two-sided Done barrier (``campaign_debrief_patch`` and its copies for the later contexts).  While it is
admitted for the live World, its ``competitive`` hook skips the original last-team check (``0x4fcaff`` ->  ``0x4fd320``), so
that one player's ordinary End Mission does not end the other's game.  Its completion needs both players in the Client's
list.  A Guest that is lost after the Host pressed Done therefore left the Host with a barrier that can never complete and
a check that is never made again: "Has left the game.", the Guest's soldiers die, and neither the World Map nor an end
screen follows.

This layer makes the original last-team check again when the partner is gone and no ending handoff has begun.  The Host then
gets the ordinary ending after a lost partner; nothing new is decided about the mission or the campaign.

The barrier's own completion is no reason to keep out.  After both Dones the mission script waits about three seconds of World
time before ``End Mission``, and a partner lost in that window fails the handoff's member test: in contexts 2 and 3 ``End
Mission`` is then skipped for good, with the consent word already 4 (Neon review of the frozen candidate, finding 1).  With
both players present the check is never lifted (the Server's list has two), and in an ordinary ending the Guest cannot leave
before the Host's handoff has begun: ``campaign_paired_ending`` holds the Guest's ``End Mission`` until the Host's campaign
writer has succeeded.

All of the following must hold, else the accepted chain is entered unchanged:

* co-op, the World asking is the live multiplayer World;
* the debrief barrier of this context (``campaign_blocking_message_ack.BARRIER``) is admitted for this World, Game and Client;
* this game is the Host (the Client owns a Server); a Guest that loses its Host gets the original box from the network pump;
* the Server's member list holds fewer than two active members (``campaign_blocking_message_ack.census_source``, the verdict
  the message hold and the finale gate use; the Client's list keeps both entries after a leave, seen natively).  No frame count
  is kept: the lift only lets the original check run, and that check ends nothing while both teams are alive;
* no co-op transition is running (``J`` 3..10);
* no ending handoff has begun or ended.  Contexts 2 and 3: the consent word ``D+32`` is not 1, 2 or 3 (the handoff's own
  marks: merging, merged, failed) and the handoff record ``B`` +0 is 0 or 6.  Context 0 (Mission 1) has no ``B``: its record
  ``T`` (``0x91f0a0``) is 0, or 10 (``End Mission`` was tried and its gate failed: nothing was handed over).

Endings without a debriefing window (``campaign_silent_ending``) take their own barrier back at the leave itself and are not
affected: their barrier is no longer admitted when the check is asked.
"""
from tools import campaign_blocking_message_ack as message
from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_hotfix_layer as hotfix
from tools.campaign_session_lifecycle import offset

COOP, CONTEXT, WORLD, GAME, MULTIPLAYER = 0x948000, 0xd02000, 0x8bc564, 0x8bc384, 0x7c9
J, B = 0x1581dc0, 0x15a3000
T = 0x91f0a0                           # Mission 1's End Mission handoff record (campaign_handoff_patch)
CLIENT_VTABLE, SERVER = 0x824ec0, 0x248
SITE, CHECK, CONTINUE = 0x4fcaff, 0x4fd320, 0x4fcb04
HOOK_SPANS = ((SITE, 5),)


def verify(raw):
    """The last-team check is already behind the debrief barriers' chain: a jump, and the continuation after it."""
    if raw[offset(raw, SITE, 1)] != 0xe9:
        raise ValueError(f'Debrief competitive chain required at {SITE:#x}')
    at = offset(raw, CONTINUE, 2)
    if raw[at:at + 2] != b'\x84\xc0':                       # test al,al: the check's result is read here
        raise ValueError(f'Exact last-team check continuation required at {CONTINUE:#x}')
    return hotfix.jump_target(raw, SITE)


def source(previous):
    barrier = message.BARRIER
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global check

# Entered by jmp at 0x4fcaff: ECX = the World.  Every register and flag reaches both continuations unchanged.
check:
 pushfd
 pushad
 cmp dword ptr [{COOP:#x}],1
 jne keep
 cmp ecx,[{WORLD:#x}]
 jne keep
 test ecx,ecx
 jz keep
 cmp byte ptr [ecx+{MULTIPLAYER:#x}],0
 je keep
 # EDI = the debrief barrier of this context
 mov eax,[{CONTEXT:#x}]
 mov edi,{barrier[0]:#x}
 test eax,eax
 jz chosen
 mov edi,{barrier[2]:#x}
 cmp eax,2
 je chosen
 mov edi,{barrier[3]:#x}
 cmp eax,3
 jne keep
chosen:
 cmp dword ptr [edi],1
 jne keep
 cmp [edi+4],ecx
 jne keep
 mov edx,[{GAME:#x}]
 test edx,edx
 jz keep
 cmp [edi+8],edx
 jne keep
 mov ebx,[edx+0xfe]
 test ebx,ebx
 jz keep
 cmp [edi+12],ebx
 jne keep
 cmp dword ptr [ebx],{CLIENT_VTABLE:#x}
 jne keep
 # the Host, without its partner
 cmp dword ptr [ebx+{SERVER:#x}],0
 je keep
 mov ecx,ebx
 push edi
 call census                             # clobbers EDI
 pop edi
 test eax,eax
 jz keep
 mov eax,[{J:#x}]
 sub eax,3
 cmp eax,7
 jbe keep
 # no handoff begun or ended: Mission 1 by its own record T, the later contexts by the consent word and B
 cmp dword ptr [{CONTEXT:#x}],0
 jne later
 mov eax,[{T:#x}]
 test eax,eax
 jz lift
 cmp eax,10
 je lift
 jmp keep
later:
 mov eax,[edi+32]
 dec eax
 cmp eax,2
 jbe keep
 mov eax,[{B:#x}]
 test eax,eax
 jz lift
 cmp eax,6
 jne keep
lift:
 popad
 popfd
 call {CHECK:#x}
 jmp {CONTINUE:#x}
keep:
 popad
 popfd
 jmp {previous:#x}
{message.census_source()}
'''


def build(address, previous):
    machine, labels = emitter.assemble(source(previous), address, 'check')
    if len(machine) > hotfix.PAGE:
        raise ValueError('Bounded debrief partner page exceeded')
    return machine + bytes(hotfix.PAGE - len(machine)), labels


def plan(raw):
    previous = verify(raw)
    machine, labels = build(hotfix.next_page_address(raw), previous)
    return machine, [(SITE, b'\xe9' + hotfix.rel32(SITE, labels['check']))]


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)
