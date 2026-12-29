"""Private exact native Bunker continuation, preserving the saved NPC/world graphs.

Reuses the proven saved-World edit framing and native initial-three assignment.
This is a finite input descended from the combined M1 checkpoint, not a general
campaign loader or barter/shared-story implementation.
"""
from dataclasses import dataclass
import struct
from tools import mission_freeport_continuation as f
from tools import campaign_checkpoint as c
from tools import mission_freeport_quests as q
m,native,coop=f.m,f.native,f.coop
PLAYER,TEAM,MANAGER=f.PLAYER,f.TEAM,f.MANAGER
text,string,player,players,replace,pack=f.text,f.string,f.player,f.players,f.replace,f.pack
checkpoint,ownership_record=f.checkpoint,f.ownership_record
TEMPLATE_SHA=f.TEMPLATE_SHA
BASE_SHA='899e018f932d60ca110ee55dca92133ba5790ef77e000141074b582f036c6985'
BASE_NAME='missions/alpha02-continuation/Bunker-Base.mis'
MANUAL_SHA='fd392210a75fcedee7dae5e87cb0bcea2fa8bd5b7df7babe898a4f3f420caead'
PARENT='auto-03b23c91cd8721431fe09f2a3a7376c69bea3586764bee75a7fbed71575ed394'
CONTROLLERS=('Scenery','Human','BunkerGeneric','Quartermaster','GeneralBarnaky','MedicalOfficer','Recruits','MechSmith','Tiduk_Shauri','IncNanuk','IncPilotWilson','TimothyMedical','Tribals','BOS Guards','BOS Wander','BOS Sleeping','BOS Wounded','BOS Reinforcements')


@dataclass(frozen=True)
class Layout:
    """The identity of one original Bunker map as the shared builder needs it (controller names from the original map)."""
    stem: str
    controllers: tuple
    base_sha256: str            # the pinned original map the installed game loads
    base_name: str              # the derived two-human lobby base
    remaining_triggers: int     # default count of the pinned saved fixture
    inactive: tuple = ()        # NPC controllers the original leaves without a player type (Gamma controller 8)
    header_host_team: int = 1   # the human's team in the original multiplayer header (Delta: 0)
    zones: int = 1              # saved world zones (Delta: outdoors and six buildings)
    closing: tuple = ('X_ENV_BOS', 59)   # last ambient name of a saved World and its distance from the end

    @property
    def kinds(self):
        return [0, 2] + [0 if index in self.inactive else 1 for index in range(2, len(self.controllers))]

    @property
    def cache(self):
        return self.stem + '.sav'

    @property
    def source_path(self):
        return f'campaigns/missions/core/{self.stem}.mis'


ALPHA=Layout('bunker01',CONTROLLERS,BASE_SHA,BASE_NAME,25)
# Which layouts a runtime context admits is the progression table's decision (``campaign_alpha4_progression.ADMITTED_BUNKERS``);
# Gamma is still a builder layout only.
BETA=Layout('bunker02',('Scenery','Human','BunkerGeneric','Quartermaster','GeneralBarnaky','MedicalOfficer','Recruits','MechPeck','JeffreyMedical','IncMerchant','IncGhouls','IncCypher','IncDyson','IncSolo','BOS Guards','BOS Wander','BOS Sleeping','BOS Wounded','BOS Reinforcements'),
    '502fe77c1676be3e4975115019eb397d0b7e6ad2babbd153371d887c415e0d83','missions/alpha02-continuation/Bunker02-Base.mis',34)
GAMMA=Layout('bunker03',('Scenery','Human','BunkerGeneric','QuarterMaster','GeneralDekker','MedicalOfficer','Recruits','MechMurdock','Player 8','IncMerchant','IncHazmat','IncTiduk_Shauri','IncHillary','IncElliot','IncMatriarch','IncLancelot','BOS Guards','BOS Wander','BOS Sleeping','BOS Wounded','BOS Reinforcements'),
    '1b345cbbad924df2f134d5af3e8d1454306fdcafe4761e9f13ddf25571f5da19','missions/alpha02-continuation/Bunker03-Base.mis',37,(8,))
