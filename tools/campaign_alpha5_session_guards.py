"""Alpha 5 Neon final review remediation (stream A): the world map's QuickSave / QuickLoad keys in a co-op session (H1) and the
clears of the session reset (L3).

**H1.**  ``WWorldWindow::key`` (``0x6b6650``) never looked at the co-op flag.  Alt+S ran the stock QuickSave ``0x6b5ee0`` (a
``QuickSave.sav`` that no ownership receipt belongs to), and Alt+L the stock QuickLoad ``0x6b6360``: it assigns the pending
single-player load ``0x8bddb4`` and ends the map with ``vt+0x34(0x10)``.  On the Host that is a single-player load out of a live
co-op session (``M`` stays 1, the Host's J falls to 0), and the Guest, whose Host has left, waits on the curtain for a room that
never opens (Neon final review H1, native on the Wine pair; ``ALPHA5_NR_A_REPORT.md``).  The stock key table
(``0x6b68f8`` / ``0x6b6918``) knows five keys: Escape (the map menu), the four arrows, ``L`` and ``S``:

* ``S`` with the Control bit (``8``): the Save chooser, whose writer ``0x4be496`` the co-op map save already owns
  (``campaign_map_manual_save``); ``S`` with the Alt bit (``0x40``) alone: the QuickSave.
* ``L`` with the Control bit: the Load chooser, whose choice ``campaign_seamless_load.map_key_load`` already routes; with the Alt
  bit alone: the QuickLoad.

In a co-op session (``[0x948000] == 1``) a key-down ``S`` or ``L`` with the Alt bit and without the Control bit is now taken
here, before any stock code, on both roles: nothing is saved or loaded, the handler returns as it does for a held window
(``al = 1``, ``ret 0xc``).  The Host sees a top banner for the usual five seconds: kind ``KIND_QUICK_SAVE`` "Quick Save is off in
co-op - use MENU, SAVE GAME" or ``KIND_QUICK_LOAD`` "Quick Load is off in co-op - use MENU, LOAD GAME", shown through the
seamless Load's Host notice (``P+180`` / ``P+184``, which the curtain's banner call already draws for a Host); the Guest, whose
keys the presenter's modal swallows anyway, gets nothing.  A busy window (``[window+0x102]``: a Load, a pending EXIT TO MAIN or a
committed departure holds it) is left to the stock handler, which returns at once.  Single player and the other keys are untouched,
and the programmatic QuickSave of the map autosave (``campaign_map_autosave``, a call of ``0x6b5ee0`` itself) and the seamless
Load are not on this path.  Ctrl+S, Ctrl+L and MENU -> SAVE GAME / LOAD GAME are unchanged.

The banner text call (``0x1632291``) is chained once for the two new strings; the kind comes from the seamless Load's Host notice.

**L3.**  The full session reset (``reset`` ``0x160613d``, run by the player's New / Join / Load callbacks with no GameMain alive, and
by the Guest's dismissal of a failed transition's card) ends in the interaction-reset chain at the call ``0x16063b8``.  The two
automatic transitions (the Guest's automatic Join and the Host's entry confirmation, ``campaign_transition_reset_chain``) do NOT
run this reset: they call the chain's head as it was when their layer was built, so a Load follow, whose Guest rejoins through the
automatic Join, never reaches this hook.  There it clears what belongs to a session that ended: the seamless Load's Host banner
(``P+180`` / ``P+184``), the Guest's follow state (``P+4``), the Guest's departure-notice words (``DEPART+0x50``, ``+0x74``), the
Warrior record of the Game Over screens (``GAMEOVER+0x10`` / ``+0x14``) and the peer-left block's record, pending and window words
(``PEER_LEFT+0x0``, ``+0x4``, ``+0xc``, ``+0x10``, ``+0x14``).  ``campaign_entry_load``'s word ``N`` (``0x1581c00``) is inside the
page ``0x1581000..0x1581fff`` that the reset zeroes itself (``0x160634c``) before the call, so it needs nothing here.

State: ``campaign_alpha5_state.SESSION_GUARDS``: +0 Alt+S refused, +4 Alt+L refused, +8 shown as a banner, +0xc refused without a banner,
+0x10 last key, +0x14 its modifiers, +0x20 resets seen; +0x24..+0x63 are reserved (the words of the withdrawn GO, unused).  No assembler is
imported by the launcher.

**The Seamless Load's GO was withdrawn in rc5** (Sol High round 4 on rc4, ``ALPHA5_NR_SOL_VERDICT4.md``; lead decision).  rc3 and rc4 chained five sites of
``campaign_seamless_load`` (``hs_exit``'s entry and after-checks, ``hf_cancel``, ``rx_host_load``, ``rx_guest``), the World update's head at ``0x4fbf8e``
and ``campaign_departure_notice.ld_j`` to make the Guest follow a Load by itself.  None of those sites is hooked any more: each holds its original bytes,
and the Guest's Load follow is again rc1's and cp3j's: a COMMIT arms it for 20 s, only a real loss of the connection is followed, and a Guest whose Host
never leaves expires (why 100).  The design and its rounds stay in ``ALPHA5_NR_A_REPORT.md`` sections 13 to 15 for a later checkpoint; section 16 records
the withdrawal.
"""
from tools import campaign_alpha5_state as alpha5
from tools import campaign_briefing_present as briefing
from tools import campaign_hotfix_layer as hotfix
from tools.campaign_session_lifecycle import offset

