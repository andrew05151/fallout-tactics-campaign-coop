"""Alpha 5 Checkpoint 3 layer: a refused click tells the player who refused it and what to do (owner addition 3, rows 1-5, 9, 13, 14, 16, 20, 23).

Every deliberate refusal of a shared interaction ended silently: the click did nothing, or the window closed unexplained.  The curtain's
top banner already carries one-line notices (Guest status kinds 1-3, the seamless Load's Host kinds 4-8).  This layer adds five kinds to
that mechanism and one routine, ``notice``, that posts one of them, and calls it where an accepted layer refuses the local player's own
click.  Nothing else changes: no decision of any refusal, no counter, no state of the partner's game, no clock.

* **Banner kinds** (``campaign_loading_curtain`` draws the banner at every frame present while no curtain is up, in front of every window,
  and the banner repaint layer erases it): 9 "Guest is busy. Please try again." (shown by the Host), 10 "Host is busy. Please try
  again." (shown by the Guest), 11 "Wait for the other player.", 12 "The Host controls this.", 13 "A soldier in a vehicle cannot be
  dismissed".  The kind call (``0x16320c1``) and the text call (``0x1632291``) are chained through whatever they call today, so a
  Guest status kind 1-3 and the seamless Load's kinds 4-8 are asked first and always win; a notice shows for ``NOTICE_MS`` after it is
  posted.  Co-op sessions only (a Host or a Guest), never in single player.
* **Sites.**  Each site is one instruction of an accepted page, displaced to this layer's page behind a ``jmp``: the instruction runs
  unchanged, the notice is posted when the refusal concerns the local player, and the accepted code continues at the next instruction.
  The lockstep refusals (field barter, Bunker direct barter, encounter merchants run in the clicking tick on BOTH games) post only on the
  game whose player made the click: the initiator's player record (``esi`` at the owner gate) or the initiator's actor (the handle the
  admission recorded) must be the local player's.  The interface refusals (Done, Recruit, dismissal, orders) run on the clicking game only.

  ===  ==========================================  ============================================================
  row  site                                        notice
  ===  ==========================================  ============================================================
  1    field barter admission, session bound        "Wait for the other player." (another soldier's click, not a repeat click of the soldier who opened it)
  2    field barter admission, refuse 1-3           "Wait for the other player." (other World bound, transition; a World mismatch,
                                                    code 3, cannot be attributed to a player of this game and stays silent)
  3    field barter abort gate                      "Wait for the other player." (the partner's abort answer is awaited)
  4    Bunker direct barter, no shared session      "<partner> is busy. Please try again."
  5    encounter merchant presenter refusal 3-4     "<partner> is busy. Please try again." (another conversation, field barter, window open)
  9    dialogue Done held by the tick agreement     "Wait for the other player."
  13   Recruit request refused                      Guest: "The Host controls this."  Host: "Wait for the other player." (transaction pending)
  14   Host Recruit refused by the Guest            "Guest is busy. Please try again."
  16   dismissal of a soldier seated in a vehicle   "A soldier in a vehicle cannot be dismissed"
  20   seamless Load, the Host stopped qualifying   "Wait for the other player."
  23   order dropped during a message hold          "Wait for the other player."
  ===  ==========================================  ============================================================

The passive refusals (rows 6, 7, 10-12, 15, 22: clicks inside an open shared window, screen keys during shared windows, observer Done,
the Host-driven map) get nothing: a notice there would fire on every stray key or click of the player who is watching.

State: the NOTICE sub-block of ``campaign_alpha5_state`` (``0xd2c340..0xd2c35f``): +0 shown kind (0 none), +4 post tick, +8 posts,
+12 last kind, +16 posts refused (no co-op role), +20 expiries.  No assembler is imported by the launcher.
"""
import struct

from tools import campaign_alpha5_state as alpha5
from tools import campaign_hotfix_layer as hotfix
from tools.campaign_session_lifecycle import offset

NOTICE = alpha5.NOTICE
KIND, POST_TICK, POSTS, LAST_KIND, REFUSED, EXPIRIES = (NOTICE + 4 * n for n in range(6))
NOTICE_BYTES = 0x20
NOTICE_MS = 4500
GUEST_BUSY, HOST_BUSY, WAIT, HOST_CONTROLS, VEHICLE = 9, 10, 11, 12, 13
TEXT = {GUEST_BUSY: ' Guest is busy. Please try again. ',
        HOST_BUSY: ' Host is busy. Please try again. ',
        WAIT: ' Wait for the other player. ',
        HOST_CONTROLS: ' The Host controls this. ',
        VEHICLE: ' A soldier in a vehicle cannot be dismissed '}
