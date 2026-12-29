"""Alpha 3.2 layer 29: a loaded first mission continues like a new one (Opus Q, ``poc/alpha32/opus/Q_REPORT.md``, Q3).

Seven "New Campaign episode only" gates in four accepted pages refuse after a Co-op Load: the map transition, the native intermission, the first-Bunker capture and the New-session lease.  Each gate
keeps its original conditions and additionally accepts a typed loaded-M1 Host:

* ``LM_SESSION``: co-op, router state 0, flow mode 1, this is a Load episode (F+136 = 1, F+128 = F+132 = 0), the Load helper answered (H = 3) with a context-5 response;
* ``LM_END``: ``LM_SESSION``, the lobby is context 5, the substitution completed (S = 3) and the World it produced is the one finishing (the handoff's World once the handoff runs, else the current
  World).

An eighth gate keeps the local partner view on after a Load: the fresh-mission visual scope (``0x15fc000``: partner soldiers drawn out of sight, Insert indicator, Alt highlight) requires a New click
(``F+64 != 0``) from the Host, so the Host of the substituted loaded World (``LM_END``) is accepted there too.  (The Guest already passes it.)

The New-session lease records the Load counter ``H+44`` when it binds on the loaded path and later accepts exactly that value.  Layer 27 uses the same snapshot to let the loaded Host save again.

**The automatic first-Bunker successor** (Sol's review of build25, finding 1).  The accepted source0 chain assumed that the New session had made no Load at all: capture epoch 1, Host Load record ``(state 0, sequence 0)``, the paired
Bunker Load as sequence 2.  A loaded first mission has an admitted Load generation ``P`` (record state 3, sequence ``P``).  Five sites carry that identity through, and a fresh New campaign takes the original path at each:

* capture epoch (``0x16016d5``): the first-Bunker capture of a loaded mission is numbered ``P`` (a New campaign: 1), so every accepted ``capture + 1 == Load`` relation (entry, Host scope, worker digest, retirement) holds unchanged;
* entry selection and entry gate (``0x160339a``, ``0x16033c0``): a loaded successor needs the completed context-5 Load of this process, the capture bound to its generation, and the substituted World as the retired mission-one World
  (the lease's World); it is validated before the retained save selection is replaced, then the next Load is issued as ``P + 1`` with a fresh time stamp, nonce and package digest;
* Ready/Start permit (``0x162d008``, lobby context 5): both clients record the admitted Load's generation, Host process, nonce and digests in the reconnect receipt (``J+16 .. J+119``, the layout the accepted latch uses for the other
  contexts), which the mission-one session lease later adopts;
* replacement binding (``0x1605a76``): the next delivery must be that generation's successor from the same Host process with a new nonce and a new package digest; without a recorded generation (a Guest of a New campaign) it is the original
  "Load 2".
"""
from tools import campaign_hotfix_layer as hotfix
from tools.campaign_session_lifecycle import offset

COOP, ROUTER_STATE, FLOW, H = 0x948000, 0xd02000, 0xd0e000, 0xd1b000
FLOW_MODE, NEW_EPISODE, JOIN_EPISODE, LOAD_EPISODE = FLOW + 4, FLOW + 128, FLOW + 132, FLOW + 136
H_STATE, H_COUNTER, RESPONSE_CONTEXT, LOBBY_CONTEXT = H, H + 44, H + 0x118, 0xd0a03c
S, S_WORLD, SNAPSHOT = 0x91fd80, 0x91fd90, 0x91fdf0
HANDOFF_STATE, HANDOFF_WORLD, WORLD = 0x91f0a0, 0x91f0a4, 0x8bc564
NEW_CLICKS = FLOW + 64
# site -> (original compares (address, value), reject target, predicate)
GATES = {
    0x15601ae: (((LOAD_EPISODE, 0),), 0x1560374, 'end'),
    0x156021a: (((NEW_EPISODE, 1), (JOIN_EPISODE, 0)), 0x1560374, 'end'),
    0x158008d: (((LOAD_EPISODE, 0), (NEW_EPISODE, 1), (JOIN_EPISODE, 0)), 0x158046e, 'end'),
    0x160105d: (((NEW_EPISODE, 1), (LOAD_EPISODE, 0), (H_COUNTER, 0), (H_STATE, 0)), 0x1601186, 'end'),
    0x16020f6: (((H_STATE, 0), (H_COUNTER, 0)), 0x1602927, 'session_record'),
    0x1602165: (((NEW_EPISODE, 1),), 0x1602926, 'session'),
    0x1602566: (((H_COUNTER, 0),), 0x1602927, 'session_counter'),
    0x15fc173: (((NEW_CLICKS, 0),), 0x15fc3d7, 'end'),
}
NEGATED = frozenset({0x15fc173})                  # ``je reject``: the original condition holds when the word differs from the value
# ---- the successor sites ----
EPOCH_SEED, ENTRY_SELECT, ENTRY_GATE, BINDING, PERMIT = 0x16016d5, 0x160339a, 0x16033c0, 0x1605a76, 0x162d008
EPOCH_DONE, EPOCH_REFUSE = 0x16016df, 0x1601186
SELECT_DONE, GATE_DONE, ENTRY_CANCEL = 0x160339f, 0x16033da, 0x160349d
BINDING_DONE, BINDING_REFUSE = 0x1605a83, 0x1604955
PERMIT_PRIOR, PERMIT_DONE = 0x15ec059, 0x15ec91f
SUCCESSOR = {EPOCH_SEED: bytes.fromhex('c705881a580101000000'), ENTRY_SELECT: bytes.fromhex('b934e0d000'),
             ENTRY_GATE: bytes.fromhex('833d00b0d100000f85d0000000833d08b0d100000f85c3000000'), BINDING: bytes.fromhex('833d1800d200020f85d2eeffff'), PERMIT: bytes.fromhex('0f854bf0fbff')}
