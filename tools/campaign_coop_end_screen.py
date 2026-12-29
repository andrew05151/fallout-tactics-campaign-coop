"""Alpha 5 Checkpoint 3 (GO): a co-op campaign defeat shows the single-player end screen, not "YOUR TEAM HAS FAILED!".

Native (c4 ``go1``, c15 ``go15a``; report "Owner additions 1"): when the Warrior dies (or a mission script ends in a Fail
Screen) both games leave GameMain with an end flag (death ``0x8bddbc``, fail ``0x8bddbd``) and the multiplayer presentation
(``0x637720``, its twin ``0x638030``) runs ``WMultiEndScreen`` (``0x639bc0``) modally over the single-player background:
caption ``misc_failure`` ("YOUR TEAM HAS FAILED!"), the multiplayer score lists (teams, games won, frags) and CLOSE; no
end music.  Single player shows ``WEndScreen`` (``0x6bf6a0``): the same background, ``battle/MX_END_DTH.MP3`` (death) or
``battle/MX_END_INC.MP3`` (fail), and no text.  ``WEndScreen`` is a top-level screen whose close builds the main menu, so it
cannot replace the modal inside the multiplayer state switch (refuted design, report); the window lifetimes stay stock.

Change (co-op session ``[0x948000] == 1`` only; PvP multiplayer and single player unchanged):

* ``WMultiEndScreen`` construction (``0x639c67``, after the base window with its background is built), defeat only (win
  argument 0, win flag clear, death or fail flag set): play the single-player end music of the flag exactly as ``0x6bf6a0``
  does (``0x71be10`` on the sound manager ``0x8be368``), then continue at the CLOSE button (``0x63a715``), skipping the
  caption and the score lists.  The skipped part's only state the rest reads is the score vector (``[esp+0x50..0x58]``,
  freed at ``0x63a8c5``): it is zeroed, as the stock code does before filling it (``free(NULL)`` is a no-op).  The window,
  its CLOSE (``0x63a9e0``: ``vt+0x34(0)`` ends the modal), the modal run, the flag clearing and the lobby after it are
  stock.  A victory is unchanged (not reachable in the current campaign scope).
* Its paint (``0x63a960``, vtable slot 4): after the background it fills the score-list area with a translucent dark
  panel (``(0x7d,0xc8)-(0x2a3,0x212)``, alpha 0x96).  The window built by the co-op defeat path (its address is recorded at
  construction; every other construction clears the record) paints the background only, the same first call, and returns
  as the stock routine does.
* The death background (``0x63792e``): multiplayer picks ``deathscreen.jpg`` or ``deathscreen2.jpg`` at random; a co-op
  session takes ``deathscreen.jpg``, as single player does.  The twin already uses ``deathscreen.jpg``.

* One defeat kind on both games.  Every co-op defeat ends through the enemy's ``MP - Team Victory`` (the shared squad-lost
  rule, the derived Warrior rule, every bridged ``Fail Screen``: ``mission_campaign_failure``), and each game then makes
  its own multiplayer result at ``WGameMain`` slot 22 (``0x476c80``): its local Player record (``0x65af20``) won -> win;
  else that record's team alive (``0x4e0d20``) -> fail, dead -> death.  The Host's and the Guest's teams differ, so the two
  games could disagree (Sol High cp3c findings 1-2: a fresh New Campaign map whose protagonist rule is the stock
  ``Quantity - Player`` gave the Host death and the Guest fail; Freeport's Charon failure with the Guest's squad lost gave
  the Host fail and the Guest death).  In a co-op session the team test (``0x476cc4``) makes one decision both games share,
  from replicated state:

  1. The co-op Warrior, when this World has one.  The co-op Warrior condition (``campaign_warrior_condition``, the stock
     "Warrior Alive" predicate on the derived selector) records, each time it has resolved the Warrior (``actor_ready``,
     ``0x161dd01``: ECX the Actor, EDI its full ID, EBP the World), the full ID and the World.  Slot 22 resolves that full
     ID again in the current World (the accepted ``resolve_any``: the same World, registry index and generation, the Actor
     class, ``[+0x146]`` = the full ID), checks the shared squad's owner (1 or 38) and runs the stock Alive predicate on the
     Actor: dead -> death, alive -> fail, whatever the order of either game's local condition and whoever controls him.  An
     authored failure with the Warrior alive is fail (Sol High cp3d finding 1: the Warrior on the Guest's squad and every
     Host soldier lost); an authored failure that overlaps his death is death, as single player's Warrior rule ends the
     mission with the Death Screen first.
  2. Otherwise (no derived selector: Brahmin Wood and the packaged New Campaign maps, whose protagonist rule is the stock
     ``Quantity - Player`` of player 1) the **Host's** Player record (``[World+0x733] + 0x15d``, index 1; validated: World
     present, record array of at least two records, record vtable ``0x80942c``): its team dead -> death, alive -> fail.  On
     the Host that is its own record (its stock result); a failed validation keeps the local record (stock).

  The record is cleared when the end screen is shown.  Single player is stock.

Neon remediation B (``poc/alpha5/ALPHA5_NR_B_REPORT.md``):

* M4, a stale Warrior record.  The record (full ID and World) was cleared only when a defeat end screen was shown, so it outlived a
  victory, a transition or a Load.  A later World allocated at the same address (Wine reuses it routinely) that held an Actor of the same
  full ID made slot 22 decide from that unrelated Actor.  The record is now cleared at the one place every World starts: the World
  initialisation (``0x505200``, called by the two World creators ``0x4e8fdd`` and ``0x4ebbde``), at its store of the multiplayer byte
  (``0x505299``, ``mov [esi+0x7c9],bl``): ESI = the World being initialised.  The condition records the Warrior again at its first
  evaluation in the new World (one second at most).
* M3, a Warrior whose owner left.  When the Guest leaves, ``Player::ExplodeAllUnits`` kills the Guest's units, the Warrior among them
  when the Host assigned him to the Guest (owner 38), and clears the Guest's Player record's active flag (``[+4]``).  The turn executor
  (``0x4fc0db``) runs that leave before the World update (``0x4fc230``: the trigger manager at ``0x4fc25d``) and the multiplayer rules
  (``0x4fca10``, every tick, at the end of the same call): a "COOP - Warrior lost" evaluation (one per second) that falls in the leave's
  own tick saw the Warrior dead and ran ``MP - Team Victory`` of the enemy (``0x4fcff0``) before the rules could run the stock "one team
  left" victory, so the Host waited ten seconds for the departed Guest's acknowledgement (``campaign_terminal_outcome``) and showed the
  Death Screen instead of "Has left the game.".  The condition now reports no defeat for a dead Warrior whose owner is the Guest while
  the Guest's Player record is no longer active; the rules then end the mission in the same tick exactly as when the Host owns him
  (the stock victory, which ``campaign_peer_left_screen`` presents).  A Warrior who dies while his owner is still in the game is a loss
  as before, on both games.

State (``campaign_alpha5_state.GAMEOVER``): +0 co-op end screens shown, +4 the last kind (1 death, 2 fail), +8 the co-op
defeat window being shown (0 otherwise), +0xc Warrior resolutions recorded by the condition, +0x10 the Warrior's full ID,
+0x14 its World (0 once an end screen is shown), +0x18 slot-22 decisions of death by the dead Warrior, +0x1c "Your team has Failed!" message lines not posted.
``OUTCOME`` (``0xd2c640``): +0 World initialisations seen, +4 of them that dropped a Warrior record, +8 dead Warriors of a departed Guest reported as no defeat.
``GAMEOVER_TEAM``: +0 co-op slot-22 team tests run on the Host's record, +4 the record used, +8 tests kept on the local
record (validation failed), +0xc the last team test's result (AL: 1 alive), +0x10 co-op slot-22 decisions made by the
Warrior, +0x14 the last one (1 alive, 2 dead).

Message line: the multiplayer team result (``0x4fd0cb``) posts ``misc_failure`` ("Your team has Failed!") to the tactical
message line just before the end screen; a co-op session skips that one post (``0x4fd1a6``, the poster ``0x507f20`` is
thiscall ``ret 8`` and owns neither argument, so the caller's String releases after it are unchanged).  Single player posts
no such line.  The victory line (``misc_victory``) is unchanged.

Not changed (documented, report): CLOSE still leads to the post-game lobby, where Start / Ready (layer 36) or LEAVE GAME
returns to the main menu.
"""
from tools import campaign_alpha5_state as alpha5
from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_hotfix_layer as hotfix
from tools.campaign_session_lifecycle import offset

