"""V1.3: the Host's World Map is shown when it is ready, not while its return save is still to be written.

Back from a mission or an encounter, the Host's World Map was drawn at once, but the map's own autosave ("return save",
``campaign_map_autosave`` and ``campaign_mission_return_autosave``) still waited for the launcher.  Until it was written the Host's
clicks on a destination were swallowed, and writing it drew the game's loading picture over the map for a moment.

While that save is pending, the screen that was there before (the loading picture) stays: the engine's present is skipped, keys,
mouse presses, wheel and movement do not reach the hidden map, and the map does not scroll at the screen's edges (the engine sets
those flags from the pointer on every tick, so the World Map's edge test answers no and the four flags are cleared).  The condition is the autosave's own: the Host's map window is
running, its ``qualify`` routine accepts it, its state is 1 (waiting) or 2 (writing) and the map is the top window.  The first frame
after that presents the whole screen: the finished map, ready for input.

It never stays: it ends when the save is written or failed (the autosave gives up after 12 s), the map is no longer running, a
transition begins, another
window is on top of the map (message box, lost partner, film, quit question) and after ``LIMIT_MS`` in any case.  Input queued while
the save blocks the game is still swallowed, because the hold ends only ``DRAIN_MS`` after the condition did.

The Guest writes no such save and is unchanged.  Presentation only: nothing of the World, the packets or the autosave is changed.
"""
from tools import campaign_alpha5_state as alpha5
from tools import campaign_edge_gate as edge
from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_hotfix_layer as hotfix
from tools import campaign_loading_curtain as curtain
from tools import campaign_map_autosave as autosave
from tools import campaign_map_transition as maps
from tools.campaign_session_lifecycle import offset

S = alpha5.V13_MAPWAIT
HELD, SINCE, ENDING, GIVEN_UP, HOLDS, DROPS, SWALLOWED, LIMITS = (S + 4 * i for i in range(8))
FRAME_HOOK, INPUT_HOOK = curtain.FRAME_HOOK, curtain.INPUT_HOOK
FRAME_SKIP, FRAME_FULL, INPUT_DEFAULT = curtain.FRAME_SKIP, curtain.FRAME_FULL, curtain.INPUT_DEFAULT
CURTAIN_STATE = curtain.DATA + curtain.O_STATE
TICK = curtain.TICK
MAP_WM, WM_TOP = 0xb7, 0x173            # map window -> its window manager -> the topmost modal window
LIMIT_MS, DRAIN_MS = 15000, 100
# keys down and characters, mouse movement, button presses and double clicks, wheel; releases and system keys stay
MESSAGES = (0x100, 0x102, 0x200, 0x201, 0x203, 0x204, 0x206, 0x207, 0x209, 0x20a)
EDGE_HOOK = 0x6b6a8f                    # the World Map window's per-tick edge scroll test (chained by campaign_edge_gate)
MAP_VIEW = edge.VIEWS[EDGE_HOOK][0]     # map window -> the map child, which holds the scroll flags
HOOK_SPANS = ((FRAME_HOOK, 5), (INPUT_HOOK, 6), (EDGE_HOOK, 5))


def verify(raw):
    """(frame hook's target, input hook's target, edge test's target, the autosave's qualify routine) from the composed image."""
    at = offset(raw, FRAME_HOOK, 8)
    if raw[at] != 0xe9 or raw[at + 5:at + 8] != b'\x90\x90\x90':
        raise ValueError('Exact chained frame hook required')
    at = offset(raw, INPUT_HOOK, 6)
    if raw[at] != 0xe9 or raw[at + 5] != 0x90:
        raise ValueError('Exact chained input hook required')
    at = offset(raw, EDGE_HOOK, 5)
    if raw[at] != 0xe8:
        raise ValueError('Exact chained edge scroll test required')
    for setter in edge.MAP_SETTERS:
        at = offset(raw, setter, len(edge.SETTER_HEAD))
        if raw[at:at + len(edge.SETTER_HEAD)] != edge.SETTER_HEAD:
            raise ValueError(f'Exact edge flag setter required at {setter:#x}')
    writer = hotfix.jump_target(raw, autosave.CALL)
    labels = autosave.code(writer & ~(hotfix.PAGE - 1))[1]
    qualify = labels['qualify']
    at = offset(raw, qualify, 9)
    if labels['writer'] != writer or raw[at] != 0xe8 or hotfix.jump_target(raw, qualify) != labels['scope'] or raw[at + 5:at + 7] != b'\x85\xc0':
        raise ValueError('Exact accepted map autosave qualification required')
    return (hotfix.jump_target(raw, FRAME_HOOK), hotfix.jump_target(raw, INPUT_HOOK), hotfix.jump_target(raw, EDGE_HOOK),
            qualify)


