"""V1.1: "Wait for the other player." on whichever game stands still for the partner's message window.

``campaign_shared_window_banner`` gives that notice to a Guest whose own window is closed while the Host still reads.  The same silence exists
the other way round, and the Host said nothing (V1 report, item 2.6; native Wine 2026-12-24):

* the Host closes a shared message window (a "Success" text, a debrief) before the Guest: the message acknowledgement layer holds the World
  until the Guest has pressed DONE;
* the Guest has a window open that the Host does not have, the Help screen for one, or a text the Guest reached first:
  ``campaign_guest_popup_hold`` holds the Host's World until it is closed.

And in that second case the Guest itself read "Saving or Host menu - waiting" over its own window (the Help screen, same run).

This layer is the newest link of the curtain's banner kind call (``0x16320c1``).  It asks what was there first and changes only an answer of 0
or kind 2, only in co-op, in a mission in interface mode 0 or 14 and not while an in-game Load has this game armed.

With a message window open on this game it says nothing new.  It only takes the stall banner (2) away from a Guest that has reported its
own window to the Host (``campaign_guest_popup_hold``'s word, set only on the Guest): the stall is then that window's.

With no window open here, and outside a transition (``J`` 2..10), it reads the two holds' own words:

* the acknowledgement layer (either player, a New Campaign without a join record included): this game has dismissed the newest window
  (``own >= armed``) and the partner's dismissal is not confirmed (``acked < armed``);
* the Guest window hold (words that only the Host ever sets): the Guest's window is open and belongs to this World.

Either way the answer is notice 11, and the evaluator's watched kind word is cleared as in ``campaign_banner_play_mode``.

Display only: no hold, tick, message or notice record is written, and the layer keeps no state.  No assembler is imported by the launcher.
"""
import re

from tools import campaign_alpha5_state as alpha5
from tools import campaign_banner_play_mode as play
from tools import campaign_blocking_message_ack as ack
from tools import campaign_guest_popup_hold as popup
from tools import campaign_hotfix_layer as hotfix
from tools import campaign_refusal_notice as notice
from tools import campaign_transfer_scratch as scratch
from tools.campaign_session_lifecycle import offset

KIND_SITE = notice.KIND_SITE                     # curtain frame: call <banner kind chain>
KIND_STALLED, KIND_WAIT = 2, notice.WAIT


def _moved(address):
    """A word of the interaction scratch, where ``campaign_transfer_scratch`` put it."""
    return address - scratch.OLD + scratch.NEW


W, ARMED, OWN, ACKED = (_moved(address) for address in (ack.W, ack.ARMED, ack.OWN, ack.ACKED))
GUEST_OPEN, GUEST_WORLD = _moved(popup.Q), _moved(popup.Q + 4)     # set on the Host only: the Guest's window is open, in this World
REPORTED = _moved(popup.Q + 12)                  # set on the Guest only: it told the Host that its window is open
LOAD_ARMED = alpha5.SEAMLESS + 4
COOP, J, WORLD, GAME, GAME_VTABLE, MODE = 0x948000, 0x1581dc0, 0x8bc564, 0x8bc384, 0x801ac8, 0x156
POPUP = popup.POPUP                              # this game's open message window
WATCH_KIND = play.WATCH_KIND
HOOK_SPANS = ((KIND_SITE, 5),)


def _word(value):
    return re.escape(value.to_bytes(4, 'little'))


def holds():
    """(name, pattern, page): each hold's own test of its words, as it stands in the page that runs it."""
    def message(raw):
        return hotfix.jump_target(raw, ack.ARM) & ~(hotfix.PAGE - 1)

    def guest(raw):
        return hotfix.jump_target(raw, popup.CLOSER_CALL) & ~(hotfix.PAGE - 1)

    return (
        # can-step stub: cmp esi,[W] ; jne ; mov eax,[ARMED] ; cmp [OWN],eax ; jb ; cmp [ACKED],eax ; jae
        ('message hold', rb'\x3b\x35' + _word(W) + rb'.{2,6}?\xa1' + _word(ARMED) + rb'\x39\x05' + _word(OWN) + rb'\x72.\x39\x05'
         + _word(ACKED), ack.ARM, message),
        # Host update: cmp dword [Q],1 ; jne ; cmp esi,[Q+4] ; jne
        ('Guest window hold', rb'\x83\x3d' + _word(GUEST_OPEN) + rb'\x01(?:\x75.|\x0f\x85.{4})\x3b\x35' + _word(GUEST_WORLD),
         popup.CLOSER_CALL, guest),
        # Guest update: cmp edx,[Q+12] ; jne send
        ('Guest window report', rb'\x3b\x15' + _word(REPORTED), popup.CLOSER_CALL, guest),
    )


def verify(raw):
    for name, pattern, site, page in holds():
        if raw[offset(raw, site, 1)] not in (0xe8, 0xe9):
            raise ValueError(f'The {name} layer is required')
        at = offset(raw, page(raw), hotfix.PAGE)
        if not re.search(pattern, raw[at:at + hotfix.PAGE], re.DOTALL):
            raise ValueError(f'The words of the {name} are not where this layer reads them')
    if raw[offset(raw, KIND_SITE, 1)] != 0xe8 or hotfix.jump_target(raw, KIND_SITE) < 0x1600000:
        raise ValueError(f'Chained banner kind call required at {KIND_SITE:#x}')
    # a second application: the chain's head is already this layer
    head = offset(raw, hotfix.jump_target(raw, KIND_SITE), 1)
    if b'\x83\x3d' + GUEST_OPEN.to_bytes(4, 'little') + b'\x01' in raw[head:head + 0x200]:
        raise ValueError('The window wait notice is already present')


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
 cmp dword ptr [{POPUP:#x}],0
 je closed
 cmp eax,{KIND_STALLED}                   # this game is reading a window of its own
 jne done
 cmp dword ptr [{REPORTED:#x}],1
 jne done
 mov dword ptr [{WATCH_KIND:#x}],0
 xor eax,eax
 ret
closed:
 mov edx,[{J:#x}]
 sub edx,2
 cmp edx,8
 jbe done                                 # a co-op transition is running
 cmp [{W:#x}],ecx
 jne guest
 mov edx,[{ARMED:#x}]
 cmp [{OWN:#x}],edx
 jb done
 cmp [{ACKED:#x}],edx
 jb partner
guest:
 cmp dword ptr [{GUEST_OPEN:#x}],1
 jne done
 cmp [{GUEST_WORLD:#x}],ecx
 jne done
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
        raise ValueError('Bounded window wait notice page exceeded')
    return machine + bytes(hotfix.PAGE - len(machine)), labels


def plan(raw):
    verify(raw)
    machine, labels = build(hotfix.next_page_address(raw), hotfix.jump_target(raw, KIND_SITE))
    return machine, [(KIND_SITE, b'\xe8' + hotfix.rel32(KIND_SITE, labels['kind']))]


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)
