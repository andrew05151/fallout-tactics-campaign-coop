"""Bind original Freeport import to an observed host Bunker departure.

Reuse the checkpoint directory/read/write rules and existing ownership schema.
Only the owned host observer publishes records. Native exports remain untouched;
no latest-success pointer advances. Cached Bunker bytes bind the actual departure,
while unique templates bridge the imported generations without comparing stats.
"""
from pathlib import Path
import json
import os
import re
import struct
import tempfile

from tools import campaign_checkpoint as c
from tools import campaign_bunker_load as bunker
from tools import campaign_freeport_roster as freeport
from tools.campaign_intermission_ownership import bind_rows,choose_bindings
from tools import campaign_warrior as warrior

# Every Bunker exit, encounter return and mission ending adds a record, and a Co-op Load of a mission save reads them all:
# 128 was reached by ordinary testing and refused every later Load ("Campaign preparation failed", native 2026-11-30).
MAX_RECORDS=8192
SCHEMA='fot-coop-departure-1'
NAME=r'depart-[0-9a-f]{64}\.json'
ARRIVAL_SCHEMA='fot-coop-arrival-1'
ACK_PATH='core/user/alpha02-load/depart-ready.bin'
ACK_MAGIC=b'FTDEP01\0'
ACK_SIZE=96


def digest(value):
    return isinstance(value,str)and re.fullmatch(r'[0-9a-f]{64}',value)is not None


# Alpha 4: the departure of a campaign with Missions 1-3 complete.  No further story mission is admitted yet, so the value
# matches neither story path (the world-map click refuses it as "unavailable"); landscape encounters and the return to Bunker
# Alpha stay possible.  Numerically it keeps the accepted arithmetic "completed missions = destination - 1".
POST_STORY=4


def destination(completion):
    if completion=={'M1':'TRUE','M2':'FALSE','M3':'FALSE'}:return 2
    if completion=={'M1':'TRUE','M2':'TRUE','M3':'FALSE'}:return 3
    if completion=={'M1':'TRUE','M2':'TRUE','M3':'TRUE'}:return POST_STORY
    raise ValueError('Completed original predecessors required')


def history_members(context):
    """Completed mission caches a departure of this destination pins besides Mission 1."""
    return tuple(f'mission{i:02d}.sav'for i in range(2,context))


def bunker_pins(record):
    """{cache name: sha256} of every Bunker World a departure retains.  ``bunker_world_sha256`` is Bunker Alpha's, as
    before; ``bunker_history`` (absent in an Alpha-only campaign) pins the later Bunkers the campaign has entered."""
    if record.get('first_journey'):return {}   # V1.2: validate() admits this only for a campaign without any Bunker yet
    return {bunker.ALPHA_CACHE:record['bunker_world_sha256'],**record.get('bunker_history',{})}


def pin_bunkers(record,files):
    """Write the Bunker pins of ``files`` into a record.  An Alpha-only record is byte-identical to earlier builds'."""
    if bunker.before_first_bunker(files):
        record['first_journey']=True
        return record
    record['bunker_world_sha256']=c.sha(files[bunker.ALPHA_CACHE])
    later={name:c.sha(files[name])for name in bunker.retained_bunkers(files)if name!=bunker.ALPHA_CACHE}
    if later:record['bunker_history']=later
    return record


def story_caches(members):
    """The later-story mission caches among campaign member names (a Bunker campaign holds one only once completed)."""
    from tools import campaign_story_roster as stories
    return tuple(story.cache for story in stories.admitted()if story.cache in members)


def story_pins(record):
    """{cache name: sha256} of the completed later stories a departure record retains (absent before Mission 4)."""
    return dict(record.get('story_history',{}))


def pin_stories(record,files):
    """Write the later-story pins of ``files``.  A record without one is byte-identical to earlier builds'."""
    held={name:c.sha(files[name])for name in story_caches(files)}
    if held:record['story_history']=held
    return record


