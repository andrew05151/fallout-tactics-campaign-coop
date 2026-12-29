"""Selected native Bunker save preparation for the pending public Load workflow.

Pure byte preparation: no files, process access, networking or publication.
Preserves the native CAM and all cached worlds. Reuses the existing Bunker
adapter for the multiplayer overlay, with explicit full-ID generation binding.
The legacy default admits the original three. Explicit roster mode binds one
to six current native full IDs, including survivors and empty owners. Native
co-op packages retain serialized owners without an external ownership file.
Natural recruitment remains separate required work. No saved-file hash whitelist.
"""
from dataclasses import dataclass
import json
import math
import re
import struct
import zlib
from types import MappingProxyType

from tools import campaign_checkpoint as c
from tools import campaign_free_list_repair as free_list
from tools import mission_bunker_continuation as b
from tools import mission_freeport_quests as q
from tools import mission_authoring_fixes as authoring_fixes
from tools.campaign_roster_format import CAMPAIGN_DIFFICULTY_VARIABLE,saved_difficulty
from tools import campaign_alpha4_progression as progression
from tools import mission_m1015_fixes as m1015_fixes

PREFIX='user/$$current$$/'
# Story caches a campaign package may carry: the admitted missions of the Alpha 4 table.
WORLDS=tuple(m.cache for m in progression.MISSIONS if m.supported)
# The cached Worlds of the admitted Bunkers.  Alpha is every campaign's first Bunker and is always retained; a later
# Bunker's cache joins the campaign when it is first entered and stays.
ALPHA_CACHE=b.ALPHA.cache
BUNKER_CACHES=progression.BUNKER_CACHES


def is_bunker(name):
    return name in BUNKER_CACHES


def layout_of(name):
    """The builder layout of one admitted Bunker cache member."""
    if not is_bunker(name):
        raise ValueError('Admitted original Bunker cache required')
    return b.LAYOUTS[name[:-4]]


def retained_bunkers(files):
    """The Bunker caches a package carries, Alpha first."""
    return tuple(name for name in BUNKER_CACHES if name in files)


def check_retained_bunker(raw,layout):
    """A Bunker cache the campaign keeps but does not play now: a complete World 70 of that Bunker, or the campaign is
    refused (it would otherwise travel on and fail only when the Bunker is next opened)."""
    try:
        world=b.native.saved_world(raw);base=b.text(b.m.Reader(world.payload));entities=b.native.entity_file(world)
        if world.version!='70' or base not in(layout.source_path,layout.base_name)or entities.limit>8192:
            raise ValueError('another World')
        bunker_records(world,entities,layout,base)
        complete_world(world,entities,layout)
    except (ValueError,KeyError,IndexError,TypeError,struct.error,zlib.error,UnicodeError)as error:
        raise ValueError(f'Retained {layout.stem} World is damaged or not a complete original {layout.stem} World')from error


# The section that follows the trigger records, nine bytes after the last one (observed in every captured Bunker World).
AFTER_TRIGGERS=b'<ambientSound>\x003\x00'
AFTER_TRIGGERS_GAP=9


def bunker_records(world,entities,layout,base_path):
    """The zones and the saved controllers every original or co-op Bunker World carries."""
    r=b.m.Reader(world.payload,entities.end)
    if r.uint()!=layout.zones:raise ValueError(f'Original {layout.zones}-zone Bunker required')
    for _ in range(layout.zones):
        if r.take(len(b'<world_zone>\x002\0'))!=b'<world_zone>\x002\0':raise ValueError('Native Bunker zone record required')
        r.take(12);b.text(r);r.take(25)
    start=r.offset+4;count=struct.unpack_from('<I',world.payload,r.offset)[0]
    multiplayer=base_path==layout.base_name
    originals=len(layout.controllers)
    if count!=(39 if multiplayer else originals):raise ValueError('Native Bunker controller/path shape differs')
    players,end=b.players(world.payload,r.offset,count)
    if (tuple(a['name']for a in players[:originals])!=layout.controllers
            or [a['kind']for a in players[:originals]]!=layout.kinds
            or players[1]['claimed']not in ((0,1)if multiplayer else(1,))
            or any(struct.unpack_from('<H',a['pinfo'],13)[0]not in (0,1,2)for a in players[:originals])):
        raise ValueError('Original saved Bunker controllers required')
    if multiplayer:
        for a in players[originals:38]:
            if (a['name']!='Scenery' or a['kind']!=0 or a['claimed']!=0
                    or any(a['groups']) or a['pinfo']!=bytes(47) or a['trailer']!=bytes(12)):
                raise ValueError('Native co-op inactive controller differs')
        host,guest=players[1],players[38]
        if (guest['name']!='Guest' or guest['kind']!=2 or guest['claimed']not in (0,1)
                or host['pinfo'][3]!=1 or guest['pinfo'][3]!=38
                or struct.unpack_from('<H',host['pinfo'],13)[0]!=1
                or struct.unpack_from('<H',guest['pinfo'],13)[0]!=8):
            raise ValueError('Native co-op human roles/teams differ')
    return start,count,multiplayer,players,end


def complete_world(world,entities,layout):
    """The payload reaches its end: one trigger manager after the entities, exactly as many trigger records as it counts,
    each readable in sequence with its operations and property tables up to the following section, and the closing
    environment record at its fixed distance from the end (the layout's, observed in captured Bunker Worlds)."""
    payload=world.payload
    if payload.count(b.MANAGER)!=1 or payload.index(b.MANAGER)<entities.end:
        raise ValueError('One native TriggerManager required')
    at=payload.index(b.MANAGER)+len(b.MANAGER);remaining=struct.unpack_from('<I',payload,at)[0]
    if remaining!=payload.count(b.coop.audit.TRIGGER,at):raise ValueError('Bunker trigger records are incomplete')
    last=q.triggers(world,remaining=True)[-1].end
    if payload.find(AFTER_TRIGGERS,last)!=last+AFTER_TRIGGERS_GAP:
        raise ValueError('Bunker trigger records do not reach the following section')
    name,from_end=layout.closing
    if len(payload)-payload.rfind(name.encode('utf-16-le'))not in((from_end,)if type(from_end)is int else from_end):
        raise ValueError('Bunker World ends early')


