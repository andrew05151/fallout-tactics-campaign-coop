"""Finite native Freeport saved-World continuation ENTRY diagnostic.

Preserves the authentic saved entity file and 35 remaining triggers. The native
loader uses a derived original base for terrain/MPH only (fullLoad=0). This does
not prove runtime admission, guest activation, quest completion or rejoin.
"""
from dataclasses import dataclass
import json
import struct

from tools import mission_original_squad as native
from tools import mission_two_player as coop

m=coop.m
SAVE_SHA='e2d84704c9e58c1b69eeba08430c0d93a4736ec6283a55f9b523a44ba10ab64b'
BASE_SHA='b4b5b20b80ad66a015e4271a0c1ca3456cfd90ced8327fe2e6435d714c9a4761'
TEMPLATE_SHA='1aa9fff1d1c9ba705557a098078bb87100d04dfa6f742715094d0ff7e4780400'
BASE_NAME='missions/alpha02-continuation/Freeport-Base.mis'
PLAYER=coop.team.PLAYER
TEAM=coop.team.TEAM
GROUP=b'<Group Header>\x003\0'
MANAGER=b'<TriggerManager>\x001\0'


@dataclass(frozen=True)
class Checkpoint:
    name: str
    save_sha256: str
    campaign_sha256: str
    live_entities: int
    player_start: int
    player_end: int
    host_claim_offset: int
    # Name, stable original key, current native slot, desired owner, owner offset.
    actors: tuple
    ownership_sha256: str | None = None
    parent_campaign_sha256: str = '63d29a8c812f8f57ca1d4dfc47bbb4246f3c99b7d450febb6c4cb4ef47a38899'

    @property
    def host_slot(self):return next(a[2] for a in self.actors if a[0]=='Mick')

    @property
    def guest_slot(self):return next(a[2] for a in self.actors if a[3]==38)


CHECKPOINTS={
    'casualty':Checkpoint('casualty',SAVE_SHA,
        'ef2bcd3f92b855626af3b5bc07e5e96deea7de12620b874dcc6677027fa6de1b',
        673,1556975,1563385,1557396,
        (('Mick','CORE_prefab1',941,1,1420730),
         ('Stitch','CORE_rec_hm09',922,38,1377725))),
    'squad':Checkpoint('squad',
        'ef24ce75ff7562d15d7a8459b81330907203fd26896ebaedd05532824796c6d6',
        '6d9e3b268e1b7054980fb06d0549d62110f1d84c958c6a0f7606b6dbb501def2',
        685,1594087,1600502,1594513,
        (('Mick','CORE_prefab1',940,1,1419484),
         ('Stitch','CORE_rec_hm09',922,1,1378722),
         ('Farsight','CORE_rec_hf03',963,38,1491272)),
        '77457afa3d0f6c39079ab635507afd8bc38ef83c51a1a29f173f39f3b317ddb9'),
}


def checkpoint(name='casualty'):
    if isinstance(name,Checkpoint):return name
    try:return CHECKPOINTS[name]
    except (KeyError,TypeError):raise ValueError('Known finite native checkpoint required') from None


def ownership_record(spec,raw):
    if spec.ownership_sha256 is None:
        if raw is not None:raise ValueError('Casualty diagnostic has no original surviving-guest mapping')
        return None
    if not isinstance(raw,bytes) or m.sha256(raw)!=spec.ownership_sha256:
        raise ValueError('Exact preserved original assignment record required')
    record=json.loads(raw)
    if (record.get('schema')!='fot-coop-ownership-1' or record.get('campaign_sha256')!=
        spec.parent_campaign_sha256):
        raise ValueError('Original assignment campaign binding differs')
    rows=record.get('source_actor_keys_and_assignments',[])
    expected={key:(owner,'guest' if owner==38 else 'host') for _,key,_,owner,_ in spec.actors}
    actual={row['internal_key']:(row['pre_terminal_owner'],row['human_role']) for row in rows}
    if len(rows)!=len(expected) or actual!=expected:
        raise ValueError('Original assignment identities/roles differ')
    return record


def text(reader):
    size=reader.uint();wide=bool(size&0x80000000);size&=0x7fffffff
    if size>4096:raise ValueError('Native structural string exceeds bound')
    return reader.take(size*(2 if wide else 1)).decode('utf-16-le' if wide else 'utf-8')


