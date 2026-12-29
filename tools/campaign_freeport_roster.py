"""Current-ID native mission preparation, shared by Freeport and Rock Falls.

Native MP ownership is canonical. Initial SP entry needs a binding to this exact
CAM/World; bind_import derives it from an unambiguous retiring native Bunker
squad and unchanged native M1 history. No captions select characters, no new
transport or save store, and no runtime admission claim from this byte adapter.
"""
from copy import deepcopy
from dataclasses import dataclass
from functools import lru_cache
import json
import struct
from types import MappingProxyType

from tools import campaign_bunker_load as bunker
from tools import campaign_checkpoint as checkpoint
from tools import campaign_freeport_checkpoint as original
from tools import campaign_warrior as warrior
from tools import mission_authoring_fixes as authoring_fixes
from tools import mission_freeport_continuation as native
from tools import mission_campaign_failure as failure
from tools import mission_freeport_quests as quests

WORLD='mission02.sav'
BASE_NAME=native.BASE_NAME
LIMIT=8192


@dataclass(frozen=True)
class Mission:
    context: int
    slug: str
    world: str
    map: str
    original_path: str
    zones: int
    controllers: tuple
    controller_kinds: tuple
    adapter: object
    quest_adapter: object
    lobby_rename: bool = True   # Rock Falls shares Bunker's reserved `Human` host header; story missions already use a selectable one
    ownerless_units: bool = False   # story starts hold map units without a ``Player Index``; shipped missions refuse them
    number: int = 0                 # campaign mission number of a later story sharing context 3 (0: the context's own)
    import_owners: object = None    # check of the owners an original single-player import is given (Mission 1: fixed)

    @property
    def base_name(self):return self.adapter.BASE_NAME


FREEPORT=Mission(2,'freeport',WORLD,checkpoint.FREEPORT_MAP,
    'campaigns/missions/core/mission02.mis',30,original.CONTROLLERS,
    (1,2)+(1,)*21,native,quests.adapt_rewards)


def guest_total(mission):
    """Controller count of an adapted co-op World: 39 (Guest at 38 after padding) or, for missions whose original
    script already defines a controller 38 (M5-M7), the originals plus the one that moved."""
    return len(mission.controllers)+1 if len(mission.controllers)>38 else 39


def expected_controllers(mission,count):
    """(names, kinds) of the controller records of a native SP World (``count`` originals) or an adapted World."""
    names,kinds=tuple(mission.controllers),tuple(mission.controller_kinds)
    if len(names)>38 and count==guest_total(mission):
        # Guest at 38 (the check below also accepts the `Human` alias), the displaced original 38 appended last
        return names[:38]+(None,)+names[39:]+(names[38],),kinds[:38]+(2,)+kinds[39:]+(kinds[38],)
    return names,kinds


@lru_cache(maxsize=4)
def _audited_base(base, original_base, context, selectable_host):
    # Only the authored terrain and lobby base is reusable. The selected
    # saved overlay still owns its actors, inventory and mission scripts.
    from tools import mission_fidelity as fidelity
    base, equipment = fidelity.continuation_base(base, original_base)
    base, failure_report = failure.adapt(base, context=context)
    if selectable_host:
        base = bunker.selectable_base(base)
    return base, equipment, failure_report


# the maps a completed predecessor cache may name (original campaign, stock-rewritten start or co-op lobby base)
PREDECESSOR_BASES={
    2:('campaigns/missions/core/mission02.mis','user/$$current$$/mission02.mis','missions/alpha02-continuation/Freeport-Base.mis'),
    3:('campaigns/missions/core/mission03.mis','user/$$current$$/mission03.mis','missions/alpha02-continuation/RockFalls-Base.mis')}
# Mission 1 as an ordinary co-op mission (V1.2, ``campaign_mission1_roster``): nine characters like every story alias, and
# not a ``BrahminWood`` name, which the older Mission 1 routes and checks take for the co-op New Campaign maps.
FIRST_MISSION_LOBBY='missions/alpha02-continuation/Brahma-01-Base.mis'
FIRST_MISSION_BASES=('campaigns/missions/core/mission01.mis','user/$$current$$/mission01.mis',FIRST_MISSION_LOBBY)


