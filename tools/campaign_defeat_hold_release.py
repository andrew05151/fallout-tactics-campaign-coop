"""Release V1: a Guest that holds its own losing result without the Host's result ends by itself after 20 s.

The Guest holds a losing ``MP - Team Victory`` of its own until the Host's result message arrives
(``campaign_terminal_outcome``: ``round`` / ``hold_local_failure``).  The Host sends that message for at most 10 s after its
own result, and looks at that bound before it sends: a Host whose next World update comes later than that sends nothing at
all.  The Guest had no bound of its own and stayed in the mission until the session was lost.

A Guest whose own losing result has stood for 20 s without the Host's result now ends with that result, by the path the
Host's result takes (``team_victory``, then ``finish``), once.  Only a result that ``hold_local_failure`` holds can be
ended this way: a winner that is neither the Host's nor the Guest's team, which writes no campaign progress.  Nothing is
done unless, at that moment:

* the copy's own ``scope`` still holds (the same World and session, both players in it) with the recorded Client and
  session words;
* no Host result has been taken (``T+32`` = 0) and no end of the mission is pending (``World+0x2d5`` <= 0);
* no in-game Load of the Host is being followed (``campaign_seamless_load`` ``P+4`` idle or failed);
* the Guest's game knows of no other way in which the mission is ending: no debrief barrier admitted and no silent ending recorded for
  this World, no committed end of the Host received (``campaign_paired_ending``), no End Mission timer pending, no agreed exit from an
  encounter for this World, no co-op transition running and no brain extractor used (``World+0x517``).

Nothing asks the loss to be reported again: "COOP - Warrior lost" is a one-shot trigger (preserve 0), so the Guest reports it
once, and the Host's World may run on for hundreds of ticks while its result fails to arrive.  (A first version asked for a
report within the last 100 ticks and held that Guest for good.)  A report that comes again after more than 100 ticks
without one starts the 20 s anew.

This cannot end a mission the Host has not lost: the loss comes from lockstep state, so the Host either runs the same defeat or
drops it because the mission is already ending otherwise (its success committed, or another result pending).  The Host commits a
success only after both games have opened the debrief, run End Mission or agreed the exit, and each of these is in the list above
on the Guest before that.

A World construction clears the record.  It also takes the World word out of every record of ``ENDING`` that names the address of
the World being built: that record is left from an earlier World (Wine reuses addresses routinely; a retired silent ending or a
debrief barrier stays set across later missions) and would refuse the release for good.  The owners of those records compare the
word with the current World, so to them this is a new World at another address.  Not on a Host after a committed handoff
(``B+16`` = 1): its departure checks compare the old World words of the barrier and the handoff record with each other after
that World is gone.  The release is the Guest's alone.  A Host result that arrives after the Guest has ended is consumed by the existing
receive (its ``scope`` fails after the end) and is not acknowledged; the Host's own 10 s bound has long ended by then.

Both live copies of the protocol are covered (Freeport and the story / encounter routes); the third one dispatches into the
story copy.  Host, ordinary multiplayer and single player behave as before: the record is filled only where
``hold_local_failure`` answers "hold", which is the co-op Guest's case, and a new World only clears it.  What is held are
the missions' own ``MP - Team Victory`` actions (squad, Warrior and scripted failures); the stock one-team rule marks the
round as played before it reports, so its result is not held.

State (``campaign_alpha5_state.V1_DEFEAT``): +0 the World of the held
result (0 none, 1 ended by this layer), +4 GetTickCount of its first report, +8 Client, +12 session word, +16 winning team,
+20 World tick of its last report.
"""
from tools import campaign_alpha5_state as state
from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_hotfix_layer as hotfix
from tools import campaign_paired_ending as paired
from tools import campaign_silent_ending as silent
from tools.campaign_session_lifecycle import offset

R, P, TICK = state.V1_DEFEAT, state.SEAMLESS, 0x7fc14c
HOLD_MS, GAP_TICKS = 20000, 100
EXIT = 0x15a8500                    # campaign_encounter_return_image.BOUNDARY: +0 phase (3 agreed), +4 World
EXTRACTED = 0x517                   # World: the brain extractor has been used (campaign_finale_gate)
# Records of an ending that belong to a World: (address, word, value that counts or None for "not 0", offset of the World).
ENDING = ((paired.BARRIER[2], 0, 1, 4), (paired.BARRIER[3], 0, 1, 4), (silent.E, 0, None, 4), (paired.R, 12, 1, 4), (EXIT, 0, 3, 4))
# The two live copies: the calls in ``round`` and ``tick`` that are repointed, their targets, and what the release uses.
COPIES = (dict(name='freeport', T=0x15b8900, hold_site=0x15c2022, hold=0x15c209e, poll_site=0x15c212b, poll=0x15c25d1,
               scope=0x15c2fd1, victory=0x15c2773, finish=0x15c2758),
          dict(name='story', T=0xc46900, hold_site=0x161e02e, hold=0x161e0aa, poll_site=0x161e137, poll=0x161e625,
               scope=0x161f02a, victory=0x161e7c7, finish=0x161e7ac))