def string(value,wide=False):
    raw=value.encode('utf-16-le' if wide else 'utf-8')
    return struct.pack('<I',len(value)|(0x80000000 if wide else 0))+raw


def player(reader):
    start=reader.offset
    if reader.take(len(PLAYER))!=PLAYER:raise ValueError('Native Player v8 required')
    name=text(reader);kind=reader.uint();reader.take(20)
    groups=[]
    for _ in range(5):
        if reader.take(len(GROUP))!=GROUP:raise ValueError('Native GroupHeader v3 required')
        count=reader.uint()
        if count>1000:raise ValueError('Native group exceeds bound')
        groups.append(reader.take(count))
    reader.take(4);claimed_at=reader.offset;claimed=reader.take(1)[0];reader.take(12)
    for stride in (4,12,12):
        count=reader.uint()
        if count>1000:raise ValueError('Native Player vector exceeds bound')
        reader.take(count*stride)
    if reader.take(len(coop.team.PINFO))!=coop.team.PINFO:
        raise ValueError('Native PInfoH v1 required')
    pinfo=reader.take(47);trailer=reader.take(12)
    return dict(start=start,end=reader.offset,name=name,kind=kind,groups=groups,
                pinfo=pinfo,trailer=trailer,claimed_at=claimed_at,claimed=claimed)


def players(payload,count_at,expected):
    r=m.Reader(payload,count_at)
    if r.uint()!=expected:raise ValueError('Exact controller count required')
    rows=[player(r) for _ in range(expected)]
    if payload[r.offset:r.offset+len(TEAM)]!=TEAM:
        raise ValueError('Player records must end at Team0')
    return rows,r.offset


def replace(payload,edits):
    result=bytearray();cursor=0;inverse=[]
    for start,end,new in sorted(edits):
        if not cursor<=start<=end<=len(payload):raise ValueError('Overlapping finite edits')
        result+=payload[cursor:start];inverse.append((len(result),len(result)+len(new),payload[start:end]))
        result+=new;cursor=end
    result+=payload[cursor:];restored=bytes(result)
    for start,end,old in reversed(inverse):restored=restored[:start]+old+restored[end:]
    if restored!=payload:raise ValueError('Finite edit inverse failed')
    return bytes(result)


def pack(parsed,payload):
    raw=parsed.header[:-8]+struct.pack('<II',len(payload),len(payload))+coop.team.mode._stored_zlib(payload)
    if m.parse(raw).payload!=payload:raise ValueError('Native World roundtrip differs')
    return raw


def base_bytes(raw):
    if m.sha256(raw)!=BASE_SHA:raise ValueError('Exact original Freeport base required')
    before=m.parse(raw);vectors,at,mode,maximum=coop.team._mph(before.payload)
    values=[[v for _,v in row] for row in vectors]
    if (values[1]!=list(range(1,8)) or values[2:]!=[['BOS'],[1],[1],[0]]
            or (at,mode,maximum)!=(182,0,2)):
        raise ValueError('Original Freeport metadata differs')
    old_names=list(values[0]);values[0].append('Co-op BOS');values[1].append(8)
    values[2].append('Guest');values[3].append(38);values[4].append(8);values[5].append(0)
    prefix=before.payload[:8]
    for index,row in enumerate(values):
        prefix+=struct.pack('<I',len(row))+b''.join(
            string(v) if index in (0,2) else struct.pack('<I',v) for v in row)
    payload=prefix+struct.pack('<II',2,2)+before.payload[at+8:]
    result=pack(before,payload)
    _,new_at,_,_=coop.team._mph(payload)
    if payload[new_at+8:]!=before.payload[at+8:]:raise ValueError('Base content beyond MPH changed')
    return result,old_names


def _retained_corpse(fields):
    """A party soldier who fell in an authored special, retained there as the stock corpse (controller 1, dead).

    Only authored encounters pass here (``ownerless_actors``).  The exit normalization keeps such a corpse under controller 1
    (``campaign_authored_cache.normalize_authored``) and it is not part of the travelling party
    (``mission_random_encounter_continuation.party_member``).  Native Z04 revisit after the Guest's soldier died (2026-12-21,
    image ff69ab5d): counting it as a party member refused the entry ('Canonical shared squad contains unexpected
    human-controlled actors').  Its bytes stay unchanged: the entity check below still compares every original entity.
    A corpse carries the native dead flag; a non-positive HP alone is not enough (Sol High review 1).
    """
    from tools import campaign_checkpoint
    return 'Player Index' in fields and fields['Player Index'].integer()==1 and campaign_checkpoint.marked_dead(fields)


