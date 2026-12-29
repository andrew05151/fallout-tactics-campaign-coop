"""Private host-owned Freeport inputs descended from an automatic M1 checkpoint.

Resolve current native identities from intact files; never reconstruct actors or
reuse the parent's map IDs. The parent binding is provenance metadata: actual
original-UI journey evidence is still required to establish campaign continuity.
"""
import json
from pathlib import Path
import os
import re
import struct
import tempfile
import time

from tools import campaign_checkpoint as c
from tools import mission_freeport_continuation as m

FILES=('save.cam','mission02.sav','ownership.json')
NATIVE_SHA='c9b0a268dc2c3bde4dd96f0985b968002b174af64bc1c07c71638c5be10eed69'
ZONE=b'<world_zone>\x002\0'
CONTROLLERS=('Scenery','BOS','pMainStreet_Patrol','pFront_Patrol','pRiverBank_Patrol',
 'pPatrolG_1','pCompound_Tent_Sleepers','pStill_Fillin','pGuardL','pStill_Sleepers',
 'pPatrolH','pBunker_Defenders','pPrisoner_Guard','pZoneJ','pBridge_Sentries',
 'pHutGuard','pInformer','pRaider_Leader','pElder','pPrisoner','Informer_Zone_Patrol',
 'Alarm Patrol','Resting Squeeler')
NAMES={'CORE_prefab1':'Mick','CORE_rec_hm09':'Stitch','CORE_rec_hf03':'Farsight'}


def derive(save,cam,parent):
    """Recompute finite offsets/IDs from the exact hashed native input pair."""
    old=c.campaign(parent['files']['save.cam'])
    c.assignment(parent['files']['ownership.json'],c.sha(parent['files']['save.cam']))
    campaign=c.campaign(cam,mission=c.FREEPORT_MAP)
    world=m.native.saved_world(save)
    if world.version!='70':raise ValueError('Native Freeport World70 required')
    reader=m.m.Reader(world.payload)
    if (m.text(reader)!='campaigns/missions/core/mission02.mis'
            or reader.take(8)!=b'<sgd>\x005\0'):
        raise ValueError('Native Freeport saved-overlay context differs')
    entities=m.native.entity_file(world)
    reader=m.m.Reader(world.payload,entities.end)
    if reader.uint()!=30:raise ValueError('Original Freeport zone count differs')
    for _ in range(30):
        if reader.take(len(ZONE))!=ZONE:raise ValueError('Native zone2 required')
        reader.take(12);m.text(reader);reader.take(25)
    start=reader.offset+4
    rows,end=m.players(world.payload,reader.offset,23)
    if (tuple(row['name'] for row in rows)!=CONTROLLERS
            or [row['kind'] for row in rows]!=[1,2]+[1]*21
            or [row['claimed'] for row in rows]!=[0,1]+[0]*21):
        raise ValueError('Original Freeport controller identities/session claims differ')
    reader=m.m.Reader(world.payload,end);teams=[]
    for _ in range(9):
        if reader.take(len(m.TEAM))!=m.TEAM:raise ValueError('Native Team2 required')
        teams.append(m.text(reader));reader.take(5)
    if teams!=['No Team','BOS','Raider_Team','Informer_Team','Elder_Team',
               'Prisoner_Team','Traitor_Team','Escapees_Team','Team 8']:
        raise ValueError('Original Freeport teams differ')
    if world.payload.count(m.MANAGER)!=1:raise ValueError('Native trigger manager differs')
    manager=world.payload.index(m.MANAGER)+len(m.MANAGER)
    if (manager<reader.offset or struct.unpack_from('<I',world.payload,manager)[0]!=35
            or world.payload[manager+4:manager+4+len(m.coop.audit.TRIGGER)]!=m.coop.audit.TRIGGER):
        raise ValueError('Original Freeport entry trigger context differs')
    actors=[];state={};controlled=set()
    for node in entities.slots.values():
        if not node.table or entities.classes[node.kind]!='Actor':continue
        fields=node.table.fields;owner=fields['Player Index'].integer()
        if owner in (1,38):controlled.add(node.index)
        key=fields['Display Name'].string()
        if key not in NAMES:continue
        if key in state or owner!=1 or node.generation!=0:
            raise ValueError('Unique original host Actor/gen0 required')
        current=c.nested(fields['Current Attributes'])
        hp=current.fields['hitPoints'].integer()
        if hp<=0 or c.sha(fields['EntPath'].raw)!=old['party'][key]['template_sha256']:
            raise ValueError('Living original Actor/template differs')
        actors.append((NAMES[key],key,node.index,c.KEYS[key],fields['Player Index'].offset))
        state[key]=dict(slot=node.index,native_full_id=node.index<<16,hp=hp,
            template_sha256=c.sha(fields['EntPath'].raw),
            attributes={name:c.sha(fields[name].raw)
                for name in ('Attributes','Current Attributes','Modifiers')})
    if set(state)!=set(NAMES) or controlled!={a[2] for a in actors}:
        raise ValueError('Exactly the original shared three host Actors required')
    actors=tuple(sorted(actors,key=lambda a:('Mick','Stitch','Farsight').index(a[0])))
    spec=m.Checkpoint('host-'+c.sha(save)[:16],c.sha(save),c.sha(cam),entities.live,
        start,end,rows[1]['claimed_at'],actors,c.sha(parent['files']['ownership.json']),
        c.sha(parent['files']['save.cam']))
    return spec,dict(actors=state,player_start=start,player_end=end,
        host_claim_offset=spec.host_claim_offset,live_entities=entities.live,
        slot_limit=entities.limit,world_payload_sha256=c.sha(world.payload),campaign=campaign)


