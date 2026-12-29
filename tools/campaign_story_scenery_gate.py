"""Story-mission (M4-M9) overlay: exempt the disabled ``Scenery`` controller 0 from the context-3 roster/cache validator.

Native finding (Opus, ``reviews/OPUS_M4_COOP_START_CRASH_REPORT.md``): every native story start has map units (vehicles,
ambient NPCs) filed under controller 0 because they carry no ``Player Index``.  The emitted validator on the cache page
``0x15d3000`` (``player_loop``) requires every non-human controller that owns units to be an AI controller (kind 1) holding
Actors, so it refuses controller 0, mission start throws ``mission_start`` and the clients crash.  Rock Falls and Freeport own
no such units and are unaffected.

The patch is the one proven natively in memory: the 5 bytes ``cmp ebx,1 / je human`` at ``0x15d32f6`` become a ``jmp`` to a
trampoline in the zero tail of the same page (``0x15d3700``) which skips a kind-0 controller 0 and otherwise runs the displaced
instructions.  Applied to the Alpha 3.1 image it yields a NEW executable identity; it is never part of the accepted release.
"""
from hashlib import sha256
import re
import struct

from tools import campaign_session_lifecycle as lifecycle

SITE = 0x15d32f6          # `cmp ebx,1 / je human`
TRAMPOLINE = 0x15d3700    # unused zero tail of the cache page
NEXT_CONTROLLER = 0x15d35c9   # `add esi,349 / inc ebx / cmp ebx,39 / jb player_loop`
HUMAN = 0x15d3314
CONTINUE = 0x15d32fb      # `cmp ebx,38`
DISPLACED = bytes.fromhex('83fb017419')


def _rel(origin, size, target):
    return struct.pack('<i', target - (origin + size))


def trampoline():
    # controller 0 of kind 0 (disabled Scenery) is exempt; a kind-1 controller 0 and every other controller take the
    # original path (Sol review: scope the exception to the qualified controller kind)
    code = bytearray(b'\x85\xdb')                                             # test ebx,ebx
    code += b'\x75\x00'                                                      # jnz original (patched below)
    jnz_at = len(code) - 1
    code += b'\x83\xbe\x59\x01\x00\x00\x00'                                # cmp dword ptr [esi+0x159],0
    code += b'\x0f\x84' + _rel(TRAMPOLINE + len(code), 6, NEXT_CONTROLLER)    # je next_controller (kind 0: exempt)
    code[jnz_at] = len(code) - (jnz_at + 1)
    code += b'\x83\xfb\x01'                                                    # original: cmp ebx,1
    code += b'\x0f\x84' + _rel(TRAMPOLINE + len(code), 6, HUMAN)               # je human
    code += b'\xe9' + _rel(TRAMPOLINE + len(code), 5, CONTINUE)                # jmp past the displaced pair
    return bytes(code)


# Shared-team Guest (M5/M6/M8): the emitted lobby and carry code hard-code "Guest is on team 8".  Test identity only: every
# such immediate (10 carry copies `cmp word ptr [ebx+0x39],8`, the lobby's `mov [D+20],8` and its header `cmp [edi+ecx*4],8`)
# becomes 1.  Same-length edits; each pattern must exist in the image exactly as many times as expected.
TEAM1_SITES = (('team_compare_any_base', rb'\x66\x83[\x78-\x7f]\x39\x08', 4, 17),   # cmp word ptr [reg+0x39],8 (10 via ebx + 7 other bases)
               ('lobby_guest_team', re.escape(bytes.fromhex('c70514a0d00008000000')), 6, 1),
               ('lobby_header_team', re.escape(bytes.fromhex('833c8f08')), 3, 1),
               # Opus (reviews/OPUS_TEAM1_GUEST_LOBBY_REPORT.md): the native Client's own team word, `cmp word ptr [reg+0x138],8`,
               # always directly after the Guest-seat check `cmp byte ptr [reg+0x10b],38` (or `cmp edx,38` + role 3).  23 copies:
               # the lobby-probe scope 0xd1c0b8 (which gates the Guest's load delivery binding) and the entry/carry/reconnect pages.
               ('client_team_compare', rb'\x66\x83[\xb8-\xbf]\x38\x01\x00\x00\x08', 7, 23))


def apply_team1(image):
    result = bytearray(image)
    for name, pattern, at, expected in TEAM1_SITES:
        hits = [m.start() for m in re.finditer(pattern, image, re.S) if m.start() >= 0x51e000]
        if len(hits) != expected:
            raise ValueError('Exact emitted guest-team-8 sites required: ' + name)
        for hit in hits:
            result[hit + at] = 1
    return bytes(result)


