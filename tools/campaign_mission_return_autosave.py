"""Alpha 5 layer: the automatic recovery save of a mission ending, and no world-map Save before its departure record.

Between a mission ending and the next Bunker or mission arrival there was no chooser checkpoint: a defeat or a crash in an
encounter on the way home lost the mission (``poc/alpha5-departure/ALPHA5_DEPARTURE_CHECKPOINT_INVESTIGATION.md``, C1).
The map autosave of an authored encounter return (``campaign_map_autosave``) already holds travel, waits for a private
launcher request, calls the stock map QuickSave with a private output name and records the result.  This layer gives that
same mechanism a second scope, the Host's mission-return world map, and changes nothing else in it:

* ``scope``: the autosave's scope routine first tests the mission-return scope (unified context 2 or 3, the ending's map
  modal on this Host, the Load finished, the ending's handoff record exported with one successful writer call and no
  error, the exported World, game, client and campaign manager still the live ones, one to six living soldiers, the map
  objects exact, the manager in world-map mode with an empty map path).  Otherwise the original encounter-return tests
  run unchanged.  Nothing is required of the Guest.
* ``frame``: the lease frame of that scope binds the Load (sequence, process, epoch), the session episode, the context and
  the ending's export (World, game, client, manager, tick, living count) under its own magic ``FTCMRT01``; an encounter
  return builds exactly the original frame.  The launcher writes the request only after it has published the completion
  checkpoint and the mission-return departure record and acknowledgment (``campaign_mission_return_checkpoint``), so the
  save always follows the record.  Travel is released when the save ends or after the existing 12 s bound.

The manual-save race (the investigation's D1): a chooser Save on the mission-return map in the seconds before the
departure record rewrote the live campaign, so the record was never published and the save could never be loaded.  At the
chooser's writer call (``0x4be496``) the Host's world-map Save in context 2 or 3 is now admitted only when the departure
acknowledgment of this ending exists (``depart-ready.bin`` bound to this process, Load, epoch, episode, the ending's
export and its living count); otherwise it takes the earlier guard's refusal (the stock "Failed to save file"), counted at
``RETURN_SAVE``.  Every other Save continues into the chain exactly as before.  The launcher also tolerates a world-map
re-save of the campaign while it publishes the record (``campaign_mission_return_departure.publish``).

No assembler is imported by the launcher: ``snapshot``, ``request_frame``, ``output_path`` and the constants are plain.
"""
import struct

from tools import campaign_alpha5_state as alpha5
from tools import campaign_map_autosave as autosave

MAGIC = b'FTCMRT01'
FRAME = autosave.FRAME                              # magic, sequence, pid, episode, context, world, game, client,
                                                    # manager, tick, living count, Load epoch (16 bytes)
STATE = autosave.STATE                              # the accepted autosave's state: +0 state, +4 size, +8 error, +12 calls
SAVED = STATE + 32                                  # its lease frame
RETURN_SAVE = alpha5.RETURN_SAVE                    # +0 refused Saves (departure not ready), +4 admitted Saves
SAVE_SITE = 0x4be496                                # the chooser's call of the campaign writer (thiscall, 5 arguments)
# The accepted autosave page (layer campaign_map_autosave) on the Alpha 5 image, verified by ``accepted``:
SCOPE, SCOPE_BYTES = 0x16210a0, bytes.fromhex('833d00809400010f85ed020000')   # cmp [0x948000],1 ; jne no_scope
NO_SCOPE = 0x162139a
FRAME_SITE, FRAME_PAIRS = 0x16213be, 14             # 14 x (mov eax,[source] ; mov [N+8+4i],eax), 10 bytes each
# Literal constant (the launcher has no assembler); verified against the layer in the tests.
HOOK_SPANS = ((SAVE_SITE, 5), (SCOPE, len(SCOPE_BYTES)), (FRAME_SITE, 10))
ENCOUNTER_FIELDS = ('L+8', 'L+16', 'E+12', 'D+20', 'D+4', 'D+8', 'D+12', 'B+64', 'D+24', 'B+84',
                    'L+20', 'L+24', 'L+28', 'L+32')
RETURN_FIELDS = ('L+8', 'L+16', 'E+12', '0xd02000', 'B+4', 'B+8', 'B+12', 'B+64', 'B+20', 'B+84',
                 'L+20', 'L+24', 'L+28', 'L+32')


