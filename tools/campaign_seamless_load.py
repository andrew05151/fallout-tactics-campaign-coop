"""Alpha 5: seamless in-session Load Game for the co-op Host, and the Host's world-map quit notice.

The Host picks a save with the ordinary in-game LOAD GAME (tactical menu or world-map menu); both players continue in
that save without the Guest leaving, finding the Host and joining by hand.  Investigation and prototype:
``poc/alpha4/ALPHA4_SEAMLESS_LOAD_INVESTIGATION.md`` (build sl7, 11 native passes); production integration and the
completed safeguards: ``poc/alpha5/ALPHA5_ENGINEERING_REPORT.md``.

It reuses the automatic re-hosting and Guest rejoin that every departure already performs (``campaign_entry_load`` /
``campaign_entry_host`` / ``campaign_entry_reconnect``), with the Host's chosen save as the ordinary Co-op Load request.
No parallel session mechanism: the existing worker prepares the save, the existing Host automation re-hosts with the room
token and password, the Guest's existing reconnect discovers, receives and readies, and both re-latch from the new World.

Session-control messages ("SLD1", on the native reliable chat serializer ``0x6347f0`` like layer 38's ``AGR1``; payload at
packet+16: magic, operation, Host nonce (2 words), latched Load sequence, serial, reason): LOAD, COMMIT, CANCEL, QUIT
(Host), ACK / REFUSE (Guest; the ACK of a COMMIT carries reason 5).  The receive head (``0x632ed0`` chain) checks the sender Client and the latched nonce and sequence.

Host Load (state ``S`` = P+0): LOAD GAME is left enabled for an eligible Host (stock greys it in multiplayer); after the
stock warning and chooser the chosen String is kept (no pending single-player load, no End).  1: LOAD is sent; 2: the
Guest's ACK is awaited (REFUSE or 6 s cancel the Load: the Host keeps its World and a top banner says why for 5 s); 9:
COMMIT is sent and the Guest's ACK of it awaited (6 s; else cancelled as above; a REFUSE of the COMMIT, from a Guest no
longer able to follow, cancels with the busy banner); 3: the Host leaves exactly as the stock menus do (tactical: the
stock Exit ``WMainMenu`` construction as ``campaign_entry_load.begin``; world map: that menu's own EXIT TO MAIN
``[WWorldMenu+0x14]->vt+0x34(0x10)``; building a WMainMenu there crashed natively).  The exit is decided before it starts
(Sol review of c6): the COMMIT's 6 s bound still holds; on the world map the window must be the presenter's running
modal, the very window the Load was chosen in (constructions are counted at ``0x6b4cc0``) and its own close predicate
(``vt+0x30``, ``[window+0x102] == 0``, which ``vt+0x34`` asks before ending the modal) must agree, otherwise the Load is
cancelled in state 3 (error 15, CANCEL, banner "the world map is busy"), where this Host is still in the session and the
CANCEL is delivered.  No message is sent in the frame of the exit: the exit closes the session before it leaves (c7,
native).  One owner of the world-map exit (Sol reviews of c8 and c9): a world-map Load from its choice, or a pending
EXIT TO MAIN from its QUIT, holds the map as the stock world-map QuickSave (``0x6b5ee0``) does while it writes: the
window's busy flag ``+0x102`` (QuickSave, the window's keys and every close through ``vt+0x34`` refuse), destination
selection (``0x6b6580``: markers, arrivals, encounters) refused on that window before the co-op admission writes
anything, and the window's view tick (``0x6ba780``) held, so travel pauses and no arrival or encounter fires.  The
owner releases the hold just before its own close or at its failure; the Host's EXIT TO MAIN does nothing while any Load
runs (banner "Not now - a co-op Load is in progress"), on the world map and in a mission (``setMode(15)``: Alt+X or the
game menu, refused at the front of the ``0x471ad0`` chain before any screen changes; Sol review of c10), nor does a
second LOAD GAME, and no Load (not even the stock one) starts while EXIT TO MAIN is pending.  Answers
are taken only within the bounds, checked at receipt and in the waits; 4: up to 15 s for the main menu, then the co-op menu (a finished capture record is cleared only here, once the exit is confirmed); 5:
the ordinary Co-op Load request; 7: the continuation runs; 8: re-latched.  13: failed (error in P+48); a failure in
states 2, 3 or 9 sends CANCEL.  The two-step commit (Sol review of c4, finding 2): a Guest armed by its own ACK alone
could take an unrelated disconnect after the Host had cancelled as this Load's.

* Hotfix 4's ``campaign_world_map_quit_disarm`` clears the Host's reconnect state 2 when the world map returns EXIT TO
  MAIN.  For this layer's own world-map exit that state is still needed (room token, ``host_ctor``), so state 4 puts it
  back, and any failure after the exit clears it again as that layer would.
* Three departure-only gates also accept this Load (entry-host ``scope``, reconnect ``host_ctor``, ``host_delivery``);
  the Load binding is the departure's ``new_binding`` without its package-digest rule (the digest is the save's own
  SHA-256, so reloading the current save would be refused).
* While the Host waits in its lobby for a Guest (reconnect state 8) for 120 s, the curtain's own Leave card is
  opened once ("Leave the co-op transition?  Esc: Resume  X: Leave and cancel loading"); leaving stays the player's choice.

Guest (state ``G`` = P+4): REFUSE while it cannot follow (not latched, a departure or Load already running, a Mission 1 or
auto-pairing session, no multiplayer World, a shared blocking interaction holds the pause, or, in a tactical World, its
own pause counter ``World+0x2db`` >= 0: its menu or a modal, or the Host's EXIT TO MAIN latched within 30 s: reason
11).  A QUIT disarms an answered or armed Load (why 103).  Its ACK leaves it answered (G=5, 10 s; a second request
gets its own answer and never replaces the accepted serial); the Host's COMMIT of that request in the same World, within
those 10 s and with this Guest still able to follow (the same checks again; REFUSE otherwise), arms it for 20 s (G=1) and
is acknowledged; a CANCEL or the bounds disarm it.  A finished capture record is cleared only once the delivery from the
Host's new room matches the Load binding, not at the session end.  The shared ``loss_body`` then
adopts the Host's session end (G=2) with the native client/slot checks; ``wait_menu`` skips the departure's map-return
condition; discovery gives up after 60 s instead of 120 s (a Host whose save cannot be prepared never opens its room;
the Host's room normally appears 5-15 s after the Guest starts looking); ``guest_delivery`` takes the delivered
destination kind with the Load binding.  Both re-latch through ``retire_completed_entry``'s generic tail.

Host world-map quit notice (Fable 5.2, residual B): when the Host confirms the world-map menu's EXIT TO MAIN (the stock
"Are you sure you want to quit?" answered YES, ``0x6b4c69``), QUIT is sent and the end of the world map is deferred: the
callback returns as a refused close does (0), and the pump ends the world map exactly as the stock code would
(``[WWorldMenu+0x14]->vt+0x34(0x10)``) as soon as the Guest's ACK of that QUIT arrives, or after 1.5 s.  Measured
natively, a QUIT sent right before the stock exit never reached the Guest (the exit closes the session first, at the
YES and at the stored modal result alike), while every message sent with the game still running arrived.  A close the
window would refuse at the YES is left to the stock refusal (nothing sent).  The deferred end checks that the World, the
window's vtable and its construction count are unchanged, that the window is still the map presenter's running modal
(``campaign_map_transition`` record state 2, its window) and that its close predicate agrees; only then is the world
map ended.  Otherwise, with this Host still in the session, CANCEL with the quit serial makes the Guest drop its latch
(Sol review of c6, finding 3: a refused close left it latched).  This layer's own world-map exit ends the window
directly and never passes there.  A Guest that received the QUIT within 30 s, in the same session (nonce and sequence),
and no CANCEL of it, does not treat the session end as a departure: its reconnect record goes idle (as the Host's does) and the
stock "connection lost" ending follows at once instead of a 120 s search for a room that will not come.  If the notice
is lost, behaviour is exactly Hotfix 4's.

Exit window guard (c5, native crash on the Wine pair): the tactical exit builds the main menu from the main pump as the
stock GameMenu exit does, but in a co-op World the game keeps running frames until GameMain ends (about 40 ms
measured); the construction clears the World's multiplayer byte ``+0x7c9`` first, so an entity event in those frames
takes the single-player branch of ``0x5093b0`` and the stock walk ``0x4e0830`` read through the null observer list
``[object+0x4b]`` of a co-op object (page fault at ``0x4e0848``, Host crash; caller ``0x450e24``).  Sol review of c6:
while this Host's committed tactical exit runs (state 4) under the GameMain it left, the World update leaves early at
the front of the ``0x4fbf8e`` chain through the stock exit ``0x4fc178`` (as the parked Bunker's hold does), so no World
frame runs in that window; and, in that window only, ``0x5093b0``'s branch skips an object without a list (a null head
is never an empty list: the list has a sentinel; the World and GameMain being left are discarded, and nothing they
compute there persists).  Everywhere else the stock call runs as in Hotfix 4.  The Hotfix 4 departure exit leaves a
parked single-player World and is not affected.

Mission 1 and auto-pairing sessions (J+504 = 0 or Z = 4) are never eligible.  State: ``campaign_alpha5_state.SEAMLESS``.
"""
from tools import campaign_alpha5_state as state
from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_hotfix_layer as hotfix
from tools import campaign_map_transition as maps
from tools.campaign_session_lifecycle import offset

P = state.SEAMLESS
STATE_SIZE = 0x300
PINS = {
    # stock
    'button': (0x481bdd, bytes.fromhex('a164c58b00')),          # WGameMenu ctor: mov eax,[World] (LOAD disabled if MP)
    'game_load': (0x4823e0, bytes.fromhex('b9b4dd8b00')),       # tactical Load callback: mov ecx,pending SP load
    'map_load': (0x6b4ae5, bytes.fromhex('b9b4dd8b00')),        # world-map menu Load: mov ecx,pending SP load
    # world-map Ctrl+L chooser after OK (key handler 0x6b6650, key 'L' with modifier bit 8): mov ecx,pending SP load
    'map_key_load': (0x6b6896, bytes.fromhex('b9b4dd8b00')),
    # departure machinery (entry-host page; latched reconnect copy 0x15ec000; M1 auto-pairing copy 0x1604000)
    'scope': (0x15c61bb, bytes.fromhex('833d00809400010f850c010000')),
    'host_ctor': (0x15ec2ff, bytes.fromhex('833dc01d5801027553')),
    'loss_body': (0x16044c2, bytes.fromhex('833db81f5801000f8428140000')),
    'wait_menu': (0x15ec7c3, bytes.fromhex('833d00305a01060f854f010000')),
    'guest_delivery': (0x15ece2e, bytes.fromhex('e920750200')),
    'host_delivery': (0x15ed110, bytes.fromhex('a11800d200')),
    'retire': (0x15ed6d8, bytes.fromhex('833d241c5801000f8531f2ffff')),
    # discovery bound (sub eax,[J+212] ; cmp eax,120000), discover and discovery_wait
    'discover_bound': (0x15ec926, bytes.fromhex('2b05941e58013dc0d40100')),
    'wait_bound': (0x15ecd15, bytes.fromhex('2b05941e58013dc0d40100')),
    # world-map menu EXIT TO MAIN after its stock confirmation: mov ecx,[esi+0x14] ; push 0x10 (then [ecx]->vt+0x34)
    'quit': (0x6b4c69, bytes.fromhex('8b4e146a10')),
    # World method 0x5093b0, single-player branch (World+0x7c9 clear): mov edx,[esp+0xc] ; push edx ; call 0x4e0830
    'observers': (0x509469, bytes.fromhex('8b54240c52e8bd73fdff')),
    # world-map window constructor (stock and every presenter): push -1 ; push 0x7f1f02 (its SEH frame)
    'map_window': (0x6b4cc0, bytes.fromhex('6aff68021f7f00')),
}
QUIT_RESUME = 0x6b4c6e           # mov edx,[ecx] ; call [edx+0x34] (end the world map with 16)
QUIT_DEFERRED = 0x6b4c73         # the callback's epilogue after that call (its value = the end's, 0 when refused)
OBSERVERS_CALL, OBSERVERS_RETURN = 0x4e0830, 0x509473             # object's observer walk ; pop ebx ; ret 8
MAP_WINDOW_RESUME = 0x6b4cc7     # the constructor after its first two pushes
PAUSE_RETURN = 0x4fc178          # the World update's stock early exit (pop edi ; pop esi ; pop ebx ; ret 0x10)
# Chained heads (jump or call to the current target): re-pointed, the old target is called or jumped to.
PUMP_SITE, PREV_PUMP = 0x705370, 0x1603792                      # main pump (jmp)
RECEIVE_SITE, PREV_RECEIVE = 0x632ed0, 0x16ab402                # chat receive (jmp)
UPDATE_SITE, PREV_UPDATE = 0x4fbf8e, 0x16ab4e4                  # World update after the stock pause test (jmp)
DEST_SITE, PREV_DEST = 0x6b6580, 0x16314dd                      # world-map destination selection, thiscall (path, mode)
VIEW_SITE, PREV_VIEW = 0x6ba780, 0x1621000                      # world-map view tick, thiscall, no arguments (jmp)
MODE_SITE, PREV_MODE = 0x471ad0, 0x16b4000                      # GameMain setMode, thiscall (mode), ret 4 (jmp)
MODE_EXIT = 15                   # setMode(15): tactical EXIT TO MAIN (Alt+X 0x4753bf, the game menu's 0x482458)
BANNER_SITE, BANNER_EVAL = 0x16320c1, 0x1632183                 # curtain frame: call banner_eval
TEXT_SITE, PREV_TEXT = 0x1632291, 0x16ce05a                     # draw_banner: call (no-contact) banner text
CALLS = {'banner': (BANNER_SITE, BANNER_EVAL), 'text': (TEXT_SITE, PREV_TEXT)}
JUMPS = {'pump': (PUMP_SITE, PREV_PUMP), 'receive': (RECEIVE_SITE, PREV_RECEIVE), 'update': (UPDATE_SITE, PREV_UPDATE),
         'dest': (DEST_SITE, PREV_DEST), 'view': (VIEW_SITE, PREV_VIEW), 'mode': (MODE_SITE, PREV_MODE)}
