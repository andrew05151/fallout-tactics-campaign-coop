"""Release V1: both players can go back to a completed story mission (RE-1).

Original game (checked on the unmodified single-player game, 2026-12-22): a click on a completed mission's marker is campaign mode 3 with the path
``user/$$current$$/missionNN.sav``; the kept map loads without a briefing, and when the whole squad stands on its exit grid the game goes straight back to
the World Map; variables and the completed list stay as they were.

Co-op reuses what already exists for story missions: the Host click commits the story destination, the Host's game loads the kept map and writes it, the
launcher moves the Guest's soldiers back to controller 38, both games load it in the story lobby, and leaving runs the story ending (export of both squads,
World Map for both).  The kept map is already a co-op World.  This layer adds only what refused those steps:

* click (``0x160d542``): a mode-3 marker click on ``user/$$current$$/missionNN.sav`` of a story mission is classified like that story's departure
  (``MARK`` + number; Mission 3 by its own context) and the number is remembered in ``V1_REVISIT``;
* acknowledgment and commit (``0x163312e``, ``0x160d71a``): Mission 3, which no story layer marks;
* park (``0x15b402c``) and lobby acceptance (``0x16143ac``, ``0x1614358``) on the World Map after a mission ending (reconnect source 2 or 3);
* capture (``0x15b413c``, ``0x15eb151``): campaign mode 3, and the kept map's World counter is not zero;
* CAM admission of the shared Load (``0x163394e``): the campaign file does not store the campaign mode, so a loaded mission that
  is on the original completed list is put in mode 3 again (a marker click decides it from that list, ``0x6a85d0``);
* leaving (``0x47a6a6``, ``0x4fc0e9``): the stock exit timer runs on each game's own clock, so in a co-op revisit (context 2 or 3, mode 3) it
  only waits.  The simulated tick decides instead, on the same tick on both games: with both squads on the exit grid (the accepted two-squad
  test) it arms the game's End Mission timer exactly as the script action ``End Mission`` does, which is how every story mission ends.  The
  test runs inside the World update's catch-up loop (its call at ``0x4fc0e9``, once in every tick), never at the head of the update: a game
  that simulates several ticks in one picture would pass over ticks there that its partner looks at, and one game would leave alone.  (The
  stock unit loop could not be used anyway: it asks the object in registry slot 0 whether it is alive in every multiplayer World, so it can
  never pass there, seen natively.)  The campaign mode goes back to 1 where the ending takes the visit over (``active``): its context check
  admits mode 1 only.  That mode, set on both games by the same End Mission, is what keeps a visit from ending twice (the pending timer
  covers the milliseconds before it).  The ending's own record is not asked: it keeps the value of an earlier ending of the session, which
  may differ between the two games.  The same place drops that record, so that every visit's ending starts a new one even when the new
  World has the address of the last one;
* Save (``0x16100ba``, the story branch of the accepted Save check, which admits campaign mode 1 only): mode 3 as well, so SAVE GAME works
  inside a revisit;
* World Map click gate (``0x160d535``): a story ending leaves the committed destination (``0x15a3280``) set, so a second departure straight
  from that World Map answered "departure is not ready".  A destination chosen on an earlier return receipt is now spent;
* Save label (``0x4c08a9``): the stock writer names the location only in mode 1 and writes "Wastelands" otherwise, which the accepted in-session
  Load takes for a world-map save and refuses.  A co-op revisit's Save is labelled with the location, like the first visit's.  So is the automatic
  arrival save, which the accepted entry capture writes before both players join, while the campaign still counts itself single player;
* ending: the accepted silent ending (``campaign_silent_ending``, the two endings without a debrief) also serves a revisit, so that End Mission is
  answered by the paired ending, the export of both squads and the World Map for both.

Cheyenne Mountain (24) and the finale (26) are not admitted: their maps have no exit grid tiles (the other maps of the campaign all have them;
the original game switches the grid on itself when a completed mission is entered, ``0x4f54a3``), so nobody could leave.  Their markers keep
the ordinary refusal.

The revisit is recognised in the running game by campaign mode 3: from the Host's click, and after any shared Load from the list.
"""
from tools import campaign_alpha5_state as alpha5
from tools import campaign_checkpoint as checkpoint
from tools import campaign_entry_capture as entry_capture
from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_hotfix_layer as hotfix
from tools.campaign_session_lifecycle import offset