def check_retained_bunkers(files,active=None):
    for name in retained_bunkers(files):
        if name!=active:check_retained_bunker(files[name],layout_of(name))


def bunker_original(originals,layout):
    """The pinned original map of one Bunker.  ``originals`` is Alpha's bytes (an Alpha-only caller) or ``{stem: bytes}``."""
    if type(originals) is bytes:
        if layout is not b.ALPHA:
            raise ValueError(f'Original {layout.stem} map required')
        return originals
    raw=originals.get(layout.stem) if hasattr(originals,'get') else None
    if type(raw) is not bytes:
        raise ValueError(f'Original {layout.stem} map required')
    return raw
KEYS=('CORE_prefab1','CORE_rec_hm09','CORE_rec_hf03')
NAMES=('Mick','Stitch','Farsight')
TEMPLATES=('entities/special/prefab/prefab1.ent',
           'entities/recruits/hm09.ent','entities/recruits/hf03.ent')


@dataclass(frozen=True)
class Prepared:
    profile: object
    generations: tuple
    remaining_triggers: int
    ownership: bytes
    native_files: dict
    report: dict
    native_claims: tuple = ()
    roster: bool = False
    native_import: bool = False
    home: str = ALPHA_CACHE     # the Bunker cache this Load plays

    def build(self,original_base,mp22,*,selectable_host=False):
        """``original_base``: see ``bunker_original``.  Every Bunker uses Alpha's lobby map (the co-op session opens it and
        the World-load route substitutes the staged cache); another Bunker's own derived base travels beside it."""
        layout=layout_of(self.home)
        home_original=bunker_original(original_base,layout)
        if self.native_claims:
            base,_=b.base_bytes(home_original,layout)
            source=self.native_files[self.home];world=b.native.saved_world(source)
            edits=[(at,at+1,b'\0')for at,before in self.native_claims]
            if self.native_import:
                edits += [(actor[4],actor[4]+4,struct.pack('<I',actor[3]))
                          for actor in self.profile.actors]
            seated,aboard=aboard_positions(world)
            edits += seated
            payload=b.replace(world.payload,sorted(edits))
            saved=source[:source.index(b'<world>\0')]+b.pack(world,payload)
            report=dict(base_sha256=c.sha(base),saved_sha256=c.sha(saved),
                original_entities_preserved=self.profile.live_entities,
                original_controllers_preserved=39,appended_controllers=0,added_actors=0,added_items=0,
                remaining_triggers_preserved=self.remaining_triggers,
                native_saved_owners_preserved=not self.native_import,
                captured_import_owners_restored=self.native_import,
                cleared_native_session_claims=[dict(payload_offset=at,before=value,after=0)
                                              for at,value in self.native_claims],
                limits=('Attested native Bunker import: only assigned owner words and two native '
                        'participant claims adapted. 'if self.native_import else
                        'Native co-op Bunker preparation; only two native participant claims cleared. ')+
                       'Actual cold-load/rejoin and broader character/campaign fidelity require native tests.')
            if aboard:                      # absent without a vehicle, so those reports stay as they were
                report['aboard_positions_normalized']=aboard
        else:
            base,saved,report=b.build_bytes(self.native_files[self.home],home_original,
                mp22,profile=self.profile,ownership=self.ownership,generations=self.generations,
                remaining_triggers=self.remaining_triggers,roster=self.roster,layout=layout)
            # The same aboard rule as the co-op Load above: a captured arrival keeps a passenger's position from the
            # previous map (native: an encounter, then the Bunker), and the two stagings must agree.
            world=b.native.saved_world(saved)
            seated,aboard=aboard_positions(world)
            if seated:
                saved=saved[:saved.index(b'<world>\0')]+b.pack(world,b.replace(world.payload,sorted(seated)))
                report=dict(report,saved_sha256=c.sha(saved),aboard_positions_normalized=aboard)
        # defects of the shipped Bunker scripts; absent from the report when there is nothing to correct
        saved,authoring=authoring_fixes.apply_saved(saved,self.home.removesuffix('.sav'),fresh=False)
        if authoring['applied']:
            report=dict(report,saved_sha256=c.sha(saved),authoring_fixes=authoring)
        # shipped Bunker Delta and Epsilon defects; a co-op World that was saved (``native_claims``) keeps a sleeper that play has moved
        saved,authoring=m1015_fixes.apply_saved(saved,self.home.removesuffix('.sav'),fresh=not self.native_claims)
        if authoring['applied'] or authoring.get('kept'):report=dict(report,saved_sha256=c.sha(saved),m1015_fixes=authoring)
        if selectable_host:
            base=selectable_base(base)
            report=dict(report,base_sha256=c.sha(base),lobby_host_label='Host')
        # Carry every authentic predecessor, not only the active CAM/World pair.
        files={layout.base_name:base}
        if layout is not b.ALPHA:
            lobby,_=b.base_bytes(bunker_original(original_base,b.ALPHA))
            files[b.ALPHA.base_name]=selectable_base(lobby) if selectable_host else lobby
        files.update({'user/alpha02-continuation/'+name:raw
                      for name,raw in self.native_files.items()})
        files['user/alpha02-continuation/'+self.home]=saved
        return files,dict(self.report,adaptation=report,
                         files={name:dict(bytes=len(raw),sha256=c.sha(raw))
                                for name,raw in files.items()})


SEATS=('driver','gunner',*(f'seat{i}'for i in range(7)))
HANDLE=12                    # the stored field kind of an entity handle
FRAME=13                     # and of an entity's rotation-and-position frame


