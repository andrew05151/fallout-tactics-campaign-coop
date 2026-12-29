"""M16-M20 preparation: the end of the Calculator (``mission26``): the victory film waits for the conversation before it, and no Save after the sacrifice.

**The film (Sol review 1, F2).**  All five endings are ``Force Speech``, ``Play Bink Movie``, ``End Mission``.  The film hold
(``campaign_cinematic_playback``) accepts a film only while the own ready byte ``Client+0x104`` is 1.  The conversation's close protocol
(``campaign_presentation_close_probe.advance_close``: 25/26/27, then 1) is still running when the World resumes, and it runs in the World update, which a
refused film (fault 3) stops for good.  The wait is for that state now, not for a time:

* the film action's **step** (its vtable slot ``FILM_STEP``, stock ``0x68c9a0``: "start once, then ask whether it is finished") answers "not yet" at the
  first attempt, always and on both games, so that both stop after the same World tick.  The action is not started; the trigger asks again;
* the **turn gate** ``0x4fc0c5`` (the World update asks the Client for the next turn) answers "no turn yet", as in any network pause, until this game's
  byte is 1 and the partner's is 1 or already that of its film (4..18).  The update's head, where the close protocol runs, goes on every frame.  The next
  turn then starts the film on both games in the same tick (an attempt later than that tick, because another conversation came first, waits again).
  A release is asked again every frame until that turn has really been taken, and the film also needs both members in the Client's list at that moment: the
  request may have no turn yet, the Guest may be lost meanwhile, and the turn itself may carry the Guest's leave (Sol review 2);
* no partner (it left): turns go on and the film stays unstarted, so that the leave is executed and the peer-left rules end the mission.  The leave record
  itself needs a turn, and only that turn takes the Guest out of the Client's list, so the Host asks its Server's list first, as the blocking message hold
  does (``campaign_blocking_message_ack.census_source``, ``GONE`` frames in a row).  Found natively: without it the Host waited for good.  A Guest that loses
  the Host gets the original "Connection to server was lost" from the network pump.

**Save (F4).**  The original marks the death of the brain extractor's user in the World (``World+0x517``, set by the death routine at ``0x542c3a``).  The
user itself (``World+0x513/0x515``) is not saved, so a saved World could not tell the sacrifice from a defeat.  From that death on the Host's Save is
refused in the game's own way (the writer ``0x4be496`` answers 0: "Failed to save file").

Only in a co-op multiplayer World of context 3 whose admitted story is 26; everything else goes to the previous target unchanged.

``W`` (``0xd2c780``, 32 bytes of the Alpha 5 state block, loader-zeroed, never saved): +0 state (0 idle, 1 waiting, 2 released), +4 World, +8 World tick of
the last refusal, +12 refusals, +16 frames without a turn, +20 releases, +24 Saves refused, +28 frames in a row with the partner gone.
"""
import struct

from tools import campaign_alpha5_state as alpha5
from tools import campaign_blocking_message_ack as message
from tools import campaign_direct_departure as departure
from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_hotfix_layer as hotfix
from tools.campaign_session_lifecycle import offset

COOP, CONTEXT, WORLD, MULTIPLAYER, STORY = 0x948000, 0xd02000, 0x8bc564, 0x7c9, 0x1540f64
GAME = departure.GAME
CALCULATOR = 26
W = alpha5.BLOCK + 0x780
READABLE = departure.READABLE
GONE, SERVER = message.GONE, message.SERVER
FILM_TABLE = 0x82ba98                  # the vtable of ``Play Bink Movie``: +0x28 step, +0x3c execute (0x688d20)
FILM_STEP, STEP = FILM_TABLE + 0x28, 0x68c9a0
EXECUTE_SLOT, EXECUTE = FILM_TABLE + 0x3c, 0x688d20
STEP_BYTES = bytes.fromhex('568bf18a460484c07533')         # push esi ; mov esi,ecx ; mov al,[esi+4] (started) ; test al,al ; jne
TURN = 0x4fc0c5
SAVE, SAVE_ARGUMENTS = 0x4be496, 20
EXTRACTED = 0x517
EXTRACTED_SITE, EXTRACTED_BYTES = 0x542c3a, bytes.fromhex('c6801705000001')      # mov byte ptr [eax+0x517],1
TICK = 0x2eb
AGAIN = 1                              # a running trigger is asked every World tick: the attempt after a release is the next tick's, any later one waits again
HOOK_SPANS = ((FILM_STEP, 4), (TURN, 5), (SAVE, 5))


def verify(raw):
    for site, expected in ((FILM_STEP, struct.pack('<I', STEP)), (EXECUTE_SLOT, struct.pack('<I', EXECUTE)), (STEP, STEP_BYTES),
                           (EXTRACTED_SITE, EXTRACTED_BYTES)):
        at = offset(raw, site, len(expected))
        if raw[at:at + len(expected)] != expected:
            raise ValueError(f'Exact film action or extractor bytes required at {site:#x}')      # also refuses a second application
    for site in (TURN, SAVE):
        if raw[offset(raw, site, 1)] != 0xe8:
            raise ValueError(f'Exact earlier call required at {site:#x}')
    alpha5.verify_free(raw, W, 0x20)
    return {site: hotfix.jump_target(raw, site) for site in (TURN, SAVE)}


