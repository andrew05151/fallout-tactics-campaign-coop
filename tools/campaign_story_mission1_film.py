"""V1.2: Mission 1's opening film holds both games when the mission is story 1.

Mission 1's ``before_first_tick`` trigger plays ``movie\\secondary.bik`` at the first tick, before the players' records are
active.  The shared film scope (``campaign_cinematic_containment``) accepts that only with a blank header: context 0, tick 0,
and every activation flag and DirectPlay id of players 1 and 38 zero, checked then against the two connected members.  The
pristine start World of the story Mission 1 comes from single player and carries its local player's id in player 1's record
(value 1 on both games, native 2026-12-24), so the scope refused it (stage 16) and each game played the film alone while both
Worlds ran behind it.

For story 1 the blank-header test now ignores player 1's id (that path takes its identities from the member list, never from
the records) and also accepts context 3, the Load episode's word, which a LOAD GAME inside a mission already carries.  Every
other condition stays: tick 0, no tick running, all other flags and ids zero, the two connected members.  Any other story
goes exactly where it went before.
"""
from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_hotfix_layer as hotfix
from tools import campaign_story_lobby as lobby
from tools.campaign_session_lifecycle import offset

SITE = 0x15e82d1                                   # cmp dword ptr [context],0 ... jne active_players  (``scope_body``)
END = 0x15e8329                                    # the first instruction of the blank-header path
ACTIVE = 0x15e839f
WORDS = 0x15530c0                                  # p1 +4, +8, +0x12c; p38 +4, +8, +0x12c; p1 +0x31; p38 +0x31 (containment D+64..D+92)
HOST_ID = WORDS + 6 * 4
CONTEXT, STORY = 0xd02000, 1
SITE_BYTES = bytes.fromhex(
    '833d0020d000000f85c100000083bdeb020000000f85b400000080bdd2050000000f85a7000000a1c03055010b05c43055010b05c8305501'
    '0b05cc3055010b05d03055010b05d43055010b05d83055010b05dc3055017576')
HOOK_SPANS = ((SITE, END - SITE),)


def verify(raw):
    at = offset(raw, SITE, len(SITE_BYTES))
    if len(SITE_BYTES) != END - SITE or raw[at:at + len(SITE_BYTES)] != SITE_BYTES:
        raise ValueError('Exact film scope blank-header test required')     # also refuses a second application


def source():
    others = [WORDS + 4 * i for i in (0, 1, 2, 3, 4, 5, 7)]
    gather = f' mov eax,dword ptr [{others[0]:#x}]\n' + ''.join(f' or eax,dword ptr [{a:#x}]\n' for a in others[1:])
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global scope_blank
scope_blank:
 cmp dword ptr [{CONTEXT:#x}],0
 je context_ok
 cmp dword ptr [{CONTEXT:#x}],3
 jne active
 cmp dword ptr [{lobby.STORY:#x}],{STORY}
 jne active
context_ok:
 cmp dword ptr [ebp+0x2eb],0
 jne active
 cmp byte ptr [ebp+0x5d2],0
 jne active
{gather} jne active
 cmp dword ptr [{lobby.STORY:#x}],{STORY}
 je blank
 cmp dword ptr [{HOST_ID:#x}],0
 jne active
blank:
 jmp {END:#x}
active:
 jmp {ACTIVE:#x}
'''


def build(address):
    machine, labels = emitter.assemble(source(), address, 'scope_blank')
    if len(machine) > hotfix.PAGE:
        raise ValueError('Bounded film scope page exceeded')
    return machine + bytes(hotfix.PAGE - len(machine)), labels


def plan(raw):
    verify(raw)
    machine, labels = build(hotfix.next_page_address(raw))
    patch = b'\xe9' + hotfix.rel32(SITE, labels['scope_blank'])
    return machine, [(SITE, patch + b'\x90' * (END - SITE - len(patch)))]


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)