def controller_of(fields,ownerless):
    """An Actor's ``Player Index``.  Story-mission starts file map units without the field under controller 0 (``ownerless``:
    None); every shipped mission requires it, as before (a missing field is refused)."""
    if ownerless and 'Player Index' not in fields:return None
    return fields['Player Index'].integer()


def vehicle_owner_edits(entities,new_owner):
    """``{vehicle slot: (Player Index offset, 4 bytes)}`` giving an occupied Vehicle the new owner of its driver Actor.

    Engine evidence (Opus, reviews/OPUS_M8_APC_DRIVER_OWNERSHIP_REPORT.md, BOS.exe 0x583b30/0x584884): every boarding writes the
    Vehicle's Player Index (+0x163) from the boarding Actor, so a native start World saved with a driver (St. Louis: APC 582,
    driver 1451, owner 1) has vehicle owner == driver owner.  Control follows the driver Actor's owner (click selection requires the
    Vehicle owner to be the local player, then selects the driver from that player's list), and the per-controller unit lists are
    rebuilt from Player Index at Load.  Rewriting only the Actors would leave a Guest-owned driver in a Host-owned vehicle that neither
    peer can click-select.  Only a driver that resolves to a controlled Actor linking back to the vehicle is considered; crew, seat,
    hands, inventory references and every passenger owner stay untouched.  ``new_owner`` maps a controlled Actor slot to its owner.
    """
    edits={}
    for index,node in entities.slots.items():
        if not node.table or entities.classes[node.kind]!='Vehicle':continue
        fields=node.table.fields
        if 'driver' not in fields or 'Player Index' not in fields or len(fields['driver'].raw)!=4:continue
        driver=struct.unpack('<I',fields['driver'].raw)[0]
        if not driver:continue
        actor=entities.slots.get(driver&0xffff)
        if (actor is None or actor.generation!=driver>>16 or driver&0xffff not in new_owner or not actor.table
                or entities.classes[actor.kind]!='Actor' or 'Vehicle' not in actor.table.fields
                or struct.unpack('<I',actor.table.fields['Vehicle'].raw)[0]!=(index|node.generation<<16)):
            continue
        owner=fields['Player Index']
        # the stock game writes the Vehicle's owner from whoever boarded last, either human after a mixed-crew save
        if owner.kind!=3 or len(owner.raw)!=4 or owner.integer() not in (1,38,new_owner[driver&0xffff]):
            raise ValueError('Occupied native Vehicle owner differs from the original Host')
        if owner.integer()!=new_owner[driver&0xffff]:
            edits[index]=(owner.offset,struct.pack('<I',new_owner[driver&0xffff]))
    return edits


@dataclass(frozen=True)
class SavedMission:
    """Authored mission differences for the shared native saved-World edit path."""
    label: str
    source_path: str
    derived_path: str
    base_sha256: str
    controller_count: int
    host_name: str
    original_trigger_count: int
    base_adapter: object
    allow_empty_triggers: bool = False
    # Team the Guest controller joins. 8 = the unused Co-op BOS team (Freeport, Rock Falls, encounters, M4...);
    # 1 = the Host's own BOS team for missions whose original script already names team 8 (shared-team variant:
    # no team record, relation or trigger edits, the Guest simply is a second human on team 1).
    guest_team: int = 8
    # Story-mission starts hold map units without a ``Player Index``; every other mission refuses them.
    ownerless_units: bool = False
    # An original authored encounter may hold ambient actors without the field (Alpha 5, Z19/Z23/Z24): they read as controller 0
    # exactly like a story start's units, but no vehicle follows its driver (the encounter's party vehicle keeps its recorded owner).
    ownerless_actors: bool = False


FREEPORT=SavedMission('Freeport','campaigns/missions/core/mission02.mis',
    BASE_NAME,BASE_SHA,23,'BOS',35,base_bytes)