def aboard_positions(world):
    """Edits putting every soldier aboard a vehicle at that vehicle's position, and their report rows.

    A soldier who boards keeps the position saved before, here one on the previous map, while the game takes the camera
    and view origin from a selected soldier's saved position when a Bunker starts: the play area stayed black (native).
    The stock game itself later saves a driver at the vehicle's position.
    """
    entities=b.native.entity_file(world);edits=[];rows=[]
    def named(field):
        # an entity handle: the stored field kind, then the slot and generation of a live entity
        if field is None or field.kind!=HANDLE or len(field.raw)!=4:return None
        slot,generation=struct.unpack('<2H',field.raw)
        node=entities.slots.get(slot)
        return node if node is not None and node.table and node.generation==generation else None
    def empty(field):return field is None or field.kind==HANDLE and field.raw==bytes(4)
    for node in entities.slots.values():
        # both directions: whoever a party vehicle seats must name that vehicle
        if not node.table or entities.classes[node.kind]!='Vehicle'or c.owner_of(node.table.fields)not in(1,38):continue
        for seat in SEATS:
            field=node.table.fields.get(seat)
            if empty(field):continue
            occupant=named(field)
            if (occupant is None or entities.classes[occupant.kind]!='Actor'
                    or named(occupant.table.fields.get('Vehicle'))is not node):
                raise ValueError('Vehicle occupant back-link differs')
    for node in entities.slots.values():
        if not node.table or entities.classes[node.kind]!='Actor':continue
        fields=node.table.fields;handle=fields.get('Vehicle')
        if empty(handle)or c.owner_of(fields)not in(1,38):continue
        vehicle=named(handle)
        if (vehicle is None or entities.classes[vehicle.kind]!='Vehicle'
                or sum(named(vehicle.table.fields.get(seat))is node for seat in SEATS)!=1):
            raise ValueError('Vehicle occupant back-link differs')
        frame,carrier=fields.get('frame'),vehicle.table.fields.get('frame')
        if (frame is None or carrier is None or frame.kind!=FRAME or carrier.kind!=FRAME
                or len(frame.raw)!=48 or len(carrier.raw)!=48
                or not all(map(math.isfinite,struct.unpack('<3f',carrier.raw[36:])))):
            raise ValueError('Vehicle occupant position differs')
        if frame.raw[36:]==carrier.raw[36:]:continue
        edits.append((frame.offset+36,frame.offset+48,carrier.raw[36:]))
        rows.append(dict(actor_slot=node.index,vehicle_slot=vehicle.index,
                         before=list(struct.unpack('<3f',frame.raw[36:])),after=list(struct.unpack('<3f',carrier.raw[36:]))))
    return edits,rows


def selectable_import(raw, prepared, original_base, mp22):
    """Make the qualified Bunker arrival cold-loadable with its embedded owners."""
    if not prepared.native_import or not prepared.roster or prepared.report['package_sha256']!=c.sha(raw):
        raise ValueError('Exact qualified native Bunker arrival required')
    staged,_=prepared.build(original_base,mp22,selectable_host=True)
    name=prepared.home
    adapted=staged['user/alpha02-continuation/'+name]
    world=b.native.saved_world(adapted)
    # Keep the native outer and World headers, using compact zlib framing for
    # this one fully qualified member. The reader verifies the decoded bytes.
    prefix=adapted[:adapted.index(b'<world>\0')]
    size=len(world.payload)
    compact=prefix+world.header[:-8]+struct.pack('<II',size,size)+zlib.compress(world.payload)
    selectable=replace_save_member(raw,name,compact)
    _,validated=prepare_embedded(selectable,roster=True)
    rebuilt,_=validated.build(original_base,mp22,selectable_host=True)
    if (validated.native_files!=(dict(prepared.native_files)|{name:compact})
            or rebuilt!=staged or validated.report['actors']!=prepared.report['actors']):
        raise ValueError('Selectable Bunker differs from the qualified native arrival')
    return selectable


def replace_save_member(raw,name,replacement):
    """Splice one member of a previously verified native full-save package."""
    if type(replacement) is not bytes or not 0<len(replacement)<=c.m.LIMIT:
        raise ValueError('Bounded native replacement member required')
    reader=b.m.Reader(raw,raw.index(q.PACKAGE)+len(q.PACKAGE))
    for _ in range(reader.uint()):
        path=b.text(reader)
        length_at=reader.offset
        reader.take(reader.uint())
        if path==PREFIX+name:
            return raw[:length_at]+struct.pack('<I',len(replacement))+replacement+raw[reader.offset:]
    raise ValueError('Exact native save member required')


def selectable_base(raw):
    """Expose the original host slot in native MP UI, without changing World.

    Native predicate484d50 hides Player1 when its header name is the reserved
    SP placeholder Human. This is lobby metadata, not the Actor's name or state.
    Historical fixtures retain their exact bytes unless this is explicitly used.
    """
    before=b.m.parse(raw);vectors,at,mode,maximum=b.coop.team._mph(before.payload)
    rows=[[value for _,value in row]for row in vectors]
    if rows[2:]!=[['Human','Guest'],[1,38],[1,8],[0,0]] or (mode,maximum)!=(2,2):
        raise ValueError('Original adapted two-controller Bunker header required')
    rows[2][0]='Host';prefix=before.payload[:8]
    for index,row in enumerate(rows):
        prefix+=struct.pack('<I',len(row))+b''.join(
            b.string(value)if index in (0,2)else struct.pack('<I',value)for value in row)
    return b.pack(before,prefix+struct.pack('<II',mode,maximum)+before.payload[at+8:])


def _authored_special(name):
    return c.special_cache_code(name) is not None


def before_first_bunker(files):
    """V1.2: the campaign of the story Mission 1 between its ending and the first Bunker arrival.

    No Bunker cache is held, and the campaign itself says that none was ever entered: Mission 1 is the only completed
    mission, no Bunker is marked entered and Bunker Alpha's location is still its original map.  A campaign that has or
    had a Bunker fails at least one of these, so a lost or dropped cache is refused as before.
    """
    if any(is_bunker(name) for name in files) or 'save.cam' not in files:
        return False
    cam = files['save.cam']
    at = cam.find(c.VAR_HEADER)
    if not cam.startswith(c.CAM_HEADER) or at < 0 or cam.find(c.VAR_HEADER, at + 1) >= 0:
        return False
    try:
        r = b.m.Reader(cam, at + len(c.VAR_HEADER))
        count = r.uint()
        if not 1 <= count <= 4096:
            return False
        keys = [b.text(r) for _ in range(count)]
        if len(set(keys)) != count or r.uint() != count:
            return False
        variables = dict(zip(keys, [b.text(r) for _ in range(count)]))
    except (ValueError, IndexError, struct.error, UnicodeError):
        return False
    completed = {key for key, value in variables.items()
                 if re.fullmatch(r'CVAR_M[0-9]{2}_COMPLETE', key) and value != 'FALSE'}
    return (completed == {'CVAR_M01_COMPLETE'} and variables['CVAR_M01_COMPLETE'] == 'TRUE'
            and all(value == 'FALSE' for key, value in variables.items()
                    if re.fullmatch(r'CVAR_B[0-9]{2}_ENTERED', key))
            and b'campaigns/missions/core/bunker01.mis' in cam
            and b'user/$$current$$/bunker01.sav' not in cam)