# Human-owned vehicle (M8 St. Louis: the original `vehicleAPC` entity 582 carries `Player Index 1`, so controller 1's unit list is
# [Actor, Actor, Vehicle]).  The same validator requires every node of a human controller to be an Actor and its unit count to equal
# its selection rows (pass 1) and units*123 cache bytes (pass 2); the native builder 0x4e22d0 caches Actors only.  Test identity only
# (shared-team variant): for controllers 1/38, nodes whose object is exactly a Vehicle (vtable 0x80db28) owned by that controller are
# counted beforehand and excluded from those two counts and the Actor node checks; every other check, every other controller and every
# Actor node keep the original validation.  With no human-owned vehicle the counts are unchanged (V=0).
VEHICLE_VTABLE, ACTOR_VTABLE = 0x80db28, 0x80c1d0
VEHICLE_CODE = 0x15d3740           # same zero tail, after the Scenery trampoline
TAIL_END = 0x15d4000               # end of that zero tail
# Scratch (V, census head, census object, vehicles seen so far): 0xc46700..0xc4670f of the validator's zero-filled RW page, outside every
# reference and reset range of that page (validator D+0..0xff reset by 0x15df145, bitmap 0xc46200..0xc465ff, terminal 0xc46800.. and
# the 0xc46900..0xc46fbf reset, 0xc46fc0.. page 0x15dc000).  Was 0xc46f00 (Sol Low: inside the terminal reset range).
VEHICLE_DATA = 0xc46700
READABLE = 0x15d35e2               # validator's own bounded readable(eax,edx) helper
READABLE_SIZE = 0x27               # its body (push ecx/edx, range checks, IsBadReadPtr, pop, ret); the cache copies carry identical ones
CENSUS_LIMIT = 128                 # census iteration bound (Sol final-freeze Low)
VEHICLE_READ = 0x168               # bounded Vehicle read (vtable .. owner +0x163); the native Vehicle allocation is 0x62d bytes
VEHICLE_SITES = ((0x15d3314, bytes.fromhex('83be5901000002'), 'human'),      # human: cmp dword ptr [esi+0x159],2
                 (0x15d33c5, bytes.fromhex('8b564f6bd27b'), 'cache_size'),   # pass 2: mov edx,[esi+0x4f] / imul edx,edx,123
                 (0x15d34e3, bytes.fromhex('8138d0c18000'), 'node'),         # node: cmp dword ptr [eax],Actor
                 (0x15d3580, bytes.fromhex('8b151860c400'), 'ordinal'))      # pass 2: mov edx,[node ordinal]


def vehicle_code():
    from tools.campaign_freeport_debrief_patch import assemble
    asm = f'''.intel_syntax noprefix
.section .text,"ax"
.global human,cache_size,node,ordinal
.equ V,{VEHICLE_DATA:#x}
human:
 call count_vehicles
 sub eax,[V]
 cmp dword ptr [esi+0x159],2
 jmp 0x15d331b
cache_size:
 mov edx,[esi+0x4f]
 cmp ebx,1
 je cache_human
 cmp ebx,38
 jne cache_ready
cache_human:
 sub edx,[V]
cache_ready:
 imul edx,edx,123
 jmp 0x15d33cb
node:
 cmp dword ptr [eax],{ACTOR_VTABLE:#x}
 je 0x15d34ef
 cmp ebx,1
 je node_human
 cmp ebx,38
 jne 0x15d35df
node_human:
 cmp dword ptr [eax],{VEHICLE_VTABLE:#x}
 jne 0x15d35df
 cmp dword ptr [eax+0x163],ebx
 jne 0x15d35df
 inc dword ptr [V+12]
 jmp 0x15d35a4
# Pass 2 Actor cache index: the builder (with the co-op skip below) numbers Actors only, so a human controller's Actor ordinal is the
# node ordinal minus the Vehicles already passed.  Every other controller keeps the raw ordinal.
ordinal:
 mov edx,[0xc46018]
 cmp ebx,1
 je ordinal_human
 cmp ebx,38
 jne ordinal_ready
ordinal_human:
 sub edx,[V+12]
ordinal_ready:
 jmp 0x15d3586
# Bounded census of this controller's Vehicle nodes; any malformed node ends the census (the main loop then refuses it).
# Sol Low (final freeze): the raw count is the iteration limit and the census has no backlink/visited check, so a corrupt self-linked
# node with count 0xffffffff could spin ~4e9 times.  A count above {CENSUS_LIMIT} is not a roster (the per-owner cap is 6): V=0, i.e. the
# stock Actor-only semantics, which every caller then refuses (raw count > 6).  At most {CENSUS_LIMIT} iterations otherwise.
count_vehicles:
 pushad
 xor ebx,ebx
 mov ecx,[esi+0x4f]
 cmp ecx,{CENSUS_LIMIT}
 ja census_done
 mov eax,[esi+0x4b]
 mov edx,12
 call {READABLE:#x}
 test eax,eax
 jz census_done
 mov edi,[esi+0x4b]
 mov [V+4],edi
 mov edi,[edi]
census_node:
 test ecx,ecx
 jz census_done
 cmp edi,[V+4]
 je census_done
 mov eax,edi
 mov edx,12
 call {READABLE:#x}
 test eax,eax
 jz census_done
 mov eax,[edi+8]
 shr eax,16
 cmp eax,0x2000
 jae census_done
 mov edx,[ebp+0x743]
 lea edx,[edx+eax*8]
 lea eax,[edx+8]
 cmp eax,[ebp+0x747]
 ja census_done
 mov ax,[edi+8]
 cmp [edx+6],ax
 jne census_done
 mov eax,[edx]
 mov [V+8],eax
 mov edx,0x168
 call {READABLE:#x}
 test eax,eax
 jz census_done
 mov eax,[V+8]
 cmp dword ptr [eax],{VEHICLE_VTABLE:#x}
 jne census_next
 inc ebx
census_next:
 mov edi,[edi]
 dec ecx
 jmp census_node
census_done:
 mov [V],ebx
 mov dword ptr [V+12],0
 popad
 ret
'''
    return assemble(asm, VEHICLE_CODE, 'human')


