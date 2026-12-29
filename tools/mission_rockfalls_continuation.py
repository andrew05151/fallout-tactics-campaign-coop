"""Private exact native Rock Falls continuation, preserving the saved NPC/world graphs.

Reuses the proven saved-World edit framing and native initial-three assignment.
This is a finite input descended from the integrated M1/M2 campaign, not a general
campaign loader or barter/shared-story implementation.
"""
import struct
from tools import mission_freeport_continuation as f
from tools import campaign_checkpoint as c
from tools import mission_freeport_quests as q
m,native,coop=f.m,f.native,f.coop
PLAYER,TEAM,MANAGER=f.PLAYER,f.TEAM,f.MANAGER
text,string,player,players,replace,pack=f.text,f.string,f.player,f.players,f.replace,f.pack
checkpoint,ownership_record=f.checkpoint,f.ownership_record
TEMPLATE_SHA=f.TEMPLATE_SHA
BASE_SHA='6b365585e32e16ecee459093530c5d964c17b559a342e3f343b726d619f231cf'
BASE_NAME='missions/alpha02-continuation/RockFalls-Base.mis'
MANUAL_SHA='12d9c7af671b5e49d57157ca074e4d07acc18c4b61a81179e987ecdbe08ea897'
PARENT='auto-03b23c91cd8721431fe09f2a3a7376c69bea3586764bee75a7fbed71575ed394'
CONTROLLERS=('Scenery','Human','Raider - B','Raider - C','Raider - D','Raider - E','Raider - S','Raider - F','Raider - G','Raider - H','Raider - I','Raider - J1','Raider - J2','Raider - L1','Raider - M','Raider - N','Raider - L2','Raider - O','Raider - P1','Raider - P2','Raider Leader','Raider - K','Brahmin','Slave - Scientist','Slave - Stud','Raider - Q','Raider - R')


def prepare(raw,parent):
    """Admit one genuine native manual package and its original assignment parent."""
    if c.sha(raw)!=MANUAL_SHA or parent.get('checkpoint_id')!=PARENT:
        raise ValueError('Exact native Rock Falls package and M1 parent required')
    c.campaign(parent['files']['save.cam'])
    c.assignment(parent['files']['ownership.json'],c.sha(parent['files']['save.cam']))
    if not raw.startswith(b'<saveh>\x002\0')or raw.count(q.PACKAGE)!=1:
        raise ValueError('One native full package required')
    r=m.Reader(raw,raw.index(q.PACKAGE)+len(q.PACKAGE))
    if r.uint()!=5:raise ValueError('Exact five native members required')
    files={}
    for _ in range(5):
        name=text(r);prefix='user/$$current$$/'
        if not name.startswith(prefix):raise ValueError('Native current-folder member required')
        name=name[len(prefix):]
        if name not in ('save.cam','mission01.sav','mission02.sav','mission03.sav','bunker01.sav')or name in files:
            raise ValueError('Exact unique Rock Falls native members required')
        files[name]=r.take(r.uint())
    if r.offset!=len(raw):raise ValueError('Native package trailing data')
    world=native.saved_world(files['mission03.sav']);r=m.Reader(world.payload)
    if world.version!='70'or text(r)!='campaigns/missions/core/mission03.mis':
        raise ValueError('Original native Rock Falls World70 required')
    entities=native.entity_file(world);r=m.Reader(world.payload,entities.end)
    if r.uint()!=18:raise ValueError('Original eighteen-zone Rock Falls context required')
    for _ in range(18):
        if r.take(len(b'<world_zone>\x002\0'))!=b'<world_zone>\x002\0':
            raise ValueError('Native Zone2 required')
        r.take(12);text(r);r.take(25)
    start=r.offset+4
    rows,end=players(world.payload,r.offset,27)
    if (tuple(a['name']for a in rows)!=CONTROLLERS or
            [a['kind']for a in rows]!=[0,2]+[1]*25 or
            any(struct.unpack_from('<H',a['pinfo'],13)[0]not in range(7)for a in rows)):
        raise ValueError('Original Rock Falls controllers/unused guest team differ')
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
    spec=f.Checkpoint('rockfalls-'+c.sha(files['mission03.sav'])[:16],c.sha(files['mission03.sav']),
        c.sha(files['save.cam']),entities.live,start,end,rows[1]['claimed_at'],actors,
        c.sha(parent['files']['ownership.json']),c.sha(parent['files']['save.cam']))
    # This immutable native manual contains the actual preceding M2 export.
    if c.sha(files['mission02.sav'])!='da9c987644741d84bef95f5d87aba9091633da0d5bce5fe2015b3b48d595d956':
        raise ValueError('Integrated completed Freeport tactical lineage differs')
    return spec,files


def base_bytes(raw):
    if m.sha256(raw)!=BASE_SHA:raise ValueError('Exact original Rock Falls base required')
    before=m.parse(raw);vectors,at,mode,maximum=coop.team._mph(before.payload)
    values=[[v for _,v in row]for row in vectors]
    if values!=[['BOS','Raiders','Brahmin','Scientist','Stud','Slaves'],list(range(1,7)),['Human'],[1],[1],[0]] or (at,mode,maximum)!=(137,0,2):
        raise ValueError('Original Rock Falls metadata differs')
    old_names=list(values[0])+['Team 7'];values[0].append('Co-op BOS');values[1].append(8)
    values[2].append('Guest');values[3].append(38);values[4].append(8);values[5].append(0)
    prefix=before.payload[:8]
    for index,row in enumerate(values):
        prefix+=struct.pack('<I',len(row))+b''.join(string(v)if index in (0,2)else struct.pack('<I',v)for v in row)
    payload=prefix+struct.pack('<II',2,2)+before.payload[at+8:]
    result=pack(before,payload);_,new_at,_,_=coop.team._mph(payload)
    if payload[new_at+8:]!=before.payload[at+8:]:raise ValueError('Rock Falls base body changed')
    return result,old_names


ROCKFALLS=f.SavedMission('Rock Falls','campaigns/missions/core/mission03.mis',
    BASE_NAME,BASE_SHA,27,'Human',36,base_bytes)


def build_bytes(save,original_base,mp22,*,profile,ownership=None,roster=None,
                remaining_triggers=36):
    spec=checkpoint(profile)
    if not spec.name.startswith('rockfalls-'):
        raise ValueError('Explicit native Rock Falls descriptor required')
    return f.build_saved_bytes(save,original_base,mp22,profile=spec,ownership=ownership,
        roster=roster,remaining_triggers=remaining_triggers,mission=ROCKFALLS)