def members(raw, *, encounter=False, authored_special=None, first_mission=False, world_map=False):
    """Read the existing full-save container, retaining its opaque native header."""
    if (any(type(flag)is not bool for flag in (first_mission,encounter,world_map))
            or authored_special is not None and (encounter or not _authored_special(authored_special))
            or (first_mission or world_map) and (encounter or authored_special is not None)
            or first_mission and world_map):
        raise ValueError('Explicit native campaign package mode required')
    if (not isinstance(raw,bytes) or not 0<len(raw)<=c.m.LIMIT
            or not raw.startswith(b'<saveh>\x002\0') or raw.count(q.PACKAGE)!=1):
        raise ValueError('One bounded native full campaign package required')
    r=b.m.Reader(raw,raw.index(q.PACKAGE)+len(q.PACKAGE));count=r.uint()
    active_extra='random.sav' if encounter else authored_special
    extra_count=int(active_extra is not None)
    # V1.2: a World Map or encounter package of the first journey holds no Bunker yet (``before_first_bunker``).
    minimum=2 if world_map or active_extra is not None else 3
    # A campaign that has visited an authored encounter carries its cache Worlds in every later package.
    allows_authored=not first_mission
    capacity=len(c.SPECIAL_LOCATION_NAMES)+int(encounter) if allows_authored else extra_count
    if first_mission:
        if count!=2:
            raise ValueError('Exactly the first mission and its campaign required')
        supported=('save.cam','mission01.sav')
    elif not minimum+extra_count<=count<=1+len(BUNKER_CACHES)+len(WORLDS)+capacity:
        raise ValueError('Bunker and first-three cached worlds required')
    else:
        supported=('save.cam',)+BUNKER_CACHES+WORLDS
    if encounter:supported+=('random.sav',)
    files={}
    cache_codes=set()
    for _ in range(count):
        path=b.text(r)
        if not path.startswith(PREFIX):raise ValueError('Native current-folder member required')
        name=path[len(PREFIX):];size=r.uint()
        if name not in supported:
            code=c.special_cache_code(name) if allows_authored else None
            if code is None or code in cache_codes:
                raise ValueError('Unique bounded first-three campaign member required')
            cache_codes.add(code)
        if (name in files
                or not 0<size<=c.m.LIMIT):
            raise ValueError('Unique bounded first-three campaign member required')
        files[name]=r.take(size)
    if r.offset!=len(raw):raise ValueError('Native package trailing data')
    for name in files:
        # A World written by V1 while a destroyed vehicle was on the map is corrected in this copy only.
        if name!='save.cam':files[name]=free_list.mend(name,files[name])
    if first_mission:
        if set(files)!=set(supported):
            raise ValueError('Exact original first-mission package required')
        return files
    first_journey=(world_map or active_extra is not None) and before_first_bunker(files)
    if (not {'save.cam','mission01.sav'}<=set(files) or 'bunker01.sav' not in files and not first_journey
            or not predecessor_worlds_present(files) or active_extra is not None and active_extra not in files):
        raise ValueError('Contiguous native predecessor worlds required')
    return files


def predecessor_worlds_present(files):
    """Every retained story cache has the caches of the missions that open it (original prerequisite graph).

    For Missions 1 to 3 this is the accepted contiguity rule; Macomb and Peoria may each be present without the other.
    """
    return all(progression.BY_COMPLETION[name].cache in files
               for mission in progression.MISSIONS if mission.cache in files
               for name in mission.requires)


def authored_history(files, active_cache=None):
    """Validate every retained authored cache World of a package: original path, party-free.

    Returns ``{cache name: sha256}`` (empty for a campaign that has visited no authored encounter). The matching
    CAM location records are checked by ``campaign_prefix`` against the same member names.
    """
    if not any(_authored_special(name) for name in files):
        return {}
    from tools.mission_random_encounter_continuation import _authored_history
    return _authored_history(files, active_cache)


def unique_object(pairs):
    result={}
    for key,value in pairs:
        if key in result:raise ValueError('Duplicate saved-ownership JSON key')
        result[key]=value
    return result


def story_numbers():
    """Mission numbers of the admitted later stories."""
    from tools import campaign_story_roster as story_roster
    return tuple(s.number for s in story_roster.admitted())


def story_worlds():
    """Active caches of the admitted later stories."""
    from tools import campaign_story_roster as story_roster
    return tuple(s.cache for s in story_roster.admitted())


def first_story(raw):
    """The Mission 1 descriptor (V1.2) when ``raw`` is a running Mission 1 that goes the story way, else None.

    Told by what the package holds (the campaign and this one World) and the World's base map, never by its path alone:
    the original map (New Campaign's start World) or the story's lobby map (a later co-op save).  Campaigns started on the
    old co-op maps (``BrahminWood``) keep their own route.
    """
    try:files=members(raw,first_mission=True)
    except ValueError:return None
    from tools import campaign_mission1_roster as first
    mission=first.mission()
    if b.text(b.m.Reader(b.native.saved_world(files[mission.world]).payload))not in(mission.original_path,mission.base_name):
        return None
    return mission


def first_entered_again(raw):
    """V1.2: ``raw`` is a campaign that holds Bunker Alpha, so a Mission 1 World in it is entered again, not its first run."""
    try:files=members(raw)
    except ValueError:return False
    return ALPHA_CACHE in files


