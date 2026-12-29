"""First Host departure from a cold-loaded cooperative world map.

Builds on the confirmed cold-map image. Releases the original map inputs only
for the Host, only while the current Guest apply receipt qualifies
(``campaign_cold_map_confirmation.confirmed``), and lets the original
``check_host`` encounter-departure path run on a terminal receipt (``B``)
derived from the live cold Load lease instead of a warm export. The immutable
departure record of the retained map package, bound through its map receipt,
remains the only ownership lineage. A lease-bound ``depart-ready.bin`` written
by ``campaign_cold_map_departure_worker`` is still required and compared
natively against the same lease.
"""

import struct

from tools import campaign_cold_map_confirmation as confirm
from tools import campaign_cold_map_entry as entry
from tools import campaign_map_transition as maps
from tools import campaign_runtime_rockfalls_entry as story
from tools.campaign_freeport_debrief_patch import assemble


PARENT_SHA = 'e63a8c9ae14a916fe4baca132799bbd5fb5768c9a0c62b267b8108ac49d8a4da'
DATA = confirm.DATA + confirm.STATE_BYTES
STATE_BYTES = 256
FIELDS = ('armed', 'arm_calls', 'arm_refusals', 'released_calls', 'held_calls',
          'resume_calls', 'resume_taken', 'guest_armed', 'guest_retired',
          'guest_qualified', 'guest_story_context')
TERMINAL = 0x15a3000
SELECT_JNE = 0x161c014
SELECT_JNE_BYTES = bytes.fromhex('0f853a10ffff')
COUNT_JNE = 0x161c1aa
COUNT_JNE_BYTES = bytes.fromhex('0f852b15ffff')
PRIOR_OTHER = 0x160d054
SHARED_DEPARTURE = 0x160d458
NOT_READY = 0x160d730
COUNT_COMPARE = 0x160d6db
RESUME_JNE = 0x161c1e4
SOURCE = confirm.scope.reconnect.DATA + 504
TARGET = SOURCE + 4
COLD_SOURCE = 6
ENCOUNTER_SOURCE = 4
APPLY_SITE = confirm.APPLY_CALL
RESUME_JNE_BYTES = bytes.fromhex('0f856c82f9ff')
RESUME_NEXT = 0x15b4053
RESUME_DONE = 0x15b4456
COMMITTED = TERMINAL + 0x280


def snapshot(memory):
    size = 4 * len(FIELDS)
    return dict(zip(FIELDS, struct.unpack(f'<{len(FIELDS)}I', memory.read(DATA, size))))