def _story_bases(number):
    """The original, retained and co-op lobby maps of an admitted later story."""
    from tools import campaign_story_roster as stories
    return next(((s.source_path,'user/$$current$$/'+s.stem+'.mis',s.lobby)for s in stories.admitted()
                 if s.number==number),())


def story_history(files,number):
    """A later story's predecessor caches hold their own missions (Missions 4+ need a table row before admission).
    ``number``: the story being entered; None checks every retained campaign cache (a completed export)."""
    from tools import campaign_alpha4_progression as progression
    # Every cache before this mission, and after Mission 3 every other retained story cache (either order).
    held=[i for i in range(4,checkpoint.LATER_END)if i!=number and f'mission{i:02d}.sav'in files]if number is None or number>3 else[]
    needed=sorted(set(range(1,4 if number is None else min(number,4)))
                  |(set()if number is None or number<4 else progression.prerequisites(number))|set(held))
    for i in needed:
        base=native.text(native.native.m.Reader(native.native.saved_world(files[f'mission{i:02d}.sav']).payload))
        if i==1:
            # the co-op Mission 1 variants (premades, diagnostic endpoint, Load alias) are all Brahmin Wood maps
            known=base in FIRST_MISSION_BASES or base.startswith('missions/')and base.rsplit('/',1)[-1].startswith('BrahminWood')
        else:
            known=base in PREDECESSOR_BASES.get(i,())or base in _story_bases(i)
        if not known:raise ValueError('Story predecessor cache holds another mission')