def tactical_adapter(active):
    """(shared module, mission) preparing an active tactical story World, else None."""
    from tools import campaign_freeport_roster as shared
    if active=='mission01.sav':       # only ``active_world`` names it, and only for a package ``first_story`` accepts
        from tools import campaign_mission1_roster as first
        return shared,first.mission()
    if active=='mission02.sav':
        return shared,shared.FREEPORT
    if active=='mission03.sav':
        from tools import campaign_rockfalls_roster
        return shared,campaign_rockfalls_roster.ROCKFALLS
    from tools import campaign_story_roster as story_roster
    story=story_roster.of_cache(active)
    return None if story is None else (shared,story_roster.mission(story.stem))


def active_world(raw):
    """Select an admitted Bunker or an original M2/M3 native CAM context."""
    first=first_story(raw)
    if first is not None:return first.world
    files=members(raw);cam=files['save.cam']
    if not cam.startswith(c.CAM_HEADER):raise ValueError('Native campaign21 required')
    r=b.m.Reader(cam,len(c.CAM_HEADER))
    if r.take(1)!=b'\1' or b.text(r)!='campaigns/bos.cam' or (r.uint(),r.uint())!=(65,34):
        raise ValueError('Original Brotherhood campaign required')
    r.take(65*34*4);current=b.text(r)
    # V1.2: Mission 1 entered again from a later campaign (a story campaign only; old campaigns keep the refusal).
    if current==PREFIX+'mission01.sav'and ALPHA_CACHE in files and c.story_campaign(cam):
        return 'mission01.sav'
    if current not in tuple(PREFIX+n for n in BUNKER_CACHES+('mission02.sav','mission03.sav')+story_worlds()):
        raise ValueError('Supported active native checkpoint required')
    name=current[len(PREFIX):]
    if is_bunker(name) and name not in files:
        raise ValueError('Active Bunker World required')
    return name


def campaign_prefix(cam,files,*,active='bunker01.sav',returned_encounter=False,recovery_fields=False):
    """Validate known native frames; the native loader must check the opaque tail."""
    authored_special=_authored_special(active) and active in files
    first_mission=active=='mission01.sav'
    world_map=active==''
    if (active not in BUNKER_CACHES+('mission01.sav', 'random.sav', '') and not authored_special
            or type(returned_encounter) is not bool or type(recovery_fields) is not bool
            or recovery_fields and not returned_encounter or world_map and not recovery_fields
            or returned_encounter and active in BUNKER_CACHES+('mission01.sav',)):
        raise ValueError('Explicit original campaign or encounter cache required')
    if first_mission and set(files)!={'save.cam','mission01.sav'}:
        raise ValueError('Exact original first-mission campaign history required')
    if not cam.startswith(c.CAM_HEADER):raise ValueError('Native campaign21 required')
    r=b.m.Reader(cam,len(c.CAM_HEADER))
    if r.take(1)!=b'\1' or b.text(r)!='campaigns/bos.cam' or (r.uint(),r.uint())!=(65,34):
        raise ValueError('Original Brotherhood campaign required')
    grid=r.take(65*34*4)
    if b.text(r)!=('' if world_map else PREFIX+active):
        raise ValueError('Save must match the original active World or empty map path')
    r.uint();r.take(8)
    party_start=r.offset
    party_count=r.uint()
    vehicles=[]
    if returned_encounter:
        if not 1<=party_count<=c.MAX_PARTY_RECORDS:raise ValueError('Native returned encounter requires a living portable party')
        party=c.portable_party(r,party_count,roster=True,vehicles=vehicles)
        if not 1<=len(party)<=c.MAX_SOLDIERS:raise ValueError('Native returned encounter requires a living portable party')
    elif party_count!=0:
        # Beside an active World the list may only hold empty vehicles (a core map does not admit the squad's vehicle).
        if party_count>c.MAX_PARTY_RECORDS or c.portable_party(r,party_count,roster=True,vehicles=vehicles):
            raise ValueError('Active World must not also contain portable party duplicates')
    variables_start=r.offset
    if r.take(len(c.VAR_HEADER))!=c.VAR_HEADER:raise ValueError('Native campaign variables required')
    count=r.uint()
    if not 1<=count<=4096:raise ValueError('Bounded native campaign variables required')
    keys=[b.text(r)for _ in range(count)]
    if len(set(keys))!=count or r.uint()!=count:raise ValueError('Native campaign variable vectors differ')
    variables=dict(zip(keys,[b.text(r)for _ in range(count)]))
    if first_mission and (variables.get('CVAR_B01_ENTERED')!='FALSE'
            or any(value!='FALSE' for key,value in variables.items()
                   if re.fullmatch(r'CVAR_(?:M[0-9]{2}_COMPLETE|B[0-9]{2}_ENTERED)',key))):
        raise ValueError('A first-mission save requires pre-Bunker campaign progress')
    done=progression.check_progression(variables,files)
    variables_end=r.offset
    world_map_floats=r.take(16)
    locations_start=r.offset
    caches=tuple(name for name in files if _authored_special(name))
    tables,specials=c.campaign_locations(r,cached_specials=caches)
    locations={}
    for location in tables:
        fields=location.fields;field=fields.get('MissionFile')
        if (field is None or field.kind!=25 or len(field.raw)<4
                or struct.unpack_from('<I',field.raw)[0]!=len(field.raw)-4):
            raise ValueError('Native location filename frame required')
        path=field.raw[4:].decode('ascii')
        match=re.fullmatch(r'(campaigns/missions/core/|user/\$\$current\$\$/)((?:mission|bunker)[0-9]{2})\.(mis|sav)',path)
        if not match:raise ValueError('Original native core location path required')
        directory,stem,extension=match.groups()
        if stem in locations:raise ValueError('Duplicate native core location')
        expected=(PREFIX+stem+'.sav')if stem+'.sav'in files else'campaigns/missions/core/'+stem+'.mis'
        if path!=expected:raise ValueError('Native location does not match retained World cache')
        if directory==PREFIX and ('State'not in fields or fields['State'].string()!='Visited'):
            raise ValueError('Cached original location must be visited')
        locations[stem]=path
        # once a later story is in the campaign, each path must also sit on its own original marker
        if any(int(key[-2:])>3 and key+'.sav'in files for key in done)and not progression.own_marker(stem,fields):
            raise ValueError('Retained story World without its completion and location')
    if not {'mission01','mission02','mission03','bunker01',
            *(name[:-4] for name in retained_bunkers(files))}<=set(locations):
        raise ValueError('Original first-three/Bunker locations required')
    for stem,value in done.items():
        if int(stem[-2:])>3 and stem+'.sav'in files:      # a later story's cache: completed, and bound to its location
            if not value or stem not in locations:
                raise ValueError('Retained story World without its completion and location')
    if r.offset>=len(cam):raise ValueError('Native campaign tail is missing')
    report=dict(parsed_prefix_bytes=r.offset,total_bytes=len(cam),opaque_tail_validated=False,
                core_locations=len(locations),completion={f'M{i}':variables[f'CVAR_M{i:02d}_COMPLETE']for i in range(1,4)})
    if CAMPAIGN_DIFFICULTY_VARIABLE in variables:
        report['game_difficulty']=saved_difficulty(variables)
    later=[int(stem[-2:])for stem,value in done.items()if value and int(stem[-2:])>3]
    if later:                                       # absent for Missions 1-3, so their reports are unchanged
        report['stories']=later
    if returned_encounter:
        report['party']=party
    if vehicles:
        report['vehicles']=vehicles
    if recovery_fields:
        coordinates=struct.unpack('<4f',world_map_floats)
        if not all(map(math.isfinite,coordinates)):
            raise ValueError('Finite original world-map coordinates required')
        # Finite is not enough (Sol, 04b14da6: 1e20 was accepted and the native encounter selector turns the party position into tile
        # indices): the party must lie inside the native 65x34 grid of 75-unit tiles and the view origin near it.  Movement between a return
        # export and a later map write stays allowed; only impossible positions are refused.
        view_x,view_y,party_x,party_y=coordinates
        width,height,margin=65*75,34*75,1000
        if not (0<=party_x<width and 0<=party_y<height
                and -margin<=view_x<=width+margin and -margin<=view_y<=height+margin):
            raise ValueError('Original world-map coordinates inside the native grid required')
        report['recovery_fields']=dict(discovery_grid_sha256=c.sha(grid),
            portable_party_sha256=c.sha(cam[party_start:variables_start]),
            # Only the campaign variables are an identity. The 16 bytes after them are the live world-map view and
            # party position: the original map keeps travelling after an encounter returns, so a native map write
            # taken ~1 s after the return legitimately differs there (the Nov 23 playtest desync). They are kept
            # finite and bounded, reported in world_map_xy, and excluded from the conservation comparison.
            variables_sha256=c.sha(cam[variables_start:variables_end]),
            locations_sha256=c.sha(cam[locations_start:r.offset]),world_map_xy=coordinates[2:])
    if specials:
        report['special_locations']=specials
    return report