COOP = 0x948000
DEATH, FAIL, WIN = 0x8bddbc, 0x8bddbd, 0x8bddbe
LOCALE = 0x82ea44                       # the String constructor's second argument (as every stock caller)
STRING = 0x6c8bf0                       # String::String(const char *, locale), thiscall, ret 8
SOUND, PLAY = 0x8be368, 0x71be10        # sound manager; play(String path, 1, 0), thiscall, ret 0xc
DEATH_MUSIC, FAIL_MUSIC = 0x8af154, 0x8af13c        # battle/MX_END_DTH.MP3, battle/MX_END_INC.MP3
GAMEOVER = alpha5.GAMEOVER
TEAM = alpha5.GAMEOVER_TEAM

SCREEN_SITE = 0x639c67                  # mov al,[esp+0x88] (the win argument), then push 0x102
SCREEN_BYTES = bytes.fromhex('8a842488000000')
SCREEN_NEXT = 0x639c6e
CLOSE_BUTTON = 0x63a715                 # push 0x15b: allocate the CLOSE button
PAINT_SITE, PAINT_BYTES, PAINT_NEXT = 0x63a960, bytes.fromhex('8b81fa000000'), 0x63a966
WORLD = 0x8bc564
ACTOR_SITE, ACTOR_BYTES, ACTOR_NEXT = 0x161dd01, bytes.fromhex('e84a02f5fe'), 0x161dd06   # campaign_warrior_condition actor_ready: call ALIVE
ALIVE = 0x56df50                        # the stock Warrior Alive predicate (thiscall: ECX = the Actor; AL = 1 alive)
RESOLVE = 0x15542a3                     # campaign_runtime_roster resolve_any: EAX = full ID, EBP = the World -> EAX = Actor or 0
RESULT_SITE, RESULT_BYTES, RESULT_NEXT = 0x476ccf, bytes.fromhex('c605bddd8b0001'), 0x476cdf    # slot 22 (stock): mov byte [FAIL],1
TEAM_SITE, TEAM_BYTES, TEAM_NEXT = 0x476cc4, bytes.fromhex('8bcfe855a00600'), 0x476ccb         # slot 22: mov ecx,edi ; call team_alive
TEAM_ALIVE = 0x4e0d20                   # thiscall: ECX = a Player record -> AL = 1 when one of its units is alive
PLAYERS, PLAYER_SIZE, PLAYER_VTABLE, HOST_PLAYER = 0x733, 0x15d, 0x80942c, 1   # World+0x733/+0x737: the Player record array
RANDOM_SITE = 0x637967 - 0x39           # 0x63792e: push 0 ; call rand
RANDOM_BYTES = bytes.fromhex('6a00e80ab61600')
RAND, RANDOM_NEXT = 0x7a2f3f, 0x637935
DEATH_PICK = 0x63796f                   # push deathscreen.jpg (after push [LOCALE])
MESSAGE_SITE, MESSAGE_BYTES, MESSAGE_NEXT = 0x4fd1a6, bytes.fromhex('e875ad0000'), 0x4fd1ab    # call post(String, 0)
POST = 0x507f20
INIT_SITE, INIT_BYTES, INIT_NEXT = 0x505299, bytes.fromhex('889ec9070000'), 0x50529f     # World init: mov [esi+0x7c9],bl (ESI = the World, EBX = 0)
OUT = alpha5.OUTCOME
GUEST_PLAYER = 38
HOOK_SPANS = ((SCREEN_SITE, len(SCREEN_BYTES)), (RANDOM_SITE, len(RANDOM_BYTES)), (PAINT_SITE, len(PAINT_BYTES)),
              (ACTOR_SITE, len(ACTOR_BYTES)), (TEAM_SITE, len(TEAM_BYTES)), (MESSAGE_SITE, len(MESSAGE_BYTES)),
              (INIT_SITE, len(INIT_BYTES)))