def build_bytes(save,original_base,mp22,*,profile='casualty',ownership=None,roster=None,
                remaining_triggers=35):
    return build_saved_bytes(save,original_base,mp22,profile=profile,ownership=ownership,
        roster=roster,remaining_triggers=remaining_triggers,mission=FREEPORT)


SPEECH_LIST=b'<speechList>\x001\0'
SPEECH_NODE=b'<speech_node>\x003\0'


def live_relation_table(payload):
    """Offset of the live 9x9 relation table (the game's World+0x571) in a saved World payload.

    The native World writer serializes the speech list first: a count, then per node the tag, one byte and
    fourteen length-flagged strings; the 81-byte table follows the last node. A nonempty list therefore moves
    the table (23 of the 29 original authored bases have speech nodes), so it is found by consuming the list.
    Fails closed on any structural difference."""
    if payload.count(SPEECH_LIST)!=1:raise ValueError('One native speech list required')
    at=payload.index(SPEECH_LIST)+len(SPEECH_LIST)
    if at+4>len(payload):raise ValueError('Native speech list truncated')
    count=struct.unpack_from('<I',payload,at)[0]
    if count>1024:raise ValueError('Bounded native speech list required')
    reader=m.Reader(payload,at+4)
    for _ in range(count):
        if reader.take(len(SPEECH_NODE))!=SPEECH_NODE:raise ValueError('Native speech node tag differs')
        reader.take(1)
        for _ in range(14):text(reader)
    table=reader.offset
    if table+81>len(payload) or any(not -10<=v<=10 for v in struct.unpack_from('<81b',payload,table)):
        raise ValueError('Native live relation table differs')
    return table