G = alpha5.SESSION_GUARDS
STATE_BYTES = 0x80
P = alpha5.SEAMLESS                                  # campaign_seamless_load: +4 the Guest's follow state, +180 / +184 the Host's notice kind and tick
D = alpha5.DEPART                                    # campaign_departure_notice: +0x50 / +0x74 the Guest's pending and unanswered departure
GO = alpha5.GAMEOVER                                 # campaign_coop_end_screen: +0x10 / +0x14 the Warrior record (full id, World)
PL = alpha5.PEER_LEFT                                # campaign_peer_left_screen: +0 / +4 the last leave, +0xc pending, +0x10 its tick, +0x14 the window
COOP, J, TICK = 0x948000, 0x1581dc0, 0x7fc14c
STORY = 0xa45000                                     # the shared story page: +88 a shared blocking interaction's pause
B, CONTEXT, WORLD = briefing.B, briefing.CONTEXT, briefing.WORLD       # campaign_briefing_present: the token (+0 state, +4 mission, +0x1b0 presented World), the mission context, the World
BR_ARMED, BR_PRESENTING = 1, 3                       # the token's states: SUPPRESSED (armed, waiting for the Guest's READY), PRESENTING
KIND_QUICK_SAVE, KIND_QUICK_LOAD = 50, 51
TEXT = {KIND_QUICK_SAVE: ' Quick Save is off in co-op - use MENU, SAVE GAME ',
        KIND_QUICK_LOAD: ' Quick Load is off in co-op - use MENU, LOAD GAME '}
KEY_S, KEY_L = 0x53, 0x4c
MOD_CONTROL, MOD_ALT, MOD_UP = 0x8, 0x40, 0x2000     # the key handler's modifier word (0x6b6711, 0x6b6814, 0x6b668b)

KEY_SITE = 0x6b6650                                  # WWorldWindow::key: jmp (campaign_map_transition / campaign_guest_map_arrows)
TEXT_SITE = 0x1632291                                # draw_banner's text call
RESET_SITE = 0x16063b8                               # the session reset's call of the interaction-reset chain
RESET_OLD = bytes.fromhex('e832be0a00')              # call 0x16b21ef
RESET_ZEROING = (0x160634c, bytes.fromhex('bf00105801b900040000f3ab'))      # mov edi,0x1581000 ; mov ecx,0x400 ; rep stosd (N, J, H, C)
# The seamless Load's eligibility (campaign_seamless_load.eligible_core, pinned by address; tested against its labels): the tail
# "cmp dword ptr [STORY+88],1 ; je ec_ret" is replaced by a jump into this layer (and four nops); ec_ret is its ret, ELIGIBLE_BACK the
# "mov eax,1" that follows the displaced pair.
ELIGIBLE_SITE, ELIGIBLE_BACK, ELIGIBLE_RET = 0x16d00fc, 0x16d0105, 0x16d010a
ELIGIBLE_OLD = bytes.fromhex('833d5850a4000174' '05' 'b801000000' 'c3')
HOOK_SPANS = ((KEY_SITE, 5), (TEXT_SITE, 5), (RESET_SITE, 5), (ELIGIBLE_SITE, 9))
# The heads this layer is chained in front of, pinned (the cp3j image): entry address and first bytes.
PREVIOUS = {'key': (0x16e3000, '0fb644240483e818'),                # campaign_guest_map_arrows.arrow_gate
            'text': (0x16e8d32, 'e857b4ffff8b4d10'),               # campaign_departure_notice.banner_text
            'reset': (0x16b21ef, 'c7050085d2000000')}              # the interaction-reset chain's head
