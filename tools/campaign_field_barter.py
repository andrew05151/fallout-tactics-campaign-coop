"""Alpha 4 layer: field merchants trade through the shared barter session (resolves Fable Blocker FB3).

Cause (Fable investigation ``poc/alpha4/fidelity/SONNET_HANDOFF.md`` section 3, native, Wine): a direct click on a merchant runs
``Player::barter`` (``0x477240``) on BOTH games at the same World tick with the same handles, but the stock routine opens the barter
window only on the game that owns the clicking soldier.  The Bunker barter (shared session, held World, replicated transactions,
shared Done) is dormant outside a Bunker because its qualification ``0x1555027`` tests Bunker-only words, and ``campaign_field_barter_guard``
therefore refused every field click.

Rule (co-op, contexts 2, 3 and 4, multiplayer World, no transition; the game-local window words no longer enter the decision, FB5 and ``campaign_guest_window_pause``): the owner gate ``0x4772cc`` admits a click
when the initiator is a human player's soldier (record index 1 or 38) and the merchant is a non-player actor with hit points and the
original barter predicate (the check layer 46 asks).  Both games, at that same tick, write the session record the Bunker conversation would have
left (``D`` at ``0xa45000``: state 2, World, Game, handles, hold, the Client words from the stock setup routine ``0x155627d``) and bind a
field record ``F``.  The context-1 owner gate then opens the window on both games, the poll below captures the two barter windows exactly as the
Bunker's open handler does (merchant state 1 -> 2), and the existing legs (hold, agreement, stage, quantity, Offer, Done, hash, close) run
unchanged.  They are reached by setting the context word ``[0xd02000]`` to 1 for the length of the session: every entry of the context router
(the barter window callbacks, the World tick hold, the close legs) then takes the Bunker's own context-1 page, with no per-site re-pointing, and the
story's context is put back when the session ends.  The nine qualification calls of the barter pages go through a twin of ``0x1555027`` without the three Bunker-only blocks
(the Bunker session words, the campaign and mission identity; the Client word ``[0xa1fd94]`` is held at this game's Client for the session).
The session ends when the barter window has closed and the hold is released, on a transition, and on the session reset: ``D`` is reset by the
stock reset ``0x160da86`` and ``[0xa1fd94]`` restored.  Anything the admission refuses still reaches ``campaign_field_barter_guard``.

Every way out of the stock ``Player::barter`` that opens no window (the refusal epilogue ``0x477324``, which the Bunker gate's stock owner comparison also uses) passes ``refused``: a session bound in that call and not yet captured ends there with the Bunker's failure state, the same as a failed capture at the window hook.  A further call while this World's session is bound ends at that epilogue with the session untouched.

``F`` (``0x1551ec0``, the 64 bytes left in ``.bsavdat``, never saved): +0 state (1 bound), +4 World, +8 Game, +12 Client, +16 previous
``[0xa1fd94]``, +20 admissions, +24 closes, +28 the story's context word while the session holds the Bunker's 1, +32 polls, +36 last refusal (1..) or twin failure (0x100+), +40
window captured, +44 refusals, +48 aborts, +52 entries of the gate (diagnostic), +56 / +60 the last initiator / merchant handle seen; +36 0x80..0x82 a quiet refusal (not co-op, not multiplayer, context).
"""
from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_hotfix_layer as hotfix
from tools.campaign_session_lifecycle import offset

COOP, CONTEXT, MULTIPLAYER = 0x948000, 0xd02000, 0x7c9
WORLD, GAME, POPUP = 0x8bc564, 0x8bc384, 0x8bc494
J = 0x1581dc0
D, B = 0xa45000, 0xa45258
F = 0x1551ec0
READABLE, RESOLVE_ACTOR, RESOLVE_NPC, SETUP, RESET_D, MEMBERS = 0x1555000, 0x1554016, 0x1554335, 0x155627d, 0x160da86, 0x1555346
BUNKER_WORDS = 0xa1fd94                      # the Client the Bunker session keeps; read inline by two barter pages
SESSION_SNAP = 0xa1ffd4                      # snapshots of the qualification: World, Game, Client
QUALIFY = 0x1555027
GATE, GUARD, CONTEXT1_GATE = 0x4772cc, 0x16a3000, 0xa40d6a
UPDATE, RESET_CALL = 0x4fbf8e, 0x16063b8
LEGACY_QUALIFY = 0xa40027
REFUSED = 0x477324                           # the function's own refusal epilogue (pop edi,esi,ebp,ebx ; ret 8): nothing opens
WINDOWS, WINDOW_RETURN = 0x47730f, 0x477314      # stock: mov eax,[ebx+0x20]; test eax,eax; je 0x477324
QUALIFY_CALLS = (0x1556395, 0x155703e, 0x155710a, 0x15572ac, 0x15575ef, 0x1557684, 0x15580a7, 0x155a01b)
# what the previous layers made of the sites: the guard page for the gate, the paired ending's labels for update and reset
PREVIOUS = {GATE: GUARD, UPDATE: 0x16a5220, RESET_CALL: 0x16a5411}
HOOK_SPANS = ((GATE, 8), (UPDATE, 5), (RESET_CALL, 5), (LEGACY_QUALIFY, 5), (WINDOWS, 5), (REFUSED, 7)) + tuple((s, 5) for s in QUALIFY_CALLS)
GUEST = 38
REJECT, ABORT_TICKS = 0, 1200