def identities(files):
    return {name:dict(bytes=len(raw),sha256=c.sha(raw)) for name,raw in files.items()}


def load(root,parent_root,checkpoint_id=None):
    root=c.directory(root)
    if checkpoint_id is None:
        raw,_=c.read(root/'latest-freeport-input.json',65536)
        checkpoint_id=json.loads(raw)['checkpoint_id']
    if not isinstance(checkpoint_id,str) or not re.fullmatch(r'freeport-[0-9a-f]{64}',checkpoint_id):
        raise ValueError('Bounded Freeport input identity required')
    folder=c.directory(root/checkpoint_id);raw,_=c.read(folder/'checkpoint.json',65536)
    manifest=json.loads(raw)
    if (manifest.get('schema')!='fot-coop-freeport-input-1'
            or manifest.get('mission')!=c.FREEPORT_MAP
            or 'freeport-'+c.sha(c.encoded(manifest))!=checkpoint_id
            or set(manifest['files'])!=set(FILES)):
        raise ValueError('Freeport input manifest/context differs')
    parent=c.load(parent_root,manifest['parent_checkpoint_id'])
    if manifest['parent_manifest_sha256']!=c.sha(c.encoded(parent['manifest'])):
        raise ValueError('Automatic parent manifest binding differs')
    files={name:c.read(folder/name)[0] for name in FILES}
    if identities(files)!=manifest['files']:raise ValueError('Native Freeport file identity differs')
    if files['ownership.json']!=parent['files']['ownership.json']:
        raise ValueError('Original automatic assignment differs')
    spec,descriptor=derive(files['mission02.sav'],files['save.cam'],parent)
    if descriptor!=manifest['derived']:raise ValueError('Derived Freeport descriptor differs')
    return dict(checkpoint_id=checkpoint_id,manifest=manifest,files=files,spec=spec,parent=parent)