STOCK = {0x6b6657: bytes.fromhex('64a100000000'),                  # the key handler's frame, behind the displaced entry
         0x6b6814: bytes.fromhex('f6c140' '0f84c4000000'),         # QuickSave test (modifier bit 0x40)
         0x6b68ca: bytes.fromhex('f6c140' '7412'),                 # QuickLoad test
         0x6b6711: bytes.fromhex('f6c108' '0f84fa000000'),         # the Control bit decides the Save chooser
         0x6b6829: bytes.fromhex('f6c108' '0f8498000000'),         # and the Load chooser
         0x6b6669: bytes.fromhex('8a8602010000' '84c0' '7414'),    # the busy flag test
         0x6b6687: bytes.fromhex('8b4c2420' 'f6c520')}             # the key-up modifier test


def verify(raw):
    """Prove by content the stock key handler, the heads this layer extends and the reset's own zeroing; refuse a second application."""
    alpha5.verify_free(raw, G, STATE_BYTES)
    for address, expected in STOCK.items():
        at = offset(raw, address, len(expected))
        if raw[at:at + len(expected)] != expected:
            raise ValueError(f'Exact stock world-map key handler required at {address:#x}')
    at = offset(raw, RESET_SITE, 5)
    if raw[at:at + 5] != RESET_OLD:
        raise ValueError(f'Exact session reset call required at {RESET_SITE:#x}')
    at = offset(raw, RESET_ZEROING[0], len(RESET_ZEROING[1]))
    if raw[at:at + len(RESET_ZEROING[1])] != RESET_ZEROING[1]:
        raise ValueError('Exact session reset zeroing of the reconnect page required')
    at = offset(raw, ELIGIBLE_SITE, len(ELIGIBLE_OLD))
    if raw[at:at + len(ELIGIBLE_OLD)] != ELIGIBLE_OLD:
        raise ValueError(f'Exact seamless Load eligibility tail required at {ELIGIBLE_SITE:#x}')
    for name, site in (('key', KEY_SITE), ('text', TEXT_SITE), ('reset', RESET_SITE)):
        head, first = PREVIOUS[name]
        if hotfix.jump_target(raw, site) != head or raw[offset(raw, head, 8):offset(raw, head, 8) + 8].hex() != first:
            raise ValueError(f'Exact predecessor {name} required at {head:#x}')


