"""Alpha 3.2 layer 28: the first-mission (router context 5) Co-op Load producer (Opus Q, ``poc/alpha32/opus/Q_REPORT.md``).

The shipped image had no producer: nothing classified a lobby as context 5, accepted a context-5 Host response, made the context-5 carrier eligible, wrote the Guest's first-mission receive magic
``EM01`` or substituted a saved first-mission World.  One page re-points seven accepted chain tails; every other context continues byte for byte.

The Load lobby is one continuation alias, ``missions/alpha02-continuation/BrahminWood-Base.mis`` (a byte copy of the save's own co-op map, staged by both launchers; the saved World's base String is
rewritten to it), because the engine classifies a lobby only by its map name: loading under the New name would silently start a fresh Mission 1 on both clients.

Four more tails give the substituted World the load fix-ups every other loaded context has (the Bunker routines ``0xa3031f`` / ``0xa3042c`` / ``0xa305f5`` / ``0xa302fb``; without them the native Guest
read the server-only speech section as World data and ended in Observer Mode, 2026-11-24): the Guest consumes the saved ``<SGS>`` speech header, each human controller's first view starts at one of its
living soldiers (else any living shared soldier), the fresh spawn is skipped when both controllers were placed, and the World is not reported ready before the substitution completed.  They act only for
router state 0 with a context-5 lobby and the ``S`` block's own World.

**World start of the loaded mission** (the call ``0x637619``; native crash found 2026-11-25).  Two things a New campaign does while its mission-one World starts are not carried by the save, so the same stage does them for the substituted
World on both clients:

* every Player with soldiers gets its native per-soldier delta records (``0x4e22d0``, append-only), exactly as the accepted Bunker (``campaign_bunker_xp_cache``) and Freeport stages do for their saved Worlds.  Without them the first
  experience award (a kill, a quest or the mission completion) read a missing record and both games stopped with a page fault at ``0x4e397c``.  Only an empty list is built, after the whole Player table was checked; a table that does not
  check out refuses the World start;
* the original campaign is marked present for this World (``0x91f080`` = the World, ``0x91f084`` = 2).  A New campaign sets them when it seeds the campaign database; a loaded mission takes the database from the save, the seed routine
  then leaves both words alone, and the completion handoff, its two sibling endings and the mission-one story predicate decline without them.

The substitution is the proven Bunker routine (``0xa30000``) relocated to the first mission, using the reserved and lifecycle-cleared block ``S = 0x91fd80`` (+0 state: 10 qualifying, 1 loading the
campaign, 2 path substituted, 11 World loaded, 3 complete, 12 campaign refused, 13 World load unverified, 15 reentry; +4 / +8 Strings; +0x10 World; +0x14 Client; +0x68/+0x6c the native
world-state observer's result and count; +0x80.. the speech header scratch; +0xc0 the placed-controller bits).
"""
from tools import campaign_hotfix_layer as hotfix
from tools.campaign_session_lifecycle import offset