def request_frame(census, living):
    """The launcher's request for the live mission-return lease, composed from its own census (never echoed)."""
    load = census.get('coop_load_host') or {}
    terminal = census.get('goal05_mission_handoff') or {}
    episode = (census.get('session_lifecycle') or {}).get('episode')
    utc = bytes.fromhex(load.get('epoch_utc') or '')
    fields = (load.get('sequence'), load.get('native_pid'), episode, census.get('unified_context'),
              *(terminal.get(name) for name in ('world', 'game', 'client', 'manager', 'tick')), living)
    if (any(type(n) is not int or not 0 < n <= 0xffffffff for n in fields)
            or fields[3] not in (2, 3) or not 1 <= living <= 6
            or len(utc) != 16 or utc == bytes(16)):
        raise ValueError('Bounded mission-return map write scope required')
    return FRAME.pack(MAGIC, *fields, utc)


def output_path(frame):
    magic, sequence, pid, *tail = FRAME.unpack(frame)
    if magic != MAGIC:
        raise ValueError('Exact mission-return map writer frame required')
    stamp = ''.join(f'{word:08x}' for word in struct.unpack('<4I', tail[-1]))
    return f'{autosave.OUTPUT}{pid:08x}-{sequence:08x}-{stamp}.sav'


def snapshot(memory):
    """The shared autosave state while it serves a mission-return lease, and the Save gate's counters."""
    refused, admitted = struct.unpack('<2I', memory.read(RETURN_SAVE, 8))
    status = memory.read(STATE, 32)
    frame = memory.read(SAVED, FRAME.size)
    if memory.read(STATE, 32) != status or memory.read(SAVED, FRAME.size) != frame:
        return dict(lease=None, refused=refused, admitted=admitted)
    state, size, error, calls, *_ = struct.unpack('<8I', status)
    lease = None
    if frame[:8] == MAGIC and state in (1, 2, 3, 4):
        lease = dict(state=state, frame=frame.hex(), size=size, error=error, calls=calls,
                     success=state == 3 and 0 < size and not error and calls == 1)
    return dict(lease=lease, refused=refused, admitted=admitted)


def accepted(raw):
    """(autosave page, Save chain head, Save refusal) after proving the pages this layer extends are exactly the accepted ones."""
    from tools import campaign_hotfix_layer as hotfix
    from tools import campaign_map_save_names as names
    from tools.campaign_session_lifecycle import offset
    writer = hotfix.jump_target(raw, autosave.CALL)
    page = writer & ~(hotfix.PAGE - 1)
    machine, labels = autosave.code(page)
    at = offset(raw, page, len(machine))
    if labels['writer'] != writer or raw[at:at + len(machine)] != machine:
        raise ValueError('Exact accepted map autosave page required')             # also refuses a second application
    if (labels['scope'], labels['no_scope']) != (SCOPE, NO_SCOPE) or machine[SCOPE - page:][:len(SCOPE_BYTES)] != SCOPE_BYTES:
        raise ValueError('Exact accepted map autosave scope entry required')
    if machine.count(pairs(ENCOUNTER_FIELDS)) != 1 or page + machine.find(pairs(ENCOUNTER_FIELDS)) != FRAME_SITE:
        raise ValueError('Exact accepted map autosave frame source required')
    head = hotfix.jump_target(raw, SAVE_SITE)
    body = raw[offset(raw, head, hotfix.PAGE):][:hotfix.PAGE]
    found = [i for i in range(len(body) - 7) if body[i:i + 3] == b'\x61\x9d\xe9']   # popad ; popfd ; jmp
    if len(found) != 2:
        raise ValueError('Exact world-map Save name page required')
    route, previous = (head + i + 7 + struct.unpack_from('<i', body, i + 3)[0] for i in found)
    expected, entry = names.build(head, route, previous)
    if entry['names'] != head or body != expected:
        raise ValueError('Exact world-map Save name page required')
    return page, head, previous


def _addresses():
    from tools import campaign_bunker_handoff as handoff
    from tools import campaign_encounter_return_image as returned
    from tools import campaign_entry_capture as entry
    from tools import campaign_map_transition as maps
    from tools import campaign_session_lifecycle as lifecycle
    return dict(A=maps.DATA, B=handoff.DATA, D=returned.BOUNDARY, L=entry.load.DATA, E=lifecycle.DATA, F=0xd0e000)


def _source_address(field):
    if field.startswith('0x'):
        return int(field, 16)
    base, displacement = field.split('+')
    return _addresses()[base] + int(displacement)