def _parse(raw,*,mission=FREEPORT):
    number=mission.number or mission.context
    # Mission 1 running (V1.2): no earlier mission and no Bunker, the package holds only the campaign and this World.
    first=mission.number==1 and not bunker.first_entered_again(raw)
    files=bunker.members(raw,first_mission=first)
    from tools import campaign_alpha4_progression as progression
    needed=range(1,number)if number<=4 else sorted(progression.prerequisites(number))
    predecessors=tuple(f'mission{i:02d}.sav'for i in needed)
    # A later story may sit beside any other admitted story already completed (either order); Missions 1-3 may not.
    if number<=3:
        extra=[i for i in range(number+1,checkpoint.LATER_END)if f'mission{i:02d}.sav'in files]
    else:
        from tools import campaign_story_roster as stories
        extra=[i for i in range(4,checkpoint.LATER_END)if i!=number and f'mission{i:02d}.sav'in files
               and (stories.of_cache(f'mission{i:02d}.sav')is None
                    or any(f'mission{j:02d}.sav'not in files for j in progression.prerequisites(i)))]
    # Rock Falls (V1.2: or Mission 2) entered again after later stories: their Worlds are campaign history (checked as a revisit).
    later=bool(extra)and number in(1,2,3)and not first and checkpoint.campaign(files['save.cam'],mission=mission.map,roster=True,
        cached_specials=tuple(n for n in files if checkpoint.special_cache_code(n))).get('revisit',False)
    if (mission.world not in files or any(name not in files for name in predecessors) or extra and not later):
        raise ValueError('Active original mission checkpoint required')
    others=tuple(f'mission{i:02d}.sav'for i in range(4,checkpoint.LATER_END)
                 if number>3 and i!=number and f'mission{i:02d}.sav'in files and f'mission{i:02d}.sav'not in predecessors)
    for name in predecessors+others:checkpoint.tactical(files[name],roster=True)
    if not first:
        cached=native.native.saved_world(files['bunker01.sav'])
        if cached.version!='70' or native.native.entity_file(cached).limit>LIMIT:
            raise ValueError('Bounded native cached Bunker required')
    bunker.check_retained_bunkers(files)       # every Bunker history must still be openable on a later visit
    # Retained authored encounter Worlds travel with the campaign: strict both ways with their CAM locations.
    bunker.authored_history(files)
    if mission.number:story_history(files,mission.number)
    campaign=checkpoint.campaign(files['save.cam'],mission=mission.map,roster=True,
        # Rock Falls has no story number: its members too, or the guard against later Worlds beside an unfinished one is skipped
        **(dict(members=tuple(files))if mission.number or mission.map==checkpoint.ROCKFALLS_MAP else {}),first_mission=first,
                                 cached_specials=tuple(n for n in files if checkpoint.special_cache_code(n)))
    world=native.native.saved_world(files[mission.world]);r=native.m.Reader(world.payload)
    base=native.text(r)
    if (world.version!='70' or base not in (mission.original_path,mission.base_name)
            or r.take(8)!=b'<sgd>\x005\0'):
        raise ValueError('Original or native co-op mission World70 required')
    entities=native.native.entity_file(world)
    if entities.limit>LIMIT:raise ValueError('Freeport saved registry exceeds native Load bound')
    r=native.m.Reader(world.payload,entities.end)
    if r.uint()!=mission.zones:raise ValueError('Original mission zone count required')
    for _ in range(mission.zones):
        if r.take(len(original.ZONE))!=original.ZONE:raise ValueError('Original Freeport zone2 required')
        r.take(12);native.text(r);r.take(25)
    original_count=len(mission.controllers)
    total=guest_total(mission)
    count=original_count if base!=mission.base_name else total
    # A completed mission entered again: the kept co-op World with the party placed in it anew (controller 1).
    revisit=campaign.get('revisit',False)and count==total
    start=r.offset+4;players,end=native.players(world.payload,r.offset,count)
    names,kinds=expected_controllers(mission,count)
    if (tuple(p['name']if n is not None else None for p,n in zip(players[:len(names)],names))!=names
            or tuple(p['kind']for p in players[:len(kinds)])!=kinds
            or players[1]['claimed']not in (0,1)):
        raise ValueError('Original Freeport controller identities differ')
    if count==total:
        if (any(p['name']!='Scenery' or p['kind']!=0 or p['claimed']!=0 for p in players[original_count:38])
                or players[38]['name']not in ('Guest','Human')or players[38]['kind']!=2
                or players[38]['claimed']not in (0,1)):
            raise ValueError('Canonical Freeport guest/controller extension differs')
    elif players[1]['claimed']!=1:
        raise ValueError('Original active SP Freeport participant required')
    if world.payload.count(native.MANAGER)!=1:raise ValueError('One native Freeport TriggerManager required')
    at=world.payload.index(native.MANAGER)+len(native.MANAGER)
    remaining=struct.unpack_from('<I',world.payload,at)[0]
    if not (0 if revisit else 1)<=remaining<=128:raise ValueError('Bounded native Freeport trigger count required')
    if mission.number:
        if any(not 0<=n.table.fields['Player Index'].integer()<count for n in entities.slots.values()
               if n.table and entities.classes[n.kind]=='Actor' and 'Player Index'in n.table.fields):
            raise ValueError('Story Actor names a controller outside the World')
        # the Host stays on the original human team; a canonical save's Guest is on the story's team
        team=lambda row:struct.unpack_from('<H',players[row]['pinfo'],13)[0]
        if team(1)!=1:raise ValueError('Story Host team differs')
        if count==total and team(38)!=mission.adapter.mission.guest_team:
            raise ValueError('Canonical story Guest team differs')
    # Release V1, the one place that says who counts in a revisit: a soldier marked dead (on an earlier visit, or earlier in
    # this one) is a corpse on the kept map and no member of either squad.  The Host's corpses carry no controller, on every
    # map (Rock Falls included); Prepared.build takes it from the others.  A first visit keeps the strict rule.
    controlled={n.index<<16|n.generation:n for n in entities.slots.values()
                if n.table and entities.classes[n.kind]=='Actor'
                and not(revisit and checkpoint.marked_dead(n.table.fields))
                and native.controller_of(n.table.fields,mission.ownerless_units or revisit)
                in((1,)if count==original_count and original_count>38 else(1,38))}
    if not 1<=len(controlled)<=6:raise ValueError('One to six controlled original soldiers required')
    return files,campaign,world,entities,players,start,end,count,controlled


