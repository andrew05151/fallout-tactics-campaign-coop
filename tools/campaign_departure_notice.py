"""Alpha 5 Checkpoint 3 (PO-03 / PO-07): the co-op Host announces a world-map departure, and an armed Guest follows even when "player left" is lost.

**Problem.**  A co-op Host's world-map departure ends its map modal.  Its post-modal path closes the DirectPlay session, which sends
the Guest "player left" and resets the connections about 2.5 s later.  The Guest follows only when it reads "player left"
(``campaign_entry_reconnect`` ``loss_body``, J 2 -> 3).  If that message is lost, the Guest waits for DirectPlay's own timeout, 75-82 s
(PO-07).  It can be lost to a Guest stalled across the close (Windows reproduction: an 8 s suspension took 82 s) or to a network drop.
Nothing told the Guest about the departure in advance, and the Host never waited for it (PO-03).  Holding the Close itself does not
help, because DirectPlay sends "player left" at the Close (``ALPHA5_ENGINEERING_REPORT.md``, "the departure hold is disproved").

**One close point.**  Every world-map departure route converges on ``0x6b6634`` (``mov edx,[edi] ; call [edx+0x34]``,
``window->vt+0x34(4)``) inside the destination selection ``0x6b6580``:
* marker, Bunker and story clicks; arrival at a travelled-to location; special and random encounters (YES); the cold-loaded map;
* it is reached only after the co-op admission chain accepted the destination and the stock body wrote the campaign destination.
This was proved statically (``~/claude/a5-work/dep-consult/REPORT.md``, Q1).

**Host.**  In place of that call, a co-op Host latched in a campaign does the following, when no seamless Load runs, no EXIT TO MAIN is
pending, no hold exists and the window is the presenter's live modal whose own close predicate agrees:
* sends DEPART on the seamless Load's message family (``SLD1``, op 7, a departure serial ``0x4450nnnn``, reason = the mode);
* holds the map exactly as a seamless Load or a pending EXIT TO MAIN does (owner 3, busy flag ``+0x102``).  The existing
  destination and view gates then refuse a second selection and pause travel, arrivals and encounters.  QuickSave, the keys and
  EXIT TO MAIN are refused by the busy flag;
* returns like a refused close (the callback's value 0; callers ignore it).
Its pump step then waits for the Guest's ACK of that serial, or ``WAIT_MS`` at the most.  The close then needs a positive check that
the map is on top: the recorded window still live in the same World and generation, its window manager readable with the stock
vtable, and the manager's top modal (``+0x173``) the map itself.
* While the map's own menu, a chooser or a dialog is the top modal, the close waits for the player to return to the map.  Native ov2
  showed why: with the LOAD GAME chooser open when the ACK arrived, a close made from inside it left the Host in the destination
  without its squad, with the session still open.
* A map that is gone, or whose manager cannot be verified, is never closed (CANCEL below).
With the map on top it sends COMMIT of the serial (op 8), keeps the hold, and waits for the Guest's COMMIT ACK (op 9), or
``COMMIT_WAIT_MS`` at the most.  A COMMIT sent in the same call as the close never arrived: the post-modal session close came
first (native g1).  A COMMIT is never withdrawn (Sol review of cp3g, finding 1: a CANCEL that arrived late let a committed Guest
leave a Host that stayed).  If the map's menu or a dialog is on top by then, the close waits for the map to be on top again, and the
COMMIT is renewed every ``COMMIT_WAIT_MS`` meanwhile.  Nothing the Host does can bring that about once the COMMIT is out (Sol
review of cp3h, finding 1).  The hold already refuses the held window's keys (the menu key among them), its closes and its
destinations (busy flag +0x102, ``dest_gate``).  Its MENU button is the one input left: the world-map menu method (``0x6b5cd0``,
front of ``campaign_map_transition``'s Guest input gate) is refused the same way, before the menu is built, while this Host is
committed and the recorded map is verified on top.  (cp3i first refused at the base DoModal ``0x6c6190``: g18 showed the menu,
built by its constructor as a child of the map, painted without being modal.)  So no Host input defers a committed close: it
comes within ``COMMIT_WAIT_MS`` as long as the Host's pump runs, the map stays on top and the final rechecks below pass; a
stalled Host closes when it resumes (Sol review of cp3j, finding 3: a bound, not a guarantee).  Then it releases the hold and rechecks the recorded World, window, generation, vtable, campaign manager, mode, destination string and
arriving flag, and the window's own close predicate.  Only when all of them pass does it call the very ``vt+0x34(4)``.  If any
fails it sends CANCEL while still in the session and counts it.  This is never expected: nothing else can close a held map.  A world-map LOAD chosen meanwhile is refused with the
existing "the world map is busy" banner.  This is the only owner of the exit.

**Guest.**  On DEPART from its Host (sender Client, nonce and sequence checked as for every SLD1 message), the Guest:
* records the serial, its own receipt time and its session (its Client and the session word ``J+16``);
* answers ACK as soon as it is on the shared map (J 2, the presenter's modal on its Client) in that same session.  It rechecks this
  every frame for up to ``WAIT_MS``, so a Guest still opening its map is waited for;
* records the World and the map generation it answered on.  It is now *pending*.
A pending Guest has no clock.  It waits for one of:
* COMMIT of that serial in the same session, World and generation: it answers COMMIT ACK and is now *committed*.  A COMMIT of a received but unanswered
  serial is taken only on the shared map of the same session, which it then records;
* CANCEL of that serial, the session loss (J leaves 2), or a change of session, World or generation: each disarms it.  A disarmed
  serial is never re-armed: an answered serial keeps its binding, and a cancelled serial is forgotten (Sol review of cp3g,
  finding 4).
Without COMMIT the stock path is the Guest's only follow: DirectPlay's "player left", or its own timeout (Sol review of cp3f,
finding 1: the Host's menu or a stalled Host pump must never let the Guest leave a map the Host is still on).
If a committed Guest is still on that map ``FOLLOW_MS`` after the latest COMMIT, the pump does the following.  The Host closes as
soon as the COMMIT ACK reaches it, and its "player left" normally follows the close within seconds.  A Host behind a menu renews
the COMMIT every ``COMMIT_WAIT_MS``, and each renewal *received* restarts the clock (also from the settle below), so only a Host
from which nothing has arrived for ``FOLLOW_MS`` is followed: one that has closed, one stalled after its COMMIT, which will close
when it resumes (its COMMIT is final), or one whose renewals no longer arrive over a dead link (native g15: a Guest stopped about
16 s loses DirectPlay delivery from the Host), which then follows a Host still behind a window that came up some other way
(Sol review of cp3j, finding 3).
* lets the Client's own tick poll the session for one more ``SETTLE_MS``;
* checks every gate of the seamless loss gate and of ``loss_body``, plus an attached, open provider and the map window at the top
  of the window manager's modal stack (never nested in a message handler or the provider poll).  A Guest whose own menu, chooser,
  character screen or dialog is on top of the map (group 7) keeps the due follow and re-checks every frame, for ``RETRY_MS`` after
  the due tick: it follows as soon as it is back on the map (Neon final review: it used to disarm and wait 75-82 s).  A load
  handshake (``P+4`` armed or answered) blocks the follow; a ``P+4`` of 2 with J = 2 is the leftover of an abandoned follow and is
  cleared before it (``campaign_seamless_load.gs_follow_life``);
* calls the Client's stock connection-lost handler (vtable slot 3, ``0x632080``) itself, exactly as DirectPlay's SESSIONLOST
  dispatch does: ``mov ecx,Client ; call [vt+0xc]``.  ``loss_body`` and ``loss_dialog`` adopt it as a real loss: J 3, the dialog
  skipped, the follow.
If any gate fails it does nothing (the stock timeout remains).

**Not changed.**
* No DirectPlay call, wait or transport is changed.
* The admission chain, its records and the stock destination writes run as before.
* A departure is cancelled after them only as above: the map gone or unverifiable, a changed record, or the window's own predicate
  refusing.  A cancel with the map still in place leaves it as the stock refused close does.  A Bunker map's ``bunker_check`` CC
  then refuses later clicks of that Bunker from this map: native g13, a forced record change, refused at +4, +20 and +60 s.  The
  hold is released first.
* Single player, standard multiplayer, Mission 1 auto-pairing and a Guest's own clicks take the stock call unchanged.

**Banner kinds** (chained through the curtain's kind and text calls ``0x16320c1`` / ``0x1632291``).  On the Host every earlier kind wins:
* 40, waiting for the answer;
* 42, "the other player is ready - close the menu" (answered, and only the Host's own menu or dialog holds the close);
* 44, "no answer yet - close the menu" (the bound passed without an answer).
On the Guest, ahead of the earlier kinds (the held map sends no snapshots, so the Hotfix 4 "No word from the Host - please wait, up
to 2 minutes" would otherwise show):
* 43, "the Host is about to travel" (pending or committed: the Host is still on its map);
* 41, "following the Host" (only once the Guest's own follow is due).
The banner strip repaints only as wide as the new text (hs4 ov6, hs5 ov7).  So every change between two shown kinds invalidates the
GUI root, as ``campaign_banner_repaint`` does when a banner goes (Neon final review, M5: it used to do so only when either kind was a
departure kind, which left a longer refusal or curtain text's tail on screen).

**State** ``alpha5.DEPART_GATE``: +0 MENU opens refused while committed, +4 the last refused window, +8 scratch, +0xc frames a Guest waited behind its own window.

**State** ``alpha5.DEPART`` (words):

| Offset | Meaning |
|---|---|
| +0x00 | Host pending (1 waiting, 2 committed) |
| +0x04 | answered |
| +0x08 | serial |
| +0x0c | send tick |
| +0x10 .. +0x28 | recorded window, vtable, World, generation, manager, mode, destination string |
| +0x2c | deferred |
| +0x30 | closed on the answer |
| +0x34 | closed on the bound |
| +0x38 | close refused |
| +0x3c | last wait (ms) |
| +0x40 | serial counter |
| +0x44 | answers |
| +0x48 | map gone |
| +0x4c | closes made |
| +0x50 | Guest: 0 idle, 1 pending, 3 committed, 2 due |
| +0x54 | Guest serial |
| +0x58 | receipt tick |
| +0x5c | due tick |
| +0x60 | DEPARTs received |
| +0x64 | ACKs sent |
| +0x68 | follows triggered |
| +0x6c | follows skipped |
| +0x70 | last skip reason |
| +0x74 | unanswered |
| +0x78 | re-entry guard |
| +0x7c | disarmed by the real loss |
| +0x80 .. +0xa7 | send buffer |
| +0xa8 | packets sent |
| +0xac | late answers |
| +0xb0 | packets rejected |
| +0xb4 | Loads refused |
| +0xb8 | CANCELs received |
| +0xbc | DEPARTs never answered |
| +0xc0 | Host frames the due close waited for a nested window (menu, chooser, dialog) |
| +0xc4 | Host: COMMITs sent |
| +0xc8 | Host: closes not made because the map's window manager could not be verified |
| +0xcc | Guest: COMMIT receipt tick (the follow base) |
| +0xd0 | Guest: COMMITs taken |
| +0xd4 | Guest: bound World |
| +0xd8 | Guest: bound map generation |
| +0xdc | Guest: bound Client |
| +0xe0 | Guest: bound session word (``J+16``) |
| +0xe4 | Guest: disarmed by a change of session, World or generation |
| +0xe8 | Guest: COMMITs not taken (another serial, another map or session, or already committed) |
| +0xec | banner: the kind last shown |
| +0xf0 | banner: GUI repaints requested on a change of kind |
| +0xf4 | Host: COMMIT send tick (``[S]`` = 2 while the COMMIT waits for its ACK) |
| +0xf8 | Host: the COMMIT ACK arrived |
| +0xfc | Host: COMMITs renewed (a menu or dialog on top after the COMMIT) |

No assembler is imported by the launcher.
"""
from tools import campaign_alpha5_state as alpha5
from tools import campaign_hotfix_layer as hotfix
from tools.campaign_session_lifecycle import offset