LOBBY, RESPONSE, MAP, MAGIC, CARRIER, ROUTER, OBSERVER = 0x162b030, 0x162b040, 0x162b056, 0x162b071, 0x162b08d, 0x1633b6e, 0x1633b11
PRIOR = {LOBBY: 0x1633730, RESPONSE: 0x1633802, MAP: 0x1633821, MAGIC: 0x1633886, CARRIER: 0x1633a6f, ROUTER: 0xd00514, OBSERVER: 0xd002b7}
S, LOBBY_CONTEXT, RESPONSE_CONTEXT, INBOX_MAGIC, ROUTER_STATE = 0x91fd80, 0xd0a03c, 0xd1b118, 0xd20804, 0xd02000
WORLD, MANAGER, MAXLEN, READABLE_IAT = 0x8bc564, 0x8bdd2c, 0x82ea44, 0x7fc13c
LOBBY_OK, RESPONSE_OK, MAP_STAGE, MAGIC_OK, EQUAL_MAP = 0xd0915e, 0x15d13bc, 0x15d14db, 0x15bf0ce, 0xd094af
LOAD_WORLD, LOAD_CAM, WORLD_STATE, STRING_NEW, STRING_FREE = 0x4e8280, 0x69d3d0, 0x4eaed0, 0x6c8bf0, 0x6c4e50
LOADER_RETURN, CLIENT_VTABLES = 0x636e68, (0x824ec0, 0x824d34)
CONTEXT_FIRST_MISSION = 5
SPEECH, REPRESENT, SPAWN, READY = 0x1633b30, 0xd0032e, 0x1633b4f, 0x1633b8d
FIXUPS = {SPEECH: 0xd002eb, REPRESENT: 0x4f51d7, SPAWN: 0xd00361, READY: 0xd00548}
SPEECH_DONE, SPEECH_SERVER, SPEECH_NATIVE = 0x4eb41c, 0x4eb3f2, 0x4eb3f0
PLACED, NOT_PLACED, SPAWN_SKIP = 0x4f53ae, 0x4f53b0, 0x4f54fc
STREAM_BYTE, STREAM_WORD, STREAM_LAST, LOADED_FLAG = 0x6f1a20, 0x6f1ab0, 0x6f1af0, 0x8bd851
SCRATCH, BITS, BUILT = S + 0x80, S + 0xc0, S + 0xc4
WORLD_START, WORLD_START_PRIOR = 0x637619, 0x15d3000      # the World-start call and the accepted dispatcher chain it enters
PLAYER_RECORDS, PLAYERS, PLAYER_SIZE, PLAYER_VTABLE = 0x4e22d0, 39, 0x15d, 0x80942c
SEED_WORLD, SEED_STATE = 0x91f080, 0x91f084
CONTROLLER = 0x15d
EM01 = 0x31304d45                                   # 'EM01': with the 'A2LR' prefix the launcher reads the context-5 receive magic
ALIAS = 'missions/alpha02-continuation/BrahminWood-Base.mis'
CAM_PATH = 'user/alpha02-continuation/save.cam'
SAVE_PATH = 'user/alpha02-continuation/mission01.sav'
CURRENT = 'user/$$current$$/mission01.sav'
LOCATION, LOCATIONS = 47, (27, 57)                 # one original campaign location record; core .. core plus every authored special
CONTEXT = {
    LOBBY_OK: bytes.fromhex('8b9d07010000'), RESPONSE_OK: bytes.fromhex('e9092e0500'), MAP_STAGE: bytes.fromhex('ff3544ea820057b9'),
    MAGIC_OK: bytes.fromhex('be3000d200bf'), EQUAL_MAP: bytes.fromhex('0fb70683f85c7505'), LOAD_WORLD: bytes.fromhex('e9a07f8100909064'),
    LOAD_CAM: bytes.fromhex('64a1000000006aff'), WORLD_STATE: bytes.fromhex('6aff68dffe7c0064'), STRING_NEW: bytes.fromhex('8b5424045685'),
    STRING_FREE: bytes.fromhex('8b44240450e8'), 0xd00514: bytes.fromhex('9de9667d7eff'), 0xd002b7: bytes.fromhex('9de913ac7eff'),
    0xd002eb: bytes.fromhex('9d8b8b480200003bcd'), 0xd00327: bytes.fromhex('9d8b85ca070000'), 0xd00361: bytes.fromhex('9d8b83aa060000'), 0xd00548: bytes.fromhex('9de9'),
    PLAYER_RECORDS: bytes.fromhex('6aff6850f87c0064a1'), 0x4f53d0: bytes.fromhex('83ec585355'),
    0x4f54fc: bytes.fromhex('8bcbe80dd7ffff'), 0x4f53ae: bytes.fromhex('b0018b4c2434'), 0x4eb41c: bytes.fromhex('8b4c24208983'), 0x4eb3f2: bytes.fromhex('8b4c2420'),
    0x6f1a20: bytes.fromhex('51568d442407'), 0x6f1ab0: bytes.fromhex('51568d442404'), 0x6f1af0: bytes.fromhex('51568d442404'), 0x4f4d90: bytes.fromhex('5356578bd9e8'),
}
HOOK_SPANS = ((LOBBY, 5), (RESPONSE, 5), (MAP, 5), (MAGIC, 5), (CARRIER, 5), (ROUTER, 5), (OBSERVER, 5), (SPEECH, 5), (REPRESENT, 5), (SPAWN, 5), (READY, 5), (WORLD_START, 5))