CONTEXT = {
    0x639c6e: bytes.fromhex('680201000084c0'),                      # push 0x102 ; test al,al
    CLOSE_BUTTON: bytes.fromhex('685b010000e8b1a60800'),            # push 0x15b ; call alloc
    0x63a8bb: bytes.fromhex('8b542450c644247801'),                  # mov edx,[esp+0x50] (score vector, freed) ; EH state 1
    0x63a743: bytes.fromhex('6898db8900'),                          # push genericGui_close
    0x63a770: bytes.fromhex('bee0a96300'),                          # mov esi,0x63a9e0 (CLOSE: vt+0x34(0))
    0x637967: bytes.fromhex('a144ea8200507536'),                    # mov eax,[LOCALE] ; push eax ; jne deathscreen2
    DEATH_PICK: bytes.fromhex('68b4998a00'),                        # push gui/back/deathscreen.jpg
    0x6bf7e4: bytes.fromhex('6854f18a00'),                          # single player: push MX_END_DTH
    0x6bf9e3: bytes.fromhex('683cf18a00'),                          # single player: push MX_END_INC
    0x6bf7ee: bytes.fromhex('b968e38b00e818c60500'),                # mov ecx,SOUND ; call PLAY
    0x71c110: bytes.fromhex('c20c00'),                              # PLAY: ret 0xc
    PAINT_NEXT: bytes.fromhex('83ec1053' '33db56' '8b74241c' '3bc3' '7417'
                              '8b16' '53' '8d4c240c' '53' '51' '50' '8bce' '895c2418' '895c241c' 'ff5228'),   # paint: background
    0x63a98c: bytes.fromhex('8b1653'),                              # ... then the translucent fill (call [edx+0x24])
    0x63a9ce: bytes.fromhex('ff52245e5b83c410c20400'),              # call fill ; pop esi ; pop ebx ; add esp,0x10 ; ret 4
    0x824ee0 + 0x10: (0x63a960).to_bytes(4, 'little'),              # WMultiEndScreen vtable: paint
    0x161dcdb: bytes.fromhex('80bdc907000001752c' '89f8' 'e8b865f3ff' '85c07421' '89c1' '8b9163010000'
                             '83fa01740583fa26750f'),     # World check ; mov eax,edi ; call RESOLVE ; ... ; mov ecx,eax ; owner 1 / 38
    ACTOR_NEXT: bytes.fromhex('84c00f94c00fb6c0eb0231c0' '8944241c619dc3'),   # test al,al ; sete al ; ... ; no_defeat ; return
    RESOLVE: bytes.fromhex('9c6089c63b2d64c58b00'),               # pushfd ; pushad ; mov esi,eax ; cmp ebp,[WORLD]
    ALIVE: bytes.fromhex('a164c58b00668b90'),                     # mov eax,[WORLD] ; mov dx,...
    0x476cb1: bytes.fromhex('8a872701000084c07409'),              # slot 22: mov al,[edi+0x127] (won) ; test al,al ; je team
    TEAM_NEXT: bytes.fromhex('84c07409'),                           # test al,al ; je death
    RESULT_SITE: RESULT_BYTES,                                      # fail: mov byte [FAIL],1
    TEAM_ALIVE: bytes.fromhex('83ec0c8b494b'),                      # team_alive: sub esp,12 ; mov ecx,[ecx+0x4b] (its unit list)
    0x476cd6: bytes.fromhex('eb07c605bcdd8b0001'),                  # jmp ; death: mov byte [DEATH],1
    RESULT_NEXT: bytes.fromhex('8d4c240c'),
    0x4fd175: bytes.fromhex('682ce98900e871ba1c00'),                # push misc_failure ; call String
    0x4fd19c: bytes.fromhex('6a0050' '8bcf' 'c644242c03'),          # push 0 ; push eax (the String) ; mov ecx,edi ; EH state 3
    MESSAGE_NEXT: bytes.fromhex('8b442418'),                        # mov eax,[esp+0x18] (the caller releases its String)
    POST + 0x3b: bytes.fromhex('c20800'),                           # post: ret 8
    0x505293: bytes.fromhex('899e51040000'),                        # World init: mov [esi+0x451],ebx (before the byte store)
    INIT_NEXT: bytes.fromhex('8986ca070000'),                       # mov [esi+0x7ca],eax (after it)
}


