"""Release V1: the Guest's "Saving or Host menu - waiting" no longer covers a shared window that holds the World on purpose.

The banner (kind 2) is a stall detector: the World tick has not changed for 1800 ms.  A shared film, an authored message window, a
debrief and the Pip-Boy pages a hold counts stop the tick on purpose, and most of them leave the interface mode at 0 or 14
(``campaign_banner_play_mode``), so the Guest saw the Host-menu text over its own debrief and over the running film.

This layer is the newest link of the curtain's banner kind call (``0x16320c1``).  It asks what was there first and changes only an
answer of 0 or kind 2, only in a mission in interface mode 0 or 14, and only from the holds' own words.  A film that is over on
this game and still held for the partner says notice 11 on either player, the New Campaign's opening films included (no join
record exists there).  Everything else is for the Guest only:

* **This game's film or window is still open** (the film state is "playing"; the acknowledgement layer's ``own < armed``; the START
  MISSION briefing is presenting for this World): no banner.
* **This game has closed it and the partner has not** (the film is "local done" or "both done"; ``acked < armed``): the existing
  notice 11, "Wait for the other player.".
* Otherwise the earlier answer stands: a real Host menu or Save keeps its banner.

While an in-game Load has this Guest armed the earlier answer always stands (``campaign_load_late_loss``).  Conversations, shop screens
and the briefings run in other interface modes, in which the evaluator shows nothing already.

In both changed cases the evaluator's watched kind word is cleared, as ``campaign_banner_play_mode`` does for a native window, so the
frame between the release of a hold and the next World tick is not taken for an old stall.

Display only: no hold, tick, message or notice record is written, and the layer keeps no state.  No assembler is imported by the
launcher.
"""
import re

from tools import campaign_alpha5_state as alpha5
from tools import campaign_banner_play_mode as play
from tools import campaign_blocking_message_ack as ack
from tools import campaign_briefing_present as briefing
from tools import campaign_cinematic_playback as film
from tools import campaign_film_partner_lost as partner_lost
from tools import campaign_hotfix_layer as hotfix
from tools import campaign_refusal_notice as notice
from tools import campaign_transfer_scratch as scratch
from tools.campaign_session_lifecycle import offset

KIND_SITE = notice.KIND_SITE                     # curtain frame: call <banner kind chain>
KIND_STALLED, KIND_WAIT = 2, notice.WAIT
FILM = partner_lost.FILM                         # +0 state (0 none, 1 playing, 2 local done, 3 both done), +4 World
# The acknowledgement layer's words, where ``campaign_transfer_scratch`` moved them (its module constants keep the old addresses).
W, ARMED, OWN, ACKED = (address - scratch.OLD + scratch.NEW for address in (ack.W, ack.ARMED, ack.OWN, ack.ACKED))
BRIEFING, BRIEFING_WORLD = briefing.B, briefing.B + 0x1b0       # +0 state (3 presenting), the presented World
LOAD_ARMED = alpha5.SEAMLESS + 4
COOP, J, WORLD, GAME, GAME_VTABLE, MODE = 0x948000, 0x1581dc0, 0x8bc564, 0x8bc384, 0x801ac8, 0x156
WATCH_KIND = play.WATCH_KIND
HOOK_SPANS = ((KIND_SITE, 5),)


def _word(value):
    return re.escape(value.to_bytes(4, 'little'))


def holds():
    """(name, pattern, start, size): each hold's own test of its words, as it stands in the page that runs it."""
    return (
        # film driver: cmp [D],2 ; je local_done ; cmp [D],3 ; je release_ready   and   cmp eax,[D+4] ; jne retired
        ('film state', rb'\x83\x3d' + _word(FILM) + rb'\x02.{2,6}?\x83\x3d' + _word(FILM) + rb'\x03', film.ADDRESS),
        ('film World', rb'\x3b\x05' + _word(FILM + 4), film.ADDRESS),
        # can-step stub: cmp esi,[W] ; jne ; mov eax,[ARMED] ; cmp [OWN],eax ; jb ; cmp [ACKED],eax ; jae
        ('message hold', rb'\x3b\x35' + _word(W) + rb'.{2,6}?\xa1' + _word(ARMED) + rb'\x39\x05' + _word(OWN) + rb'\x72.\x39\x05'
         + _word(ACKED), None),
    )


