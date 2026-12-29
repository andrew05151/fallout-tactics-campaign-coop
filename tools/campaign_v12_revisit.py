"""V1.2 C8: both players can go back to completed Missions 1 and 2 in a campaign whose Mission 1 was the story mission.

A chain on the accepted return to completed missions (``campaign_story_revisit``), which leaves Missions 1 and 2 out: their markers answer with
today's refusal.  This layer admits them **only in a story campaign**, told by the campaign variable ``FOTCOOP_STORY_MISSION1`` that the
co-op NEW CAMPAIGN writes into the campaign table just before its one QuickSave.  The variable is part of the campaign file: it follows the
campaign through every Save and Load, another campaign or another New Campaign brings its own table, and a campaign from before V1.2 never has it.
Only the Host reads it (the marker click is the Host's); the Guest follows the lobby as it does for any mission.

* New Campaign writer (``0x478671``, in front of ``campaign_story_mission1_new``): set the variable, then the earlier hop.
* click (``0x160d542``): a mode-3 marker click on ``user/$$current$$/mission02.sav`` of a story campaign is the departure to the second mission
  (class 2) and is remembered in the accepted ``V1_REVISIT`` word;
* acknowledgment (``0x163312e``): the class carries the campaign's own stage, 3 or 4, after Mission 2 is complete (the commit, the park, the
  lobby acceptance after a mission ending, the capture and its World counter are the accepted ones and already take 2);
* lobby acceptance (``0x16143ac``, ``0x1614358``) on a World Map reached out of a Bunker or an encounter: slot 2 at stage 3 or 4, which the
  accepted first-visit rules do not expect;
* CAM admission of Freeport (context 2, ``0xb301a9``): it takes a campaign file in mode 1 only.  A departure from the World Map is in mode 3
  already (the file does not store the mode), and a loaded Mission 2 that is on the completed list is in mode 3 again;
* Save (``0x16100ba``) and its location label (``0x4c08a9``): mode 3 in context 2 as the accepted layer does for context 3;
* leaving (``0x4fc0e9``): the accepted two-squad exit test and End Mission timer for context 2 (the stock exit timer already waits).  The
  ending itself is ``campaign_v12_revisit_ending``.

Mission 1 is an ordinary story mission (story 1, context 3), so its revisit is the accepted story revisit; this layer adds what that one and the
story layers lack for number 1.  It is admitted only after Bunker Alpha has been entered (``CVAR_B01_ENTERED``): on the first journey's World
Map, before Alpha, the marker keeps today's refusal.

* click: ``mission01.sav`` is class ``MARK+1``, remembered as 1;
* acknowledgment (stage 2, 3 or 4) and commit (``0x160d71a``): committed slot 3 and story word 1, as a story departure;
* lobby acceptance out of a Bunker or an encounter: slot 3 with story word 1 (the Guest only needs the stage-2 case, the rest is accepted);
* CAM admission of the shared Load (``0x163394e``): a loaded Mission 1 that is on the completed list is in mode 3 again.

Saving, leaving and the silent ending of a context-3 revisit are the accepted layers'.
"""
from tools import campaign_alpha5_state as alpha5
from tools import campaign_checkpoint as checkpoint
from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_hotfix_layer as hotfix
from tools import campaign_session_lifecycle as lifecycle
from tools import campaign_story_mission1_new as new
from tools import campaign_story_revisit as accepted
from tools.campaign_session_lifecycle import offset

NUMBER = 2                              # Mission 2: its departure class, lobby slot and context are the same number
FIRST, FIRST_SLOT, FIRST_CLASS = 1, 3, accepted.MARK + 1          # Mission 1: story number, lobby slot (context 3), click value
BUNKER_VARIABLE = 'CVAR_B01_ENTERED'
STATE = accepted.STATE                  # +0: the accepted "mission of the Host's last revisit click"
TABLE, GET_VARIABLE, SET_VARIABLE = new.TABLE, 0x500810, new.SET_VARIABLE
NEW_STRING = new.NEW_STRING
MANAGER, WORLD, GAME, COOP, CONTEXT, STORY = accepted.CAMPAIGN, accepted.WORLD, accepted.GAME, accepted.COOP, accepted.CONTEXT, accepted.STORY
VARIABLE, VALUE = checkpoint.STORY_VARIABLE, 'TRUE'
WRITER, WRITER_NEXT = new.WRITER, new.WRITER_NEXT
CLICK, ACK, LOAD_MODE, SAVE_MODE, LABEL, STEP = (accepted.CLICK, accepted.ACK, accepted.LOAD_MODE, accepted.SAVE_MODE, accepted.LABEL,
                                                  accepted.STEP)