def validate(record):
    if not isinstance(record,dict)or record.get('schema')!=SCHEMA:
        raise ValueError('Native departure record required')
    pins=('mission01_sha256','bunker_world_sha256')
    if 'first_journey'in record:
        if (record['first_journey']is not True or 'bunker_world_sha256'in record or 'bunker_history'in record
                or record.get('destination_context',2)!=2):
            raise ValueError('A departure before the first Bunker holds none and leads to the second mission')
        pins=pins[:1]
    if not all(digest(record.get(k))for k in pins):
        raise ValueError('Exact exported Bunker and completed M1 identities required')
    context=record.get('destination_context',2)
    if (type(context)is not int or context not in(2,3,POST_STORY)
            or any(not digest(record.get(name[:-4]+'_sha256'))for name in history_members(context))):
        raise ValueError('Bounded next mission and completed mission history required')
    later=record.get('bunker_history')
    if 'bunker_history'in record and (not isinstance(later,dict)or not later or context!=POST_STORY
            or not set(later)<=set(bunker.BUNKER_CACHES[1:])or not all(map(digest,later.values()))):
        raise ValueError('Bounded later Bunker history required')
    held=record.get('story_history')
    if 'story_history'in record and (not isinstance(held,dict)or not held or context!=POST_STORY
            or set(held)!=set(story_caches(held))or not all(map(digest,held.values()))):
        raise ValueError('Bounded completed story history required')
    authored=record.get('authored_history',{})
    if not isinstance(authored,dict) or len(authored)>len(c.SPECIAL_LOCATION_NAMES):
        raise ValueError('Bounded native authored history required')
    codes={c.special_cache_code(name) for name in authored}
    if None in codes or len(codes)!=len(authored) or not all(map(digest,authored.values())):
        raise ValueError('Distinct original authored cache identities required')
    producer=record.get('producer')
    if (not isinstance(producer,dict)or producer.get('image_sha256')not in(
            c.TERMINAL_OUTCOME_IMAGE_SHA,c.ENTRY_CAPTURE_V3_IMAGE_SHA,
            c.ENTRY_RECONNECT_V3_IMAGE_SHA,c.ENTRY_CAPTURE_V4_IMAGE_SHA,c.ENTRY_CAPTURE_IMAGE_SHA,c.ENTRY_LOAD_IMAGE_SHA,c.ENTRY_HOST_IMAGE_SHA,c.ENTRY_RECONNECT_IMAGE_SHA,c.MISSION_ENDING_IMAGE_SHA,c.MISSION_RESUME_IMAGE_SHA,c.BUNKER_ENTRY_IMAGE_SHA,c.ROCKFALLS_ENTRY_V1_IMAGE_SHA,c.ROCKFALLS_ENTRY_IMAGE_SHA,c.ROCKFALLS_ENDING_IMAGE_SHA,c.ROCKFALLS_RETURN_IMAGE_SHA,c.NORMAL_ALPHA_V1_IMAGE_SHA,c.NORMAL_ALPHA_V2_IMAGE_SHA,c.NORMAL_ALPHA_V3_IMAGE_SHA,c.NORMAL_ALPHA_V4_IMAGE_SHA,c.NORMAL_ALPHA_V6_IMAGE_SHA,c.NORMAL_ALPHA_IMAGE_SHA,c.NORMAL_ALPHA_WINDOWS_IMAGE_SHA,c.NORMAL_ALPHA_TERMINAL_IMAGE_SHA,c.NORMAL_ALPHA_AI_DEADLINE_IMAGE_SHA,c.NORMAL_ALPHA_M1_AUTO_IMAGE_SHA,c.NORMAL_ALPHA_SESSION_IMAGE_SHA,c.NORMAL_ALPHA_FIDELITY_IMAGE_SHA,c.NORMAL_ALPHA_RECOVERABLE_MAP_IMAGE_SHA,c.NORMAL_ALPHA_BUNKER_WORLD_IMAGE_SHA,c.NORMAL_ALPHA_JOIN_BROWSER_IMAGE_SHA,*c.NORMAL_ALPHA_CARRIAGE_IMAGES)
            or not isinstance(producer.get('run'),str)
            or not re.fullmatch(r'[a-z0-9-]{1,48}',producer.get('run',''))
            or not digest(producer.get('loaded_package_sha256'))):
        raise ValueError('Pinned owned departure producer required')
    for k in ('load_sequence','world','client','game','manager'):
        if type(producer.get(k))is not int or not 0<producer[k]<=0xffffffff:
            raise ValueError('Bounded native departure identity required')
    if type(producer.get('tick'))is not int or not 0<=producer['tick']<=0xffffffff:
        raise ValueError('Native export counter required')
    if (producer.get('writer_calls')!=1 or type(producer.get('writer_calls'))is not int
            or producer.get('writer_result')!=1 or type(producer.get('writer_result'))is not int):
        raise ValueError('One successful original native export required')
    if 'encounter_return' in record:
        from tools.mission_random_encounter_continuation import AUTHORED_PATTERN, SOURCE_PATTERN
        returned=record['encounter_return']
        if (not isinstance(returned,dict)
                or set(returned)!={'original_path','campaign_sha256','world_sha256'}
                or not isinstance(returned['original_path'],str)
                or any(not digest(returned[k]) for k in ('campaign_sha256','world_sha256'))):
            raise ValueError('Exact original encounter return lineage required')
        path=returned['original_path']
        special=AUTHORED_PATTERN.fullmatch(path)
        if SOURCE_PATTERN.fullmatch(path) is None and (special is None or special[1] not in c.SPECIAL_LOCATION_NAMES):
            raise ValueError('Exact original encounter return lineage required')
    rows=record.get('rows')
    # Reuse the strict ID/owner/template ambiguity checks, without introducing
    # a second identity policy. Current-like rows here validate record framing.
    if not isinstance(rows,list):raise ValueError('Native departure rows required')
    current=[dict(native_template=r.get('native_template'),native_full_id=r.get('source_native_full_id'),
                  owner=1,hp=1)for r in rows if isinstance(r,dict)]
    bind_rows(rows,current)
    if 'warrior' in record:
        warrior.bind_role(record['warrior'],record['mission01_sha256'],rows)
    return record


