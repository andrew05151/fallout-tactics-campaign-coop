"""Generated existing read-only campaign fields; host-specific process proof is supplied by recorder."""
import math
import struct
from types import SimpleNamespace
def require(ok,why):
    if not ok:raise ValueError(why)
hp=SimpleNamespace(require=require,WORLD_SLOT=0x8bc564,ACTOR_VTABLE=0x80c1d0,STATUS_VTABLE=0x824c24)
observer=SimpleNamespace(hp=hp)
patch=SimpleNamespace(DATA=0x91f000)
ACTORS={'CORE_prefab1':('Mick',(1,)),'CORE_rec_hf03':('Farsight',(1,38)),
 'CORE_rec_hm09':('Stitch',(1,)),'CORE_Mis01_Hawkeye':('Shaman',(2,)),
 'CORE_Mis01_Elder':('Village Elder',(11,)),'CORE_Mis01_RaiderLeader':('Horus',(36,))}
SOLDIERS=frozenset(('Mick','Farsight','Stitch'))
EXPECTED=frozenset((name,38 if name=='Farsight' else owners[0]) for name,owners in ACTORS.values())
VARIABLES=frozenset(('M01_All_Raiders_Dead','M01_Raider_Leader_Dead','M01_Elder_Encountered',
 'M01_Shaman_Encountered','M01_BOS_All_Alive','M01_Tribals_Attacked','Debrief_Complete'))
PLAYER_INDICES=(1,2,3,11,36,38)
PLAYER_STRIDE=0x15d
PLAYER_VTABLE=0x80942c
def faction_state(mem, world):
    """Finite raw fields used by native C5 reaction function0x505880.

    Returns ranges to recheck after the remaining snapshot. This observes data;
    it does not call native reaction code or infer that an interaction executed.
    """
    header = mem.read(world + 0x733, 8)
    begin, end = struct.unpack('<II', header)
    hp.require(0 < begin < end < 2**32 and (end-begin) % PLAYER_STRIDE == 0
               and max(PLAYER_INDICES) < (end-begin)//PLAYER_STRIDE <= 64,
               'campaign Player vector bounds invalid')
    checks = [(world + 0x733, header)]
    players = []
    for index in PLAYER_INDICES:
        address = begin + index*PLAYER_STRIDE
        vtable = mem.read(address, 4)
        identity = mem.read(address + 0x39, 6)
        kind_raw = mem.read(address + 0x159, 4)
        team, ident = struct.unpack('<Hi', identity)
        kind = struct.unpack('<i', kind_raw)[0]
        hp.require(struct.unpack('<I', vtable)[0] == PLAYER_VTABLE and ident == index
                   and 0 <= team <= 8 and 0 <= kind <= 3,
                   'campaign Player vtable/index/team/kind invalid')
        checks.extend(((address, vtable), (address + 0x39, identity), (address + 0x159, kind_raw)))
        players.append(dict(playerindex=index, team_index_raw=team, kind_raw=kind))
    matrix = mem.read(world + 0x571, 81)
    checks.append((world + 0x571, matrix))
    return dict(players=players, reaction_matrix_raw=[list(struct.unpack('<9b', matrix[i:i+9]))
                                                   for i in range(0, 81, 9)]), checks