S = alpha5.DEPART
STATE_BYTES = 0x100
GATE, GATE_BYTES = alpha5.DEPART_GATE, 0x20               # +0 MENU opens refused while committed, +4 the last refused window, +8 scratch
P = alpha5.SEAMLESS                                   # campaign_seamless_load state (hold owner +364, window +432, view +436, ...)
COOP, J, TICK = 0x948000, 0x1581dc0, 0x7fc14c
A, B, F = 0x1561000, 0x15a3000, 0xd0e000              # presenter record, departure record, Load flow record (+16 the Client)
READABLE, SERIALIZE = 0x15a286e, 0x6347f0
CLIENT_VTABLE, WINDOW_MANAGER = 0x824ec0, 0x832878
MAGIC, OP_ACK, OP_CANCEL, OP_DEPART, OP_COMMIT, OP_COMMIT_ACK = 0x31444c53, 2, 6, 7, 8, 9
SERIAL_BASE = 0x44500000
HOLD_DEPART = 3                                       # owner of the seamless world-map hold (1 a Load, 2 a pending EXIT TO MAIN)
BANNER_MAP_BUSY = 6                                   # seamless Host banner " Load cancelled - the world map is busy "
KIND_HOST, KIND_GUEST, KIND_HOST_MENU, KIND_GUEST_PENDING, KIND_HOST_NO_ANSWER = 40, 41, 42, 43, 44
KINDS = (KIND_HOST, KIND_GUEST, KIND_HOST_MENU, KIND_GUEST_PENDING, KIND_HOST_NO_ANSWER)    # consecutive (the repaint test)
TEXT = {KIND_HOST: ' Waiting for the other player to travel ',
        KIND_GUEST: ' Following the Host - please wait ',
        KIND_HOST_MENU: ' The other player is ready - close the menu to travel ',
        KIND_GUEST_PENDING: ' The Host is about to travel - please wait ',
        KIND_HOST_NO_ANSWER: ' No answer yet - close the menu to travel '}