def code(address, *, confirmed, live, applied, ordinary, held, scope_current, scope_bad, story_stage):
    gates = ''
    for name, field in (('mouse', 16), ('destination', 16), ('admission', 12)):
        gates += f'''
.global {name}_gate
{name}_gate:
 pushfd
 cmp dword ptr [E],2
 jne {name}_held
 cmp dword ptr [A+4],1
 jne {name}_held
 cmp ecx,[A+{field}]
 jne {name}_held
 call allow
 test eax,eax
 jz {name}_held
 inc dword ptr [S+12]
 popfd
 jmp {ordinary[name]:#x}
{name}_held:
 inc dword ptr [S+16]
 popfd
 jmp {held[name]:#x}
'''
    return assemble(f'''.intel_syntax noprefix
.section .text,"ax"
.global cold_select,cold_count,cold_resume,guest_applied,qualify_j,promote_source,allow,arm,mouse_gate,destination_gate,admission_gate
.equ A,{maps.DATA:#x}
.equ E,{entry.DATA:#x}
.equ S,{DATA:#x}
.equ B,{TERMINAL:#x}
.equ CC,{COMMITTED:#x}
.equ H,0xd1b000
.equ F,0xd0e000
.equ W,{confirm.updates.DATA:#x}
.equ J,{confirm.scope.reconnect.DATA:#x}
.equ CTX,0xd02000
.equ R,{confirm.DATA + 512:#x}

# Qualification prepares the reconnect while the same cold map is still
# live. Keep the remaining scope checks in force for both cold phases.
cold_reconnect_phase:
 cmp dword ptr [J],1
 je {scope_current:#x}
 cmp dword ptr [J],2
 je {scope_current:#x}
 jmp {scope_bad:#x}

# Current Guest receipt, tested from the map UI thread. The Provider callback
# owns the same scratch under R+176, so a busy lock simply refuses this event.
allow:
 pushad
 xor eax,eax
 mov edx,1
 lock cmpxchg [R+176],edx
 jne allow_no
 cld
 call {confirmed:#x}
 mov dword ptr [R+176],0
 mov [esp+28],eax
 popad
 ret
allow_no:
 mov dword ptr [esp+28],0
 popad
 ret

# Reached only when the original encounter-return selector found context != 4.
# A cold map lease with a current Guest receipt takes the original shared
# encounter departure; anything else keeps the previous M1 route.
cold_select:
 cmp dword ptr [CTX],0
 jne prior
 cmp dword ptr [A],2
 jne prior
 cmp dword ptr [A+4],1
 jne prior
 cmp ecx,[A+12]
 jne prior
 cmp dword ptr [E],2
 jne prior
 call arm
 test eax,eax
 jz not_ready
 jmp {SHARED_DEPARTURE:#x}
not_ready:
 jmp {NOT_READY:#x}
prior:
 jmp {PRIOR_OTHER:#x}

# Derive the terminal receipt from the live cold lease. Refuses unless every
# object still names the actual Load epoch, never overwrites foreign state.
arm:
 pushad
 inc dword ptr [S+4]
 call allow
 test eax,eax
 jz arm_no
 cmp dword ptr [H],3
 jne arm_no
 cmp dword ptr [E+4],1
 jne arm_no
 cmp dword ptr [E+32],3
 jne arm_no
 mov eax,[0x8bc564]
 test eax,eax
 jz arm_no
 cmp eax,[A+0x1c]
 jne arm_no
 cmp eax,[E+28]
 jne arm_no
 mov edx,[0x8bdd2c]
 cmp edx,[E+24]
 jne arm_no
 mov edx,[A+8]
 cmp edx,[F+16]
 jne arm_no
 cmp dword ptr [F+4],1
 jne arm_no
 cmp dword ptr [B],0
 je arm_fill
 cmp dword ptr [B],4
 jne arm_no
 cmp dword ptr [S],1
 jne arm_no
arm_fill:
 call qualify_j
 mov [B+4],eax
 mov eax,[0x8bc384]
 mov [B+8],eax
 mov [B+12],edx
 mov dword ptr [B+16],1
 mov eax,[H+8]
 mov [B+20],eax
 mov dword ptr [B+48],1
 mov byte ptr [B+52],1
 mov dword ptr [B+60],0
 mov eax,[0x8bdd2c]
 mov [B+64],eax
 mov dword ptr [B+640],0
 mov dword ptr [B],4
 mov dword ptr [S],1
 popad
 mov eax,1
 ret
arm_no:
 inc dword ptr [S+8]
 popad
 xor eax,eax
 ret

# The portable party count has no native source on a map. The record digest in
# the lease-bound acknowledgment fixes it and the worker verified it against the
# retained map receipt's party before writing the file.
cold_count:
 cmp dword ptr [S],1
 jne to_compare
 cmp dword ptr [CTX],0
 jne to_compare
 cmp dword ptr [J+504],{COLD_SOURCE}
 jne to_compare
 mov eax,[edi+0x38]
 mov [B+24],eax
to_compare:
 jmp {COUNT_COMPARE:#x}

# Same map qualification as the reconnect poll (qualify_map), whose pump is
# not driven by the cold map modal: identical identity checks against the cold
# update context (0 = restored mode-zero map; the warm M1 map is 1). Either
# role; the retained receipt is the only state advanced (1 -> 2).
qualify_j:
 pushad
 cmp dword ptr [J],1
 jne qualify_no
 mov eax,[A+4]
 mov edx,1
 cmp eax,1
 je qualify_role
 mov edx,2
qualify_role:
 cmp [J+4],edx
 jne qualify_no
 cmp eax,[W+24]
 jne qualify_no
 mov ecx,[W+12]
 cmp ecx,[J+8]
 jne qualify_no
 mov ecx,[W+28]
 cmp ecx,[J+12]
 jne qualify_no
 cmp dword ptr [W+40],0
 jne qualify_no
 mov eax,[W+4]
 mov [J+140],eax
 mov eax,[W+16]
 mov [J+144],eax
 mov eax,[W+20]
 mov [J+148],eax
 mov eax,[W+8]
 mov [J+152],eax
 mov dword ptr [J],2
 inc dword ptr [S+36]
qualify_no:
 popad
 ret

# Use the shared map-return reconnect route after the cold map closes.
# EAX is the Host's committed destination or the Guest's expected story step.
# In the latter case the existing bound successor check also accepts an
# original landscape lobby, as it does after an ordinary map return.
promote_source:
 cmp dword ptr [J+504],{COLD_SOURCE}
 jne promote_done
 mov dword ptr [J+504],{ENCOUNTER_SOURCE}
 mov [J+508],eax
promote_done:
 ret

# Guest side of the same lease. The Guest holds no portable party, so its
# terminal receipt is only the retained map identity: state 3 while the map is
# open (the existing reconnect loss gate requires it), state 6 once the original
# map modal has returned. Armed only from the apply path of a current cold map.
guest_applied:
 call {applied:#x}
 pushad
 cmp dword ptr [A+4],38
 jne guest_done
 cmp dword ptr [A],2
 jne guest_done
 cmp dword ptr [E],2
 jne guest_done
 cmp dword ptr [B],0
 jne guest_done
 call {live:#x}
 test eax,eax
 jz guest_done
 mov eax,[0x8bc564]
 cmp eax,[A+0x1c]
 jne guest_done
 mov [B+4],eax
 mov eax,[0x8bc384]
 mov [B+8],eax
 mov eax,[A+8]
 mov [B+12],eax
 mov dword ptr [B+16],38
 mov eax,[0x8bdd2c]
 mov [B+64],eax
 mov dword ptr [B],3
 mov dword ptr [S+28],1
 # Read the same original CAM stage as the warm map before losing the old
 # session. The Guest never chooses its destination from a new lobby alone.
 call {story_stage:#x}
 mov [S+40],eax
 call qualify_j
guest_done:
 popad
 ret

cold_resume:
 inc dword ptr [S+20]
 cmp dword ptr [CTX],0
 jne resume_done
 cmp dword ptr [J+504],{COLD_SOURCE}
 jne resume_done
 cmp dword ptr [A+4],38
 jne host_resume
 cmp dword ptr [A],3
 jne resume_done
 cmp dword ptr [B],3
 jne resume_done
 cmp dword ptr [S+28],1
 jne resume_done
 mov dword ptr [B],6
 mov dword ptr [S+28],0
 inc dword ptr [S+32]
 mov eax,[S+40]
 mov dword ptr [S+40],0
 test eax,eax
 jnz guest_promote
 mov eax,{ENCOUNTER_SOURCE}
guest_promote:
 call promote_source
 # The reconnect 'returned' hook (returned_body) is not on the cold path:
 # publish the same flag under its same conditions.
 cmp dword ptr [J],4
 jne resume_done
 cmp dword ptr [J+4],2
 jne resume_done
 mov eax,[A+8]
 cmp eax,[J+8]
 jne resume_done
 mov dword ptr [J+156],1
 jmp resume_done
host_resume:
 cmp dword ptr [S],1
 jne resume_done
 cmp dword ptr [CC],2
 jb resume_done
 cmp dword ptr [CC],4
 ja resume_done
 cmp dword ptr [A],3
 jne resume_done
 cmp dword ptr [A+4],1
 jne resume_done
 cmp dword ptr [A+20],4
 jne resume_done
 # The original map modal has returned its committed selection to the Host
 # lease: retire the departure receipt exactly as the warm ending hook does.
 cmp dword ptr [B],6
 je resume_check
 cmp dword ptr [B],4
 jne resume_done
 mov dword ptr [B],6
resume_check:
 push eax
 mov eax,[CC]
 call promote_source
 pop eax
 mov dword ptr [S],0
 inc dword ptr [S+24]
 jmp {RESUME_NEXT:#x}
resume_done:
 jmp {RESUME_DONE:#x}
{gates}
''', address, 'cold_select')