COOP, CONTEXT, CAMPAIGN, WORLD, STORY = 0x948000, 0xd02000, 0x8bdd2c, 0x8bc564, 0x1540f64
MODE = 0x14                                   # campaign manager: how the current map was entered (3 = completed mission)
CURRENT, LISTED, LISTED_END = 0x10, 0x131, 0x135   # campaign manager: current map path; the completed list (vector of Strings)
COMMITTED, SOURCE, TARGET = 0x15a3280, 0x1581fb8, 0x1581fbc
BINDING, BINDING_FAILED = 0x15ecfa5, 0x15ec901
STATE = alpha5.V1_REVISIT                     # +0 the mission number of the Host's last revisit click (0: none)
                                              # +4 / +8 the return receipt (world counter, World) the last departure was chosen on
RECEIPT = 0x15a3000                           # the accepted departure / return record: +4 World, +0x14 world counter
READABLE = 0xd0f86e
MARKER_RETURN = 0x6ba756
MARK = 0x100                                  # as campaign_story_departure: the click value of a story destination
STORY_NUMBERS = (4, 5, 6, 7, 8, 9, 10, 11, 12, 15, 16, 17, 19, 21, 22, 23, 25)   # 24 and 26 have no exit grid
NUMBERS = (3,) + STORY_NUMBERS                # Missions 1 and 2 have their own contexts and endings; not covered here
PATH = 'user/$$current$$/mission{:02d}.sav'
CLICK, CLASSIFIED = 0x160d542, 0x160d5f8
ACK, ACK_OK = 0x163312e, 0x160d6f6
COMMIT, COMMIT_NEXT = 0x160d71a, 0x160d720
PARK, PARK_ADMIT = 0x15b402c, 0x15b4053
HOST_ACCEPT, HOST_BOUND = 0x16143ac, 0x15ed13f
GUEST_ACCEPT, GUEST_BOUND = 0x1614358, 0x15ece4c
RESUME, RESUME_OK = 0x15b413c, 0x15b4146
SCOPE, SCOPE_OLD = 0x15eb151, bytes.fromhex('83beeb02000000754f')   # cmp [esi+0x2eb],0 ; jne refuse
SCOPE_NEXT, SCOPE_REFUSE = 0x15eb15a, 0x15eb1a9
LOAD_MODE, LOAD_MODE_OLD = 0x163394e, bytes.fromhex('837d14010f85c8c85fff')   # cmp [ebp+0x14],1 ; jne refuse
LOAD_OK, LOAD_REFUSE = 0xc301af, 0xc30220
EXIT, EXIT_WAIT = 0x47a6a6, 0x47a8e3
STEP, STEP_OLD = 0x4fc0e9, bytes.fromhex('e8728ffeff')    # call 0x4e5060, once in every simulated tick (ESI = World)
STEP_CALLEE = 0x4e5060
# Words of the accepted ending and of the game's End Mission timer (``campaign_silent_ending`` / ``campaign_paired_ending``; the layer's
# tests compare them).
GAME, ENDING_STATE, HANDOFF = 0x8bc384, alpha5.BLOCK + 0x740, 0x15a3000
TIMER, TIMERS, NOW, QUEUE = 0x19d, 0x8be1b5, 0x705b60, 0x426940
TICK_MASK = 0x0f                              # the squads are looked at in every 16th World tick
SAVE_MODE, SAVE_MODE_OLD = 0x16100ba, bytes.fromhex('837d14010f85a5020000')   # cmp [ebp+0x14],1 ; jne refuse
SAVE_NEXT, SAVE_REFUSE = 0x16100c4, 0x1610369
LABEL, LABEL_OLD = 0x4c08a9, bytes.fromhex('837e14010f8596010000')          # cmp [esi+0x14],1 ; jne non-core label
LABEL_NAMED, LABEL_OTHER = 0x4c08b3, 0x4c0a49
CAPTURING = entry_capture.DATA + 60           # 1 only while the accepted automatic arrival capture runs the stock quicksave
GATE, GATE_OLD = 0x160d535, bytes.fromhex('833d80325a0100' '0f85ee010000')   # cmp [committed],0 ; jne refuse ; (CLICK follows)
GATE_REFUSE = 0x160d730
JUMPS = (CLICK, ACK, COMMIT, PARK, HOST_ACCEPT, GUEST_ACCEPT, RESUME, EXIT)
# The accepted silent ending's test "is this an ending of mine" (``active`` in its page): cmp [co-op],1 ; jne ; cmp [context],3 ; jne ;
# mov esi,[World].  Its page is fixed by the layer order, so the address is a literal checked by content.
ACTIVE = 0x16f5048
ACTIVE_HEAD = bytes.fromhex('833d00809400' '01')
ACTIVE_BYTES = ACTIVE_HEAD + bytes.fromhex('757c' '833d0020d00003' '7573' '8b3564c58b00')
HOOK_SPANS = tuple((site, 5) for site in JUMPS) + ((SCOPE, len(SCOPE_OLD)), (LOAD_MODE, len(LOAD_MODE_OLD)), (ACTIVE, len(ACTIVE_HEAD)),
                                                   (SAVE_MODE, len(SAVE_MODE_OLD)), (LABEL, len(LABEL_OLD)),
                                                   (GATE, len(GATE_OLD)), (STEP, len(STEP_OLD)))