def latest_mission(report):
    """The newest completed mission of a campaign prefix report."""
    return max([i for i in range(1,4)if report['completion'][f'M{i}']=='TRUE']+list(report.get('stories',())))


def prepare(raw,ownership,*,roster=False,native_import=False):
    """Bind explicit saved ownership to this CAM, World and current full IDs.

    Native SP intermissions normalize portable ownership to host1. A bound
    ownership record is mandatory; never silently restore a default2/1 split.
    Caller must obtain that record from the host save/checkpoint lifecycle.
    """
    if type(roster)is not bool:raise ValueError('Explicit saved-roster admission required')
    if type(native_import)is not bool or native_import and not roster:
        raise ValueError('Explicit captured roster import required')
    tactical=tactical_adapter(active_world(raw))if roster else None
    if tactical:
        if native_import:raise ValueError('Captured native import is a Bunker-only lease')
        shared,mission=tactical
        return shared.prepare(raw,ownership,mission=mission)
    home=active_world(raw) if roster else ALPHA_CACHE
    layout=layout_of(home)
    files=members(raw);cam=files['save.cam'];saved=files[home]
    for name in files:
        if name in WORLDS:
            # Finished mission caches must be complete native worlds with their
            # portable originals exported, rather than duplicated active roots.
            c.tactical(files[name],roster=roster)
    check_retained_bunkers(files,home)
    campaign=campaign_prefix(cam,files,active=home)
    authored_history(files)
    world=b.native.saved_world(saved);r=b.m.Reader(world.payload)
    base_path=b.text(r)
    if world.version!='70' or base_path not in (layout.source_path,layout.base_name):
        raise ValueError('Original or native co-op Bunker World70 required')
    entities=b.native.entity_file(world)
    start,count,multiplayer,players,end=bunker_records(world,entities,layout,base_path)
    complete_world(world,entities,layout)
    if not isinstance(ownership,bytes) or not 0<len(ownership)<=65536:
        raise ValueError('Bounded CAM/World ownership record required')
    record=json.loads(ownership,object_pairs_hook=unique_object)
    if (not isinstance(record,dict) or record.get('schema')!='fot-coop-ownership-2'
            or record.get('checkpoint_campaign_sha256')!=c.sha(cam)
            or record.get('checkpoint_world_sha256')!=c.sha(saved)):
        raise ValueError('Ownership must bind this exact native CAM and World')
    rows=record.get('actors')
    proof=record.get('native_import')
    if native_import:
        # A genuine SP return can load either the original18-controller cache
        # or the adapted39-controller cache. Both need a source proof and the
        # canonical owner1 roots checked below.
        if not isinstance(proof, dict):
            raise ValueError('Explicit captured Bunker provenance required')
        common = {'schema', 'completed_mission', 'completed_world_sha256'}
        schema = proof.get('schema')
        if schema == 'fot-coop-bunker-import-1':
            valid = (set(proof) == common | {'checkpoint_id'}
                     and isinstance(proof['checkpoint_id'], str)
                     and re.fullmatch(r'auto-[0-9a-f]{64}', proof['checkpoint_id']))
            milestones = (1, 2, 3, *story_numbers())
        elif schema == 'fot-coop-encounter-bunker-import-1':
            valid = (set(proof) == common | {'departure_id', 'export_sha256'}
                     and isinstance(proof['departure_id'], str)
                     and re.fullmatch(r'depart-[0-9a-f]{64}\.json', proof['departure_id'])
                     and isinstance(proof['export_sha256'], str)
                     and re.fullmatch(r'[0-9a-f]{64}', proof['export_sha256']))
            milestones = (1, 2, 3, *story_numbers())
        else:
            valid = False
            milestones = ()
        if not valid or type(proof['completed_mission']) is not int or proof['completed_mission'] not in milestones:
            raise ValueError('Exact captured Bunker provenance required')
        completed=proof['completed_mission']
        # The completed missions are a set closed under the original prerequisites.  Up to Mission 3 it is 1..completed; after
        # it the later stories may have been completed in either order, so ``completed`` only has to be one of them; that may
        # be Rock Falls, entered again late in the campaign.
        done={i for i in (1,2,3)if campaign['completion'][f'M{i}']=='TRUE'}|set(campaign.get('stories',()))
        if (proof['completed_world_sha256']!=c.sha(files.get(f'mission{completed:02d}.sav',b''))
                or completed not in done or not progression.closed(done)
                # Release V1: Rock Falls (3) entered again after later stories is also a completion to return from
                # V1.2: and Mission 2, entered again after Rock Falls
                or completed<3 and done!=set(range(1,completed+1))and not(completed==2 and {1,2,3}<=done)
                and not(completed==1 and 1 in done and ALPHA_CACHE in files)
                or completed==3 and not {1,2,3}<=done
                or set(files)-{name for name in files if _authored_special(name)}
                !={'save.cam',ALPHA_CACHE,home,*retained_bunkers(files),
                   *(f'mission{i:02d}.sav'for i in done)}):
            raise ValueError('Exact completed-mission captured Bunker provenance required')
    elif proof is not None:
        raise ValueError('Native import metadata requires explicit caller authority')
    if roster:
        return prepare_roster(raw,ownership,files,campaign,world,entities,players,start,end,count,
                              remaining_rows=rows,native_import=native_import,home=home)
    if not isinstance(rows,list) or len(rows)!=3 or any(not isinstance(a,dict)for a in rows):
        raise ValueError('This first Load admission requires original three')
    if any(type(a.get('internal_key'))is not str for a in rows):
        raise ValueError('Original ownership keys must be strings')
    assignments={a['internal_key']:a for a in rows}
    if set(assignments)!=set(KEYS):raise ValueError('Distinct original-three ownership keys required')
    owners=[assignments[key].get('owner')for key in KEYS]
    if (any(type(owner)is not int or owner not in (1,38)for owner in owners)
            or owners[0]!=1 or 38 not in owners):
        raise ValueError('This admission requires host Mick and nonempty guest roster')
    actual={};controlled=[]
    for node in entities.slots.values():
        if not node.table or entities.classes[node.kind]!='Actor':continue
        fields=node.table.fields;key=fields['Display Name'].string()
        if c.owner_of(fields) in (1,38):controlled.append(node.index)
        if key not in KEYS:continue
        if key in actual:raise ValueError('Duplicate original soldier in native World')
        actual[key]=node
    if set(actual)!=set(KEYS) or set(controlled)!={n.index for n in actual.values()}:
        raise ValueError('Exactly the original active three required')
    actors=[];generations=[]
    for name,key,template,owner in zip(NAMES,KEYS,TEMPLATES,owners):
        node=actual[key];fields=node.table.fields;ident=node.index<<16|node.generation
        wanted=assignments[key].get('native_full_id')
        if (type(wanted)is not int or wanted!=ident or not 0<ident<=0xffffffff
                or fields['Player Index'].integer()!=(owner if multiplayer else 1)
                or fields['EntPath'].string()!=template):
            raise ValueError('Saved original actor full ID/template/portable owner differs')
        actors.append((name,key,node.index,owner,fields['Player Index'].offset))
        generations.append(node.generation)
    # Translate already validated saved-role metadata to the existing adapter's
    # binding format; no character or campaign state is synthesized.
    legacy=c.encoded(dict(schema='fot-coop-ownership-1',campaign_sha256=c.sha(cam),
        source_actor_keys_and_assignments=[dict(internal_key=key,
            source_native_full_id=a['native_full_id'],pre_terminal_owner=a['owner'],
            human_role='guest'if a['owner']==38 else'host')for key,a in assignments.items()]))
    spec=b.f.Checkpoint('bunker-load-'+c.sha(saved)[:16],c.sha(saved),c.sha(cam),
        entities.live,start,end,players[1]['claimed_at'],tuple(actors),c.sha(legacy),c.sha(cam))
    if world.payload.count(b.MANAGER)!=1:raise ValueError('One native TriggerManager required')
    at=world.payload.index(b.MANAGER)+len(b.MANAGER)
    remaining=struct.unpack_from('<I',world.payload,at)[0]
    if not 1<=remaining<=128:raise ValueError('Bounded Bunker remaining triggers required')
    return Prepared(spec,tuple(generations),remaining,legacy,MappingProxyType(files),
        dict(package_sha256=c.sha(raw),campaign_sha256=c.sha(cam),world_sha256=c.sha(saved),
             campaign_prefix=campaign,
             ownership_sha256=c.sha(ownership),actors=[dict(internal_key=key,
                 native_full_id=actual[key].index<<16|actual[key].generation,
                 owner=assignments[key]['owner'])for key in KEYS],
             native_members={name:dict(bytes=len(value),sha256=c.sha(value))
                             for name,value in files.items()},
             saved_controller_count=count,ownership_source='native World'if multiplayer else'bound SP metadata',
             limits='Preparation only; original three Bunker. Native co-op owners preserved; '
                    'no max6 or cold-load/rejoin acceptance.'),
        tuple((players[i]['claimed_at'],players[i]['claimed'])for i in (1,38))if multiplayer else())


