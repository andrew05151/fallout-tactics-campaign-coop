"""Release V1: an armed Guest of an in-game Load waits long enough for DirectPlay to report the Host's loss.

After the Host's COMMIT the Guest is armed (``campaign_seamless_load``, ``P+4`` = 1) and follows the real loss of the session.
The Host closes the session at once; when its "player left" message is lost, DirectPlay's own timeout reports the loss only
75-82 s later, but the arming ended after 20 s: the Guest showed "Connection to server was lost" and the Host waited on.

The arming now lasts up to 110 s, but after its first 20 s only while nothing shows that the Host is still playing.  Still
only the real loss is followed; nothing is synthesized.

* **Evidence.**  What the Guest sees advance only while the Host plays, the same two counters as the curtain's "stalled"
  banner: in a mission the World's tick (``World+0x2eb``), on the World Map the sequence of the last map update applied
  (``0x15b2034``; updates keep arriving while the campaign clock stands still).  The counter is noted while the Guest settles:
  10 s from its first frame of the arming (the Host's last packets arrive then; its World does not run during its exit),
  and 10 s again from its first frame after a gap of more than 2 s: a Guest that stood still works off the Host's last
  packets only then, and took them for a Host that plays (found natively with a Windows Guest suspended for 10 s).
  From 20 s on, a counter that differs from the note after that ends the arming as before (reason 100).
* The arming also ends at 20 s as before when the Guest is no longer in the World it answered in, or has left the session
  (J), and after 20 s a loss of any other Client takes the stock route instead of being dropped by the loss gate.
* **Banner.**  A Guest armed for 20 s whose mission stands still shows Hotfix 4's "No word from the Host - please wait, up to
  2 minutes" instead of "Saving or Host menu - waiting".  On the World Map that text already appears.

Both bounds are changed in place in the seamless Load's pages: ``guest_step``'s ``gs_armed`` and ``loss_gate``, the routine
that the loss body of the M1 auto-pairing copy (``0x16044c2``) enters.

State: ``campaign_alpha5_state.V1_NET + 0x3c``, the noted counter; ``V1_LOSS``: +0 the arming (its ``P+12``) the next two belong to, +4 when
the Guest last began to settle, +8 its last frame.
"""
from tools import campaign_alpha5_state as state
from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_hotfix_layer as hotfix
from tools.campaign_session_lifecycle import offset

P, J, WORLD, TICK = state.SEAMLESS, 0x1581dc0, 0x8bc564, 0x7fc14c
BASE = state.V1_NET + 0x3c                       # the progress counter noted early in the arming
APPLIED = 0x15b2034                              # campaign_map_updates: sequence of the last map update applied
ARMING, SETTLING, SEEN = (state.V1_LOSS + 4 * n for n in range(3))
NOTE_MS, GAP_MS, ARMED_MS, LATE_MS = 10000, 2000, 20000, 110000
KIND_STALLED, KIND_NO_WORD = 2, 3                # banner kinds of the curtain and of campaign_no_contact_notice

# guest_step, gs_armed: "cmp eax,20000 ; jb gs_ret" after "call [TICK] ; sub eax,[P+12]"
ARMED_SITE, ARMED_OLD = 0x16d0b35, bytes.fromhex('3d204e00007272')
ARMED_EXPIRE, ARMED_KEEP = 0x16d0b3c, 0x16d0bae
# loss_gate: "cmp eax,20000 ; jae loss_original"
LOSS_SITE, LOSS_OLD = 0x16d1ac7, bytes.fromhex('3d204e00000f83fa000000')
LOSS_FOLLOW, LOSS_STOCK = 0x16d1ad2, 0x16d1bcc
LOSS_BODY, LOSS_GATE = 0x16044c2, 0x16d1a30      # the M1 auto-pairing copy's loss body jumps to the loss gate
KIND_SITE = 0x16320c1                            # curtain frame: call banner_eval (a chain)
CONTEXT = {
    0x16d0b29: bytes.fromhex('ff154cc17f002b050cc0d200'),                                  # call [TICK] ; sub eax,[P+12]
    ARMED_EXPIRE: bytes.fromhex('c70504c0d20000000000' 'c70534c0d20064000000' 'c3'),       # P+4 = 0 ; P+52 = 100 ; ret
    ARMED_KEEP: bytes.fromhex('c3'),
    0x16d1abb: bytes.fromhex('ff154cc17f002b050cc0d200'),                                  # the same two in the loss gate
    LOSS_FOLLOW: bytes.fromhex('833dc01d580101740d'),                                      # cmp [J],1 ; je
    LOSS_STOCK: bytes.fromhex('833db81f580100'),                                           # cmp [J+504],0
}
HOOK_SPANS = ((ARMED_SITE, len(ARMED_OLD)), (LOSS_SITE, len(LOSS_OLD)), (KIND_SITE, 5))


def verify(raw):
    for site, expected in ((ARMED_SITE, ARMED_OLD), (LOSS_SITE, LOSS_OLD), *CONTEXT.items()):
        at = offset(raw, site, len(expected))
        if raw[at:at + len(expected)] != expected:
            raise ValueError(f'Exact seamless Load arming bytes required at {site:#x}')
    if raw[offset(raw, LOSS_BODY, 1)] != 0xe9 or hotfix.jump_target(raw, LOSS_BODY) != LOSS_GATE:
        raise ValueError(f'Exact loss gate entry required at {LOSS_BODY:#x}')
    if raw[offset(raw, KIND_SITE, 1)] != 0xe8:
        raise ValueError(f'Banner kind call required at {KIND_SITE:#x}')
    state.verify_free(raw, BASE, 4)
    state.verify_free(raw, ARMING, 12)


