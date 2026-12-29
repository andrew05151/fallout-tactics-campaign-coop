"""Alpha 4 layer (from the 2026-11-30 expansion investigation): the Guest's automatic reconnect Join clears the same
per-session interaction state that the Host's Load clears.

Human Beta 5 playtest, session 05:04Z (``poc/alpha4/expansion/SECTION4_GUEST_TRANSITION.md``).  The shared-dialogue page ``S = 0xa45000`` keeps
``state 2`` bound to a World and a Game (``S+4``, ``S+8``) after a conversation.  The Host clears it on every transition,
because its Load of the next map is a menu callback that runs the global runtime reset (the call at ``0x16063b8``).  The
Guest's automatic Join deliberately skips that reset (``campaign_session_lifecycle``: "automatic reconnect's exact internal
Join call preserves the continuing campaign"), so the Guest's page is cleared only by ``story_context_lost`` ->
``abandoned_story``, which runs inside the tick of the BOUND World (``0x1556864: cmp esi,[S+4]``).  That happens only when the
next map's World is allocated at the old World's address.  Under Wine it always is (every pair log: one address for the whole
process); on Windows the first transition after a cold Join moved it in all three sessions that had one.  With a different
address nothing clears the page: every admission check (``admission_ready``, the tick, the poll) compares the current World
with ``S+4`` and fails, the Guest never joins a conversation again, the Host's barter cannot stage (peer phase stays 1) and its
20 s recovery ends the Game (``recovery_result 2``).

The automatic Join (``J == 7``) happens after the Guest's previous session is retired, so no conversation can be live.  This
layer replaces the 11-byte block ``cmp [J],7 ; jne player_join ; jmp original_join`` at ``0x1606068`` by a jump to a stub that,
for the automatic Join only, calls the CURRENT callee of the global reset's call at ``0x16063b8`` (the whole chain later
layers hung on it: dialogue agreement words, Recruits capture and workflow words, the story page) and then continues to the
original Join.  The chain ends in ``mov [0xd02000],0`` (unified context); the stub saves and restores that word, so the only
state changed is the interaction scratch the Host clears at the same moment.  A player's own Join click is unchanged (it runs
the full reset as before).

The Recruits words matter for the same reason (``campaign_recruits_stale_state``): the capture record ``M`` keeps the
(epoch, admission) pair of the last Recruits window, and a new window with an equal pair is refused; the story counters
restart whenever the story page is cleared, on the Guest too.
"""
import struct

from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_hotfix_layer as hotfix
from tools.campaign_session_lifecycle import offset

SITE = 0x1606068                                  # automatic_join: cmp dword ptr [J],7 ; jne player_join ; jmp original_join
OLD = bytes.fromhex('833dc01d580107' '7502' 'eb30')
PLAYER_JOIN, ORIGINAL_JOIN = 0x1606073, 0x16060a3
J = 0x1581dc0
RESET_CALL = 0x16063b8                            # the global runtime reset's call of the interaction-reset chain
CONTEXT = 0xd02000
STORY = 0xa45000
HOOK_SPANS = ((SITE, len(OLD)),)


def verify(raw):
    at = offset(raw, SITE, len(OLD))
    if raw[at:at + len(OLD)] != OLD:
        raise ValueError(f'Exact automatic-Join block required at {SITE:#x}')
    at = offset(raw, PLAYER_JOIN, 2)
    if raw[at:at + 2] != b'\x9c\x60':             # pushfd ; pushad (player_join)
        raise ValueError('Exact player Join entry required')
    at = offset(raw, ORIGINAL_JOIN, 10)
    if raw[at:at + 10] != bytes.fromhex('c70504e0d00003000000'):
        raise ValueError('Exact original Join continuation required')
    return hotfix.jump_target(raw, RESET_CALL)


def source(chain):
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global automatic
automatic:
 cmp dword ptr [{J:#x}],7
 jne player
 pushfd
 pushad
 cld
 push dword ptr [{CONTEXT:#x}]
 call {chain:#x}
 pop dword ptr [{CONTEXT:#x}]
 popad
 popfd
 jmp {ORIGINAL_JOIN:#x}
player:
 jmp {PLAYER_JOIN:#x}
'''


def build(address, chain):
    machine, labels = emitter.assemble(source(chain), address, 'automatic')
    if len(machine) > hotfix.PAGE:
        raise ValueError('Bounded page exceeded')
    return machine + bytes(hotfix.PAGE - len(machine)), labels


def plan(raw):
    chain = verify(raw)
    machine, labels = build(hotfix.next_page_address(raw), chain)
    return machine, [(SITE, b'\xe9' + hotfix.rel32(SITE, labels['automatic']) + b'\x90' * (len(OLD) - 5))]


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)