# Sol Medium-1 (final freeze): the validator reads 0x1100 bytes (an Actor) from every node's object BEFORE the node class test, so a
# valid Vehicle (0x62d-byte allocation) before the last Actor near the end of committed memory was refused.  The object is now first
# read for VEHICLE_READ bytes (a sub-range of the 0x1100 read: if it fails, the original read would too, same refusal); an exact Vehicle
# then goes straight to the node test (``node`` hook: owner and controller checked, otherwise refused), every other object takes the
# original 0x1100-byte read.
ADMIT_READ_SITE = 0x15d34cc        # mov edx,0x1100 / call readable / test eax,eax / je refuse
ADMIT_READ_BYTES = bytes.fromhex('ba00110000e80c01000085c00f84')
ADMIT_READ_CODE = 0x15d3e00        # same zero tail, after the assignment-cache code


def admit_read_code():
    from tools.campaign_freeport_debrief_patch import assemble
    asm = f'''.intel_syntax noprefix
.section .text,"ax"
.global admit_read
admit_read:
 mov edx,{VEHICLE_READ:#x}
 call {READABLE:#x}
 test eax,eax
 jz 0x15d35df
 mov eax,[0xc46028]
 cmp dword ptr [eax],{VEHICLE_VTABLE:#x}
 je 0x15d34de
 mov edx,0x1100
 jmp 0x15d34d1
'''
    return assemble(asm, ADMIT_READ_CODE, 'admit_read')


def apply_owned_vehicles(image):
    machine, symbols = vehicle_code()
    code = lifecycle.offset(image, VEHICLE_CODE, len(machine))
    if image[code:code + len(machine)] != bytes(len(machine)) or VEHICLE_CODE + len(machine) > TEAM_RULE_CODE:
        raise ValueError('Unused validator page tail required')
    read, _ = admit_read_code()
    read_at = lifecycle.offset(image, ADMIT_READ_CODE, len(read))
    site = lifecycle.offset(image, ADMIT_READ_SITE, len(ADMIT_READ_BYTES))
    if (image[read_at:read_at + len(read)] != bytes(len(read)) or ADMIT_READ_CODE + len(read) > TAIL_END
            or image[site:site + len(ADMIT_READ_BYTES)] != ADMIT_READ_BYTES):
        raise ValueError('Exact validator object-read site and unused page tail required')
    result = bytearray(image)
    result[code:code + len(machine)] = machine
    result[read_at:read_at + len(read)] = read
    result[site:site + 5] = b'\xe9' + _rel(ADMIT_READ_SITE, 5, ADMIT_READ_CODE)
    for at, displaced, label in VEHICLE_SITES:
        site = lifecycle.offset(image, at, len(displaced))
        if image[site:site + len(displaced)] != displaced:
            raise ValueError('Exact validator site required: ' + label)
        result[site:site + len(displaced)] = b'\xe9' + _rel(at, 5, symbols[label]) + b'\x90' * (len(displaced) - 5)
    return bytes(result)


# One-team rule (stock World 0x4fd320, reached each MP update through the emitted wrapper 0x15dc386 -> call 0x4fd320): if every
# spawned player shares one team, that team wins (0x4fd4c5 -> 0x4fcff0).  It is what ends an ordinary MP game when the last opponent
# leaves; with the team-8 Guest it fires only when one of the two human teams has no spawned player.  With both humans on team 1 it fires
# on the first update of every shared-team co-op mission (natively: "Your team was Victorious!" ~0.4 s after the world start, the
# 0x4fcff0 caller recorded by a temporary probe was 0x4fd4ca, winner team 1).  Test identity only: in the co-op route ([0x948000]==1)
# a second spawned player counts as a second side whatever its team, i.e. the rule keeps its team-8 meaning (it ends the game only when
# a single human player remains spawned); every non-co-op MP game keeps the stock team comparison.
TEAM_RULE_SITE, TEAM_RULE_DISPLACED = 0x4fd3a0, bytes.fromhex('3bd90f85b3000000')   # cmp ebx,ecx / jne 0x4fd45b (second team: no end)
TEAM_RULE_CODE = 0x15d3880


def team_rule_code():
    from tools.campaign_freeport_debrief_patch import assemble
    asm = '''.intel_syntax noprefix
.section .text,"ax"
.global team_rule
team_rule:
 cmp dword ptr [0x948000],1
 je 0x4fd45b
 cmp ebx,ecx
 jne 0x4fd45b
 jmp 0x4fd3a8
'''
    return assemble(asm, TEAM_RULE_CODE, 'team_rule')


def apply_single_team_rule(image):
    machine, _ = team_rule_code()
    code = lifecycle.offset(image, TEAM_RULE_CODE, len(machine))
    site = lifecycle.offset(image, TEAM_RULE_SITE, len(TEAM_RULE_DISPLACED))
    if image[code:code + len(machine)] != bytes(len(machine)) or image[site:site + 8] != TEAM_RULE_DISPLACED:
        raise ValueError('Exact one-team rule site and unused page tail required')
    result = bytearray(image)
    result[code:code + len(machine)] = machine
    result[site:site + 8] = b'\xe9' + _rel(TEAM_RULE_SITE, 5, TEAM_RULE_CODE) + b'\x90\x90\x90'
    return bytes(result)