def utf16(text):
    return ','.join(str(v) for v in (text + '\0').encode('utf-16-le'))


def verify(raw):
    if hotfix.jump_target(raw, WORLD_START) != WORLD_START_PRIOR or raw[offset(raw, WORLD_START, 5)] != 0xe8:
        raise ValueError('The accepted World-start call is required')
    for site, target in {**PRIOR, **FIXUPS}.items():
        if hotfix.jump_target(raw, site) != target:
            raise ValueError(f'The accepted context chain is required at {site:#x}')
        if raw[offset(raw, site, 5)] != 0xe9:
            raise ValueError(f'Exact live chain jump required at {site:#x}')
    for address, expected in CONTEXT.items():
        at = offset(raw, address, len(expected))
        if raw[at:at + len(expected)] != expected:
            raise ValueError(f'Exact live continuation bytes required at {address:#x}')


def source():
    alias, current = utf16(ALIAS), utf16(CURRENT)
    alias_lower = utf16(ALIAS.lower())
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global lobby,response,map_choice,magic,carrier,router,observer,substitute,speech,represent,spawn,ready,world_start

# 1. Lobby classification: the alias name (case folded, as every other co-op map) is context 5.  EBX = UTF-16 characters, [EBX-4] = count.
lobby:
 pushfd
 pushad
 cmp dword ptr [ebx-4],{len(ALIAS)}
 jne lobby_prior
 mov esi,ebx
 mov edi,offset alias_lower
 mov ecx,{len(ALIAS)}
 call {EQUAL_MAP:#x}
 test eax,eax
 jz lobby_prior
 popad
 popfd
 mov dword ptr [{LOBBY_CONTEXT:#x}],{CONTEXT_FIRST_MISSION}
 jmp {LOBBY_OK:#x}
lobby_prior:
 popad
 popfd
 jmp {PRIOR[LOBBY]:#x}

# 2. The Host helper's context-5 response is accepted like contexts 2/3/4/6.
response:
 pushfd
 cmp dword ptr [{RESPONSE_CONTEXT:#x}],{CONTEXT_FIRST_MISSION}
 jne response_prior
 popfd
 jmp {RESPONSE_OK:#x}
response_prior:
 popfd
 jmp {PRIOR[RESPONSE]:#x}

# 3. The Host's lobby map for a context-5 response is the alias.
map_choice:
 pushfd
 cmp dword ptr [{RESPONSE_CONTEXT:#x}],{CONTEXT_FIRST_MISSION}
 jne map_prior
 popfd
 mov edi,offset alias_ascii
 jmp {MAP_STAGE:#x}
map_prior:
 popfd
 jmp {PRIOR[MAP]:#x}

# 4. The Guest's receive magic suffix for a context-5 lobby.
magic:
 pushfd
 cmp dword ptr [{LOBBY_CONTEXT:#x}],{CONTEXT_FIRST_MISSION}
 jne magic_prior
 popfd
 mov dword ptr [{INBOX_MAGIC:#x}],{EM01:#x}
 jmp {MAGIC_OK:#x}
magic_prior:
 popfd
 jmp {PRIOR[MAGIC]:#x}

# 5. Carrier eligibility (EAX = lobby context): context 5 delivers the package like 1..4 and 6.
carrier:
 pushfd
 cmp eax,{CONTEXT_FIRST_MISSION}
 jne carrier_prior
 popfd
 mov eax,1
 ret
carrier_prior:
 popfd
 jmp {PRIOR[CARRIER]:#x}

# 6. World-load router tail (entered with the router's saved EFLAGS on the stack): a context-5 lobby in router state 0 goes to the substitution.
router:
 cmp dword ptr [{ROUTER_STATE:#x}],0
 jne router_prior
 cmp dword ptr [{LOBBY_CONTEXT:#x}],{CONTEXT_FIRST_MISSION}
 jne router_prior
 popfd
 jmp substitute
router_prior:
 jmp {PRIOR[ROUTER]:#x}

# 7. World-state observer tail (saved EFLAGS on the stack): observe the substituted first mission's native result.
observer:
 cmp dword ptr [{ROUTER_STATE:#x}],0
 jne observer_prior
 cmp dword ptr [{S:#x}],2
 jne observer_prior
 popfd
 push dword ptr [esp+8]
 push dword ptr [esp+8]
 call {WORLD_STATE:#x}
 pushfd
 pushad
 cmp dword ptr [{S:#x}],2
 jne observed
 mov edx,[{WORLD:#x}]
 cmp edx,[{S + 0x10:#x}]
 jne observed
 mov edx,[esp+44]
 cmp edx,[{S + 0x14:#x}]
 jne observed
 mov [{S + 0x68:#x}],eax
 inc dword ptr [{S + 0x6c:#x}]
observed:
 popad
 popfd
 ret 8
observer_prior:
 jmp {PRIOR[OBSERVER]:#x}

# 8. Inside the World load (router tail, saved EFLAGS on the stack): the Guest (no server) consumes the saved server-only speech header, as the Bunker does.
speech:
 cmp dword ptr [{ROUTER_STATE:#x}],0
 jne speech_prior
 cmp dword ptr [{LOBBY_CONTEXT:#x}],{CONTEXT_FIRST_MISSION}
 jne speech_prior
 popfd
 pushfd
 pushad
 cmp dword ptr [{S:#x}],2
 jne speech_pass
 cmp esi,[{S + 0x10:#x}]
 jne speech_pass
 cmp ebx,[{S + 0x14:#x}]
 jne speech_pass
 cmp byte ptr [{LOADED_FLAG:#x}],1
 jne speech_pass
 cmp dword ptr [ebx+0x248],0
 jne speech_pass
 mov ebp,{SCRATCH:#x}
 mov ebx,8
speech_header:
 push ebp
 mov ecx,edi
 call {STREAM_BYTE:#x}
 inc ebp
 dec ebx
 jnz speech_header
 cmp dword ptr [{SCRATCH:#x}],0x4753533c
 jne speech_server
 cmp dword ptr [{SCRATCH + 4:#x}],0x31003e
 jne speech_server
 push {SCRATCH + 0x18:#x}
 push {SCRATCH + 0x14:#x}
 push {SCRATCH + 0x10:#x}
 push {SCRATCH + 0xc:#x}
 push {SCRATCH + 8:#x}
 mov ecx,edi
 call {STREAM_WORD:#x}
 mov ecx,eax
 call {STREAM_WORD:#x}
 mov ecx,eax
 call {STREAM_WORD:#x}
 mov ecx,eax
 call {STREAM_LAST:#x}
 mov ecx,eax
 call {STREAM_LAST:#x}
 mov eax,[edi]
 mov eax,[eax+4]
 test byte ptr [eax+edi+8],6
 jnz speech_server
 mov eax,[{SCRATCH + 0x18:#x}]
 mov [esp+28],eax
 popad
 popfd
 jmp {SPEECH_DONE:#x}
speech_server:
 popad
 popfd
 jmp {SPEECH_SERVER:#x}
speech_pass:
 popad
 popfd
 mov ecx,[ebx+0x248]
 cmp ecx,ebp
 jmp {SPEECH_NATIVE:#x}
speech_prior:
 jmp {FIXUPS[SPEECH]:#x}

# 9. A human controller's first view (EBP = World, EBX = controller; EAX already holds the displaced word): one of its living soldiers, else any living shared soldier.
represent:
 pushfd
 pushad
 cmp dword ptr [{ROUTER_STATE:#x}],0
 jne represent_pass
 cmp dword ptr [{LOBBY_CONTEXT:#x}],{CONTEXT_FIRST_MISSION}
 jne represent_pass
 cmp dword ptr [{S:#x}],3
 jne represent_pass
 cmp ebp,[{S + 0x10:#x}]
 jne represent_pass
 cmp byte ptr [{LOADED_FLAG:#x}],1
 jne represent_pass
 cmp dword ptr [ebx+0x159],2
 jne represent_pass
 mov ecx,[ebx+0x3b]
 cmp ecx,1
 jne represent_guest
 cmp word ptr [ebx+0x39],1
 jne represent_failed
 jmp represent_controller
represent_guest:
 cmp ecx,38
 jne represent_pass
 cmp word ptr [ebx+0x39],8
 jne represent_failed
represent_controller:
 cmp byte ptr [ebx+4],1
 jne represent_failed
 cmp byte ptr [ebx+8],0
 jne represent_failed
 cmp byte ptr [ebx+0x12c],1
 jne represent_failed
 imul eax,ecx,{CONTROLLER:#x}
 add eax,[ebp+0x733]
 cmp eax,ebx
 jne represent_failed
 lea eax,[ebx+{CONTROLLER:#x}]
 cmp eax,[ebp+0x737]
 ja represent_failed
 mov dword ptr [{SCRATCH + 0x20:#x}],0
represent_search:
 mov edi,[ebp+0x743]
represent_slot:
 cmp edi,[ebp+0x747]
 jae represent_next_search
 mov eax,edi
 mov edx,8
 call readable
 test eax,eax
 jz represent_failed
 mov esi,[edi]
 test esi,esi
 jz represent_step
 mov eax,esi
 mov edx,0x300
 call readable
 test eax,eax
 jz represent_failed
 cmp dword ptr [esi],0x80c1d0
 jne represent_step
 cmp dword ptr [esi+0x27d],0x824c24
 jne represent_step
 cmp dword ptr [esi+0x281],0
 jle represent_step
 mov eax,edi
 sub eax,[ebp+0x743]
 shl eax,13
 mov ax,[edi+6]
 cmp [esi+0x146],eax
 jne represent_step
 mov eax,[esi+0x163]
 cmp dword ptr [{SCRATCH + 0x20:#x}],0
 jne represent_any
 cmp eax,ecx
 je represent_found
 jmp represent_step
represent_any:
 cmp eax,1
 je represent_found
 cmp eax,38
 je represent_found
represent_step:
 add edi,8
 jmp represent_slot
represent_next_search:
 cmp dword ptr [{SCRATCH + 0x20:#x}],0
 jne represent_failed
 mov dword ptr [{SCRATCH + 0x20:#x}],1
 jmp represent_search
represent_found:
 mov eax,[esi+0x9a]
 mov [ebx+0x135],eax
 mov eax,[esi+0x9e]
 mov [ebx+0x139],eax
 mov eax,[esi+0xa2]
 mov [ebx+0x13d],eax
 cmp ecx,1
 jne represent_guest_bit
 or dword ptr [{BITS:#x}],1
 jmp represent_done
represent_guest_bit:
 or dword ptr [{BITS:#x}],2
represent_done:
 popad
 popfd
 jmp {PLACED:#x}
represent_failed:
 mov dword ptr [{S:#x}],14
 popad
 popfd
 xor eax,eax
 jmp {NOT_PLACED:#x}
represent_pass:
 popad
 popfd
 jmp {FIXUPS[REPRESENT]:#x}

# 10. Fresh spawn tail (saved EFLAGS on the stack): skipped once both human controllers were placed on the loaded World.
spawn:
 cmp dword ptr [{ROUTER_STATE:#x}],0
 jne spawn_prior
 cmp dword ptr [{LOBBY_CONTEXT:#x}],{CONTEXT_FIRST_MISSION}
 jne spawn_prior
 cmp dword ptr [{S:#x}],3
 jne spawn_prior
 cmp ebx,[{S + 0x10:#x}]
 jne spawn_prior
 cmp dword ptr [{BITS:#x}],3
 jne spawn_prior
 cmp byte ptr [{LOADED_FLAG:#x}],1
 jne spawn_prior
 popfd
 jmp {SPAWN_SKIP:#x}
spawn_prior:
 jmp {FIXUPS[SPAWN]:#x}

# 11. World readiness tail (saved EFLAGS on the stack; ECX = World): not ready while this load's substitution is incomplete.
ready:
 cmp dword ptr [{ROUTER_STATE:#x}],0
 jne ready_prior
 cmp dword ptr [{LOBBY_CONTEXT:#x}],{CONTEXT_FIRST_MISSION}
 jne ready_prior
 cmp dword ptr [{S:#x}],0
 je ready_prior
 cmp ecx,[{S + 0x10:#x}]
 jne ready_prior
 cmp dword ptr [{S:#x}],3
 je ready_prior
 popfd
 xor eax,eax
 ret 8
ready_prior:
 jmp {FIXUPS[READY]:#x}

# 12. World start (the call at {WORLD_START:#x}: thiscall ECX = World, no stack arguments, AL = success).  The substituted first mission gets its Player records and the seeded-campaign words after the accepted start succeeded.
world_start:
 cmp dword ptr [{ROUTER_STATE:#x}],0
 jne start_prior
 cmp dword ptr [{LOBBY_CONTEXT:#x}],{CONTEXT_FIRST_MISSION}
 jne start_prior
 push ecx
 call {WORLD_START_PRIOR:#x}
 pushfd
 pushad
 test al,al
 jz started
 cmp dword ptr [{S:#x}],3
 jne started
 mov ebp,[{S + 0x10:#x}]
 cmp ebp,[esp+36]
 jne started
 cmp ebp,[{WORLD:#x}]
 jne started
 cmp byte ptr [ebp+0x7c9],1
 jne started
 cmp byte ptr [{LOADED_FLAG:#x}],1
 jne started
 mov eax,[ebp+0x737]
 sub eax,[ebp+0x733]
 cmp eax,{PLAYERS * PLAYER_SIZE}
 jne start_refused
 mov eax,[ebp+0x733]
 mov edx,{PLAYERS * PLAYER_SIZE}
 call readable
 test eax,eax
 jz start_refused
 # the whole table is checked before the first native call
 mov esi,[ebp+0x733]
 mov ebx,{PLAYERS}
start_check:
 cmp dword ptr [esi],{PLAYER_VTABLE:#x}
 jne start_refused
 cmp dword ptr [esi+0x4f],128
 ja start_refused
 add esi,{PLAYER_SIZE}
 dec ebx
 jnz start_check
 mov dword ptr [{BUILT:#x}],0
 mov esi,[ebp+0x733]
 mov ebx,{PLAYERS}
start_build:
 cmp dword ptr [esi+0x4f],0
 je start_next
 mov eax,[esi+0x14d]
 cmp eax,[esi+0x151]
 jne start_next
 mov ecx,esi
 call {PLAYER_RECORDS:#x}
 inc dword ptr [{BUILT:#x}]
start_next:
 add esi,{PLAYER_SIZE}
 dec ebx
 jnz start_build
 mov [{SEED_WORLD:#x}],ebp
 mov dword ptr [{SEED_STATE:#x}],2
 jmp started
start_refused:
 mov dword ptr [{S:#x}],14
 mov byte ptr [esp+28],0
started:
 popad
 popfd
 lea esp,[esp+4]
 ret
start_prior:
 jmp {WORLD_START_PRIOR:#x}

# World load (thiscall ECX = World; [ESP] return, +4 path String*, +8 mode, +16 Client): the relocated Bunker substitution.
substitute:
 pushfd
 pushad
 cmp dword ptr [esp+36],{LOADER_RETURN:#x}
 jne forward
 cmp dword ptr [esp+44],1
 jne forward
 mov eax,[esp+40]
 mov edx,4
 call readable
 test eax,eax
 jz forward
 mov eax,[esp+40]
 mov esi,[eax]
 mov eax,esi
 mov edx,{2 * (len(ALIAS) + 1)}
 call readable
 test eax,eax
 jz forward
 mov edi,offset alias_wide
 mov ecx,{2 * (len(ALIAS) + 1)}
 cld
 repe cmpsb
 jne forward
 cmp dword ptr [{S:#x}],0
 je fresh
 mov dword ptr [{S:#x}],15
 mov eax,[esp+24]
 mov [{S + 0x10:#x}],eax
 jmp refuse
fresh:
 mov dword ptr [{S:#x}],10
 mov eax,[esp+24]
 mov [{S + 0x10:#x}],eax
 cmp eax,[{WORLD:#x}]
 jne refuse
 mov edx,0x800
 call readable
 test eax,eax
 jz refuse
 mov eax,[esp+52]
 mov edx,0x255
 call readable
 test eax,eax
 jz refuse
 mov edi,[esp+52]
 cmp dword ptr [edi],{CLIENT_VTABLES[0]:#x}
 jne refuse
 cmp dword ptr [edi+9],{CLIENT_VTABLES[1]:#x}
 jne refuse
 cmp byte ptr [edi+0x24e],0
 jne refuse
 mov eax,[{MANAGER:#x}]
 mov edx,0x260
 call readable
 test eax,eax
 jz refuse
 mov ebp,[{MANAGER:#x}]
 mov eax,[ebp+0x1cd]
 cmp eax,[ebp+0x1d1]
 jne refuse
 mov eax,[esp+24]
 mov [{S + 0x10:#x}],eax
 mov [{S + 0x14:#x}],edi
 mov dword ptr [{S:#x}],1
 push dword ptr [{MAXLEN:#x}]
 push offset cam_path
 mov ecx,{S + 8:#x}
 call {STRING_NEW:#x}
 sub esp,16
 mov dword ptr [esp],0x809594
 mov dword ptr [esp+4],0
 mov dword ptr [esp+8],0
 mov dword ptr [esp+12],0
 mov eax,esp
 push 0
 push 0
 push 0
 push eax
 push {S + 8:#x}
 mov ecx,ebp
 call {LOAD_CAM:#x}
 add esp,16
 mov [{S + 0x18:#x}],eax
 mov eax,[{S + 8:#x}]
 call release
 mov dword ptr [{S + 8:#x}],0
 test byte ptr [{S + 0x18:#x}],0xff
 jz campaign_refused
 cmp dword ptr [ebp+0x14],1
 jne campaign_refused
 mov eax,[ebp+0x1d1]
 sub eax,[ebp+0x1cd]
 cmp eax,{LOCATION * LOCATIONS[0]}
 jb campaign_refused
 cmp eax,{LOCATION * LOCATIONS[1]}
 ja campaign_refused
 push eax
 xor edx,edx
 mov ecx,{LOCATION}
 div ecx
 pop eax
 test edx,edx
 jnz campaign_refused
 mov edx,eax
 mov eax,[ebp+0x1cd]
 call readable
 test eax,eax
 jz campaign_refused
 mov esi,[ebp+0x10]
 mov eax,esi
 mov edx,{2 * (len(CURRENT) + 1)}
 call readable
 test eax,eax
 jz campaign_refused
 mov edi,offset current_wide
 mov ecx,{2 * (len(CURRENT) + 1)}
 repe cmpsb
 jne campaign_refused
 push dword ptr [{MAXLEN:#x}]
 push offset save_path
 mov ecx,{S + 4:#x}
 call {STRING_NEW:#x}
 mov dword ptr [esp+40],{S + 4:#x}
 mov dword ptr [{S:#x}],2
 mov dword ptr [{S + 0x68:#x}],0
 mov dword ptr [{S + 0x6c:#x}],0
 mov dword ptr [{BITS:#x}],0
 jmp forward
campaign_refused:
 mov dword ptr [{S:#x}],12
refuse:
 popad
 popfd
 xor eax,eax
 ret 16
forward:
 popad
 popfd
 push dword ptr [esp+16]
 push dword ptr [esp+16]
 push dword ptr [esp+16]
 push dword ptr [esp+16]
 call {LOAD_WORLD:#x}
 pushfd
 pushad
 cmp dword ptr [esp+40],{S + 4:#x}
 jne loaded
 cmp dword ptr [{S:#x}],2
 jne loaded
 mov [{S + 0x1c:#x}],eax
 mov dword ptr [{S:#x}],11
 test al,al
 jz release_path
 cmp dword ptr [{S + 0x6c:#x}],1
 jne unverified
 cmp byte ptr [{S + 0x68:#x}],0
 je unverified
 mov dword ptr [{S:#x}],3
 jmp release_path
unverified:
 mov dword ptr [{S:#x}],13
 mov dword ptr [esp+28],0
release_path:
 mov eax,[{S + 4:#x}]
 call release
 mov dword ptr [{S + 4:#x}],0
loaded:
 popad
 popfd
 ret 16

# EAX = String data pointer: drop one reference.
release:
 sub eax,12
 dec dword ptr [eax]
 jnz released
 push eax
 call {STRING_FREE:#x}
 add esp,4
released:
 ret

# EAX = pointer, EDX = length: EAX = 1 when readable (ECX and EDX preserved).
readable:
 push ecx
 push edx
 cmp eax,0x10000
 jb unreadable
 mov ecx,eax
 add ecx,edx
 jc unreadable
 push edx
 push eax
 call dword ptr [{READABLE_IAT:#x}]
 test eax,eax
 sete al
 movzx eax,al
 pop edx
 pop ecx
 ret
unreadable:
 xor eax,eax
 pop edx
 pop ecx
 ret

alias_ascii: .asciz "{ALIAS}"
cam_path: .asciz "{CAM_PATH}"
save_path: .asciz "{SAVE_PATH}"
.balign 2
alias_lower: .byte {alias_lower}
alias_wide: .byte {alias}
current_wide: .byte {current}
'''


def build(address):
    from tools.campaign_freeport_debrief_patch import assemble
    machine, symbols = assemble(source(), address, 'lobby')
    if len(machine) > hotfix.PAGE:
        raise ValueError('Bounded M1 Load page required')
    return machine + bytes(hotfix.PAGE - len(machine)), symbols


def plan(raw):
    verify(raw)
    machine, symbols = build(hotfix.next_page_address(raw))
    patches = [(site, b'\xe9' + hotfix.rel32(site, symbols[name])) for site, name in
               ((LOBBY, 'lobby'), (RESPONSE, 'response'), (MAP, 'map_choice'), (MAGIC, 'magic'), (CARRIER, 'carrier'), (ROUTER, 'router'), (OBSERVER, 'observer'),
                (SPEECH, 'speech'), (REPRESENT, 'represent'), (SPAWN, 'spawn'), (READY, 'ready'))]
    patches.append((WORLD_START, b'\xe8' + hotfix.rel32(WORLD_START, symbols['world_start'])))
    return machine, patches


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)
