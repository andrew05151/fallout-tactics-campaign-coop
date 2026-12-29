"""Alpha 5 Checkpoint 3 PO-22: the authored special Z22 (the cow-tipping brahmin field) starts in co-op, and the recognizer admits it.

Symptom (``poc/alpha5/ALPHA5_CP3_SE_FD_REPORT.md``): admitted by force, Z22 crashed both games at tick 0 (Host page fault at ``0x4e0848``, Guest at
``0x640b40``).  Those two faults are secondary.  Wine's debugger on both games of the pair shows the primary event: after the adapted World
loaded (39 controllers, ``World+0x7c9`` = 1) the World start call ``0x637619`` returns false on BOTH games, the start routine throws its own
``mission_start`` text ("Failed to start mission", ``0x8a9938``, thrown at ``0x63762d``), the shell's catch block builds a MainMenu (``0x6bff50``) and
resets the World (``0x5045e0``) while the game window and the minimap timer still run with the cached Player of the vanished World, which is the
known stale-Player use-after-free of the exit window (``poc/alpha4/ALPHA4_OPUS_RETIREMENT_CRASH_REPORT.md``).

Who returns false: the roster validator on the cache page ``0x15d3000`` (``player_loop``), run by the Host and the Guest.  It refuses every
controller that is neither human (kind 2) nor an AI controller (kind 1) as soon as the controller owns units: ``cmp eax,0 / je`` then
``cmp dword ptr [esi+0x159],1 / jne fail`` at ``0x15d3300..0x15d330c`` (fail = ``0x15d35df``).  Two accepted layers already exempt one kind-0 controller
that holds units each: ``campaign_story_scenery`` (the Scenery controller 0 of every story map, the native finding of the M4 start crash) and
``campaign_story_m1015_disabled`` (Coldwater's controller 17).  Z22's authored player table is ``Scenery`` (0, kind 0), ``Human`` (1, kind 2) and
``TippableBrahmin`` (2, **kind 0**), and the map files its 14 brahmin under controller 2 (``Player Index 2``): a kind-0 controller other than controller 0
that owns units, the first controller the validator refuses.  Of the 30 original authored encounters (T01-T04 and Z01-Z27 without Z13, read from the
original archive) Z22 is the only one that owns units through a kind-0 controller other than controller 0; Z18, Z19, Z24 and the others file their
units under kind-1 AI controllers ('Turrets', 'Cow', 'BOSguy', 'Komodo ...').  The earlier lead (Z22's human controller being 'Human' on team 0) is
refuted: the Host's own native capture already has it on team 1, as in every other encounter.

Change (one page and one immediate).  The validator's per-controller site ``0x15d32f6`` is the chain the Scenery and Coldwater exemptions already use; this
page goes in front of the accepted Coldwater page.  A controller of index 2 whose kind word is 0 and which holds units, **while the World being started is
the authored special Z22**, is skipped exactly like the Scenery controller (``jmp 0x15d35c9``, the next controller).  "The World being started is Z22" is two
live words: the unified context word ``[0xd02000]`` is 4 (the authored-encounter context, as ``campaign_authored_click_line`` tests it) and the selector
``[0xd0a040]`` is ``'Z' << 8 | 22`` = 0x5a16 (the packed map number the recognizer returns and every authored layer reads).  The selector alone is not
enough (Sol, Checkpoint 3 cp3f verdict 5, finding 3): only the encounter classifier clears it (the first instruction of ``lobby_encounter``), a story lobby
match bypasses that classifier and the general lobby reset clears the story and team words only, so after Z22 the word stays 0x5a16 until the next
encounter lobby.  Measured on the Wine pair (both games, the diagnostic ring of the validator site, ``ALPHA5_CP3_SP_REPORT.md``, "Sol cp3f finding 3"):
on the world map after Z22 the context word is still 4 and the selector still 0x5a16, but at the roster validator of the next story World start (Mardin) the
context word is 3, so the context word qualifies the selector at exactly the moment that matters.  An empty controller, any other index, kind, story,
context or special, and every encounter that is not Z22 take the accepted path with every register as found (only flags change, which the displaced
instructions also set).  The skipped controller is a disabled one: the engine never runs an AI for kind 0
and the original single-player game starts the same map with the same table.  The same layer turns the immediate of Z22's pair in the authored-encounter
recognizer (``cmp eax,22`` at ``0x1633508``) into -1, exactly as ``campaign_special_admit`` does for Z19, Z23 and Z24, so the admission is never shipped
without the validator fix.  Z13 and Z18 stay refused; the accepted ``campaign_special_admit`` is untouched.

No state words (reads ``[0xd02000]``, ``[0xd0a040]`` and the validator's own record).  No assembler is imported by the launcher.
"""
from tools import campaign_hotfix_layer as hotfix
from tools import campaign_special_admit as admit
from tools.campaign_session_lifecycle import offset