@dataclass(frozen=True)
class Prepared:
    profile: object
    generations: tuple
    native_files: object
    report: dict
    bindings: tuple
    claim_offsets: tuple
    roster: bool = True
    base_name: str = BASE_NAME
    context: int = 2
    mission: object = FREEPORT

    def build(self,original_base,mp22,*,selectable_host=False,shared_sightings=False,native_warrior=False):
        if type(selectable_host)is not bool:raise ValueError('Explicit host selector option required')
        if type(shared_sightings)is not bool or shared_sightings and self.context!=3:
            raise ValueError('Explicit Rock Falls shared sighting preparation required')
        mission=self.mission;adapter=mission.adapter
        source=self.native_files[mission.world]
        if self.claim_offsets:
            base,_=adapter.base_bytes(original_base)
            world=native.native.saved_world(source)
            # each soldier on its owner's controller (unchanged for a canonical save; a revisit just placed all on 1)
            owned=[(row[4],row[4]+4,struct.pack('<i',row[3]))for row in self.profile.actors]
            unfiled=_unfiled_corpses(world)if self.report.get('revisit')else[]
            payload=native.replace(world.payload,[(at,at+1,b'\0')for at in self.claim_offsets]+owned+unfiled)
            saved=source[:source.index(b'<world>\0')]+native.pack(world,payload)
            adaptation=dict(native_saved_owners_preserved=True,
                cleared_session_claims=list(self.claim_offsets),added_actors=0,added_items=0,
                limits='Only original human session claims cleared; native peer admission remains required.')
        else:
            world=native.native.saved_world(source)
            at=world.payload.index(native.MANAGER)+len(native.MANAGER)
            remaining=struct.unpack_from('<I',world.payload,at)[0]
            base,saved,adaptation=adapter.build_bytes(source,original_base,mp22,
                profile=self.profile,roster=self.bindings,remaining_triggers=remaining)
        # Freeport already has a selectable BOS header. Rock Falls shares
        # Bunker's reserved Human header placeholder.
        rename_host = selectable_host and mission.context == 3 and mission.lobby_rename
        base, equipment, base_failure = _audited_base(base, original_base, mission.slug, rename_host)
        adaptation = dict(adaptation, original_equipment=deepcopy(equipment))
        if rename_host:
            adaptation = dict(adaptation, base_sha256=checkpoint.sha(base), lobby_host_label='Host')
        # The saved overlay owns the running mission's scripts. Reuse the
        # existing shared Alive==0 rule for imports and canonical native saves;
        # loading an already adapted checkpoint must not duplicate it.
        saved,shared_failure=failure.adapt(saved,context=mission.slug,saved=True,
            native_warrior=native_warrior,warrior_role=self.report.get('warrior'),
            allow_empty=self.report.get('revisit',False))
        options=dict(shared_sightings=True)if shared_sightings else{}
        if getattr(mission.quest_adapter,'accepts_fresh',False):
            # a canonical native save (session claims to clear) is a reload; only the original SP import may receive new gameplay objects
            options=dict(options,fresh=not self.claim_offsets)
        saved,quest_rewards=mission.quest_adapter(saved,roster=self.bindings,**options)
        # defects of the shipped scripts, after the co-op adapters; only an original import receives new objects
        saved,authoring=authoring_fixes.apply_saved(saved,mission.world.removesuffix('.sav'),fresh=not self.claim_offsets)
        files={mission.base_name:base}
        files.update({'user/alpha02-continuation/'+name:raw for name,raw in self.native_files.items()})
        files['user/alpha02-continuation/'+mission.world]=saved
        return files,dict(self.report,adaptation=adaptation,shared_failure=shared_failure,
            base_failure=deepcopy(base_failure),
            authoring_fixes=authoring,
            quest_rewards=quest_rewards,
            files={name:dict(bytes=len(raw),sha256=checkpoint.sha(raw))for name,raw in files.items()})