def embedded_ownership(raw,*,roster=False):
    """Derive existing binding bytes from a genuine native co-op saved World.

    This creates no file/database. SP intermissions normalize owners and MUST
    still supply their explicit bound record. Native co-op owners are canonical.
    Full prepare validation follows before these bytes may be used or delivered.
    """
    return prepare_embedded(raw,roster=roster)[0]


def prepare_embedded(raw,*,roster=False):
    """Return the exact embedded ownership bytes and their full validation."""
    active=active_world(raw) if roster else ALPHA_CACHE
    tactical=tactical_adapter(active)
    if tactical:
        shared,mission=tactical
        return shared.prepare_embedded(raw,mission=mission)
    files=members(raw);world=b.native.saved_world(files[active])
    if b.text(b.m.Reader(world.payload))!=layout_of(active).base_name:
        raise ValueError('SP save requires its existing bound ownership record')
    entities=b.native.entity_file(world);rows=[]
    for node in entities.slots.values():
        if not node.table or entities.classes[node.kind]!='Actor':continue
        fields=node.table.fields;key=fields['Display Name'].string()
        owner=c.owner_of(fields)
        if (owner in (1,38))if roster else(key in KEYS):
            row=dict(internal_key=key,native_full_id=node.index<<16|node.generation,owner=owner)
            if roster:row['native_template']=fields['EntPath'].string()
            rows.append(row)
    owners=c.encoded(dict(schema='fot-coop-ownership-2',
        checkpoint_campaign_sha256=c.sha(files['save.cam']),
        checkpoint_world_sha256=c.sha(files[active]),actors=rows))
    return owners,prepare(raw,owners,roster=roster)