def verify(raw):
    for name, pattern, page in holds():
        if page is None:                        # the acknowledgement layer's page, reached from its own arming site
            if raw[offset(raw, ack.ARM, 1)] != 0xe9:
                raise ValueError('The message acknowledgement layer is required')
            page = hotfix.jump_target(raw, ack.ARM) & ~(hotfix.PAGE - 1)
        at = offset(raw, page, hotfix.PAGE)
        if not re.search(pattern, raw[at:at + hotfix.PAGE], re.DOTALL):
            raise ValueError(f'The words of the {name} are not where this layer reads them')
    # START MISSION: mov edx,[B+0x1b0] ; cmp dword [B],3   (the World of a presenting briefing)
    if not re.search(rb'\x8b\x15' + _word(BRIEFING_WORLD) + rb'\x83\x3d' + _word(BRIEFING) + rb'\x03', raw, re.DOTALL):
        raise ValueError('The words of the START MISSION briefing are not where this layer reads them')
    if raw[offset(raw, KIND_SITE, 1)] != 0xe8 or hotfix.jump_target(raw, KIND_SITE) < 0x1600000:
        raise ValueError(f'Chained banner kind call required at {KIND_SITE:#x}')
    # a second application: the chain's head is already this layer (mov dword [watched kind],0 ; mov eax,11)
    head = offset(raw, hotfix.jump_target(raw, KIND_SITE), 1)
    if b'\xc7\x05' + WATCH_KIND.to_bytes(4, 'little') + bytes(4) + b'\xb8' + KIND_WAIT.to_bytes(4, 'little') in raw[head:head + 0x200]:
        raise ValueError('The shared window banner is already present')


def source(previous):
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global kind
# The curtain frame's kind call (every register was saved by the frame hook; the chain below clobbers EAX and ECX as before).
kind:
 call {previous:#x}
 test eax,eax
 jz ours
 cmp eax,{KIND_STALLED}
 jne done
ours:
 cmp dword ptr [{COOP:#x}],1
 jne done
 cmp dword ptr [{LOAD_ARMED:#x}],1
 je done
 mov ecx,[{WORLD:#x}]
 test ecx,ecx
 jz done
 mov edx,[{GAME:#x}]
 test edx,edx
 jz done
 cmp dword ptr [edx],{GAME_VTABLE:#x}
 jne done
 mov edx,[edx+{MODE:#x}]
 cmp edx,14
 je play
 test edx,edx
 jnz done
play:
 # A film that is over here and still held: either player, also without a join record (a New Campaign has none, J stays 0).
 cmp [{FILM + 4:#x}],ecx
 jne guest
 cmp dword ptr [{FILM:#x}],2              # 2 or 3: ours is over, the hold is not
 jae partner
guest:
 cmp dword ptr [{J + 4:#x}],2
 jne done
 cmp dword ptr [{J:#x}],1
 jne done
 cmp [{FILM + 4:#x}],ecx
 jne message
 cmp dword ptr [{FILM:#x}],1
 je own_open                              # this game's film is playing
message:
 cmp [{W:#x}],ecx
 jne start
 mov edx,[{ARMED:#x}]
 cmp [{OWN:#x}],edx
 jb own_open
 cmp [{ACKED:#x}],edx
 jb partner
start:
 cmp dword ptr [{BRIEFING:#x}],3
 jne done
 cmp [{BRIEFING_WORLD:#x}],ecx
 jne done
own_open:
 mov dword ptr [{WATCH_KIND:#x}],0
 xor eax,eax
 ret
partner:
 mov dword ptr [{WATCH_KIND:#x}],0
 mov eax,{KIND_WAIT}
done:
 ret
'''


def build(address, previous):
    from tools.campaign_freeport_debrief_patch import assemble
    machine, labels = assemble(source(previous), address, 'kind')
    if len(machine) > hotfix.PAGE:
        raise ValueError('Bounded shared window banner page exceeded')
    return machine + bytes(hotfix.PAGE - len(machine)), labels


def plan(raw):
    verify(raw)
    machine, labels = build(hotfix.next_page_address(raw), hotfix.jump_target(raw, KIND_SITE))
    return machine, [(KIND_SITE, b'\xe8' + hotfix.rel32(KIND_SITE, labels['kind']))]


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)