def placement():
    """The accepted two-squad exit test (``campaign_bunker_exit``): its installed address, page address and bytes."""
    from tools import campaign_bunker_exit as shared_exit        # assembles: build and tests only
    machine, labels, _ = shared_exit.code(export_placement=True)
    return labels['party_placement'], shared_exit.ADDRESS, machine


def verify(raw):
    for site in JUMPS:
        if raw[offset(raw, site, 5)] != 0xe9:
            raise ValueError(f'Exact earlier route required at {site:#x}')
    for site, expected in ((SCOPE, SCOPE_OLD), (LOAD_MODE, LOAD_MODE_OLD), (ACTIVE, ACTIVE_BYTES),
                           (SAVE_MODE, SAVE_MODE_OLD), (LABEL, LABEL_OLD), (GATE, GATE_OLD), (STEP, STEP_OLD)):
        at = offset(raw, site, len(expected))
        if raw[at:at + len(expected)] != expected:
            raise ValueError(f'Exact story instruction required at {site:#x}')
    test, address, machine = placement()
    at = offset(raw, address, len(machine))
    installed = raw[at:at + len(machine)]
    # one later layer re-routes the actor lookup inside the unit loop (a jump and three NOPs); everything else is as emitted
    differs = [i for i in range(len(machine)) if installed[i] != machine[i]]
    if differs and (differs[-1] - differs[0] >= 8 or installed[differs[0]] != 0xe9):
        raise ValueError('Exact shared Bunker exit page required')
    alpha5.verify_free(raw, STATE, 0x20)
    return test, {site: hotfix.jump_target(raw, site) for site in JUMPS}


def wide(text):
    return ','.join(str(b) for b in (text + '\0').encode('utf-16-le'))