# World initialisation: "jmp" to the chain before it; ESI is the World being built.
INIT_SITE = 0x505299
HOOK_SPANS = tuple((c[site], 5) for c in COPIES for site in ('hold_site', 'poll_site')) + ((INIT_SITE, 5),)


def _context(c):
    """Exact bytes of a copy that the new code relies on."""
    t = c['T'].to_bytes(4, 'little')
    return {
        c['finish']: b'\xc7\x05' + (c['T'] + 32).to_bytes(4, 'little') + (3).to_bytes(4, 'little'),   # mov [T+32],3
        c['victory']: bytes.fromhex('6bc0128b15') + (c['T'] + 4).to_bytes(4, 'little'),               # imul ; mov edx,[T+4]
        c['hold']: b'\xe8' + hotfix.rel32(c['hold'], c['scope']),                                       # call scope
        c['poll']: b'\xe8' + hotfix.rel32(c['poll'], c['scope']),                                       # call scope
        c['hold'] + 13: b'\x83\x3d' + (c['T'] + 16).to_bytes(4, 'little') + b'\x02',                    # cmp [T+16],2
    }


def verify(raw):
    for c in COPIES:
        for site, target in ((c['hold_site'], c['hold']), (c['poll_site'], c['poll'])):
            if raw[offset(raw, site, 1)] != 0xe8 or hotfix.jump_target(raw, site) != target:
                raise ValueError(f'Exact terminal outcome call required at {site:#x}')
        for site, expected in _context(c).items():
            at = offset(raw, site, len(expected))
            if raw[at:at + len(expected)] != expected:
                raise ValueError(f'Exact terminal outcome copy required at {site:#x}')
    if raw[offset(raw, INIT_SITE, 1)] != 0xe9:
        raise ValueError(f'World initialisation chain required at {INIT_SITE:#x}')
    state.verify_free(raw, R, 24)


