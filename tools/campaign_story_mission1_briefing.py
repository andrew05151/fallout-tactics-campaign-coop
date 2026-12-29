"""V1.2: the Mission 1 briefing is presented to both players after the opening film, and only the Host starts the mission.

A story Mission 1 is opened by a Co-op Load of its start save.  The stock game shows no briefing for a loaded save, and the
shared briefing layers only know a parked departure World (Missions 2 and later) or the old co-op Mission 1 (context 0).
The start World already carries its Pip-Boy briefing note, so only the admission of the accepted briefing is missing.

This page chains in front of the end-of-tick hop of ``campaign_briefing_present`` and acts once per delivered World, when the
mission is story 1 in context 3, the World is in its first ``WINDOW`` ticks, the reconnect word is settled and no film is
pending or running:

* **Host:** the token a departure records (state 1, mission key 3, armed with the accepted ``arm_common``).  The accepted
  drive then waits for the Guest's READY and presents exactly as for every other story mission.
* **Guest:** forgets the World it armed last and any READY window already opened, so the accepted drive opens a fresh one.
  The window is 60 seconds and the film is longer: without this a Guest whose window began before the film stayed silent.

A delivery is told by the menu episode and the delivery epoch (``J+16``), never by the World's address alone: LOAD GAME in
the running game keeps the episode, and its new World may get the old one's address.

A save from later in the mission is past the window and shows nothing.  State: ``V12_FIRST`` +0 World, +4 menu episode,
+0x2c delivery epoch.
"""
from tools import campaign_alpha5_state as state
from tools import campaign_briefing_present as briefing
from tools import campaign_briefing_suppress as suppress
from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_hotfix_layer as hotfix
from tools import campaign_story_lobby as lobby
from tools.campaign_session_lifecycle import offset

SITE = briefing.HOP_SITE                          # jmp to the accepted briefing hop
STORY, CONTEXT_STORY, KEY, WINDOW = 1, 3, 3, 30
ARMED_WORLD, ARMED_EPISODE, ARMED_EPOCH = state.V12_FIRST, state.V12_FIRST + 4, state.V12_FIRST + 0x2c
B, J = briefing.B, briefing.J
HOP = 0x164d769                                   # the end-of-tick hop of the accepted presenter
HOP_BYTES = bytes.fromhex('9c60a10014550183f801744f83f80374')
HOOK_SPANS = ((SITE, 5),)


def verify(raw):
    """(the accepted hop's entry, ``arm_common`` in the accepted suppress page), both proved by their bytes."""
    at = offset(raw, SITE, 5)
    if raw[at] != 0xe9 or hotfix.jump_target(raw, SITE) != HOP:          # also refuses a second application
        raise ValueError('Accepted briefing tick hop required')
    at = offset(raw, HOP, len(HOP_BYTES))
    if raw[at:at + len(HOP_BYTES)] != HOP_BYTES:
        raise ValueError('Exact accepted briefing tick hop required')
    page = hotfix.jump_target(raw, suppress.SITE) & ~(hotfix.PAGE - 1)
    machine, labels = suppress.build(page)
    first = labels['arm_common'] - page
    end = machine.index(b'\x5a\x59\x58\xc3', first) + 4                # pop edx ; pop ecx ; pop eax ; ret
    start = offset(raw, page, hotfix.PAGE)
    if raw[start + first:start + end] != machine[first:end]:
        raise ValueError('Accepted briefing token routine required')
    return HOP, labels['arm_common']


def source(hop, arm):
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global first_brief
first_brief:
 pushfd
 pushad
 cld
 cmp dword ptr [{briefing.COOP:#x}],1
 jne out
 cmp dword ptr [{lobby.STORY:#x}],{STORY}
 jne out
 cmp dword ptr [{briefing.CONTEXT:#x}],{CONTEXT_STORY}
 jne out
 cmp dword ptr [{J:#x}],1
 jne out
 cmp dword ptr [{briefing.CINEMATIC:#x}],0
 jne out
 mov ecx,[{briefing.WORLD:#x}]
 test ecx,ecx
 jz out
 cmp byte ptr [ecx+0x7c9],1
 jne out
 cmp dword ptr [ecx+0x2eb],{WINDOW}
 jae out
 mov eax,[{briefing.EPISODE:#x}]
 cmp eax,[{ARMED_EPISODE:#x}]
 jne fresh
 mov edx,[{J + 16:#x}]
 cmp edx,[{ARMED_EPOCH:#x}]
 jne fresh
 cmp ecx,[{ARMED_WORLD:#x}]
 je out
fresh:
 cmp dword ptr [{J + 4:#x}],2
 ja out
 cmp dword ptr [{J + 4:#x}],1
 jb out
 mov [{ARMED_WORLD:#x}],ecx
 mov [{ARMED_EPISODE:#x}],eax
 mov eax,[{J + 16:#x}]
 mov [{ARMED_EPOCH:#x}],eax
 cmp dword ptr [{B:#x}],3
 je out
 cmp dword ptr [{J + 4:#x}],2
 je guest
 mov dword ptr [{B:#x}],1
 mov dword ptr [{B + 4:#x}],{KEY}
 inc dword ptr [{B + 8:#x}]
 mov eax,[ecx+0x2eb]
 mov [{B + 0x14:#x}],eax
 mov eax,[{J:#x}]
 mov [{B + 0x18:#x}],eax
 call {arm:#x}
 jmp out
guest:
 mov dword ptr [{B:#x}],0
 mov dword ptr [{B + 0x190:#x}],0
out:
 popad
 popfd
 jmp {hop:#x}
'''


def build(address, hop, arm):
    machine, labels = emitter.assemble(source(hop, arm), address, 'first_brief')
    if len(machine) > hotfix.PAGE:
        raise ValueError('Bounded Mission 1 briefing page exceeded')
    return machine + bytes(hotfix.PAGE - len(machine)), labels


def plan(raw):
    hop, arm = verify(raw)
    machine, labels = build(hotfix.next_page_address(raw), hop, arm)
    return machine, [(SITE, b'\xe9' + hotfix.rel32(SITE, labels['first_brief']))]


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)
