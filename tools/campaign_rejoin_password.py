"""Release V1: the Guest types a room's password once; its automatic rejoins use it.

The Host's new room after every departure, and after an in-game Load, carries the password of the first one (``host_ctor`` in
``campaign_entry_reconnect``).  The Guest rejoins by itself through the stock Join button's routine ``0x4a9820``, which opens the
password prompt for such a room, and the loading curtain covers that prompt and swallows typing.

In a co-op game this layer

* keeps the password of a join that succeeded, as one more reference to the game's own String (``KEPT``).  It is never copied,
  written anywhere or examined.  A successful join of a room without a password releases it, and so does the full session reset
  (the player's New, Join or Load; automatic rejoins do not run it);
* hands it to the join in place of the prompt, only during the automatic rejoin (reconnect state ``J`` 8, this Guest, this Join
  screen, the reconnect's own call);
* lowers the curtain when the player has to type after all (nothing kept), and raises it again when that join succeeds;
* when the join method is left after that curtain was lowered and no join succeeded (the prompt cancelled, or the join failed),
  puts the curtain back, after any stock message has been closed.  The reconnect then ends in ``J`` 13 under a curtain that is up,
  so the Guest gets the same TRANSITION PROBLEM card (and its way to the Main Menu) as for a room without a password.  Without
  this the card never showed: a manual Join played on with ``J`` 13 (owner's third review);
* if the automatic rejoin's join fails, for a room with or without a password, lowers the curtain BEFORE the stock error
  message (under the curtain the message was covered and could not be clicked); if the kept password was in use, forgets it.
  Then it lets the join fail as the stock routine does.  It does not try again inside the same call: the Join screen's refresh (``0x4aa340``, guarded
  by ``screen+0x13d``) stays on while that message is up, so the row the routine holds may be gone (a second join on it crashed
  the Guest in the native check).  The stock prompt clears the guard while it is open; this message does not.

A join that succeeds without a password, a join the player clicks, competitive multiplayer and single player behave as before.

Stock values used here: at the password test ``ECX`` is the chosen room's description (byte ``+0xc`` = password wanted) and
``ESI`` the Join screen; ``ebp-0x14`` is the password String.  Nothing of the chosen row is read after the join: whether the
room wants a password is noted in ``WANTS`` before it.
"""
from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_hotfix_layer as hotfix
from tools import campaign_loading_curtain as curtain
from tools.campaign_session_lifecycle import offset

DECIDE_SITE = 0x4a987c                          # cmp byte [ecx+0xc],bl ; je 0x4a992b
DECIDE_OLD = bytes.fromhex('38590c0f84a6000000')
PROMPT, JOIN = 0x4a9885, 0x4a992b               # the stock password prompt; the join call's argument set-up
JOINED_SITE = 0x4a9945                          # reached only when the join did not throw; an earlier layer's jump
CAUGHT_SITE = 0x4a99b4                          # start of the join's catch block: mov edx,[ebp-0x24] ; lea ecx,[ebp-0x1c]
CAUGHT_OLD = bytes.fromhex('8b55dc8d4de4')
LEFT_SITE = 0x4a9a0d                            # where every way out of the join method meets: mov ecx,[ebp-0xc] ; pop edi ; pop esi
LEFT_OLD = bytes.fromhex('8b4df45f5e')
RESET_SITE = 0x16063b8                          # the full session reset's call of the interaction-reset chain
ASSIGN, CONSTRUCT = 0x6c8e80, 0x6c8bf0          # the game's String: assignment (releases the old), construction
COOP, J, D = 0x948000, curtain.J, curtain.DATA
CURTAIN_STATE, RAISED, HIDDEN = D + curtain.O_STATE, 1, 3

# ``campaign_alpha5_state.V1_PASSWORD``: sixteen bytes of the Alpha 5 state block.
WORDS, WORDS_SIZE = 0xd2c860, 16
KEPT = WORDS                                    # String: the password of the last join, or 0
RETRY, LOWERED = WORDS + 4, WORDS + 5           # bytes: the kept password is being tried; this layer lowered the curtain
WANTS = WORDS + 6                               # byte: the room of the join in progress wants a password
USED, ASKED = WORDS + 8, WORDS + 12             # counters for the native check (passwords used; curtain lowerings)

HOOK_SPANS = ((DECIDE_SITE, len(DECIDE_OLD)), (JOINED_SITE, 5), (CAUGHT_SITE, len(CAUGHT_OLD)), (LEFT_SITE, len(LEFT_OLD)),
              (RESET_SITE, 5))


def verify(raw):
    """The stock bytes relied on; returns the current targets of the after-join jump and of the reset call."""
    for site, old in ((DECIDE_SITE, DECIDE_OLD), (CAUGHT_SITE, CAUGHT_OLD), (LEFT_SITE, LEFT_OLD)):
        at = offset(raw, site, len(old))
        if raw[at:at + len(old)] != old:
            raise ValueError(f'Exact native bytes required at {site:#x}')
    for site, opcode in ((JOINED_SITE, 0xe9), (RESET_SITE, 0xe8)):
        if raw[offset(raw, site, 5)] != opcode:
            raise ValueError(f'Exact inherited jump or call required at {site:#x}')
    return hotfix.jump_target(raw, JOINED_SITE), hotfix.jump_target(raw, RESET_SITE)


def source(after_join, chain, release):
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global prompt,joined,caught,left,forget