# Runtime party roster (``campaign_runtime_roster`` page 0x1554000: ``validate``/``resolve``, called first by the emitted Save gate
# ``save_roster`` and by the runtime party consumers).  Two more assumptions grey SAVE GAME in M8:
#  * the Guest's World Player team via a register: ``cmp ebx,1 / je +5 / mov eax,8 / cmp word ptr [reg+0x39],ax`` (4 copies: roster
#    validate 0x1554119 and the context-3/4 terminal/entry pages 0x15c226d, 0x15e026d, 0x161e2b4); the 8 becomes 1;
#  * every node of controllers 1/38 must be an Actor: the Host-owned APC fails ``cmp dword ptr [eax],Actor`` at 0x1554217.  For a node
#    whose object is exactly a Vehicle owned by the controller being walked, the hook continues with the next node without
#    registering it as a party Actor (so ``resolve`` never returns it); every Actor keeps all checks, anything else is refused.
TEAM1_REGISTER_SITE = (rb'\x83\xfb\x01\x74\x05\xb8\x08\x00\x00\x00\x66\x39[\x46\x47]\x39', 6, 4)
ROSTER_NODE_SITE, ROSTER_NODE_DISPLACED = 0x1554217, bytes.fromhex('8138d0c180007578')   # cmp [eax],Actor / jne invalid
ROSTER_NODE_CODE = 0x15d38c0


def roster_node_code():
    from tools.campaign_freeport_debrief_patch import assemble
    asm = f'''.intel_syntax noprefix
.section .text,"ax"
.global roster_node
roster_node:
 cmp dword ptr [eax],{ACTOR_VTABLE:#x}
 je 0x155421f
 cmp dword ptr [eax],{VEHICLE_VTABLE:#x}
 jne 0x1554297
 cmp [eax+0x163],ebx
 jne 0x1554297
 jmp 0x1554251
'''
    return assemble(asm, ROSTER_NODE_CODE, 'roster_node')


def apply_runtime_roster(image):
    pattern, at, expected = TEAM1_REGISTER_SITE
    hits = [m.start() for m in re.finditer(pattern, image, re.S) if m.start() >= 0x51e000]
    if len(hits) != expected:
        raise ValueError('Exact register-form guest-team-8 sites required')
    result = bytearray(image)
    for hit in hits:
        result[hit + at] = 1
    machine, _ = roster_node_code()
    code = lifecycle.offset(image, ROSTER_NODE_CODE, len(machine))
    site = lifecycle.offset(image, ROSTER_NODE_SITE, len(ROSTER_NODE_DISPLACED))
    if image[code:code + len(machine)] != bytes(len(machine)) or image[site:site + 8] != ROSTER_NODE_DISPLACED:
        raise ValueError('Exact runtime roster node site and unused page tail required')
    result[code:code + len(machine)] = machine
    result[site:site + 8] = b'\xe9' + _rel(ROSTER_NODE_SITE, 5, ROSTER_NODE_CODE) + b'\x90\x90\x90'
    return bytes(result)


# Controller-table width (M5/M6: 49, M7: 55 controllers; Opus report section 9).  The emitted chain assumes the native Player
# vector holds exactly 39 records (349 bytes each).  Test identity only, built per story from its actual count N (N == 39 leaves the
# image untouched): every exact table-size gate ``cmp reg,39*349 / jne`` (37), every bounded read of the whole table
# ``mov edx,39*349 / call readable`` (10), every per-controller validator loop ``cmp ebx,39 / jb`` (8: four validator copies, their
# per-controller counters ``[D+64+4*i]`` have free space up to D+0x200) and every controller-index bound ``cmp reg,39 / jae`` (4)
# become N.  Left at 39 on purpose: lower-bound/range checks that already accept up to 64 records (``add reg,39*349 / jb``,
# ``cmp edx,39*349 / jb ... cmp edx,64*349 / ja``), the terminal pages' 39-entry victory-flag copies (bounded buffers; they cover
# controllers 0..38, which hold both humans), and unrelated 39s (string lengths, a stock 39-dword clear, ``39 - k`` = Guest index).
CONTROLLER_SIZE_EXACT = (0xb401fc, 0xc401fc, 0xd07251, 0xd0f07a, 0xd1a6de, 0x1550210, 0x15540b9, 0x1554367, 0x155d6d8, 0x155e25e,
                         0x155f214, 0x15a207a, 0x15b5716, 0x15b5d43, 0x15b7266, 0x15b921c, 0x15c220f, 0x15c81d3, 0x15d01fb,
                         0x15d173c, 0x15d1d69, 0x15d2289, 0x15d3266, 0x15d7216, 0x15e020f, 0x15e30fc, 0x15e61f8, 0x15e8243,
                         0x15ed222, 0x15ef36c, 0x15f2dea, 0x15f604e, 0x15fa07f, 0x15fc244, 0x160527f, 0x1610231, 0x161e256)
CONTROLLER_SIZE_READ = (0xb4020d, 0xc4020d, 0xd07262, 0xd0f0c8, 0x155e26f, 0x15a20c8, 0x15b7277, 0x15d3277, 0x15ef379, 0x15fa0cd)
CONTROLLER_LOOPS = (0xd0719a, 0xd075c4, 0x155e19a, 0x155e5c8, 0x15b719a, 0x15b75d0, 0x15d319a, 0x15d35d0)
CONTROLLER_BOUNDS = (0x1554348, 0x155e7fe, 0x160e100, 0x161d109)
TABLE = struct.pack('<I', 39 * 349)