def prepare_roster(raw,ownership,files,campaign,world,entities,players,start,end,count,*,remaining_rows,native_import=False,
                   home=ALPHA_CACHE):
    """Bind current native full IDs, owners and templates; names are captions only.

    Native co-op ownership is canonical. SP metadata binds this exact World and
    the already serialized full IDs; no default split or name matching occurs.
    Dead controlled roots may persist in a native Bunker save, but at least one
    soldier must be living. Completed mission caches may retain dead corpses.
    """
    from tools.campaign_roster_format import MAX_ACTORS
    if entities.limit>8192:raise ValueError('Saved registry exceeds the native Load/cache bound')
    rows=remaining_rows
    if (not isinstance(rows,list)or not 1<=len(rows)<=MAX_ACTORS
            or any(not isinstance(row,dict)for row in rows)):
        raise ValueError('One to six saved native soldiers required')
    assignments={}
    for row in rows:
        ident,owner=row.get('native_full_id'),row.get('owner')
        if (type(ident)is not int or not 0<ident<=0xffffffff or ident in assignments
                or type(owner)is not int or owner not in (1,38)):
            raise ValueError('Distinct current full IDs and exclusive human owners required')
        assignments[ident]=row
    actual={}
    for node in entities.slots.values():
        if not node.table or entities.classes[node.kind]!='Actor':continue
        fields=node.table.fields
        if c.owner_of(fields)in(1,38):actual[node.index<<16|node.generation]=node
    if set(actual)!=set(assignments):raise ValueError('Saved ownership must cover every controlled native Actor exactly')
    for node in entities.slots.values():
        # a party vehicle travels in a human player's unit list; any other owner would be refused by the game while loading
        if node.table and entities.classes[node.kind]=='Vehicle'and'Player Index'in node.table.fields \
                and node.table.fields['Player Index'].integer()not in(1,38):
            raise ValueError('A party vehicle in a Bunker must belong to a human player')
    multiplayer=count==39;actors=[];generations=[];report_rows=[];living=0
    for ident,node in sorted(actual.items()):
        row=assignments[ident];fields=node.table.fields;owner=row['owner']
        template=fields['EntPath'].string();folded=template.casefold()
        if (not folded.startswith('entities/')or not folded.endswith('.ent')or
                any(part in ('','.','..')for part in folded.split('/'))or
                any(char in template for char in ('\\',':','\0'))):
            raise ValueError('Native entity template path required')
        if (fields['Player Index'].integer()!=(owner if multiplayer and not native_import else 1)
                or ('native_template'in row and row['native_template']!=template)):
            raise ValueError('Current saved full ID, template or owner binding differs')
        hp=c.actor_health(fields)
        living+=int(hp>0)
        # Existing descriptors retain five tuple fields. The identity field is
        # a full-ID token; labels may be duplicated or changed without rebinding.
        token=f'actor:{ident:08x}';caption=fields['Display Name'].string()
        actors.append((caption,token,node.index,owner,fields['Player Index'].offset))
        generations.append(node.generation)
        report_rows.append(dict(internal_key=token,native_full_id=ident,owner=owner,
                                native_template=template,hp=hp))
    if not living:raise ValueError('A saved squad needs at least one living soldier')
    legacy=c.encoded(dict(schema='fot-coop-ownership-1',campaign_sha256=c.sha(files['save.cam']),
        source_actor_keys_and_assignments=[dict(internal_key=row['internal_key'],
            source_native_full_id=row['native_full_id'],native_template=row['native_template'],
            pre_terminal_owner=row['owner'],human_role='guest'if row['owner']==38 else'host')for row in report_rows]))
    spec=b.f.Checkpoint('bunker-roster-'+c.sha(files[home])[:16],
        c.sha(files[home]),c.sha(files['save.cam']),entities.live,start,end,
        players[1]['claimed_at'],tuple(actors),c.sha(legacy),c.sha(files['save.cam']))
    if world.payload.count(b.MANAGER)!=1:raise ValueError('One native TriggerManager required')
    remaining=struct.unpack_from('<I',world.payload,world.payload.index(b.MANAGER)+len(b.MANAGER))[0]
    if not 1<=remaining<=128:raise ValueError('Bounded Bunker remaining triggers required')
    # Only a later Bunker names itself: an Alpha preparation report is exactly as before.
    later={} if home==ALPHA_CACHE else dict(bunker_home=home)
    return Prepared(spec,tuple(generations),remaining,legacy,MappingProxyType(files),
        dict(**later,package_sha256=c.sha(raw),campaign_sha256=c.sha(files['save.cam']),
             world_sha256=c.sha(files[home]),campaign_prefix=campaign,
             ownership_sha256=c.sha(ownership),actors=report_rows,living_soldiers=living,
             native_members={name:dict(bytes=len(value),sha256=c.sha(value))for name,value in files.items()},
             saved_controller_count=count,ownership_source=('captured native import'if native_import else
                 'native World'if multiplayer else'bound SP metadata'),
             limits='Current-ID one-to-six Bunker preparation; native expanded/survivor/empty-owner tests remain required.'),
        tuple((players[i]['claimed_at'],players[i]['claimed'])for i in(1,38))if multiplayer else(),True,native_import,home)