# Delta is prepared, not admitted (M10-M15 preparation).
DELTA=Layout('bunker04',('Scenery','Human','BunkerGeneric','Quartermaster','GeneralBarnaky','MedicalOfficer','Recruits','MechMidas','BOS Guards','BOS Wander','MedBlythe','IncMerchant','IncCasey','IncPercy','IncAndrew','BOS Sleeping','BOS Wounded','BOS Reinforcements'),
    '85e7310f2a492d771e85ae52129b89203bb789508ac2a3e0dab9a0739da623b8','missions/alpha02-continuation/Bunker04-Base.mis',29,header_host_team=0,
    zones=7,closing=('X_ENV_DES_SP1',63))
# Epsilon (M16-M20 preparation).  ``remaining_triggers`` is the original's 21 minus the entry trigger that fires at the first update (as for
# Delta, 30 -> 29; the Load counts the saved World itself); the saved World's closing environment record was observed at 63 in native Epsilon saves.
EPSILON=Layout('bunker05',('Scenery','Human','BunkerGeneric','Quartermaster','GeneralDekker','MedicalOfficer','Recruits','MechAllen','BOS Guard','BOS Wander','IncCaldriss','IncTiduk','BOS Sleeping','BOS Wounded','BOS Cliff01','BOS Cliff02','BOS Reinforcements'),
    '996510fd5d071520c9b03326b1f73cafa4e3a2c9462e7619abfacb145357e299','missions/alpha02-continuation/Bunker05-Base.mis',20,header_host_team=0,
    zones=1,closing=('X_ENV_DES_SP1',63))
LAYOUTS={layout.stem:layout for layout in (ALPHA,BETA,GAMMA,DELTA,EPSILON)}


def prepare(raw,parent):
    """Admit one genuine native manual package and its original assignment parent."""
    if c.sha(raw)!=MANUAL_SHA or parent.get('checkpoint_id')!=PARENT:
        raise ValueError('Exact native Bunker package and M1 parent required')
    c.campaign(parent['files']['save.cam'])
    c.assignment(parent['files']['ownership.json'],c.sha(parent['files']['save.cam']))
    if not raw.startswith(b'<saveh>\x002\0')or raw.count(q.PACKAGE)!=1:
        raise ValueError('One native full package required')
    r=m.Reader(raw,raw.index(q.PACKAGE)+len(q.PACKAGE))
    if r.uint()!=3:raise ValueError('Exact three native members required')
    files={}
    for _ in range(3):
        name=text(r);prefix='user/$$current$$/'
        if not name.startswith(prefix):raise ValueError('Native current-folder member required')
        name=name[len(prefix):]
        if name not in ('save.cam','mission01.sav','bunker01.sav')or name in files:
            raise ValueError('Exact unique Bunker native members required')
        files[name]=r.take(r.uint())
    if r.offset!=len(raw):raise ValueError('Native package trailing data')
    world=native.saved_world(files['bunker01.sav']);r=m.Reader(world.payload)
    if world.version!='70'or text(r)!='campaigns/missions/core/bunker01.mis':
        raise ValueError('Original native Bunker World70 required')
    entities=native.entity_file(world);r=m.Reader(world.payload,entities.end)
    if r.uint()!=1 or r.take(len(b'<world_zone>\x002\0'))!=b'<world_zone>\x002\0':
        raise ValueError('Original one-zone Bunker context required')
    r.take(12);text(r);r.take(25);start=r.offset+4
    rows,end=players(world.payload,r.offset,18)
    if (tuple(a['name']for a in rows)!=CONTROLLERS or
            [a['kind']for a in rows]!=[0,2]+[1]*16 or
            any(struct.unpack_from('<H',a['pinfo'],13)[0]not in (0,1,2)for a in rows)):
        raise ValueError('Original Bunker controllers/unused guest team differ')
    actors=[];names={'CORE_prefab1':'Mick','CORE_rec_hm09':'Stitch','CORE_rec_hf03':'Farsight'}
    for node in entities.slots.values():
        if not node.table or entities.classes[node.kind]!='Actor':continue
        fields=node.table.fields;key=fields['Display Name'].string()
        if key not in names:continue
        if node.generation!=0 or fields['Player Index'].integer()!=1:
            raise ValueError('Native existing original host Actor required')
        actors.append((names[key],key,node.index,c.KEYS[key],fields['Player Index'].offset))
    if len(actors)!=3 or {a[1]for a in actors}!=set(names):
        raise ValueError('Exactly original three required')
    actors=tuple(sorted(actors,key=lambda a:('Mick','Stitch','Farsight').index(a[0])))
    spec=f.Checkpoint('bunker-'+c.sha(files['bunker01.sav'])[:16],c.sha(files['bunker01.sav']),
        c.sha(files['save.cam']),entities.live,start,end,rows[1]['claimed_at'],actors,
        c.sha(parent['files']['ownership.json']),c.sha(parent['files']['save.cam']))
    return spec,files