# In place of the stock "does this room want a password" test.  ECX = room description, ESI = Join screen, EBX = 0.
prompt:
 mov word ptr [{RETRY:#x}],0
 cmp byte ptr [ecx+0xc],bl
 setne byte ptr [{WANTS:#x}]
 je {JOIN:#x}
 cmp dword ptr [{COOP:#x}],1
 jne {PROMPT:#x}
 cmp dword ptr [{J:#x}],8
 jne {PROMPT:#x}
 cmp dword ptr [{J + 4:#x}],2
 jne {PROMPT:#x}
 cmp dword ptr [{J + 220:#x}],1
 jne {PROMPT:#x}
 cmp esi,[{J + 184:#x}]
 jne {PROMPT:#x}
 cmp dword ptr [{KEPT:#x}],0
 je ask
 push {KEPT:#x}
 lea ecx,[ebp-0x14]
 call {ASSIGN:#x}
 mov byte ptr [{RETRY:#x}],1
 inc dword ptr [{USED:#x}]
 jmp {JOIN:#x}
ask:
 call lower
 jmp {PROMPT:#x}

# The player has to see the prompt and type: hide the curtain until this join succeeds.
lower:
 inc dword ptr [{ASKED:#x}]
 cmp dword ptr [{CURTAIN_STATE:#x}],{HIDDEN}
 je lowered
 mov dword ptr [{CURTAIN_STATE:#x}],{HIDDEN}
 mov byte ptr [{LOWERED:#x}],1
lowered:
 ret

# The join did not throw: keep the password it used (or none), bring back a curtain lowered for the prompt.
joined:
 pushfd
 pushad
 mov byte ptr [{RETRY:#x}],0
 cmp dword ptr [{COOP:#x}],1
 jne finished
 cmp byte ptr [{WANTS:#x}],0
 jne keep
 mov ecx,{KEPT:#x}
 call {release:#x}
 jmp shown
keep:
 cmp dword ptr [{KEPT:#x}],0
 jne assign
 push 0
 push 0
 mov ecx,{KEPT:#x}
 call {CONSTRUCT:#x}
assign:
 lea eax,[ebp-0x14]
 push eax
 mov ecx,{KEPT:#x}
 call {ASSIGN:#x}
shown:
 cmp byte ptr [{LOWERED:#x}],1
 jne finished
 mov byte ptr [{LOWERED:#x}],0
 cmp dword ptr [{CURTAIN_STATE:#x}],{HIDDEN}
 jne finished
 mov dword ptr [{CURTAIN_STATE:#x}],0
finished:
 popad
 popfd
 jmp {after_join:#x}

# Start of the join's catch block, before its error message.  A kept password that did not get in is forgotten.  When the
# join was the automatic rejoin's (with or without a password), the curtain comes down so that the message can be read.
# Only EBP is reliable here: the Join screen is the one the method stored.
caught:
 pushfd
 pushad
 cmp byte ptr [{RETRY:#x}],1
 jne uncover
 mov byte ptr [{RETRY:#x}],0
 mov ecx,{KEPT:#x}
 call {release:#x}
uncover:
 cmp dword ptr [{COOP:#x}],1
 jne stock
 cmp dword ptr [{J:#x}],8
 jne stock
 cmp dword ptr [{J + 4:#x}],2
 jne stock
 cmp dword ptr [{J + 220:#x}],1
 jne stock
 mov eax,[ebp-0x24]
 cmp eax,[{J + 184:#x}]
 jne stock
 call lower
stock:
 popad
 popfd
 mov edx,[ebp-0x24]
 lea ecx,[ebp-0x1c]
 jmp {CAUGHT_SITE + len(CAUGHT_OLD):#x}

# The method is being left, any stock message closed.  A curtain still lowered by this layer means that no join succeeded
# (``joined`` takes the mark away): put it back up, and the reconnect's J 13, which follows at once, turns it into the card.
left:
 mov byte ptr [{RETRY:#x}],0
 cmp byte ptr [{LOWERED:#x}],1
 jne leave
 mov byte ptr [{LOWERED:#x}],0
 cmp dword ptr [{CURTAIN_STATE:#x}],{HIDDEN}
 jne leave
 mov dword ptr [{CURTAIN_STATE:#x}],{RAISED}
leave:
 mov ecx,[ebp-0xc]
 pop edi
 pop esi
 jmp {LEFT_SITE + len(LEFT_OLD):#x}

# In front of the full session reset's chain: the password belongs to the session that ends.
forget:
 pushfd
 pushad
 mov ecx,{KEPT:#x}
 call {release:#x}
 mov dword ptr [{RETRY:#x}],0
 popad
 popfd
 jmp {chain:#x}
'''


def build(address, after_join, chain, release):
    machine, labels = emitter.assemble(source(after_join, chain, release), address, 'prompt')
    if len(machine) > hotfix.PAGE:
        raise ValueError('Bounded page exceeded')
    return machine + bytes(hotfix.PAGE - len(machine)), labels


def plan(raw):
    after_join, chain = verify(raw)
    from tools import campaign_alpha5_state as state
    from tools import campaign_coop_flow as flow
    state.verify_free(raw, WORDS, WORDS_SIZE)
    machine, labels = build(hotfix.next_page_address(raw), after_join, chain, flow.code()[1]['release_string'])
    patches = [(DECIDE_SITE, b'\xe9' + hotfix.rel32(DECIDE_SITE, labels['prompt']) + b'\x90' * (len(DECIDE_OLD) - 5)),
               (JOINED_SITE, b'\xe9' + hotfix.rel32(JOINED_SITE, labels['joined'])),
               (CAUGHT_SITE, b'\xe9' + hotfix.rel32(CAUGHT_SITE, labels['caught']) + b'\x90'),
               (LEFT_SITE, b'\xe9' + hotfix.rel32(LEFT_SITE, labels['left'])),
               (RESET_SITE, b'\xe8' + hotfix.rel32(RESET_SITE, labels['forget']))]
    return machine, patches


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)