HOLD_LOAD, HOLD_QUIT = 1, 2      # owners of the world-map hold (P+364)
# M1 auto-pairing copy 0x1604000 (loss path only).
DONE, M1_LOSS = 0x160495e, 0x16058f7
# Latched-campaign copy 0x15ec000 labels (generator symbols; poc/alpha4/seamless-load/tools/page4.py).
CANCELED4, DONE4, NO4 = 0x15ec901, 0x15ec91f, 0x15ec916
WAIT_READY4 = 0x15ec7dd          # wait_menu after the departure condition (GameMain == 0, menu rebuilt, open co-op menu)
GUEST_CHAIN4, GUEST_ACCEPT4 = 0x1614353, 0x15ece4c
HOST_ALL_READY4 = 0x15ed156      # host_delivery after the departure digest comparison (all_ready, bind, Start)
RETIRE_TAIL4 = 0x15ed7d8         # retire_completed_entry generic tail (zero departure blocks, N, H; return 1)
READABLE, RELEASE, OPEN_MENU, CAPTION, SERIALIZE = 0x15a286e, 0xd0d1f2, 0xd0d000, 0xd1a4f5, 0x6347f0
CURTAIN = 0x1540000              # campaign_loading_curtain.DATA: +0x40 state, +0x44 raise tick, +0x7c repaint, +0xb0/+0xb4 card
LOAD_DISCOVERY_MS, ANSWER_MS, ARMED_MS, MENU_MS, LOBBY_CARD_MS, NOTICE_MS, QUIT_LATCH_MS, QUIT_WAIT_MS = (
    60000, 6000, 20000, 15000, 120000, 5000, 30000, 1500)
QUIT_SERIAL = 0x51554954         # serial word of QUIT and of its ACK
GUEST_ANSWERED_MS = 10000        # a Guest that ACKed a request waits this long for the Host's COMMIT
MAP_RECORD = maps.DATA           # world-map presenter record: +0 state (2 = its modal runs), +12 the modal window
BANNER_BUSY, BANNER_NO_ANSWER, BANNER_MAP_BUSY, BANNER_LOAD_BUSY = 4, 5, 6, 7   # 1-2 curtain, 3 no-contact notice
BANNER_MAP_SAVE = 8
# Checkpoint 3 (ML): kinds 20/21 (the refusal notices of package RN use 9-19).  In a co-op session the world-map routes never
# reach the stock single-player Load: a Host that cannot start the seamless Load (a cold-loaded map has no GameMain; a
# departure or reconnect in progress) is told how to load, a Guest that only the Host loads.
BANNER_MAP_UNAVAILABLE, BANNER_GUEST_LOAD = 20, 21
# Saves the automatic world-map checkpoints publish (campaign_map_checkpoint, campaign_mission_return_checkpoint): world-map
# saves, which only a Co-op Load from the main menu opens (the cold-map entry).  An in-session Load of one would re-host
# and START a tactical lobby that never starts (Checkpoint 2, c13n7: both games stayed on the curtain).
MAP_SAVE_PREFIXES = ('fotcoopauto-map-', 'fotcoopauto-return-')
MAP_SAVE_REFUSED = 464           # P word: in-session Loads of an automatic world-map save refused
MAP_KEY_LOADS = 468              # P word: world-map Ctrl+L chooser choices seen (Sol review of c13d, finding 1)
MAP_KEY_RESUME, MAP_KEY_STOCK = 0x6b68a9, 0x6b689b   # after the key route's end of the map ; its stock String assignment
MAP_LOAD_UNAVAILABLE = 472       # P word: world-map Load choices refused in a co-op session where no seamless Load can start
# A world-map save under the player's own name (Checkpoint 3, ML; c13n7, ml4: an in-session Load of one re-hosts, then the
# cold-map entry refuses the automatic reconnect on both games, which wait on "Starting the mission" for ever).  The save
# writer's header names the location; every place that is not a core location (the world map; random encounters, where co-op
# greys SAVE GAME) is the locale's saveLoad_nonCoreLocation, "Wastelands" in the English game the packages are built on.
NONCORE_LOCATION = 'Wastelands'
HEADER_READ = 1024               # bytes of the chosen save read for its header (four length-prefixed UTF-16 Strings)
HEADER_STRING_MAX = 150          # characters accepted for each of the three Strings before the location
# The banner is drawn from x = 250 of the 800-pixel screen: at most 54 characters (Hotfix 4's no-contact text) fit.
TEXT = {BANNER_BUSY: ' Load cancelled - the other player is busy ',
        BANNER_NO_ANSWER: ' Load cancelled - no answer from the other player ',
        BANNER_MAP_BUSY: ' Load cancelled - the world map is busy ',
        BANNER_LOAD_BUSY: ' Not now - a co-op Load is in progress ',
        BANNER_MAP_SAVE: ' World-map save - Exit to Main, then Load Campaign ',
        BANNER_MAP_UNAVAILABLE: ' Cannot load now - Exit to Main, then Load Campaign ',
        BANNER_GUEST_LOAD: ' Only the Host can load a co-op game '}

HOOK_SPANS = (tuple((site, len(data)) for site, data in PINS.values())
              + tuple((site, 5) for site, _ in JUMPS.values()) + tuple((site, 5) for site, _ in CALLS.values()))


def verify(raw):
    for name, (site, data) in PINS.items():
        at = offset(raw, site, len(data))
        if raw[at:at + len(data)] != data:
            raise ValueError(f'Exact {name} span required at {site:#x}')
    for name, (site, target) in JUMPS.items():
        if raw[offset(raw, site, 1)] != 0xe9 or hotfix.jump_target(raw, site) != target:
            raise ValueError(f'Exact chained {name} head required at {site:#x}')
    for name, (site, target) in CALLS.items():
        if raw[offset(raw, site, 1)] != 0xe8 or hotfix.jump_target(raw, site) != target:
            raise ValueError(f'Exact chained {name} call required at {site:#x}')
    state.verify_free(raw, P, STATE_SIZE)