def apply_controllers(image, controllers):
    if controllers == 39:
        return image
    if not 39 < controllers <= 64:
        raise ValueError('Controller table width 40..64 required')
    result = bytearray(image)
    width = struct.pack('<I', controllers * 349)
    for at in CONTROLLER_SIZE_EXACT + CONTROLLER_SIZE_READ:
        site = lifecycle.offset(image, at, 6)
        raw = image[site:site + 6]
        if raw[:5] == b'\x3d' + TABLE or raw[:5] == b'\xba' + TABLE:
            where = site + 1
        elif raw[0] == 0x81 and raw[1] in (0xf9, 0xfa) and raw[2:6] == TABLE:
            where = site + 2
        else:
            raise ValueError('Exact 39-record table-size site required: %#x' % at)
        result[where:where + 4] = width
    for at in CONTROLLER_LOOPS + CONTROLLER_BOUNDS:
        site = lifecycle.offset(image, at, 3)
        if image[site:site + 2] not in (b'\x83\xfb', b'\x83\xf9') or image[site + 2] != 39:
            raise ValueError('Exact 39-controller loop/bound site required: %#x' % at)
        result[site + 2] = controllers
    return bytes(result)


# Order-independent vehicle tolerance (Sol Medium-2/3).
#  * Stock cache builder 0x4e22d0 calls unit vtable+0xdc for each node and returns at the first false (0x4e2364 je 0x4e2538).  That
#    predicate is a pure class test: Actor 0x57de00 = `mov al,1`, Vehicle 0x50d2a0 = `xor al,al`.  So [Actor, Vehicle, Actor] cached only
#    the first Actor.  In the co-op route ([0x948000]==1) a non-Actor node is now stepped over WITHOUT advancing the cache index
#    ([esp+0x10]), so every Actor gets its entry and its index (vtable+0x2fc argument) is its Actor ordinal; non-co-op games keep the
#    stock early return.  The validator's pass-2 index check uses the matching Actor ordinal (``ordinal`` hook above).
#  * Runtime roster validate (0x1554134): the running total of accepted party Actors adds the controller's raw node count; a Vehicle now
#    does not count toward the six-Actor limit (``mov eax,[esp+4] / add eax,ecx`` -> minus this controller's Vehicles).
BUILDER_SITE, BUILDER_DISPLACED = 0x4e2364, bytes.fromhex('0f84ce010000')            # je 0x4e2538 (first non-Actor ends the build)
ROSTER_SUM_SITE, ROSTER_SUM_DISPLACED = 0x1554134, bytes.fromhex('8b44240401c8')      # mov eax,[esp+4] / add eax,ecx
ROSTER_CAP_SITE, ROSTER_CAP_DISPLACED = 0x1554128, bytes.fromhex('8b4e4f83f906')      # mov ecx,[esi+0x4f] / cmp ecx,6
ORDER_CODE = 0x15d3900


def order_code(count_vehicles):
    from tools.campaign_freeport_debrief_patch import assemble
    asm = f'''.intel_syntax noprefix
.section .text,"ax"
.global builder,roster_sum,roster_cap
.equ V,{VEHICLE_DATA:#x}
# Sol (hardened review) Medium-2: step over a non-Actor only in a Host/Guest controller's list (the validator has walked it: ring,
# registry, owner), and only to a next node whose registry slot is in range with a matching generation; otherwise the stock return.
# The builder's `this` (Player) is [esp+0x24] at this point (stored at [esp+0x14] before its four pushes).
builder:
 jnz 0x4e236a
 cmp dword ptr [0x948000],1
 jne 0x4e2538
 mov eax,[esp+0x24]
 cmp dword ptr [eax+0x3b],1
 je builder_human
 cmp dword ptr [eax+0x3b],38
 jne 0x4e2538
builder_human:
 mov ecx,[esp+0x14]
 mov eax,[ecx]
 cmp eax,[esp+0x28]
 je 0x4e2538
 mov ecx,[0x8bc564]
 movzx edx,word ptr [eax+0xa]
 shl edx,3
 add edx,[ecx+0x743]
 add edx,8
 cmp edx,[ecx+0x747]
 ja 0x4e2538
 mov cx,[eax+8]
 cmp [edx-2],cx
 jne 0x4e2538
 mov [esp+0x14],eax
 jmp 0x4e2315
# Sol Low: the per-owner raw-node cap (0x155412b `cmp ecx,6 / ja invalid`) counts Actors only.
roster_cap:
 call {count_vehicles:#x}
 mov ecx,[esi+0x4f]
 mov eax,ecx
 sub eax,[V]
 cmp eax,6
 jmp 0x155412e
roster_sum:
 call {count_vehicles:#x}
 mov eax,[esp+4]
 add eax,ecx
 sub eax,[V]
 jmp 0x155413a
'''
    return assemble(asm, ORDER_CODE, 'builder')