def base_bytes(raw,layout=ALPHA):
    if m.sha256(raw)!=layout.base_sha256:raise ValueError('Exact original Bunker base required')
    before=m.parse(raw);vectors,at,mode,maximum=coop.team._mph(before.payload)
    values=[[v for _,v in row]for row in vectors]
    if values!=[[f'Team {i}'for i in range(1,9)],list(range(1,9)),['Human'],[1],[layout.header_host_team],[0]] or (at,mode,maximum)!=(165,0,2):
        raise ValueError('Original Bunker metadata differs')
    old_names=list(values[0][:7]);values[0][7]='Co-op BOS'
    values[4][0]=1                      # the lobby seats the Host where the campaign does
    values[2].append('Guest');values[3].append(38);values[4].append(8);values[5].append(0)
    prefix=before.payload[:8]
    for index,row in enumerate(values):
        prefix+=struct.pack('<I',len(row))+b''.join(string(v)if index in (0,2)else struct.pack('<I',v)for v in row)
    payload=prefix+struct.pack('<II',2,2)+before.payload[at+8:]
    result=pack(before,payload);_,new_at,_,_=coop.team._mph(payload)
    if payload[new_at+8:]!=before.payload[at+8:]:raise ValueError('Bunker base body changed')
    # The map geometry of a saved Bunker World comes from this file: the corrected tile placements go here (Epsilon; every other Bunker unchanged).
    from tools import mission_m1015_fixes
    return mission_m1015_fixes.corrected_base(result,layout.stem),old_names