COOP, J, TICK, WORLD = 0x948000, 0x1581dc0, 0x7fc14c, 0x8bc564
FIELD, D = 0x1551ec0, 0xa45000                       # the field barter record (+36 last refusal code), the shared session record (+12 initiator)
SAFE_ACTOR = 0x16a648e                               # layer 86's ``safe_actor``: EAX = handle -> EAX = actor or 0, everything else kept
# The two chained banner calls (``campaign_loading_curtain``): the kind evaluator and ``draw_banner``'s text.  The seamless Load (layer 160) chained both.
KIND_SITE, KIND_STOCK = 0x16320c1, 0x1632183
TEXT_SITE, TEXT_STOCK = 0x1632291, 0x16ce05a
PLAYER_RECORD = {1: 0x15d, 2: 0x33ce}                # World+0x733 -> the Host's (index 1) and the Guest's (index 38) player record
GUEST_INDEX = 38

# (site, the instruction bytes displaced there, the bytes after them that the accepted page continues with)
SITES = {
    'bound': (0x16a6521, 'c705e41e550183000000', 'ff05ec1e5501619d'),        # field barter admit: mov [F+36],0x83 ; inc [F+44] ; popad ; popfd
    'refuse': (0x16a67bf, 'ff05ec1e5501', '619de9'),                          # field barter refuse: inc [F+44] ; popad ; popfd ; jmp guard
    'abort': (0x16ab11f, 'ff051882d200', '9de9'),                             # abort admit_gate: inc [0xd28218] ; popfd ; jmp REFUSED
    'direct': (0x16ac09b, 'ff050883d200', '619de9'),                          # Bunker direct barter unqualified: inc [0xd28308] ; popad ; popfd ; jmp REFUSED
    'encounter': (0x16ad7a9, 'ff056c83d200', '619de9'),                       # encounter merchants present_refuse: inc [0xd2836c] ; popad ; popfd ; jmp previous
    'order': (0x16aa8b9, 'ff057481d200', '589dc20800'),                       # message hold order drop: inc [0xd28174] ; pop eax ; popfd ; ret 8
    'done': (0x165c712, 'e9c6a2efff', '9c'),                                  # tick agreement hold: jmp DONE_BLOCKED (0x15569dd)
    'request': (0x15f404d, 'ff053433d100', '619dc20400'),                     # Recruit request_no: inc [W+52] ; popad ; popfd ; ret 4
    'recruit_refused': (0x15f6b2f, 'e87bdafeff', 'c70500'),              # host_message R == 6: call cancel_open ; mov [Q],13
    'dismiss': (0x16c9014, 'e994b1f2ff', ''),                                 # dismissal precheck refuse: jmp 0x15f41ad
    'load': (0x16d095d, 'c70530c0d20001000000', 'e9'),     # seamless Load hs_fail1: mov [P+48],1 ; jmp hs_fail
}
HOOK_SPANS = ((KIND_SITE, 5), (TEXT_SITE, 5)) + tuple((site, len(bytes.fromhex(old))) for site, old, _ in SITES.values())


def verify(raw):
    """Prove by content every page this layer extends; refuses an image that already holds it."""
    alpha5.verify_free(raw, NOTICE, NOTICE_BYTES)
    for site, stock in ((KIND_SITE, KIND_STOCK), (TEXT_SITE, TEXT_STOCK)):
        first = hotfix.jump_target(raw, site)                           # the chained routine; it must start with a call of the routine it extends
        if raw[offset(raw, site, 1)] != 0xe8 or first < 0x1600000 or hotfix.jump_target(raw, first) != stock or raw[offset(raw, first, 1)] != 0xe8:
            raise ValueError(f'Exact chained banner call required at {site:#x}')
    for name, (site, old, after) in SITES.items():
        old, after = bytes.fromhex(old), bytes.fromhex(after)
        at = offset(raw, site, len(old) + len(after))
        if raw[at:at + len(old) + len(after)] != old + after:
            raise ValueError(f'Exact accepted refusal site {name} required at {site:#x}')
    for site in (0x15f6b2f,):
        if hotfix.jump_target(raw, site) != 0x15e45af:
            raise ValueError('Exact Recruits cancel call required')
    if hotfix.jump_target(raw, SITES['done'][0]) != 0x15569dd or hotfix.jump_target(raw, SITES['dismiss'][0]) != 0x15f41ad:
        raise ValueError('Exact refusal exits required')


def previous_calls(raw):
    return hotfix.jump_target(raw, KIND_SITE), hotfix.jump_target(raw, TEXT_SITE)