def apply_vehicle_order(image):
    _, vehicle_symbols = vehicle_code()
    machine, symbols = order_code(vehicle_symbols['count_vehicles'])
    code = lifecycle.offset(image, ORDER_CODE, len(machine))
    if image[code:code + len(machine)] != bytes(len(machine)):
        raise ValueError('Unused validator page tail required')
    result = bytearray(image)
    result[code:code + len(machine)] = machine
    for at, displaced, label in ((BUILDER_SITE, BUILDER_DISPLACED, 'builder'), (ROSTER_SUM_SITE, ROSTER_SUM_DISPLACED, 'roster_sum'),
                                 (ROSTER_CAP_SITE, ROSTER_CAP_DISPLACED, 'roster_cap')):
        site = lifecycle.offset(image, at, len(displaced))
        if image[site:site + len(displaced)] != displaced:
            raise ValueError('Exact vehicle-order site required: ' + label)
        result[site:site + len(displaced)] = b'\xe9' + _rel(at, 5, symbols[label]) + b'\x90' * (len(displaced) - 5)
    return bytes(result)


# Shared combat XP / Guest sighting retry / legacy debrief (Sol Medium-1).  These paths admit the Guest by its World Player team
# (`cmp word ptr [reg+0x39],8`, imm16 disp32 form in the five XP copies, imm8 disp8 form at 0x91e931 in the legacy .aijit page below the
# earlier scan cutoff) and by the friendly relation between the two human teams: World relation tables at +0x520 (first) and +0x571
# (live), 9x9 signed bytes, entries (1,8) and (8,1) must be +10 (`cmp byte ptr [ebp+0x531|0x569|0x582|0x5ba],10`, 26 sites).  For the
# shared team the Guest's team is 1 and the same relation is (1,1) (+0x52a / +0x57b), +10 in every original story World (checked in
# the M4/M5/M6/M8 native fixtures; M8's (1,8)/(8,1) are 0, so the XP and the sighting retry silently fell back).
TEAM1_XP_SITES = (('xp_team_compare_imm16', rb'\x66\x81[\xb8-\xbb\xbd-\xbf]\x39\x00\x00\x00\x08\x00', 7, 5),
                  ('legacy_team_compare', rb'\x66\x83[\x78-\x7b\x7d-\x7f]\x39\x08', 4, 1))
RELATION_SITE = rb'\x80\xbd(\x31\x05|\x69\x05|\x82\x05|\xba\x05)\x00\x00\x0a'
RELATION_SELF = {0x531: 0x52a, 0x569: 0x52a, 0x582: 0x57b, 0x5ba: 0x57b}


def apply_team1_relations(image):
    result = bytearray(image)
    for name, pattern, at, expected in TEAM1_XP_SITES:
        hits = [m.start() for m in re.finditer(pattern, image, re.S) if m.start() >= 0x51a000]
        if len(hits) != expected:
            raise ValueError('Exact emitted guest-team-8 sites required: ' + name)
        for hit in hits:
            result[hit + at] = 1
    hits = [m.start() for m in re.finditer(RELATION_SITE, image, re.S) if m.start() >= 0x51a000]
    if len(hits) != 26:
        raise ValueError('Exact 26 Host/Guest relation sites required')
    for hit in hits:
        old = struct.unpack_from('<I', image, hit + 2)[0]
        struct.pack_into('<I', result, hit + 2, RELATION_SELF[old])
    return bytes(result)


# Terminal pages (Sol Low), three copies each (0x15c2000, 0x15e0000, 0x161e000): `push 8 / push 38 / call 0x4df680` resolves the Guest's
# effective team from team 8 -> team 1; `cmp edx|eax,1 / je bad / cmp edx|eax,8 / je bad` refuses the Host's and Guest's teams as a
# defeat winner; with a shared team 8 is an original enemy team, so the second test becomes the (redundant) team-1 test.
TERMINAL_SITES = (('guest_effective_team', rb'\x6a\x08\x6a\x26\xe8', 1, 3),
                  ('winner_edx', rb'\x83\xfa\x01\x0f\x84....\x83\xfa\x08\x0f\x84', 11, 3),
                  ('winner_eax', rb'\x83\xf8\x01\x0f\x84....\x83\xf8\x08\x0f\x84', 11, 3))


def apply_terminal_team1(image):
    result = bytearray(image)
    for name, pattern, at, expected in TERMINAL_SITES:
        hits = [m.start() for m in re.finditer(pattern, image, re.S) if m.start() >= 0x51a000]
        if len(hits) != expected or any(image[h + at] != 8 for h in hits):
            raise ValueError('Exact terminal team-8 sites required: ' + name)
        for hit in hits:
            result[hit + at] = 1
    return bytes(result)


# Natural-Recruits NPC predicate (``campaign_recruits_natural``, 0x15e2213): an NPC recruiter is an alive Actor with the recruiter flag
# +0x1054 whose owner is neither 1 nor >= 38.  With N > 39 controllers the original controllers 39..N-1 are NPC owners too; the bound
# becomes `owner != 38 && owner < N` (N-wide identities only; N = 39 keeps the original bytes).
NPC_SITE, NPC_DISPLACED = 0x15e2213, bytes.fromhex('83be63010000260f83d6020000')   # cmp dword ptr [esi+0x163],38 / jae no
NPC_CODE = 0x15d39c0


def npc_code(controllers):
    from tools.campaign_freeport_debrief_patch import assemble
    asm = f'''.intel_syntax noprefix
.section .text,"ax"
.global npc
npc:
 cmp dword ptr [esi+0x163],38
 je 0x15e24f6
 cmp dword ptr [esi+0x163],{controllers}
 jae 0x15e24f6
 jmp 0x15e2220
'''
    return assemble(asm, NPC_CODE, 'npc')