def source(raw):
    key, text, reset = (PREVIOUS[name][0] for name in ('key', 'text', 'reset'))
    strings = ''.join(f's{kind}: .asciz "{line}"\n' for kind, line in TEXT.items())
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global key_gate,banner_text,reset_hook,brief_gate
.equ G,{G:#x}
.equ P,{P:#x}
.equ D,{D:#x}
.equ GO,{GO:#x}
.equ PL,{PL:#x}
.equ M,{COOP:#x}
.equ J,{J:#x}
.equ TICK,{TICK:#x}
.equ STORY,{STORY:#x}
.equ B,{B:#x}

# ---------------- WWorldWindow::key (ECX = the window, [esp] = return, [esp+4] = key, [esp+8], [esp+12] = modifiers; ret 0xc) ----------
key_gate:
 pushfd
 cmp dword ptr [M],1
 jne kg_pass
 # a held window (a Load, a pending EXIT TO MAIN, a committed departure) is the stock handler's: it returns at once
 cmp byte ptr [ecx+0x102],0
 jne kg_pass
 push eax
 push edx
 movzx eax,byte ptr [esp+16]
 mov edx,[esp+24]
 test edx,{MOD_UP:#x}
 jnz kg_pop_pass
 test dl,{MOD_CONTROL}
 jnz kg_pop_pass
 test dl,{MOD_ALT:#x}
 jz kg_pop_pass
 cmp eax,{KEY_S:#x}
 je kg_save
 cmp eax,{KEY_L:#x}
 jne kg_pop_pass
 inc dword ptr [G+4]
 mov ecx,{KIND_QUICK_LOAD}
 jmp kg_refuse
kg_save:
 inc dword ptr [G]
 mov ecx,{KIND_QUICK_SAVE}
kg_refuse:
 mov [G+0x10],eax
 mov [G+0x14],edx
 cmp dword ptr [J+4],1
 jne kg_silent
 mov [P+180],ecx
 call dword ptr [TICK]
 mov [P+184],eax
 inc dword ptr [G+8]
 jmp kg_done
kg_silent:
 inc dword ptr [G+0xc]
kg_done:
 pop edx
 pop eax
 popfd
 mov al,1
 ret 0xc
kg_pop_pass:
 pop edx
 pop eax
kg_pass:
 popfd
 jmp {key:#x}

# ---------------- draw_banner's text call: EAX = the string (EBP = its frame, [ebp+16] = the kind) ----------------
banner_text:
 call {text:#x}
 cmp dword ptr [ebp+16],{KIND_QUICK_SAVE}
 jne bt_load
 mov eax,offset s{KIND_QUICK_SAVE}
 ret
bt_load:
 cmp dword ptr [ebp+16],{KIND_QUICK_LOAD}
 jne bt_ret
 mov eax,offset s{KIND_QUICK_LOAD}
bt_ret:
 ret

# ---------------- the session reset's call of the interaction-reset chain (a full reset: no GameMain is alive) ----------------
# In front of the chain: every register and flag kept, then the chain's head (the old call's target) takes the return.
reset_hook:
 pushfd
 pushad
 inc dword ptr [G+0x20]
 xor eax,eax
 mov [P+180],eax
 mov [P+184],eax
 mov [P+4],eax
 mov [D+0x50],eax
 mov [D+0x74],eax
 mov [GO+0x10],eax
 mov [GO+0x14],eax
 mov [PL],eax
 mov [PL+4],eax
 mov [PL+0xc],eax
 mov [PL+0x10],eax
 mov [PL+0x14],eax
 popad
 popfd
 jmp {reset:#x}

# ---------------- the seamless Load's eligibility: a shared briefing (Sol High round 4 on rc4, finding 1, the part that does not depend on any GO) ----------------
# Entered by a jump from the tail of campaign_seamless_load.eligible_core in place of its "cmp dword ptr [STORY+88],1 ; je ec_ret" (EAX = 0, only
# EAX and the flags may change, as before); returns to its "mov eax,1" or to its ret with EAX = 0.  The shared pause (STORY+88) refuses as it always did.
# A shared briefing refuses too (campaign_briefing_present: it holds both Worlds and has the Host's pane up; the stock Load's exit would cut it).  The Host
# (eligible_core is the Host's) has a briefing PRESENTING (token state 3) in the World it is in (+0x1b0 is the presented World, the driver ends a token whose
# World is gone), or is ABOUT TO present one: the token is ARMED (state 1, set when the parked mission World was built), this is the admitted mission World
# (J = 1, the only J at which the driver opens a Freeport or Rock Falls briefing) with the token's mission (+4 = the mission context 0xd02000, the driver's
# own test before it binds the token), so the Guest's READY, which the driver takes at the next World tick, opens it, and nothing in the Load's flow
# orders the two.  An armed token on the world map (J = 2) or of another mission cannot open, and refuses nothing.  Counters: +0x24 refusals while
# presenting, +0x28 refusals while armed.
brief_gate:
 cmp dword ptr [STORY+88],1
 je bg_refuse
 mov eax,[B]
 cmp eax,{BR_PRESENTING}
 je bg_presenting
 cmp eax,{BR_ARMED}
 jne bg_pass
 cmp dword ptr [J],1
 jne bg_pass
 mov eax,[{CONTEXT:#x}]
 cmp eax,[B+4]
 jne bg_pass
 inc dword ptr [G+0x28]
 jmp bg_refuse
bg_presenting:
 mov eax,[{WORLD:#x}]
 cmp eax,[B+0x1b0]
 jne bg_pass
 inc dword ptr [G+0x24]
bg_refuse:
 xor eax,eax
 jmp {ELIGIBLE_RET:#x}
bg_pass:
 jmp {ELIGIBLE_BACK:#x}
{strings}'''


def build(raw, address):
    from tools.campaign_freeport_debrief_patch import assemble
    machine, labels = assemble(source(raw), address, 'key_gate')
    if len(machine) > hotfix.PAGE:
        raise ValueError('Bounded session guards page exceeded')
    return machine + bytes(hotfix.PAGE - len(machine)), labels


def plan(raw):
    verify(raw)
    machine, labels = build(raw, hotfix.next_page_address(raw))
    patches = [(KEY_SITE, b'\xe9' + hotfix.rel32(KEY_SITE, labels['key_gate'])),
               (TEXT_SITE, b'\xe8' + hotfix.rel32(TEXT_SITE, labels['banner_text'])),
               (RESET_SITE, b'\xe8' + hotfix.rel32(RESET_SITE, labels['reset_hook'])),
               (ELIGIBLE_SITE, b'\xe9' + hotfix.rel32(ELIGIBLE_SITE, labels['brief_gate']) + b'\x90' * 4)]
    return machine, patches


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)
