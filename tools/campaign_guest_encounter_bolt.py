"""Alpha 5 Checkpoint 3 layer BO: the Guest sees the encounter lightning bolt while the Host's bolt is showing (owner addition 4).

On the world map the Host's stock pre-encounter sequence (``WWorldWindow`` ``0x6bcaa0``, run by every travel check) counts the window's
display counter ``[+0x11a]`` up; the window's draw (``0x6bc20b``) shows the party marker as the encounter lightning bolt (the sprites
at ``+0x143`` / ``+0x147``, alternating by the counter's parity) for as long as that counter is positive; then the Host either enters
the encounter directly (about a second after the counter reaches 8) or opens a YES / NO prompt (counter held at 8 and above) and the
counter is cleared again (``0x6bcdea``).  The Guest never runs that sequence, so it never saw the bolt: it saw the party marker and,
from Hotfix 3, the banner " Encounter pending - waiting for Host " only while a prompt was open (and nothing at all before a direct
entry: native 2026-12-12, the Guest went from the map straight to its loading screen).

Existing channel and why it is extended by one value.  The map-update payload already carries a Host modal word
(``campaign_map_prompt``: payload+56 / ``W+152``, streamed about five times a second; bit 0 = "encounter prompt open", bit 1 = "Host
menu open", values 0..2, validated 0..3 by both ends).  Bit 0 alone arrives after the flash, and never for a direct entry, so it is
too late to show the bolt.  The value 3 (both bits, never produced by the Host and accepted by the validators) is now used by the Host
for "the world window's counter is positive and neither the prompt nor the menu is open": the flash (and the hold before a direct
entry).  No message, packet type, payload size, payload version, DirectPlay call or validator changes.

* **Host** (``host_word``, reached by re-pointing the ``call`` layer 12 made at ``SEND_SITE``; layer 12's routine runs first, exactly
  as before): after it, when the reported word is still 0 and the world window's counter is positive, the word becomes 3.  Nothing else
  on the Host changes: its counter, flash, prompt, entry and timing are the stock ones.
* **Guest** (``bolt``, re-pointing the ``jmp`` at ``0x16321e8``, the Guest's world-map branch of the curtain's banner evaluator, run
  once per frame while the Guest follows the Host's map and no curtain is up; a chain through the verified entry, every register and
  flag kept): while the received word is fresh (no older than the banner's own bound ``EXPIRY_MS``) and has bit 0 (1 = prompt open,
  3 = flash), the routine drives the world window's display counter, after checking that the pointer is readable and carries the
  ``WWorldWindow`` vtable: ``1 + elapsed / 190 ms`` up to ``BOLT_VALUE`` (8) for the flash, 8 for the prompt (the Host's own holding
  value), so the sprite alternates at about the Host's pace and ends held, as the Host's does.  When the word goes (0: declined,
  cleared; 2: menu), goes stale, or no update has been applied yet, it writes 0 again, but only if it set the counter itself and the
  window is still the same object.  It never calls ``0x6bcaa0``, never opens a prompt, never starts an encounter and never touches
  ``+0x101``.  A window change (departure, Load, a new map) simply drops the mark: the counter of a new window is 0.  The banner
  evaluator the routine chains to shows the existing " Encounter pending - waiting for Host " for 1 and 3.

Neon remediation B, L1: ``campaign_refusal_reasons`` ORs ``reason << 2`` into the same word for four seconds after a refusal.  The Guest
routine now reads only the modal bits (``word & 3``) for the bolt: the flash (3) keeps animating when a reason is also set (7), and a prompt
bit with a reason (5) is the Host's refusal message box, which is not an encounter, so no bolt starts (one already held is taken back).
Words 4 and 6 never carried a bolt bit.  The reason bits themselves are only ever read by the refusal layer.

State (``BOLT`` sub-block ``0xd2c380..0xd2c39f``): +0 shown (1 while this layer holds the counter), +4 the window it set, +8 times shown,
+12 times cleared, +16 skipped (window pointer unreadable or not a world window), +20 the tick the bolt started (Guest), +24 Guest
frames seen on the map, +28 Host words marked 3.  No assembler is imported by the launcher.
"""
import struct

from tools import campaign_alpha5_state as alpha5
from tools import campaign_hotfix_layer as hotfix
from tools import campaign_map_prompt as prompt
from tools.campaign_session_lifecycle import offset