WAIT_MS, FOLLOW_MS, SETTLE_MS, BANNER_MS, GUEST_BANNER_MS = 10000, 13000, 300, 1000, 2000
RETRY_MS = 60000                                      # a Guest behind its own menu keeps its due follow this long after the due tick (Neon final review)
COMMIT_WAIT_MS = 2000                                 # the Host waits this long at most for the COMMIT ACK before it closes
# The banner strip repaints only as wide as the new text (hs4 ov6 "Close the menu to travel er to travel"; hs5 ov7, padded with
# spaces, "... travel   vel"), so a change of kind invalidates the GUI root: campaign_banner_repaint's ROOT and slot (literals here:
# that module assembles nothing at import, but the launcher reads no other layer's module).
ROOT, INVALIDATE = 0x8bddb8, 0x0c

SITE = 0x6b6634                                       # mov edx,[edi] ; call [edx+0x34]   (window->vt+0x34(4))
SITE_BYTES = bytes.fromhex('8b17ff5234')
RESUME = 0x6b6639                                     # mov ecx,[esp+8] ; pop edi ; ... ; ret 8
CONTEXT = {
    0x6b6624: bytes.fromhex('6a04895114'),            # push 4 ; mov [ecx+0x14],edx   (the destination mode)
    0x6b6629: bytes.fromhex('a12cdd8b008bcfc6404701'),  # mov eax,[manager] ; mov ecx,edi ; mov byte [eax+0x47],1
    RESUME: bytes.fromhex('8b4c24085f'),
    0x6c61f0: bytes.fromhex('568bf18b06ff503084c0740c'),  # the window close: its predicate vt+0x30 first
    CLIENT_VTABLE + 0xc: (0x632080).to_bytes(4, 'little'),  # Client slot 3: the stock connection-lost handler
}
# The world-map menu method (the MENU button): sets the map's view pause byte, builds the menu (0x6b3f20, a child of the map),
# runs it modally (vt+0x2c) and clears the pause byte, ret 4.  Its head is campaign_map_transition's Guest input gate.
MENU_SITE = 0x6b5cd0
MAP_LOAD_SITE, MAP_LOAD_REFUSED = 0x6b4ae5, 0x6b4b08  # world-map menu LOAD after the chooser (seamless map_load head)
MAP_KEY_SITE, MAP_KEY_RESUME = 0x6b6896, 0x6b68a9     # world-map key Load (seamless map_key_load head)
PUMP_SITE, RECEIVE_SITE = 0x705370, 0x632ed0          # chained jumps (main pump; chat receive, thiscall ret 8)
KIND_SITE, TEXT_SITE = 0x16320c1, 0x1632291           # chained calls (curtain banner kind; draw_banner text)
JUMPS = {'pump': PUMP_SITE, 'receive': RECEIVE_SITE, 'map_load_gate': MAP_LOAD_SITE, 'map_key_gate': MAP_KEY_SITE,
         'menu_gate': MENU_SITE}
CALLS = {'banner_kind': KIND_SITE, 'banner_text': TEXT_SITE}
HOOK_SPANS = ((SITE, 5),) + tuple((site, 5) for site in JUMPS.values()) + tuple((site, 5) for site in CALLS.values())
# The chain this layer extends, pinned (Sol review of cp3f, finding 7): each head's entry address and first bytes in the image it
# was built on.  The seamless Load owns the pump, receive and map Load heads; the refusal reasons the banner calls.
PREVIOUS = {'pump': (0x16d2141, '9c833d00c3d20000'), 'receive': (0x16d0d38, '9c60fc8b74242889'),
            'map_load_gate': (0x16d1711, '9c6089c3ff05e8c0'), 'map_key_gate': (0x16d180e, '9c6089cbff05d4c1'),
            'banner_kind': (0x16e4128, 'e840afffff85c074'), 'banner_text': (0x16e418e, 'e821afffff8b4d10'),
            'menu_gate': (0x15604be, '9c833d0010560102')}


def verify(raw):
    """Prove by content the stock close and every chained head this layer extends; refuse an image that already holds it."""
    alpha5.verify_free(raw, S, STATE_BYTES)
    alpha5.verify_free(raw, GATE, GATE_BYTES)
    for address, expected in ((SITE, SITE_BYTES), *CONTEXT.items()):
        at = offset(raw, address, len(expected))
        if raw[at:at + len(expected)] != expected:
            raise ValueError(f'Exact world-map close required at {address:#x}')
    for site in JUMPS.values():
        if raw[offset(raw, site, 1)] != 0xe9 or hotfix.jump_target(raw, site) < 0x1500000:
            raise ValueError(f'Exact chained jump required at {site:#x}')
    for site in CALLS.values():
        first = hotfix.jump_target(raw, site)
        if raw[offset(raw, site, 1)] != 0xe8 or first < 0x1600000 or raw[offset(raw, first, 1)] != 0xe8:
            raise ValueError(f'Exact chained banner call required at {site:#x}')
    for name, target in previous(raw).items():
        address, head = PREVIOUS[name]
        if target != address or raw[offset(raw, target, 8):offset(raw, target, 8) + 8].hex() != head:
            raise ValueError(f'Exact predecessor {name} required at {address:#x}')


def previous(raw):
    return {name: hotfix.jump_target(raw, site) for name, site in {**JUMPS, **CALLS}.items()}