def publish(root,record,*,authored_files=None):
    validate(record)
    history=record.get('authored_history',{})
    if history or authored_files:
        from tools.mission_random_encounter_continuation import _authored_history
        if authored_files is None or _authored_history(authored_files)!=history:
            raise ValueError('Departure requires the exact retained stock authored caches')
        for name,identity in history.items():
            _publish_immutable(root,'authored-'+identity+'.sav',authored_files[name],c.m.LIMIT)
    raw=c.encoded(record);name='depart-'+c.sha(raw)+'.json'
    target=publish_record(root,name,raw)
    load(target)
    return dict(departure_id=name,path=str(target))


def publish_record(root,name,raw):
    if len(raw)>65536:raise ValueError('Bounded departure record required before publication')
    return _publish_immutable(root,name,raw,65536)


def _publish_immutable(root,name,raw,maximum):
    if type(raw) is not bytes or not 0<len(raw)<=maximum:
        raise ValueError('Bounded transition file required before publication')
    root=c.directory(root,create=True);target=root/name
    def verify():
        actual,_=c.read(target,maximum)
        if actual!=raw:raise ValueError('Immutable transition record differs')

    try:
        verify()
    except FileNotFoundError:
        pass
    else:
        return target
    # An exclusive hard-link publication never overwrites an existing record.
    # The temporary file lives in the same existing checkpoint filesystem.
    with tempfile.TemporaryDirectory(prefix='.departure-',dir=root)as temporary:
        pending=Path(temporary)/'record.json';c.write(pending,raw)
        try:os.link(pending,target,follow_symlinks=False)
        except FileExistsError:
            verify()
        c.sync_directory(root)
    verify()
    return target


def prior_authored(root,record,cache):
    identity=record.get('authored_history',{}).get(cache)
    if c.special_cache_code(cache) is None or not digest(identity):
        raise ValueError('Exact authored history receipt required for revisit')
    target=c.directory(root)/('authored-'+identity+'.sav')
    raw,_=c.read(target)
    if c.sha(raw)!=identity:
        raise ValueError('Retained stock authored cache differs from departure')
    return raw


def load(path):
    path=Path(path)
    if not re.fullmatch(NAME,path.name):raise ValueError('Content-addressed departure filename required')
    c.directory(path.parent);raw,_=c.read(path,65536)
    if path.name!='depart-'+c.sha(raw)+'.json':raise ValueError('Departure content hash differs')
    return validate(json.loads(raw,object_pairs_hook=bunker.unique_object))