def verify(raw):
    for site, previous in PREVIOUS.items():
        at = offset(raw, site, 5)
        if raw[at] not in (0xe8, 0xe9) or hotfix.jump_target(raw, site) != previous:
            raise ValueError(f'Exact earlier route required at {site:#x}')
    at = offset(raw, REFUSED, 7)
    if raw[at:at + 7] != bytes.fromhex('5f5e5d5bc20800'):
        raise ValueError('Exact stock barter refusal epilogue required')
    at = offset(raw, WINDOWS, 7)
    if raw[at:at + 7] != bytes.fromhex('8b432085c0740e'):
        raise ValueError('Exact stock barter window return required')
    at = offset(raw, GATE, 8)
    if raw[at + 5:at + 8] != b'\x90\x90\x90':
        raise ValueError('Exact re-pointed barter owner gate required')
    for site in QUALIFY_CALLS:
        at = offset(raw, site, 5)
        if raw[at] != 0xe8 or hotfix.jump_target(raw, site) != QUALIFY:
            raise ValueError(f'Exact qualification call required at {site:#x}')
    at = offset(raw, LEGACY_QUALIFY, 5)
    if raw[at] != 0xe9 or hotfix.jump_target(raw, LEGACY_QUALIFY) != QUALIFY:
        raise ValueError('Exact legacy qualification jump required')
    at = offset(raw, F, 64)
    if raw[at:at + 64] != bytes(64):
        raise ValueError('Unused field barter record required')
    for address, expected in ((QUALIFY, 'a164c58b00a3d4ffa100ba00080000e8c5ffffff'), (RESET_D, 'c7055852a40000000000'),
                              (SETUP, '60a3f050a400'), (CONTEXT1_GATE, 'e90768b100'), (0xa40d6a, 'e90768b100'),
                              (0x1557576, '8b4b08e8a23910ff'), (MEMBERS, '8b3ddcffa100'), (0x1556a79, '60833d0050a400')):
        at = offset(raw, address, len(expected) // 2)
        if raw[at:at + len(expected) // 2] != bytes.fromhex(expected):
            raise ValueError(f'Exact shared barter seam required at {address:#x}')


def twin(fail):
    """The qualification ``0x1555027`` without the Bunker session words (``[0xa1fd80]``, ``[0xa1fd90]``, ``[0xa1fe24]``) and without the
    campaign / mission identity block; the same snapshots (World, Game, Client) are left for the member check.  ``fail(n)`` is a label."""
    return f'''
twin:
 mov eax,[{WORLD:#x}]
 mov [{SESSION_SNAP:#x}],eax
 cmp dword ptr [{F}],1
 jne {fail(0)}
 cmp eax,[{F + 4}]
 jne {fail(1)}
 mov edx,0x800
 call {READABLE:#x}
 test eax,eax
 jz {fail(2)}
 mov ebp,[{SESSION_SNAP:#x}]
 cmp byte ptr [ebp+{MULTIPLAYER:#x}],1
 jne {fail(3)}
 mov eax,[{GAME:#x}]
 mov [{SESSION_SNAP + 4:#x}],eax
 cmp eax,[{F + 8}]
 jne {fail(4)}
 mov edx,0x110
 call {READABLE:#x}
 test eax,eax
 jz {fail(5)}
 mov esi,[{SESSION_SNAP + 4:#x}]
 cmp dword ptr [esi],0x801ac8
 jne {fail(6)}
 cmp dword ptr [esi+0xfa],0x801a58
 jne {fail(7)}
 mov eax,[esi+0xfe]
 mov [{SESSION_SNAP + 8:#x}],eax
 mov edx,0x24c
 call {READABLE:#x}
 test eax,eax
 jz {fail(8)}
 mov edi,[{SESSION_SNAP + 8:#x}]
 cmp dword ptr [edi],0x824ec0
 jne {fail(9)}
 cmp dword ptr [edi+9],0x824d34
 jne {fail(10)}
 cmp edi,[{BUNKER_WORDS:#x}]
 jne {fail(11)}
 cmp dword ptr [edi+0x130],0
 je {fail(12)}
 mov eax,[edi+0x248]
 test eax,eax
 je twin_players
 mov edx,0xe3
 call {READABLE:#x}
 test eax,eax
 jz {fail(13)}
 mov eax,[edi+0x248]
 cmp dword ptr [eax],0x825260
 jne {fail(14)}
twin_players:
 mov esi,[ebp+0x733]
 mov edx,[ebp+0x737]
 sub edx,esi
 jb {fail(15)}
 cmp edx,0x352b
 jb {fail(16)}
 cmp edx,0x5740
 ja {fail(17)}
 mov eax,esi
 call {READABLE:#x}
 test eax,eax
 jz {fail(18)}
 mov eax,edx
 xor edx,edx
 mov ecx,0x15d
 div ecx
 test edx,edx
 jne {fail(19)}
 mov ecx,eax
 xor ebx,ebx
 xor edx,edx
twin_count:
 cmp dword ptr [esi+0x159],2
 jne twin_next
 cmp byte ptr [esi+4],1
 jne twin_next
 inc ebx
twin_next:
 add esi,0x15d
 loop twin_count
 cmp ebx,2
 jne {fail(20)}
 mov esi,[ebp+0x733]
 add esi,0x15d
 mov edi,[ebp+0x733]
 add edi,0x33ce
 cmp dword ptr [esi],0x80942c
 jne {fail(21)}
 cmp dword ptr [edi],0x80942c
 jne {fail(22)}
 cmp dword ptr [esi+0x159],2
 jne {fail(23)}
 cmp dword ptr [edi+0x159],2
 jne {fail(24)}
 cmp byte ptr [esi+4],1
 jne {fail(25)}
 cmp byte ptr [edi+4],1
 jne {fail(26)}
 cmp dword ptr [esi+0x3b],1
 jne {fail(27)}
 cmp dword ptr [edi+0x3b],0x26
 jne {fail(28)}
 cmp word ptr [esi+0x39],1
 jne {fail(29)}
 call 0x1673051
 jne {fail(30)}
 call 0x167401f
 jne {fail(31)}
 call 0x1674039
 jne {fail(32)}
 mov ebx,[ebp+0x743]
 mov edx,[ebp+0x747]
 sub edx,ebx
 jb {fail(33)}
 cmp edx,8
 jb {fail(34)}
 cmp edx,0x80000
 ja {fail(35)}
 mov eax,ebx
 call {READABLE:#x}
 test eax,eax
 jz {fail(36)}
 call 0x1554000
 test eax,eax
 jz {fail(37)}
 mov eax,1
 ret
'''


def source(previous):
    refusals = [f'tw{n}' for n in range(40)]

    def fail(n):
        return refusals[n]
    fails = ''.join(f'{label}:\n mov dword ptr [{F + 36}],{0x100 + n}\n xor eax,eax\n ret\n' for n, label in enumerate(refusals))
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global admit, update, reset, qualify, windows

# ---- the field qualification: bound session -> twin, otherwise the Bunker's own routine (same registers, same result) ----
qualify:
 pushfd
 cmp dword ptr [{F}],1
 jne qualify_stock
 popfd
 jmp twin
qualify_stock:
 popfd
 jmp {QUALIFY:#x}
{twin(fail)}
{fails}

safe_actor:
 pushad
 mov ebp,[{WORLD:#x}]
 call {RESOLVE_ACTOR:#x}
 mov [esp+0x1c],eax
 popad
 ret
safe_npc:
 pushad
 mov ebp,[{WORLD:#x}]
 call {RESOLVE_NPC:#x}
 mov [esp+0x1c],eax
 popad
 ret
safe_predicate:
 pushad
 mov ecx,esi
 mov eax,[esi]
 call dword ptr [eax+0x3f8]
 movzx eax,al
 mov [esp+0x1c],eax
 popad
 ret
safe_twin:
 pushad
 call twin
 mov [esp+0x1c],eax
 popad
 ret
safe_members:
 pushad
 call {MEMBERS:#x}
 mov [esp+0x1c],eax
 popad
 ret

# the stock session setup (0x155627d) from the point after its Bunker client-number test; same frame, same result in EAX
setup:
 pushad
 mov [{D + 0xf0:#x}],eax
 mov ecx,[{GAME:#x}]
 mov ecx,[ecx+0xfe]
 jmp {SETUP + 0x59:#x}

# ---- admission at the owner gate: EDI = World, ESI = the initiator's player record or 0, EBX = listener (Game+0xfa);
# [esp+0x14] initiator handle and [esp+0x18] merchant handle on entry.  Both games run it at the same World tick. ----
admit:
 pushfd
 pushad
 cld
 inc dword ptr [{F + 52}]
 mov eax,[esp+0x38]
 mov [{F + 56}],eax
 mov eax,[esp+0x3c]
 mov [{F + 60}],eax
 # a further call while this World's session is bound (both players clicking in one tick, a queued click): nothing opens, on both games alike.
 # It must not take the quiet exit below: the context word is the Bunker's 1 for the session, and the Bunker gate would open a one-sided window.
 cmp dword ptr [{F}],1
 jne first_call
 cmp edi,[{F + 4}]
 jne first_call
 mov dword ptr [{F + 36}],0x83
 inc dword ptr [{F + 44}]
 popad
 popfd
 jmp {REFUSED:#x}
first_call:
 mov dword ptr [{F + 36}],0x80
 cmp dword ptr [{COOP:#x}],1
 jne refuse_quiet
 mov dword ptr [{F + 36}],0x81
 cmp byte ptr [edi+{MULTIPLAYER:#x}],0
 je refuse_quiet
 mov dword ptr [{F + 36}],0x82
 mov eax,[{CONTEXT:#x}]
 sub eax,2
 cmp eax,2
 ja refuse_quiet
 mov dword ptr [{F + 36}],1
 cmp dword ptr [{F}],0
 jne refuse
 mov dword ptr [{F + 36}],2
 mov eax,[{J:#x}]
 sub eax,3
 cmp eax,7
 jbe refuse
 mov dword ptr [{F + 36}],3
 cmp edi,[{WORLD:#x}]
 jne refuse
 mov eax,[{GAME:#x}]
 test eax,eax
 jz refuse
 lea ecx,[eax+0xfa]
 cmp ecx,ebx
 jne refuse
 # Refusal code 4 (retired, FB5): this game's own modal windows (message pointer, conversation window, UI mode 6) are NOT part of the decision.
 # They are the only inputs that are not lockstep state, so testing them is the one way the two games can decide differently about one click,
 # and a one-sided open cannot be repaired (the stock open allocates entities).  ``campaign_guest_window_pause``, ``campaign_popup_pause`` and the
 # dialogue hold keep every game from executing a tick, hence a command, under its own window, so the tests never fired in a healthy game;
 # in a faulty one admitting alike is what the twin does, and the stock ``setMode(6)`` replaces whatever is open.
 mov dword ptr [{F + 36}],5
 test esi,esi
 jz refuse
 mov ecx,[edi+0x733]
 add ecx,0x15d
 cmp esi,ecx
 je admit_player
 mov ecx,[edi+0x733]
 add ecx,0x33ce
 cmp esi,ecx
 jne refuse
admit_player:
 mov dword ptr [{F + 36}],6
 mov eax,[esp+0x38]
 call safe_actor
 test eax,eax
 jz refuse
 mov eax,[esp+0x3c]
 call safe_npc
 test eax,eax
 jz refuse
 mov esi,eax
 mov dword ptr [{F + 36}],7
 cmp dword ptr [esi+0x163],2
 jb refuse
 cmp dword ptr [esi+0x163],{GUEST}
 je refuse
 cmp dword ptr [esi+0x281],0
 jle refuse
 call safe_predicate
 test eax,eax
 jz refuse
 # bind: from here the qualification twin answers for this World
 mov dword ptr [{F + 36}],8
 mov eax,[{GAME:#x}]
 mov ecx,[eax+0xfe]
 mov [{F + 4}],edi
 mov [{F + 8}],eax
 mov [{F + 12}],ecx
 mov dword ptr [{F}],1
 mov eax,[{BUNKER_WORDS:#x}]
 mov [{F + 16}],eax
 mov [{BUNKER_WORDS:#x}],ecx
 call safe_twin
 test eax,eax
 jz abort
 mov dword ptr [{F + 36}],9
 call safe_members
 test eax,eax
 jz abort
 # the session record: reset (state, merchant words, serial), then the values the Bunker conversation start writes
 mov dword ptr [{F + 36}],10
 call {RESET_D:#x}
 mov eax,[esp+0x38]
 call setup
 test eax,eax
 jz abort_reset
 mov ebp,edi
 mov eax,[esp+0x38]
 mov [{D + 12:#x}],eax
 mov eax,[esp+0x3c]
 mov [{D + 16:#x}],eax
 mov [{D + 4:#x}],edi
 mov eax,[{GAME:#x}]
 mov [{D + 8:#x}],eax
 mov eax,[edi+0x2eb]
 mov [{D + 0x14:#x}],eax
 mov [{D + 0x34:#x}],eax
 mov dword ptr [{D + 0x58:#x}],1
 mov dword ptr [{D:#x}],2
 mov dword ptr [{B:#x}],1
 mov eax,[{CONTEXT:#x}]
 mov [{F + 28}],eax
 mov dword ptr [{CONTEXT:#x}],1
 mov dword ptr [{F + 32}],0
 mov dword ptr [{F + 40}],0
 inc dword ptr [{F + 20}]
 mov dword ptr [{F + 36}],0
 popad
 popfd
 jmp {CONTEXT1_GATE:#x}
abort_reset:
 call {RESET_D:#x}
abort:
 call unbind
 mov dword ptr [{F}],0
 mov dword ptr [{F + 28}],0
 inc dword ptr [{F + 48}]
refuse:
 inc dword ptr [{F + 44}]
refuse_quiet:
 popad
 popfd
 jmp {previous[GATE]:#x}

# the context word the barter pages and the context router read is 1 for the length of the session (the router then takes the
# Bunker's own context-1 barter and hold pages for every one of its entries); put the story's back, once
unswap:
 push eax
 mov eax,[{F + 28}]
 test eax,eax
 jz unswap_out
 mov dword ptr [{F + 28}],0
 cmp dword ptr [{CONTEXT:#x}],1
 jne unswap_out
 mov [{CONTEXT:#x}],eax
unswap_out:
 pop eax
 ret

# give back what the session took, once, and only what is still ours: the Bunker Client word (when it is still this session's Client) and the
# story's context (when it is still the session's 1).  A transition may already have written the next session's own values.
unbind:
 push eax
 mov eax,[{BUNKER_WORDS:#x}]
 cmp eax,[{F + 12}]
 jne unbind_context
 mov eax,[{F + 16}]
 mov [{BUNKER_WORDS:#x}],eax
unbind_context:
 pop eax
 call unswap
 ret

# the Bunker open handler's capture: merchant state 1 -> 2 once the two barter windows exist.  EAX: 1 captured, 0 not yet, -1 not windows
capture:
 mov eax,[{GAME:#x}]
 cmp eax,[{F + 8}]
 jne capture_not
 cmp dword ptr [eax+0x156],6
 jne capture_not
 cmp dword ptr [eax+0x136],0
 jne capture_not
 mov edi,[eax+0x11e]
 mov eax,[eax+0x11a]
 mov esi,eax
 mov edx,4
 call {READABLE:#x}
 test eax,eax
 jz capture_fail
 mov eax,edi
 mov edx,4
 call {READABLE:#x}
 test eax,eax
 jz capture_fail
 cmp dword ptr [esi],0x7ff758
 jne capture_fail
 cmp dword ptr [edi],0x7ff8ec
 jne capture_fail
 mov [{B + 16:#x}],esi
 mov [{B + 20:#x}],edi
 mov dword ptr [{B:#x}],2
 mov dword ptr [{F + 40}],1
 mov eax,1
 ret
capture_not:
 xor eax,eax
 ret
capture_fail:
 mov eax,-1
 ret

# ---- the stock barter opens its window in the click's own tick (0x47730a, ``call 0x471ad0``); the next instruction is re-pointed here
# (the held World never reaches the update hook again, the Bunker takes the same windows from its chat handler)
windows:
 pushfd
 pushad
 cmp dword ptr [{F}],1
 jne windows_out
 cld
 cmp dword ptr [{F + 40}],0
 jne windows_out
 cmp dword ptr [{B:#x}],1
 jne windows_out
 call capture
 cmp eax,1
 je windows_out
 # the stock call opened no pair of barter windows: end the session here, in the click's own tick.  The World is held from now on, so no
 # later update would reach the timeout; both games take the same path (the click and its inputs are lockstep).
 call fail_session
windows_out:
 popad
 popfd
 mov eax,[ebx+0x20]
 test eax,eax
 jmp {WINDOW_RETURN:#x}

# a bound session whose barter windows never came: the Bunker's failure state, the record reset, the words given back, the binding dropped
fail_session:
 mov dword ptr [{B:#x}],3
 mov dword ptr [{B + 24:#x}],1
 call {RESET_D:#x}
 call unbind
 mov dword ptr [{F}],0
 inc dword ptr [{F + 48}]
 ret

# ---- the stock refusal epilogue (0x477324): every way out of ``Player::barter`` that opens no window, including the stock owner comparison inside
# the Bunker's gate, passes here; a session bound in this very call and not yet captured ends with it ----
refused:
 pushfd
 cmp dword ptr [{F}],1
 jne refused_out
 cmp dword ptr [{F + 40}],0
 jne refused_out
 cmp dword ptr [{B:#x}],1
 jne refused_out
 pushad
 cld
 call fail_session
 popad
refused_out:
 popfd
 pop edi
 pop esi
 pop ebp
 pop ebx
 ret 8

# ---- World update (ESI = the World): window capture, session end ----
update:
 pushfd
 pushad
 cmp dword ptr [{F}],1
 jne update_out
 cld
 inc dword ptr [{F + 32}]
 cmp esi,[{F + 4}]
 jne update_end
 cmp esi,[{WORLD:#x}]
 jne update_end
 mov eax,[{GAME:#x}]
 cmp eax,[{F + 8}]
 jne update_end
 mov eax,[{J:#x}]
 sub eax,3
 cmp eax,7
 jbe update_end
 cmp dword ptr [{F + 40}],0
 jne update_open
 # waiting for the barter windows (the window hook below normally captured them already in the click's own tick)
 cmp dword ptr [{B:#x}],1
 jne update_gone
 call capture
 test eax,eax
 jz update_wait
 js update_failed
 jmp update_out
update_wait:
 cmp dword ptr [{F + 32}],{ABORT_TICKS}
 ja update_failed
 jmp update_out
update_failed:
 mov dword ptr [{B:#x}],3
 mov dword ptr [{B + 24:#x}],1
 jmp update_end
update_open:
 # opened: the session ends when the window is gone and the hold has been released
 mov eax,[{GAME:#x}]
 cmp dword ptr [eax+0x156],6
 je update_out
 cmp dword ptr [{D + 0x58:#x}],0
 jne update_out
update_end:
 call {RESET_D:#x}
 call unbind
 mov dword ptr [{F}],0
 inc dword ptr [{F + 24}]
 jmp update_out
update_gone:
 # the merchant state left 1 without a capture (a transition or an earlier close): nothing to release but the binding
 jmp update_end
update_out:
 popad
 popfd
 jmp {previous[UPDATE]:#x}

# ---- session reset call (New, Join, Load): drop a bound session without touching the world ----
reset:
 cmp dword ptr [{F}],1
 jne reset_out
 call unbind
 mov dword ptr [{F}],0
reset_out:
 jmp {previous[RESET_CALL]:#x}
'''


def build(address, previous=None):
    machine, labels = emitter.assemble(source(previous or PREVIOUS), address, 'admit')
    if len(machine) > hotfix.PAGE:
        raise ValueError(f'Bounded field barter page exceeded ({len(machine)})')
    return machine + bytes(hotfix.PAGE - len(machine)), labels


def plan(raw):
    verify(raw)
    machine, labels = build(hotfix.next_page_address(raw))
    patches = [(GATE, b'\xe9' + hotfix.rel32(GATE, labels['admit']) + b'\x90\x90\x90'),
               (UPDATE, b'\xe9' + hotfix.rel32(UPDATE, labels['update'])),
               (RESET_CALL, b'\xe8' + hotfix.rel32(RESET_CALL, labels['reset'])),
               (LEGACY_QUALIFY, b'\xe9' + hotfix.rel32(LEGACY_QUALIFY, labels['qualify'])),
               (WINDOWS, b'\xe9' + hotfix.rel32(WINDOWS, labels['windows'])),
               (REFUSED, b'\xe9' + hotfix.rel32(REFUSED, labels['refused']) + b'\x90\x90')]
    patches += [(s, b'\xe8' + hotfix.rel32(s, labels['qualify'])) for s in QUALIFY_CALLS]
    return machine, patches


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)