def source(raw):
    prev = previous(raw)
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global depart_gate,pump,receive,banner_kind,banner_text,map_load_gate,map_key_gate,menu_gate
.equ S,{S:#x}
.equ GATE,{GATE:#x}
.equ P,{P:#x}
.equ J,{J:#x}
.equ M,{COOP:#x}
.equ A,{A:#x}
.equ B,{B:#x}
.equ F,{F:#x}
.equ TICK,{TICK:#x}
.equ MAGIC,{MAGIC:#x}
.equ OP_ACK,{OP_ACK}
.equ OP_CANCEL,{OP_CANCEL}
.equ OP_DEPART,{OP_DEPART}
.equ OP_COMMIT,{OP_COMMIT}
.equ OP_COMMIT_ACK,{OP_COMMIT_ACK}

# ---------------- Host: the world map's close after an admitted destination (in place of 0x6b6634, [esp] = the pushed 4) ----------
depart_gate:
 pushfd
 pushad
 cld
 cmp dword ptr [M],1
 jne dg_stock
 cmp dword ptr [J+4],1
 jne dg_stock
 cmp dword ptr [J+504],0
 je dg_stock
 cmp dword ptr [0x1581b00],4
 je dg_stock
 mov eax,[P]
 test eax,eax
 jz dg_idle
 cmp eax,13
 jne dg_stock
dg_idle:
 cmp dword ptr [P+256],0
 jne dg_stock
 cmp dword ptr [P+364],0
 jne dg_stock
 cmp dword ptr [S],0
 jne dg_stock
 call client_live
 test eax,eax
 jz dg_stock
 mov ecx,edi
 call map_window_live
 test eax,eax
 jz dg_stock
 mov ecx,edi
 mov eax,[ecx]
 call dword ptr [eax+0x30]
 test al,al
 jz dg_stock
 mov [S+0x10],edi
 mov eax,[edi]
 mov [S+0x14],eax
 mov eax,[0x8bc564]
 mov [S+0x18],eax
 mov eax,[P+372]
 mov [S+0x1c],eax
 mov eax,[0x8bdd2c]
 mov [S+0x20],eax
 mov edx,[eax+0x14]
 mov [S+0x24],edx
 mov edx,[eax+0x10]
 mov [S+0x28],edx
 inc dword ptr [S+0x40]
 mov ebx,[S+0x40]
 and ebx,0xffff
 or ebx,{SERIAL_BASE:#x}
 mov [S+8],ebx
 mov dword ptr [S+4],0
 call dword ptr [TICK]
 mov [S+0xc],eax
 mov eax,OP_DEPART
 mov ebx,[S+8]
 mov edx,[S+0x24]
 call send_packet
 mov ecx,edi
 call map_hold
 mov dword ptr [S],1
 inc dword ptr [S+0x2c]
 popad
 popfd
 add esp,4
 xor eax,eax
 jmp {RESUME:#x}
dg_stock:
 popad
 popfd
 mov edx,[edi]
 push {RESUME:#x}
 jmp dword ptr [edx+0x34]

# ECX = a world-map window: EAX = 1 while it is the presenter's running modal and readable (seamless map_window_live).  ECX, EDX kept.
map_window_live:
 xor eax,eax
 test ecx,ecx
 jz mwl_ret
 cmp dword ptr [A],2
 jne mwl_ret
 cmp ecx,[A+12]
 jne mwl_ret
 push ecx
 push edx
 mov eax,ecx
 mov edx,0x1f5
 call {READABLE:#x}
 pop edx
 pop ecx
mwl_ret:
 ret

# The seamless world-map hold, owner 3 (busy flag +0x102, held window and view, generation).  ECX = the live window.  ECX kept.
map_hold:
 cmp byte ptr [ecx+0x102],0
 jne mh_ret
 mov byte ptr [ecx+0x102],1
 mov dword ptr [P+364],{HOLD_DEPART}
 mov [P+432],ecx
 mov eax,[ecx+0x1f1]
 mov [P+436],eax
 mov eax,[P+372]
 mov [P+440],eax
 inc dword ptr [P+408]
mh_ret:
 ret
map_release:
 cmp dword ptr [P+364],{HOLD_DEPART}
 jne mr_ret
 mov dword ptr [P+364],0
 push ecx
 mov ecx,[P+432]
 call map_window_live
 test eax,eax
 jz mr_done
 mov eax,[P+372]
 cmp eax,[P+440]
 jne mr_done
 mov byte ptr [ecx+0x102],0
 inc dword ptr [P+428]
mr_done:
 pop ecx
mr_ret:
 ret

# EAX = 1 when this game's Client is the session's live Client (seamless client_live).
client_live:
 mov eax,[J+8]
 test eax,eax
 jz cl_no
 cmp eax,[F+16]
 jne cl_no
 push ecx
 push edx
 mov edx,0x10
 call {READABLE:#x}
 pop edx
 pop ecx
 test eax,eax
 jz cl_no
 mov eax,[J+8]
 cmp dword ptr [eax],{CLIENT_VTABLE:#x}
 jne cl_no
 mov eax,1
 ret
cl_no:
 xor eax,eax
 ret

# EAX = op, EBX = serial, EDX = reason: one SLD1 message on the reliable chat serializer (seamless send_packet, own buffer).
send_packet:
 mov dword ptr [S+0x88],MAGIC
 mov [S+0x8c],eax
 mov eax,[J+40]
 mov [S+0x90],eax
 mov eax,[J+44]
 mov [S+0x94],eax
 mov eax,[J+16]
 mov [S+0x98],eax
 mov [S+0x9c],ebx
 mov [S+0xa0],edx
 mov dword ptr [S+0xa4],0
 mov dword ptr [S+0x80],S+0x88
 mov dword ptr [S+0x84],16
 inc dword ptr [S+0xa8]
 push 0
 push 0
 push S+0x80
 mov ecx,[J+8]
 call {SERIALIZE:#x}
 ret

# ---------------- pump (every frame): the Host's deferred close and the Guest's armed follow ----------------
pump:
 pushfd
 pushad
 mov ebp,esp
 sub esp,544
 and esp,-16
 fxsave [esp]
 fninit
 fldcw [esp]
 cld
 push ebp
 call poll
 pop ebp
 fxrstor [esp]
 mov esp,ebp
 popad
 popfd
 jmp {prev['pump']:#x}

poll:
 cmp dword ptr [S+0x78],0
 jne poll_ret
 mov dword ptr [S+0x78],1
 call host_step
 call guest_step
 mov dword ptr [S+0x78],0
poll_ret:
 ret

host_step:
 cmp dword ptr [S],0
 je hs_ret
 cmp dword ptr [S],2
 je hs_committed
 cmp dword ptr [S+4],0
 jne hs_due
 call dword ptr [TICK]
 sub eax,[S+0xc]
 cmp eax,{WAIT_MS}
 jb hs_ret
hs_due:
 # The close needs a positive check that the map is the top modal (Sol review of cp3f, finding 5).  It never runs inside a nested
 # modal loop (ov2: the LOAD GAME chooser open over the held map; closing from inside it left the Host in the destination without
 # its squad and the session open): while the menu, a chooser or a dialog is over the map, it waits for the player to come back.
 call nested_open
 cmp eax,1
 jne hs_top
 inc dword ptr [S+0xc0]
 ret
hs_top:
 test eax,eax
 jnz hs_final
 call client_live
 test eax,eax
 jz hs_final
 # COMMIT, then wait for its ACK (or COMMIT_WAIT_MS) with the map still held: a close in the same call ended the session before
 # the COMMIT left (native g1, hs8).  The Guest may follow on its own only after it has taken a COMMIT.
 mov dword ptr [S],2
 mov dword ptr [S+0xf8],0
 call dword ptr [TICK]
 mov [S+0xf4],eax
 inc dword ptr [S+0xc4]
 mov eax,OP_COMMIT
 mov ebx,[S+8]
 mov edx,[S+0x24]
 call send_packet
 ret
hs_committed:
 cmp dword ptr [S+0xf8],0
 jne hs_commit_due
 call dword ptr [TICK]
 sub eax,[S+0xf4]
 cmp eax,{COMMIT_WAIT_MS}
 jb hs_ret
hs_commit_due:
 call nested_open
 cmp eax,1
 jne hs_final
 # A menu or dialog came up after the COMMIT.  A COMMIT is never withdrawn (Sol review of cp3g, finding 1: a late CANCEL let a
 # committed Guest leave a Host that stayed): the close waits for the map to be on top again, and the COMMIT is renewed every
 # COMMIT_WAIT_MS meanwhile, which restarts the Guest's clock, so a live Host behind a menu is never followed.
 call dword ptr [TICK]
 sub eax,[S+0xf4]
 cmp eax,{COMMIT_WAIT_MS}
 jb hs_ret
 call dword ptr [TICK]
 mov [S+0xf4],eax
 inc dword ptr [S+0xfc]
 call client_live
 test eax,eax
 jz hs_ret
 mov eax,OP_COMMIT
 mov ebx,[S+8]
 mov edx,[S+0x24]
 call send_packet
 ret
hs_final:
 mov edi,eax
 cmp dword ptr [S+4],0
 jne hs_answered
 inc dword ptr [S+0x34]
 jmp hs_close
hs_answered:
 inc dword ptr [S+0x30]
hs_close:
 call dword ptr [TICK]
 sub eax,[S+0xc]
 mov [S+0x3c],eax
 mov dword ptr [S],0
 call map_release
 mov eax,[0x8bc564]
 cmp eax,[S+0x18]
 jne hs_gone
 mov ecx,[S+0x10]
 call map_window_live
 test eax,eax
 jz hs_gone
 mov eax,[P+372]
 cmp eax,[S+0x1c]
 jne hs_gone
 test edi,edi
 jnz hs_unverified
 mov ecx,[S+0x10]
 mov eax,[ecx]
 cmp eax,[S+0x14]
 jne hs_gone
 mov eax,[0x8bdd2c]
 cmp eax,[S+0x20]
 jne hs_gone
 mov edx,[eax+0x14]
 cmp edx,[S+0x24]
 jne hs_gone
 mov edx,[eax+0x10]
 cmp edx,[S+0x28]
 jne hs_gone
 cmp byte ptr [eax+0x47],1
 jne hs_gone
 mov ecx,[S+0x10]
 mov eax,[ecx]
 call dword ptr [eax+0x30]
 test al,al
 jz hs_refused
 mov ecx,[S+0x10]
 mov eax,[ecx]
 push 4
 call dword ptr [eax+0x34]
 inc dword ptr [S+0x4c]
hs_ret:
 ret
hs_refused:
 inc dword ptr [S+0x38]
 jmp hs_cancel
hs_unverified:
 inc dword ptr [S+0xc8]
 jmp hs_cancel
hs_gone:
 inc dword ptr [S+0x48]
hs_cancel:
 call client_live
 test eax,eax
 jz hs_ret
 mov eax,OP_CANCEL
 mov ebx,[S+8]
 xor edx,edx
 call send_packet
 ret

# The recorded map window in the same World and generation, live, with a verified window manager: EAX = 0 when the map is the
# manager's top modal, 1 when something else is (the map menu, a chooser, a dialog).  EAX = 2 for anything else (gone, or a
# manager that cannot be verified): never a close.
nested_open:
 mov eax,[0x8bc564]
 cmp eax,[S+0x18]
 jne no_verified
 mov eax,[P+372]
 cmp eax,[S+0x1c]
 jne no_verified
 mov ecx,[S+0x10]
 call map_window_live
 test eax,eax
 jz no_verified
 mov ecx,[S+0x10]
 mov eax,[ecx+0xb7]
 push edx
 mov edx,0x177
 call {READABLE:#x}
 pop edx
 test eax,eax
 jz no_verified
 mov ecx,[S+0x10]
 mov eax,[ecx+0xb7]
 cmp dword ptr [eax],{WINDOW_MANAGER:#x}
 jne no_verified
 cmp [eax+0x173],ecx
 jne nested
 xor eax,eax
 ret
nested:
 mov eax,1
 ret
no_verified:
 mov eax,2
 ret

# ---------------- no MENU over a committed map (Sol review of cp3h, finding 1) ----------------
# The world-map menu method for map ECX (thiscall, ret 4).  Once this Host has sent its COMMIT (S 2) the Guest's clock may run,
# so nothing the Host does may hold the close back: on the recorded map, verified as the top modal, the MENU is refused before
# it is built, as campaign_map_transition refuses the Guest's (AL 1).  The committed state lasts until the COMMIT ACK, or
# COMMIT_WAIT_MS at the most; then the map closes.  Everything else goes on to the previous head.
menu_gate:
 pushfd
 cmp dword ptr [S],2
 jne mg_pass
 cmp ecx,[S+0x10]
 jne mg_pass
 pushad
 call nested_open
 mov [GATE+8],eax
 popad
 cmp dword ptr [GATE+8],0
 jne mg_pass
 inc dword ptr [GATE]
 mov [GATE+4],ecx
 popfd
 mov al,1
 ret 4
mg_pass:
 popfd
 jmp {prev['menu_gate']:#x}

# Guest: EAX = 1 while this game is on the shared map (J 2, the presenter's modal on its Client).
on_shared_map:
 xor eax,eax
 cmp dword ptr [J],2
 jne osm_ret
 cmp dword ptr [A],2
 jne osm_ret
 mov edx,[A+8]
 cmp edx,[J+8]
 jne osm_ret
 inc eax
osm_ret:
 ret
# Guest: EAX = 1 while the session recorded with the DEPART is current (its Client and session word).
same_session:
 xor eax,eax
 mov edx,[J+8]
 cmp edx,[S+0xdc]
 jne ss_ret
 mov edx,[J+16]
 cmp edx,[S+0xe0]
 jne ss_ret
 inc eax
ss_ret:
 ret
# Guest: EAX = 1 while the session, World and map generation recorded on the ACK (or on the COMMIT) are current.
same_map:
 call same_session
 test eax,eax
 jz sm_ret
 xor eax,eax
 mov edx,[0x8bc564]
 cmp edx,[S+0xd4]
 jne sm_ret
 mov edx,[P+372]
 cmp edx,[S+0xd8]
 jne sm_ret
 inc eax
sm_ret:
 ret
bind_map:
 mov eax,[0x8bc564]
 mov [S+0xd4],eax
 mov eax,[P+372]
 mov [S+0xd8],eax
 ret

# Guest: answer the received DEPART once this game is on the shared map (then armed).
guest_answer:
 cmp dword ptr [S+0x74],0
 je ga_ret
 call same_session
 test eax,eax
 jz ga_unbound
 call on_shared_map
 test eax,eax
 jz ga_ret
 call bind_map
 mov dword ptr [S+0x74],0
 mov dword ptr [S+0x50],1
 inc dword ptr [S+0x64]
 mov eax,OP_ACK
 mov ebx,[S+0x54]
 xor edx,edx
 call send_packet
ga_ret:
 ret
ga_unbound:
 mov dword ptr [S+0x74],0
 inc dword ptr [S+0xe4]
 ret

guest_step:
 cmp dword ptr [J+4],2
 jne gs_ret
 cmp dword ptr [S+0x74],0
 je gs_armed
 call dword ptr [TICK]
 sub eax,[S+0x58]
 cmp eax,{WAIT_MS}
 jb gs_answer
 mov dword ptr [S+0x74],0
 inc dword ptr [S+0xbc]
 jmp gs_armed
gs_answer:
 call guest_answer
gs_armed:
 cmp dword ptr [S+0x50],0
 je gs_ret
 cmp dword ptr [J],2
 jne gs_disarm
 call same_map
 test eax,eax
 jz gs_unbound
 cmp dword ptr [S+0x50],1
 je gs_ret
 cmp dword ptr [S+0x50],2
 je gs_due
 # committed: the follow is due FOLLOW_MS after the COMMIT
 call dword ptr [TICK]
 sub eax,[S+0xcc]
 cmp eax,{FOLLOW_MS}
 jb gs_ret
 mov dword ptr [S+0x50],2
 call dword ptr [TICK]
 mov [S+0x5c],eax
 ret
gs_due:
 # Neon final review (stream A): the due step is gs_due_retry at the end of the page.  Same 63 bytes as before (jmp rel32 and
 # nops) so that no later label of this page moves (``campaign_alpha5_session_guards`` pins ``banner_text``).
 .byte 0xe9
 .long gs_due_retry - . - 4
 .fill 58,1,0x90
gs_disarm:
 mov dword ptr [S+0x50],0
 inc dword ptr [S+0x7c]
gs_ret:
 ret
gs_unbound:
 mov dword ptr [S+0x50],0
 inc dword ptr [S+0xe4]
 ret

# EAX = 1 when the stock loss handler would take this loss as the departure follow (every gate of the seamless loss gate and of
# loss_body), the provider is attached and open, and the map window is the top modal; [S+0x70] = the failing group otherwise.
follow_ready:
 mov dword ptr [S+0x70],1
 cmp dword ptr [M],1
 jne fr_no
 cmp dword ptr [J+4],2
 jne fr_no
 cmp dword ptr [J],2
 jne fr_no
 mov dword ptr [S+0x70],2
 cmp dword ptr [J+504],0
 je fr_no
 cmp dword ptr [0x1581b00],4
 je fr_no
 cmp dword ptr [P+188],0
 jne fr_no
 call p4_load_busy
 test eax,eax
 jnz fr_no
 mov dword ptr [S+0x70],3
 mov eax,[J+8]
 test eax,eax
 jz fr_no
 cmp eax,[F+16]
 jne fr_no
 mov edx,0x255
 call {READABLE:#x}
 test eax,eax
 jz fr_no
 mov eax,[J+8]
 cmp dword ptr [eax],{CLIENT_VTABLE:#x}
 jne fr_no
 mov edx,[eax+4]
 test edx,edx
 jz fr_no
 cmp edx,[J+12]
 jne fr_no
 cmp byte ptr [eax+0x10b],38
 jne fr_no
 mov dword ptr [S+0x70],4
 cmp dword ptr [B],3
 jne fr_no
 cmp dword ptr [A],2
 jne fr_no
 cmp dword ptr [A+4],38
 jne fr_no
 mov eax,[A+8]
 cmp eax,[J+8]
 jne fr_no
 mov dword ptr [S+0x70],5
 mov eax,[0x8bc564]
 cmp eax,[J+140]
 jne fr_no
 cmp eax,[A+28]
 jne fr_no
 mov eax,[0x8bdd2c]
 cmp eax,[J+152]
 jne fr_no
 mov dword ptr [S+0x70],6
 mov eax,[J+12]
 mov edx,0x20
 call {READABLE:#x}
 test eax,eax
 jz fr_no
 mov eax,[J+12]
 cmp dword ptr [eax+0x1c],0
 je fr_no
 mov dword ptr [S+0x70],7
 mov eax,[A+12]
 test eax,eax
 jz fr_no
 mov ecx,[eax+0xb7]
 mov eax,ecx
 mov edx,0x177
 call {READABLE:#x}
 test eax,eax
 jz fr_no
 cmp dword ptr [ecx],{WINDOW_MANAGER:#x}
 jne fr_no
 mov eax,[ecx+0x173]
 cmp eax,[A+12]
 jne fr_no
 mov dword ptr [S+0x70],0
 mov eax,1
 ret
fr_no:
 xor eax,eax
 ret

# ---------------- chat receive head (thiscall: ECX = Client, args packet, x; ret 8): departure serials only ----------------
receive:
 pushfd
 pushad
 cld
 mov esi,[esp+40]
 mov eax,esi
 mov edx,48
 call {READABLE:#x}
 test eax,eax
 jz rx_prior
 cmp dword ptr [esi],0x12e
 jne rx_prior
 cmp dword ptr [esi+8],0x100000
 jne rx_prior
 cmp dword ptr [esi+12],0
 jne rx_prior
 cmp dword ptr [esi+16],MAGIC
 jne rx_prior
 mov eax,[esi+36]
 and eax,0xffff0000
 cmp eax,{SERIAL_BASE:#x}
 jne rx_prior
 mov eax,[esp+24]
 cmp eax,[J+8]
 jne rx_rejected
 mov eax,[esi+24]
 cmp eax,[J+40]
 jne rx_rejected
 mov eax,[esi+28]
 cmp eax,[J+44]
 jne rx_rejected
 mov eax,[esi+32]
 cmp eax,[J+16]
 jne rx_rejected
 mov eax,[esi+20]
 cmp dword ptr [J+4],2
 je rx_guest
 cmp dword ptr [J+4],1
 jne rx_rejected
 cmp eax,OP_COMMIT_ACK
 je rx_commit_ack
 cmp eax,OP_ACK
 jne rx_rejected
 mov eax,[esi+36]
 cmp dword ptr [S],0
 je rx_late
 cmp eax,[S+8]
 jne rx_late
 mov dword ptr [S+4],1
 inc dword ptr [S+0x44]
 jmp rx_consumed
rx_late:
 inc dword ptr [S+0xac]
 jmp rx_consumed
rx_commit_ack:
 mov eax,[esi+36]
 cmp dword ptr [S],2
 jne rx_late
 cmp eax,[S+8]
 jne rx_late
 mov dword ptr [S+0xf8],1
 jmp rx_consumed
rx_guest:
 cmp eax,OP_DEPART
 je rx_depart
 cmp eax,OP_COMMIT
 je rx_commit
 cmp eax,OP_CANCEL
 jne rx_rejected
 inc dword ptr [S+0xb8]
 mov eax,[esi+36]
 cmp eax,[S+0x54]
 jne rx_consumed
 mov dword ptr [S+0x50],0
 mov dword ptr [S+0x74],0
 # a cancelled serial is forgotten: no later COMMIT of it is ever taken (Sol review of cp3g, finding 4)
 mov dword ptr [S+0x54],0
 jmp rx_consumed
rx_depart:
 inc dword ptr [S+0x60]
 mov eax,[esi+36]
 mov [S+0x54],eax
 call dword ptr [TICK]
 mov [S+0x58],eax
 mov eax,[J+8]
 mov [S+0xdc],eax
 mov eax,[J+16]
 mov [S+0xe0],eax
 mov dword ptr [S+0xd4],0
 mov dword ptr [S+0x50],0
 mov dword ptr [S+0x74],1
 call guest_answer
 jmp rx_consumed
# COMMIT: the Host has passed every check with its map on top and will close it; it never withdraws a COMMIT, and renews it while
# a menu delays the close.  Only now may the Guest's own follow run, FOLLOW_MS after the latest COMMIT.
rx_commit:
 mov eax,[esi+36]
 cmp eax,[S+0x54]
 jne rc_ignored
 cmp dword ptr [S+0x50],0
 jne rc_pending
 # A received serial that was never answered (still opening the map, or the ACK window passed): only on the shared map now.
 # An answered serial keeps its binding (+0xd4 set): once disarmed (another map, generation or session, a failed gate, the
 # real loss), no COMMIT re-arms it (Sol review of cp3g, finding 4).
 cmp dword ptr [S+0xd4],0
 jne rc_ignored
 call same_session
 test eax,eax
 jz rc_ignored
 call on_shared_map
 test eax,eax
 jz rc_ignored
 call bind_map
 jmp rc_take
rc_pending:
 call same_map
 test eax,eax
 jz rc_ignored
rc_take:
 mov dword ptr [S+0x74],0
 mov dword ptr [S+0x50],3
 call dword ptr [TICK]
 mov [S+0xcc],eax
 inc dword ptr [S+0xd0]
 mov eax,OP_COMMIT_ACK
 mov ebx,[S+0x54]
 xor edx,edx
 call send_packet
 jmp rx_consumed
rc_ignored:
 inc dword ptr [S+0xe8]
 jmp rx_consumed
rx_rejected:
 inc dword ptr [S+0xb0]
rx_consumed:
 popad
 popfd
 ret 8
rx_prior:
 popad
 popfd
 jmp {prev['receive']:#x}

# ---------------- the one owner of the world-map exit: no Load while a departure is pending ----------------
# World-map menu LOAD after the chooser (EAX = &String): refused like the seamless refusals (banner 6, then its String release).
map_load_gate:
 pushfd
 cmp dword ptr [S],0
 jne mlg_refuse
 popfd
 jmp {prev['map_load_gate']:#x}
mlg_refuse:
 call load_refused
 popfd
 jmp {MAP_LOAD_REFUSED:#x}
# World-map key Load: refused like the seamless refusals (the pushed argument dropped, resumed after the stock end).
map_key_gate:
 pushfd
 cmp dword ptr [S],0
 jne mkg_refuse
 popfd
 jmp {prev['map_key_gate']:#x}
mkg_refuse:
 call load_refused
 popfd
 add esp,4
 jmp {MAP_KEY_RESUME:#x}
load_refused:
 pushad
 mov dword ptr [P+180],{BANNER_MAP_BUSY}
 call dword ptr [TICK]
 mov [P+184],eax
 inc dword ptr [S+0xb4]
 popad
 ret

# ---------------- banner (earlier kinds win) ----------------
# The armed Guest's notice comes first: the Host's held map sends no snapshots, so the Guest's own "No word from the Host" status
# would otherwise say "up to 2 minutes" while it is already following.  On the Host every earlier kind wins.
banner_kind:
 call choose_kind
 cmp eax,[S+0xec]
 je bk_ret
 # A change of kind: the strip repaints only as wide as the new text, so a change between two shown kinds repaints the GUI (a banner
 # that goes is repainted by campaign_banner_repaint).  Until the Neon final review (M5) only a change where either kind was a
 # departure kind did: any other pair (a refusal reason, a curtain kind) left the longer text's tail on screen.  The two range tests
 # are 16 bytes of nops now, so that no later label moves.
 push eax
 mov edx,[S+0xec]
 mov [S+0xec],eax
 test eax,eax
 jz bk_kept
 test edx,edx
 jz bk_kept
 .fill 16,1,0x90
bk_repaint:
 call repaint
bk_kept:
 pop eax
bk_ret:
 ret
repaint:
 pushfd
 pushad
 mov ecx,[{ROOT:#x}]
 test ecx,ecx
 jz rp_done
 inc dword ptr [S+0xf0]
 mov ebp,esp
 sub esp,544
 and esp,-16
 fxsave [esp]
 fninit
 fldcw [esp]
 cld
 mov eax,[ecx]
 call dword ptr [eax+{INVALIDATE:#x}]
 fxrstor [esp]
 mov esp,ebp
rp_done:
 popad
 popfd
 ret
choose_kind:
 call guest_kind
 test eax,eax
 jnz ck_ret
 call {prev['banner_kind']:#x}
 test eax,eax
 jnz ck_ret
 cmp dword ptr [M],1
 jne ck_none
 cmp dword ptr [J+4],1
 jne ck_none
 cmp dword ptr [S],0
 je ck_none
 call dword ptr [TICK]
 sub eax,[S+0xc]
 cmp eax,{BANNER_MS}
 jb ck_none
 cmp eax,{WAIT_MS}
 jae ck_due
 cmp dword ptr [S+4],0
 je ck_host
ck_due:
 call nested_open
 cmp eax,1
 jne ck_host
 mov eax,{KIND_HOST_NO_ANSWER}
 cmp dword ptr [S+4],0
 je ck_ret
 mov eax,{KIND_HOST_MENU}
 ret
ck_host:
 mov eax,{KIND_HOST}
 ret
ck_none:
 xor eax,eax
ck_ret:
 ret
guest_kind:
 cmp dword ptr [M],1
 jne gk_none
 cmp dword ptr [J+4],2
 jne gk_none
 cmp dword ptr [S+0x50],0
 je gk_none
 cmp dword ptr [J],2
 jne gk_none
 call dword ptr [TICK]
 sub eax,[S+0x58]
 cmp eax,{GUEST_BANNER_MS}
 jb gk_none
 # pending or committed: the Host is still on its map (Sol review of cp3g, finding 2); 41 only once this Guest's own follow is due
 mov eax,{KIND_GUEST_PENDING}
 cmp dword ptr [S+0x50],2
 jne gk_ret
 mov eax,{KIND_GUEST}
 ret
gk_none:
 xor eax,eax
gk_ret:
 ret
# draw_banner's text call (EBP = its frame, [ebp+16] = the kind): EAX = the string
banner_text:
 call {prev['banner_text']:#x}
 mov ecx,[ebp+16]
 cmp ecx,{KIND_HOST}
 jne bt_guest
 mov eax,offset s_host
 ret
bt_guest:
 cmp ecx,{KIND_GUEST}
 jne bt_menu
 mov eax,offset s_guest
 ret
bt_menu:
 cmp ecx,{KIND_HOST_MENU}
 jne bt_pending
 mov eax,offset s_menu
 ret
bt_pending:
 cmp ecx,{KIND_GUEST_PENDING}
 jne bt_no_answer
 mov eax,offset s_pending
 ret
bt_no_answer:
 cmp ecx,{KIND_HOST_NO_ANSWER}
 jne bt_ret
 mov eax,offset s_no_answer
bt_ret:
 ret
s_host: .asciz "{TEXT[KIND_HOST]}"
s_guest: .asciz "{TEXT[KIND_GUEST]}"
s_menu: .asciz "{TEXT[KIND_HOST_MENU]}"
s_pending: .asciz "{TEXT[KIND_GUEST_PENDING]}"
s_no_answer: .asciz "{TEXT[KIND_HOST_NO_ANSWER]}"

# ---------------- appended after the strings (Neon final review, stream A): every label above keeps its offset ----------------
# The Guest's due step, SETTLE_MS after the follow became due.  Nothing but another window on top of a verified window manager (the
# Guest's own menu, a chooser, the character screen, a dialog: the last test of group 7 of follow_ready, modal_on_top) is waited
# out: that Guest follows as soon as it is back on the map, for less than RETRY_MS after the due tick (the stock loss comes 75-82 s
# after the close).  The bound is strict and comes first: at RETRY_MS and after it no follow is dispatched, whatever the gates say
# (Sol rc1 finding 4).  Every other failed gate, a missing map pointer and an unreadable or foreign window manager included,
# disarms at once as before.  A renewed COMMIT re-arms the Guest to the committed state (rx_commit), a real loss disarms it
# (gs_armed).
gs_due_retry:
 call dword ptr [TICK]
 sub eax,[S+0x5c]
 cmp eax,{SETTLE_MS}
 jb gs_ret
 cmp eax,{RETRY_MS}
 jae gd_skip
 call follow_ready
 test eax,eax
 jnz gd_follow
 cmp dword ptr [S+0x70],7
 jne gd_skip
 call modal_on_top
 test eax,eax
 jz gd_skip
 inc dword ptr [GATE+0xc]
 ret
gd_skip:
 mov dword ptr [S+0x50],0
 inc dword ptr [S+0x6c]
 ret
gd_follow:
 # The state is cleared first: the stock handler runs the loss body, which can re-enter the pump (as before).
 mov dword ptr [S+0x50],0
 # J = 2 here (follow_ready).  A Load follow state left from an abandoned follow (P+4 = 2) must not turn this ordinary follow's
 # delivery into a Load's (campaign_seamless_load.guest_delivery_gate): clear it.
 cmp dword ptr [P+4],2
 jne gd_go
 mov dword ptr [P+4],0
 inc dword ptr [P+476]
gd_go:
 inc dword ptr [S+0x68]
 mov ecx,[J+8]
 mov eax,[ecx]
 call dword ptr [eax+0xc]
 ret

# EAX = 1 when the map presenter's window manager is verified (readable, its vtable) and its top modal is a window: group 7 of
# follow_ready then failed only because that window is not the map (Sol rc1 finding 4).  A missing map pointer or an unreadable or
# foreign manager answers 0.  ECX, EDX clobbered.
modal_on_top:
 xor eax,eax
 mov ecx,[A+12]
 test ecx,ecx
 jz mt_ret
 mov ecx,[ecx+0xb7]
 mov eax,ecx
 mov edx,0x177
 call {READABLE:#x}
 test eax,eax
 jz mt_ret
 xor eax,eax
 cmp dword ptr [ecx],{WINDOW_MANAGER:#x}
 jne mt_ret
 cmp dword ptr [ecx+0x173],0
 je mt_ret
 inc eax
mt_ret:
 ret

# EAX = 1 while a Load handshake is live on this Guest: armed by the COMMIT (P+4 = 1) or answered and waiting for it (5).  A
# departure follow cannot share the session with either.  P+4 = 2 is the follow state itself: with J = 2 it is the leftover of an
# abandoned follow (campaign_seamless_load.gs_follow_life clears it on the next frame), not a live Load.
p4_load_busy:
 xor eax,eax
 cmp dword ptr [P+4],1
 je pb_yes
 cmp dword ptr [P+4],5
 jne pb_ret
pb_yes:
 inc eax
pb_ret:
 ret
'''


def build(raw, address):
    from tools.campaign_freeport_debrief_patch import assemble
    machine, labels = assemble(source(raw), address, 'depart_gate')
    if len(machine) > hotfix.PAGE:
        raise ValueError('Bounded departure notice page exceeded')
    return machine + bytes(hotfix.PAGE - len(machine)), labels


def plan(raw):
    verify(raw)
    machine, labels = build(raw, hotfix.next_page_address(raw))
    patches = [(SITE, b'\xe9' + hotfix.rel32(SITE, labels['depart_gate']))]
    patches += [(site, b'\xe9' + hotfix.rel32(site, labels[name])) for name, site in JUMPS.items()]
    patches += [(site, b'\xe8' + hotfix.rel32(site, labels[name])) for name, site in CALLS.items()]
    return machine, patches


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)