def apply_npc_bound(image, controllers):
    if controllers == 39:
        return image
    machine, _ = npc_code(controllers)
    code = lifecycle.offset(image, NPC_CODE, len(machine))
    site = lifecycle.offset(image, NPC_SITE, len(NPC_DISPLACED))
    if image[code:code + len(machine)] != bytes(len(machine)) or image[site:site + len(NPC_DISPLACED)] != NPC_DISPLACED:
        raise ValueError('Exact natural-Recruits NPC bound site required')
    result = bytearray(image)
    result[code:code + len(machine)] = machine
    result[site:site + len(NPC_DISPLACED)] = b'\xe9' + _rel(NPC_SITE, 5, NPC_CODE) + b'\x90' * (len(NPC_DISPLACED) - 5)
    return bytes(result)


# Mission-end export (Sol hardened review Medium-1).  The assignment cache transaction (``campaign_assignment_cache``; context-3
# handoff 0x15dd26a -> page 0x15a2000; the same census also lives at 0xd0f000 and 0x15fa000) counts a Host/Guest roster by its raw
# node count (`mov eax,[esi+0x4f] / cmp eax,6`, then `count*123 == cache bytes`) and requires every node to be an Actor owned by the
# player.  With M8's Host-owned APC that is 3 nodes / 246 cache bytes -> the handoff fails.  Same tolerance as the validator:
#  * count: Actors only (raw nodes minus this list's Vehicles, same bounded census) for the six-Actor limit, the cache size, the node
#    loop bound and every later per-player use of [D+96+4*i];
#  * node: an exact Vehicle owned by the player is stepped over (back link and position advanced, Actor ordinal `edi` unchanged);
#  * end: Vehicles trailing the last Actor are stepped over (bounded: link, registry range/generation, readable, vtable, owner) before
#    the original ring-closure check.  Anything else keeps the original refusal.
CACHE_COPIES = ((0xd0f47d, 0xd0f5ba, 0xd0f6f6, 0xd10000, 0xd0f515),      # (count, node vtable check, roster_end, D, node loop top)
                (0x15a247d, 0x15a25ba, 0x15a26f6, 0x15a4000, 0x15a2515),
                (0x15fa4e6, 0x15fa623, 0x15fa76b, 0xd10000, 0x15fa57e))
CACHE_CODE = 0x15d3a00
CACHE_READ_BACK = 0x27             # node object read `mov edx,0x1100` sits 0x27 bytes before the node vtable check in every copy


def cache_code(count_vehicles, image):
    from tools.campaign_freeport_debrief_patch import assemble
    body = '.intel_syntax noprefix\n.section .text,"ax"\n.global ' + ','.join(
        'count_%d,node_%d,end_%d,read_%d' % (i, i, i, i) for i in range(len(CACHE_COPIES))) + '\n.equ V,%#x\n' % VEHICLE_DATA
    for i, (count, node, end, d, top) in enumerate(CACHE_COPIES):
        at = lifecycle.offset(image, node, 12)
        invalid = node + 12 + struct.unpack_from('<i', image, at + 8)[0]
        body += f'''
count_{i}:
 push ebp
 mov ebp,[{d + 4:#x}]
 call {count_vehicles:#x}
 pop ebp
 mov eax,[esi+0x4f]
 sub eax,[V]
 cmp eax,6
 jmp {count + 6:#x}
node_{i}:
 cmp dword ptr [edx],{ACTOR_VTABLE:#x}
 je {node + 12:#x}
 cmp dword ptr [edx],{VEHICLE_VTABLE:#x}
 jne {invalid:#x}
 mov eax,[{d + 0x30:#x}]
 cmp [edx+0x163],eax
 jne {invalid:#x}
 mov eax,[{d + 0x1c:#x}]
 mov [{d + 0x20:#x}],eax
 mov eax,[eax]
 mov [{d + 0x1c:#x}],eax
 jmp {top:#x}
end_{i}:
 mov ecx,[{d + 0x1c:#x}]
 cmp ecx,[{d + 0x24:#x}]
 je end_orig_{i}
 mov eax,ecx
 mov edx,12
 call {READABLE:#x}
 test eax,eax
 jz end_orig_{i}
 mov eax,[{d + 0x20:#x}]
 cmp [ecx+4],eax
 jne end_orig_{i}
 mov eax,[ecx+8]
 shr eax,16
 mov edx,[{d + 4:#x}]
 mov edx,[edx+0x743]
 lea edx,[edx+eax*8]
 mov eax,[{d + 4:#x}]
 lea eax,[eax+0x747]
 push ecx
 mov ecx,[eax]
 lea eax,[edx+8]
 cmp eax,ecx
 pop ecx
 ja end_orig_{i}
 mov ax,[ecx+8]
 cmp [edx+6],ax
 jne end_orig_{i}
 mov edx,[edx]
 mov eax,edx
 push edx
 mov edx,0x168
 call {READABLE:#x}
 pop edx
 test eax,eax
 jz end_orig_{i}
 cmp dword ptr [edx],{VEHICLE_VTABLE:#x}
 jne end_orig_{i}
 mov eax,[{d + 0x30:#x}]
 cmp [edx+0x163],eax
 jne end_orig_{i}
 mov [{d + 0x20:#x}],ecx
 mov eax,[ecx]
 mov [{d + 0x1c:#x}],eax
 jmp end_{i}
end_orig_{i}:
 mov eax,[{d + 0x1c:#x}]
 cmp eax,[{d + 0x24:#x}]
 jmp {end + 11:#x}
'''
    # Sol Medium-1 (final freeze): node object read (`push ecx / mov edx,0x1100 / call readable / pop ecx / test / je invalid`).
    # Read VEHICLE_READ bytes first (sub-range: on failure the original read fails too, same refusal); an exact Vehicle continues to the
    # node test with a nonzero result, every other object takes the original 0x1100-byte read.  Appended after the code above, so the
    # count/node/end entry points keep their addresses.
    for i, (count, node, end, d, top) in enumerate(CACHE_COPIES):
        read = node - CACHE_READ_BACK
        helper = read + 10 + struct.unpack_from('<i', image, lifecycle.offset(image, read + 6, 4))[0]
        body += f'''
read_{i}:
 push eax
 mov edx,{VEHICLE_READ:#x}
 call {helper:#x}
 test eax,eax
 pop edx
 jz {read + 10:#x}
 cmp dword ptr [edx],{VEHICLE_VTABLE:#x}
 je {read + 10:#x}
 mov eax,edx
 mov edx,0x1100
 jmp {read + 5:#x}
'''
    return assemble(body, CACHE_CODE, 'count_0')