def pairs(fields):
    """The machine code of the frame source: ``mov eax,[source]`` (A1) and ``mov [N+8+4i],eax`` (A3) for each field."""
    n = autosave.STATE + 96
    return b''.join(b'\xa1' + struct.pack('<I', _source_address(field)) + b'\xa3' + struct.pack('<I', n + 8 + 4 * i)
                    for i, field in enumerate(fields))


def source(head, previous):
    from tools import campaign_bunker_handoff as handoff
    from tools import campaign_freeport_departure as departure
    readable = handoff.cache_code()[1]['readable']
    a = _addresses()
    magic_b, = struct.unpack('<I', MAGIC[4:])
    ack_a, ack_b = struct.unpack('<2I', departure.ACK_MAGIC)

    def frame_source(fields):
        return ''.join(f' mov eax,[{field}]\n mov [N+{8 + 4 * i}],eax\n' for i, field in enumerate(fields))
    ack_compare = ''.join(f' mov eax,[{live}]\n cmp eax,[edi+{at}]\n jne ack_no\n' for live, at in (
        ('L+16', 8), ('L+8', 12), ('E+12', 16), ('L+20', 20), ('L+24', 24), ('L+28', 28), ('L+32', 32),
        ('B+4', 36), ('B+8', 40), ('B+12', 44), ('B+64', 48), ('B+20', 52), ('B+84', 56)))
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global scope_any,frame,save_gate
.equ A,{a['A']:#x}
.equ B,{a['B']:#x}
.equ D,{a['D']:#x}
.equ L,{a['L']:#x}
.equ E,{a['E']:#x}
.equ F,{a['F']:#x}
.equ N,{autosave.STATE + 96:#x}
.equ G,{RETURN_SAVE:#x}

# Jumped to from the accepted scope routine's first two instructions; ECX = the caller's map child.
scope_any:
 push ecx
 call mission_scope
 pop ecx
 test eax,eax
 jnz scope_return
 cmp dword ptr [0x948000],1
 jne {NO_SCOPE:#x}
 jmp {SCOPE + len(SCOPE_BYTES):#x}
scope_return:
 ret

# Called in place of the accepted frame source's first pair (the caller then skips the rest).
frame:
 cmp dword ptr [0xd02000],4
 je frame_encounter
 mov dword ptr [N+4],{magic_b:#x}
{frame_source(RETURN_FIELDS)} ret
frame_encounter:
{frame_source(ENCOUNTER_FIELDS)} ret

# The Host's mission-return world map, read only.  EAX = 1 in scope.
mission_scope:
 cmp dword ptr [0x948000],1
 jne ms_no
 mov eax,[0xd02000]
 cmp eax,2
 je ms_context
 cmp eax,3
 jne ms_no
ms_context:
 cmp dword ptr [A],2
 jne ms_no
 cmp dword ptr [A+4],1
 jne ms_no
 cmp ecx,[A+16]
 jne ms_no
 cmp dword ptr [F+4],1
 jne ms_no
 cmp dword ptr [L],3
 jne ms_no
 cmp dword ptr [L+8],0
 je ms_no
 mov eax,[B]
 cmp eax,4
 je ms_exported
 cmp eax,6
 jne ms_no
ms_exported:
 cmp dword ptr [B+16],1
 jne ms_no
 cmp dword ptr [B+48],1
 jne ms_no
 cmp byte ptr [B+52],1
 jne ms_no
 cmp dword ptr [B+60],0
 jne ms_no
 mov eax,[B+4]
 test eax,eax
 jz ms_no
 cmp eax,[A+28]
 jne ms_no
 cmp eax,[0x8bc564]
 jne ms_no
 mov eax,[B+8]
 test eax,eax
 jz ms_no
 cmp eax,[0x8bc384]
 jne ms_no
 mov eax,[B+12]
 test eax,eax
 jz ms_no
 cmp eax,[A+8]
 jne ms_no
 cmp eax,[F+16]
 jne ms_no
 mov eax,[B+64]
 test eax,eax
 jz ms_no
 cmp eax,[0x8bdd2c]
 jne ms_no
 cmp dword ptr [B+20],0
 je ms_no
 mov eax,[B+84]
 dec eax
 cmp eax,5
 ja ms_no
 mov eax,[A+12]
 mov edx,0x1f5
 call {readable:#x}
 test eax,eax
 jz ms_no
 mov eax,[A+12]
 cmp dword ptr [eax],0x82d2a8
 jne ms_no
 mov edx,[eax+0x1f1]
 cmp edx,[A+16]
 jne ms_no
 mov eax,edx
 mov edx,0x120
 call {readable:#x}
 test eax,eax
 jz ms_no
 mov eax,[A+16]
 cmp dword ptr [eax],0x82db04
 jne ms_no
 mov edx,[A+12]
 cmp [eax+0x14],edx
 jne ms_no
 mov eax,[B+64]
 mov edx,0x18
 call {readable:#x}
 test eax,eax
 jz ms_no
 mov eax,[B+64]
 cmp dword ptr [eax+0x14],0
 jne ms_no
 mov eax,[eax+0x10]
 sub eax,4
 mov edx,6
 call {readable:#x}
 test eax,eax
 jz ms_no
 mov eax,[B+64]
 mov eax,[eax+0x10]
 cmp dword ptr [eax-4],0
 jne ms_no
 cmp word ptr [eax],0
 jne ms_no
 mov eax,1
 ret
ms_no:
 xor eax,eax
 ret

# Entered by the chooser's call: ECX = writer object, [esp+4] = the chosen name String.
save_gate:
 pushfd
 pushad
 cld
 cmp dword ptr [0x948000],1
 jne gate_continue
 cmp dword ptr [F+4],1
 jne gate_continue
 mov eax,[0xd02000]
 cmp eax,2
 je gate_context
 cmp eax,3
 jne gate_continue
gate_context:
 mov ebp,[0x8bdd2c]
 test ebp,ebp
 jz gate_continue
 cmp [esp+24],ebp
 jne gate_continue
 cmp dword ptr [ebp+0x14],0
 jne gate_continue
 mov eax,[ebp+0x10]
 test eax,eax
 jz gate_continue
 cmp dword ptr [eax-4],0
 jne gate_continue
 cmp word ptr [eax],0
 jne gate_continue
 call ack_ready
 test eax,eax
 jnz gate_admitted
 inc dword ptr [G]
 popad
 popfd
 jmp {previous:#x}
gate_admitted:
 inc dword ptr [G+4]
gate_continue:
 popad
 popfd
 jmp {head:#x}

# EAX = 1 when the departure acknowledgment of this ending exists for this process, Load, epoch and episode.
ack_ready:
 sub esp,112
 mov edi,esp
 push 0
 push 0x80
 push 3
 push 0
 push 5
 push 0x80000000
 push offset ack_path
 call dword ptr [0x7fc118]
 cmp eax,-1
 je ack_no
 mov esi,eax
 lea edx,[edi+100]
 mov dword ptr [edx],0
 push 0
 push edx
 push {departure.ACK_SIZE + 1}
 push edi
 push esi
 call dword ptr [0x7fc0e4]
 mov [edi+104],eax
 push esi
 call dword ptr [0x7fc178]
 test eax,eax
 jz ack_no
 cmp dword ptr [edi+104],0
 je ack_no
 cmp dword ptr [edi+100],{departure.ACK_SIZE}
 jne ack_no
 cmp dword ptr [edi],{ack_a:#x}
 jne ack_no
 cmp dword ptr [edi+4],{ack_b:#x}
 jne ack_no
{ack_compare} mov eax,1
 add esp,112
 ret
ack_no:
 xor eax,eax
 add esp,112
 ret
ack_path:.asciz "{departure.ACK_PATH}"
'''


def build(address, head, previous):
    from tools.campaign_freeport_debrief_patch import assemble
    from tools import campaign_hotfix_layer as hotfix
    machine, labels = assemble(source(head, previous), address, 'scope_any')
    if len(machine) > hotfix.PAGE:
        raise ValueError('Bounded page exceeded')
    return machine + bytes(hotfix.PAGE - len(machine)), labels


def plan(raw):
    from tools import campaign_hotfix_layer as hotfix
    _, head, previous = accepted(raw)
    alpha5.verify_free(raw, RETURN_SAVE, 0x20)
    machine, labels = build(hotfix.next_page_address(raw), head, previous)
    after = FRAME_SITE + 10 * FRAME_PAIRS
    return machine, [
        (SCOPE, b'\xe9' + hotfix.rel32(SCOPE, labels['scope_any']) + b'\x90' * (len(SCOPE_BYTES) - 5)),
        (FRAME_SITE, b'\xe8' + hotfix.rel32(FRAME_SITE, labels['frame'])
         + b'\xe9' + hotfix.rel32(FRAME_SITE + 5, after)),
        (SAVE_SITE, b'\xe8' + hotfix.rel32(SAVE_SITE, labels['save_gate'])),
    ]


def _append(raw):
    from tools import campaign_hotfix_layer as hotfix
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)