def source(previous_kind):
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global armed, loss, kind
# guest_step of an armed Guest, EAX = age of the arming (the registers are free: the pump saved them).
armed:
 mov ecx,dword ptr ds:[{P + 12:#x}]
 lea edx,[eax+ecx]                    # now
 cmp ecx,dword ptr ds:[{ARMING:#x}]
 mov dword ptr ds:[{ARMING:#x}],ecx
 jne settle
 mov ecx,edx
 sub ecx,dword ptr ds:[{SEEN:#x}]
 cmp ecx,{GAP_MS}
 jbe seen
settle:
 mov dword ptr ds:[{SETTLING:#x}],edx
seen:
 mov dword ptr ds:[{SEEN:#x}],edx
 sub edx,dword ptr ds:[{SETTLING:#x}]
 cmp edx,{NOTE_MS}
 jae armed_bound
 call progress
 mov dword ptr ds:[{BASE:#x}],ecx
armed_bound:
 cmp eax,{ARMED_MS}
 jb keep
 call still
 jnz expire
keep:
 jmp {ARMED_KEEP:#x}
expire:
 jmp {ARMED_EXPIRE:#x}

# Loss gate of an armed Guest, EAX = age of the arming (EAX, ECX and EDX are free: GetTickCount was just called).
loss:
 cmp eax,{ARMED_MS}
 jb follow
 call still
 jnz stock
 # Extended arming: only the loss of the armed session's own Client (the gate would drop any other).
 mov eax,dword ptr [ebp+24]
 cmp eax,dword ptr ds:[{J + 8:#x}]
 jne stock
follow:
 jmp {LOSS_FOLLOW:#x}
stock:
 jmp {LOSS_STOCK:#x}

# ECX = what advances only while the Host plays: the applied map update on the World Map, else the World's tick.
progress:
 mov ecx,dword ptr ds:[{APPLIED:#x}]
 cmp dword ptr ds:[{J:#x}],2
 je progress_ret
 mov ecx,dword ptr ds:[{WORLD:#x}]
 test ecx,ecx
 jz progress_ret
 mov ecx,dword ptr [ecx+0x2eb]
progress_ret:
 ret

# EAX = age of the arming, past {ARMED_MS} ms: ZF set while it may persist.  ECX and EDX clobbered.
still:
 cmp eax,{LATE_MS}
 jae ended
 cmp dword ptr ds:[{J + 4:#x}],2
 jne ended
 mov ecx,dword ptr ds:[{J:#x}]
 dec ecx
 cmp ecx,1
 ja ended
 mov ecx,dword ptr ds:[{WORLD:#x}]
 test ecx,ecx
 jz ended
 cmp ecx,dword ptr ds:[{P + 16:#x}]
 jne ended
 # The loss may come before the first frame of a Guest that stood still: nothing says yet that the Host plays.
 mov ecx,dword ptr ds:[{P + 12:#x}]
 cmp ecx,dword ptr ds:[{ARMING:#x}]
 jne settles
 lea edx,[eax+ecx]
 mov ecx,edx
 sub ecx,dword ptr ds:[{SEEN:#x}]
 cmp ecx,{GAP_MS}
 ja settles
 sub edx,dword ptr ds:[{SETTLING:#x}]
 cmp edx,{NOTE_MS}
 jb settles
 call progress
 cmp ecx,dword ptr ds:[{BASE:#x}]
 ret
settles:
 cmp eax,eax
 ret
ended:
 test esp,esp
 ret

# Curtain banner kind (inside the frame's pushad): the stalled-Host text of an armed Guest gives way after {ARMED_MS} ms.
kind:
 call {previous_kind:#x}
 cmp eax,{KIND_STALLED}
 jne kind_ret
 cmp dword ptr ds:[{P + 4:#x}],1
 jne kind_ret
 call dword ptr ds:[{TICK:#x}]
 sub eax,dword ptr ds:[{P + 12:#x}]
 cmp eax,{ARMED_MS}
 mov eax,{KIND_STALLED}
 jb kind_ret
 mov eax,{KIND_NO_WORD}
kind_ret:
 ret
'''


def build(address, previous_kind):
    machine, labels = emitter.assemble(source(previous_kind), address, 'armed')
    if len(machine) > hotfix.PAGE:
        raise ValueError('Bounded late loss page exceeded')
    return machine + bytes(hotfix.PAGE - len(machine)), labels


def plan(raw):
    verify(raw)
    machine, labels = build(hotfix.next_page_address(raw), hotfix.jump_target(raw, KIND_SITE))
    patches = [(site, b'\xe9' + hotfix.rel32(site, labels[name]) + b'\x90' * (len(old) - 5))
               for site, old, name in ((ARMED_SITE, ARMED_OLD, 'armed'), (LOSS_SITE, LOSS_OLD, 'loss'))]
    patches.append((KIND_SITE, b'\xe8' + hotfix.rel32(KIND_SITE, labels['kind'])))
    return machine, patches


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)