def build_bytes(save,original_base,mp22,*,profile,ownership,generations=None,remaining_triggers=None,roster=False,layout=ALPHA):
    if layout not in LAYOUTS.values():raise ValueError('Known original Bunker layout required')
    count=len(layout.controllers)
    spec=checkpoint(profile)
    if roster:
        import json
        if not 1<=len(spec.actors)<=6 or c.sha(ownership)!=spec.ownership_sha256:
            raise ValueError('Bounded current-roster ownership binding required')
        assignment=json.loads(ownership)
        if (assignment.get('schema')!='fot-coop-ownership-1' or
                assignment.get('campaign_sha256')!=spec.campaign_sha256):
            raise ValueError('Current-roster CAM binding differs')
    else:assignment=ownership_record(spec,ownership)
    if not spec.name.startswith('bunker-'):
        raise ValueError('Explicit native Bunker descriptor required')
    # Historical callers retain their exact generation-zero contract. The
    # selected-save adapter supplies independently bound current generations;
    # later genuine Bunker saves reuse slots with generations2/4, not zero.
    if generations is None:
        generations=(0,)*len(spec.actors)
    if (type(generations) is not tuple or len(generations)!=len(spec.actors)
            or any(type(g) is not int or not 0<=g<=0xffff for g in generations)):
        raise ValueError('Exact native actor-generation tuple required')
    if remaining_triggers is None:remaining_triggers=layout.remaining_triggers
    if type(remaining_triggers)is not int or not 1<=remaining_triggers<=128:
        raise ValueError('Bounded native remaining-trigger count required')
    if m.sha256(save)!=spec.save_sha256 or m.sha256(mp22)!=TEMPLATE_SHA:
        raise ValueError('Exact authentic native checkpoint and MP22 templates required')
    base,names=base_bytes(original_base,layout);before=native.saved_world(save);payload=before.payload
    if not before.header.startswith(b'<world>\x0070\0'):
        raise ValueError('Authentic saved World v70 required')
    r=m.Reader(payload);old_base=text(r);base_end=r.offset
    if old_base!=layout.source_path or payload[base_end:base_end+7]!=b'<sgd>\x005':
        raise ValueError('Authentic Bunker base/SGD prefix differs')
    starts=coop.team._positions(payload,PLAYER)
    if len(starts)!=count or starts[0]!=spec.player_start:raise ValueError('Original Player location differs')
    count_at=starts[0]-4;old_players,end=players(payload,count_at,count)
    if tuple(p['name']for p in old_players)!=layout.controllers:raise ValueError('Original Bunker controllers differ')
    if end!=spec.player_end:raise ValueError('Original Player span differs')
    host=old_players[1]
    if (host['name'],host['kind'],host['claimed_at'],host['claimed'])!=('Human',2,spec.host_claim_offset,1):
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
    if roster:
        # The unused template has ID 0. Installed and selectable co-op Worlds
        # both need the serialized Guest controller to identify slot 38.
        guest_pinfo = len(guest) - len(b['trailer']) - len(b['pinfo'])
        role_id = guest_pinfo + 3
        guest = guest[:role_id] + bytes([38]) + guest[role_id+1:]
    entities=native.entity_file(before)
    if entities.live!=spec.live_entities:raise ValueError('Authentic native entity census differs')
    controlled={s.index for s in entities.slots.values() if s.table
                and entities.classes[s.kind]=='Actor'
                and c.owner_of(s.table.fields) in (1,38)}
    if controlled!={row[2] for row in spec.actors}:
        raise ValueError('Canonical shared squad contains unexpected human-controlled actors')
    owner_changes={}
    for (name,key,index,wanted,offset),generation in zip(spec.actors,generations):
        node=entities.slots[index];table=node.table
        if roster:
            rows=assignment.get('source_actor_keys_and_assignments',[])
            matches=[row for row in rows if row.get('source_native_full_id')==index<<16|generation]
            if (len(rows)!=len(spec.actors)or len(matches)!=1 or
                    node.generation!=generation or entities.classes[node.kind]!='Actor' or
                    table.fields['Player Index'].integer()!=1 or
                    table.fields['Player Index'].offset!=offset or
                    matches[0].get('pre_terminal_owner')!=wanted or
                    matches[0].get('native_template')!=table.fields['EntPath'].string()):
                raise ValueError('Current full-ID/template/owner binding differs')
            if wanted!=1:owner_changes[index]=(offset,struct.pack('<I',wanted))
            continue
        matches=[s for s in entities.slots.values() if s.table and entities.classes[s.kind]=='Actor'
                 and s.table.fields['Display Name'].string()==key]
        if (len(matches)!=1 or matches[0].index!=index or node.generation!=generation
                or entities.classes[node.kind]!='Actor' or table.fields['Display Name'].string()!=key
                or table.fields['Player Index'].integer()!=1 or table.fields['Player Index'].offset!=offset):
            raise ValueError('Original carried squad identity differs: '+name)
        if wanted!=1:owner_changes[index]=(offset,struct.pack('<I',wanted))
    edits=[(0,base_end,string(layout.base_name,wide=True)),
           (count_at,count_at+4,struct.pack('<I',39)),(end,end,padding*(38-count)+guest),
           (host['claimed_at'],host['claimed_at']+1,b'\0')]
    edits.extend((offset,offset+4,value) for offset,value in owner_changes.values())
    # Team names use native wide strings. Preserve every old enabled team and
    # activate only the previously unused Team8 for the existing guest.
    tr=m.Reader(payload,end);team_rows=[]
    for index in range(9):
        start=tr.offset
        if tr.take(len(TEAM))!=TEAM:raise ValueError('Nine native Team v2 records required')
        name=text(tr);flags=tr.take(5);team_rows.append((name,start,tr.offset,flags))
    if [x[0] for x in team_rows[1:8]]!=names or team_rows[8][0]!='Team 8':
        raise ValueError('Original enabled Bunker team identities differ')
    edits.append((team_rows[8][1],team_rows[8][2],TEAM+string('Co-op BOS',wide=True)+b'\1'+bytes(4)))
    speech=b'<speechList>\x001\0'
    if payload.count(speech)!=1:raise ValueError('Native speech section differs')
    matrix_at=payload.index(speech)-81
    matrix=[list(struct.unpack_from('<9b',payload,matrix_at+i*9)) for i in range(9)]
    revised=[list(row) for row in matrix]
    for i in range(8):
        revised[8][i]=10 if i==1 else matrix[1][i]
        revised[i][8]=10 if i==1 else matrix[i][1]
    edits.append((matrix_at,matrix_at+81,b''.join(struct.pack('<9b',*row) for row in revised)))
    if payload.count(MANAGER)!=1:raise ValueError('Native TriggerManager identity differs')
    manager=payload.index(MANAGER)+len(MANAGER)
    if struct.unpack_from('<I',payload,manager)[0]!=remaining_triggers:
        raise ValueError('Remaining original trigger count differs')
    first=manager+4
    if payload[first:first+len(coop.audit.TRIGGER)]!=coop.audit.TRIGGER:
        raise ValueError('Original first trigger boundary differs')
    startup=next(t for t in coop.audit.triggers(m.parse(mp22)) if t['name']=='MISSION - Variables')
    actions=[]
    for index,name in enumerate(names,1):
        actions += [coop.alignment('Co-op BOS',name,revised[8][index]),
                    coop.alignment(name,'Co-op BOS',revised[index][8])]
    trigger=coop.trigger_bytes('COOP - Restore saved Bunker guest factions',startup['flags'],actions,[])
    edits += [(manager,manager+4,struct.pack('<I',remaining_triggers+1)),(first,first,trigger)]
    output=replace(payload,edits);world=pack(before,output);after=m.parse(world)
    new_starts=coop.team._positions(output,PLAYER);new_players,new_end=players(output,new_starts[0]-4,39)
    original_controllers=bytearray(payload[old_players[0]['start']:end])
    original_controllers[host['claimed_at']-old_players[0]['start']]=0
    if output[new_players[0]['start']:new_players[count-1]['end']]!=original_controllers:
        raise ValueError('Original NPC/human controller state changed')
    updated=native.entity_file(after)
    for index,old in entities.slots.items():
        new=updated.slots[index];expected=payload[old.start:old.end]
        if index in owner_changes:
            offset,value=owner_changes[index];at=offset-old.start
            expected=expected[:at]+value+expected[at+4:]
        if output[new.start:new.end]!=expected:raise ValueError('Original native entity changed beyond owner')
    new_manager=output.index(MANAGER)+len(MANAGER)
    if output[new_manager+4+len(trigger):]!=payload[first:]:
        raise ValueError('Original remaining triggers/tail changed')
    prefix=save[:save.index(b'<world>\0')];result=prefix+world
    if native.saved_world(result).payload!=output:raise ValueError('Saved container roundtrip differs')
    return base,result,dict(checkpoint_profile=spec.name,source_native_save_sha256=spec.save_sha256,
        source_campaign_sha256=spec.campaign_sha256,source_original_base_sha256=layout.base_sha256,
        source_templates_sha256=TEMPLATE_SHA,base_sha256=m.sha256(base),saved_sha256=m.sha256(result),
        derived_base_path=layout.base_name,original_entities_preserved=spec.live_entities,original_controllers_preserved=count,
        appended_inactive_controllers=38-count,appended_guest=38,original_remaining_triggers_preserved=remaining_triggers,
        added_guest_faction_startup_triggers=1,serialized_assignment={key if roster else name:owner for name,key,_,owner,_ in spec.actors},
        assignment_lineage=None if assignment is None else dict(
            schema='fot-coop-ownership-2',parent_ownership_sha256=spec.ownership_sha256,
            parent_campaign_sha256=assignment['campaign_sha256'],
            checkpoint_campaign_sha256=spec.campaign_sha256,checkpoint_world_sha256=spec.save_sha256,
            actors=[dict(internal_key=key,native_full_id=index<<16|generation,owner=owner)
                    for (_,key,index,owner,_),generation in zip(spec.actors,generations)],
            historical_full_ids_used_for_restoration=False),
        cleared_host_session_claim=dict(original_payload_offset=host['claimed_at'],before=1,after=0,
            reason='Native Player+12c gates reuse; reconnect through actual participant admission'),
        added_actors=0,added_items=0,limits='Finite native '+spec.name+' checkpoint entry diagnostic. '
        'Native saved-loader/guest tail/campaign restore and activation still require runtime proof. '
        'No fresh mission/Actor replacement, reward reset, completion, full inventory or rejoin acceptance.')