def state(mem):
    """FTSE packed World/Actor layouts, with native table/sequence checks.

    The layout is source-grounded, but new camera/variable semantics need live
    qualification. Output is asynchronous; no common simulation phase is proved.
    """
    world = mem.u32(hp.WORLD_SLOT)
    header = mem.read(world + 0x743, 18)
    start, end, cap, _, dummy = struct.unpack('<IIIHI', header)
    hp.require(0 < start <= end <= cap < 2**32 and (end-start) % 8 == 0
               and (cap-start) % 8 == 0 and 0 < (end-start)//8 <= 65536
               and (cap-start)//8 <= 65536 and dummy != 0, 'campaign entity table bounds invalid')
    table = mem.read(start, end-start)
    actors, identities = [], set()
    for index in range(len(table)//8):
        pointer, _, sequence = struct.unpack_from('<IhH', table, index*8)
        if not pointer or pointer == dummy or mem.u32(pointer) != hp.ACTOR_VTABLE:
            continue
        ident = mem.u32(pointer + 0x146)
        hp.require(ident == (index << 16) | sequence, 'campaign Actor ID/sequence differs')
        name_pointer = mem.u32(pointer + 0x152)
        key = mem.text(name_pointer)
        if key not in ACTORS:
            continue
        name, owners = ACTORS[key]
        owner = mem.unpack('<i', pointer + 0x163)
        hp.require(owner in owners and (name, owner) not in identities and len(actors) < 7,
                   'campaign Actor owner/uniqueness differs')
        hp.require(mem.u32(pointer + 0x27d) == hp.STATUS_VTABLE, 'campaign ActorStatus differs')
        health = mem.unpack('<i', pointer + 0x281)
        position = struct.unpack('<fff', mem.read(pointer + 0x9a, 12))
        hp.require(-10000 <= health <= 100000 and all(math.isfinite(v) and abs(v) <= 1e6 for v in position),
                   'campaign Actor scalar bounds invalid')
        hp.require(mem.read(start + index*8, 8) == table[index*8:index*8+8]
                   and mem.u32(pointer) == hp.ACTOR_VTABLE and mem.u32(pointer + 0x146) == ident
                   and mem.unpack('<i', pointer + 0x163) == owner
                   and mem.u32(pointer + 0x27d) == hp.STATUS_VTABLE
                   and mem.u32(pointer + 0x152) == name_pointer and mem.text(name_pointer) == key,
                   'campaign Actor changed during read')
        actors.append(dict(name=name, internal_key=key, playerindex=owner, full_id=ident,
                           actor_address=hex(pointer), hp_field_address=hex(pointer + 0x281),
                           hp=health, position=list(position)))
        identities.add((name, owner))
    hp.require({'Village Elder', 'Shaman', 'Horus'} <= {a['name'] for a in actors},
               'campaign NPC identities not all ready')
    # FTSE World.h pack(1): values at386/38a/38e; keys at396/39a/39e.
    var_header = mem.read(world + 0x386, 32)
    vb, ve, vc, _, kb, ke, kc, _ = struct.unpack('<8I', var_header)
    hp.require(0 < vb <= ve <= vc < 2**32 and 0 < kb <= ke <= kc < 2**32
               and (ve-vb) == (ke-kb) and all(x % 4 == 0 for x in (ve-vb, vc-vb, ke-kb, kc-kb))
               and 0 < (ve-vb)//4 <= 256 and max(vc-vb, kc-kb) <= 256*4,
               'campaign variable vectors invalid')
    values, keys = mem.read(vb, ve-vb), mem.read(kb, ke-kb)
    variables = {}
    for i in range((ke-kb)//4):
        key = mem.text(struct.unpack_from('<I', keys, i*4)[0])
        if key in VARIABLES:
            hp.require(key not in variables, 'duplicate campaign variable')
            variables[key] = mem.text(struct.unpack_from('<I', values, i*4)[0])
    hp.require(VARIABLES == variables.keys(), 'required campaign variables not ready')
    camera = list(struct.unpack('<fff', mem.read(world + 0x4c, 12)))
    hp.require(all(math.isfinite(v) and abs(v) <= 1e6 for v in camera), 'camera scalar invalid')
    factions, faction_checks = faction_state(mem, world)
    hp.require(mem.u32(hp.WORLD_SLOT) == world and mem.read(world+0x743, 18) == header
               and mem.read(start, len(table)) == table and mem.read(world+0x386, 32) == var_header
               and mem.read(vb, len(values)) == values and mem.read(kb, len(keys)) == keys,
               'campaign World/table/variable vectors changed')
    hp.require(all(mem.read(address, len(data)) == data for address, data in faction_checks),
               'campaign Player/faction fields changed during read')
    return dict(actors=actors, mission_variables=variables, camera_center_candidate=camera,
                **factions,
                world_end_due_raw=mem.u32(world+0x2d5), world_counter_raw=mem.u32(world+0x2eb),
                multiplayer_flag_raw=mem.unpack('<B', world+0x7c9))

def equipment_state(mem, result):
    hp = observer.hp
    actors = result['actors']
    hp.require(len(actors) == len(EXPECTED) and
               {(a['name'], a['playerindex']) for a in actors} == EXPECTED,
               'equipment diagnostic requires exact original MP15 tracked actors')
    world = mem.u32(hp.WORLD_SLOT)
    header = mem.read(world + 0x743, 18)
    begin, end, cap, _, dummy = struct.unpack('<IIIHI', header)
    hp.require(0 < begin <= end <= cap < 2**32 and (end-begin) % 8 == 0
               and (cap-begin) % 8 == 0 and 0 < (end-begin)//8 <= 65536
               and (cap-begin)//8 <= 65536 and dummy != 0,
               'equipment entity-table bounds invalid')
    before = mem.u32(world + 0x2eb)
    checks = []
    for actor in actors:
        address, ident = int(actor['actor_address'], 16), actor['full_id']
        hp.require(type(ident) is int and 0 < ident < 2**32 and
                   0x10000 <= address < 2**32 - 0x102a,
                   'equipment Actor address/ID invalid')
        index, sequence = ident >> 16, ident & 0xffff
        hp.require(index < (end-begin)//8, 'equipment Actor slot outside table')
        entry_address = begin + index * 8
        entry = mem.read(entry_address, 8)
        pointer, _, actual_sequence = struct.unpack('<IhH', entry)
        hp.require(pointer == address and pointer != dummy and actual_sequence == sequence,
                   'equipment Actor table identity differs')
        identity = ((address, struct.pack('<I', hp.ACTOR_VTABLE)),
                    (address + 0x146, struct.pack('<I', ident)),
                    (address + 0x163, struct.pack('<i', actor['playerindex'])),
                    (address + 0x27d, struct.pack('<I', hp.STATUS_VTABLE)))
        hp.require(all(mem.read(at, len(value)) == value for at, value in identity),
                   'equipment Actor identity differs')
        name_pointer = mem.u32(address + 0x152)
        hp.require(mem.text(name_pointer) == actor['internal_key'], 'equipment Actor name differs')
        gear = mem.read(address + 0x100e, 12)
        hand = mem.read(address + 0x1029, 1)
        actor['equipped_full_ids_raw'] = list(struct.unpack('<III', gear))
        actor['active_hand_raw'] = hand[0]
        checks.extend(((entry_address, entry), *identity,
                       (address + 0x152, struct.pack('<I', name_pointer)),
                       (address + 0x100e, gear), (address + 0x1029, hand)))
    # Re-read bounded strings before final identity checks: stable pointers alone
    # do not prove that their contents stayed unchanged.
    for actor in actors:
        hp.require(mem.text(mem.u32(int(actor['actor_address'], 16) + 0x152))
                   == actor['internal_key'], 'equipment final Actor name changed')
    hp.require(mem.u32(hp.WORLD_SLOT) == world and mem.read(world + 0x743, 18) == header
               and all(mem.read(at, len(value)) == value for at, value in checks),
               'equipment World/table/Actor/gear changed during read')
    result['equipment_counter_before_raw'] = before
    result['equipment_counter_after_raw'] = mem.u32(world + 0x2eb)
    result['equipment_limits'] = ('Raw handles only; referenced items not resolved. '
                                  'Asynchronous read; no common-phase synchronization proof.')
    return result

def census(mem, result):
    hp = observer.hp
    world = mem.u32(hp.WORLD_SLOT)
    header = mem.read(world+0x743, 18)
    begin, end, cap, _, dummy = struct.unpack('<IIIHI', header)
    hp.require(0 < begin <= end <= cap < 2**32 and (end-begin) % 8 == 0
               and (cap-begin) % 8 == 0 and 0 < (end-begin)//8 <= 65536
               and (cap-begin)//8 <= 65536 and dummy != 0, 'original roster table invalid')
    table = mem.read(begin, end-begin)
    originals = [a for a in result['actors'] if a['name'] in SOLDIERS]
    expected = {(a['full_id'], a['playerindex']) for a in originals}
    hp.require(len(originals) == len(expected) == 3 and
               {a['name'] for a in originals} == SOLDIERS,
               'Exactly three distinct original soldiers required')
    found, checks = set(), []
    for index in range(len(table)//8):
        pointer, _, generation = struct.unpack_from('<IhH', table, index*8)
        if not pointer or pointer == dummy:
            continue
        vtable = mem.read(pointer, 4)
        checks.append((pointer, vtable))
        if struct.unpack('<I', vtable)[0] != hp.ACTOR_VTABLE:
            continue
        ident_raw = mem.read(pointer+0x146, 4)
        owner_raw = mem.read(pointer+0x163, 4)
        ident, owner = struct.unpack('<I', ident_raw)[0], struct.unpack('<i', owner_raw)[0]
        hp.require(ident == (index << 16) | generation, 'original roster generation differs')
        checks.extend(((pointer+0x146, ident_raw), (pointer+0x163, owner_raw)))
        if owner in (1, 38):
            hp.require((ident, owner) in expected, 'Additional human soldier refused')
            found.add((ident, owner))
    hp.require(found == expected, 'Original soldier missing from human census')
    for actor in originals:
        address = int(actor['actor_address'], 16)
        # C5 trait pointer table8a6b8c names experience at attribute offset29.
        # FTSE GetXP reads current table3: Actor+c4d. Derived maxHP is offset59.
        xp = mem.read(address+0xc76, 4)
        maximum = mem.read(address+0xca6, 4)
        actor['experience_raw'] = struct.unpack('<i', xp)[0]
        actor['maximum_hp_raw'] = struct.unpack('<i', maximum)[0]
        checks.extend(((address+0xc76, xp), (address+0xca6, maximum)))
    hp.require(mem.u32(hp.WORLD_SLOT) == world and mem.read(world+0x743, 18) == header
               and mem.read(begin, len(table)) == table
               and all(mem.read(at, len(value)) == value for at, value in checks),
               'Original roster/XP fields changed during read')
    result['human_actor_census'] = [dict(full_id=i, playerindex=o) for i, o in sorted(found)]
    result['human_actor_count'] = len(found)
    result['squad_limits'] = ('Three original starting soldiers; no purchased actors. '
                              'Finite census, not host recruitment or campaign persistence.')
    return result

def progress(mem, result):
    hp = observer.hp
    world = mem.u32(hp.WORLD_SLOT)
    # Native505b63 returns World+729 for the RNG; special mode505b50 uses8bc560.
    flag = mem.read(0x8bdd8b, 1)[0]
    result['rng_mode_flag_raw'] = flag
    result['world_rng_state_raw'] = mem.u32(world+0x729)
    result['alternate_rng_state_raw'] = mem.u32(0x8bc560)
    result['rng_sample_counter_raw'] = mem.u32(world+0x2eb)
    hp.require(mem.u32(hp.WORLD_SLOT) == world, 'RNG World changed during read')
    result['rng_limits'] = 'Asynchronous raw state, not common-phase RNG equality proof'
    return result

def ending_state(mem, result):
    hp=observer.hp;checks=[]
    def read(at,size):
        data=mem.read(at,size);checks.append((at,data));return data
    def u32(at):return struct.unpack('<I',read(at,4))[0]
    def members(base,offset):
        head,count=struct.unpack('<II',read(base+offset,8))
        hp.require(0<head<2**32-64 and count<=2,'Ending native membership bounds differ')
        first,last=struct.unpack('<II',read(head,8));node=first;previous=head;rows=[]
        for _ in range(count):
            hp.require(node!=head and 0<node<2**32-64,'Ending native member pointer differs')
            raw=read(node,0x3d)
            nxt,prev=struct.unpack_from('<II',raw)
            identity,slot=struct.unpack_from('<II',raw,0x35)
            hp.require(prev==previous and identity!=0 and slot<16
                       and raw[8]<=1 and raw[9]<=3,'Ending native member record differs')
            rows.append(dict(native_id=identity,slot=slot,active_raw=raw[8],
                             ready_raw=raw[9],launch_ack_raw=raw[11],
                             participant_raw=raw[15],provider_id_raw=struct.unpack_from('<I',raw,0x31)[0]))
            previous,node=node,nxt
        hp.require(node==head and last==previous,'Ending native circular list changed')
        hp.require(len({r['native_id'] for r in rows})==len(rows)
                   and len({r['slot'] for r in rows})==len(rows),'Ending duplicate native membership')
        return rows
    world=u32(hp.WORLD_SLOT);game=u32(0x8bc384)
    hp.require(game!=0 and u32(game)==0x801ac8,'Ending WGameMain differs')
    client=u32(game+0xfe)
    hp.require(client!=0 and u32(client)==0x824ec0,'Ending native client differs')
    window=u32(0x8bc494);closed=read(0x8abd9d,1)[0]
    hp.require(closed<=1,'Ending local completion boolean differs')
    own_id=u32(client+0x130);ready=read(client+0x104,1)[0]
    hp.require(own_id!=0 and ready<=3,'Ending local native identity/readiness differs')
    local=struct.unpack('<8I',read(patch.DATA,32))
    active,scope_world,scope_game,scope_client,scope_window,scope_own,scope_peer,ack=local
    hp.require(active<=1 and ack<=1,'Ending owned phase fields differ')
    replicas=members(client,0x142)
    server=u32(client+0x248);server_rows=None
    if server:
        hp.require(u32(server)==0x825260,'Ending native server differs')
        server_rows=members(server,0xdb)
    result['debrief_readiness_raw']=dict(
        active=active,actual_local_done=ack,original_local_complete=closed,
        original_window=hex(window),stored_window=hex(scope_window),
        scope_matches_current=bool(active and (scope_world,scope_game,scope_client)==(world,game,client)),
        stored_native_ids=[scope_own,scope_peer],local_native_id=own_id,
        local_ready=ready,client_members=replicas,server_members=server_rows,
        both_client_replicas_three=(len(replicas)==2 and all(r['ready_raw']==3 for r in replicas)),
        limits='Raw asynchronous native transport IDs/readiness; IDs are not campaign Player1/38. '
               'Owned scratch fields are not read as completion verdicts. No common-phase proof.')
    hp.require(all(mem.read(at,len(data))==data for at,data in checks),
               'Ending phase/native membership changed during read')
    return result

def capture_state(mem):
    global EXPECTED
    result=state(mem)
    actual=frozenset((a['name'],a['playerindex']) for a in result['actors'])
    original=EXPECTED
    allowed=(original,(original-{('Farsight',38)})|{('Farsight',1)})
    require(len(result['actors'])==6 and actual in allowed,'Finite MP22 original ownership phase required')
    try:
        EXPECTED=actual
        result=equipment_state(mem,result)
    finally:EXPECTED=original
    return progress(mem,census(mem,result))