HOST_ACCEPT, GUEST_ACCEPT = accepted.HOST_ACCEPT, accepted.GUEST_ACCEPT
COMMIT = accepted.COMMIT
JUMPS = (CLICK, ACK, COMMIT, LOAD_MODE, SAVE_MODE, LABEL, HOST_ACCEPT, GUEST_ACCEPT)
CALLS = (WRITER, STEP)
# Freeport's own admission of the campaign file: ``cmp dword [manager+mode],1 ; jne refuse`` (not patched by an earlier layer)
FREEPORT_MODE, FREEPORT_MODE_OLD = 0xb301a9, bytes.fromhex('837d14017571')
FREEPORT_OK, FREEPORT_REFUSE = 0xb301af, 0xb30220
HOOK_SPANS = tuple((site, 5) for site in (*JUMPS, *CALLS)) + ((FREEPORT_MODE, len(FREEPORT_MODE_OLD)),)


def verify(raw):
    for site in JUMPS:
        if raw[offset(raw, site, 1)] != 0xe9:
            raise ValueError(f'Exact earlier route required at {site:#x}')
    for site in CALLS:
        if raw[offset(raw, site, 1)] != 0xe8:
            raise ValueError(f'Exact earlier call required at {site:#x}')
    if raw[offset(raw, FREEPORT_MODE, len(FREEPORT_MODE_OLD)):][:len(FREEPORT_MODE_OLD)] != FREEPORT_MODE_OLD:
        raise ValueError('Exact Freeport campaign-mode check required')
    prior = {site: hotfix.jump_target(raw, site) for site in (*JUMPS, *CALLS)}
    # the writer hop in front of which the variable is set: ``campaign_story_mission1_new``'s "while we capture" test
    head = b'\x80\x3d' + (new.N + new.WRITING).to_bytes(4, 'little') + b'\x01'
    at = offset(raw, prior[WRITER], len(head))
    if raw[at:at + len(head)] != head:
        raise ValueError('The story New Campaign writer is required (also refuses a second application)')
    test, address, machine = accepted.placement()
    at = offset(raw, address, len(machine))
    installed = raw[at:at + len(machine)]
    differs = [i for i in range(len(machine)) if installed[i] != machine[i]]
    if differs and (differs[-1] - differs[0] >= 8 or installed[differs[0]] != 0xe9):
        raise ValueError('Exact shared Bunker exit page required')
    return test, prior