def apply_cache_vehicles(image):
    _, vehicle_symbols = vehicle_code()
    machine, symbols = cache_code(vehicle_symbols['count_vehicles'], image)
    code = lifecycle.offset(image, CACHE_CODE, len(machine))
    if image[code:code + len(machine)] != bytes(len(machine)) or CACHE_CODE + len(machine) > ADMIT_READ_CODE:
        raise ValueError('Unused validator page tail required')
    result = bytearray(image)
    result[code:code + len(machine)] = machine
    for i, (count, node, end, d, top) in enumerate(CACHE_COPIES):
        read = node - CACHE_READ_BACK
        helper = read + 10 + struct.unpack_from('<i', image, lifecycle.offset(image, read + 6, 4))[0]
        body, stock = lifecycle.offset(image, helper, READABLE_SIZE), lifecycle.offset(image, READABLE, READABLE_SIZE)
        pushed = lifecycle.offset(image, read - 1, 1)
        if image[body:body + READABLE_SIZE] != image[stock:stock + READABLE_SIZE] or image[pushed] != 0x51:   # push ecx before the read
            raise ValueError('Exact bounded readable helper and saved ecx required: %#x' % helper)
        sites = ((count, b'\x8b\x46\x4f\x83\xf8\x06\x0f\x87', 6, 'count'), (node, b'\x81\x3a\xd0\xc1\x80\x00\x0f\x85', 12, 'node'),
                 (end, b'\xa1' + struct.pack('<I', d + 0x1c) + b'\x3b\x05' + struct.pack('<I', d + 0x24) + b'\x0f\x85', 11, 'end'),
                 (read, b'\xba\x00\x11\x00\x00\xe8' + _rel(read + 5, 5, helper) + b'\x59\x85\xc0\x0f\x84', 5, 'read'))
        for at, expected, size, label in sites:
            site = lifecycle.offset(image, at, len(expected))
            if image[site:site + len(expected)] != expected:
                raise ValueError('Exact assignment-cache site required: %s %#x' % (label, at))
            result[site:site + size] = b'\xe9' + _rel(at, 5, symbols['%s_%d' % (label, i)]) + b'\x90' * (size - 5)
    return bytes(result)


def apply(image, shared_team=False, controllers=39):
    if shared_team:
        image = apply_runtime_roster(apply_single_team_rule(apply_owned_vehicles(apply_team1(image))))
        image = apply_cache_vehicles(apply_terminal_team1(apply_team1_relations(apply_vehicle_order(image))))
    image = apply_npc_bound(apply_controllers(image, controllers), controllers)
    tail = trampoline()
    site = lifecycle.offset(image, SITE, len(DISPLACED))
    code = lifecycle.offset(image, TRAMPOLINE, len(tail))
    if image[site:site + len(DISPLACED)] != DISPLACED or image[code:code + len(tail)] != bytes(len(tail)):
        raise ValueError('Exact roster validator site and unused trampoline space required')
    result = bytearray(image)
    result[site:site + 5] = b'\xe9' + _rel(SITE, 5, TRAMPOLINE)
    result[code:code + len(tail)] = tail
    return bytes(result)


def identity(image, shared_team=False, controllers=39):
    return sha256(apply(image, shared_team, controllers)).hexdigest()


KNOWN_LIMIT = ("Sol Medium-1 (reviews/M4_M9_SCENERY_OVERLAY_SOL_REVIEW_RESULT.md): the exempt kind-0 controller 0 also skips the list-integrity and "
               "cache checks. A stricter variant (keep every structural/cache check, skip only the Actor-only node checks) was built and run natively: both "
               "clients crashed again (the post-build cache pass expects units*123 bytes per controller, which a vehicle-owning controller 0 does not satisfy), so "
               "the verified skip is kept. A production fix needs the native cache builder (0x4e22d0) understood for non-Actor units. Test identity only.")