CONTEXT = {EPOCH_DONE: bytes.fromhex('a164c58b00'), EPOCH_REFUSE: bytes.fromhex('31c0c3'), SELECT_DONE: bytes.fromhex('e84e9e70ff'), GATE_DONE: bytes.fromhex('a108185801'),
           ENTRY_CANCEL: bytes.fromhex('c705201c580105000000'), BINDING_DONE: bytes.fromhex('833d1c00d200000f84'), PERMIT_PRIOR: bytes.fromhex('83f8010f82'), PERMIT_DONE: bytes.fromhex('c3'),
           0x162d000: bytes.fromhex('a13ca0d00083f806')}
C, EPOCH, Z, J, Q = 0x1581800, 0x1581a80, 0x1581b00, 0x1581dc0, 0xd20000
HOOK_SPANS = ((0x15601ae, 13), (0x156021a, 13), (0x158008d, 13), (0x160105d, 13), (0x16020f6, 13), (0x1602165, 13), (0x1602566, 13), (0x15fc173, 13),
              (EPOCH_SEED, 10), (ENTRY_SELECT, 5), (ENTRY_GATE, 26), (BINDING, 13), (PERMIT, 6))


def original(site):
    """The exact accepted instruction bytes of one gate: ``cmp dword ptr [a],v ; jne reject`` (``je`` for a negated gate) repeated."""
    compares, reject, _ = GATES[site]
    out = b''
    for i, (address, value) in enumerate(compares):
        end = site + 13 * (i + 1)
        out += bytes.fromhex('833d') + address.to_bytes(4, 'little') + bytes([value]) + bytes([0x0f, 0x84 if site in NEGATED else 0x85]) + ((reject - end) & 0xffffffff).to_bytes(4, 'little')
    return out


def verify(raw):
    for address, expected in (*SUCCESSOR.items(), *CONTEXT.items()):
        at = offset(raw, address, len(expected))
        if raw[at:at + len(expected)] != expected:
            raise ValueError(f'Exact accepted first-Bunker successor bytes required at {address:#x}')
    for site in GATES:
        expected = original(site)
        at = offset(raw, site, len(expected))
        if raw[at:at + len(expected)] != expected:
            raise ValueError(f'Exact accepted New-episode gate required at {site:#x}')