def derive(saved,root,*,departure_id=None):
    active=bunker.active_world(saved)
    from tools import campaign_story_roster as stories
    story=stories.of_cache(active)
    if departure_id is not None and (story is not None or active in('mission02.sav','mission03.sav')
            or active=='mission01.sav'and bunker.first_entered_again(saved)):
        from tools import campaign_story_revisit_launch as revisit
        owners=revisit.derive(saved,root,story,departure_id)
        if owners is not None:return owners
    if story is not None:return derive_story(saved,root,story,departure_id=departure_id)
    context=3 if active=='mission03.sav'else 2
    if context==3:
        from tools import campaign_rockfalls_roster as adapter
        files,_,_,_,_,_,_,count,actual=freeport._parse(saved,mission=adapter.ROCKFALLS)
    else:
        adapter=freeport
        files,_,_,_,_,_,_,count,actual=freeport._parse(saved)
    if count!=(27 if context==3 else 23):raise ValueError('Initial original SP mission import required')
    current=[dict(native_full_id=k,native_template=n.table.fields['EntPath'].string(),
        owner=n.table.fields['Player Index'].integer(),hp=c.actor_health(n.table.fields))
        for k,n in sorted(actual.items())]
    root=c.directory(root)
    if departure_id is None:
        paths=sorted(p for p in root.iterdir()if re.fullmatch(NAME,p.name))
    else:
        if not isinstance(departure_id,str) or not re.fullmatch(NAME,departure_id):
            raise ValueError('Exact committed departure identity required')
        paths=[root/departure_id]
    if len(paths)>MAX_RECORDS:raise ValueError('Bounded departure search required')
    mission=c.sha(files['mission01.sav'])
    cached={name:c.sha(files[name])for name in bunker.retained_bunkers(files)};matches=[];role=None
    for path in paths:
        record=load(path)
        if departure_id is None and 'encounter_return' in record:
            # A reused Bunker cache alone cannot identify a later encounter
            # departure. Its committed arrival must carry the exact receipt.
            continue
        if (record.get('destination_context',2)==context
                and record['mission01_sha256']==mission and bunker_pins(record)==cached
                and (context==2 or record['mission02_sha256']==c.sha(files['mission02.sav']))):
            matches.append(record['rows'])
            if 'warrior' in record:
                role=record['warrior']
    ownership=dict(schema='fot-coop-ownership-2',
        checkpoint_campaign_sha256=c.sha(files['save.cam']),
        checkpoint_world_sha256=c.sha(files[adapter.WORLD]),
        actors=choose_bindings(matches,current))
    if role is not None:
        warrior.bind_role(role,mission,ownership['actors'])
        ownership['warrior']=role
    owners=c.encoded(ownership)
    adapter.prepare(saved,owners)
    return owners


def derive_story(saved,root,story,*,departure_id=None):
    """The arrival of an admitted later story: a post-story departure (Missions 1-3 complete) with the same history pins."""
    from tools import campaign_story_roster as stories
    mission=stories.mission(story.stem)
    files,_,_,_,_,_,_,count,actual=freeport._parse(saved,mission=mission)
    if count!=story.saved_controllers:raise ValueError('Initial original SP mission import required')
    current=[dict(native_full_id=k,native_template=n.table.fields['EntPath'].string(),
        owner=n.table.fields['Player Index'].integer(),hp=c.actor_health(n.table.fields))
        for k,n in sorted(actual.items())]
    root=c.directory(root)
    if departure_id is None:
        paths=sorted(p for p in root.iterdir()if re.fullmatch(NAME,p.name))
    else:
        if not isinstance(departure_id,str) or not re.fullmatch(NAME,departure_id):
            raise ValueError('Exact committed departure identity required')
        paths=[root/departure_id]
    if len(paths)>MAX_RECORDS:raise ValueError('Bounded departure search required')
    first=c.sha(files['mission01.sav'])
    cached={name:c.sha(files[name])for name in bunker.retained_bunkers(files)};matches=[];role=None
    for path in paths:
        record=load(path)
        if departure_id is None and 'encounter_return' in record:continue
        if (record.get('destination_context')==POST_STORY and record['mission01_sha256']==first
                and bunker_pins(record)==cached
                # every retained encounter World the departure pinned, and no other (Sol, departure review)
                and record.get('authored_history',{})==bunker.authored_history(files)
                # and the other completed stories (the arriving story's own cache is the entry World)
                and story_pins(record)=={name:c.sha(files[name])for name in story_caches(files)if name!=story.cache}
                and all(record[name[:-4]+'_sha256']==c.sha(files[name])for name in history_members(POST_STORY))):
            matches.append(record['rows'])
            if 'warrior' in record:role=record['warrior']
    ownership=dict(schema='fot-coop-ownership-2',
        checkpoint_campaign_sha256=c.sha(files['save.cam']),
        checkpoint_world_sha256=c.sha(files[mission.world]),
        actors=choose_bindings(matches,current))
    if role is not None:
        warrior.bind_role(role,first,ownership['actors'])
        ownership['warrior']=role
    owners=c.encoded(ownership)
    freeport.prepare(saved,owners,mission=mission)
    return owners