NUMBER = 22                              # the recognizer's map number of Z22
PAIR = 0x1633508                         # its ``cmp eax,22 / je authored_bad`` pair (campaign_special_admit.REFUSED_CHAIN[22])
SITE = 0x15d32f6                         # the validator's per-controller site (campaign_story_scenery.SITE)
CONTEXT = 0xd02000                       # the unified context word (campaign_authored_click_line.CONTEXT): 0..3 the story contexts, 4 an encounter
ENCOUNTER = 4                            # the authored-encounter context (campaign_encounter_admission: capture.COMMITTED)
AUTHORED = 0xd0a040                      # the packed map number of the selected authored special encounter, 0 when none ('Z' << 8 | number; campaign_authored_click_line, campaign_revisit_exit_grid)
Z22 = 0x5a16                             # ord('Z') << 8 | 22: live word of the Z22 run, read on both games while the validator refused it
CONTROLLER = 2                           # Z22 'TippableBrahmin'
KIND = 0x159                             # the controller record's kind word (0 scenery, 1 AI, 2 human; campaign_story_m1015_disabled.KIND)
UNIT_COUNT = 0x4f                        # the controller record's unit-list count (campaign_story_scenery.UNIT_COUNT)
NEXT_CONTROLLER = 0x15d35c9              # campaign_story_scenery.NEXT_CONTROLLER
HOOK_SPANS = ((SITE, 5), (PAIR + 2, 1))
# The assembler and the accepted exemption pages are imported where they are used, never at import (the launcher reads HOOK_SPANS only).


def _accepted():
    from tools import campaign_freeport_debrief_patch as emitter
    from tools import campaign_story_m1015_disabled as coldwater
    from tools import campaign_story_scenery as scenery
    return emitter, coldwater, scenery


def entry(raw):
    """The accepted exemption page the validator's site currently enters (Coldwater's)."""
    at = offset(raw, SITE, 5)
    if raw[at] != 0xe9:
        raise ValueError('Exact story roster validator exemption required')
    return hotfix.jump_target(raw, SITE)


def _coldwater_following(raw, page):
    """The page the Coldwater exemption forwards to (its last instruction is ``jmp following``)."""
    emitter, coldwater, _ = _accepted()
    probe, _ = emitter.assemble(coldwater.source(page + 0x100000), page, 'exempt')    # a far dummy: the final jump is always the five-byte form
    last = page + len(probe) - 5
    if raw[offset(raw, last, 1)] != 0xe9:
        raise ValueError('Exact Coldwater exemption page required')
    return hotfix.jump_target(raw, last)


def verify(raw):
    emitter, coldwater, accepted = _accepted()
    page = entry(raw)
    following = _coldwater_following(raw, page)
    expected, labels = emitter.assemble(coldwater.source(following), page, 'exempt')
    at = offset(raw, page, len(expected))
    if labels['exempt'] != page or raw[at:at + len(expected)] != expected:
        raise ValueError('Exact accepted Coldwater exemption page required')       # refuses a second application
    scenery, _ = emitter.assemble(accepted.source(), following, 'exempt')
    at = offset(raw, following, len(scenery))
    if raw[at:at + len(scenery)] != scenery:
        raise ValueError('Exact accepted Scenery exemption page required')
    for address, expected in ((admit.RANGE_CHECK, admit.RANGE_BYTES), (admit.SUFFIX, admit.SUFFIX_BYTES), (admit.BAD, admit.BAD_BYTES)):
        at = offset(raw, address, len(expected))
        if raw[at:at + len(expected)] != expected:
            raise ValueError(f'Exact authored recognizer context required at {address:#x}')
    at = offset(raw, PAIR, 5)
    if raw[at:at + 4] != admit._pair(NUMBER) or PAIR + 5 + raw[at + 4] != admit.BAD:
        raise ValueError(f'Exact authored recognizer refusal of map {NUMBER} required at {PAIR:#x}')


def source(following):
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global exempt
# EBX = controller index, ESI = its record.  Only the flags are changed, which the displaced pair also set.
exempt:
 cmp ebx,{CONTROLLER}
 jne following
 cmp dword ptr [{CONTEXT:#x}],{ENCOUNTER}
 jne following
 cmp dword ptr [{AUTHORED:#x}],{Z22:#x}
 jne following
 cmp dword ptr [esi+{KIND:#x}],0
 jne following
 cmp dword ptr [esi+{UNIT_COUNT:#x}],0
 jne {NEXT_CONTROLLER:#x}
following:
 jmp {following:#x}
'''


def build(address, following):
    emitter, _, _ = _accepted()
    machine, labels = emitter.assemble(source(following), address, 'exempt')
    if len(machine) > hotfix.PAGE:
        raise ValueError('Bounded special exemption page exceeded')
    return machine + bytes(hotfix.PAGE - len(machine)), labels['exempt']


def plan(raw):
    verify(raw)
    machine, start = build(hotfix.next_page_address(raw), entry(raw))
    return machine, [(SITE, b'\xe9' + hotfix.rel32(SITE, start)), (PAIR + 2, admit.ADMIT)]


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)