def source():
    text = '''.intel_syntax noprefix
.section .text,"ax"
.global gate_15601ae,gate_156021a,gate_158008d,gate_160105d,gate_16020f6,gate_1602165,gate_1602566,gate_15fc173,lm_session,lm_end
.global epoch_seed,entry_select,entry_gate,binding,permit_record,successor_ok
'''
    for site, (compares, reject, predicate) in GATES.items():
        cont = site + 13 * len(compares)
        miss = 'je' if site in NEGATED else 'jne'
        checks = ''.join(f' cmp dword ptr [{address:#x}],{value}\n {miss} alt_{site:x}\n' for address, value in compares)
        # Original conditions first.  Otherwise the predicate (EAX preserved around it).  On either accept path EFLAGS are those of a passed equality, the
        # original fall-through state; a refusal leaves through the original reject target.
        text += f'''gate_{site:x}:
 pushfd
{checks} popfd
 cmp eax,eax
 jmp {cont:#x}
alt_{site:x}:
 push eax
 call lm_{predicate}
 test eax,eax
 pop eax
 jnz pass_{site:x}
 popfd
 jmp {reject:#x}
pass_{site:x}:
 popfd
 cmp eax,eax
 jmp {cont:#x}
'''
    # Predicates: EAX = 1 / 0, every other register preserved.
    return text + f'''
lm_session:
 cmp dword ptr [{COOP:#x}],1
 jne lm_no
 cmp dword ptr [{ROUTER_STATE:#x}],0
 jne lm_no
 cmp dword ptr [{FLOW_MODE:#x}],1
 jne lm_no
 cmp dword ptr [{LOAD_EPISODE:#x}],1
 jne lm_no
 cmp dword ptr [{NEW_EPISODE:#x}],0
 jne lm_no
 cmp dword ptr [{JOIN_EPISODE:#x}],0
 jne lm_no
 cmp dword ptr [{H_STATE:#x}],3
 jne lm_no
 cmp dword ptr [{RESPONSE_CONTEXT:#x}],5
 jne lm_no
 mov eax,1
 ret
lm_end:
 call lm_session
 test eax,eax
 jz lm_no
 cmp dword ptr [{LOBBY_CONTEXT:#x}],5
 jne lm_no
 cmp dword ptr [{S:#x}],3
 jne lm_no
 mov eax,[{WORLD:#x}]
 cmp dword ptr [{HANDOFF_STATE:#x}],3
 jne lm_world
 mov eax,[{HANDOFF_WORLD:#x}]
lm_world:
 test eax,eax
 jz lm_no
 cmp eax,[{S_WORLD:#x}]
 jne lm_no
 mov eax,1
 ret
lm_session_record:
 call lm_session
 test eax,eax
 jz lm_no
 mov eax,[{H_COUNTER:#x}]
 mov [{SNAPSHOT:#x}],eax
 mov eax,1
 ret
lm_session_counter:
 call lm_session
 test eax,eax
 jz lm_no
 mov eax,[{H_COUNTER:#x}]
 cmp eax,[{SNAPSHOT:#x}]
 jne lm_no
 mov eax,1
 ret
lm_no:
 xor eax,eax
 ret

# Capture epoch (the owned capture just recorded its process id and time stamp): a loaded first mission continues from its admitted Load generation.
epoch_seed:
 pushfd
 cmp dword ptr [{LOAD_EPISODE:#x}],1
 jne epoch_fresh
 push eax
 call lm_session
 test eax,eax
 jz epoch_refused
 mov eax,[{H + 8:#x}]
 test eax,eax
 jz epoch_refused
 cmp eax,-1
 je epoch_refused
 mov eax,[{H + 16:#x}]
 cmp eax,[{EPOCH + 16:#x}]
 jne epoch_refused
 mov eax,[{H + 8:#x}]
 mov [{EPOCH + 8:#x}],eax
 pop eax
 popfd
 jmp {EPOCH_DONE:#x}
epoch_refused:
 pop eax
 popfd
 jmp {EPOCH_REFUSE:#x}
epoch_fresh:
 mov dword ptr [{EPOCH + 8:#x}],1
 popfd
 jmp {EPOCH_DONE:#x}

# Before the retained save selection is replaced.
entry_select:
 pushfd
 push eax
 call successor_ok
 test eax,eax
 pop eax
 jz select_cancel
 popfd
 mov ecx,{FLOW + 52:#x}
 jmp {SELECT_DONE:#x}
select_cancel:
 popfd
 jmp {ENTRY_CANCEL:#x}

# The accepted "no Load has happened" gate, widened to the authorized loaded successor.
entry_gate:
 push eax
 call successor_ok
 test eax,eax
 pop eax
 jz {ENTRY_CANCEL:#x}
 jmp {GATE_DONE:#x}

# EAX = 1 for a New campaign that has made no Load, or for the loaded first mission whose own capture is about to be rehosted.
successor_ok:
 cmp dword ptr [{LOAD_EPISODE:#x}],1
 je successor_loaded
 cmp dword ptr [{H:#x}],0
 jne successor_no
 cmp dword ptr [{H + 8:#x}],0
 jne successor_no
 mov eax,1
 ret
successor_loaded:
 cmp dword ptr [{NEW_EPISODE:#x}],0
 jne successor_no
 cmp dword ptr [{JOIN_EPISODE:#x}],0
 jne successor_no
 cmp dword ptr [{H:#x}],3
 jne successor_no
 cmp dword ptr [{RESPONSE_CONTEXT:#x}],5
 jne successor_no
 mov eax,[{H + 8:#x}]
 test eax,eax
 jz successor_no
 cmp eax,-1
 je successor_no
 cmp eax,[{C + 8:#x}]
 jne successor_no
 mov eax,[{H + 16:#x}]
 cmp eax,[{C + 24:#x}]
 jne successor_no
 cmp dword ptr [{S:#x}],3
 jne successor_no
 mov eax,[{S_WORLD:#x}]
 test eax,eax
 jz successor_no
 cmp eax,[{HANDOFF_WORLD:#x}]
 jne successor_no
 cmp eax,[{Z + 24:#x}]
 jne successor_no
 mov eax,1
 ret
successor_no:
 xor eax,eax
 ret

# Replacement binding of the mission-one source (both roles; EFLAGS are those of the caller's passed compare afterwards).
binding:
 mov eax,[{J + 16:#x}]
 test eax,eax
 jz binding_first
 cmp eax,-1
 je binding_refused
 inc eax
 cmp eax,[{Q + 24:#x}]
 jne binding_refused
 mov eax,[{J + 20:#x}]
 cmp eax,[{Q + 28:#x}]
 jne binding_refused
 push esi
 push edi
 push ecx
 cld
 mov esi,{Q + 48:#x}
 mov edi,{J + 40:#x}
 mov ecx,4
 repe cmpsd
 je binding_replayed
 mov esi,{Q + 84:#x}
 mov edi,{J + 56:#x}
 mov ecx,8
 repe cmpsd
 je binding_replayed
 pop ecx
 pop edi
 pop esi
 jmp {BINDING_DONE:#x}
binding_replayed:
 pop ecx
 pop edi
 pop esi
 jmp {BINDING_REFUSE:#x}
binding_first:
 cmp dword ptr [{Q + 24:#x}],2
 jne binding_refused
 jmp {BINDING_DONE:#x}
binding_refused:
 jmp {BINDING_REFUSE:#x}

# Ready/Start permit, lobby context not 6 (the accepted latch already required an idle receipt, co-op, EAX = the context): a context-5 Load records its generation for the mission-one successor.
permit_record:
 cmp eax,5
 jne {PERMIT_PRIOR:#x}
 cmp dword ptr [0x8bc384],0
 jne {PERMIT_DONE:#x}
 mov eax,[{Q + 8:#x}]
 test eax,eax
 jz {PERMIT_DONE:#x}
 cmp eax,[{FLOW + 16:#x}]
 jne {PERMIT_DONE:#x}
 cmp eax,[0xd0a00c]
 jne {PERMIT_DONE:#x}
 cmp dword ptr [0xd0a000],2
 jne {PERMIT_DONE:#x}
 mov eax,[0xd0a008]
 test eax,eax
 jz {PERMIT_DONE:#x}
 cmp eax,[{Q + 12:#x}]
 jne {PERMIT_DONE:#x}
 cmp dword ptr [{Q + 4:#x}],1
 jne permit_guest
 cmp dword ptr [{Q:#x}],5
 jne {PERMIT_DONE:#x}
 cmp dword ptr [{FLOW + 4:#x}],1
 jne {PERMIT_DONE:#x}
 jmp permit_copy
permit_guest:
 cmp dword ptr [{Q + 4:#x}],2
 jne {PERMIT_DONE:#x}
 cmp dword ptr [{Q:#x}],4
 jne {PERMIT_DONE:#x}
 cmp dword ptr [{FLOW + 4:#x}],3
 jne {PERMIT_DONE:#x}
permit_copy:
 cmp dword ptr [{Q + 24:#x}],0
 je {PERMIT_DONE:#x}
 cld
 mov esi,{Q + 24:#x}
 mov edi,{J + 16:#x}
 mov ecx,6
 rep movsd
 mov esi,{Q + 48:#x}
 mov edi,{J + 40:#x}
 mov ecx,4
 rep movsd
 mov esi,{Q + 84:#x}
 mov edi,{J + 56:#x}
 mov ecx,16
 rep movsd
 jmp {PERMIT_DONE:#x}
'''


def build(address):
    from tools.campaign_freeport_debrief_patch import assemble
    machine, symbols = assemble(source(), address, 'gate_15601ae')
    if len(machine) > hotfix.PAGE:
        raise ValueError('Bounded M1 continuation page required')
    return machine + bytes(hotfix.PAGE - len(machine)), symbols


def plan(raw):
    verify(raw)
    machine, symbols = build(hotfix.next_page_address(raw))
    patches = [(site, b'\xe9' + hotfix.rel32(site, symbols[f'gate_{site:x}']) + b'\x90' * 8) for site in GATES]
    for site, name in ((EPOCH_SEED, 'epoch_seed'), (ENTRY_SELECT, 'entry_select'), (ENTRY_GATE, 'entry_gate'), (BINDING, 'binding')):
        patches.append((site, b'\xe9' + hotfix.rel32(site, symbols[name]) + b'\x90' * (len(SUCCESSOR[site]) - 5)))
    # The permit keeps its ``jne`` (context 6 still falls through); only the destination of the other contexts changes.
    patches.append((PERMIT, b'\x0f\x85' + (symbols['permit_record'] - (PERMIT + 6)).to_bytes(4, 'little', signed=True)))
    return machine, patches


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)