def arrival_record(saved,departure_id,context,*,authored_special=None,authored_mode=3):
    if (type(context)is not int or context not in(2,3,4)
            or authored_special is not None and context!=4
            or type(authored_mode)is not int or authored_mode not in(1,3)
            or authored_mode==1 and authored_special is None
            or not isinstance(departure_id,str) or not re.fullmatch(NAME,departure_id)):
        raise ValueError('Exact arrival destination and departure required')
    story=None
    if context==4:
        from tools import mission_random_encounter_continuation as encounter
        encounter.native_package(saved,authored_special=authored_special)
    else:
        active=bunker.active_world(saved)
        if context==3:
            from tools import campaign_story_roster as stories
            story=stories.of_cache(active)           # a later story shares the third context
        # V1.2: Mission 1 entered again is the story mission of the third context, with its own cache name
        first=context==3 and active=='mission01.sav'and bunker.first_entered_again(saved)
        if active!=f'mission{context:02d}.sav'and story is None and not first:
            raise ValueError('Exact arrival destination and departure required')
    record=dict(schema=ARRIVAL_SCHEMA,package_sha256=c.sha(saved),
                departure_id=departure_id,context=context)
    if story is not None:record['story']=story.number
    if authored_special is not None:record['authored_special']=authored_special
    if authored_mode==1:record['authored_revisit']=True
    return record


def publish_arrival(root,saved,departure_id,context,*,authored_special=None,authored_mode=3):
    record=arrival_record(saved,departure_id,context,authored_special=authored_special,
                          authored_mode=authored_mode)
    return publish_record(root,'arrival-'+record['package_sha256']+'.json',c.encoded(record))


def arrival_ownership(saved,root,*,encounter=False,allow_authored=False,authored_mode=None):
    """An exact captured package binds one immutable departure on cold Load."""
    if type(allow_authored)is not bool or allow_authored and not encounter:
        raise ValueError('Explicit authored arrival authority required')
    raw,_=c.read(c.directory(root)/('arrival-'+c.sha(saved)+'.json'),65536)
    record=json.loads(raw,object_pairs_hook=bunker.unique_object)
    if not isinstance(record,dict) or (record.get('context')==4)!=encounter:
        raise ValueError('Native arrival receipt required')
    authored=record.get('authored_special')
    if authored is not None and not allow_authored:
        raise ValueError('Explicit authored arrival authority required')
    mode=1 if record.get('authored_revisit') is True else 3
    if authored_mode is not None and (type(authored_mode)is not int or authored_mode!=mode):
        raise ValueError('Arrival receipt differs from the native authored entry mode')
    expected=arrival_record(saved,record.get('departure_id'),record.get('context'),
                            authored_special=authored,authored_mode=mode)
    if raw!=c.encoded(expected):
        raise ValueError('Immutable arrival receipt identity differs')
    try:
        if encounter:
            from tools import mission_random_encounter_continuation
            record=load(c.directory(root)/record['departure_id'])
            previous=prior_authored(root,record,authored) if mode==1 else None
            return mission_random_encounter_continuation.capture_ownership(saved,record,
                authored_special=authored,authored_mode=mode,previous_cache=previous)
        return derive(saved,root,departure_id=record['departure_id'])
    except FileNotFoundError as error:
        raise ValueError('Arrival departure record is missing') from error


def acknowledgment(record,native_pid,episode,utc):
    """Bind a durable departure to the live Load and the exact native export."""
    if (any(type(n)is not int or not 0<n<=0xffffffff for n in (native_pid,episode))
            or type(utc)is not bytes or len(utc)!=16 or utc==bytes(16)):
        raise ValueError('Current native process and Load epoch required for departure')
    producer=record['producer']
    return (ACK_MAGIC+struct.pack('<III',native_pid,producer['load_sequence'],episode)+utc
        +struct.pack('<7I',*(producer[k]for k in ('world','game','client','manager','tick')),
                     len(record['rows']),record.get('destination_context',2))
        +bytes.fromhex(c.sha(c.encoded(record))))


def paired_carriage(preparation,request):
    carried=request.get('carried',{})
    baseline=preparation.get('carriage_baseline')
    if baseline is None:
        # Historical workers reported only the original cold Load evidence.
        return carried.get('host')==1 and carried.get('guest')==1
    if (baseline['native_pid']!=request.get('native_pid')
            or baseline['epoch_utc']!=request.get('epoch_utc')):
        return False
    return all(type(carried.get(name)) is int and carried[name]==before+delta
               for name,before,delta in zip(('host','guest','failures'),
                                            baseline['counters'],(1,1,0),strict=True))