def capture(root,parent_root,source,initial,witness,parent_id=None):
    """Capture after an owned host's original native Freeport Save Game UI.

    This is a prepared continuation input, not an automatic mission-success
    checkpoint. It never advances or modifies latest-automatic/manual saves.
    """
    parent=c.load(parent_root,parent_id);source=c.directory(source)
    state=witness['observation']['campaign'];rows=state.get('unarmed',[])
    if (witness.get('role')!='host' or witness.get('executable_sha256')!=NATIVE_SHA
            or witness['observation'].get('role')!='host'
            or state.get('mode')!=1 or state.get('multiplayer')!=0
            or state.get('current_mission')!=c.FREEPORT_MAP
            or len(rows)!=3 or {a['internal_key']:a['owner'] for a in rows}!=dict.fromkeys(NAMES,1)):
        raise ValueError('Owned original host Freeport native-save observation required')
    def sample():
        files={};stamps={}
        for name in FILES[:2]:files[name],stamps[name]=c.read(source/name)
        if any(stamps[name]==initial.get(name) for name in FILES[:2]):
            raise ValueError('Native Freeport output pair has not replaced the earlier files')
        return files,stamps
    files,stamps=sample();time.sleep(.5);again,after=sample()
    if stamps!=after or files!=again:raise ValueError('Native Freeport pair is still changing')
    files['ownership.json']=parent['files']['ownership.json']
    spec,descriptor=derive(files['mission02.sav'],files['save.cam'],parent)
    if {a['internal_key']:a['full_id'] for a in rows}!={k:v['native_full_id'] for k,v in descriptor['actors'].items()}:
        raise ValueError('Observed current Actor IDs differ from native Freeport input')
    if {a['internal_key']:a['hp'] for a in rows}!={k:v['hp'] for k,v in descriptor['actors'].items()}:
        raise ValueError('Observed HP differs from native Freeport input')
    manifest=dict(schema='fot-coop-freeport-input-1',mission=c.FREEPORT_MAP,
        parent_checkpoint_id=parent['checkpoint_id'],parent_manifest_sha256=c.sha(c.encoded(parent['manifest'])),
        files=identities(files),derived=descriptor,
        limits='Private initial-original3 native Freeport continuation input. Original-UI journey '
            'evidence required separately; parent hashes alone do not prove descent. Opaque CAM tail '
            'is not independently decoded. Not mission-success autosave/full fidelity/general rejoin.')
    root=c.directory(root,create=True);checkpoint_id='freeport-'+c.sha(c.encoded(manifest));target=root/checkpoint_id
    with tempfile.TemporaryDirectory(prefix='.pending-',dir=root) as temporary:
        pending=Path(temporary)
        for name,raw in files.items():c.write(pending/name,raw)
        c.write(pending/'checkpoint.json',c.encoded(manifest))
        c.write(pending/'receipt.json',c.encoded(dict(witness=witness,source_signatures=stamps)))
        c.sync_directory(pending)
        if target.exists():load(root,parent_root,checkpoint_id)
        else:os.rename(pending,target)
        c.sync_directory(root)
    load(root,parent_root,checkpoint_id)
    with tempfile.TemporaryDirectory(prefix='.pointer-',dir=root) as temporary:
        pointer=Path(temporary)/'latest.json';c.write(pointer,c.encoded(dict(checkpoint_id=checkpoint_id)))
        os.replace(pointer,root/'latest-freeport-input.json');c.sync_directory(root)
    return dict(checkpoint_id=checkpoint_id,parent_checkpoint_id=parent['checkpoint_id'],
                native_files=manifest['files'],derived=descriptor)


def main():
    import argparse
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('run',help='Owned native-host run after original Freeport Save Game UI')
    parser.add_argument('--parent',required=True,help='Explicit immutable automatic M1 checkpoint ID')
    args=parser.parse_args()
    if not re.fullmatch(r'[a-z0-9-]{1,48}',args.run):raise ValueError('Bounded owned run name required')
    work=Path(__file__).resolve().parents[1]/'poc/alpha02-persistence-20261109/work'
    run=c.directory(work/args.run);peers=json.loads(c.read(run/'ready.json',65536)[0])
    if (len(peers)!=1 or peers[0].get('role')!='host'
            or peers[0].get('profile')!='native-host'
            or peers[0].get('executable_sha256')!=NATIVE_SHA
            or Path(peers[0]['app'])!=work/'resume-app'):
        raise ValueError('Owned original native host run required')
    observation=json.loads(c.read(run/'host-latest.json',1024*1024)[0])
    initial=json.loads(c.read(run/'freeport-pre-save-signatures.json',65536)[0])
    witness=dict(role='host',source_run=args.run,executable_sha256=NATIVE_SHA,
        identity=peers[0]['identity'],observation=observation)
    result=capture(work/'host-freeport-checkpoints',work/'host-checkpoints',
        work/'resume-app/core/user/$$current$$',initial,witness,args.parent)
    # Separate run receipt, never an authoritative native/manual save destination.
    with (run/'freeport-checkpoint-result.json').open('x') as stream:
        stream.write(json.dumps(result,indent=2)+'\n')
    print(json.dumps(result,indent=2))


if __name__=='__main__':main()