def source(prior):
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global film_step,turn_gate,save_gate
.equ W,{W:#x}

# EAX = the World when this is the co-op Calculator, else 0.  Nothing else changes but the flags.
calculator:
 cmp dword ptr [{COOP:#x}],1
 jne elsewhere
 cmp dword ptr [{CONTEXT:#x}],3
 jne elsewhere
 cmp dword ptr [{STORY:#x}],{CALCULATOR}
 jne elsewhere
 mov eax,[{WORLD:#x}]
 test eax,eax
 jz elsewhere
 cmp byte ptr [eax+{MULTIPLAYER:#x}],0
 je elsewhere
 ret
elsewhere:
 xor eax,eax
 ret

# The film action's step (thiscall, AL = finished).  The first attempt is always answered "not yet".
film_step:
 cmp byte ptr [ecx+4],0
 jne film_stock
 call calculator
 test eax,eax
 jz film_stock
 mov edx,[eax+{TICK:#x}]
 cmp dword ptr [W],2
 jne film_wait
 cmp eax,[W+4]
 jne film_wait
 sub edx,[W+8]
 cmp edx,{AGAIN}
 ja film_wait
 # the turn of this very tick may have carried the Guest's leave: then the film must not start
 mov edx,[{GAME:#x}]
 test edx,edx
 jz film_wait
 mov edx,[edx+0xfe]
 test edx,edx
 jz film_wait
 cmp dword ptr [edx+0x146],2
 jne film_wait
 mov dword ptr [W],0
film_stock:
 jmp {STEP:#x}
film_wait:
 mov edx,[eax+{TICK:#x}]
 mov [W+8],edx
 mov [W+4],eax
 mov dword ptr [W],1
 inc dword ptr [W+12]
 xor eax,eax
 ret

# The World update's request for the next turn (ECX = the Client, ESI = the World, AL = a turn was taken).
turn_gate:
 cmp dword ptr [W],0
 je turn_prior
 pushad
 cmp esi,[W+4]
 jne turn_drop
 # released: everything is asked again until the released turn has really been taken (the request below may still have none)
 cmp dword ptr [W],2
 jne turn_asked
 mov eax,[esi+{TICK:#x}]
 sub eax,[W+8]
 cmp eax,{AGAIN}
 ja turn_drop
turn_asked:
 mov edi,ecx
 call calculator
 cmp eax,esi
 jne turn_drop
 cmp dword ptr [edi+{SERVER:#x}],0
 je turn_settled
 push edi
 mov ecx,edi
 call census
 pop edi
 test eax,eax
 jz turn_present
 inc dword ptr [W+28]
 cmp dword ptr [W+28],{GONE}
 jae turn_alone
 jmp turn_none
turn_present:
 mov dword ptr [W+28],0
turn_settled:
 call settled
 test eax,eax
 jz turn_none
 js turn_alone
 cmp dword ptr [W],2
 je turn_go
 mov dword ptr [W],2
 inc dword ptr [W+20]
 jmp turn_go
turn_alone:
 mov dword ptr [W],1
 jmp turn_go
turn_drop:
 mov dword ptr [W],0
turn_go:
 popad
turn_prior:
 jmp {prior[TURN]:#x}
turn_none:
 mov dword ptr [W],1
 inc dword ptr [W+16]
 popad
 xor eax,eax
 ret

# EDI = the Client.  EAX = 1: both ready bytes are at rest; 0: wait; -1: no partner.  The member ring is read as the film hold reads it.
settled:
 cmp dword ptr [edi+0x146],2
 jne alone
 mov ebx,[edi+0x142]
 mov eax,ebx
 mov edx,8
 call {READABLE:#x}
 test eax,eax
 jz alone
 mov esi,[ebx]
 mov ebp,2
member:
 cmp esi,ebx
 je alone
 mov eax,esi
 mov edx,0x40
 call {READABLE:#x}
 test eax,eax
 jz alone
 mov eax,[esi+0x35]
 cmp eax,[edi+0x130]
 jne partner
 mov esi,[esi]
 dec ebp
 jnz member
alone:
 mov eax,-1
 ret
partner:
 cmp byte ptr [edi+0x104],1
 jne unsettled
 movzx eax,byte ptr [esi+9]
 cmp eax,1
 je rest
 sub eax,4
 cmp eax,14
 ja unsettled
rest:
 mov eax,1
 ret
unsettled:
 xor eax,eax
 ret

{message.census_source()}
# The Host's Save writer (thiscall, {SAVE_ARGUMENTS} bytes of arguments, AL = written).
save_gate:
 push eax
 call calculator
 test eax,eax
 jz save_prior
 cmp byte ptr [eax+{EXTRACTED:#x}],0
 je save_prior
 pop eax
 inc dword ptr [W+24]
 xor eax,eax
 ret {SAVE_ARGUMENTS}
save_prior:
 pop eax
 jmp {prior[SAVE]:#x}
'''


def build(address, prior):
    machine, labels = emitter.assemble(source(prior), address, 'film_step')
    if len(machine) > hotfix.PAGE:
        raise ValueError('Bounded page exceeded')
    return machine + bytes(hotfix.PAGE - len(machine)), labels


def plan(raw):
    prior = verify(raw)
    machine, labels = build(hotfix.next_page_address(raw), prior)
    return machine, [(FILM_STEP, struct.pack('<I', labels['film_step'])),
                     (TURN, b'\xe8' + hotfix.rel32(TURN, labels['turn_gate'])),
                     (SAVE, b'\xe8' + hotfix.rel32(SAVE, labels['save_gate']))]


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)