class Monitor:
    """Caller verifies the owned process/image and supplies its host census.

    The current image copies native templates before transferring or exporting
    Actors. Older images retain their original loaded-cohort restriction.
    """
    def __init__(self,source,root,run,image,*,app=None,warrior_identity=False):
        if image not in(c.TERMINAL_OUTCOME_IMAGE_SHA,c.ENTRY_CAPTURE_IMAGE_SHA,c.ENTRY_LOAD_IMAGE_SHA,c.ENTRY_HOST_IMAGE_SHA,c.ENTRY_RECONNECT_IMAGE_SHA,c.MISSION_ENDING_IMAGE_SHA,c.MISSION_RESUME_IMAGE_SHA,c.BUNKER_ENTRY_IMAGE_SHA,c.ROCKFALLS_ENTRY_IMAGE_SHA,c.ROCKFALLS_ENDING_IMAGE_SHA,c.ROCKFALLS_RETURN_IMAGE_SHA,c.NORMAL_ALPHA_V1_IMAGE_SHA,c.NORMAL_ALPHA_V2_IMAGE_SHA,c.NORMAL_ALPHA_V3_IMAGE_SHA,c.NORMAL_ALPHA_V4_IMAGE_SHA,c.NORMAL_ALPHA_V6_IMAGE_SHA,c.NORMAL_ALPHA_IMAGE_SHA,c.NORMAL_ALPHA_WINDOWS_IMAGE_SHA,c.NORMAL_ALPHA_TERMINAL_IMAGE_SHA,c.NORMAL_ALPHA_AI_DEADLINE_IMAGE_SHA,c.NORMAL_ALPHA_M1_AUTO_IMAGE_SHA,c.NORMAL_ALPHA_SESSION_IMAGE_SHA,c.NORMAL_ALPHA_FIDELITY_IMAGE_SHA,c.NORMAL_ALPHA_RECOVERABLE_MAP_IMAGE_SHA,c.NORMAL_ALPHA_BUNKER_WORLD_IMAGE_SHA,c.NORMAL_ALPHA_JOIN_BROWSER_IMAGE_SHA,*c.NORMAL_ALPHA_CARRIAGE_IMAGES)or not re.fullmatch(r'[a-z0-9-]{1,48}',run):
            raise ValueError('Exact accepted departure observation image/run required')
        self.source=c.directory(source);self.root=Path(root);self.run=run;self.image=image
        self.app=app
        if type(warrior_identity) is not bool:
            raise ValueError('Explicit canonical Warrior departure policy required')
        self.warrior_identity=warrior_identity
        self.initial=self._bunker_stamps()
        self.previous=None;self.result=None;self.epoch=None
        self.encounter_sample=None;self.encounter_result=None
        self.map_capture=None
        if image in c.NATIVE_MAP_AUTOSAVE_IMAGES:
            from tools.campaign_map_checkpoint_worker import Capture
            self.map_capture=Capture(self.app,self.source,self.root)

    def _bunker_stamps(self):
        stamps={}
        for name in bunker.BUNKER_CACHES:
            try:_,stamps[name]=c.read(self.source/name)
            except FileNotFoundError:stamps[name]=None
        return stamps

    def observe_encounter(self,census,preparation,accepted):
        """Publish a return only for the current admitted Host and stable original files."""
        observed=census.get('encounter_return')
        if observed is None or accepted is None:
            self.encounter_sample=None
            return None
        request,prepared=accepted
        native=census.get('coop_load_host',{});campaign=census.get('campaign',{})
        receipt=observed['receipt'];flow=census.get('coop_flow',{})
        if (getattr(prepared,'context',None)!=4 or not request.encounter
                or preparation.get('status')!='prepared' or native.get('state')!=3
                or request.sequence!=observed['sequence'] or request.sequence!=preparation.get('request')
                or (request.sequence,request.native_pid,request.utc.hex())!=tuple(
                    native.get(key) for key in ('sequence','native_pid','epoch_utc'))
                or preparation['preparation']['package_sha256']!=prepared.report['package_sha256']
                or census.get('unified_context')!=4 or campaign.get('mode')!=0
                or campaign.get('current_mission')!='' or census.get('world')!=receipt['world']
                or flow.get('intent')!=1 or flow.get('client')!=receipt['client']
                or native.get('carried',{}).get('world')!=receipt['world']
                or not paired_carriage(preparation,native)):
            self.encounter_sample=None
            return None
        episode=census.get('session_lifecycle',{}).get('episode')
        identity=(episode,request.native_pid,request.sequence,request.utc,observed['epoch'],
                  receipt['world'],receipt['game'],receipt['client'],receipt['manager'],receipt['tick'])
        if self.encounter_result==identity:
            return None
        if self.map_capture is not None and self.map_capture.has_request(identity):
            result=self.map_capture.finish(census.get('native_map_autosave'),request,episode)
            if result and result['status']!='waiting-for-native-map-writer':
                self.encounter_result=identity
            return result
        stamps={};exported={}
        for name in prepared.native_files:
            exported[name],stamps[name]=c.read(self.source/name)
        from tools import campaign_encounter_return_map as returned
        base=preparation['preparation'].get('files',{}).get(prepared.base_name)
        if not isinstance(base,dict) or not digest(base.get('sha256')):
            raise ValueError('Exact selected encounter base receipt required')
        current_base,stamps['derived_base']=c.read(self.app/'core'/prepared.base_name)
        if {'sha256':c.sha(current_base),'bytes':len(current_base)}!=base:
            raise ValueError('Installed encounter base differs from the admitted capture')
        producer=dict(run=self.run,image_sha256=self.image,load_sequence=request.sequence)
        sample=(identity,stamps)
        if sample!=self.encounter_sample:
            returned.survivors(prepared,exported,receipt,verified_base=True)
            self.encounter_sample=sample
            return dict(status='waiting-for-stable-native-encounter-export')
        if self.map_capture is not None:
            result=self.map_capture.start(identity,request,episode,observed,prepared,exported,
                                          preparation['preparation']['files'],producer)
            self.encounter_sample=None
            return result
        record=returned.record(prepared,exported,receipt,producer,verified_base=True)
        ack=acknowledgment(record,request.native_pid,episode,request.utc)
        result=publish(self.root,record,authored_files=exported)
        from tools.campaign_load_host import _replace
        _replace(self.app,ACK_PATH,ack)
        self.encounter_result=identity
        self.encounter_sample=None
        return dict(status='published-native-encounter-departure',**result)

    def observe(self,census,preparation):
        if isinstance(preparation,dict)and preparation.get('status')=='prepared':
            report=preparation.get('preparation',{})
            if report.get('campaign_prefix',{}).get('completion')in(
                    {'M1':'TRUE','M2':'FALSE','M3':'FALSE'},
                    {'M1':'TRUE','M2':'TRUE','M3':'FALSE'},
                    {'M1':'TRUE','M2':'TRUE','M3':'TRUE'}):
                epoch=(preparation.get('request'),report.get('package_sha256'))
                if epoch!=self.epoch:
                    if self.epoch is not None:
                        self.initial=self._bunker_stamps()
                    self.epoch=epoch;self.previous=None;self.result=None
        if self.result:return self.result
        b=census.get('goal04_bunker_handoff',{});flow=census.get('coop_flow',{})
        request=census.get('coop_load_host',{})
        if (b.get('state')not in(4,6)or b.get('role')!=1 or b.get('writer_calls')!=1
                or b.get('writer_result')!=1 or b.get('error')!=0):
            self.previous=None;return dict(status='waiting-for-native-departure')
        if not isinstance(preparation,dict):
            raise ValueError('Observed native host Load preparation required')
        report=preparation.get('preparation')or{}      # a refused Load carries none (V1.2): the departure is not its
        target=destination(report.get('campaign_prefix',{}).get('completion'))
        if (preparation.get('status')!='prepared' or request.get('state')!=3
                or preparation.get('request')!=request.get('sequence')
                or census.get('unified_context')!=1 or census.get('world')!=b.get('world')
                or flow.get('client')!=b.get('client') or flow.get('intent')!=1
                or request.get('carried',{}).get('world')!=b.get('world')
                or not paired_carriage(preparation,request)):
            self.previous=None;raise ValueError('Current paired host Load/departure authority required')
        rows=b.get('original_roster');loaded=report.get('actors')
        if (not isinstance(rows,list)or not 1<=len(rows)<=6 or b.get('count')!=len(rows)
                or not isinstance(loaded,list)):
            raise ValueError('Bounded native pre-terminal roster required')
        by_id={a['native_full_id']:a for a in loaded};expected=[]
        for row in rows:
            ident=row.get('full_id');owner=row.get('owner')
            if type(ident)is not int or type(owner)is not int or owner not in(1,38):
                raise ValueError('Native departure must carry a full ID and exclusive owner')
            old=by_id.get(ident)
            if self.image in c.NORMAL_ALPHA_CARRIAGE_IMAGES:
                template=row.get('native_template')
                if (not isinstance(template,str) or old is not None
                        and template.casefold()!=old['native_template'].casefold()):
                    raise ValueError('Current pre-transfer native Actor template required')
            else:
                if old is None or old.get('owner')!=owner:
                    raise ValueError('Current native departure differs from loaded ownership cohort')
                template=old['native_template']
            expected.append(dict(source_native_full_id=ident,pre_terminal_owner=owner,
                                 native_template=template))
        # The Bunker being left is the one this Load played; every other retained Bunker must be unchanged.
        home=report.get('bunker_home',bunker.ALPHA_CACHE)
        world,stamp=c.read(self.source/home);mission,_=c.read(self.source/'mission01.sav')
        if stamp==(self.initial or {}).get(home):raise ValueError('Bunker export has not replaced this capture cache')
        held={home:world}
        for name in bunker.BUNKER_CACHES:
            if name!=home and name in report.get('native_members',{}):
                other,_=c.read(self.source/name)
                if c.sha(other)!=report['native_members'][name].get('sha256'):
                    raise ValueError('Loaded Bunker history differs from native departure')
                held[name]=other
        cached=bunker.b.native.saved_world(world)
        if (cached.version!='70' or bunker.b.text(bunker.b.m.Reader(cached.payload))!=bunker.layout_of(home).base_name
                or bunker.b.native.entity_file(cached).limit>8192):
            raise ValueError('Current bounded native exported Bunker required')
        bunker.check_retained_bunker(world,bunker.layout_of(home))     # what becomes history must open again
        entities=bunker.b.native.entity_file(cached)
        if any(n.table and entities.classes[n.kind]=='Actor'
               and c.owner_of(n.table.fields)in(1,38)
               and c.actor_health(n.table.fields)>0 for n in entities.slots.values()):
            raise ValueError('Exported portable squad must have left the cached Bunker World')
        if c.sha(mission)!=report.get('native_members',{}).get('mission01.sav',{}).get('sha256'):
            raise ValueError('Loaded completed M1 history differs from native departure')
        producer=dict(run=self.run,image_sha256=self.image,loaded_package_sha256=report['package_sha256'],
            load_sequence=request['sequence'],**{k:b[k]for k in ('world','client','game','manager','tick','writer_calls','writer_result')})
        record=pin_bunkers(dict(schema=SCHEMA,mission01_sha256=c.sha(mission),
                    producer=producer,rows=sorted(expected,key=lambda r:r['source_native_full_id'])),held)
        if self.warrior_identity:
            role=report.get('warrior')
            if role is None:
                role=warrior.migrate_legacy(record['mission01_sha256'],loaded)
            warrior.bind_role(role,record['mission01_sha256'],expected)
            record['warrior']=role
        for name in history_members(target):
            try:previous,_=c.read(self.source/name)
            except FileNotFoundError as error:
                raise ValueError('Completed mission history differs: cache missing') from error
            if c.sha(previous)!=report.get('native_members',{}).get(name,{}).get('sha256'):
                raise ValueError('Loaded completed mission history differs from native departure')
            c.tactical(previous,roster=True)
            record[name[:-4]+'_sha256']=c.sha(previous)
        if target!=2:record['destination_context']=target
        completed={}
        for name in story_caches(report.get('native_members',{})):
            try:previous,_=c.read(self.source/name)
            except FileNotFoundError as error:
                raise ValueError('Completed mission history differs: cache missing') from error
            if c.sha(previous)!=report['native_members'][name].get('sha256'):
                raise ValueError('Loaded completed mission history differs from native departure')
            c.tactical(previous,roster=True)
            completed[name]=previous
        pin_stories(record,completed)
        # Every earlier visited special stays campaign history: the receipt must carry its digest (and the immutable
        # copy is published with it) or the next encounter admission, which compares the history exactly, refuses.
        retained={}
        members=report.get('native_members',{})
        for name in c.authored_names(members):
            held,_=c.read(self.source/name)
            if c.sha(held)!=members[name].get('sha256'):
                raise ValueError('Loaded authored history differs from native departure')
            retained[name]=held
        if retained:
            record['authored_history']={name:c.sha(held) for name,held in retained.items()}
        validate(record)
        ack=None
        if self.image in c.NORMAL_ALPHA_CARRIAGE_IMAGES:
            ack=acknowledgment(record,request.get('native_pid'),
                census.get('session_lifecycle',{}).get('episode'),
                bytes.fromhex(request.get('epoch_utc','')))
        sample=dict(record=record,signature=stamp,ack=ack)
        if sample!=self.previous:
            self.previous=sample;return dict(status='waiting-for-stable-native-departure')
        result=publish(self.root,record,authored_files=retained or None)
        if ack is not None:
            from tools.campaign_load_host import _replace
            _replace(self.app,ACK_PATH,ack)
        self.result=dict(status='published-native-departure',**result)
        return self.result