def source(test, prior):
    paths = ''.join(f'path_{n}: .byte {wide(PATH.format(n))}\n' for n in NUMBERS)
    length = len(PATH.format(2))
    name_length = len(checkpoint.story_location(3))
    paths += ''.join(f'name_{n}: .byte {wide(checkpoint.story_location(n))}\n' for n in NUMBERS)
    loaded = ''.join(f''' mov edi,offset path_{n}
 call same
 mov edx,offset name_{n}
 je load_listed
''' for n in NUMBERS)
    matches = ''.join(f''' mov edi,offset path_{n}
 call same
 mov ebx,{MARK + n}
 je click_found
''' for n in STORY_NUMBERS)
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global click, acknowledge, commit, park, host_accept, guest_accept, resume, scope, load_mode, exit_check, world_step, active, save_mode, label, gate
.equ S,{STATE:#x}

# ---- the Host's destination click (frame: +36 caller, +40 &path, +44 campaign mode).  EBX leaves as the departure class. -----------------
click:
 pushad
 cmp dword ptr [{COOP:#x}],1
 jne click_other
 mov dword ptr [S],0
 cmp dword ptr [ebp+44],3
 jne click_other
 cmp dword ptr [ebp+36],{MARKER_RETURN:#x}
 jne click_other
 mov eax,[ebp+40]
 mov edx,4
 call {READABLE:#x}
 test eax,eax
 jz click_other
 mov eax,[ebp+40]
 mov eax,[eax]
 sub eax,4
 mov edx,{4 + 2 * (length + 1)}
 call {READABLE:#x}
 test eax,eax
 jz click_other
 mov eax,[ebp+40]
 mov esi,[eax]
 cmp dword ptr [esi-4],{length}
 jne click_other
 cld
 mov edi,offset path_3
 call same
 mov ebx,3
 je click_found
{matches}click_other:
 popad
 jmp {prior[CLICK]:#x}
click_found:
 mov eax,ebx
 and eax,0xff
 mov [S],eax
 mov [esp+16],ebx
 popad
 jmp {CLASSIFIED:#x}
# ZF=1 when the clicked String (ESI) is the path at EDI.  ESI is kept.
same:
 push esi
 mov ecx,{length + 1}
 repe cmpsw
 pop esi
 ret

# ---- the departure acknowledgment: a revisit of Mission 3 carries the campaign's own stage (2, 3 or 4) ------------------------------------
acknowledge:
 cmp ebx,3
 jne {prior[ACK]:#x}
 cmp ebx,dword ptr [S]
 jne {prior[ACK]:#x}
 mov eax,[edi+0x18]
 sub eax,2
 cmp eax,2
 ja {prior[ACK]:#x}
 jmp {ACK_OK:#x}

commit:
 push eax
 mov eax,[{RECEIPT + 0x14:#x}]
 mov [S+4],eax
 mov eax,[{RECEIPT + 4:#x}]
 mov [S+8],eax
 pop eax
 cmp ebx,dword ptr [S]
 jne {prior[COMMIT]:#x}
 cmp ebx,3
 jne {prior[COMMIT]:#x}
 mov [{COMMITTED:#x}],ebx
 mov dword ptr [{STORY:#x}],0
 jmp {COMMIT_NEXT:#x}

# ---- the parked Host World: after a mission ending the map keeps context 2 or 3 -----------------------------------------------------------
park:
 cmp dword ptr [{COOP:#x}],1
 jne {prior[PARK]:#x}
 cmp dword ptr [S],0
 je {prior[PARK]:#x}
 cmp dword ptr [{CONTEXT:#x}],2
 jb {prior[PARK]:#x}
 cmp dword ptr [{CONTEXT:#x}],3
 ja {prior[PARK]:#x}
 cmp dword ptr [{COMMITTED:#x}],2
 jb {prior[PARK]:#x}
 cmp dword ptr [{COMMITTED:#x}],3
 ja {prior[PARK]:#x}
 cmp dword ptr [0x1581100],0
 je {PARK_ADMIT:#x}
 cmp dword ptr [0x1581100],3
 je {PARK_ADMIT:#x}
 jmp {prior[PARK]:#x}

# ---- lobby acceptance of the story slot from a World Map after a mission ending (EAX = the lobby slot) -------------------------------------
host_accept:
 cmp dword ptr [{COOP:#x}],1
 jne {prior[HOST_ACCEPT]:#x}
 cmp dword ptr [S],0
 je {prior[HOST_ACCEPT]:#x}
 cmp eax,dword ptr [{TARGET:#x}]
 je {prior[HOST_ACCEPT]:#x}
 cmp eax,2
 jb {prior[HOST_ACCEPT]:#x}
 cmp eax,3
 ja {prior[HOST_ACCEPT]:#x}
 cmp eax,dword ptr [{COMMITTED:#x}]
 jne {prior[HOST_ACCEPT]:#x}
 cmp dword ptr [{SOURCE:#x}],2
 jb host_elsewhere
 cmp dword ptr [{SOURCE:#x}],3
 ja host_elsewhere
host_bind:
 push eax
 call {BINDING:#x}
 test eax,eax
 pop eax
 jz {BINDING_FAILED:#x}
 mov [{TARGET:#x}],eax
 jmp {HOST_BOUND:#x}
# Rock Falls (slot 3) from the World Map reached out of a Bunker (source 1) or an encounter (source 4): the accepted rules
# for those sources look for a later story number, and Mission 3 has none.
host_elsewhere:
 cmp eax,3
 jne {prior[HOST_ACCEPT]:#x}
 cmp dword ptr [{STORY:#x}],0
 jne {prior[HOST_ACCEPT]:#x}
 cmp dword ptr [{TARGET:#x}],4
 jne {prior[HOST_ACCEPT]:#x}
 cmp dword ptr [{SOURCE:#x}],1
 je host_bind
 cmp dword ptr [{SOURCE:#x}],4
 je host_bind
 jmp {prior[HOST_ACCEPT]:#x}
# The Guest has no click: the same World Map sources, the slot of the lobby it sees.
guest_accept:
 cmp dword ptr [{COOP:#x}],1
 jne {prior[GUEST_ACCEPT]:#x}
 cmp eax,dword ptr [{TARGET:#x}]
 je {prior[GUEST_ACCEPT]:#x}
 cmp eax,2
 jb {prior[GUEST_ACCEPT]:#x}
 cmp eax,3
 ja {prior[GUEST_ACCEPT]:#x}
 cmp dword ptr [{SOURCE:#x}],2
 jb guest_elsewhere
 cmp dword ptr [{SOURCE:#x}],3
 ja guest_elsewhere
 cmp dword ptr [{TARGET:#x}],1
 jne {prior[GUEST_ACCEPT]:#x}
guest_bind:
 push eax
 call {BINDING:#x}
 test eax,eax
 pop eax
 jz {BINDING_FAILED:#x}
 mov [{TARGET:#x}],eax
 jmp {GUEST_BOUND:#x}

guest_elsewhere:
 cmp eax,3
 jne {prior[GUEST_ACCEPT]:#x}
 cmp dword ptr [{TARGET:#x}],4
 jne {prior[GUEST_ACCEPT]:#x}
 cmp dword ptr [{SOURCE:#x}],1
 je guest_bind
 cmp dword ptr [{SOURCE:#x}],4
 je guest_bind
 jmp {prior[GUEST_ACCEPT]:#x}

# ---- the Host's capture of the kept map: mode 3 is a revisit's (EAX = the campaign manager) ------------------------------------------------
resume:
 cmp dword ptr [S],0
 je {prior[RESUME]:#x}
 cmp dword ptr [eax+{MODE:#x}],3
 jne {prior[RESUME]:#x}
 cmp dword ptr [{COMMITTED:#x}],2
 jb {prior[RESUME]:#x}
 cmp dword ptr [{COMMITTED:#x}],3
 ja {prior[RESUME]:#x}
 jmp {RESUME_OK:#x}
# A fresh mission starts with World counter 0; a kept map carries its own.  ESI = World.
scope:
 cmp dword ptr [esi+0x2eb],0
 je {SCOPE_NEXT:#x}
 cmp dword ptr [S],0
 je {SCOPE_REFUSE:#x}
 mov eax,[{CAMPAIGN:#x}]
 cmp dword ptr [eax+{MODE:#x}],3
 jne {SCOPE_REFUSE:#x}
 jmp {SCOPE_NEXT:#x}

# ---- the CAM of a shared story Load: a first visit is mode 1, a revisit mode 3 -------------------------------------------------------------
load_mode:
 cmp dword ptr [ebp+{MODE:#x}],1
 je load_first
 cmp dword ptr [{COOP:#x}],1
 jne {LOAD_REFUSE:#x}
 cmp dword ptr [ebp+{MODE:#x}],3
 je {LOAD_OK:#x}
 jmp {LOAD_REFUSE:#x}
# Mode 1 is what a Load leaves.  A mission on the completed list (EBP = manager) is a revisit again: mode 3.
load_first:
 cmp dword ptr [{COOP:#x}],1
 jne {LOAD_OK:#x}
 pushad
 cld
 mov esi,[ebp+{CURRENT:#x}]
 cmp dword ptr [esi-4],{length}
 jne load_keep
{loaded}load_keep:
 popad
 jmp {LOAD_OK:#x}
load_listed:
 mov ebx,[ebp+{LISTED:#x}]
 test ebx,ebx
 jz load_keep
load_entry:
 cmp ebx,dword ptr [ebp+{LISTED_END:#x}]
 jae load_keep
 mov esi,[ebx]
 add ebx,4
 cmp dword ptr [esi-4],{name_length}
 jne load_entry
 xor ecx,ecx
load_char:
 movzx eax,word ptr [esi+ecx*2]
 cmp eax,65
 jb load_compare
 cmp eax,90
 ja load_compare
 add eax,32
load_compare:
 cmp ax,word ptr [edx+ecx*2]
 jne load_entry
 inc ecx
 cmp ecx,{name_length}
 jb load_char
 mov dword ptr [ebp+{MODE:#x}],3
 jmp load_keep

# ---- the accepted Save check (EBP = campaign manager): a story map in mode 1, or a revisit's mode 3 in the story context ------------------
save_mode:
 cmp dword ptr [ebp+{MODE:#x}],1
 je {SAVE_NEXT:#x}
 cmp dword ptr [ebp+{MODE:#x}],3
 jne {SAVE_REFUSE:#x}
 cmp dword ptr [{CONTEXT:#x}],3
 jne {SAVE_REFUSE:#x}
 jmp {SAVE_NEXT:#x}

# ---- the Host's map click gate.  A story ending leaves the committed destination set; a departure chosen on an earlier return receipt is
# spent, the second click on the same receipt stays refused ------------------------------------------------------------------------------
gate:
 cmp dword ptr [{COMMITTED:#x}],0
 je {CLICK:#x}
 push eax
 cmp dword ptr [S+8],0
 je gate_refuse
 mov eax,[{RECEIPT + 4:#x}]
 cmp eax,[S+8]
 jne gate_spent
 mov eax,[{RECEIPT + 0x14:#x}]
 cmp eax,[S+4]
 je gate_refuse
gate_spent:
 mov dword ptr [{COMMITTED:#x}],0
 pop eax
 jmp {CLICK:#x}
gate_refuse:
 pop eax
 jmp {GATE_REFUSE:#x}

# ---- the Save writer's location label (ESI = campaign manager) ------------------------------------------------------------------------------
label:
 cmp dword ptr [esi+{MODE:#x}],1
 je {LABEL_NAMED:#x}
 cmp dword ptr [esi+{MODE:#x}],3
 jne {LABEL_OTHER:#x}
 cmp dword ptr [{CAPTURING:#x}],1
 je {LABEL_NAMED:#x}
 cmp dword ptr [{COOP:#x}],1
 jne {LABEL_OTHER:#x}
 cmp dword ptr [{CONTEXT:#x}],3
 jne {LABEL_OTHER:#x}
 jmp {LABEL_NAMED:#x}

# EAX=1 and ESI=World when this is a shared revisit: co-op, context 2 or 3, multiplayer World, campaign mode 3.
revisit:
 cmp dword ptr [{COOP:#x}],1
 jne revisit_no
 mov eax,[{CONTEXT:#x}]
 sub eax,2
 cmp eax,1
 ja revisit_no
 mov esi,[{WORLD:#x}]
 test esi,esi
 jz revisit_no
 cmp byte ptr [esi+0x7c9],0
 je revisit_no
 mov eax,[{CAMPAIGN:#x}]
 test eax,eax
 jz revisit_no
 cmp dword ptr [eax+{MODE:#x}],3
 jne revisit_no
 mov eax,1
 ret
revisit_no:
 xor eax,eax
 ret

# ---- the stock exit timer: it runs on this game's own clock, so in a revisit it only waits (ESI = GameMain) ----------------------------
exit_check:
 pushfd
 pushad
 call revisit
 test eax,eax
 popad
 jz exit_pass
 popfd
 jmp {EXIT_WAIT:#x}
exit_pass:
 popfd
 jmp {prior[EXIT]:#x}

# ---- one simulated tick (entered by the loop's call, ESI = World): both games decide the leave in the same tick --------------------------
world_step:
 pushfd
 pushad
 test esi,esi
 jz tick_out
 cmp esi,dword ptr [{WORLD:#x}]
 jne tick_out
 test byte ptr [esi+0x2eb],{TICK_MASK}
 jnz tick_out
 mov eax,[{HANDOFF:#x}]
 test eax,eax
 jz tick_free
 cmp eax,6
 jne tick_out
tick_free:
 mov eax,[{GAME:#x}]
 test eax,eax
 jz tick_out
 cmp dword ptr [eax+{TIMER + 1:#x}],0
 jne tick_out
 mov ebp,esp
 sub esp,544
 and esp,-16
 fxsave [esp]
 mov [esp+512],ebp
 fninit
 fldcw [esp]
 cld
 call revisit
 test eax,eax
 jz tick_done
 cmp dword ptr [{CONTEXT:#x}],3
 jne tick_done
 call {test:#x}
 test eax,eax
 jz tick_done
 # Exactly what the script action ``End Mission`` does (0x680bfb..0x680c44): delay 1, due = now + 1, queue the timer.
 mov edx,[{GAME:#x}]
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
tick_done:
 fxrstor [esp]
 mov esp,[esp+512]
tick_out:
 popad
 popfd
 jmp {STEP_CALLEE:#x}

# ---- the silent ending's test (first instructions of its ``active``), widened by the revisit -----------------------------------------------
active:
 call revisit
 test eax,eax
 jz active_prior
 cmp dword ptr [{CONTEXT:#x}],3
 jne active_prior
 mov eax,[0x15a3000]
 test eax,eax
 jz active_yes
 cmp eax,6
 jne active_prior
# The visit is over from here: the accepted ending admits campaign mode 1 only.  Nothing earlier may do this: the ending asks this test
# after End Mission, so the mode has to say "revisit" until it has asked.
active_yes:
 mov dword ptr [{ENDING_STATE:#x}],0
 mov eax,[{CAMPAIGN:#x}]
 mov dword ptr [eax+{MODE:#x}],1
 mov eax,1
 ret
active_prior:
 cmp dword ptr [{COOP:#x}],1
 jmp {ACTIVE + len(ACTIVE_HEAD):#x}
{paths}'''


def build(address, test, prior):
    machine, labels = emitter.assemble(source(test, prior), address, 'click')
    if len(machine) > hotfix.PAGE:
        raise ValueError('Bounded revisit page exceeded')
    return machine + bytes(hotfix.PAGE - len(machine)), labels


def plan(raw):
    test, prior = verify(raw)
    machine, labels = build(hotfix.next_page_address(raw), test, prior)
    names = {CLICK: 'click', ACK: 'acknowledge', COMMIT: 'commit', PARK: 'park', HOST_ACCEPT: 'host_accept',
             GUEST_ACCEPT: 'guest_accept', RESUME: 'resume', EXIT: 'exit_check'}

    def jump(site, label, size=5):
        return site, b'\xe9' + hotfix.rel32(site, labels[label]) + b'\x90' * (size - 5)
    patches = [jump(site, label) for site, label in names.items()]
    patches += [jump(SCOPE, 'scope', len(SCOPE_OLD)), jump(LOAD_MODE, 'load_mode', len(LOAD_MODE_OLD)),
                jump(ACTIVE, 'active', len(ACTIVE_HEAD)), jump(SAVE_MODE, 'save_mode', len(SAVE_MODE_OLD)),
                jump(LABEL, 'label', len(LABEL_OLD)), jump(GATE, 'gate', len(GATE_OLD)),
                (STEP, b'\xe8' + hotfix.rel32(STEP, labels['world_step']))]
    return machine, patches


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)