def _unfiled_corpses(world):
    """Edits that take the controller from every dead soldier on the kept map, which is the state the original game leaves a
    corpse in.  Left on controller 38 (or 1) the corpse stays in that player's unit list: the game's own squad list, and with
    it the save at the exit, holds at most six, and a full squad plus one corpse is seven.  The body and what it carries stay.
    """
    from tools.campaign_authored_cache import _without_owner
    entities=native.native.entity_file(world);edits=[]
    for node in entities.slots.values():
        if not node.table or entities.classes[node.kind]!='Actor':continue
        fields=node.table.fields;owner=fields.get('Player Index')
        if owner is not None and owner.integer()in(1,38)and checkpoint.marked_dead(fields):
            edits+=_without_owner(world.payload,node.table,owner)
    return edits


def prepare(raw,ownership,*,mission=FREEPORT):
    return _prepare_from_native(raw,ownership,_parse(raw,mission=mission),mission)


def _prepare_from_native(raw,ownership,parsed,mission):
    files,campaign,world,entities,players,start,end,count,actual=parsed
    if not isinstance(ownership,bytes)or not 0<len(ownership)<=65536:
        raise ValueError('Bounded current Freeport ownership record required')
    record=json.loads(ownership,object_pairs_hook=bunker.unique_object)
    if (not isinstance(record,dict)or record.get('schema')!='fot-coop-ownership-2'
            or record.get('checkpoint_campaign_sha256')!=checkpoint.sha(files['save.cam'])
            or record.get('checkpoint_world_sha256')!=checkpoint.sha(files[mission.world])):
        raise ValueError('Ownership must bind this exact current Freeport CAM and World')
    rows=record.get('actors')
    if not isinstance(rows,list)or not 1<=len(rows)<=6:raise ValueError('One to six current ownership rows required')
    bindings={}
    for row in rows:
        if not isinstance(row,dict):raise ValueError('Current ownership row required')
        ident,owner=row.get('native_full_id'),row.get('owner')
        if (type(ident)is not int or ident not in actual or ident in bindings
                or type(owner)is not int or owner not in (1,38)):
            raise ValueError('Distinct current full IDs and exclusive owners required')
        fields=actual[ident].table.fields;template=checkpoint.template_path(fields['EntPath'].string())
        # a revisit's party was just placed on controller 1; the departure names the Guest's soldiers
        held=fields['Player Index'].integer()
        if (row.get('native_template')!=template or
                (held not in (1,owner)if campaign.get('revisit')and count==guest_total(mission)
                 else held!=(owner if count==guest_total(mission) else 1))):
            raise ValueError('Native Freeport identity/template/owner binding differs')
        bindings[ident]=dict(internal_key=f'actor:{ident:08x}',native_full_id=ident,
                            native_template=template,owner=owner,hp=checkpoint.actor_health(fields))
    if set(bindings)!=set(actual):raise ValueError('Ownership must cover every controlled native Actor')
    if not any(row['hp']>0 for row in bindings.values()):raise ValueError('At least one living soldier required')
    ordered=tuple(bindings[k]for k in sorted(bindings))
    if mission.import_owners is not None and count!=guest_total(mission):mission.import_owners(ordered)
    provenance={}
    if 'warrior' in record:
        role=record['warrior']
        warrior.bind_role(role,checkpoint.sha(files['mission01.sav']),ordered)
        provenance['warrior']=role
    actors=tuple((actual[k].table.fields['Display Name'].string(),bindings[k]['internal_key'],
                  actual[k].index,bindings[k]['owner'],actual[k].table.fields['Player Index'].offset)
                 for k in sorted(bindings))
    spec=native.Checkpoint(mission.slug+'-roster-'+checkpoint.sha(files[mission.world])[:16],
        checkpoint.sha(files[mission.world]),checkpoint.sha(files['save.cam']),entities.live,start,end,
        players[1]['claimed_at'],actors,parent_campaign_sha256=checkpoint.sha(files['save.cam']))
    return Prepared(spec,tuple(actual[k].generation for k in sorted(actual)),MappingProxyType(files),
        dict(context=mission.context,package_sha256=checkpoint.sha(raw),campaign_sha256=checkpoint.sha(files['save.cam']),
             world_sha256=checkpoint.sha(files[mission.world]),campaign_prefix=campaign,actors=list(ordered),
             saved_controller_count=count,ownership_source='native World'if count==guest_total(mission) else'bound SP import',
             revisit=bool(campaign.get('revisit')and count==guest_total(mission)),
             limits='Current-ID '+mission.slug+' preparation. Native shared Load, gameplay and fidelity remain unverified.',
             **provenance),
        ordered,tuple(players[i]['claimed_at']for i in (1,38))if count==guest_total(mission) else(),
        base_name=mission.base_name,context=mission.context,mission=mission)