BOLT = alpha5.BOLT
BOLT_BYTES = 0x20
SITE = 0x16321e8                                      # the Guest's world-map branch of the banner evaluator: ``jmp <chain>``
SEND_SITE = prompt.SEND_SITE                          # layer 12's Host stamp: ``call host_modal_word`` + 5 nops (4 bytes of it are re-pointed)
MODAL_ENTRY = bytes.fromhex('53 31 db 8b 0d 14 20 5b 01'.replace(' ', ''))   # host_modal_word: push ebx ; xor ebx,ebx ; mov ecx,[W+20]
FLASH_WORD = 3                                        # the modal word value for "the Host's bolt is showing, no prompt or menu open"
BOLT_VALUE = 8                                        # the Host's counter while its prompt is open (``0x6bcbb2``: the prompt starts above 7)
STEP_MS = 190                                         # the Host's counter step (native 2026-12-12: 8 steps in about 1.5 s)
COUNTER = 0x11a                                       # WWorldWindow display counter
WORLD_WINDOW_VTABLE = 0x82db04                        # WWorldWindow's vtable (campaign_map_prompt's WORLD_WINDOW)
WINDOW_BYTES = 0x180
COOP, J, TICK = 0x948000, 0x1581dc0, 0x7fc14c
W = prompt.W                                          # the map-update data page: +20 the world window, +52 the last applied sequence, +152 the modal word
EXPIRY_MS = prompt.EXPIRY_MS
FLAG_WORD, FLAG_TICK = prompt.FLAG_WORD, prompt.FLAG_TICK
HOOK_SPANS = ((SITE, 5), (SEND_SITE + 1, 4))


def verify(raw):
    """Prove by content the accepted Guest banner chain and the Hotfix 3 Host stamp it extends; refuse an image that already holds this layer."""
    alpha5.verify_free(raw, BOLT, BOLT_BYTES)
    at = offset(raw, SITE, 5)
    if raw[at] != 0xe9:
        raise ValueError('Exact Guest world-map banner branch required')
    chain = hotfix.jump_target(raw, SITE)
    if not 0x1600000 <= chain < 0x1800000:
        raise ValueError('Exact Guest world-map banner chain required')
    for address, expected in ((prompt.STAMP_VERSION, b'\x03'), (prompt.VALIDATE_VERSION, b'\x03'), (prompt.VALIDATE_SITE + 3, b'\x03'), (prompt.VALIDATE_SITE + 5, b'\x87')):
        at = offset(raw, address, 1)                                                   # layer 12 applied; the validators accept 0..3
        if raw[at:at + 1] != expected:
            raise ValueError('Exact map-update modal word required')
    at = offset(raw, prompt.APPLY_SITE, 5)
    if raw[at] != 0xe8:
        raise ValueError('Exact map-update flag store required')
    at = offset(raw, SEND_SITE, 10)
    if raw[at] != 0xe8 or raw[at + 5:at + 10] != b'\x90' * 5:
        raise ValueError('Exact Hotfix 3 Host stamp required')
    entry = hotfix.jump_target(raw, SEND_SITE)
    at = offset(raw, entry, len(MODAL_ENTRY))
    if raw[at:at + len(MODAL_ENTRY)] != MODAL_ENTRY:
        raise ValueError('Exact Hotfix 3 Host modal routine required')
    for address, expected in ((0x6bc20b, '8b871a010000'), (0x6bcdea, '89 9e 1a 01 00 00'.replace(' ', ''))):    # the draw's counter read, the Host's clear
        expected = bytes.fromhex(expected)
        at = offset(raw, address, len(expected))
        if raw[at:at + len(expected)] != expected:
            raise ValueError(f'Exact WWorldWindow counter code required at {address:#x}')


def previous_branch(raw):
    return hotfix.jump_target(raw, SITE)


def modal_routine(raw):
    return hotfix.jump_target(raw, SEND_SITE)