def source(raw):
    kind_previous, text_previous = previous_calls(raw)
    n = NOTICE
    after = {name: site + len(bytes.fromhex(old)) for name, (site, old, _) in SITES.items()}
    exits = {name: hotfix.jump_target(raw, SITES[name][0]) for name in ('done', 'dismiss', 'recruit_refused')}
    strings = ''.join(f's{kind}: .asciz "{text}"\n' for kind, text in TEXT.items())
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global banner_kind,banner_text,notice_busy,notice_wait,notice_host,notice_vehicle
.equ N,{n:#x}
.equ M,{COOP:#x}
.equ J,{J:#x}
.equ TICK,{TICK:#x}
.equ F,{FIELD:#x}
.equ D,{D:#x}

# ---------------------------------------------------------------- the notice (every register and flag kept)
notice_busy:
 pushfd
 pushad
 mov ebx,{HOST_BUSY}
 cmp dword ptr [J+4],2
 je post
 mov ebx,{GUEST_BUSY}
 jmp post
notice_wait:
 pushfd
 pushad
 mov ebx,{WAIT}
 jmp post
notice_host:
 pushfd
 pushad
 mov ebx,{HOST_CONTROLS}
 jmp post
notice_vehicle:
 pushfd
 pushad
 mov ebx,{VEHICLE}
post:
 cld
 cmp dword ptr [M],1
 jne post_refused
 mov eax,[J+4]
 dec eax
 cmp eax,1
 ja post_refused
 call dword ptr [TICK]
 mov [N+4],eax
 mov [N],ebx
 mov [N+12],ebx
 inc dword ptr [N+8]
 jmp post_out
post_refused:
 inc dword ptr [N+16]
post_out:
 popad
 popfd
 ret

# ---------------------------------------------------------------- the banner chain
# The curtain frame's kind call: what was there answers first (Guest status 1-3, the seamless Load's 4-8).
banner_kind:
 call {kind_previous:#x}
 test eax,eax
 jnz bk_ret
 mov eax,[N]
 test eax,eax
 jz bk_ret
 cmp dword ptr [M],1
 jne bk_clear
 call dword ptr [TICK]
 sub eax,[N+4]
 cmp eax,{NOTICE_MS}
 jae bk_clear
 mov eax,[N]
 ret
bk_clear:
 mov dword ptr [N],0
 inc dword ptr [N+20]
 xor eax,eax
bk_ret:
 ret
# draw_banner's text call (EBP = its frame, [ebp+16] = the kind): EAX = the string
banner_text:
 call {text_previous:#x}
 mov ecx,[ebp+16]
 cmp ecx,{GUEST_BUSY}
 jne bt_10
 mov eax,offset s{GUEST_BUSY}
 ret
bt_10:
 cmp ecx,{HOST_BUSY}
 jne bt_11
 mov eax,offset s{HOST_BUSY}
 ret
bt_11:
 cmp ecx,{WAIT}
 jne bt_12
 mov eax,offset s{WAIT}
 ret
bt_12:
 cmp ecx,{HOST_CONTROLS}
 jne bt_13
 mov eax,offset s{HOST_CONTROLS}
 ret
bt_13:
 cmp ecx,{VEHICLE}
 jne bt_ret
 mov eax,offset s{VEHICLE}
bt_ret:
 ret

# ---------------------------------------------------------------- who clicked
# EAX = 1 when ESI (the initiator's player record) is the local player's; EDI = the World.  Clobbers EAX, ECX.
rec_local:
 xor eax,eax
 test esi,esi
 jz rl_out
 test edi,edi
 jz rl_out
 cmp edi,[{WORLD:#x}]
 jne rl_out
 mov ecx,[J+4]
 cmp ecx,1
 jne rl_guest
 mov ecx,[edi+0x733]
 add ecx,{PLAYER_RECORD[1]:#x}
 jmp rl_compare
rl_guest:
 cmp ecx,2
 jne rl_out
 mov ecx,[edi+0x733]
 add ecx,{PLAYER_RECORD[2]:#x}
rl_compare:
 cmp esi,ecx
 jne rl_out
 mov eax,1
rl_out:
 ret
# EAX = an actor handle -> EAX = 1 when that actor belongs to the local player (owner index 1 Host, 38 Guest).  Clobbers EAX, ECX.
handle_local:
 call {SAFE_ACTOR:#x}
 test eax,eax
 jz hl_no
 mov eax,[eax+0x163]
 mov ecx,[J+4]
 cmp ecx,1
 jne hl_guest
 cmp eax,1
 jne hl_no
 jmp hl_yes
hl_guest:
 cmp ecx,2
 jne hl_no
 cmp eax,{GUEST_INDEX}
 jne hl_no
hl_yes:
 mov eax,1
 ret
hl_no:
 xor eax,eax
 ret

# ---------------------------------------------------------------- the sites (each runs the displaced instruction, then continues where the accepted page does)
# row 1: the admission found this World's session bound (EDI = World, ESI = initiator record; admission's [esp+0x38] = initiator handle)
site_bound:
 mov dword ptr [F+36],0x83
 pushfd
 pushad
 cld
 call rec_local
 test eax,eax
 jz sb_out
 mov eax,[esp+0x5c]
 cmp eax,[D+12]
 je sb_out
 call notice_wait
sb_out:
 popad
 popfd
 jmp {after['bound']:#x}
# row 2: refusal codes 1-3 of the admission (F+36).  Code 3 is EDI != [WORLD]: its initiator record belongs to a World that is not the
# live one, so rec_local does not attribute it and the notice stays silent (Sol High cp3a finding 4); the refusal itself is unchanged.
site_refuse:
 inc dword ptr [F+44]
 pushfd
 pushad
 cld
 mov eax,[F+36]
 dec eax
 cmp eax,2
 ja sr_out
 call rec_local
 test eax,eax
 jz sr_out
 call notice_wait
sr_out:
 popad
 popfd
 jmp {after['refuse']:#x}
# row 3: the owner gate while this game waits for the partner's abort answer (inside the gate's pushfd)
site_abort:
 inc dword ptr [{struct.unpack_from('<I', bytes.fromhex(SITES['abort'][1]), 2)[0]:#x}]
 pushfd
 pushad
 cld
 call rec_local
 test eax,eax
 jz sa_out
 call notice_wait
sa_out:
 popad
 popfd
 jmp {after['abort']:#x}
# row 4: the live Bunker gate found no shared session for a direct click (the admission recorded the handle at F+56)
site_direct:
 inc dword ptr [{struct.unpack_from('<I', bytes.fromhex(SITES['direct'][1]), 2)[0]:#x}]
 pushfd
 pushad
 cld
 mov eax,[F+56]
 call handle_local
 test eax,eax
 jz sd_out
 call notice_busy
sd_out:
 popad
 popfd
 jmp {after['direct']:#x}
# row 5: the encounter merchant presenter refused (its last code 3 = another conversation, field barter or transition, 4 = a window is open;
# the presenter's [esp+0x30] = initiator handle)
site_encounter:
 inc dword ptr [{struct.unpack_from('<I', bytes.fromhex(SITES['encounter'][1]), 2)[0]:#x}]
 pushfd
 pushad
 cld
 mov eax,[{struct.unpack_from('<I', bytes.fromhex(SITES['encounter'][1]), 2)[0] - 8:#x}]
 sub eax,3
 cmp eax,1
 ja se_out
 mov eax,[esp+0x54]
 call handle_local
 test eax,eax
 jz se_out
 call notice_busy
se_out:
 popad
 popfd
 jmp {after['encounter']:#x}
# row 23: an order dropped during a message hold
site_order:
 inc dword ptr [{struct.unpack_from('<I', bytes.fromhex(SITES['order'][1]), 2)[0]:#x}]
 call notice_wait
 jmp {after['order']:#x}
# row 9: the initiator's Done held by the dialogue tick agreement
site_done:
 call notice_wait
 jmp {exits['done']:#x}
# row 13: the Recruit request refused
site_request:
 inc dword ptr [{struct.unpack_from('<I', bytes.fromhex(SITES['request'][1]), 2)[0]:#x}]
 cmp dword ptr [J+4],2
 je sq_guest
 call notice_wait
 jmp {after['request']:#x}
sq_guest:
 call notice_host
 jmp {after['request']:#x}
# row 14: the Guest refused the Host's Recruit (the Host cancels the prepared OPEN)
site_recruit_refused:
 call {exits['recruit_refused']:#x}
 call notice_busy
 jmp {after['recruit_refused']:#x}
# row 16: dismissal of a seated soldier refused
site_dismiss:
 call notice_vehicle
 jmp {exits['dismiss']:#x}
# row 20: the Host stopped qualifying between the chooser and the announcement
site_load:
 mov dword ptr [{struct.unpack_from('<I', bytes.fromhex(SITES['load'][1]), 2)[0]:#x}],1
 call notice_wait
 jmp {after['load']:#x}

{strings}'''


def build(raw, address):
    from tools.campaign_freeport_debrief_patch import assemble
    machine, labels = assemble(source(raw), address, 'banner_kind')
    if len(machine) > hotfix.PAGE:
        raise ValueError('Bounded refusal notice page exceeded')
    return machine + bytes(hotfix.PAGE - len(machine)), labels


def plan(raw):
    verify(raw)
    machine, labels = build(raw, hotfix.next_page_address(raw))
    patches = [(KIND_SITE, b'\xe8' + hotfix.rel32(KIND_SITE, labels['banner_kind'])),
               (TEXT_SITE, b'\xe8' + hotfix.rel32(TEXT_SITE, labels['banner_text']))]
    for name, (site, old, _) in SITES.items():
        size = len(bytes.fromhex(old))
        patches.append((site, b'\xe9' + hotfix.rel32(site, labels['site_' + name]) + b'\x90' * (size - 5)))
    return machine, patches


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)