def overlay(raw):
    """Append one bounded page; every earlier hold remains for non-Host peers."""
    cold = confirm.scope.retention.entry.cold
    if cold.pe.sha(raw) != PARENT_SHA:
        raise ValueError('Exact paired-verified Guest-confirmation image required')
    return _append(raw)


def _append(raw):
    cold = confirm.scope.retention.entry.cold
    sections = cold.pe.sections(raw)
    _, optional, table = cold.pe.pe._headers(raw)
    last = sections[-1]
    address = last.address + last.size
    state = cold.lifecycle.offset(raw, DATA, STATE_BYTES)
    if (last.name != '.rtfp' or last.flags != 0x60000020 or last.raw_size != last.size
            or last.raw + last.raw_size != len(raw)
            or cold.pe.BASE + struct.unpack_from('<I', raw, optional+56)[0] != address
            or any(raw[state:state+STATE_BYTES])):
        raise ValueError('Exact bounded departure placement/storage required')
    confirmation_start = address - 2*cold.PAGE
    scope_start = confirmation_start - cold.PAGE
    scope_machine, scope_labels = confirm.scope.code(scope_start)
    _, confirm_labels = confirm.code(confirmation_start, cold_live=scope_labels['cold_live'])
    phase = scope_labels['live_reconnect_phase']
    scope_current = scope_labels['live_reconnect_current']
    phase_bytes = scope_machine[phase-scope_start:scope_current-scope_start]
    if len(phase_bytes) < 5:
        raise ValueError('Exact cold-map reconnect phase placement required')
    stage_machine, stage_labels = story.code()[0]['stage']
    story_stage = stage_labels['stage']
    stage_offset = cold.lifecycle.offset(raw, story_stage, len(stage_machine))
    if raw[stage_offset:stage_offset+len(stage_machine)] != stage_machine:
        raise ValueError('Exact original campaign stage helper required')
    ordinary, held, sites = {}, {}, []
    for name, site, old, _, _ in entry.INPUTS:
        at = cold.lifecycle.offset(raw, site, 6)
        current = raw[at:at+6]
        if current[0] != 0xe9 or current[5] != 0x90:
            raise ValueError(f'Exact input hold predecessor required at {site:#x}')
        held[name] = site + 5 + struct.unpack_from('<i', current, 1)[0]
        ordinary[name] = site + 5 + struct.unpack_from('<i', bytes.fromhex(old), 1)[0]
        sites.append((name, site, 6))
    machine, labels = code(address, confirmed=confirm_labels["confirmed"],
                           live=confirm_labels["live"], applied=confirm_labels["applied"],
                           ordinary=ordinary, held=held, scope_current=scope_current,
                           scope_bad=scope_labels['bad'], story_stage=story_stage)
    if not 0 < len(machine) <= cold.PAGE:
        raise ValueError('Bounded cold departure overlay required')
    out = bytearray(raw)
    at = cold.lifecycle.offset(raw, phase, len(phase_bytes))
    if raw[at:at+len(phase_bytes)] != phase_bytes:
        raise ValueError('Exact cold-map reconnect phase predecessor required')
    out[at:at+len(phase_bytes)] = (b'\xe9' + struct.pack('<i', labels['cold_reconnect_phase']-phase-5)
                                    + b'\x90'*(len(phase_bytes)-5))
    for name, site, width in sites:
        at = cold.lifecycle.offset(raw, site, width)
        out[at:at+width] = (b'\xe9' + struct.pack('<i', labels[name+'_gate']-site-5)
                            + b'\x90'*(width-5))
    at = cold.lifecycle.offset(raw, APPLY_SITE, 5)
    if raw[at:at+5] != b'\xe8' + struct.pack('<i', confirm_labels['applied']-APPLY_SITE-5):
        raise ValueError('Exact Guest apply predecessor required')
    out[at:at+5] = b'\xe8' + struct.pack('<i', labels['guest_applied']-APPLY_SITE-5)
    for site, expected, label in ((SELECT_JNE, SELECT_JNE_BYTES, 'cold_select'),
                                  (COUNT_JNE, COUNT_JNE_BYTES, 'cold_count'),
                                  (RESUME_JNE, RESUME_JNE_BYTES, 'cold_resume')):
        at = cold.lifecycle.offset(raw, site, 6)
        if raw[at:at+6] != expected:
            raise ValueError(f'Exact departure predecessor required at {site:#x}')
        out[at:at+6] = b'\x0f\x85' + struct.pack('<i', labels[label]-site-6)
    out += machine.ljust(cold.PAGE, b'\0')
    header = table + (len(sections)-1)*40
    for field in (8, 16):
        struct.pack_into('<I', out, header+field, last.size+cold.PAGE)
    for field in (4, 56):
        struct.pack_into('<I', out, optional+field,
                         struct.unpack_from('<I', raw, optional+field)[0]+cold.PAGE)
    out = bytes(out)
    cold.pe.sections(out)
    return out