def embedded_ownership(raw,*,mission=FREEPORT):
    return prepare_embedded(raw,mission=mission)[0]


def prepare_embedded(raw,*,mission=FREEPORT):
    """Return canonical ownership and its validation of the same package."""
    parsed=_parse(raw,mission=mission)
    files,_,_,_,_,_,_,count,actual=parsed
    if count!=guest_total(mission):raise ValueError('SP Freeport needs its explicit current import binding')
    record=checkpoint.encoded(dict(schema='fot-coop-ownership-2',
        checkpoint_campaign_sha256=checkpoint.sha(files['save.cam']),
        checkpoint_world_sha256=checkpoint.sha(files[mission.world]),actors=[dict(native_full_id=k,
            native_template=checkpoint.template_path(n.table.fields['EntPath'].string()),
            owner=n.table.fields['Player Index'].integer())for k,n in sorted(actual.items())]))
    # Derivation and validation use the same in-memory native package.
    return record,_prepare_from_native(raw,record,parsed,mission)


def bind_import(retiring_bunker,freeport_entry):
    """Bind a held initial import without names, guessed IDs or a default split.

    Original template plus unchanged character-state tables must identify one
    retiring living soldier each. Ambiguity refuses. Caller must independently
    bind both inputs to its actual native transition; matching history alone is
    not process/session authority. Canonical MP saves need no such metadata.
    """
    old=bunker.prepare(retiring_bunker,bunker.embedded_ownership(retiring_bunker,roster=True),roster=True)
    files,_,_,_,_,_,_,count,actual=_parse(freeport_entry)
    if count!=23:raise ValueError('Initial original SP Freeport import required')
    if files['mission01.sav']!=old.native_files['mission01.sav']:
        raise ValueError('Native completed M1 history differs across import')
    oldworld=native.native.saved_world(old.native_files['bunker01.sav'])
    oldentities=native.native.entity_file(oldworld)
    def signature(fields):
        return (checkpoint.template_path(fields['EntPath'].string()),)+tuple(
            checkpoint.sha(fields[name].raw)for name in ('Attributes','Current Attributes','Modifiers'))
    source={}
    for row in old.report['actors']:
        if row['hp']<=0:continue
        node=oldentities.slots[row['native_full_id']>>16];key=signature(node.table.fields)
        if key in source:raise ValueError('Ambiguous original template/state identity at import')
        source[key]=row
    if len(source)!=len(actual):raise ValueError('Native surviving import roster differs')
    actors=[];used=set()
    for ident,node in sorted(actual.items()):
        key=signature(node.table.fields)
        if key not in source or key in used:raise ValueError('Unmatched or ambiguous native imported soldier')
        used.add(key);row=source[key]
        actors.append(dict(native_full_id=ident,native_template=key[0],owner=row['owner'],
                           source_native_full_id=row['native_full_id']))
    record=checkpoint.encoded(dict(schema='fot-coop-ownership-2',
        checkpoint_campaign_sha256=checkpoint.sha(files['save.cam']),
        checkpoint_world_sha256=checkpoint.sha(files[WORLD]),actors=actors))
    prepare(freeport_entry,record)
    return record
