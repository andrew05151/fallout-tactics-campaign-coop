"""Release V1: the Host's 90 s limit on the shared START MISSION briefing runs only while it waits for a Guest after the admission.

Layer 24a records the briefing token when the Host's parked single-player mission is built, before the quicksave and the transfer, and
layer 24b cancels the briefing 90 s after that time (``B+0x19c``).  The Host can take the Guest's READY only after multiplayer admission, so
a transfer that took longer (Release V1 lets a healthy one run for minutes) left nothing of the limit: the Host dropped the briefing on its
first admitted update and both started the mission without it (owner review, finding 6).

At that first admitted update (``J == 1``; the Host records the admitted World, one instruction, re-pointed here) the clock now starts again.
The transfer's own limits end a transfer that stalls (``campaign_transfer_progress``); a Guest that leaves ends the wait as before, and one
that stays silent ends it 90 s after the admission.  The Mission 1 path does not pass this instruction and is unchanged.  While the Game
object cannot be read the token stays unbound and the instruction runs again; nothing is held and no READY is taken in that state.

A transfer that fails leaves its token recorded, and no session reset cleared it; the old limit merely made such a token expire.  So the
full session reset (the player's New / Join / Load, the chain head behind ``0x16063b8``) now drops a token that has not presented.  The
automatic transitions do not run that call, so a departure keeps its token.
"""
import struct

from tools import campaign_briefing_present as briefing
from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_hotfix_layer as hotfix
from tools.campaign_session_lifecycle import offset

B, TICK = briefing.B, briefing.TICK
WORLD_WORD, ROLE_WORD, CLOCK = B + 0x190, B + 0x174, B + 0x19c
SITE = 0x164da61                                # in layer 24b's page: ``d_host``, "mov [B+0x190],eax" in front of ``h_bound``
OLD = b'\xa3' + struct.pack('<I', WORLD_WORD)
# "cmp dword [B+0x174],0 ; jne h_bound" in front of the site and "cmp eax,[B+0x190]" behind it
GUARD = b'\x83\x3d' + struct.pack('<I', ROLE_WORD) + b'\x00\x75' + bytes([len(OLD)])
AFTER = b'\x3b\x05' + struct.pack('<I', WORLD_WORD)
RESET_SITE = 0x16063b8                          # the full session reset's call of the interaction-reset chain
STATE_WORD, RECORDED, DROPPED = B, 1, 6
HOOK_SPANS = ((SITE, len(OLD)), (RESET_SITE, 5))


def verify(raw):
    """The admission instruction and the reset call; EAX of the reset's current chain head is returned."""
    if raw[offset(raw, RESET_SITE, 5)] != 0xe8:
        raise ValueError(f'Exact session reset call required at {RESET_SITE:#x}')
    expected = GUARD + OLD + AFTER
    at = offset(raw, SITE - len(GUARD), len(expected))
    if raw[at:at + len(expected)] != expected:
        raise ValueError(f'Exact briefing admission instruction required at {SITE:#x}')
    return hotfix.jump_target(raw, RESET_SITE)


def source(chain):
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global admitted,forget
# EAX = the admitted World.  The caller compares it next; ECX and EDX are kept.
admitted:
 mov dword ptr [{WORLD_WORD:#x}],eax
 push eax
 push ecx
 push edx
 call dword ptr [{TICK:#x}]
 mov dword ptr [{CLOCK:#x}],eax
 pop edx
 pop ecx
 pop eax
 ret

# In front of the session reset's chain: a recorded token that never presented belongs to the session that ends.
forget:
 pushfd
 cmp dword ptr [{STATE_WORD:#x}],{RECORDED}
 jne kept
 mov dword ptr [{STATE_WORD:#x}],{DROPPED}
kept:
 popfd
 jmp {chain:#x}
'''


def build(address, chain):
    machine, labels = emitter.assemble(source(chain), address, 'admitted')
    if len(machine) > hotfix.PAGE:
        raise ValueError('Bounded page exceeded')
    return machine + bytes(hotfix.PAGE - len(machine)), labels


def plan(raw):
    chain = verify(raw)
    machine, labels = build(hotfix.next_page_address(raw), chain)
    return machine, [(SITE, b'\xe8' + hotfix.rel32(SITE, labels['admitted'])), (RESET_SITE, b'\xe8' + hotfix.rel32(RESET_SITE, labels['forget']))]


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)