def source():
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global pump,receive
.equ P,{P:#x}
.equ J,0x1581dc0
.equ H,0x1581d40
.equ N,0x1581c00
.equ C,0x1581800
.equ L,0xd1b000
.equ D,0xd0e000
.equ Q,0xd20000
.equ M,0x948000
.equ STORY,0xa45000
.equ CURTAIN,{CURTAIN:#x}
.equ MAGIC,0x31444c53
.equ OP_LOAD,1
.equ OP_ACK,2
.equ OP_REFUSE,3
.equ OP_QUIT,4
.equ OP_COMMIT,5
.equ OP_CANCEL,6
.equ A,{MAP_RECORD:#x}
.equ TICK,0x7fc14c
# P words: +0 S, +4 G, +8 chosen String, +12 Guest armed tick, +16 Guest World, +20 announce tick, +24 serial,
# +28..+40 menu counters at exit, +44 Load request epoch, +48 Host error, +52 Guest reason, +56 packets accepted,
# +60 packets rejected, +64 pump calls, +68 packets sent, +72 LOAD enabled, +76 Loads chosen, +80/+84 serializer argument,
# +88..+119 payload, +120 answer, +124 world-map Load, +128 retired, +132 chosen tick, +136 exit tick, +140 request tick,
# +144 prepared tick, +148 finished tick, +152 adopted tick, +156 Guest done tick, +160 world-map window,
# +164 J at exit, +168 J restored, +172 lobby tick, +176 lobby card opened, +180 Host notice kind, +184 notice tick,
# +188 QUIT received tick, +192 QUIT sent, +196 QUIT honoured, +200 button scratch, +204 discovery bound used,
# +208 re-entry guard, +212 Guest serial, +216 ACK tick, +220 Host done, +224 Host failed, +228 Guest done,
# +232 world-map Load callbacks, +236 ctor gate, +240 host delivery gate, +244 loss adopted, +248 guest delivery gate,
# +256 Host quit pending (tick), +260 its world-map window, +264 QUIT acknowledged, +268 its World, +272 deferred ends,
# +276 the window's vtable, +280 deferred ends refused (World or window changed), +284 ends without an ACK,
# +288 terminal capture records cleared for a Load.
# Commit (Sol review of c4): Host +292 COMMIT acknowledged, +296 its send tick, +300 COMMITs sent, +304 COMMIT timeouts,
# +308 CANCELs sent; Guest P+4 = 5 answered (awaiting COMMIT), +312 COMMITs taken, +316 CANCELs taken, +320 COMMITs
# ignored, +324 answers expired.  Ticks kept apart from presence: +336 Host QUIT tick (+256 is now 1 while pending),
# +340 Guest QUIT latch tick (+188 is now 1 while latched), +344/+348/+352 the latch's nonce and sequence; +356 the
# vtable of the world-map window a Load will close; +360 observer walks skipped for an object without a list.
# Sol review of c6: +368 quit latches dropped by CANCEL (Guest), +372 world-map windows constructed (generation), +376
# the generation a world-map Load closes, +380 the generation a QUIT closes, +384 deferred ends the window refused, +388
# the last request serial received (Guest), +392 GameMain at the tactical exit, +396 World updates held in the exit,
# +400 COMMITs refused (no longer ready), +404 late answers ignored (Host), +412 quit CANCELs sent.
# Sol review of c8: +364 the world-map hold's owner (1 a Load, 2 a pending EXIT TO MAIN), +408 holds taken, +428 holds
# released, +416 EXIT TO MAIN refused during a Load, +420 LOAD GAME refused during a Load or a pending EXIT TO MAIN
# (Host), +424 QUITs that disarmed an answered or armed Load (Guest).  Sol review of c9: +432 the held window, +436 its
# view, +440 the window's generation at the hold, +444 destination selections refused, +448 view ticks held, +452 holds
# released because their owner had ended.  Sol review of c10: +456 tactical EXIT TO MAIN refused during a Load.
# Neon review of c11: +460 destination selections refused on an unheld window while the Load owned the exit; Host errors
# 16 (a world map opened during a tactical Load's handshake, banner 6) and 17 (the co-op session was left in the lobby).
# Neon final review of cp3j: +476 Guest follow states (G = 2) cleared as the leftover of an abandoned follow (H2), +480 Guest Load
# requests refused because the mission's end is pending (M7, reason 12).

# ---------------- pump (every frame, all modes): Host and Guest state machines ----------------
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
 jmp {PREV_PUMP:#x}

poll:
 inc dword ptr [P+64]
 cmp dword ptr [P+208],0
 jne poll_ret
 mov dword ptr [P+208],1
 call quit_step
 call host_step
 call guest_step
 call hold_check
 mov dword ptr [P+208],0
poll_ret:
 ret

# eax=1: this game is the co-op Host of a latched campaign World with no other continuation.
eligible_core:
 xor eax,eax
 cmp dword ptr [M],1
 jne ec_ret
 cmp dword ptr [J+4],1
 jne ec_ret
 cmp dword ptr [J],1
 je ec_j
 cmp dword ptr [J],2
 jne ec_ret
ec_j:
 cmp dword ptr [J+120],0
 je ec_ret
 cmp dword ptr [J+128],0
 je ec_ret
 cmp dword ptr [J+504],0
 je ec_ret
 cmp dword ptr [0x1581b00],4
 je ec_ret
 cmp dword ptr [N],0
 jne ec_ret
 call capture_idle
 test eax,eax
 jz ec_ret
 xor eax,eax
 cmp dword ptr [H],0
 jne ec_ret
 cmp dword ptr [0x8bc384],0
 je ec_ret
 mov ecx,[0x8bc564]
 test ecx,ecx
 jz ec_ret
 # A co-op World (+0x7c9) whose mission end is not pending (+0x2d5, tail routine; Neon final review M7, Sol rc1 finding 2):
 # the same 9 bytes as "cmp byte ptr [ecx+0x7c9],1 ; jne ec_ret".  world_open answers in the flags like that cmp (ZF set =
 # open) and leaves EAX alone, so EAX is 0 at every refusal below, as before.
 call world_open
 jne ec_ret
 nop
 nop
 mov ecx,[D+16]
 cmp ecx,[J+8]
 jne ec_ret
 cmp dword ptr [STORY+88],1
 je ec_ret
 mov eax,1
ec_ret:
 ret
# The automatic capture record C (campaign_m1_auto_capture's page): 0 idle, 1-3 in flight, 4 done, 13 failed.  A done or
# failed record stays until the next mission starts (the existing reset at 0x1601601 clears it), so after every mission
# -> Bunker return C is 4.  Such a terminal record with nothing pending (C+0x24 = C+0x3c = 0, the existing reset's own
# conditions) does not stop a Load; one in flight does.  EAX = 1 idle; only EAX changes.
capture_idle:
 xor eax,eax
 cmp dword ptr [C],0
 je ci_yes
 cmp dword ptr [C],4
 je ci_terminal
 cmp dword ptr [C],13
 jne ci_ret
ci_terminal:
 cmp dword ptr [C+0x24],0
 jne ci_ret
 cmp dword ptr [C+0x3c],0
 jne ci_ret
ci_yes:
 mov eax,1
ci_ret:
 ret

# A cold Co-op Load starts with C = 0 (the player's menu episode resets 0x1581000..0x1581fff); the seamless Load keeps
# the continuing campaign's records, so it clears a terminal C itself, exactly as the existing reset does (0x1601637:
# release the String at C+0x80, zero 0xc0 dwords), and only where this game irrevocably leaves its World for the Load.
# Every register is kept (not the flags).
capture_clear:
 pushad
 cmp dword ptr [C],0
 je cc_done
 call capture_idle
 test eax,eax
 jz cc_done
 mov ecx,C+0x80
 call {RELEASE:#x}
 xor eax,eax
 mov edi,C
 mov ecx,0xc0
 cld
 rep stosd
 inc dword ptr [P+288]
cc_done:
 popad
 ret

# ECX = a world-map window: EAX = 1 while it is the map presenter's running modal (record A state 2 on exactly this
# window; the presenter sets state 3 when the modal returns) and readable over its whole object.  Sol review of c4,
# finding 3.  ECX and EDX kept.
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

# One owner of the world-map exit (Sol reviews of c8 and c9): a Load from its choice, or a pending EXIT TO MAIN from its
# QUIT, holds the map as the stock world-map QuickSave (6b5ee0) does while it writes: the window's busy flag +0x102
# (set natively only there, cleared only by the constructor) makes QuickSave, the window's keys (6b6657) and every
# close through vt+0x34 (predicate 6b6cc0: Enter 6b5cc0, EXIT TO MAIN) refuse; dest_gate refuses a destination
# selection (6b6580: markers, arrivals, encounters) on the held window before anything is written, and view_gate holds
# the window's view tick (6ba780), so travel pauses (as the stock pause byte view+0xff does under QuickSave and the menu)
# and no arrival or encounter fires meanwhile.  ECX = the presenter's live window (checked), EAX = the owner.  A window
# already busy is not held.  ECX kept.
map_hold:
 cmp byte ptr [ecx+0x102],0
 jne mh_ret
 mov byte ptr [ecx+0x102],1
 mov [P+364],eax
 mov [P+432],ecx
 mov eax,[ecx+0x1f1]
 mov [P+436],eax
 mov eax,[P+372]
 mov [P+440],eax
 inc dword ptr [P+408]
mh_ret:
 ret

# Release the hold of the given owner, only on the very window it holds while that still runs.  ECX kept, EAX clobbered.
map_release_load:
 mov eax,{HOLD_LOAD}
 jmp map_release
map_release_quit:
 mov eax,{HOLD_QUIT}
map_release:
 cmp [P+364],eax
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

# Every frame after the state machines: a hold whose owner has ended is released (never expected; a missed release
# would leave the map refusing every departure).
hold_check:
 cmp dword ptr [P+364],{HOLD_LOAD}
 jne hc_quit
 mov eax,[P]
 cmp eax,1
 je hc_ret
 cmp eax,2
 je hc_ret
 cmp eax,9
 je hc_ret
 cmp eax,3
 je hc_ret
 inc dword ptr [P+452]
 jmp map_release_load
hc_quit:
 cmp dword ptr [P+364],{HOLD_QUIT}
 jne hc_ret
 cmp dword ptr [P+256],0
 jne hc_ret
 inc dword ptr [P+452]
 jmp map_release_quit
hc_ret:
 ret

# EAX = 1 when this game's Client is still the session's live Client (a send never reaches a released one).
client_live:
 mov eax,[J+8]
 test eax,eax
 jz cl_no
 cmp eax,[D+16]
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
 cmp dword ptr [eax],0x824ec0
 jne cl_no
 mov eax,1
 ret
cl_no:
 xor eax,eax
 ret

eligible_idle:
 cmp dword ptr [P],0
 je eligible_core
 cmp dword ptr [P],13
 je eligible_core
 xor eax,eax
 ret

# Deferred end of the Host's world map after its confirmed EXIT TO MAIN: at the QUIT's ACK or after 1.5 s.
quit_step:
 cmp dword ptr [P+256],0
 je qs_ret
 cmp dword ptr [P+264],0
 jne qs_end
 call dword ptr [TICK]
 sub eax,[P+336]
 cmp eax,{QUIT_WAIT_MS}
 jb qs_ret
 inc dword ptr [P+284]
qs_end:
 mov dword ptr [P+256],0
 call map_release_quit
 cmp dword ptr [P],0
 je qs_owner
 cmp dword ptr [P],13
 jne qs_refused
qs_owner:
 mov eax,[0x8bc564]
 cmp eax,[P+268]
 jne qs_gone
 mov ecx,[P+260]
 call map_window_live
 test eax,eax
 jz qs_gone
 mov eax,[P+372]
 cmp eax,[P+380]
 jne qs_gone
 mov ecx,[P+260]
 mov eax,[ecx]
 cmp eax,[P+276]
 jne qs_gone
 call dword ptr [eax+0x30]
 test al,al
 jz qs_refused
 # Accepted: vt+0x34 now always ends the modal.
 mov ecx,[P+260]
 mov eax,[ecx]
 push 0x10
 call dword ptr [eax+0x34]
 inc dword ptr [P+272]
 ret
qs_refused:
 inc dword ptr [P+384]
 jmp qs_cancel
qs_gone:
 inc dword ptr [P+280]
# The world map did not end: while this game is still in the session, the Guest drops its quit latch.
qs_cancel:
 call client_live
 test eax,eax
 jz qs_ret
 mov eax,OP_CANCEL
 mov ebx,{QUIT_SERIAL:#x}
 xor edx,edx
 call send_packet
 inc dword ptr [P+412]
qs_ret:
 ret

host_step:
 call tactical_map_opened
 test eax,eax
 jnz hs_fail16
 mov eax,[P]
 cmp eax,1
 je hs_announce
 cmp eax,2
 je hs_wait_ack
 cmp eax,3
 je hs_exit
 cmp eax,4
 je hs_wait_menu
 cmp eax,5
 je hs_request
 cmp eax,7
 je hs_monitor
 cmp eax,8
 je hs_finish
 cmp eax,9
 je hs_wait_commit
 ret
hs_announce:
 call eligible_core
 test eax,eax
 jz hs_fail1
 mov dword ptr [P+120],0
 mov eax,OP_LOAD
 mov ebx,[P+24]
 xor edx,edx
 call send_packet
 call dword ptr [TICK]
 mov [P+20],eax
 mov dword ptr [P],2
 ret
hs_wait_ack:
 # The bound first: an answer is taken only within it (Sol review of c6, finding 2).
 call dword ptr [TICK]
 sub eax,[P+20]
 cmp eax,{ANSWER_MS}
 jae hs_fail3
 cmp dword ptr [P+120],OP_ACK
 je hs_acked
 cmp dword ptr [P+120],OP_REFUSE
 je hs_fail2
 ret
# The Guest's ACK only arms it after the Host commits: COMMIT, then leave on its ACK (Sol review of c4, finding 2: a
# Guest armed by its own ACK took an unrelated disconnect after the Host had cancelled for a Load).
hs_acked:
 call client_live
 test eax,eax
 jz hs_fail4
 mov dword ptr [P+292],0
 mov dword ptr [P+120],0
 mov eax,OP_COMMIT
 mov ebx,[P+24]
 xor edx,edx
 call send_packet
 inc dword ptr [P+300]
 call dword ptr [TICK]
 mov [P+216],eax
 mov [P+296],eax
 mov dword ptr [P],9
 ret
hs_wait_commit:
 call dword ptr [TICK]
 sub eax,[P+296]
 cmp eax,{ANSWER_MS}
 jb hwc_answer
 inc dword ptr [P+304]
 jmp hs_fail14
hwc_answer:
 cmp dword ptr [P+120],OP_REFUSE
 je hs_fail2
 cmp dword ptr [P+292],0
 jne hwc_go
 ret
hwc_go:
 mov dword ptr [P],3
 ret
hs_exit:
 # The COMMIT's bound once more at the exit itself (the Guest's 20 s arm started after it was sent).
 call dword ptr [TICK]
 sub eax,[P+296]
 cmp eax,{ANSWER_MS}
 jb hx_fresh
 inc dword ptr [P+304]
 jmp hs_fail14
hx_fresh:
 call eligible_core
 test eax,eax
 jz hs_fail4
 call client_live
 test eax,eax
 jz hs_fail4
 mov eax,[M+4]
 mov [P+28],eax
 mov eax,[M+8]
 mov [P+32],eax
 mov eax,[M+12]
 mov [P+36],eax
 mov eax,[M+16]
 mov [P+40],eax
 mov eax,[J]
 mov [P+164],eax
 call dword ptr [TICK]
 mov [P+136],eax
 cmp dword ptr [J],2
 jne hs_exit_tactical
 # Shared world map: exactly the world-map menu's EXIT TO MAIN (6b4c69: [esi+0x14]->vt+0x34(0x10)) on the window
 # map_load recorded.  The pending single-player load was never assigned.  Constructing WMainMenu here (the tactical
 # exit) crashed the Host (prototype t18: page fault 004e0848 reading the freed world map); GameMain->vt+0x34 was
 # refused by its own end check (t19).
 cmp dword ptr [P+124],1
 jne hs_fail5
 mov ecx,[P+160]
 call map_window_live
 test eax,eax
 jz hs_fail5
 # The very window the Load was chosen in (no later construction, even at the same address; Sol review of c6, 3).
 mov eax,[P+372]
 cmp eax,[P+376]
 jne hs_fail5
 mov ecx,[P+160]
 mov eax,[ecx]
 cmp eax,[P+356]
 jne hs_fail5
 cmp dword ptr [P+256],0
 jne hs_fail15
 call map_release_load
 mov ecx,[P+160]
 mov eax,[ecx]
 # Decided before it starts: 6c61f0 ends the modal only when the window's own predicate (vt+0x30, 0x6b6cc0:
 # [window+0x102] == 0) agrees, and then always (vt+0x38).  A refusal keeps this Host's World in state 3, so the Load is
 # cancelled with CANCEL and a banner (Sol review of c6, finding 1).
 call dword ptr [eax+0x30]
 test al,al
 jz hs_fail15
 mov dword ptr [P],4
 mov ecx,[P+160]
 mov eax,[ecx]
 push 0x10
 call dword ptr [eax+0x34]
 ret
hs_exit_tactical:
 # Exact native GameMenu exit branch 472b44..472b72 (as campaign_entry_load.begin); nothing refuses after the allocation.
 push 0x124
 call 0x6c4dd0
 add esp,4
 test eax,eax
 jz hs_fail5
 mov ecx,[0x8bc384]
 mov [P+392],ecx
 mov dword ptr [P],4
 push dword ptr [0x8bddb8]
 mov ecx,eax
 call 0x6bff50
 ret
hs_wait_menu:
 # Hotfix 4's world-map quit disarm cleared the departure-pending state 2 that this Load still needs.
 cmp dword ptr [P+124],1
 jne hwm_state
 cmp dword ptr [P+164],2
 jne hwm_state
 cmp dword ptr [J],0
 jne hwm_state
 mov dword ptr [J],2
 inc dword ptr [P+168]
hwm_state:
 call dword ptr [TICK]
 sub eax,[P+136]
 cmp eax,{MENU_MS}
 jae hs_fail12
 mov eax,[M+8]
 cmp eax,[P+32]
 jne hs_fail6
 mov eax,[M+12]
 cmp eax,[P+36]
 jne hs_fail6
 mov eax,[M+16]
 cmp eax,[P+40]
 jne hs_fail6
 cmp dword ptr [M],0
 jne hs_ret
 cmp dword ptr [0x8bc384],0
 jne hs_ret
 mov eax,[M+4]
 cmp eax,[P+28]
 jbe hs_ret
 mov eax,[M+24]
 test eax,eax
 jz hs_ret
 mov edx,0x124
 call {READABLE:#x}
 test eax,eax
 jz hs_ret
 mov ecx,[M+24]
 cmp dword ptr [ecx],0x82e060
 jne hs_ret
 # The exit is confirmed (GameMain gone, the main menu built): only now drop a finished capture record (Sol review of
 # c4, finding 1: a refused world-map close must leave it).
 call capture_clear
 mov dword ptr [P],5
 push 0
 call {OPEN_MENU:#x}
 ret
hs_request:
 cmp dword ptr [M],1
 jne hs_fail7
 cmp dword ptr [D],5
 jne hs_fail7
 cmp dword ptr [D+4],0
 jne hs_fail7
 mov eax,[P+32]
 inc eax
 cmp eax,[M+8]
 jne hs_fail7
 mov eax,[M+12]
 cmp eax,[P+36]
 jne hs_fail7
 mov eax,[M+16]
 cmp eax,[P+40]
 jne hs_fail7
 mov eax,[D+8]
 test eax,eax
 jz hs_fail7
 mov edx,0xfa
 call {READABLE:#x}
 test eax,eax
 jz hs_fail7
 mov eax,[D+8]
 cmp dword ptr [eax],0x807868
 jne hs_fail7
 cmp dword ptr [L],1
 je hs_fail8
 cmp dword ptr [L+8],-1
 je hs_fail8
 cmp dword ptr [P+8],0
 je hs_fail8
 mov eax,[D+8]
 mov [L+4],eax
 mov dword ptr [L],0
 mov ecx,D+52
 call {RELEASE:#x}
 mov eax,[P+8]
 mov [D+52],eax
 inc dword ptr [eax-12]
 mov [L+12],eax
 mov dword ptr [D+4],2
 inc dword ptr [L+8]
 mov eax,[L+8]
 mov [P+44],eax
 push L+20
 call dword ptr [0x7fc1a8]
 mov dword ptr [L+40],0
 inc dword ptr [L+44]
 mov dword ptr [L],1
 call dword ptr [TICK]
 mov [P+140],eax
 mov dword ptr [P+172],0
 mov dword ptr [P],7
 mov eax,offset preparing
 xor edx,edx
 call {CAPTION:#x}
 ret
hs_monitor:
 # Single Player, Multiplayer or Back on the main menu left the co-op session (for example after the curtain's Leave
 # card closed the lobby): nothing continues this Load (Neon review of c11, finding 2).
 cmp dword ptr [M],1
 jne hs_fail17
 cmp dword ptr [L],13
 je hs_fail9
 mov eax,[L+8]
 cmp eax,[P+44]
 jne hs_fail10
 cmp dword ptr [J],13
 je hs_fail11
 cmp dword ptr [L],3
 jne hm_lobby
 cmp dword ptr [P+144],0
 jne hm_lobby
 call dword ptr [TICK]
 mov [P+144],eax
hm_lobby:
 # The Host's room is open and no Guest has arrived (reconnect state 8, as Hotfix 4's "no contact" footer): after 120 s
 # in it, open the curtain's own Leave card once.  Leaving the lobby (a Guest arrived) re-arms the clock.
 cmp dword ptr [J],8
 je hm_in_lobby
 mov dword ptr [P+172],0
 ret
hm_in_lobby:
 call dword ptr [TICK]
 cmp dword ptr [P+172],0
 jne hm_waiting
 or eax,1
 mov [P+172],eax
 ret
hm_waiting:
 cmp dword ptr [P+176],0
 jne hs_ret
 sub eax,[P+172]
 cmp eax,{LOBBY_CARD_MS}
 jb hs_ret
 cmp dword ptr [CURTAIN+0x40],1
 je hm_card
 cmp dword ptr [CURTAIN+0x40],2
 jne hs_ret
hm_card:
 call dword ptr [TICK]
 mov [CURTAIN+0xb4],eax
 mov dword ptr [CURTAIN+0xb0],1
 mov dword ptr [CURTAIN+0x7c],1
 mov dword ptr [P+176],1
 ret
hs_finish:
 call dword ptr [TICK]
 mov [P+148],eax
 mov ecx,P+8
 call {RELEASE:#x}
 mov dword ptr [P],0
 inc dword ptr [P+220]
 ret
hs_fail1:
 mov dword ptr [P+48],1
 jmp hs_fail
hs_fail2:
 mov dword ptr [P+48],2
 mov dword ptr [P+180],{BANNER_BUSY}
 jmp hs_fail_notice
hs_fail3:
 mov dword ptr [P+48],3
 mov dword ptr [P+180],{BANNER_NO_ANSWER}
hs_fail_notice:
 call dword ptr [TICK]
 mov [P+184],eax
 jmp hs_fail
hs_fail4:
 mov dword ptr [P+48],4
 jmp hs_fail
hs_fail5:
 mov dword ptr [P+48],5
 jmp hs_fail
hs_fail6:
 mov dword ptr [P+48],6
 jmp hs_fail
hs_fail7:
 mov dword ptr [P+48],7
 jmp hs_fail
hs_fail8:
 mov dword ptr [P+48],8
 jmp hs_fail
hs_fail9:
 mov dword ptr [P+48],9
 jmp hs_fail
hs_fail10:
 mov dword ptr [P+48],10
 jmp hs_fail
hs_fail11:
 mov dword ptr [P+48],11
 jmp hs_fail
hs_fail12:
 mov dword ptr [P+48],12
 jmp hs_fail
hs_fail14:
 mov dword ptr [P+48],14
 mov dword ptr [P+180],{BANNER_NO_ANSWER}
 jmp hs_fail_notice
hs_fail15:
 mov dword ptr [P+48],15
 mov dword ptr [P+180],{BANNER_MAP_BUSY}
 jmp hs_fail_notice
hs_fail16:
 mov dword ptr [P+48],16
 mov dword ptr [P+180],{BANNER_MAP_BUSY}
 jmp hs_fail_notice
hs_fail17:
 mov dword ptr [P+48],17
 jmp hs_fail
hs_fail:
 call map_release_load
 # Before this game left its World (request sent, committing or about to leave) tell the Guest the Load is off.
 mov eax,[P]
 cmp eax,2
 je hf_cancel
 cmp eax,3
 je hf_cancel
 cmp eax,9
 jne hf_world
hf_cancel:
 call client_live
 test eax,eax
 jz hf_world
 mov eax,OP_CANCEL
 mov ebx,[P+24]
 xor edx,edx
 call send_packet
 inc dword ptr [P+308]
hf_world:
 # After this Load's own world-map exit, leave no departure pending (what the world-map quit disarm would have done).
 cmp dword ptr [P],4
 jb hf_release
 cmp dword ptr [P+124],1
 jne hf_release
 cmp dword ptr [J],2
 jne hf_release
 cmp dword ptr [J+4],1
 jne hf_release
 cmp dword ptr [0x8bc384],0
 jne hf_release
 mov dword ptr [J],0
hf_release:
 mov ecx,P+8
 call {RELEASE:#x}
 mov dword ptr [P],13
 inc dword ptr [P+224]
hs_ret:
 ret

guest_step:
 cmp dword ptr [P+4],5
 je gs_answered
 cmp dword ptr [P+4],1
 je gs_armed
 cmp dword ptr [P+4],2
 je gs_following
 cmp dword ptr [P+4],3
 je gs_done
 ret
gs_armed:
 call dword ptr [TICK]
 sub eax,[P+12]
 cmp eax,{ARMED_MS}
 jb gs_ret
 mov dword ptr [P+4],0
 mov dword ptr [P+52],100
 ret
gs_answered:
 call dword ptr [TICK]
 sub eax,[P+12]
 cmp eax,{GUEST_ANSWERED_MS}
 jb gs_ret
 mov dword ptr [P+4],0
 mov dword ptr [P+52],101
 inc dword ptr [P+324]
 ret
gs_following:
 # Same 20 bytes as before (later labels are pinned by other layers); the lifecycle is at the end of the page (Neon final
 # review H2): jmp rel32 ; 15 nops.
 .byte 0xe9
 .long gs_follow_life - . - 4
 .fill 15,1,0x90
gs_done:
 call dword ptr [TICK]
 mov [P+156],eax
 mov dword ptr [P+4],0
 inc dword ptr [P+228]
gs_ret:
 ret

# EAX = operation, EBX = serial, EDX = reason.  Payload = packet+16 (32 bytes, 16 UTF-16 units).
send_packet:
 mov dword ptr [P+88],MAGIC
 mov [P+92],eax
 mov eax,[J+40]
 mov [P+96],eax
 mov eax,[J+44]
 mov [P+100],eax
 mov eax,[J+16]
 mov [P+104],eax
 mov [P+108],ebx
 mov [P+112],edx
 mov dword ptr [P+116],0
 mov dword ptr [P+80],P+88
 mov dword ptr [P+84],16
 inc dword ptr [P+68]
 push 0
 push 0
 push P+80
 mov ecx,[J+8]
 call {SERIALIZE:#x}
 ret

# eax=1 when this Guest can follow a Host Load now; edx = refusal reason otherwise.
guest_can_follow:
 mov edx,4
 cmp dword ptr [P+4],0
 je guest_ready
 cmp dword ptr [P+4],13
 je guest_ready
 xor eax,eax
 ret
# eax=1 when this Guest's World can follow a Host Load now: at the request and again at its COMMIT (Sol review of c6,
# finding 2); edx = refusal reason otherwise.
guest_ready:
 # The Host's EXIT TO MAIN is latched (within the latch's 30 s): that is the exit's owner (Sol review of c8, finding 1).
 cmp dword ptr [P+188],0
 je gr_unlatched
 call dword ptr [TICK]
 sub eax,[P+340]
 mov edx,11
 cmp eax,{QUIT_LATCH_MS}
 jb gcf_no
gr_unlatched:
 mov edx,1
 cmp dword ptr [M],1
 jne gcf_no
 mov edx,2
 cmp dword ptr [J+4],2
 jne gcf_no
 mov edx,3
 cmp dword ptr [J],1
 je gcf_idle
 cmp dword ptr [J],2
 jne gcf_no
gcf_idle:
 mov edx,8
 cmp dword ptr [J+504],0
 je gcf_no
 cmp dword ptr [0x1581b00],4
 je gcf_no
 mov edx,5
 cmp dword ptr [N],0
 jne gcf_no
 call capture_idle
 test eax,eax
 jz gcf_no
 mov edx,6
 cmp dword ptr [0x8bc384],0
 je gcf_no
 mov eax,[0x8bc564]
 test eax,eax
 jz gcf_no
 # A co-op World whose mission end is not pending (+0x2d5; Neon final review M7); the same 9 bytes as "cmp byte ptr
 # [eax+0x7c9],1 ; jne gcf_no".  EDX = 6 (no co-op World) or 12 (the mission's end is pending) when it refuses.
 call guest_world_open
 test eax,eax
 jz gcf_no
 mov edx,7
 mov eax,[D+16]
 cmp eax,[J+8]
 jne gcf_no
 # A shared blocking interaction (the shared page's paused flag) refuses; in a tactical World so does any native pause
 # of this Guest's World (its menu or a modal: the counter rests at -1).  On the world map the Host's own menu pauses
 # both games, so the counter rule applies to a tactical World only.
 mov edx,9
 cmp dword ptr [STORY+88],1
 je gcf_no
 cmp dword ptr [J],1
 jne gcf_counter_done
 mov edx,10
 mov eax,[0x8bc564]
 cmp dword ptr [eax+0x2db],0
 jge gcf_no
gcf_counter_done:
 xor edx,edx
 mov eax,1
 ret
gcf_no:
 xor eax,eax
 ret

# ---------------- chat receive head (thiscall: ECX = Client, args packet, x; ret 8) ----------------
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
 cmp dword ptr [J+4],2
 je rx_guest
 cmp dword ptr [P+256],0
 je rx_host_load
 cmp dword ptr [esi+20],OP_ACK
 jne rx_host_load
 cmp dword ptr [esi+36],{QUIT_SERIAL:#x}
 jne rx_host_load
 mov dword ptr [P+264],1
 inc dword ptr [P+56]
 jmp rx_consumed
rx_host_load:
 cmp dword ptr [P],9
 je rx_commit_ack
 cmp dword ptr [P],2
 jne rx_consumed
 mov eax,[esi+36]
 cmp eax,[P+24]
 jne rx_consumed
 mov eax,[esi+20]
 cmp eax,OP_ACK
 je rx_answer
 cmp eax,OP_REFUSE
 jne rx_consumed
rx_answer:
 # Taken only within the Host's own bound, checked at receipt too (Sol review of c6, finding 2).
 call dword ptr [TICK]
 sub eax,[P+20]
 cmp eax,{ANSWER_MS}
 jae rx_late
 mov eax,[esi+20]
 mov [P+120],eax
 mov eax,[esi+40]
 mov [P+52],eax
 inc dword ptr [P+56]
 jmp rx_consumed
rx_late:
 inc dword ptr [P+404]
 jmp rx_consumed
rx_commit_ack:
 mov eax,[esi+36]
 cmp eax,[P+24]
 jne rx_consumed
 call dword ptr [TICK]
 sub eax,[P+296]
 cmp eax,{ANSWER_MS}
 jae rx_late
 cmp dword ptr [esi+20],OP_REFUSE
 je rx_commit_refused
 cmp dword ptr [esi+20],OP_ACK
 jne rx_consumed
 cmp dword ptr [esi+40],OP_COMMIT
 jne rx_consumed
 mov dword ptr [P+292],1
 inc dword ptr [P+56]
 jmp rx_consumed
rx_commit_refused:
 mov dword ptr [P+120],OP_REFUSE
 mov eax,[esi+40]
 mov [P+52],eax
 inc dword ptr [P+56]
 jmp rx_consumed
rx_guest:
 cmp dword ptr [esi+20],OP_QUIT
 je rx_quit
 cmp dword ptr [esi+20],OP_COMMIT
 je rx_commit
 cmp dword ptr [esi+20],OP_CANCEL
 je rx_cancel
 cmp dword ptr [esi+20],OP_LOAD
 jne rx_consumed
 inc dword ptr [P+56]
 # The accepted request's serial is kept until it ends: a second request only gets its own answer (Sol review of c6).
 mov eax,[esi+36]
 mov [P+388],eax
 call guest_can_follow
 test eax,eax
 jz rx_refuse
 mov eax,[P+388]
 mov [P+212],eax
 mov dword ptr [P+4],5
 call dword ptr [TICK]
 mov [P+12],eax
 mov eax,[0x8bc564]
 mov [P+16],eax
 mov eax,OP_ACK
 xor edx,edx
 mov ebx,[P+212]
 call send_packet
 jmp rx_consumed
# The Host's COMMIT of the request this Guest answered, in the same World: only now a loss is this Load's.
rx_commit:
 inc dword ptr [P+56]
 cmp dword ptr [P+4],5
 jne rx_commit_no
 mov eax,[esi+36]
 cmp eax,[P+212]
 jne rx_commit_no
 mov eax,[0x8bc564]
 cmp eax,[P+16]
 jne rx_commit_no
 # Still the current answer (its 10 s bound, checked here too) and still able to follow (Sol review of c6, finding 2).
 call dword ptr [TICK]
 sub eax,[P+12]
 cmp eax,{GUEST_ANSWERED_MS}
 jae rx_commit_expired
 call guest_ready
 test eax,eax
 jz rx_commit_refuse
 mov dword ptr [P+4],1
 call dword ptr [TICK]
 mov [P+12],eax
 inc dword ptr [P+312]
 mov eax,OP_ACK
 mov ebx,[P+212]
 mov edx,OP_COMMIT
 call send_packet
 jmp rx_consumed
rx_commit_no:
 inc dword ptr [P+320]
 jmp rx_consumed
rx_commit_expired:
 mov dword ptr [P+4],0
 mov dword ptr [P+52],101
 inc dword ptr [P+324]
 jmp rx_consumed
rx_commit_refuse:
 mov dword ptr [P+4],0
 mov [P+52],edx
 inc dword ptr [P+400]
 mov eax,OP_REFUSE
 mov ebx,[P+212]
 call send_packet
 jmp rx_consumed
# QUIT: the Host's confirmed world-map exit; latched for this session and acknowledged.  A CANCEL with the quit serial
# (the Host's close was refused, or its window went or was rebuilt, while it is still in the session) drops the latch
# (Sol review of c6, finding 3).
rx_quit:
 inc dword ptr [P+56]
 # The Host sends QUIT only while no Load of its own runs: an answered or armed Load is over (Sol review of c8, 1).
 cmp dword ptr [P+4],1
 je rxq_disarm
 cmp dword ptr [P+4],5
 jne rxq_latch
rxq_disarm:
 mov dword ptr [P+4],0
 mov dword ptr [P+52],103
 inc dword ptr [P+424]
rxq_latch:
 call dword ptr [TICK]
 mov [P+340],eax
 mov dword ptr [P+188],1
 mov eax,[J+40]
 mov [P+344],eax
 mov eax,[J+44]
 mov [P+348],eax
 mov eax,[J+16]
 mov [P+352],eax
 mov eax,OP_ACK
 mov ebx,[esi+36]
 xor edx,edx
 call send_packet
 jmp rx_consumed
rx_cancel:
 inc dword ptr [P+56]
 mov eax,[esi+36]
 cmp eax,{QUIT_SERIAL:#x}
 je rx_quit_cancel
 cmp eax,[P+212]
 jne rx_consumed
 cmp dword ptr [P+4],1
 je rx_cancel_take
 cmp dword ptr [P+4],5
 jne rx_consumed
rx_cancel_take:
 mov dword ptr [P+4],0
 mov dword ptr [P+52],102
 inc dword ptr [P+316]
 jmp rx_consumed
rx_quit_cancel:
 mov dword ptr [P+188],0
 inc dword ptr [P+368]
 jmp rx_consumed
rx_refuse:
 mov [P+52],edx
 mov eax,OP_REFUSE
 mov ebx,[P+388]
 call send_packet
 jmp rx_consumed
rx_rejected:
 inc dword ptr [P+60]
rx_consumed:
 popad
 popfd
 ret 8
rx_prior:
 popad
 popfd
 jmp {PREV_RECEIVE:#x}

# ---------------- Host world-map quit notice ----------------
# In place of "mov ecx,[esi+0x14] ; push 0x10" in the world-map menu's EXIT TO MAIN, reached only after its stock
# confirmation returned YES (esi = the WWorldMenu).  Not ours: the original instructions, every register and flag kept.
# Ours: QUIT sent, the end deferred to quit_step, the callback returns 0 (a refused close).  A second YES while the end
# is pending only returns.
quit_gate:
 pushfd
 pushad
 cmp dword ptr [M],1
 jne qg_done
 cmp dword ptr [J+4],1
 jne qg_done
 cmp dword ptr [J+504],0
 je qg_done
 cmp dword ptr [0x1581b00],4
 je qg_done
 # One owner of the world-map exit: while a Load of this Host runs, its EXIT TO MAIN does nothing (the callback returns
 # 0, a refused close; nothing is sent) and says why (Sol review of c8, finding 1).
 call load_running
 test eax,eax
 jz qg_idle
 inc dword ptr [P+416]
 jmp qg_deferred
qg_idle:
 mov eax,[J+8]
 test eax,eax
 jz qg_done
 cmp eax,[D+16]
 jne qg_done
 mov edx,0x10
 call {READABLE:#x}
 test eax,eax
 jz qg_done
 mov eax,[J+8]
 cmp dword ptr [eax],0x824ec0
 jne qg_done
 cmp dword ptr [P+256],0
 jne qg_deferred
 mov ecx,[esi+0x14]
 call map_window_live
 test eax,eax
 jz qg_done
 # A close the window itself refuses now stays the stock refusal: nothing is sent.
 mov ecx,[esi+0x14]
 mov eax,[ecx]
 call dword ptr [eax+0x30]
 test al,al
 jz qg_done
 mov eax,OP_QUIT
 mov ebx,{QUIT_SERIAL:#x}
 xor edx,edx
 call send_packet
 inc dword ptr [P+192]
 mov eax,[esi+0x14]
 mov [P+260],eax
 mov eax,[eax]
 mov [P+276],eax
 mov eax,[0x8bc564]
 mov [P+268],eax
 mov eax,[P+372]
 mov [P+380],eax
 mov dword ptr [P+264],0
 call dword ptr [TICK]
 mov [P+336],eax
 mov dword ptr [P+256],1
 # The pending end owns the map until quit_step resolves it (Sol review of c9, finding 2).
 mov ecx,[esi+0x14]
 mov eax,{HOLD_QUIT}
 call map_hold
qg_deferred:
 popad
 popfd
 xor eax,eax
 jmp {QUIT_DEFERRED:#x}
qg_done:
 popad
 popfd
 mov ecx,[esi+0x14]
 push 0x10
 jmp {QUIT_RESUME:#x}

# ---------------- Host notice banner (the curtain's top banner; the evaluator is Guest-only, so Host kinds are new) ----
banner_kind:
 call {BANNER_EVAL:#x}
 test eax,eax
 jnz bk_ret
 cmp dword ptr [P+180],0
 je bk_ret
 cmp dword ptr [M],1
 jne bk_ret
 cmp dword ptr [J+4],1
 je bk_role
 cmp dword ptr [P+180],{BANNER_GUEST_LOAD}
 jne bk_ret
bk_role:
 call dword ptr [TICK]
 sub eax,[P+184]
 cmp eax,{NOTICE_MS}
 jae bk_expired
 mov eax,[P+180]
 ret
bk_expired:
 mov dword ptr [P+180],0
 xor eax,eax
bk_ret:
 ret
# EAX = banner string (draw_banner's frame: [ebp+16] = kind); the stock code that follows replaces it only for kind 2.
banner_text:
 call {PREV_TEXT:#x}
 cmp dword ptr [ebp+16],{BANNER_BUSY}
 jne bt_other
 mov eax,offset s_busy
 ret
bt_other:
 cmp dword ptr [ebp+16],{BANNER_NO_ANSWER}
 jne bt_map
 mov eax,offset s_no_answer
 ret
bt_map:
 cmp dword ptr [ebp+16],{BANNER_MAP_BUSY}
 jne bt_load
 mov eax,offset s_map_busy
 ret
bt_load:
 cmp dword ptr [ebp+16],{BANNER_LOAD_BUSY}
 jne bt_map_save
 mov eax,offset s_load_busy
 ret
bt_map_save:
 cmp dword ptr [ebp+16],{BANNER_MAP_SAVE}
 jne bt_unavailable
 mov eax,offset s_map_save
 ret
bt_unavailable:
 cmp dword ptr [ebp+16],{BANNER_MAP_UNAVAILABLE}
 jne bt_guest_load
 mov eax,offset s_map_unavailable
 ret
bt_guest_load:
 cmp dword ptr [ebp+16],{BANNER_GUEST_LOAD}
 jne bt_ret
 mov eax,offset s_guest_load
bt_ret:
 ret

# ---------------- discovery bound: in place of "sub eax,[J+212] ; cmp eax,120000"; flags as that compare ----------
discovery_bound:
 sub eax,[J+212]
 cmp dword ptr [P+4],2
 je db_load
 cmp eax,120000
 ret
db_load:
 mov dword ptr [P+204],1
 cmp eax,{LOAD_DISCOVERY_MS}
 ret

# ---------------- Host trigger ----------------
# WGameMenu ctor 481bdd: keep LOAD GAME enabled for an eligible co-op Host.
button_gate:
 pushfd
 pushad
 call eligible_idle
 mov [P+200],eax
 popad
 popfd
 cmp dword ptr [P+200],1
 je button_enabled
 mov eax,[0x8bc564]
 jmp 0x481be2
button_enabled:
 inc dword ptr [P+72]
 jmp 0x481bf5

# EBX = address of the chooser's String (its reference already taken by the stock code, released after 482400).
# EAX = 1 when the chosen String (EBX = &String: UTF-16 characters at [EBX], their count at [[EBX]-8], natively
# "user/save/<name>.sav") names a world-map save: a save of the automatic world-map checkpoints (the file name, after the
# last '/', '\\' or ':', starts with one of MAP_SAVE_PREFIXES, letters compared without case), or any save whose header
# names the non-core location (map_header_choice).  Longer than 260 characters: no.  Only EAX and the flags change.
map_save_choice:
 push ebx
 push ecx
 push edx
 push esi
 push edi
 xor eax,eax
 mov esi,[ebx]
 test esi,esi
 jz msc_ret
 mov ecx,[esi-8]
 cmp ecx,260
 ja msc_ret
 mov edi,esi
 xor edx,edx
msc_scan:
 cmp edx,ecx
 jae msc_named
 movzx eax,word ptr [esi+edx*2]
 cmp eax,0x2f
 je msc_sep
 cmp eax,0x5c
 je msc_sep
 cmp eax,0x3a
 jne msc_next
msc_sep:
 lea edi,[esi+edx*2+2]
msc_next:
 inc edx
 jmp msc_scan
msc_named:
 lea ecx,[esi+ecx*2]
 sub ecx,edi
 shr ecx,1
 mov ebx,offset mp_prefix0
 call msc_prefix
 test eax,eax
 jnz msc_ret
 mov ebx,offset mp_prefix1
 call msc_prefix
 test eax,eax
 jnz msc_ret
 mov ebx,[esp+16]
 call map_header_choice
msc_ret:
 pop edi
 pop esi
 pop edx
 pop ecx
 pop ebx
 ret
# EAX = 1 when the ECX UTF-16 characters at EDI start with the lower-case ASCII prefix at EBX (A-Z of the name match
# a-z).  ESI and EDX change.
msc_prefix:
 xor edx,edx
msp_loop:
 movzx eax,byte ptr [ebx+edx]
 test eax,eax
 jz msp_yes
 cmp edx,ecx
 jae msp_no
 movzx esi,word ptr [edi+edx*2]
 cmp esi,0x41
 jb msp_cmp
 cmp esi,0x5a
 ja msp_cmp
 or esi,0x20
msp_cmp:
 cmp eax,esi
 jne msp_no
 inc edx
 jmp msp_loop
msp_yes:
 mov eax,1
 ret
msp_no:
 xor eax,eax
 ret
# EAX = 1 when the save the chosen String names (EBX = &String, "user/save/<name>.sav" relative to the game's core folder)
# has the writer's header of a non-core location: "<saveh>" 0, "2" 0, 1, three length-prefixed UTF-16 Strings (word count
# with bit 31 set, at most HEADER_STRING_MAX each), then the location String, exactly NONCORE_LOCATION.  The path is
# converted as the game's own ANSI file access converts it (CP_ACP); the first HEADER_READ bytes are read through the
# game's imports (CreateFileA, ReadFile, CloseHandle), shared for reading and writing.  Anything else (no file, a short or
# different header): 0.  Only EAX and the flags change.
map_header_choice:
 push ebx
 push ecx
 push edx
 push esi
 push edi
 push ebp
 mov ebp,esp
 sub esp,{528 + HEADER_READ + 16}
 and esp,-16
 xor edi,edi
 mov esi,[ebx]
 test esi,esi
 jz mhc_ret
 mov ecx,[esi-8]
 test ecx,ecx
 jz mhc_ret
 cmp ecx,260
 ja mhc_ret
 mov dword ptr [esp],0x65726f63
 mov byte ptr [esp+4],0x2f
 push 0
 push 0
 push 520
 lea eax,[esp+12+5]
 push eax
 push ecx
 push esi
 push 0
 push 0
 call dword ptr [0x7fc104]
 test eax,eax
 jle mhc_ret
 cmp eax,520
 jae mhc_ret
 mov byte ptr [esp+5+eax],0
 push 0
 push 0x80
 push 3
 push 0
 push 3
 push 0x80000000
 lea eax,[esp+24]
 push eax
 call dword ptr [0x7fc118]
 cmp eax,-1
 je mhc_ret
 mov ebx,eax
 mov dword ptr [esp+{528 + HEADER_READ}],0
 push 0
 lea eax,[esp+4+{528 + HEADER_READ}]
 push eax
 push {HEADER_READ}
 lea eax,[esp+12+528]
 push eax
 push ebx
 call dword ptr [0x7fc0e4]
 mov esi,eax
 push ebx
 call dword ptr [0x7fc178]
 test esi,esi
 jz mhc_ret
 lea esi,[esp+528]
 mov ecx,[esp+{528 + HEADER_READ}]
 cmp ecx,{HEADER_READ}
 ja mhc_ret
 cmp ecx,15
 jb mhc_ret
 cmp dword ptr [esi],0x7661733c
 jne mhc_ret
 cmp dword ptr [esi+4],0x003e6865
 jne mhc_ret
 cmp word ptr [esi+8],0x0032
 jne mhc_ret
 cmp byte ptr [esi+10],1
 jne mhc_ret
 mov edx,11
 mov ebx,3
mhc_skip:
 lea eax,[edx+4]
 cmp eax,ecx
 ja mhc_ret
 mov eax,[esi+edx]
 btr eax,31
 jnc mhc_ret
 cmp eax,{HEADER_STRING_MAX}
 ja mhc_ret
 lea edx,[edx+eax*2+4]
 dec ebx
 jnz mhc_skip
 lea eax,[edx+{4 + 2 * len(NONCORE_LOCATION)}]
 cmp eax,ecx
 ja mhc_ret
 cmp dword ptr [esi+edx],{0x80000000 | len(NONCORE_LOCATION):#x}
 jne mhc_ret
 lea esi,[esi+edx+4]
 xor eax,eax
mhc_compare:
 movzx edx,word ptr [esi+eax*2]
 cmp dx,word ptr [noncore_location+eax*2]
 jne mhc_ret
 inc eax
 cmp eax,{len(NONCORE_LOCATION)}
 jb mhc_compare
 mov edi,1
mhc_ret:
 mov eax,edi
 mov esp,ebp
 pop ebp
 pop edi
 pop esi
 pop edx
 pop ecx
 pop ebx
 ret
# A world-map Load choice in a co-op session where no seamless Load can start: no Load, no stock Load; the banner tells a
# Host how to load and a Guest that only the Host loads.
map_load_unavailable:
 inc dword ptr [P+{MAP_LOAD_UNAVAILABLE}]
 mov eax,{BANNER_MAP_UNAVAILABLE}
 cmp dword ptr [J+4],1
 je mlu_kind
 mov eax,{BANNER_GUEST_LOAD}
mlu_kind:
 mov [P+180],eax
 call dword ptr [TICK]
 mov [P+184],eax
 ret
# The refusal: no Load, no stock Load; the Host's top banner says how to open the save.
map_save_refused:
 inc dword ptr [P+{MAP_SAVE_REFUSED}]
 mov dword ptr [P+180],{BANNER_MAP_SAVE}
 call dword ptr [TICK]
 mov [P+184],eax
 ret

take_choice:
 mov ecx,P+8
 call {RELEASE:#x}
 mov eax,[ebx]
 test eax,eax
 jz tc_no
 mov [P+8],eax
 inc dword ptr [eax-12]
 mov dword ptr [P+48],0
 mov dword ptr [P+52],0
 mov dword ptr [P+120],0
 mov dword ptr [P+144],0
 mov dword ptr [P+168],0
 mov dword ptr [P+176],0
 mov dword ptr [P+180],0
 inc dword ptr [P+24]
 inc dword ptr [P+76]
 call dword ptr [TICK]
 mov [P+132],eax
 mov dword ptr [P],1
 mov eax,1
 ret
tc_no:
 xor eax,eax
 ret

# EAX = 1 when a Load of this Host is running (states other than idle 0 and failed 13); it then owns the exit and a
# second LOAD GAME or EXIT TO MAIN only shows the banner (Sol review of c8, finding 1).
load_running:
 xor eax,eax
 cmp dword ptr [M],1
 jne lr_ret
 cmp dword ptr [P],0
 je lr_ret
 cmp dword ptr [P],13
 je lr_ret
 mov dword ptr [P+180],{BANNER_LOAD_BUSY}
 call dword ptr [TICK]
 mov [P+184],eax
 mov eax,1
lr_ret:
 ret

# EAX = 1 while this Host's Load owns the exit before leaving its World (states 1, 2, 9, 3) in a co-op session: then no
# world map may start a departure, held or not (Neon review of c11, finding 3).  Flags clobbered, other registers kept.
load_owns_exit:
 xor eax,eax
 cmp dword ptr [M],1
 jne loe_ret
 cmp dword ptr [P],1
 je loe_yes
 cmp dword ptr [P],2
 je loe_yes
 cmp dword ptr [P],9
 je loe_yes
 cmp dword ptr [P],3
 jne loe_ret
loe_yes:
 mov eax,1
loe_ret:
 ret

# EAX = 1 when a tactical Load owns the exit and a world-map window was built since its choice: its World has handed
# over to the world map (a Bunker or encounter exit), so the tactical exit can no longer run.  EDX clobbered.
tactical_map_opened:
 call load_owns_exit
 test eax,eax
 jz tmo_ret
 xor eax,eax
 cmp dword ptr [P+124],0
 jne tmo_ret
 mov edx,[P+372]
 cmp edx,[P+376]
 je tmo_ret
 mov eax,1
tmo_ret:
 ret

# Tactical LOAD GAME after the chooser returned OK (EAX = &String).
game_load:
 pushfd
 pushad
 mov ebx,eax
 call load_running
 test eax,eax
 jnz gl_running
 call eligible_idle
 test eax,eax
 jz gl_original
 call map_save_choice
 test eax,eax
 jnz gl_map_save
 call take_choice
 test eax,eax
 jz gl_original
 mov dword ptr [P+124],0
 # The world-map generation at the choice: a map opened later (a Bunker or encounter exit during the handshake) ends
 # this Load before its exit (Neon review of c11, finding 3).
 mov ecx,[P+372]
 mov [P+376],ecx
 popad
 popfd
 jmp 0x482400
gl_running:
 inc dword ptr [P+420]
 popad
 popfd
 jmp 0x482400
gl_map_save:
 call map_save_refused
 popad
 popfd
 jmp 0x482400
gl_original:
 # Same 12 bytes as before (popad, popfd, mov ecx,0x8bddb4, jmp 0x4823e5): the decision is gl_decide at the end of the page, so
 # that no later label moves (departure_notice pins map_load).
 .byte 0xe9
 .long gl_decide - . - 4
 .fill 7,1,0x90

# World-map LOAD after the chooser returned OK (EAX = &String).
map_load:
 pushfd
 pushad
 mov ebx,eax
 inc dword ptr [P+232]
 call load_running
 test eax,eax
 jnz ml_refused
 # One owner of the world-map exit: no Load while this Host's EXIT TO MAIN is pending, not even the stock one (Sol
 # reviews of c8, finding 1, and c9, finding 2).
 cmp dword ptr [P+256],0
 jne ml_quit_pending
 # A world-map save is refused in every co-op session, before eligibility: a cold-loaded map's Host is not eligible (no
 # GameMain) and would otherwise reach the stock Load (Sol review of c14, finding 2).  Only the Host loads: a Guest's
 # choice is refused at once (Checkpoint 3, ML).
 cmp dword ptr [M],1
 jne ml_eligible
 cmp dword ptr [J+4],1
 jne ml_unavailable
 call map_save_choice
 test eax,eax
 jnz ml_map_save
ml_eligible:
 call eligible_idle
 test eax,eax
 jz ml_fallback
 # Saved ESI (pushad frame [esp+4]) = the WWorldMenu, its callback's this (stock 6b4aab/6b4c69 use [esi+0x14]):
 # its parent window, the map presenter's live modal, is closed later for the exit; keep it and its vtable.
 mov eax,[esp+4]
 mov ecx,[eax+0x14]
 call map_window_live
 test eax,eax
 jz ml_fallback
 call take_choice
 test eax,eax
 jz ml_fallback
 mov eax,[esp+4]
 mov eax,[eax+0x14]
 mov [P+160],eax
 mov ecx,[eax]
 mov [P+356],ecx
 mov ecx,[P+372]
 mov [P+376],ecx
 mov dword ptr [P+124],1
 # The Load owns the map exit until it closes the window or fails (map_hold; Sol reviews of c8 and c9).  A window
 # already busy is not held; the exit refuses it in state 3 (error 15).
 mov ecx,[P+160]
 mov eax,{HOLD_LOAD}
 call map_hold
 popad
 popfd
 jmp 0x6b4b08
ml_quit_pending:
 mov dword ptr [P+180],{BANNER_MAP_BUSY}
 call dword ptr [TICK]
 mov [P+184],eax
ml_refused:
 inc dword ptr [P+420]
 popad
 popfd
 jmp 0x6b4b08
ml_map_save:
 call map_save_refused
 popad
 popfd
 jmp 0x6b4b08
# In a co-op session no seamless Load can start here: never the stock single-player Load, which left the Guest searching
# for a room (c13d notes; Checkpoint 3, ML); the banner says how to load.  Single player keeps the stock Load.
ml_fallback:
 cmp dword ptr [M],1
 jne ml_original
ml_unavailable:
 call map_load_unavailable
 popad
 popfd
 jmp 0x6b4b08
ml_original:
 popad
 popfd
 mov ecx,0x8bddb4
 jmp 0x6b4aea

# World-map Ctrl+L: the same chooser as the menu's LOAD GAME, after OK (Sol review of c13d, finding 1: it bypassed the
# automatic-save refusal and the co-op Load).  ECX = &String, also pushed for the stock assignment that follows; ESI =
# the world-map window itself (the stock then ends it with its own vt+0x34(16); the menu's map_load reaches the same
# window as [menu+0x14]).  The menu's decisions in the menu's order: a running Load or a pending EXIT TO MAIN refuses with
# the banner, a world-map save is refused with the banner in any co-op session, an eligible Host with the presenter's live
# modal starts the seamless Load and holds the map, every other co-op choice is refused with the unavailable banner (a Guest:
# only the Host loads); only outside a co-op session is it the stock code.  A refusal or a started Load drops the
# pushed argument and resumes after the stock end of the map (MAP_KEY_RESUME), which releases the String as before.
map_key_load:
 pushfd
 pushad
 mov ebx,ecx
 inc dword ptr [P+{MAP_KEY_LOADS}]
 call load_running
 test eax,eax
 jnz mk_refused
 cmp dword ptr [P+256],0
 jne mk_quit_pending
 cmp dword ptr [M],1
 jne mk_eligible
 cmp dword ptr [J+4],1
 jne mk_unavailable
 call map_save_choice
 test eax,eax
 jnz mk_map_save
mk_eligible:
 call eligible_idle
 test eax,eax
 jz mk_fallback
 mov ecx,[esp+4]
 call map_window_live
 test eax,eax
 jz mk_fallback
 call take_choice
 test eax,eax
 jz mk_fallback
 mov eax,[esp+4]
 mov [P+160],eax
 mov ecx,[eax]
 mov [P+356],ecx
 mov ecx,[P+372]
 mov [P+376],ecx
 mov dword ptr [P+124],1
 mov ecx,[P+160]
 mov eax,{HOLD_LOAD}
 call map_hold
 jmp mk_skip
mk_quit_pending:
 mov dword ptr [P+180],{BANNER_MAP_BUSY}
 call dword ptr [TICK]
 mov [P+184],eax
mk_refused:
 inc dword ptr [P+420]
 jmp mk_skip
mk_map_save:
 call map_save_refused
 jmp mk_skip
mk_fallback:
 cmp dword ptr [M],1
 jne mk_original
mk_unavailable:
 call map_load_unavailable
mk_skip:
 popad
 popfd
 add esp,4
 jmp {MAP_KEY_RESUME:#x}
mk_original:
 popad
 popfd
 mov ecx,0x8bddb4
 jmp {MAP_KEY_STOCK:#x}

# ---------------- gates that also accept the Load continuation ----------------
scope_gate:
 cmp dword ptr [P],7
 jne scope_original
 cmp dword ptr [M],1
 jne scope_no
 mov eax,[L+8]
 cmp eax,[P+44]
 jne scope_no
 mov eax,[L+16]
 cmp eax,[J+20]
 jne scope_no
 jmp 0x15c6256
scope_no:
 xor eax,eax
 ret
scope_original:
 cmp dword ptr [M],1
 jne scope_no
 jmp 0x15c61c8

ctor_gate:
 cmp dword ptr [P],7
 jne ctor_original
 cmp dword ptr [J],1
 je ctor_j
 cmp dword ptr [J],2
 jne 0x15ec35b
ctor_j:
 cmp dword ptr [J+4],1
 jne 0x15ec35b
 cmp dword ptr [J+120],0
 je 0x15ec35b
 cmp dword ptr [J+128],0
 je 0x15ec35b
 mov eax,[ebp+0x28]
 cmp eax,[0xd0e00c]
 jne 0x15ec35b
 call 0x15c61bb
 test eax,eax
 jz 0x15ec35b
 inc dword ptr [P+236]
 jmp 0x15ec351
ctor_original:
 cmp dword ptr [J],2
 jne 0x15ec35b
 jmp 0x15ec308

# new_binding (0x15ecfa5) without its last rule: the latched Host Load sequence + 1, the same Host process and a new
# nonce.  Its package-digest inequality is a departure rule (the digest is the chosen save's SHA-256).
load_binding:
 mov eax,[J+16]
 cmp eax,-1
 je lb_no
 inc eax
 cmp eax,[Q+24]
 jne lb_no
 mov eax,[J+20]
 cmp eax,[Q+28]
 jne lb_no
 mov esi,Q+48
 mov edi,J+40
 mov ecx,4
 repe cmpsd
 je lb_no
 mov eax,1
 ret
lb_no:
 xor eax,eax
 ret

# Host delivery acknowledged (Q=5): this Load's sequence and a new binding; no departure digest.
host_delivery_gate:
 cmp dword ptr [P],7
 jne hd_original
 mov eax,[Q+24]
 cmp eax,[P+44]
 jne {CANCELED4:#x}
 mov eax,[0xd0a03c]
 mov [J+508],eax
 call load_binding
 test eax,eax
 jz {CANCELED4:#x}
 inc dword ptr [P+240]
 jmp {HOST_ALL_READY4:#x}
hd_original:
 mov eax,[Q+24]
 jmp 0x15ed115

loss_gate:
 # A Host that announced its world-map quit ended the session: no departure follow (the stock ending runs).  The latch
 # belongs to the session it arrived in (nonce and sequence; Sol review of c4, finding 4).
 cmp dword ptr [P+188],0
 je lg_load
 call dword ptr [TICK]
 sub eax,[P+340]
 cmp eax,{QUIT_LATCH_MS}
 jae lg_quit_stale
 cmp dword ptr [J+4],2
 jne lg_quit_stale
 cmp dword ptr [J],2
 jne lg_quit_stale
 mov eax,[J+40]
 cmp eax,[P+344]
 jne lg_quit_stale
 mov eax,[J+44]
 cmp eax,[P+348]
 jne lg_quit_stale
 mov eax,[J+16]
 cmp eax,[P+352]
 jne lg_quit_stale
 mov dword ptr [P+188],0
 mov dword ptr [J],0
 inc dword ptr [P+196]
 jmp {DONE:#x}
lg_quit_stale:
 mov dword ptr [P+188],0
lg_load:
 cmp dword ptr [P+4],1
 jne loss_original
 call dword ptr [TICK]
 sub eax,[P+12]
 cmp eax,{ARMED_MS}
 jae loss_original
 cmp dword ptr [J],1
 je lg_j
 cmp dword ptr [J],2
 jne {DONE:#x}
lg_j:
 cmp dword ptr [J+4],2
 jne {DONE:#x}
 mov eax,[ebp+24]
 cmp eax,[J+8]
 jne {DONE:#x}
 cmp eax,[D+16]
 jne {DONE:#x}
 mov edx,0x255
 call {READABLE:#x}
 test eax,eax
 jz {DONE:#x}
 mov eax,[J+8]
 cmp dword ptr [eax],0x824ec0
 jne {DONE:#x}
 mov edx,[eax+4]
 cmp edx,[J+12]
 jne {DONE:#x}
 cmp byte ptr [eax+0x10b],38
 jne {DONE:#x}
 mov eax,[0x8bc564]
 cmp eax,[P+16]
 jne {DONE:#x}
 mov eax,[M+4]
 mov [J+160],eax
 mov eax,[M+8]
 mov [J+164],eax
 mov eax,[M+12]
 mov [J+168],eax
 mov eax,[M+16]
 mov [J+172],eax
 mov eax,[J+176]
 mov [J+180],eax
 mov dword ptr [J+156],1
 mov dword ptr [J],3
 mov dword ptr [P+4],2
 mov dword ptr [P+204],0
 inc dword ptr [P+244]
 call dword ptr [TICK]
 mov [P+152],eax
 ret
loss_original:
 cmp dword ptr [J+504],0
 je {M1_LOSS:#x}
 jmp 0x16044cf

wait_gate:
 cmp dword ptr [P+4],2
 je {WAIT_READY4:#x}
 cmp dword ptr [0x15a3000],6
 jne {DONE4:#x}
 jmp 0x15ec7d0

# Guest delivery ready (Q=4): take the delivered destination kind, then the same new binding and acceptance.
guest_delivery_gate:
 cmp dword ptr [P+4],2
 jne {GUEST_CHAIN4:#x}
 mov eax,[0xd0a03c]
 mov [J+508],eax
 call load_binding
 test eax,eax
 jz {CANCELED4:#x}
 # The Host's new room delivered this Load (its binding matches): only now does the Guest drop a finished capture
 # record, not at the session end, which alone is no evidence of the Load (Sol review of c6, finding 1).
 call capture_clear
 inc dword ptr [P+248]
 jmp {GUEST_ACCEPT4:#x}

# retire_completed_entry (called by mission_entered; eax = 1 retired).  A Load has no departure shape: run only the
# generic tail (it returns 0 while a map transition is pending, and mission_entered retries next frame).
retire_gate:
 cmp dword ptr [J+4],1
 jne rg_guest
 cmp dword ptr [P],7
 jne rg_original
 call {RETIRE_TAIL4:#x}
 test eax,eax
 jz rg_ret
 mov dword ptr [P],8
 inc dword ptr [P+128]
 ret
rg_guest:
 cmp dword ptr [P+4],2
 jne rg_original
 call {RETIRE_TAIL4:#x}
 test eax,eax
 jz rg_ret
 mov dword ptr [P+4],3
 inc dword ptr [P+128]
rg_ret:
 ret
rg_original:
 cmp dword ptr [N+36],0
 jne {NO4:#x}
 jmp 0x15ed6e5

# In place of 509469..509472 (World method 0x5093b0, the single-player branch taken while World+0x7c9 is clear):
# ecx = the object (the method's first argument), [esp+0xc] = its second argument (one pushed ebx below the return).
# A co-op object has no observer list (+0x4b = 0), and the stock walk 0x4e0830 reads through it.  The branch runs
# in a co-op World only between the exit's WMainMenu construction (which clears the flag) and the end of GameMain,
# about 40 ms of frames (Wine pair, c5): a noise or sight event there crashed the Host (page fault at 0x4e0848).
# A missing list now means no observers to notify.  An object with a list is walked exactly as before.
observers_gate:
 # Only inside this Host's committed exit (S 4); everywhere else the stock call, as in Hotfix 4 (Sol review of c6, 4).
 cmp dword ptr [P],4
 jne og_walk
 cmp dword ptr [ecx+0x4b],0
 je og_none
og_walk:
 mov edx,[esp+0xc]
 push edx
 call {OBSERVERS_CALL:#x}
 jmp {OBSERVERS_RETURN:#x}
og_none:
 inc dword ptr [P+360]
 jmp {OBSERVERS_RETURN:#x}

# World update after the stock pause test (front of the 0x4fbf8e hook chain, where the existing holds leave): while this
# Host's committed tactical exit runs (S 4) under the GameMain it left, the World update leaves early through the stock
# exit, as the parked Bunker's does (campaign_native_intermission: al = 0), so no World frame runs between the exit's
# clearing of the multiplayer byte and the end of GameMain (Sol review of c6, exit lifecycle).  The head chain
# (0x4fbf76) still runs every frame.  ESI = the World; flags are dead here (the replayed test follows).
update:
 pushfd
 cmp dword ptr [P],4
 jne up_pass
 cmp dword ptr [P+124],0
 jne up_pass
 push eax
 mov eax,[0x8bc384]
 test eax,eax
 jz up_pass_eax
 cmp eax,[P+392]
 jne up_pass_eax
 pop eax
 inc dword ptr [P+396]
 popfd
 mov al,0
 jmp {PAUSE_RETURN:#x}
up_pass_eax:
 pop eax
up_pass:
 popfd
 jmp {PREV_UPDATE:#x}

# World-map destination selection (front of the 0x6b6580 chain, before the co-op admission writes anything): refused on
# the held window (stock ret 8; no caller reads a result), with the banner while a Load holds it (Sol review of c9, 1).
dest_gate:
 pushfd
 cmp dword ptr [P+364],0
 je dg_unheld
 cmp ecx,[P+432]
 jne dg_unheld
dg_refuse:
 inc dword ptr [P+444]
 cmp dword ptr [P+364],{HOLD_LOAD}
 jne dg_refused
dg_load:
 mov dword ptr [P+180],{BANNER_LOAD_BUSY}
 push eax
 push ecx
 push edx
 call dword ptr [TICK]
 mov [P+184],eax
 pop edx
 pop ecx
 pop eax
dg_refused:
 popfd
 ret 8
dg_unheld:
 # Any other window while this Host's Load owns the exit (a map opened during a tactical Load's handshake, until the
 # next frame's host_step ends that Load): refused with the banner.
 push eax
 call load_owns_exit
 test eax,eax
 pop eax
 jz dg_pass
 inc dword ptr [P+460]
 jmp dg_load
dg_pass:
 popfd
 jmp {PREV_DEST:#x}

# World-map view tick (front of the 0x6ba780 chain): the held window's view does not advance (travel, arrivals and
# encounters pause, as under the stock pause byte view+0xff; the next tick's step is clamped to 0.1 s by the stock).
view_gate:
 pushfd
 cmp dword ptr [P+364],0
 je vg_unheld
 cmp ecx,[P+436]
 jne vg_unheld
vg_hold:
 inc dword ptr [P+448]
 popfd
 ret
vg_unheld:
 push eax
 call load_owns_exit
 test eax,eax
 pop eax
 jnz vg_hold
vg_pass:
 popfd
 jmp {PREV_VIEW:#x}

# Tactical EXIT TO MAIN (front of the GameMain setMode chain 0x471ad0): setMode(15), from Alt+X (0x4753bf) or the game
# menu (0x482458), leads to the stock confirmation and main menu (0x472a82..0x472b6d).  While this Host's Load owns
# the exit it only shows the banner, before any screen changes, as the world map's EXIT TO MAIN (Sol review of c10).
mode_gate:
 pushfd
 cmp dword ptr [esp+8],{MODE_EXIT}
 jne mdg_pass
 push eax
 push ecx
 push edx
 call load_running
 test eax,eax
 pop edx
 pop ecx
 pop eax
 jnz mdg_refused
mdg_pass:
 popfd
 jmp {PREV_MODE:#x}
mdg_refused:
 inc dword ptr [P+456]
 popfd
 ret 4

# World-map window constructor: every construction (stock or presenter) counts, so a deferred action is bound to the
# window it was asked of even if a later one is built at the same address (Sol review of c6, finding 3).
map_window_gate:
 inc dword ptr [P+372]
 push -1
 push 0x7f1f02
 jmp {MAP_WINDOW_RESUME:#x}

# ---------------- tail routines (Neon final review of cp3j, H2 and M7).  Appended here so that no earlier label moves: other
# layers pin addresses in this page (the departure notice's chained heads, the refusal notice's hs_fail1 site). ----------------
# The Guest's follow state G = 2 (a Load follow: the loss was this Load's) is cleared only when it observed J = 13.  A follow
# is always at J >= 3 (loss_gate sets J = 3 together with G = 2; the reconnect states 3..11 follow, ``retire_gate`` sets G = 3 in
# the call that completes it), so G = 2 with J < 3 is the leftover of an abandoned follow: the curtain's Leave or F12, the
# Transition Problem card's dismissal (campaign_guest_rejoin_reset resets J to 0 before the next frame), a session reset.  It
# would refuse every later Load (reason 4) and make guest_delivery_gate cancel the next ordinary transition.  J = 13 is a failed
# follow as before.  Called from guest_step only (G = 2); a pump frame never runs this twice (P+208 guard).
gs_follow_life:
 mov eax,[J]
 cmp eax,13
 je gfl_failed
 cmp eax,3
 jae gfl_ret
 mov dword ptr [P+4],0
 inc dword ptr [P+476]
gfl_ret:
 ret
gfl_failed:
 mov dword ptr [P+4],13
 ret

# ECX = the World: ZF set when it is a co-op World (+0x7c9) whose mission end is not pending, ZF clear otherwise (the flags of
# the "cmp byte ptr [ecx+0x7c9],1" it replaces in eligible_core; Sol rc1 finding 2: it first returned EAX = 1, which the next two
# refusals of eligible_core then returned as "eligible").  The end timer +0x2d5 is -1 in a fresh World (its constructor, 0x4f85f0),
# tick + 150 from the team result on, 0x7fffffff while campaign_terminal_outcome waits for the Guest's acknowledgment; > 0 as a
# signed value means an end is coming (Neon final review M7).  Only the flags change.
world_open:
 cmp byte ptr [ecx+0x7c9],1
 jne wo_ret
 cmp dword ptr [ecx+0x2d5],0
 jg wo_ret
 cmp ecx,ecx
wo_ret:
 ret
# EAX = the World, EDX = 6: as world_open, and EDX = 12 when the refusal is the pending end (counted at P+480).
guest_world_open:
 cmp byte ptr [eax+0x7c9],1
 jne gwo_no
 cmp dword ptr [eax+0x2d5],0
 jg gwo_end
 mov eax,1
 ret
gwo_end:
 mov edx,12
 inc dword ptr [P+480]
gwo_no:
 xor eax,eax
 ret

# A tactical LOAD GAME choice that the seamless Load did not take, in a co-op session that still owns the World (Sol rc1 finding 1:
# the mission end began after the chooser opened; Sol rc2 finding 1: a shared interaction or a capture became active between the
# chooser and its confirmation, so eligible_core returned zero for a reason other than the end).  The stock code at 0x4823e5
# assigns the pending single-player save and ends GameMain with 0x10: with a Guest connected that drops the Host to Single Player
# and strands the Guest.  It is refused, never run, whenever this game is in a co-op session ([M] = 1) and its World is a multiplayer
# World (+0x7c9 = 1): no Load, the banner says how to load (the world map's ml_unavailable: "Exit to Main, then Load Campaign" for a
# Host, "Only the Host can load" for a Guest), and the callback's epilogue releases the String as the stock code does.  The stock
# game greys LOAD GAME in every multiplayer World (0x481bdd) and button_gate re-enables it only for an eligible Host, so the stock
# route cannot be a legitimate continuation there, whatever the reason the Load was not taken (an empty name included).  The
# predicate is the World's multiplayer byte rather than the end timer or the Host role: the stock route stays for Single Player,
# standard Multiplayer ([M] = 0), a session whose World is gone and the parked single-player World of a first-Bunker capture
# (+0x7c9 clear: no Guest is in that World).  Entered from game_load with its pushed registers and flags (pushfd, pushad).
gl_decide:
 cmp dword ptr [M],1
 jne gl_stock
 mov ecx,[0x8bc564]
 test ecx,ecx
 jz gl_stock
 cmp byte ptr [ecx+0x7c9],1
 jne gl_stock
 call map_load_unavailable
 popad
 popfd
 jmp 0x482400
gl_stock:
 popad
 popfd
 mov ecx,0x8bddb4
 jmp 0x4823e5

preparing: .asciz "Preparing campaign..."
s_busy: .asciz "{TEXT[BANNER_BUSY]}"
s_no_answer: .asciz "{TEXT[BANNER_NO_ANSWER]}"
s_map_busy: .asciz "{TEXT[BANNER_MAP_BUSY]}"
s_load_busy: .asciz "{TEXT[BANNER_LOAD_BUSY]}"
s_map_save: .asciz "{TEXT[BANNER_MAP_SAVE]}"
s_map_unavailable: .asciz "{TEXT[BANNER_MAP_UNAVAILABLE]}"
s_guest_load: .asciz "{TEXT[BANNER_GUEST_LOAD]}"
.balign 2
noncore_location: .short {','.join(str(ord(c)) for c in NONCORE_LOCATION)}
mp_prefix0: .asciz "{MAP_SAVE_PREFIXES[0]}"
mp_prefix1: .asciz "{MAP_SAVE_PREFIXES[1]}"
'''


GATES = dict(button='button_gate', game_load='game_load', map_load='map_load', map_key_load='map_key_load', scope='scope_gate',
             host_ctor='ctor_gate', host_delivery='host_delivery_gate', loss_body='loss_gate', wait_menu='wait_gate',
             guest_delivery='guest_delivery_gate', retire='retire_gate', quit='quit_gate', observers='observers_gate',
             map_window='map_window_gate')
CALL_GATES = dict(discover_bound='discovery_bound', wait_bound='discovery_bound')
CHAINED_CALLS = dict(banner='banner_kind', text='banner_text')
JUMP_GATES = dict(dest='dest_gate', view='view_gate', mode='mode_gate')


def build(address):
    """The code is two consecutive pages at ``address``."""
    machine, labels = emitter.assemble(source(), address, 'pump')
    if len(machine) > 2 * hotfix.PAGE:
        raise ValueError('Bounded seamless Load pages exceeded')
    return machine + bytes(2 * hotfix.PAGE - len(machine)), labels


def plan(raw):
    verify(raw)
    address = hotfix.next_page_address(raw)
    machine, labels = build(address)
    patches = []
    for name, (site, data) in PINS.items():
        if name in GATES:
            patches.append((site, b'\xe9' + hotfix.rel32(site, labels[GATES[name]]) + b'\x90' * (len(data) - 5)))
        else:
            patches.append((site, b'\xe8' + hotfix.rel32(site, labels[CALL_GATES[name]]) + b'\x90' * (len(data) - 5)))
    for name, (site, _) in JUMPS.items():
        patches.append((site, b'\xe9' + hotfix.rel32(site, labels[JUMP_GATES.get(name, name)])))
    for name, (site, _) in CALLS.items():
        patches.append((site, b'\xe8' + hotfix.rel32(site, labels[CHAINED_CALLS[name]])))
    return machine, patches


def _append(raw):
    machine, patches = plan(raw)
    raw = hotfix.append_page(raw, machine[:hotfix.PAGE], [])
    return hotfix.append_page(raw, machine[hotfix.PAGE:], patches)