def source(test, prior):
    path = accepted.PATH.format(NUMBER)
    name = checkpoint.story_location(NUMBER)
    first_path = accepted.PATH.format(FIRST)
    first_name = checkpoint.story_location(FIRST)
    if len(first_path) != len(path) or len(first_name) != len(name):
        raise ValueError('Mission 1 and 2 paths and names share one length')
    release = lifecycle.flow.code()[1]['release_string']
    # inside pushad: EBP, ESI, ... are the caller's; FPU state is kept around the native string calls
    enter = ''' mov ebp,esp
 sub esp,544
 and esp,-16
 fxsave [esp]
 fninit
 fldcw [esp]
 cld
 push ebp
'''
    leave = ''' pop ebp
 fxrstor [esp]
 mov esp,ebp
'''
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global mark_writer, click, acknowledge, commit, host_accept, guest_accept, load_mode, save_mode, label, world_step, story_campaign, freeport_mode
.equ S,{STATE:#x}

# ---------------------------------------------------------------- the New Campaign's QuickSave writer (entered by call, ECX = manager)
mark_writer:
 pushfd
 cmp byte ptr [{new.N + new.WRITING:#x}],1
 jne mark_go
 cmp dword ptr [esp+4],{WRITER_NEXT:#x}
 jne mark_go
 cmp ecx,[{MANAGER:#x}]
 jne mark_go
 pushad
{enter} call set_variable
{leave} popad
mark_go:
 popfd
 jmp {prior[WRITER]:#x}

set_variable:
 sub esp,8
 mov dword ptr [esp],0
 mov dword ptr [esp+4],0
 push dword ptr [0x82ea44]
 push offset variable_name
 lea ecx,[esp+8]
 call {NEW_STRING:#x}
 push dword ptr [0x82ea44]
 push offset variable_value
 lea ecx,[esp+12]
 call {NEW_STRING:#x}
 lea eax,[esp+4]
 push eax
 lea eax,[esp+4]
 push eax
 mov ecx,[{MANAGER:#x}]
 add ecx,{TABLE:#x}
 call {SET_VARIABLE:#x}
 lea ecx,[esp+4]
 call {release:#x}
 mov ecx,esp
 call {release:#x}
 add esp,8
 ret

# EAX = the campaign manager.  Returns EAX = 1 for a story campaign.  Clobbers EBX ECX EDX ESI; the caller keeps the FPU state.
story_campaign:
 mov edi,offset variable_name
# The same for the campaign variable named at EDI: EAX = 1 when its value is TRUE.
variable_true:
 xor ebx,ebx
 test eax,eax
 jz story_done
 lea esi,[eax+{TABLE:#x}]
 sub esp,8
 mov dword ptr [esp],0
 mov dword ptr [esp+4],0
 push dword ptr [0x82ea44]
 push edi
 lea ecx,[esp+8]
 call {NEW_STRING:#x}
 mov eax,esp
 push eax
 lea eax,[esp+8]
 push eax
 mov ecx,esi
 call {GET_VARIABLE:#x}
 mov edx,[esp+4]
 test edx,edx
 jz story_release
 cmp dword ptr [edx-4],{len(VALUE)}
 jne story_release
 cmp word ptr [edx],{ord(VALUE[0])}
 jne story_release
 mov ebx,1
story_release:
 lea ecx,[esp+4]
 call {release:#x}
 mov ecx,esp
 call {release:#x}
 add esp,8
story_done:
 mov eax,ebx
 ret

# ZF=1 when the String at ESI (length already checked) is Mission 2's kept cache (same_first: Mission 1's).  ESI is kept.
same_first:
 push esi
 mov edi,offset first_cache_path
 jmp same_compare
same:
 push esi
 mov edi,offset cache_path
same_compare:
 mov ecx,{len(path) + 1}
 repe cmpsw
 pop esi
 ret

# ---- the Host's destination click (frame: +36 caller, +40 &path, +44 campaign mode).  EBX leaves as the departure class -------------
click:
 pushad
 cmp dword ptr [{COOP:#x}],1
 jne click_other
 cmp dword ptr [ebp+44],3
 jne click_other
 cmp dword ptr [ebp+36],{accepted.MARKER_RETURN:#x}
 jne click_other
 mov eax,[ebp+40]
 mov edx,4
 call {accepted.READABLE:#x}
 test eax,eax
 jz click_other
 mov eax,[ebp+40]
 mov eax,[eax]
 sub eax,4
 mov edx,{4 + 2 * (len(path) + 1)}
 call {accepted.READABLE:#x}
 test eax,eax
 jz click_other
 mov eax,[ebp+40]
 mov esi,[eax]
 cmp dword ptr [esi-4],{len(path)}
 jne click_other
 cld
 call same
 jne click_first
{enter} mov eax,[{MANAGER:#x}]
 call story_campaign
{leave} test eax,eax
 jz click_other
 mov dword ptr [S],{NUMBER}
 mov dword ptr [esp+16],{NUMBER}
 popad
 jmp {accepted.CLASSIFIED:#x}
click_first:
 call same_first
 jne click_other
{enter} mov eax,[{MANAGER:#x}]
 call story_campaign
 push eax
 mov eax,[{MANAGER:#x}]
 mov edi,offset bunker_name
 call variable_true
 pop ecx
 and eax,ecx
{leave} test eax,eax
 jz click_other
 mov dword ptr [S],{FIRST}
 mov dword ptr [esp+16],{FIRST_CLASS}
 popad
 jmp {accepted.CLASSIFIED:#x}
click_other:
 popad
 jmp {prior[CLICK]:#x}

# ---- the departure acknowledgment: after Mission 2 is complete the launcher names the campaign's stage (3 or 4) -----------------------
acknowledge:
 cmp ebx,{FIRST_CLASS}
 je ack_first
 cmp ebx,{NUMBER}
 jne ack_other
 cmp dword ptr [S],{NUMBER}
 jne ack_other
 cmp dword ptr [edi+0x18],3
 je {accepted.ACK_OK:#x}
 cmp dword ptr [edi+0x18],4
 je {accepted.ACK_OK:#x}
ack_other:
 jmp {prior[ACK]:#x}
ack_first:
 cmp dword ptr [S],{FIRST}
 jne ack_other
 cmp dword ptr [edi+0x18],2
 jb ack_other
 cmp dword ptr [edi+0x18],4
 ja ack_other
 jmp {accepted.ACK_OK:#x}

# ---- the commit of a Mission 1 revisit: a story departure's (slot 3, story word), with the return receipt the click gate reads -------
commit:
 cmp ebx,{FIRST_CLASS}
 jne commit_go
 cmp dword ptr [S],{FIRST}
 jne commit_go
 push eax
 mov eax,[{accepted.RECEIPT + 0x14:#x}]
 mov [S+4],eax
 mov eax,[{accepted.RECEIPT + 4:#x}]
 mov [S+8],eax
 pop eax
 mov dword ptr [{accepted.COMMITTED:#x}],{FIRST_SLOT}
 mov dword ptr [{STORY:#x}],{FIRST}
 jmp {accepted.COMMIT_NEXT:#x}
commit_go:
 jmp {prior[COMMIT]:#x}

# ---- lobby acceptance of slot 2 on a World Map reached out of a Bunker (source 1) or an encounter (source 4) after Mission 2 ----------
host_accept:
 cmp dword ptr [{COOP:#x}],1
 jne host_other
 cmp eax,{FIRST_SLOT}
 je host_first
 cmp eax,{NUMBER}
 jne host_other
 cmp dword ptr [S],{NUMBER}
 jne host_other
 cmp eax,dword ptr [{accepted.COMMITTED:#x}]
 jne host_other
 cmp dword ptr [{STORY:#x}],0
 jne host_other
 cmp dword ptr [{accepted.TARGET:#x}],3
 jb host_other
 cmp dword ptr [{accepted.TARGET:#x}],4
 ja host_other
 cmp dword ptr [{accepted.SOURCE:#x}],1
 je host_bind
 cmp dword ptr [{accepted.SOURCE:#x}],4
 jne host_other
host_bind:
 push eax
 call {accepted.BINDING:#x}
 test eax,eax
 pop eax
 jz {accepted.BINDING_FAILED:#x}
 mov [{accepted.TARGET:#x}],eax
 jmp {accepted.HOST_BOUND:#x}
host_other:
 jmp {prior[HOST_ACCEPT]:#x}
# Mission 1: slot 3 with story word 1, on any stage's World Map out of a Bunker or an encounter.
host_first:
 cmp dword ptr [S],{FIRST}
 jne host_other
 cmp eax,dword ptr [{accepted.COMMITTED:#x}]
 jne host_other
 cmp dword ptr [{STORY:#x}],{FIRST}
 jne host_other
 cmp eax,dword ptr [{accepted.TARGET:#x}]
 je host_other
 cmp dword ptr [{accepted.TARGET:#x}],2
 jb host_other
 cmp dword ptr [{accepted.TARGET:#x}],4
 ja host_other
 cmp dword ptr [{accepted.SOURCE:#x}],1
 je host_bind
 cmp dword ptr [{accepted.SOURCE:#x}],4
 je host_bind
 jmp host_other

# The Guest has no click: the same World Map sources and stages, the slot of the lobby it sees.
guest_accept:
 cmp dword ptr [{COOP:#x}],1
 jne guest_other
 cmp eax,{FIRST_SLOT}
 je guest_first
 cmp eax,{NUMBER}
 jne guest_other
 cmp dword ptr [{accepted.TARGET:#x}],3
 jb guest_other
 cmp dword ptr [{accepted.TARGET:#x}],4
 ja guest_other
 cmp dword ptr [{accepted.SOURCE:#x}],1
 je guest_bind
 cmp dword ptr [{accepted.SOURCE:#x}],4
 jne guest_other
guest_bind:
 push eax
 call {accepted.BINDING:#x}
 test eax,eax
 pop eax
 jz {accepted.BINDING_FAILED:#x}
 mov [{accepted.TARGET:#x}],eax
 jmp {accepted.GUEST_BOUND:#x}
guest_other:
 jmp {prior[GUEST_ACCEPT]:#x}
# Slot 3 before Mission 2 is complete (stage 2) can only be Mission 1 entered again; stage 4 is the accepted revisit's, stage 3 matches.
guest_first:
 cmp dword ptr [{accepted.TARGET:#x}],2
 jne guest_other
 cmp dword ptr [{accepted.SOURCE:#x}],1
 je guest_bind
 cmp dword ptr [{accepted.SOURCE:#x}],4
 je guest_bind
 jmp guest_other

# ---- the CAM of a shared Load (EBP = manager): a completed Mission 1 or 2 is entered again, mode 3 -----------------------------------------
load_mode:
 cmp dword ptr [ebp+{accepted.MODE:#x}],1
 jne load_go
 cmp dword ptr [{COOP:#x}],1
 jne load_go
 call revisit_mode
load_go:
 jmp {prior[LOAD_MODE]:#x}

# ---- Freeport's admission of the campaign file (EBP = manager): mode 1, or 3 for a completed Mission 2 entered again --------------------
freeport_mode:
 cmp dword ptr [ebp+{accepted.MODE:#x}],1
 jne freeport_other
 cmp dword ptr [{COOP:#x}],1
 jne {FREEPORT_OK:#x}
 call revisit_mode
 jmp {FREEPORT_OK:#x}
freeport_other:
 cmp dword ptr [ebp+{accepted.MODE:#x}],3
 jne {FREEPORT_REFUSE:#x}
 cmp dword ptr [{COOP:#x}],1
 jne {FREEPORT_REFUSE:#x}
 jmp {FREEPORT_OK:#x}

# EBP = manager in mode 1: a completed Mission 1 or 2 of a story campaign is in mode 3 again.  Every register is kept.
revisit_mode:
 pushad
 cld
 mov esi,[ebp+{accepted.CURRENT:#x}]
 cmp dword ptr [esi-4],{len(path)}
 jne load_keep
 mov edx,offset listed_name
 call same
 je load_search
 mov edx,offset first_listed_name
 call same_first
 jne load_keep
load_search:
 mov ebx,[ebp+{accepted.LISTED:#x}]
 test ebx,ebx
 jz load_keep
load_entry:
 cmp ebx,dword ptr [ebp+{accepted.LISTED_END:#x}]
 jae load_keep
 mov esi,[ebx]
 add ebx,4
 cmp dword ptr [esi-4],{len(name)}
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
 cmp ecx,{len(name)}
 jb load_char
 mov eax,ebp
{enter} call story_campaign
{leave} test eax,eax
 jz load_keep
 mov eax,[esp+8]                      # the saved EBP of pushad: the manager
 mov dword ptr [eax+{accepted.MODE:#x}],3
load_keep:
 popad
 ret

# ---- the accepted Save check (EBP = manager) and the writer's location label (ESI = manager) ------------------------------------------
save_mode:
 cmp dword ptr [ebp+{accepted.MODE:#x}],3
 jne save_go
 cmp dword ptr [{CONTEXT:#x}],{NUMBER}
 jne save_go
 cmp dword ptr [{COOP:#x}],1
 jne save_go
 jmp {accepted.SAVE_NEXT:#x}
save_go:
 jmp {prior[SAVE_MODE]:#x}

label:
 cmp dword ptr [esi+{accepted.MODE:#x}],3
 jne label_go
 cmp dword ptr [{CONTEXT:#x}],{NUMBER}
 jne label_go
 cmp dword ptr [{COOP:#x}],1
 jne label_go
 jmp {accepted.LABEL_NAMED:#x}
label_go:
 jmp {prior[LABEL]:#x}

# ---- one simulated tick (entered by the loop's call, ESI = World): both games decide the leave in the same tick -----------------------
world_step:
 pushfd
 pushad
 test esi,esi
 jz tick_out
 cmp esi,dword ptr [{WORLD:#x}]
 jne tick_out
 test byte ptr [esi+0x2eb],{accepted.TICK_MASK}
 jnz tick_out
 cmp dword ptr [{CONTEXT:#x}],{NUMBER}
 jne tick_out
 cmp dword ptr [{COOP:#x}],1
 jne tick_out
 cmp byte ptr [esi+0x7c9],0
 je tick_out
 mov eax,[{MANAGER:#x}]
 test eax,eax
 jz tick_out
 cmp dword ptr [eax+{accepted.MODE:#x}],3
 jne tick_out
 mov eax,[{accepted.HANDOFF:#x}]
 test eax,eax
 jz tick_free
 cmp eax,6
 jne tick_out
tick_free:
 mov eax,[{GAME:#x}]
 test eax,eax
 jz tick_out
 cmp dword ptr [eax+{accepted.TIMER + 1:#x}],0
 jne tick_out
{enter} call {test:#x}
 test eax,eax
 jz tick_done
 # Exactly what the script action ``End Mission`` does (0x680bfb..0x680c44): delay 1, due = now + 1, queue the timer.
 mov edx,[{GAME:#x}]
 lea esi,[edx+{accepted.TIMER:#x}]
 mov dword ptr [esi+1],1
 call {accepted.NOW:#x}
 add eax,1
 adc edx,0
 mov [esi+5],eax
 mov [esi+9],edx
 sub esp,8
 mov [esp],esi
 mov eax,esp
 lea ecx,[esp+4]
 push eax
 push dword ptr [{accepted.TIMERS + 4:#x}]
 push ecx
 mov ecx,{accepted.TIMERS:#x}
 call {accepted.QUEUE:#x}
 add esp,8
tick_done:
{leave}tick_out:
 popad
 popfd
 jmp {prior[STEP]:#x}

.balign 4
cache_path: .byte {accepted.wide(path)}
listed_name: .byte {accepted.wide(name)}
first_cache_path: .byte {accepted.wide(first_path)}
first_listed_name: .byte {accepted.wide(first_name)}
bunker_name: .asciz "{BUNKER_VARIABLE}"
variable_name: .asciz "{VARIABLE}"
variable_value: .asciz "{VALUE}"
'''


def build(address, test, prior):
    machine, labels = emitter.assemble(source(test, prior), address, 'mark_writer')
    if len(machine) > hotfix.PAGE:
        raise ValueError('Bounded Mission 2 revisit page exceeded')
    return machine + bytes(hotfix.PAGE - len(machine)), labels


def plan(raw):
    test, prior = verify(raw)
    machine, labels = build(hotfix.next_page_address(raw), test, prior)
    names = {CLICK: 'click', ACK: 'acknowledge', COMMIT: 'commit', LOAD_MODE: 'load_mode', SAVE_MODE: 'save_mode', LABEL: 'label',
             HOST_ACCEPT: 'host_accept', GUEST_ACCEPT: 'guest_accept'}
    patches = [(site, b'\xe9' + hotfix.rel32(site, labels[label])) for site, label in names.items()]
    patches += [(FREEPORT_MODE, b'\xe9' + hotfix.rel32(FREEPORT_MODE, labels['freeport_mode']) + b'\x90'),
                (WRITER, b'\xe8' + hotfix.rel32(WRITER, labels['mark_writer'])),
                (STEP, b'\xe8' + hotfix.rel32(STEP, labels['world_step']))]
    return machine, patches


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)