def build_saved_bytes(save,original_base,mp22,*,profile,ownership,roster,
                      remaining_triggers,mission):
    """Preserve native graphs while adding the same two-human admission metadata.

    Mission callers own base/controller identities and authored script counts.
    Current roster bindings use full IDs and templates, never display names.
    This byte adapter does not admit a peer or change original quest behavior.
    """
    spec=checkpoint(profile)
    assignment=ownership_record(spec,ownership)if roster is None else None
    bindings={}
    minimum = 0 if roster is not None and mission.allow_empty_triggers else 1
    if (type(remaining_triggers)is not int or not minimum<=remaining_triggers<=128
            or (roster is None and remaining_triggers!=mission.original_trigger_count)):
        raise ValueError('Bounded native trigger context required')
    if roster is not None:
        if ownership is not None or not isinstance(roster,(tuple,list))or not 1<=len(roster)<=6:
            raise ValueError('One to six explicit current-ID native bindings required')
        for row in roster:
            if not isinstance(row,dict):raise ValueError('Current native binding required')
            ident,owner,template=(row.get(k)for k in ('native_full_id','owner','native_template'))
            if (type(ident)is not int or not 0<ident<=0xffffffff or ident in bindings
                    or type(owner)is not int or owner not in(1,38)
                    or not isinstance(template,str)):
                raise ValueError('Distinct full IDs, native templates and exclusive owners required')
            bindings[ident]=row
        if len(spec.actors)!=len(bindings):raise ValueError('Complete native binding required')
    if m.sha256(save)!=spec.save_sha256 or m.sha256(mp22)!=TEMPLATE_SHA:
        raise ValueError('Exact authentic native checkpoint and MP22 templates required')
    base,names=mission.base_adapter(original_base);before=native.saved_world(save);payload=before.payload
    if not before.header.startswith(b'<world>\x0070\0'):
        raise ValueError('Authentic saved World v70 required')
    r=m.Reader(payload);old_base=text(r);base_end=r.offset
    if old_base!=mission.source_path or payload[base_end:base_end+7]!=b'<sgd>\x005':
        raise ValueError('Authentic '+mission.label+' base/SGD prefix differs')
    starts=coop.team._positions(payload,PLAYER)
    if len(starts)!=mission.controller_count or starts[0]!=spec.player_start:
        raise ValueError('Original Player location differs')
    count_at=starts[0]-4;old_players,end=players(payload,count_at,mission.controller_count)
    if end!=spec.player_end:raise ValueError('Original Player span differs')
    host=old_players[1]
    if (host['name'],host['kind'],host['claimed_at'],host['claimed'])!=(mission.host_name,2,spec.host_claim_offset,1):
        raise ValueError('Authentic host session claim differs')
    templates=m.parse(mp22).payload;ps=coop.team._positions(templates,PLAYER)
    if len(ps)!=39:raise ValueError('Exact MP22 Player templates required')
    a=player(m.Reader(templates,ps[0]));b=player(m.Reader(templates,ps[38]))
    padding=templates[a['start']:a['end']];guest=templates[b['start']:b['end']]
    if (m.sha256(padding)!='9557076a1afa5f5f56297e2584f7d4d5732fe16cd2c44eeaa4712d08e9814fd6'
        or m.sha256(guest)!='d49a05d868b5e4c8da18dac51de1426bef72ba5574cb3e4b56a420e1116b7082'
        or a['kind']!=0 or any(a['groups']) or a['pinfo']!=bytes(47)
        or a['trailer']!=bytes(12) or b['name']!='Guest' or b['kind']!=2):
        raise ValueError('Finite empty-controller templates differ')
    shared=mission.guest_team==1
    if mission.guest_team not in (1,8):raise ValueError('Guest team must be Co-op BOS (8) or the Host team (1)')
    if shared:
        at=guest.index(coop.team.PINFO)+len(coop.team.PINFO)+13
        if guest.count(coop.team.PINFO)!=1 or struct.unpack_from('<H',guest,at)[0]!=8:
            raise ValueError('Guest controller team field differs')
        guest=guest[:at]+struct.pack('<H',1)+guest[at+2:]
    entities=native.entity_file(before)
    if entities.live!=spec.live_entities:raise ValueError('Authentic native entity census differs')
    relocate=mission.controller_count>38   # M5/M6/M7: original controller 38 exists and moves to the end (see below)
    controlled={s.index for s in entities.slots.values() if s.table
                and entities.classes[s.kind]=='Actor'
                and controller_of(s.table.fields,mission.ownerless_units or mission.ownerless_actors) in ((1,) if relocate else (1,38))
                and not (mission.ownerless_actors and _retained_corpse(s.table.fields))}
    if controlled!={row[2] for row in spec.actors} or len(controlled)!=len(spec.actors):
        raise ValueError('Canonical shared squad contains unexpected human-controlled actors')
    if roster is not None and set(bindings)!={
            entities.slots[ix].index<<16|entities.slots[ix].generation for ix in controlled}:
        raise ValueError('Bindings must cover every current native Actor full ID')
    owner_changes={}
    for name,key,index,wanted,offset in spec.actors:
        node=entities.slots[index];table=node.table
        if roster is None:
            matches=[s for s in entities.slots.values() if s.table and entities.classes[s.kind]=='Actor'
                     and s.table.fields['Display Name'].string()==key]
            if (len(matches)!=1 or matches[0].index!=index or node.generation!=0
                    or entities.classes[node.kind]!='Actor' or table.fields['Display Name'].string()!=key
                    or table.fields['Player Index'].integer()!=1 or table.fields['Player Index'].offset!=offset):
                raise ValueError('Original carried squad identity differs: '+name)
        else:
            row=bindings.get(node.index<<16|node.generation)
            if (row is None or row['owner']!=wanted or entities.classes[node.kind]!='Actor'
                    or table.fields['EntPath'].string()!=row['native_template']
                    or table.fields['Player Index'].integer()!=1
                    or table.fields['Player Index'].offset!=offset):
                raise ValueError('Current native Actor full ID/template/owner binding differs')
        if wanted!=1:owner_changes[index]=(offset,struct.pack('<I',wanted))
    vehicle_owners=(vehicle_owner_edits(entities,{index:wanted for _,_,index,wanted,_ in spec.actors})
                    if mission.ownerless_units else {})                   # shipped missions have no vehicles
    owner_changes.update(vehicle_owners)
    edits=[(0,base_end,string(mission.derived_path,wide=True)),
           (host['claimed_at'],host['claimed_at']+1,b'\0')]
    if relocate:
        # Guest takes index 38, the displaced original controller is appended after the originals and every
        # reference to it is rewritten (same-length edits), see tools/mission_story_controllers.py
        from tools import mission_story_controllers as relocation
        relocation_edits,moved_index,rewritten=relocation.relocation_edits(
            payload,before.tables,old_players,end,count_at,guest)
        edits+=relocation_edits
    else:
        edits+=[(count_at,count_at+4,struct.pack('<I',39)),(end,end,padding*(38-mission.controller_count)+guest)]
    edits.extend((offset,offset+4,value) for offset,value in owner_changes.values())
    # Team names use native wide strings. Preserve every old enabled team and
    # activate only the previously unused Team8 for the existing guest.
    tr=m.Reader(payload,end);team_rows=[]
    for index in range(9):
        start=tr.offset
        if tr.take(len(TEAM))!=TEAM:raise ValueError('Nine native Team v2 records required')
        name=text(tr);flags=tr.take(5);team_rows.append((name,start,tr.offset,flags))
    if [x[0] for x in team_rows[1:8]]!=names or (not shared and team_rows[8][0]!='Team 8'):
        raise ValueError('Original enabled '+mission.label+' team identities differ')
    if not shared:
        edits.append((team_rows[8][1],team_rows[8][2],TEAM+string('Co-op BOS',wide=True)+b'\1'+bytes(4)))
    speech=b'<speechList>\x001\0'
    if payload.count(speech)!=1:raise ValueError('Native speech section differs')
    matrix_at=payload.index(speech)-81
    matrix=[list(struct.unpack_from('<9b',payload,matrix_at+i*9)) for i in range(9)]
    revised=[list(row) for row in matrix]
    if not shared:
        for i in range(8):
            revised[8][i]=10 if i==1 else matrix[1][i]
            revised[i][8]=10 if i==1 else matrix[i][1]
        edits.append((matrix_at,matrix_at+81,b''.join(struct.pack('<9b',*row) for row in revised)))
    if mission.label=='encounter' and not shared:
        # An encounter World stores a second 9x9 relation table inside the speech section (the table the live
        # game reads; native Load keeps it at World+0x571 and only drifts it slowly toward the first). A stock
        # landscape/special has -10 between every pair of teams there, so without this the Guest team (8)
        # starts as an enemy of the Host team (1) and the Guest soldiers kill the Warrior within seconds.
        speech_at=live_relation_table(payload)
        if speech_at<=matrix_at+81:raise ValueError('Native live relation table precedes the first table')
        live=[list(struct.unpack_from('<9b',payload,speech_at+i*9)) for i in range(9)]
        live_revised=[list(row) for row in live]
        for i in range(8):
            live_revised[8][i]=10 if i==1 else live[1][i]
            live_revised[i][8]=10 if i==1 else live[i][1]
        edits.append((speech_at,speech_at+81,b''.join(struct.pack('<9b',*row) for row in live_revised)))
    if payload.count(MANAGER)!=1:raise ValueError('Native TriggerManager identity differs')
    manager=payload.index(MANAGER)+len(MANAGER)
    if struct.unpack_from('<I',payload,manager)[0]!=remaining_triggers:
        raise ValueError('Exact remaining original triggers required')
    first=manager+4
    if remaining_triggers and payload[first:first+len(coop.audit.TRIGGER)]!=coop.audit.TRIGGER:
        raise ValueError('Original first trigger boundary differs')
    if shared:
        trigger=b''  # the Guest is a second human on team 1: nothing to restore, no startup trigger
    else:
        startup=next(t for t in coop.audit.triggers(m.parse(mp22)) if t['name']=='MISSION - Variables')
        actions=[]
        for index,name in enumerate(names,1):
            actions += [coop.alignment('Co-op BOS',name,revised[8][index]),
                        coop.alignment(name,'Co-op BOS',revised[index][8])]
        trigger=coop.trigger_bytes('COOP - Restore saved '+mission.label+' guest factions',startup['flags'],actions,[])
        edits += [(manager,manager+4,struct.pack('<I',remaining_triggers+1)),(first,first,trigger)]
    output=replace(payload,edits);world=pack(before,output);after=m.parse(world)
    total=mission.controller_count+1 if relocate else 39
    new_starts=coop.team._positions(output,PLAYER);new_players,new_end=players(output,new_starts[0]-4,total)
    original_controllers=bytearray(payload[old_players[0]['start']:end])
    original_controllers[host['claimed_at']-old_players[0]['start']]=0
    if relocate:
        # rows 0..37 and 39..N-1 unchanged, row 38 is the Guest, row N is the displaced original byte for byte
        # (all same-length reference edits live in entity/trigger tables, not in the controller records)
        if (output[new_players[0]['start']:new_players[37]['end']]!=bytes(original_controllers[:old_players[38]['start']-old_players[0]['start']])
                or output[new_players[38]['start']:new_players[38]['end']]!=guest
                or output[new_players[39]['start']:new_players[mission.controller_count-1]['end']]!=bytes(original_controllers[old_players[39]['start']-old_players[0]['start']:])
                or output[new_players[mission.controller_count]['start']:new_players[mission.controller_count]['end']]!=payload[old_players[38]['start']:old_players[38]['end']]):
            raise ValueError('Original NPC/human controller state changed')
    elif output[new_players[0]['start']:new_players[mission.controller_count-1]['end']]!=original_controllers:
        raise ValueError('Original NPC/human controller state changed')
    updated=native.entity_file(after)
    for index,old in entities.slots.items():
        new=updated.slots[index];expected=payload[old.start:old.end]
        if index in owner_changes:
            offset,value=owner_changes[index];at=offset-old.start
            expected=expected[:at]+value+expected[at+4:]
        if relocate:
            for start,stop,value in relocation_edits:
                if old.start<=start and stop<=old.end:   # declared same-length reference rewrites of the moved controller
                    at=start-old.start
                    if len(value)!=stop-start:raise ValueError('Relocation reference edits must keep their length')
                    expected=expected[:at]+value+expected[at+len(value):]
        if output[new.start:new.end]!=expected:raise ValueError('Original native entity changed beyond owner')
    new_manager=output.index(MANAGER)+len(MANAGER)
    tail=bytearray(payload[first:])
    if relocate:   # the relocation also rewrites references to the moved controller inside the remaining triggers
        for start,stop,value in relocation_edits:
            if start>=first:
                if len(value)!=stop-start:raise ValueError('Relocation reference edits must keep their length')
                tail[start-first:stop-first]=value
    if output[new_manager+4+len(trigger):]!=bytes(tail):
        raise ValueError('Original remaining triggers/tail changed')
    prefix=save[:save.index(b'<world>\0')];result=prefix+world
    if native.saved_world(result).payload!=output:raise ValueError('Saved container roundtrip differs')
    return base,result,dict(checkpoint_profile=spec.name,source_native_save_sha256=spec.save_sha256,
        source_campaign_sha256=spec.campaign_sha256,source_original_base_sha256=mission.base_sha256,
        source_templates_sha256=TEMPLATE_SHA,base_sha256=m.sha256(base),saved_sha256=m.sha256(result),
        derived_base_path=mission.derived_path,original_entities_preserved=spec.live_entities,
        original_controllers_preserved=mission.controller_count,
        appended_inactive_controllers=0 if relocate else 38-mission.controller_count,appended_guest=38,
        relocated_original_controller=(moved_index,rewritten) if relocate else None,
        original_remaining_triggers_preserved=remaining_triggers,
        added_guest_faction_startup_triggers=0 if shared else 1,
        serialized_assignment={name:owner for name,_,_,owner,_ in spec.actors}if roster is None else None,
        **({}if roster is None else dict(serialized_roster=[bindings[k]for k in sorted(bindings)])),
        assignment_lineage=None if assignment is None else dict(
            schema='fot-coop-ownership-2',parent_ownership_sha256=spec.ownership_sha256,
            parent_campaign_sha256=assignment['campaign_sha256'],
            checkpoint_campaign_sha256=spec.campaign_sha256,checkpoint_world_sha256=spec.save_sha256,
            actors=[dict(internal_key=key,native_full_id=index<<16,owner=owner)
                    for _,key,index,owner,_ in spec.actors],
            historical_full_ids_used_for_restoration=False),
        cleared_host_session_claim=dict(original_payload_offset=host['claimed_at'],before=1,after=0,
            reason='Native Player+12c gates reuse; reconnect through actual participant admission'),
        vehicle_owners_following_driver=sorted(vehicle_owners),added_actors=0,added_items=0,limits='Finite native '+spec.name+' checkpoint entry diagnostic. '
        'Native saved-loader/guest tail/campaign restore and activation still require runtime proof. '
        'No fresh mission/Actor replacement, reward reset, completion, full inventory or rejoin acceptance.')