def source(previous_init):
    text = '''.intel_syntax noprefix
.section .text,"ax"
.global init, ''' + ', '.join(f'hold_{c["name"]}, poll_{c["name"]}' for c in COPIES) + f'''
# World initialisation, ESI = the World being built: it starts without a held result, and no record of an ending is its own.
init:
 mov dword ptr ds:[{R:#x}],0
 pushfd
 cmp dword ptr ds:[{paired.B + 16:#x}],1
 je init_done
'''
    for n, (address, _, _, world) in enumerate(ENDING):
        text += f'''
 cmp dword ptr ds:[{address + world:#x}],esi
 jne init_other_{n}
 mov dword ptr ds:[{address + world:#x}],0
init_other_{n}:
'''
    text += f'''
init_done:
 popfd
 jmp {previous_init:#x}

# A held losing result, EDX = the copy's state; [ebp-4] is the World and [ebp+8] the winning team (the copy's round frame).
# The same result still standing keeps its first time; anything else (or one that was gone for a while) starts anew.
note:
 mov eax,dword ptr [ebp-4]
 cmp eax,dword ptr ds:[{R:#x}]
 jne note_new
 mov ecx,dword ptr [edx+20]
 cmp ecx,dword ptr ds:[{R + 8:#x}]
 jne note_new
 mov ecx,dword ptr [edx+80]
 cmp ecx,dword ptr ds:[{R + 12:#x}]
 jne note_new
 mov ecx,dword ptr [eax+0x2eb]
 sub ecx,dword ptr ds:[{R + 20:#x}]
 cmp ecx,{GAP_TICKS}
 jbe note_seen
note_new:
 mov dword ptr ds:[{R:#x}],eax
 mov ecx,dword ptr [edx+20]
 mov dword ptr ds:[{R + 8:#x}],ecx
 mov ecx,dword ptr [edx+80]
 mov dword ptr ds:[{R + 12:#x}],ecx
 call dword ptr ds:[{TICK:#x}]
 mov dword ptr ds:[{R + 4:#x}],eax
note_seen:
 mov ecx,dword ptr [ebp+8]
 mov dword ptr ds:[{R + 16:#x}],ecx
 mov eax,dword ptr [ebp-4]
 mov eax,dword ptr [eax+0x2eb]
 mov dword ptr ds:[{R + 20:#x}],eax
 mov eax,1
 ret

# EDI = the recorded World, EDX = the copy's state, the copy's scope holds.  EAX = 1 when the Guest may end now; the record
# is then spent and no end is pending in the World.
due:
 cmp dword ptr [edx+16],2
 jne due_no
 cmp dword ptr [edx+32],0
 jne due_no
 cmp edi,dword ptr [edx+4]
 jne due_no
 mov eax,dword ptr [edx+20]
 cmp eax,dword ptr ds:[{R + 8:#x}]
 jne due_no
 mov eax,dword ptr [edx+80]
 cmp eax,dword ptr ds:[{R + 12:#x}]
 jne due_no
 mov eax,dword ptr ds:[{P + 4:#x}]
 test eax,eax
 jz due_idle
 cmp eax,13
 jne due_no
due_idle:
 cmp dword ptr [edi+0x2d5],0
 jg due_no
 cmp byte ptr [edi+{EXTRACTED:#x}],0
 jne due_no
 mov eax,dword ptr ds:[{paired.GAME:#x}]
 cmp dword ptr [eax+{paired.TIMER + 1:#x}],0
 jne due_no
 mov eax,dword ptr ds:[{paired.J:#x}]
 sub eax,3
 cmp eax,7
 jbe due_no
'''
    for n, (address, word, value, world) in enumerate(ENDING):
        text += f'''
 cmp dword ptr ds:[{address + world:#x}],edi
 jne due_other_{n}
 cmp dword ptr ds:[{address + word:#x}],{value or 0}
 {'je' if value is not None else 'jne'} due_no
due_other_{n}:
'''
    text += f'''
 call dword ptr ds:[{TICK:#x}]
 sub eax,dword ptr ds:[{R + 4:#x}]
 cmp eax,{HOLD_MS}
 jb due_no
 mov dword ptr ds:[{R:#x}],1
 mov dword ptr [edi+0x2d5],0xffffffff
 mov eax,1
 ret
due_no:
 xor eax,eax
 ret
'''
    for c in COPIES:
        name, t = c['name'], c['T']
        text += f'''
# {name}: round's hold question.
hold_{name}:
 call {c['hold']:#x}
 test eax,eax
 jz hold_{name}_ret
 mov edx,{t:#x}
 jmp note
hold_{name}_ret:
 ret

# {name}: the tick's poll.  EAX = 1 when the mission was ended in this call (by the protocol or here).
poll_{name}:
 call {c['poll']:#x}
 test eax,eax
 jnz poll_{name}_ret
 mov edi,dword ptr ds:[{R:#x}]
 cmp edi,1
 jbe poll_{name}_ret
 call {c['scope']:#x}
 test eax,eax
 jz poll_{name}_ret
 mov edx,{t:#x}
 call due
 test eax,eax
 jz poll_{name}_ret
 # As on the Host's result: the hold lets this result pass, the native TeamVictory runs, the copy finishes.
 mov dword ptr ds:[{t + 32:#x}],2
 mov eax,dword ptr ds:[{R + 16:#x}]
 call {c['victory']:#x}
 mov edi,dword ptr ds:[{t + 4:#x}]
 mov dword ptr [edi+0x2d1],0
 jmp {c['finish']:#x}
poll_{name}_ret:
 ret
'''
    return text


def build(address, previous_init):
    machine, labels = emitter.assemble(source(previous_init), address, 'init')
    if len(machine) > hotfix.PAGE:
        raise ValueError('Bounded defeat hold page exceeded')
    return machine + bytes(hotfix.PAGE - len(machine)), labels


def plan(raw):
    verify(raw)
    machine, labels = build(hotfix.next_page_address(raw), hotfix.jump_target(raw, INIT_SITE))
    patches = [(c[f'{kind}_site'], b'\xe8' + hotfix.rel32(c[f'{kind}_site'], labels[f'{kind}_{c["name"]}']))
               for c in COPIES for kind in ('hold', 'poll')]
    patches.append((INIT_SITE, b'\xe9' + hotfix.rel32(INIT_SITE, labels['init'])))
    return machine, patches


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)