def source(raw):
    previous = previous_branch(raw)
    modal = modal_routine(raw)
    readable = prompt.readable()
    b = BOLT
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global bolt,host_word
.equ B,{b:#x}
.equ M,{COOP:#x}
.equ J,{J:#x}
.equ TICK,{TICK:#x}
.equ W,{W:#x}
.equ WIN,{COUNTER:#x}

# Host: the displaced ``call host_modal_word`` (layer 12's routine runs first and stores the word).  EAX/ECX/EDX are dead after the
# site and EBX is kept by the routine; only ECX is used here.  A word still 0 with a positive world-window counter becomes {FLASH_WORD}.
host_word:
 call {modal:#x}
 cmp dword ptr [J+4],1                                  # the Host's stamp only
 jne hw_out
 cmp dword ptr [W+152],0                                # a prompt (1) or a menu (2) is already reported
 jne hw_out
 mov ecx,[W+20]
 test ecx,ecx
 jz hw_out
 cmp dword ptr [ecx+WIN],0                              # the Host's bolt is showing (stock counter, read only)
 jle hw_out
 mov dword ptr [W+152],{FLASH_WORD}
 inc dword ptr [B+28]
hw_out:
 ret

# The Guest's world-map banner branch, once per frame: EAX/EBX/ECX/EDX/ESI/EDI/EBP and the flags are exactly as the evaluator left them.
bolt:
 pushfd
 pushad
 cld
 cmp dword ptr [M],1
 jne out
 cmp dword ptr [J+4],2
 jne out
 inc dword ptr [B+24]
 mov eax,[W+52]                                     # a map update has been applied
 test eax,eax
 jz drop
 mov ebx,[{FLAG_WORD:#x}]                          # the Host's modal word: 1 prompt open, 3 bolt showing, bits 2-3 a refusal reason
 mov ecx,ebx
 and ebx,3                                          # the modal bits only: a reason (bits 2-3, campaign_refusal_reasons) never drives the bolt
 shr ecx,2
 and ecx,3
 jz modal
 cmp ebx,1                                          # a prompt bit with a refusal reason is the Host's refusal message box, not an encounter
 je drop
modal:
 test bl,1
 jz drop
 call dword ptr [TICK]
 mov edi,eax                                        # now
 sub eax,[{FLAG_TICK:#x}]
 cmp eax,{EXPIRY_MS}
 ja drop
# ---- the bolt is wanted
 mov esi,[W+20]
 call window_ok
 test eax,eax
 jz skipped
 cmp dword ptr [B],1
 je held
 cmp dword ptr [esi+WIN],0
 jg out                                             # already positive and not set by this layer: not ours to change
 mov [B+20],edi                                     # the bolt starts now
 mov [B+4],esi
 mov dword ptr [B],1
 inc dword ptr [B+8]
held:
 cmp esi,[B+4]
 jne forget                                         # the window changed since: the mark is of no use on the new one
 mov eax,{BOLT_VALUE}                               # prompt open: the Host's holding value
 cmp ebx,{FLASH_WORD}
 jne store
 mov eax,edi                                        # flash: 1 + elapsed / STEP up to the holding value
 sub eax,[B+20]
 xor edx,edx
 mov ecx,{STEP_MS}
 div ecx
 inc eax
 cmp eax,{BOLT_VALUE}
 jbe store
 mov eax,{BOLT_VALUE}
store:
 mov [esi+WIN],eax
 jmp out
forget:
 mov dword ptr [B],0
 jmp out
skipped:
 inc dword ptr [B+16]
 jmp out
# ---- the bolt is not wanted: take back only what this layer set, on the same window
drop:
 cmp dword ptr [B],1
 jne out
 mov dword ptr [B],0
 mov esi,[B+4]
 cmp esi,[W+20]
 jne out                                            # the window was replaced: its counter is not ours any more
 call window_ok
 test eax,eax
 jz skipped
 mov dword ptr [esi+WIN],0
 inc dword ptr [B+12]
out:
 popad
 popfd
 jmp {previous:#x}

# ESI = a window pointer: EAX = 1 when it is readable for {WINDOW_BYTES:#x} bytes and its vtable is WWorldWindow's.
window_ok:
 xor eax,eax
 test esi,esi
 jz wo_out
 mov eax,esi
 mov edx,{WINDOW_BYTES}
 call {readable:#x}
 test eax,eax
 jz wo_out
 xor eax,eax
 cmp dword ptr [esi],{WORLD_WINDOW_VTABLE:#x}
 jne wo_out
 mov eax,1
wo_out:
 ret
'''


def build(raw, address):
    from tools.campaign_freeport_debrief_patch import assemble
    machine, labels = assemble(source(raw), address, 'bolt')
    if len(machine) > hotfix.PAGE:
        raise ValueError('Bounded encounter bolt page exceeded')
    return machine + bytes(hotfix.PAGE - len(machine)), labels


def plan(raw):
    verify(raw)
    machine, labels = build(raw, hotfix.next_page_address(raw))
    return machine, [(SITE, b'\xe9' + hotfix.rel32(SITE, labels['bolt'])),
                     (SEND_SITE + 1, hotfix.rel32(SEND_SITE, labels['host_word']))]


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)