def verify(raw):
    for site, expected in ((SCREEN_SITE, SCREEN_BYTES), (RANDOM_SITE, RANDOM_BYTES), (PAINT_SITE, PAINT_BYTES),
                           (ACTOR_SITE, ACTOR_BYTES), (TEAM_SITE, TEAM_BYTES), (MESSAGE_SITE, MESSAGE_BYTES),
                           (INIT_SITE, INIT_BYTES), *CONTEXT.items()):
        at = offset(raw, site, len(expected))
        if raw[at:at + len(expected)] != expected:
            raise ValueError(f'Exact stock end-screen bytes required at {site:#x}')
    alpha5.verify_free(raw, GAMEOVER, 0x20)
    alpha5.verify_free(raw, TEAM, 0x20)
    alpha5.verify_free(raw, OUT, 0x20)


def source():
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global screen,death_background,paint,warrior_seen,team_test,warrior_state,failure_line,world_init
# WMultiEndScreen constructor, after its base window (EBP = the window, EBX = 0, body-level ESP: the win argument at +0x88).
screen:
 cmp dword ptr [{COOP:#x}],1
 jne screen_stock
 cmp byte ptr [esp+0x88],0
 jne screen_stock
 cmp byte ptr [{WIN:#x}],0
 jne screen_stock
 mov eax,{DEATH_MUSIC:#x}
 mov edx,1
 cmp byte ptr [{DEATH:#x}],0
 jne screen_defeat
 mov eax,{FAIL_MUSIC:#x}
 mov edx,2
 cmp byte ptr [{FAIL:#x}],0
 je screen_stock
screen_defeat:
 inc dword ptr [{GAMEOVER:#x}]
 mov [{GAMEOVER + 4:#x}],edx
 mov [{GAMEOVER + 8:#x}],ebp
 mov dword ptr [{GAMEOVER + 0x14:#x}],0
 push 0
 push 1
 push ecx
 mov ecx,esp
 push dword ptr [{LOCALE:#x}]
 push eax
 call {STRING:#x}
 mov ecx,{SOUND:#x}
 call {PLAY:#x}
 xor eax,eax
 mov [esp+0x50],eax
 mov [esp+0x54],eax
 mov [esp+0x58],eax
 xor ebx,ebx
 jmp {CLOSE_BUTTON:#x}
screen_stock:
 mov dword ptr [{GAMEOVER + 8:#x}],0
 mov al,[esp+0x88]
 jmp {SCREEN_NEXT:#x}

# WMultiEndScreen paint (thiscall: ECX = the window, one argument: the surface; ret 4).  The co-op defeat window draws its
# background exactly as the stock first call does and skips the score-list panel.
paint:
 test ecx,ecx
 jz paint_stock
 cmp ecx,[{GAMEOVER + 8:#x}]
 jne paint_stock
 mov eax,[ecx+0xfa]
 sub esp,0x10
 push ebx
 xor ebx,ebx
 push esi
 mov esi,[esp+0x1c]
 cmp eax,ebx
 je paint_end
 mov edx,[esi]
 push ebx
 lea ecx,[esp+0xc]
 push ebx
 push ecx
 push eax
 mov ecx,esi
 mov [esp+0x18],ebx
 mov [esp+0x1c],ebx
 call dword ptr [edx+0x28]
paint_end:
 pop esi
 pop ebx
 add esp,0x10
 ret 4
paint_stock:
 mov eax,[ecx+0xfa]
 jmp {PAINT_NEXT:#x}

# The co-op Warrior condition has resolved the Warrior (ECX the Actor, EDI its full ID, EBP the World): record them in a co-op
# session, then the displaced call of the Alive predicate.  A dead Warrior whose owner is the Guest, once the Guest's Player record is no
# longer active (the Guest left: ExplodeAllUnits killed the Guest's units and cleared that flag), is not a defeat: AL becomes 1 for the
# condition, so the stock "one team left" rule ends the mission in this tick as the Host's victory (campaign_peer_left_screen).  Every
# register is free here (the condition restores them with popad).
warrior_seen:
 cmp dword ptr [{COOP:#x}],1
 jne seen_alive
 mov [{GAMEOVER + 0x10:#x}],edi
 mov [{GAMEOVER + 0x14:#x}],ebp
 inc dword ptr [{GAMEOVER + 0xc:#x}]
seen_alive:
 mov esi,ecx
 call {ALIVE:#x}
 test al,al
 jnz seen_done
 cmp dword ptr [{COOP:#x}],1
 jne seen_done
 cmp dword ptr [esi+0x163],{GUEST_PLAYER}
 jne seen_done
 mov edx,[ebp+{PLAYERS:#x}]
 test edx,edx
 jz seen_done
 mov ecx,[ebp+{PLAYERS + 4:#x}]
 sub ecx,edx
 jb seen_done
 cmp ecx,{(GUEST_PLAYER + 1) * PLAYER_SIZE:#x}
 jb seen_done
 add edx,{GUEST_PLAYER * PLAYER_SIZE:#x}
 cmp dword ptr [edx],{PLAYER_VTABLE:#x}
 jne seen_done
 cmp byte ptr [edx+4],0
 jne seen_done
 mov al,1
 inc dword ptr [{OUT + 8:#x}]
seen_done:
 jmp {ACTOR_NEXT:#x}

# World initialisation (0x505299, the displaced ``mov [esi+0x7c9],bl``; ESI = the World, EBX = 0, every flag and register kept): the
# previous World's Warrior record belongs to that World alone.
world_init:
 pushfd
 inc dword ptr [{OUT:#x}]
 cmp dword ptr [{GAMEOVER + 0x14:#x}],0
 je init_clear
 inc dword ptr [{OUT + 4:#x}]
init_clear:
 mov dword ptr [{GAMEOVER + 0x10:#x}],0
 mov dword ptr [{GAMEOVER + 0x14:#x}],0
 popfd
 mov [esi+0x7c9],bl
 jmp {INIT_NEXT:#x}

# WGameMain slot 22, the team test (EDI = the local Player record; EAX, ECX and EDX are free, as across the stock call; AL =
# 1 -> fail, 0 -> death).  A co-op session decides on state both games share: the co-op Warrior recorded in this World
# decides alone; without one, the Host's Player record's team.  A Host record that does not validate keeps the local one.
team_test:
 cmp dword ptr [{COOP:#x}],1
 jne team_local
 pushad
 call warrior_state
 mov [esp+0x1c],eax
 popad
 test eax,eax
 jz team_host
 mov [{TEAM + 0x14:#x}],eax
 inc dword ptr [{TEAM + 0x10:#x}]
 cmp eax,2
 jne team_warrior_alive
 inc dword ptr [{GAMEOVER + 0x18:#x}]
 xor eax,eax
 jmp {TEAM_NEXT:#x}
team_warrior_alive:
 mov eax,1
 jmp {TEAM_NEXT:#x}
team_host:
 push edx
 mov ecx,edi
 mov eax,[{WORLD:#x}]
 test eax,eax
 jz team_host_local
 mov edx,[eax+{PLAYERS + 4:#x}]
 mov eax,[eax+{PLAYERS:#x}]
 test eax,eax
 jz team_host_local
 sub edx,eax
 jb team_host_local
 cmp edx,{(HOST_PLAYER + 1) * PLAYER_SIZE:#x}
 jb team_host_local
 add eax,{HOST_PLAYER * PLAYER_SIZE:#x}
 cmp dword ptr [eax],{PLAYER_VTABLE:#x}
 jne team_host_local
 mov ecx,eax
 mov [{TEAM + 4:#x}],eax
 inc dword ptr [{TEAM:#x}]
 jmp team_host_call
team_host_local:
 inc dword ptr [{TEAM + 8:#x}]
team_host_call:
 pop edx
 call {TEAM_ALIVE:#x}
 mov [{TEAM + 0xc:#x}],al
 jmp {TEAM_NEXT:#x}
team_local:
 mov ecx,edi
 call {TEAM_ALIVE:#x}
 jmp {TEAM_NEXT:#x}

# The co-op Warrior recorded in this World (the condition's last resolution): EAX = 0 none (no World, another World, the
# full ID no longer resolving, not the shared squad's), 1 alive, 2 dead.  Called under pushad: every register may change.
warrior_state:
 mov ebp,[{WORLD:#x}]
 test ebp,ebp
 jz state_none
 cmp ebp,[{GAMEOVER + 0x14:#x}]
 jne state_none
 mov eax,[{GAMEOVER + 0x10:#x}]
 call {RESOLVE:#x}
 test eax,eax
 jz state_none
 mov ecx,eax
 mov edx,[ecx+0x163]
 cmp edx,1
 je state_owner
 cmp edx,38
 jne state_none
state_owner:
 call {ALIVE:#x}
 test al,al
 mov eax,1
 jnz state_out
 mov eax,2
 ret
state_none:
 xor eax,eax
state_out:
 ret

# Multiplayer death background: a co-op session takes deathscreen.jpg (single player's), never the random deathscreen2.jpg.
death_background:
 cmp dword ptr [{COOP:#x}],1
 jne random_stock
 push dword ptr [{LOCALE:#x}]
 jmp {DEATH_PICK:#x}
random_stock:
 push 0
 call {RAND:#x}
 jmp {RANDOM_NEXT:#x}

# Multiplayer team result: a co-op session does not post "Your team has Failed!" to the message line.
failure_line:
 cmp dword ptr [{COOP:#x}],1
 jne failure_line_stock
 add esp,8
 inc dword ptr [{GAMEOVER + 0x1c:#x}]
 jmp {MESSAGE_NEXT:#x}
failure_line_stock:
 call {POST:#x}
 jmp {MESSAGE_NEXT:#x}
'''


def build(address):
    machine, labels = emitter.assemble(source(), address, 'screen')
    if len(machine) > hotfix.PAGE:
        raise ValueError('Bounded page exceeded')
    return machine + bytes(hotfix.PAGE - len(machine)), labels


def plan(raw):
    verify(raw)
    machine, labels = build(hotfix.next_page_address(raw))
    return machine, [
        (SCREEN_SITE, b'\xe9' + hotfix.rel32(SCREEN_SITE, labels['screen']) + b'\x90' * (len(SCREEN_BYTES) - 5)),
        (RANDOM_SITE, b'\xe9' + hotfix.rel32(RANDOM_SITE, labels['death_background']) + b'\x90' * (len(RANDOM_BYTES) - 5)),
        (PAINT_SITE, b'\xe9' + hotfix.rel32(PAINT_SITE, labels['paint']) + b'\x90' * (len(PAINT_BYTES) - 5)),
        (ACTOR_SITE, b'\xe9' + hotfix.rel32(ACTOR_SITE, labels['warrior_seen'])),
        (TEAM_SITE, b'\xe9' + hotfix.rel32(TEAM_SITE, labels['team_test']) + b'\x90' * (len(TEAM_BYTES) - 5)),
        (MESSAGE_SITE, b'\xe9' + hotfix.rel32(MESSAGE_SITE, labels['failure_line'])),
        (INIT_SITE, b'\xe9' + hotfix.rel32(INIT_SITE, labels['world_init']) + b'\x90' * (len(INIT_BYTES) - 5)),
    ]


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)