def source(frame_prior, input_prior, edge_prior, qualify):
    clear = ''.join(f' push 0\n mov ecx,edi\n call {setter:#x}\n' for setter in edge.MAP_SETTERS)
    compare = ''.join(f' cmp ebp,{message:#x}\n je swallow\n' for message in MESSAGES)
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global frame,gate,scroll
.equ A,{maps.DATA:#x}
.equ J,{curtain.J:#x}
.equ C,{autosave.STATE:#x}

# ---------------------------------------------------------------- frame hook, ahead of the loading curtain
frame:
 pushfd
 pushad
 cld
 cmp dword ptr [{CURTAIN_STATE:#x}],0
 jne idle                        # the loading curtain owns the screen and the input
 call wanted
 test eax,eax
 jz not_wanted
 cmp dword ptr [{GIVEN_UP:#x}],0
 jne pass
 mov dword ptr [{ENDING:#x}],0
 cmp dword ptr [{HELD:#x}],0
 jne check_limit
 call dword ptr [{TICK:#x}]
 mov [{SINCE:#x}],eax
 mov dword ptr [{HELD:#x}],1
 inc dword ptr [{HOLDS:#x}]
 jmp skip
check_limit:
 call dword ptr [{TICK:#x}]
 sub eax,[{SINCE:#x}]
 cmp eax,{LIMIT_MS}
 jb skip
 inc dword ptr [{LIMITS:#x}]
 mov dword ptr [{GIVEN_UP:#x}],1
 jmp release
not_wanted:
 mov dword ptr [{GIVEN_UP:#x}],0
 cmp dword ptr [{HELD:#x}],0
 je pass
 call dword ptr [{TICK:#x}]
 cmp dword ptr [{ENDING:#x}],0
 jne draining
 mov [{ENDING:#x}],eax
 jmp skip
draining:
 sub eax,[{ENDING:#x}]
 cmp eax,{DRAIN_MS}
 jb skip
release:
 mov dword ptr [{HELD:#x}],0
 mov dword ptr [{ENDING:#x}],0
 inc dword ptr [{DROPS:#x}]
 popad
 popfd
 jmp {FRAME_FULL:#x}             # the whole screen once: the map as it now is
idle:
 mov dword ptr [{HELD:#x}],0
 mov dword ptr [{ENDING:#x}],0
pass:
 popad
 popfd
 jmp {frame_prior:#x}
skip:
 popad
 popfd
 jmp {FRAME_SKIP:#x}             # nothing is presented: the screen before the map stays

# EAX = 1 while the Host's running World Map is top and its return save is waiting or being written.
wanted:
 cmp dword ptr [0x948000],1
 jne no
 cmp dword ptr [A],2
 jne no
 cmp dword ptr [A+4],1
 jne no
 mov eax,[J]                     # a transition has begun: the loading curtain must be able to rise
 sub eax,3
 cmp eax,8
 jb no
 cmp dword ptr [C],2
 jne not_writing
 mov eax,[{HELD:#x}]             # the save's own progress pictures
 ret
not_writing:
 mov ecx,[A+16]
 test ecx,ecx
 jz no
 call {qualify:#x}               # the autosave's own test; it opens the lease as its next map tick would
 test eax,eax
 jz no
 cmp dword ptr [C],1
 jne no
 mov edx,[A+12]
 mov eax,[edx+{MAP_WM:#x}]
 test eax,eax
 jz no
 cmp [eax+{WM_TOP:#x}],edx
 jne no
 mov eax,1
 ret
no:
 xor eax,eax
 ret

# ---------------------------------------------------------------- edge scroll test (ESI = map window), called; AL = applies
scroll:
 cmp dword ptr [{HELD:#x}],0
 jne still
 jmp {edge_prior:#x}
still:
 pushad
 mov edi,[esi+{MAP_VIEW:#x}]
{clear} popad
 xor eax,eax
 ret

# ---------------------------------------------------------------- input gate (EBP = message)
gate:
 pushfd
 pushad
 cmp dword ptr [{HELD:#x}],0
 je gate_pass
 call dword ptr [{TICK:#x}]
 sub eax,[{SINCE:#x}]
 cmp eax,{LIMIT_MS}
 jae gate_pass
{compare} jmp gate_pass
swallow:
 inc dword ptr [{SWALLOWED:#x}]
 popad
 popfd
 jmp {INPUT_DEFAULT:#x}
gate_pass:
 popad
 popfd
 jmp {input_prior:#x}
'''


def build(address, frame_prior, input_prior, edge_prior, qualify):
    machine, labels = emitter.assemble(source(frame_prior, input_prior, edge_prior, qualify), address, 'frame')
    if len(machine) > hotfix.PAGE:
        raise ValueError('Bounded map save wait page exceeded')
    return machine + bytes(hotfix.PAGE - len(machine)), labels


def plan(raw):
    priors = verify(raw)
    alpha5.verify_free(raw, S, 0x40)
    machine, labels = build(hotfix.next_page_address(raw), *priors)
    return machine, [(FRAME_HOOK, b'\xe9' + hotfix.rel32(FRAME_HOOK, labels['frame'])),
                     (INPUT_HOOK, b'\xe9' + hotfix.rel32(INPUT_HOOK, labels['gate'])),
                     (EDGE_HOOK, b'\xe8' + hotfix.rel32(EDGE_HOOK, labels['scroll']))]


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)
