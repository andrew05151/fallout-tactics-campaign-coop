"""Release V1: a conversation whose partner is lost no longer holds the Host's World for good.

A shared conversation (records ``0x945000`` Mission 1, ``0xa45000`` Bunkers, ``0xb45000`` and ``0xc45000`` the later missions) holds both
Worlds from its opening until the two games have closed it step by step, each step an answer to the partner's (``D+0xb0`` own phase,
``D+0xc4`` the partner's).  A Guest whose game ended while the window was open never answers.  "Player X has left the game." is a World
turn, so the held Host was not told either: DONE did nothing, Escape closed the window but not the hold, and only EXIT TO MAIN was left
(native Wine, 2026-12-23, Mission 1).  Films, message windows, debriefings and the General's briefing already ask the Host's Server.

This layer asks it for conversations.  At the World update head, every frame, also of a held World, while the record of the current
context holds this World for this game's Client and this game is the Host: when the Server's member list has had fewer than two active
members for ``FRAMES`` consecutive frames (``campaign_blocking_message_ack.census_source``, its count), the conversation ends here as it
does after its last step:

* the window, if it is still the one on the screen, is closed by the stock Done, called as the record's own close calls it (``D+0xb8``
  closed once, ``D+0xbc`` this call is the record's);
* the record takes the values of a finished conversation: cleaned up (``D+0xd0`` = 2), completed (``D+0xd4`` = 1), phase 1, no hold.

The World then runs, the leave turn is carried out and the original end screen after a lost partner follows, as in ordinary play.  While
another screen is up (a trade over the conversation, the game menu: interface mode not 0, though the window word is empty) or the record's
merchant session is not over, nothing is done and the test comes back every frame; a trade without its partner is ended by its own
recovery timer (``campaign_bunker_dialogue_recovery``).  A partner who is only slow stays in the list and is waited for without limit.
A Guest that loses its Host gets the original box from the network pump.

State (``campaign_alpha5_state.V1_CONVERSATION``): ``+0`` consecutive frames with the partner gone, ``+4`` conversations ended this way.
"""
from tools import campaign_alpha5_state as state
from tools import campaign_blocking_message_ack as message
from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_hotfix_layer as hotfix
from tools.campaign_session_lifecycle import offset

COOP, CONTEXT, WORLD, GAME, J = 0x948000, 0xd02000, 0x8bc564, 0x8bc384, 0x1581dc0
RECORDS = {0: 0x945000, 1: 0xa45000, 2: 0xb45000, 3: 0xc45000}
MERCHANT = 0xa45258                                              # the merchant session on the Bunker record: 0 none, 2 open
HEAD = 0x4fbf76                                                  # the World update head (ESI = the World)
SPEECH_DONE, SPEECH_VTABLE, SPEECH_MODE = 0x4cffd0, 0x807d2c, 12
CLIENT_VTABLE, SERVER = message.CLIENT_VTABLE, message.SERVER
FRAMES = message.GONE
COUNT, ENDED = state.V1_CONVERSATION, state.V1_CONVERSATION + 4
HOOK_SPANS = ((HEAD, 6),)


def verify(raw):
    at = offset(raw, HEAD, 6)
    if raw[at] != 0xe9 or raw[at + 5] != 0x90 or hotfix.jump_target(raw, HEAD) < 0x1000000:
        raise ValueError('Exact earlier World update head route required')
    if raw[offset(raw, SPEECH_DONE, 1)] != 0xe9:
        raise ValueError('Shared conversation Done route required')
    state.verify_free(raw, state.V1_CONVERSATION, 16)
    return hotfix.jump_target(raw, HEAD)


def source(previous):
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global head
head:
 pushfd
 pushad
 cld
 cmp dword ptr [{COOP:#x}],1
 jne apart
 test esi,esi
 jz apart
 cmp esi,[{WORLD:#x}]
 jne apart
 # EBP = the conversation record of this context
 mov eax,[{CONTEXT:#x}]
 mov ebp,{RECORDS[0]:#x}
 test eax,eax
 jz chosen
 mov ebp,{RECORDS[1]:#x}
 dec eax
 jz chosen
 mov ebp,{RECORDS[2]:#x}
 dec eax
 jz chosen
 mov ebp,{RECORDS[3]:#x}
 dec eax
 jnz apart
chosen:
 cmp dword ptr [ebp],2
 jne apart
 cmp dword ptr [ebp+0x58],1
 jne apart
 cmp [ebp+4],esi
 jne apart
 mov edx,[{GAME:#x}]
 test edx,edx
 jz apart
 cmp [ebp+8],edx
 jne apart
 mov ecx,[edx+0xfe]
 test ecx,ecx
 jz apart
 cmp [ebp+0xa0],ecx
 jne apart
 cmp dword ptr [ecx],{CLIENT_VTABLE:#x}
 jne apart
 cmp dword ptr [ecx+{SERVER:#x}],0
 je apart
 mov eax,[{J:#x}]
 sub eax,3
 cmp eax,7
 jbe apart
 push ebp
 call census                             # clobbers EBP
 pop ebp
 test eax,eax
 jz apart
 cmp dword ptr [{COUNT:#x}],{FRAMES}
 jae gone
 inc dword ptr [{COUNT:#x}]
 jmp pass
gone:
 mov edx,[{GAME:#x}]
 mov ecx,[edx+0x136]
 test ecx,ecx
 jnz window
 # setMode empties this word at every change of screen: a trade or a menu has none either
 cmp dword ptr [edx+0x156],0
 jne pass
 cmp ebp,{RECORDS[1]:#x}
 jne finished
 cmp dword ptr [{MERCHANT:#x}],0
 jne pass
 jmp finished
window:
 cmp ecx,[ebp+0x24]
 jne pass
 cmp dword ptr [edx+0x156],{SPEECH_MODE}
 jne pass
 cmp dword ptr [ecx],{SPEECH_VTABLE:#x}
 jne pass
 cmp dword ptr [ebp+0xb8],0
 jne pass
 inc dword ptr [ebp+0xb8]
 mov dword ptr [ebp+0xbc],1
 push 0
 call {SPEECH_DONE:#x}
 mov dword ptr [ebp+0xbc],0
finished:
 mov dword ptr [ebp+0xb8],1
 mov dword ptr [ebp+0xd0],2
 mov dword ptr [ebp+0xd4],1
 mov dword ptr [ebp+0xb0],1
 mov dword ptr [ebp+0x58],0
 inc dword ptr [{ENDED:#x}]
apart:
 mov dword ptr [{COUNT:#x}],0
pass:
 popad
 popfd
 jmp {previous:#x}
{message.census_source()}
'''


def build(address, previous):
    machine, labels = emitter.assemble(source(previous), address, 'head')
    if len(machine) > hotfix.PAGE:
        raise ValueError('Bounded conversation page exceeded')
    return machine + bytes(hotfix.PAGE - len(machine)), labels


def plan(raw):
    previous = verify(raw)
    machine, labels = build(hotfix.next_page_address(raw), previous)
    return machine, [(HEAD, b'\xe9' + hotfix.rel32(HEAD, labels['head']) + b'\x90')]


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)
