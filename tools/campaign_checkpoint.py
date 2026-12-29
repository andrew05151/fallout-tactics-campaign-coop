"""Private host-owned automatic checkpoints from successful native M1 exports.

Files are copied unchanged, verified, and published as immutable directories.
Only the separate latest-automatic pointer is replaced. No manual save is read
as a destination, no game memory is written, and no native save is synthesized.
Windows flushes file contents and uses the same immutable publication/readback
rules, but cannot fsync directory metadata through Python's CRT descriptors.
Directory-entry durability after power loss is therefore weaker on Windows.
"""
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import struct
import tempfile

from tools import mission_original_squad as native
from tools import mission_preservation as m
from tools import campaign_roster_format as layout
from tools.campaign_roster_format import (ALPHA31_HOTFIX2_IMAGE_SHA, ALPHA31_HOTFIX3_PRIOR_IMAGES, ALPHA3_COLD_MAP_IMAGE_SHA, ALPHA31_CURTAIN_IMAGE_SHA, ALPHA31_AUTHORED_IMAGE_SHA, ALPHA31_HOTFIX1_IMAGE_SHA,
                                         ALPHA3_LOBBY_INPUT_IMAGE_SHA,
                                         ALPHA3_TACTICAL_SAVE_IMAGE_SHA,
                                         ALPHA3_WARM_BUNKER_IMAGE_SHA,
                                         ALPHA3_WARM_BUNKER_RESET_IMAGE_SHA,
                                         ALPHA3_WARM_BUNKER_V1_IMAGE_SHA,
                                         ALPHA3_WARM_COMPOSITION_SHA, CAMPAIGN_DIFFICULTY_VARIABLE,
                                         DIFFICULTY_IMAGES, saved_difficulty)
from tools.mission_freeport_continuation import text

FILES=('save.cam','mission01.sav')
# Campaign file numbers of the later stories: another completed one may sit beside the current mission, in either order.
LATER_END=27
KEYS={'CORE_prefab1':1,'CORE_rec_hm09':1,'CORE_rec_hf03':38}
MAP='user/$$current$$/mission01.sav'
FREEPORT_MAP='user/$$current$$/mission02.sav'
ROCKFALLS_MAP='user/$$current$$/mission03.sav'
STORY_VARIABLE='FOTCOOP_STORY_MISSION1'   # V1.2: written by the co-op NEW CAMPAIGN; a campaign with the story Mission 1
MISSION_ENDING_IMAGE_SHA='36e991ce2dd92942514048b759b05d26dbf54a38e7354b463c380d514bacc464'
MISSION_RESUME_IMAGE_SHA='e4ea4c3a3b9d7e9257075118eb50e252cf08cfbcfc4fbf5c8f0395280d3da872'
BUNKER_ENTRY_IMAGE_SHA='d820b8853863354ed04cbbf66ecbc3ac63a8b08fb94651d11064a5b3835ec0f3'
# Preserve the reviewed Native37 producer identity for immutable departure reads.
ROCKFALLS_ENTRY_V1_IMAGE_SHA='7246bf228c8ba61f6116d83dda0397e65412d4f0816e8170c44635a5b7fe6483'
ROCKFALLS_ENTRY_IMAGE_SHA='085cd5901bfa382d40d723342f4073577ca48b0d3907b7c9398add0f0aec82ab'
# Uninstalled development candidate; this pin is not native execution acceptance.
ROCKFALLS_ENDING_IMAGE_SHA='abbfcd4ac3b0bfbc9b8726fa4fc0d3643adbbf25ade3e8416f421c58f1f07c59'
ROCKFALLS_RETURN_IMAGE_SHA='3e4961c9b65bb2c144118b7119299da1f9eb98b1c76d6e189f27c79aed07f0f0'
# Exact combined normal alpha candidate; launcher source/native gates remain.
NORMAL_ALPHA_V1_IMAGE_SHA='71709f617f6c350c07283b1d309bbe7eee8de5ecc0fc01b11f82980dc344d8d4'
NORMAL_ALPHA_V2_IMAGE_SHA='3114dda2150f8b109fc204d89c98e060aa767f6fb909ba0c0b4dc27c153bf5ac'
NORMAL_ALPHA_V3_IMAGE_SHA='dff3b7cadd3bc3cff3f25451d5acb06e8ab0557aed5bacf42dc78ac25a8f4b21'
NORMAL_ALPHA_V4_IMAGE_SHA='b6ece11095ea9ca0dae096f39d8556efe3e74331ccde9d0ada29bbd40cc1cd0a'
NORMAL_ALPHA_V6_IMAGE_SHA='23d92674c0acffe4df939409d25f0ab0a93c8a2c3a323d0ec70f5e0c7873be57'
NORMAL_ALPHA_IMAGE_SHA='338cb40a31eeb912e4bd2ebae4d31f7f3b315dbccf7e5a2daa9f805060344fc6'
# Same native code/hooks, corrected Windows PE section envelope.
NORMAL_ALPHA_WINDOWS_IMAGE_SHA='1986ac67991176efd3195820cd22d176d1e0571711f8b4849e3e3b1d97e17e23'
# Separately versioned terminal-state human candidate.
NORMAL_ALPHA_TERMINAL_IMAGE_SHA='570fd0e7d67b9435d2b34d44951612d1a5ebce517c35409a76000b14a235a500'
# Same terminal/campaign hooks, preserving live AI deadlines on Bunker Save.
NORMAL_ALPHA_AI_DEADLINE_IMAGE_SHA='ae83e6ca70097872ba9a679d303005acfc41aa7192294f2832e15d758d18d8aa'
# Automatic first-Bunker capture candidate; native paired continuation remains pending.
NORMAL_ALPHA_M1_AUTO_IMAGE_SHA='4da9e82bc85961e8885efb1d401e3763829a9e62354b16f26174d16e8c9c6c81'
NORMAL_ALPHA_SESSION_IMAGE_SHA='8d63457a8529b26da44a79edd3c1fee327d7a07e6b086c51e82c3d9cb258ad3c'
NORMAL_ALPHA_FIDELITY_IMAGE_SHA='c090bd40394dbd65126dd521496f7d3c2a035cc85d202167a75c6b477728f803'
# Retain the preceding C090 producer identity for genuine saved departures.
NORMAL_ALPHA_RECOVERABLE_MAP_IMAGE_SHA='ff0fe6784778d3f0309e5b6bb0d71f7aa0e690408326ee9dba611904c71af266'
NORMAL_ALPHA_BUNKER_WORLD_IMAGE_SHA='37da4a41ee9186afd1368b6e904e1499474163ecfeb2ecad0933cf5007ffda0d'
NORMAL_ALPHA_JOIN_BROWSER_IMAGE_SHA='ef9e48a7a1fd64c3dd1b7a9b64630c040f4575df2e073641e8908c4a199ff496'
NORMAL_ALPHA_TRANSITION_IMAGE_SHA='c9f337a23d66dd435e84d67aededd5218b2e72ef717ac3308b0a7c52c02a8376'
NORMAL_ALPHA_FREEPORT_TERMINAL_IMAGE_SHA='aa9df0e837232d979a86f025e3500a95f863e46e21239afb1def436e6449fd3e'
NORMAL_ALPHA_ENCOUNTER_RECOVERY_IMAGE_SHA='72346b75fe82a67e17f1e8dddb34a5c9704592f91cedf9bd85e9ea30c06d565f'
NORMAL_ALPHA_TACTICAL_SAVE_TEST_IMAGE_SHA='aff2575635245b59f9bd5833164c4420411e2de9fe1ce6fb55917994d2cec457'
NORMAL_ALPHA_LOAD_PERFORMANCE_TEST_IMAGE_SHA='84614523b32379cae62f6668a8a80c2b5a8a10a990e8b0c2cf48880734f758d0'
NORMAL_ALPHA_LIVE_LOAD_PERFORMANCE_TEST_IMAGE_SHA='ec46a520c7684f533583db6f0bc42626ead7efea7339ffa091e73ed10eeb8b7b'
# These exact private images share the native encounter return receipt and
# the current Bunker template/carriage contract.
LANDSCAPE_MAP_AUTOSAVE_IMAGE_SHA='c802f0a88fa4aff94c6f95a527e7d9ecaafa8655ec47a9e694fcc24353198e40'
NATIVE_MAP_AUTOSAVE_IMAGES=(
    LANDSCAPE_MAP_AUTOSAVE_IMAGE_SHA,
    '589ad6e400a4c611ede025193beec400035668504b2535ccafda23c56ccea71f',
    ALPHA3_WARM_COMPOSITION_SHA,
    ALPHA3_TACTICAL_SAVE_IMAGE_SHA,
    ALPHA3_WARM_BUNKER_V1_IMAGE_SHA,
    ALPHA3_WARM_BUNKER_IMAGE_SHA,
    ALPHA3_WARM_BUNKER_RESET_IMAGE_SHA,
    ALPHA3_LOBBY_INPUT_IMAGE_SHA,
    ALPHA3_COLD_MAP_IMAGE_SHA,
    ALPHA31_CURTAIN_IMAGE_SHA,
    ALPHA31_AUTHORED_IMAGE_SHA,
    ALPHA31_HOTFIX2_IMAGE_SHA,
    *ALPHA31_HOTFIX3_PRIOR_IMAGES,
    ALPHA31_HOTFIX1_IMAGE_SHA,
)
ENCOUNTER_RETURN_IMAGES=(
    'dd1bc143fd1801c65aef7f1f767419fa05ff8c11900a18d6e38e4f39fbe1c89b',
    'e022b913f709405985615c63a43f75b7a4323df15d929908d1b9fcbd07a8900d',
    '0babd4f9bb804a49f53439a4f73e65c3e1903152daa45e2ab8e96cba579ac592',
    *NATIVE_MAP_AUTOSAVE_IMAGES,
)
NORMAL_ALPHA_CARRIAGE_IMAGES=(
    NORMAL_ALPHA_TRANSITION_IMAGE_SHA,NORMAL_ALPHA_FREEPORT_TERMINAL_IMAGE_SHA,
    NORMAL_ALPHA_ENCOUNTER_RECOVERY_IMAGE_SHA,NORMAL_ALPHA_TACTICAL_SAVE_TEST_IMAGE_SHA,
    NORMAL_ALPHA_LOAD_PERFORMANCE_TEST_IMAGE_SHA,
    NORMAL_ALPHA_LIVE_LOAD_PERFORMANCE_TEST_IMAGE_SHA,
    *DIFFICULTY_IMAGES,
    *ENCOUNTER_RETURN_IMAGES,
)
CAM_HEADER=b'<campaign>\x0021\0'
ENTITY_HEADER=b'<entity>\x002\0'
VAR_HEADER=b'varTableHeader\x001\0'
CORE_LOCATION_COUNT=27
# Every original authored special (T01-T04, Z01-Z27 except Z13, which the stock campaign does not ship): the discovered special rows a
# campaign FILE may carry.  Deliberately wider than what the Host admits to enter: Z18 stays listed although the recognizer refuses it
# (campaign_special_admit) and no lobby alias base is built for it (campaign_authored_aliases.CODES), because the original game puts
# its row on the map when it is found; a save made afterwards must still Co-op Load (tests/test_alpha5_nr_c_special_registry.py).
SPECIAL_LOCATION_NAMES=frozenset(
    [f'T{number:02d}' for number in range(1,5)]
    + [f'Z{number:02d}' for number in range(1,28) if number!=13])
MAX_LOCATION_COUNT=CORE_LOCATION_COUNT+len(SPECIAL_LOCATION_NAMES)
IMAGE_SHA='fc6309809307641138823b493af0275e998607c771e847f73cd2d622639b689c'
INTEGRATED_IMAGE_SHA='db20254c810bc77724f65632720b48b25ad879e124c830c8a64d3eda3cee5e9d'
ROSTER_IMAGE_SHA='f7ec5564574b6849ded3c83143648d4df278853edd90c210d4275826ea0dcf27'
MAP_IMAGE_SHA='46bd324de1e51d2547eb068f766eb5272484aa9af506c543abd57cf11af10e2b'
INTERMISSION_IMAGE_SHA='75bb25ebe80a30798d0f2581960811b5efc9cf892ecdcfaba6c747f2ab983d81'
INITIAL_BUNKER_IMAGE_SHA='2c1f7b1cbc0610db8a4b44b38af53d1fafaebdaa189f5ac90c3ce6c83defb15f'
BUNKER_RESUME_IMAGE_SHA='07a0aaaabf63c678f5d6d31535e8242dac30369021926d5501355515cd9f98e9'
BUNKER_EXIT_IMAGE_SHA='8f2c63a92c201bbfab8aca9ea848c79b9f98754ada51e9aefa42900078cef041'
BUNKER_HANDOFF_IMAGE_SHA='63051825c911e661185eabcaa42e899da061b576a1a9783b1b69c94b4f3bb2e3'
MAP_UPDATES_IMAGE_SHA='46f221e6c8ae365269f9935baa17d215d25b4bb2cfb16cf8ce091ae97780377c'
BUNKER_GENERAL_IMAGE_SHA='63e830d3c844b0aee9f3a60a31072c55bbc3c6a4b830043d7937134f626be981'
LOADED_MISSION_RESUME_IMAGE_SHA='a3f63cf2c662d9c2ab53b15503a63bf88bcb387599d617019cfc107d79378bde'
FREEPORT_ROSTER_IMAGE_SHA='2fc0a929d9c5aecbd8a921c517fb60eee449b9b51cbf56a8eadf72f6386e7406'
FREEPORT_SAVE_IMAGE_SHA='a7ca8ef4300dcba9a6df0c2c969e6c40857bda0699c22f0e200d8697876a30ae'
FREEPORT_GAMEPLAY_IMAGE_SHA='8409911cfcea12201cda6907a3c4c2d6be8a5a5d524f1e1f4209d030f9a4756e'
FREEPORT_SESSION_IMAGE_SHA='0bbf8ecb1fa198a90f78530a732e95b37422806fadf7eec1b31824daa9cc0358'
TACTICAL_SAVE_GUARD_IMAGE_SHA='f4851a3d7693001b28486b83ccaebd9c6f0338b856503ddc9e4f7efc49e672ab'
TERMINAL_OUTCOME_IMAGE_SHA='b3bb524bd4b90ce85e23cf347e1c5a16589d6dfaf489debc6d0f82117b9301ad'
TERMINAL_PROBE_IMAGE_SHA='97b825e664c218129bdffa9a2517f6ca34013da8e767f1c9d11d8472931c4fa7'
# Source-reviewed native08 published a legitimate Bunker departure before its
# later capture-scope refusal. Keep that immutable provenance readable.
ENTRY_CAPTURE_V3_IMAGE_SHA='42fbad050bbe08201151808af3ab19e5c456132bb46794a4bdc4cc4f6c2a9d38'
# Native10's capture refused a transient loading pause, but its earlier
# original Bunker export/ownership publication remains authentic provenance.
ENTRY_CAPTURE_V4_IMAGE_SHA='8786e42979acf175ae6a13ba0c16ea3cefc26206d1e7fd85ddcbf978baaef2ea'
ENTRY_CAPTURE_IMAGE_SHA='24394f61f9e979ac892a82898b75dfc5cbba0010fb9b6e4d644b2c06073027b3'
ENTRY_LOAD_IMAGE_SHA='94b76142782a36de0759fa794c2d02299a40ca3b7ac173e3fbb962cd0fc7deba'
ENTRY_HOST_IMAGE_SHA='7af5e53a372188f4226d44063ff581663ae080d21335015feb9c256f9146f409'
# Native16 produced an authentic departure before its separate discovery refusal.
# Historical validation only; never a new Monitor/launch authority.
ENTRY_RECONNECT_V3_IMAGE_SHA='12028a9e00b7314f744b2701c6a05d3f141d26d5e8362364b540aa3193a7160c'
ENTRY_RECONNECT_IMAGE_SHA='e1bc41eab67678df116590051b9f6c25faccc9bb42981aacbe1ecebd4a51578b'


def sha(raw):return hashlib.sha256(raw).hexdigest()


def encoded(value):return (json.dumps(value,sort_keys=True,separators=(',',':'))+'\n').encode()


def table(reader):
    start=reader.offset
    if reader.take(len(m.ESH))!=m.ESH:raise ValueError('Native ESH table required')
    count=reader.uint()
    if count>10000:raise ValueError('Native property bound exceeded')
    fields={}
    for _ in range(count):
        name=reader.string();kind,size=reader.uint(),reader.uint();at=reader.offset
        if name in fields:raise ValueError('Duplicate native property')
        fields[name]=m.Field(kind,reader.take(size),at)
    return m.Table(start,reader.offset,fields)


def nested(field):
    if field.kind!=11:raise ValueError('Native binary table property required')
    reader=m.Reader(field.raw)
    if reader.uint()!=len(field.raw)-4:raise ValueError('Native binary table length differs')
    result=table(reader)
    if reader.offset!=len(field.raw):raise ValueError('Native binary table has trailing data')
    return result


# Party records of the original campaign list: a soldier is a top-level Actor record or is nested in an occupied Vehicle
# record's driver/gunner/seat property (native captures, poc/alpha4/ALPHA4_VEHICLE_PERSISTENCE_REPORT.md section 2A).
OCCUPANT_FIELDS=('driver','gunner')+tuple(f'seat{i}'for i in range(7))
MAX_SOLDIERS=6
MAX_PARTY_RECORDS=32


def _entity_record(blob):
    reader=m.Reader(blob)
    if reader.take(len(ENTITY_HEADER))!=ENTITY_HEADER:raise ValueError('Framed portable Actor required')
    kind=text(reader);fields=table(reader)
    if reader.offset!=len(blob):raise ValueError('Portable Actor has trailing data')
    return kind,fields


def _nested_entity(field,name):
    """Bytes of the entity record inside a reference property, or None for an empty reference."""
    raw=field.raw
    if field.kind!=4 or len(raw)<4 or struct.unpack_from('<I',raw)[0]!=len(raw)-4:
        raise ValueError('Reference property framing differs: '+name)
    return raw[4:]or None


def _vehicle(blob,fields,ordinal,soldiers,index):
    """One player-owned living Vehicle record; its occupants are appended to ``soldiers`` in seat order."""
    # every boarding gives the vehicle the boarder's controller (Host 1 or Guest 38); the party owns it either way
    if fields.fields['Player Index'].integer()not in(1,38):raise ValueError('Canonical party vehicle ownership differs')
    hp=nested(fields.fields['Current Attributes']).fields['hitPoints'].integer()
    if hp<=0:raise ValueError('A destroyed vehicle cannot be a party record')
    occupants={}
    for seat in OCCUPANT_FIELDS:
        if seat not in fields.fields:continue
        body=_nested_entity(fields.fields[seat],seat)
        if body is None:continue
        kind,actor=_entity_record(body)
        if kind!='Actor':raise ValueError('Vehicle occupant must be an Actor: '+seat)
        occupants[seat]=f'portable:{len(soldiers)}'
        soldiers.append((body,actor,dict(vehicle=index,seat=seat)))
    cargo=(_nested_entity(fields.fields['car_inventory'],'car_inventory')
           if'car_inventory'in fields.fields else None)
    if cargo is not None and _entity_record(cargo)[0]!='Inventory':raise ValueError('Vehicle trunk must be an Inventory')
    return dict(record=ordinal,native_template=template_path(fields.fields['EntPath'].string()),
                tag=fields.fields['Tag Name'].string()if'Tag Name'in fields.fields else'',hp=hp,occupants=occupants,
                cargo_sha256=sha(cargo)if cargo is not None else None,entity_sha256=sha(blob))


def portable_party(reader,count,*,roster,vehicles=None):
    """Read the native living soldiers of ``count`` party records after a qualified campaign header.

    Returns one entry per soldier, in native order (a vehicle's occupants take the position of their vehicle).  A caller that
    admits vehicles passes a list for ``vehicles``; one dict per Vehicle record is appended to it.  Without that list a Vehicle
    record is refused, as before.  A soldier aboard a vehicle carries ``aboard``; a soldier on foot keeps the earlier shape.
    The caller bounds the number of SOLDIERS: a party may hold more records than soldiers.
    """
    if not 0<=count<=MAX_PARTY_RECORDS:raise ValueError('Portable party record count exceeds bound')
    soldiers=[]
    for ordinal in range(count):
        size=reader.uint()
        if not 0<size<=16*1024*1024:raise ValueError('Portable party blob exceeds native bound')
        blob=reader.take(size);kind,fields=_entity_record(blob)
        if kind=='Actor':soldiers.append((blob,fields,None));continue
        if kind!='Vehicle'or vehicles is None or not roster:raise ValueError('Framed portable Actor required')
        vehicles.append(_vehicle(blob,fields,ordinal,soldiers,len(vehicles)))
    party={}
    for index,(blob,actor,aboard)in enumerate(soldiers):
        key=f'portable:{index}'if roster else actor.fields['Display Name'].string()
        if ((not roster and (key not in KEYS or key in party))
                or actor.fields['Player Index'].integer()!=1):
            raise ValueError('Canonical host party identity/ownership differs')
        current=nested(actor.fields['Current Attributes'])
        hp=actor_health(actor.fields)if roster else current.fields['hitPoints'].integer()
        if hp<=0:raise ValueError('This initial-squad checkpoint requires living originals')
        party[key]=dict(hp=hp,attributes={name:sha(actor.fields[name].raw)
            for name in ('Attributes','Current Attributes','Modifiers')},
            template_sha256=sha(actor.fields['EntPath'].raw))
        if roster:
            party[key].update(portable_index=index,entity_sha256=sha(blob),
                              native_template=template_path(actor.fields['EntPath'].string()))
        if aboard is not None:party[key]['aboard']=aboard
    return party


def special_cache_name(code):
    """The original game's own spelling of an authored cache: T maps are MissionT01, Z maps missionZ01."""
    if code not in SPECIAL_LOCATION_NAMES:
        raise ValueError('Original authored special code required')
    return ('Mission' if code[0]=='T' else 'mission')+code+'.sav'


def special_cache_code(name):
    """Return the original authored location code for a bounded cache basename."""
    if type(name) is not str:
        return None
    match=re.fullmatch(r'Mission([TZ][0-9]{2})\.sav',name,re.IGNORECASE|re.ASCII)
    code=match[1].upper() if match else None
    return code if code in SPECIAL_LOCATION_NAMES else None


def campaign_locations(reader, *, cached_specials=(), records=None):
    """Read the original core locations and any discovered authored specials.

    ``cached_specials`` names the authored cache Worlds the caller actually holds: each record must then point at
    exactly its own cache and every cache needs a record (strict, both ways). ``None`` is for callers that hold only
    the CAM: a record may then reference either the original ``.mis`` or exactly its own original-spelled cache path.
    """
    permissive=cached_specials is None
    cached={}
    for filename in (cached_specials or ()):
        code=special_cache_code(filename)
        if code is None or code in cached:
            raise ValueError('Distinct original authored cache names required')
        cached[code]=filename
    count=reader.uint()
    if not CORE_LOCATION_COUNT<=count<=MAX_LOCATION_COUNT:
        raise ValueError('Original core and bounded authored special locations required')
    core=[table(reader) for _ in range(CORE_LOCATION_COUNT)]
    specials={}
    for _ in range(count-CORE_LOCATION_COUNT):
        fields=table(reader).fields
        if set(fields)!={'Name','Loc x','Loc y','Radius','MissionFile','State','specialMission','esbin'}:
            raise ValueError('Original discovered special location fields required')
        identity=fields['Name'].string()
        name=identity.removeprefix('mission_name_')
        if name==identity or name not in SPECIAL_LOCATION_NAMES or name in specials:
            raise ValueError('Original distinct discovered special location required')
        mission=fields['MissionFile']
        expected=f'campaigns/missions/special/mission{name}.mis'.encode('ascii')
        filename=mission.raw[4:]
        if name in cached:
            matches=filename==f'user/$$current$$/{cached[name]}'.encode('ascii')
        else:
            matches=filename.lower()==expected.lower()
            if permissive and not matches:
                matches=filename==f'user/$$current$$/{special_cache_name(name)}'.encode('ascii')
        if (mission.kind!=25 or mission.raw[:4]!=struct.pack('<I',len(filename))
                or not matches
                or fields['State'].string()!='Visited'
                or (fields['specialMission'].kind,fields['specialMission'].raw)!=(1,b'\1')
                or (fields['esbin'].kind,fields['esbin'].raw)!=(11,bytes(4))
                or fields['Radius'].integer()<=0):
            raise ValueError('Original distinct discovered special location required')
        specials[name]=dict(x=fields['Loc x'].integer(),y=fields['Loc y'].integer())
        if records is not None:
            records[name]={key:(value.kind,value.raw) for key,value in fields.items()}   # the type tag is part of the field
    if not cached.keys()<=specials.keys():
        raise ValueError('Cached authored special has no original location record')
    return core,specials


def special_location_records(cam):
    """The parsed discovered-special location records of a native CAM, by special code.

    Each record is every field of the location table (name, coordinates, radius, mission file, state and the two
    special flags) as (serialized type tag, bytes): the native reader treats a different tag as a different field (a State
    that is not type 9 loads as Covered), so type and payload are both part of the authenticated identity of a visited special, which the checkpoint pins together with the
    cache World the record points at. Unrelated CAM data (party, variables, map position) is not compared.
    """
    if type(cam) is not bytes or not cam.startswith(CAM_HEADER):raise ValueError('Native campaign21 required')
    r=m.Reader(cam,len(CAM_HEADER))
    if r.take(1)!=b'\1' or text(r)!='campaigns/bos.cam' or (r.uint(),r.uint())!=(65,34):
        raise ValueError('Original campaign context required')
    r.take(65*34*4);text(r);r.uint();r.take(8)
    count=r.uint()
    if count:portable_party(r,count,roster=True,vehicles=[])
    if r.take(len(VAR_HEADER))!=VAR_HEADER:raise ValueError('Native campaign variables required')
    n=r.uint()
    if not 1<=n<=4096:raise ValueError('Campaign variable bound exceeded')
    [text(r) for _ in range(n)]
    if r.uint()!=n:raise ValueError('Campaign variable vectors differ')
    [text(r) for _ in range(n)]
    r.take(16)
    found={}
    campaign_locations(r,cached_specials=None,records=found)
    return found


# Stories whose original script can set the completion flag in a World that goes on being played.  Macomb: its exit grids
# are open from the start, ``CVAR_M04_COMPLETE`` (trigger 25) asks only for both squads on the grid, and the debrief
# (trigger 22) also needs the Hummer there.  Players who walk out without the Hummer can still save, and must load.
# Springfield: ``CVAR_M08_COMPLETE`` is set as soon as both objectives are met, while the squads are still in the town.
EARLY_COMPLETION = frozenset({'mission04', 'mission08'})


def _story(mission):
    """The admitted later story whose active cache path ``mission`` is, else None."""
    from tools import campaign_story_roster as story_roster
    return next((s for s in story_roster.admitted() if s.cache_path==mission),None)


# The original campaign's completed list: World Map location names in completion order (UTF-16, e.g. MISSION_NAME_01).  A marker
# click on a listed location is campaign mode 3 (stock ``0x6a85d0``).  The mode itself is not stored in the campaign file.
_LISTED=re.compile(r'mission_name_(?:[0-9]{2}|b[0-9]{2})|bunker[0-9]{2}',re.IGNORECASE|re.ASCII)
# The completed list begins with Mission 1's entry, in capitals; the campaign file's other name lists begin in lower case.
_LIST_HEAD=struct.pack('<I',0x8000000f)+'MISSION_NAME_01'.encode('utf-16-le')


def story_location(number):
    """The World Map location name of a story mission (lower case, as ``completed_locations`` gives it)."""
    from tools import campaign_alpha4_progression as progression
    return progression.MARKERS[f'mission{number:02d}']


def completed_locations(raw):
    """Lower-case names in the campaign's completed list; empty while Mission 1 is not completed."""
    found=set();at=raw.find(_LIST_HEAD)
    while at>=0:
        start=at
        count=int.from_bytes(raw[at-4:at],'little')if at>=4 else 0
        if not 1<=count<=64:count=0
        names=[]
        for _ in range(count):
            size=int.from_bytes(raw[at:at+4],'little')
            length=size&0x7fffffff
            if size==length or length>32 or at+4+2*length>len(raw):break
            name=raw[at+4:at+4+2*length].decode('utf-16-le','replace')
            if not _LISTED.fullmatch(name):break
            names.append(name.lower());at+=4+2*length
        if count and len(names)==count:found.add(tuple(names))
        at=raw.find(_LIST_HEAD,start+1)
    if len(found)>1:raise ValueError('One original completed list required')
    return frozenset(found.pop())if found else frozenset()


def campaign_variables(cam):
    """V1.2: the variable table of a campaign file, whatever map it names (ValueError for another layout)."""
    r=m.Reader(cam,len(CAM_HEADER))
    r.take(1);text(r);width,height=r.uint(),r.uint();r.take(width*height*4)
    text(r);r.uint();r.take(8)
    portable_party(r,r.uint(),roster=True,vehicles=[])
    if r.take(len(VAR_HEADER))!=VAR_HEADER:raise ValueError('Native campaign variables required')
    n=r.uint()
    if not 1<=n<=4096:raise ValueError('Campaign variable bound exceeded')
    keys=[text(r)for _ in range(n)]
    if r.uint()!=n:raise ValueError('Campaign variable vectors differ')
    return dict(zip(keys,[text(r)for _ in range(n)]))


def story_campaign(cam):
    """V1.2: ``cam`` is the campaign file of a campaign with the story Mission 1 (``STORY_VARIABLE``)."""
    try:return campaign_variables(cam).get(STORY_VARIABLE)=='TRUE'
    except ValueError:return False


def campaign(raw,*,mission=MAP,completed=False,roster=False,cached_specials=None,members=None,first_mission=False):
    """Parse the framed party, variables and core locations, not the opaque tail.

    Native writer/load evidence is required separately. CAM has no terminal
    magic; these prefix checks alone cannot prove that its tail was fully written.
    The historical result key mission_complete means M1 complete in both profiles;
    default profiles require M2 still incomplete. Freeport's active party lives
    in the World. Explicit completed M2 requires its three extracted originals
    and the plain native M2 completion variable; old result shapes stay exact.
    Explicit completed M3 additionally requires all three completion variables
    and three visited mission locations. Active M3 is restricted to explicit
    current-roster preparation, with completed M1/M2 and incomplete M3.
    ``first_mission`` (V1.2) is Mission 1 running as an ordinary co-op mission: its active path is the same as the
    completed Mission 1 cache's (``MAP``), so only the caller, which knows the package holds the campaign and this one
    World, can ask for it.  No mission or Bunker may be done yet; a campaign whose start triggers have not run holds
    no completion variable at all, so an absent one counts as not done.  mission_complete is False.
    """
    if type(first_mission)is not bool or first_mission and (mission!=MAP or completed or roster is not True or members is None):
        raise ValueError('Explicit first-mission roster context required')
    if type(roster)is not bool:raise ValueError('Explicit portable roster admission required')
    story=_story(mission)
    revisit=False
    if story is None and mission not in (MAP,FREEPORT_MAP,ROCKFALLS_MAP):raise ValueError('Supported native checkpoint context required')
    if story is not None and not roster:raise ValueError('Story mission requires explicit current-roster mode')
    if type(completed) is not bool or (completed and story is None and mission not in (FREEPORT_MAP,ROCKFALLS_MAP)):
        raise ValueError('Explicit completed Freeport context required')
    if mission==ROCKFALLS_MAP and not completed and not roster:
        raise ValueError('Active Rock Falls requires explicit current-roster mode')
    if len(raw)>m.LIMIT or not raw.startswith(CAM_HEADER):raise ValueError('Native campaign21 required')
    r=m.Reader(raw,len(CAM_HEADER))
    if r.take(1)!=b'\1' or text(r)!='campaigns/bos.cam':raise ValueError('Original campaign context required')
    width,height=r.uint(),r.uint()
    if (width,height)!=(65,34):raise ValueError('Original campaign grid required')
    r.take(width*height*4)
    if text(r)!=mission:raise ValueError('Native checkpoint mission context differs')
    r.uint();r.take(8)
    count=r.uint()
    expected_count=3 if (mission==MAP or completed)and not first_mission else 0
    vehicles=[]
    if not roster and count!=expected_count:raise ValueError('Native portable party count differs')
    party=portable_party(r,count,roster=roster,vehicles=vehicles if roster else None)
    # V1.2: Mission 1 entered again is an active World with no soldier in the campaign's list (held vehicles may be there);
    # checked against the variables below.
    returned=mission==MAP and roster and not completed and not first_mission and not party
    if returned:expected_count=0
    # The roster limit is a limit on SOLDIERS.  Beside an active World only held (empty) vehicles may remain in the list.
    if roster and (not 1<=len(party)<=MAX_SOLDIERS if expected_count else bool(party)):
        raise ValueError('Native portable party count differs')
    if not roster and set(party)!=(set(KEYS) if expected_count else set()):
        raise ValueError('Original party incomplete')
    if r.take(len(VAR_HEADER))!=VAR_HEADER:raise ValueError('Native campaign variables required')
    n=r.uint()
    if not 1<=n<=4096:raise ValueError('Campaign variable bound exceeded')
    keys=[text(r) for _ in range(n)]
    if len(set(keys))!=n or r.uint()!=n:raise ValueError('Campaign variable vectors differ')
    values=[text(r) for _ in range(n)];variables=dict(zip(keys,values))
    # V1.2: a completed Mission 1 entered again (and the completion of that visit): a story campaign that has entered Alpha.
    first_again=(mission==MAP and roster and not first_mission and variables.get(STORY_VARIABLE)=='TRUE'
                 and variables.get('CVAR_M01_COMPLETE')=='TRUE' and variables.get('CVAR_B01_ENTERED')=='TRUE'
                 and story_location(1)in completed_locations(raw))
    if returned and not first_again:
        raise ValueError('Native portable party count differs')
    if story is not None:
        # Missions 1-3 and this story's prerequisites completed; this one only in its completed export.  Another admitted
        # story may already be complete (either order), and then its World travels with the campaign.
        from tools import campaign_alpha4_progression as progression
        from tools import campaign_story_roster as admitted_stories
        later={key:int(flag[1])for key,value in variables.items()
               if value=='TRUE'and(flag:=re.fullmatch(r'CVAR_M([0-9]+)_COMPLETE',key))and int(flag[1])>=4}
        # Only the original spelling counts: another one (CVAR_M004_COMPLETE) is no completion the Bunkers or the map read.
        if any(key!=f'CVAR_M{number:02d}_COMPLETE'for key,number in later.items()):
            raise ValueError('Original story mission progression required')
        others=set(later.values())-{story.number}
        # An authored flag state, not a completion: see EARLY_COMPLETION.  A completed export is still told apart by its
        # exported party (above) and published only by the terminal checkpoint.
        # An active World of a mission on the completed list is a revisit (Release V1); the flag alone is not enough, since
        # an EARLY_COMPLETION mission sets it during its first visit.
        revisit=(not completed and variables.get(story.completion)=='TRUE'
                 and story_location(story.number)in completed_locations(raw))
        own=('TRUE',)if completed or revisit else('FALSE','TRUE')if story.stem in EARLY_COMPLETION else('FALSE',)
        if (any(variables.get(f'CVAR_M{i:02d}_COMPLETE')!='TRUE'for i in {1,2,3,*progression.prerequisites(story.number)})
                or variables.get(story.completion)not in own
                or any(i not in {s.number for s in admitted_stories.admitted()}
                       or members is None or f'mission{i:02d}.sav'not in members for i in others)
                # and no other story's World is retained without its completion
                or any(f'mission{i:02d}.sav'in(members or ())for i in range(4,LATER_END)if i!=story.number and i not in others)
                # this story counts once it is exported or entered again (Release V1): a later one may require it
                or not progression.closed({1,2,3,*others,*((story.number,)if revisit or completed else())})):
            raise ValueError('Original story mission progression required')
    elif first_mission:
        if any(value!='FALSE'for key,value in variables.items()
               if re.fullmatch(r'CVAR_M[0-9]+_COMPLETE|CVAR_B[0-9]+_ENTERED',key,re.IGNORECASE)):
            raise ValueError('Running first mission after a completed mission or Bunker')
    # V1.2: a completed Mission 2 entered again (and the completion of that visit), in a story campaign only.
    again=(mission==FREEPORT_MAP and roster and variables.get(STORY_VARIABLE)=='TRUE'
           and variables.get('CVAR_M02_COMPLETE')=='TRUE' and story_location(2)in completed_locations(raw))
    if story is None and not first_mission and (variables.get('CVAR_M01_COMPLETE')!='TRUE'
            or not again and not first_again and variables.get('CVAR_M02_COMPLETE')!=('TRUE' if completed or mission==ROCKFALLS_MAP else 'FALSE')):
        raise ValueError('Native completed mission context differs')
    if again and not completed or returned:
        revisit=True
    # A completed Rock Falls entered again is an active World with its completion set (revisit).
    finished=variables.get('CVAR_M03_COMPLETE')=='TRUE'
    if mission==ROCKFALLS_MAP and members is not None and after_rockfalls(members)and not(
            finished and story_location(3)in completed_locations(raw)):
        raise ValueError('Later campaign Worlds beside an unfinished Rock Falls')
    if mission==ROCKFALLS_MAP and roster and not completed and finished and story_location(3)in completed_locations(raw):
        revisit=True
    elif mission==ROCKFALLS_MAP and variables.get('CVAR_M03_COMPLETE')!=('TRUE'if completed else'FALSE'):
        raise ValueError('Original Rock Falls completion variable required')
    if story is None and roster and not revisit and not again and not first_again and not first_mission and variables.get('CVAR_M03_COMPLETE')!=('TRUE'if mission==ROCKFALLS_MAP and completed else'FALSE'):
        raise ValueError('Portable roster campaign progression differs')
    r.take(16)
    locations,specials=campaign_locations(r,cached_specials=cached_specials)
    field=locations[0].fields['MissionFile']
    if field.kind!=25 or len(field.raw)<4 or struct.unpack_from('<I',field.raw)[0]!=len(field.raw)-4:
        raise ValueError('Native mission-location filename required')
    if field.raw[4:].decode('ascii')!=MAP or locations[0].fields['State'].string()!='Visited':
        raise ValueError('Completed M1 location binding differs')
    if story is not None or first_mission:
        if members is None:raise ValueError('Story campaign members required')
        bound={}
        for location in locations:
            field=location.fields.get('MissionFile')
            if (field is None or field.kind!=25 or len(field.raw)<4
                    or struct.unpack_from('<I',field.raw)[0]!=len(field.raw)-4):
                raise ValueError('Native story location binding differs')
            path=field.raw[4:].decode('ascii')
            # every core record names a numbered original map or its cached World (encounter specials are separate records)
            match=re.fullmatch(r'(campaigns/missions/core/|user/\$\$current\$\$/)((?:mission|bunker)[0-9]{2})\.(mis|sav)',path)
            if match is None or match[1].startswith('user')!=(match[3]=='sav')or match[2]in bound:
                raise ValueError('Native story location binding differs')
            bound[match[2]]=path;name=match[2]+'.'+match[3];cached=match[3]=='sav'
            from tools import campaign_alpha4_progression as progression
            if not progression.own_marker(match[2],location.fields):       # the path belongs to this marker
                raise ValueError('Native story location binding differs')
            state=location.fields.get('State')
            if (cached and (name not in members or state is None or state.kind!=9 or state.string()!='Visited')
                    or not cached and name[:-4]+'.sav'in members):
                raise ValueError('Native story location binding differs')
        if any(bound.get(name[:-4])!='user/$$current$$/'+name for name in members
               if re.fullmatch(r'(?:mission|bunker)[0-9]{2}\.sav',name)):          # every cached World has its location
            raise ValueError('Native story location binding differs')
    if story is not None:
        from tools import campaign_alpha4_progression as progression
        for index,path in ((1,FREEPORT_MAP),(2,ROCKFALLS_MAP),
                           (progression.location_index(f'mission{story.number:02d}'),mission)):
            field=locations[index].fields['MissionFile']
            if (field.kind!=25 or len(field.raw)<4 or struct.unpack_from('<I',field.raw)[0]!=len(field.raw)-4
                    or field.raw[4:].decode('ascii')!=path or locations[index].fields['State'].string()!='Visited'):
                raise ValueError('Native story location binding differs')
    if mission in (FREEPORT_MAP,ROCKFALLS_MAP):
        field=locations[1].fields['MissionFile']
        if (field.kind!=25 or len(field.raw)<4
                or struct.unpack_from('<I',field.raw)[0]!=len(field.raw)-4
                or field.raw[4:].decode('ascii')!=FREEPORT_MAP
                or locations[1].fields['State'].string()!='Visited'):
            raise ValueError('Native Freeport location binding differs')
    if mission==ROCKFALLS_MAP:
        field=locations[2].fields['MissionFile']
        if (field.kind!=25 or len(field.raw)<4
                or struct.unpack_from('<I',field.raw)[0]!=len(field.raw)-4
                or field.raw[4:].decode('ascii')!=ROCKFALLS_MAP
                or locations[2].fields['State'].string()!='Visited'):
            raise ValueError('Native Rock Falls location binding differs')
    report=dict(party=party,mission_complete=not first_mission,core_locations=CORE_LOCATION_COUNT,
                parsed_prefix_bytes=r.offset,total_bytes=len(raw),opaque_tail_validated=False)
    if revisit:
        report['revisit']=True
    if vehicles:
        report['vehicles']=vehicles
    if CAMPAIGN_DIFFICULTY_VARIABLE in variables:
        report['game_difficulty']=saved_difficulty(variables)
    if specials:
        report['special_locations']=specials
    return report


def template_path(value):
    folded=value.casefold()
    if (not folded.startswith('entities/')or not folded.endswith('.ent')
            or any(p in ('','.','..')for p in folded.split('/'))
            or any(c in value for c in ('\\',':','\0'))):
        raise ValueError('Native entity template path required')
    return value


def owner_of(fields):
    """The controller of a saved Actor, or None.  The Bunker's recruit pool is saved as Actors without a controller (found
    natively: after the Recruits screen has been used, a Bunker World carries them); they are nobody's soldiers."""
    field=fields.get('Player Index')
    return None if field is None else field.integer()


def actor_health(fields):
    """Native dead roots can omit zero HP; require their explicit dead flag, or a soldier at 0 HP (``at_zero``)."""
    dead=fields.get('Make Dead')
    if dead is not None:
        if dead.kind!=1 or dead.raw not in (b'\0',b'\1'):
            raise ValueError('Native Actor death flag differs')
        if dead.raw==b'\1':return 0
    hp=nested(fields['Current Attributes']).fields.get('hitPoints')
    if hp is None:
        if at_zero(fields):return 0
        raise ValueError('Living Actor needs explicit current HP')
    return hp.integer()


def at_zero(fields):
    """A soldier at exactly 0 HP.  The game's writer leaves ``hitPoints`` out when its value is the default 0, and only
    then; its reader puts 0 there when the field is missing (BOS.exe: attribute serializer 0x609ae0, writer 0x5f7aac,
    reader 0x5f7a74).  The dead flag comes some ticks after the hit, so a World saved in between has neither.  At 0 HP the
    game itself no longer counts him as alive (0x56df50).  Actor records only (a Vehicle has ``Current Attributes`` too,
    but no ``Attributes``/``Modifiers``), and only a squad's soldier or a casualty without an owner."""
    if any(name not in fields for name in('Attributes','Current Attributes','Modifiers')):return False
    owner=fields.get('Player Index')
    return ((owner is None or owner.integer()in(1,38))
            and 'hitPoints'not in nested(fields['Current Attributes']).fields)


def marked_dead(fields):
    """A native corpse: its explicit dead flag is set (``actor_health`` then reads 0), or a soldier at exactly 0 HP
    whose flag the game had not set yet (``at_zero``).  A negative HP alone is not proof of death (final campaign content
    preparation, Sol High review 1)."""
    dead=fields.get('Make Dead')
    if dead is not None and dead.kind==1 and dead.raw==b'\1':return True
    return at_zero(fields)


RECRUIT_TEMPLATES='entities/recruits/'
# Authored wildlife without a controller (the disabled ``Scenery`` seat): Junction City's one brahmin stays alive and
# ownerless through the ending (found natively, M10-M15 preparation).  Never a squad member; exact templates only.
# Keyed by the World's own base map (original or co-op lobby file name): the exemption applies there only.
AMBIENT_ANIMALS={name:('entities/actors/critters/brahmin_01.ent',)
                 for name in('mission15.mis','juncti-15-base.mis')}


def tactical(raw,*,roster=False,recruit_pool=False):
    """``recruit_pool``: the World is a retained Bunker.  After its Recruits screen was used it carries the offered
    candidates as living recruit Actors without a controller (they are nobody's soldiers; see ``owner_of``)."""
    world=native.saved_world(raw);entities=native.entity_file(world)
    found=[];dead_roots=0;unowned_dead_roots=0;animals=None
    for node in entities.slots.values():
        if not node.table or entities.classes[node.kind]!='Actor':continue
        field=node.table.fields.get('Display Name')
        if roster:
            fields=node.table.fields
            owner=fields.get('Player Index')
            if owner is None:
                # Native EndMission can clear a casualty's owner to its omitted
                # default. Do not infer a living Actor's missing ownership.
                if not marked_dead(fields):
                    template=fields.get('EntPath')
                    if recruit_pool and template is not None and template.string().casefold().startswith(RECRUIT_TEMPLATES):
                        continue
                    if template is not None:
                        if animals is None:
                            base=text(m.Reader(world.payload)).replace('\\','/').rsplit('/',1)[-1]
                            animals=AMBIENT_ANIMALS.get(base.casefold(),())
                        if template.string().casefold()in animals:continue
                    raise ValueError('Unowned cached Actor needs explicit native dead flag')
                unowned_dead_roots+=1
                continue
            if owner.integer()in(1,38):
                if actor_health(fields)>0:found.append(node.index<<16|node.generation)
                else:dead_roots+=1
        elif field and field.string() in KEYS:found.append(field.string())
    if found:raise ValueError('Exported host tactical file still contains original party roots')
    if roster:
        return dict(live_entities=entities.live,living_party_roots=0,retained_dead_party_roots=dead_roots,
                    unowned_dead_actor_roots=unowned_dead_roots,
                    world_version=world.version,payload_sha256=sha(world.payload))
    return dict(live_entities=entities.live,original_party_roots=0,
                world_version=world.version,payload_sha256=sha(world.payload))


def _redirects(info):
    """A symlink, or any Windows reparse point except the Cloud Files family (OneDrive Files On-Demand placeholders, tags 0x9000001A,
    0x9000101A ... 0x9000F01A: mask 0xFFFF0FFF), refuses the path (the launcher's own rule, packaging/coop-alpha/alpha_record.redirects).
    A reparse point without a reported tag is refused."""
    if stat.S_ISLNK(info.st_mode):return True
    if not getattr(info,'st_file_attributes',0)&0x400:return False
    tag=getattr(info,'st_reparse_tag',None)
    return type(tag)is not int or tag&0xFFFF0FFF!=0x9000001A


def _windows_path(path):
    """Match the established load-host/installer reparse refusal at every level."""
    if '..'in path.parts or str(path).startswith(('\\\\','//')):
        raise ValueError('Local checkpoint path without traversal required')
    for current in (path,*path.parents):
        try:info=current.lstat()
        except FileNotFoundError:continue
        if _redirects(info):
            raise ValueError('Checkpoint paths must not traverse symlink/reparse points')


def directory(path,create=False):
    path=Path(path).absolute()
    if os.name=='nt':_windows_path(path)
    if path!=path.resolve():raise ValueError('Checkpoint directories must not traverse symlinks')
    if create:path.mkdir(parents=True,exist_ok=True,mode=0o700)
    info=path.stat()
    if not stat.S_ISDIR(info.st_mode) or (os.name!='nt' and info.st_uid!=os.getuid()):
        raise ValueError('Owned checkpoint directory required')
    if os.name=='nt':_windows_path(path)
    return path


def signature(info):
    return [info.st_dev,info.st_ino,info.st_size,info.st_mtime_ns,info.st_ctime_ns]


def read(path,maximum=m.LIMIT):
    if os.name=='nt':
        # This existing reader checks lstat/open-handle/path identity, bounded
        # binary reads and unchanged fstat metadata. Its Windows comparison
        # accounts for CRT/path creation-time differences without using getuid
        # or POSIX-only open flags. Import lazily to avoid the host/load cycle.
        from tools import campaign_load_host as files
        path=Path(path).absolute();directory(path.parent)
        raw,info=files._read(path,maximum)
        directory(path.parent)
        return raw,signature(info)
    fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
    try:
        before=os.fstat(fd)
        if not stat.S_ISREG(before.st_mode) or before.st_uid!=os.getuid() or not 0<before.st_size<=maximum:
            raise ValueError('Owned bounded regular checkpoint file required')
        with os.fdopen(fd,'rb',closefd=False) as stream:raw=stream.read(maximum+1)
        after=os.fstat(fd)
        if signature(before)!=signature(after) or len(raw)!=after.st_size:
            raise ValueError('Native checkpoint changed during read')
        return raw,signature(after)
    finally:os.close(fd)


def after_rockfalls(names):
    """The Worlds among ``names`` that only exist once Rock Falls is complete: the later Bunkers and story missions."""
    from tools import campaign_alpha4_progression as progression
    later=(*progression.BUNKER_CACHES[1:],*(f'mission{i:02d}.sav'for i in range(4,LATER_END)))
    return tuple(name for name in later if name in names)


def mission_files(mission=MAP,names=()):
    if mission==MAP:
        # V1.2: Mission 1 entered again carries the campaign made after it (its first completion has none of it).
        if 'bunker01.sav'not in names:return FILES
        return (*FILES,'bunker01.sav',*(n for n in ('mission02.sav','mission03.sav')if n in names),*after_rockfalls(names))
    # V1.2: Mission 2 entered again carries what came after it; a first visit has none of it (``campaign_freeport_roster`` refuses it
    # unless the campaign says Mission 2 is entered again).
    if mission==FREEPORT_MAP:return (*FILES,'bunker01.sav','mission02.sav',*(('mission03.sav',)if'mission03.sav'in names else()),
                                     *after_rockfalls(names))
    # Release V1: Rock Falls entered again late in the campaign carries the later Bunkers and missions along.  A first visit
    # has none of them; ``campaign`` refuses them unless the campaign says Rock Falls is finished.
    if mission==ROCKFALLS_MAP:return (*FILES,'bunker01.sav','mission02.sav','mission03.sav',*after_rockfalls(names))
    story=_story(mission)
    if story is not None:                       # a later story opens in Bunker Beta, whose cache travels with it
        from tools import campaign_alpha4_progression as progression   # a still later Bunker the campaign retains travels too
        later=tuple(name for name in progression.BUNKER_CACHES[2:]if name in names)
        needed={2,3,story.number,*(i for i in progression.prerequisites(story.number)if i>1),
                *(i for i in range(4,LATER_END)if f'mission{i:02d}.sav'in names)}          # other completed stories travel too
        return (*FILES,'bunker01.sav','bunker02.sav',*later,*(f'mission{i:02d}.sav'for i in sorted(needed)))
    raise ValueError('Supported original completed mission required')


def authored_names(names):
    """The retained authored-encounter cache members among ``names`` (campaign history of visited specials)."""
    return tuple(sorted(name for name in names if special_cache_code(name) is not None))


def signatures(source,*,mission=MAP):
    source=directory(source)
    result={}
    for name in mission_files(mission):
        try:_,result[name]=read(source/name)
        except FileNotFoundError:result[name]=None
    return result


def write(path,raw):
    with path.open('xb') as stream:
        stream.write(raw);stream.flush();os.fsync(stream.fileno())


def sync_directory(path):
    if os.name=='nt':
        # Every file has already been fsynced. Preserve path validation, but do
        # not claim Windows CRT directory-metadata durability it cannot supply.
        directory(path)
        return
    fd=os.open(path,os.O_RDONLY|os.O_DIRECTORY)
    try:os.fsync(fd)
    finally:os.close(fd)


def assignment(raw,campaign_hash,*,roster=False,party=None):
    if type(roster)is not bool:raise ValueError('Explicit portable roster admission required')
    record=json.loads(raw)
    if not isinstance(record,dict):raise ValueError('Native ownership object required')
    if (record.get('schema')!=('fot-coop-portable-ownership-1'if roster else'fot-coop-ownership-1')
            or record.get('campaign_sha256')!=campaign_hash
            or record.get('native_campaign_actor_owner_after_export')!=1):
        raise ValueError('Assignment schema/CAM binding differs')
    rows=record.get('source_actor_keys_and_assignments',[])
    if roster:
        if (not isinstance(rows,list)or not 1<=len(rows)<=6 or any(not isinstance(r,dict)for r in rows)or party is None
                or len(rows)!=len(party)):
            raise ValueError('Complete portable roster binding required')
        source_run=record.get('source_run');source_mission=record.get('source_mission_sha256')
        if (type(source_run)is not str or type(source_mission)is not str
                or not re.fullmatch(r'[a-z0-9-]{1,48}',source_run)
                or not re.fullmatch(r'[0-9a-f]{64}',source_mission)):
            raise ValueError('Bounded native source run and mission identity required')
        ids=set();ordinals=set()
        for row in rows:
            ident=row.get('source_native_full_id');owner=row.get('pre_terminal_owner')
            ordinal=row.get('portable_index')
            if (type(ident)is not int or not 0<ident<=0xffffffff or ident in ids
                    or type(owner)is not int or owner not in(1,38)
                    or type(ordinal)is not int or not 0<=ordinal<len(rows)or ordinal in ordinals
                    or row.get('internal_key')!=f'actor:{ident:08x}'
                    or row.get('human_role')!=('guest'if owner==38 else'host')):
                raise ValueError('Distinct full IDs, portable ordinals and human owners required')
            actual=party[f'portable:{ordinal}']
            if (row.get('portable_entity_sha256')!=actual['entity_sha256']
                    or row.get('native_template')!=actual['native_template']):
                raise ValueError('Exact native portable entity/template binding required')
            ids.add(ident);ordinals.add(ordinal)
        return record
    if len(rows)!=3:raise ValueError('Initial original assignment count differs')
    actual={row['internal_key']:row['pre_terminal_owner'] for row in rows}
    if actual!=KEYS or len(actual)!=len(rows):raise ValueError('Original assignment keys/owners differ')
    ids=[]
    for row in rows:
        if row['human_role']!=('guest' if row['pre_terminal_owner']==38 else 'host'):
            raise ValueError('Original assignment role differs')
        ident=row['source_native_full_id']
        if type(ident) is not int or not 0<ident<=0xffffffff:raise ValueError('Native source ID differs')
        ids.append(ident)
    if len(set(ids))!=3:raise ValueError('Original source IDs are not unique')
    return record


def bind_portable_survivors(party,assignment,*,exact_hp=False):
    """Reuse current-ID/template lineage and bind the actual native Actor blob."""
    by_template={a['native_template']:a for a in assignment}
    if not 1<=len(party)==len(assignment)==len(by_template)<=6:
        raise ValueError('Unambiguous native surviving cohort required')
    bound=[];seen=set()
    for portable in party.values():
        template=portable['native_template']
        if template not in by_template or template in seen:
            raise ValueError('Native portable survivor template is missing or ambiguous')
        source=by_template[template];seen.add(template)
        if exact_hp and portable['hp']!=source['hp']:
            raise ValueError('Native portable HP differs from synchronous terminal row')
        bound.append(dict(source,hp=portable['hp'],pre_export_hp=source['hp'],
                          portable_index=portable['portable_index'],
                          portable_entity_sha256=portable['entity_sha256']))
    return bound


def validate_checkpoint_files(files,*,mission=MAP,roster=False):
    if mission!=MAP and not roster:
        raise ValueError('Current-roster later-mission checkpoint required')
    retained=authored_names(files)
    if set(files)!=set((*mission_files(mission,files),'ownership.json',*retained)):
        raise ValueError('Checkpoint file set differs')
    story=_story(mission)
    if story is not None:                 # every mission cache, the completed story's included, holds its own mission
        from tools import campaign_freeport_roster as roster_worlds
        roster_worlds.story_history(files,None)
    parsed=campaign(files['save.cam'],mission=mission,completed=mission!=MAP,roster=roster,cached_specials=retained,
                    **({}if story is None and mission!=ROCKFALLS_MAP else dict(members=tuple(files))))
    if retained:
        # Visited specials stay campaign history: each must be a party-free original World with its own CAM record.
        from tools import campaign_bunker_load as bunker
        bunker.authored_history(files)
    for name in mission_files(mission,files):
        if name!='save.cam':tactical(files[name],roster=roster,recruit_pool=roster and name.startswith('bunker'))
    assignment(files['ownership.json'],sha(files['save.cam']),roster=roster,party=parsed['party'])
    return parsed


def load(root,checkpoint_id=None):
    root=directory(root)
    if checkpoint_id is None:
        raw,_=read(root/'latest-automatic.json',65536);pointer=json.loads(raw)
        checkpoint_id=pointer['checkpoint_id']
    if not isinstance(checkpoint_id,str) or not re.fullmatch(r'auto-[0-9a-f]{64}',checkpoint_id):
        raise ValueError('Bounded automatic checkpoint ID required')
    target=directory(root/checkpoint_id)
    raw,_=read(target/'checkpoint.json',65536);manifest=json.loads(raw)
    roster=manifest.get('schema')=='fot-coop-checkpoint-2'
    mission=manifest.get('mission')
    if (manifest.get('schema')not in('fot-coop-checkpoint-1','fot-coop-checkpoint-2')
            or manifest.get('kind')!='automatic-successful-mission'
            or mission not in(MAP,FREEPORT_MAP,ROCKFALLS_MAP) and _story(mission)is None or mission!=MAP and not roster):
        raise ValueError('Checkpoint schema/context differs')
    if 'auto-'+sha(encoded(manifest))!=checkpoint_id:raise ValueError('Checkpoint manifest identity differs')
    if set(manifest['files'])!=set((*mission_files(mission,manifest['files']),'ownership.json',
                                    *authored_names(manifest['files']))):
        raise ValueError('Checkpoint file set differs')
    files={}
    for name,expected in manifest['files'].items():
        data,_=read(target/name)
        if dict(bytes=len(data),sha256=sha(data))!=expected:raise ValueError('Checkpoint file identity differs')
        files[name]=data
    validate_checkpoint_files(files,mission=mission,roster=roster)
    return dict(checkpoint_id=checkpoint_id,manifest=manifest,files=files)


def terminal_load(sequence, native_pid, epoch_utc, world, game, client):
    """Identify the original paired Load and Host objects that exported a mission."""
    if (any(type(value) is not int or not 0 < value <= 0xffffffff
            for value in (sequence, native_pid, world, game, client))
            or not isinstance(epoch_utc, str) or not re.fullmatch(r'[0-9a-f]{32}', epoch_utc)):
        raise ValueError('Current Host terminal Load identity required')
    return dict(sequence=sequence, native_pid=native_pid, epoch_utc=epoch_utc,
                world=world, game=game, client=client)


def publish(root,files,receipt,*,roster=False,mission=MAP,completed_load=None):
    if type(roster)is not bool:raise ValueError('Explicit portable roster admission required')
    validate_checkpoint_files(files,mission=mission,roster=roster)
    root=directory(root,create=True)
    story=_story(mission)
    label='M2'if mission==FREEPORT_MAP else'M3'if story is None else f'M{story.number}'
    manifest=dict(schema='fot-coop-checkpoint-2'if roster else'fot-coop-checkpoint-1',kind='automatic-successful-mission',mission=mission,
        files={name:dict(bytes=len(raw),sha256=sha(raw)) for name,raw in files.items()},
        limits=(('Current native one-to-six survivor M1 capture. 'if mission==MAP else
                 'Current native one-to-six survivor completed '+label+' capture. ')
                if roster else'Private initial-original3 M1 capture. ')+
               'Native reported writer success plus bounded '
               'framing/readback; opaque CAM tail is not independently decoded. No full fidelity/rejoin gate.')
    if completed_load is not None:
        if mission not in (MAP, FREEPORT_MAP, ROCKFALLS_MAP) and story is None or not roster:
            raise ValueError('Completed mission Load identity required')
        manifest['completed_load'] = terminal_load(**completed_load)
    checkpoint_id='auto-'+sha(encoded(manifest));target=root/checkpoint_id
    with tempfile.TemporaryDirectory(prefix='.pending-',dir=root) as temporary:
        pending=Path(temporary)
        for name,raw in files.items():write(pending/name,raw)
        write(pending/'checkpoint.json',encoded(manifest));write(pending/'receipt.json',encoded(receipt))
        sync_directory(pending)
        if target.exists():load(root,checkpoint_id)
        else:os.rename(pending,target)
        sync_directory(root)
    # Verify the published immutable bundle before advancing its separate pointer.
    result=load(root,checkpoint_id)
    with tempfile.TemporaryDirectory(prefix='.pointer-',dir=root) as temporary:
        pointer=Path(temporary)/'latest.json';write(pointer,encoded(dict(checkpoint_id=checkpoint_id)))
        os.replace(pointer,root/'latest-automatic.json');sync_directory(root)
    return dict(checkpoint_id=checkpoint_id,path=str(target),manifest_sha256=sha(encoded(manifest)))


def new_bindings(mission):
    """The registered full ID -> original template of every human-controlled Actor in a New Campaign map."""
    entities=native.entity_file(m.parse(mission));bindings={}
    for node in entities.slots.values():
        if not node.table or entities.classes[node.kind]!='Actor':continue
        fields=node.table.fields;owner=fields.get('Player Index')
        if owner is not None and owner.integer()in(1,38):
            bindings[node.index<<16|node.generation]=template_path(fields['EntPath'].string())
    if not 1<=len(bindings)<=6:raise ValueError('Bounded native New input roster required')
    return bindings


class Monitor:
    """One owned host's initial-squad export; caller supplies read-only evidence."""
    story_mission1=False        # V1.2: watching the story Mission 1, first visit or entered again (the loaded path below)
    def __init__(self,source,root,run,image_sha256,initial,*,roster=False,new_mission=None,mission_sha256=None,
                 loaded=None,load_sequence=None,load_request=None,new_variants=None):
        if type(roster)is not bool:raise ValueError('Explicit portable roster admission required')
        if not re.fullmatch(r'[a-z0-9-]{1,48}',run):raise ValueError('Bounded source run required')
        if image_sha256 not in ((ROSTER_IMAGE_SHA,MAP_IMAGE_SHA,INTERMISSION_IMAGE_SHA,
                INITIAL_BUNKER_IMAGE_SHA,BUNKER_RESUME_IMAGE_SHA,BUNKER_EXIT_IMAGE_SHA,
                BUNKER_HANDOFF_IMAGE_SHA,MAP_UPDATES_IMAGE_SHA,BUNKER_GENERAL_IMAGE_SHA,
                LOADED_MISSION_RESUME_IMAGE_SHA,FREEPORT_ROSTER_IMAGE_SHA,FREEPORT_SAVE_IMAGE_SHA,
                FREEPORT_GAMEPLAY_IMAGE_SHA,FREEPORT_SESSION_IMAGE_SHA,
                TACTICAL_SAVE_GUARD_IMAGE_SHA,TERMINAL_OUTCOME_IMAGE_SHA,
                TERMINAL_PROBE_IMAGE_SHA,ENTRY_CAPTURE_IMAGE_SHA,ENTRY_LOAD_IMAGE_SHA,ENTRY_HOST_IMAGE_SHA,ENTRY_RECONNECT_IMAGE_SHA,
                MISSION_ENDING_IMAGE_SHA,MISSION_RESUME_IMAGE_SHA,BUNKER_ENTRY_IMAGE_SHA,ROCKFALLS_ENTRY_IMAGE_SHA,
                ROCKFALLS_ENDING_IMAGE_SHA,ROCKFALLS_RETURN_IMAGE_SHA,NORMAL_ALPHA_V1_IMAGE_SHA,NORMAL_ALPHA_V2_IMAGE_SHA,NORMAL_ALPHA_V3_IMAGE_SHA,NORMAL_ALPHA_V4_IMAGE_SHA,NORMAL_ALPHA_V6_IMAGE_SHA,NORMAL_ALPHA_IMAGE_SHA,NORMAL_ALPHA_WINDOWS_IMAGE_SHA,NORMAL_ALPHA_TERMINAL_IMAGE_SHA,NORMAL_ALPHA_AI_DEADLINE_IMAGE_SHA,NORMAL_ALPHA_M1_AUTO_IMAGE_SHA,NORMAL_ALPHA_SESSION_IMAGE_SHA,NORMAL_ALPHA_FIDELITY_IMAGE_SHA,NORMAL_ALPHA_RECOVERABLE_MAP_IMAGE_SHA,NORMAL_ALPHA_BUNKER_WORLD_IMAGE_SHA,NORMAL_ALPHA_JOIN_BROWSER_IMAGE_SHA,*NORMAL_ALPHA_CARRIAGE_IMAGES)if roster else(IMAGE_SHA,INTEGRATED_IMAGE_SHA)):
            raise ValueError('Exact accepted native export observation image required')
        self.source=directory(source);self.root=Path(root);self.run=run;self.image=image_sha256
        self.initial=initial;self.assignment=None;self.world=None;self.previous=None;self.result=None
        self.roster=roster;self.before=None;self.bindings=None;self.mission_sha256=mission_sha256
        self.mission=MAP;self.loaded=None;self.load_sequence=None;self.owners=None;self.loaded_package_sha256=None
        self.variants=None;self.loaded_m1=False;self.fallen=frozenset()
        self.carriage_baseline = None
        if load_request is not None:
            from tools.campaign_load_host import Request
            if (type(load_request) is not Request or loaded is None or load_sequence is not None
                    or load_request.carried_before is None):
                raise ValueError('Current loaded mission request with its carriage baseline required')
            load_sequence = load_request.sequence
            self.carriage_baseline = dict(native_pid=load_request.native_pid,
                                          epoch_utc=load_request.utc.hex(),
                                          counters=load_request.carried_before)
        if loaded is not None and not roster:raise ValueError('Explicit loaded roster required')
        if roster:
            target=self.root.absolute()
            if (target!=target.resolve()or target==self.source
                    or target in self.source.parents or self.source in target.parents):
                raise ValueError('Separate owned checkpoint storage required')
            if loaded is not None and getattr(loaded,'context',None)==layout.CONTEXT_FIRST_MISSION:
                # Alpha 3.2: a loaded first Mission publishes its completion exactly like a New one, bound to the admitted save's own living soldiers.
                rows=loaded.report.get('actors');package_sha=loaded.report.get('package_sha256');world_sha=loaded.report.get('world_sha256')
                if (type(load_sequence)is not int or not 0<load_sequence<=0xffffffff
                        or not isinstance(rows,list)or not 1<=len(rows)<=6
                        or len({r['native_full_id']for r in rows})!=len(rows)
                        or any(type(r['native_full_id'])is not int or not 0<r['native_full_id']<=0xffffffff
                               or type(r['owner'])is not int or r['owner']not in(1,38)for r in rows)
                        or any(not isinstance(v,str)or not re.fullmatch(r'[0-9a-f]{64}',v)for v in(package_sha,world_sha))):
                    raise ValueError('Complete admitted first-mission load required')
                self.bindings={r['native_full_id']:template_path(r['native_template'])for r in rows}
                # A soldier already dead in the admitted save need not appear in the native party again; every other one must.
                self.fallen={r['native_full_id']for r in rows if type(r.get('hp'))is int and r['hp']<=0}
                self.loaded_m1=True;self.load_sequence=load_sequence;self.loaded_package_sha256=package_sha;self.mission_sha256=world_sha
                return
            if loaded is not None:
                context=getattr(loaded,'context',None)
                accepted=(context==2 and image_sha256 in(
                    MISSION_ENDING_IMAGE_SHA,MISSION_RESUME_IMAGE_SHA,BUNKER_ENTRY_IMAGE_SHA,
                    ROCKFALLS_ENTRY_IMAGE_SHA,ROCKFALLS_ENDING_IMAGE_SHA,ROCKFALLS_RETURN_IMAGE_SHA,NORMAL_ALPHA_V1_IMAGE_SHA,NORMAL_ALPHA_V2_IMAGE_SHA,NORMAL_ALPHA_V3_IMAGE_SHA,NORMAL_ALPHA_V4_IMAGE_SHA,NORMAL_ALPHA_V6_IMAGE_SHA,NORMAL_ALPHA_IMAGE_SHA,NORMAL_ALPHA_WINDOWS_IMAGE_SHA,NORMAL_ALPHA_TERMINAL_IMAGE_SHA,NORMAL_ALPHA_AI_DEADLINE_IMAGE_SHA,NORMAL_ALPHA_M1_AUTO_IMAGE_SHA,NORMAL_ALPHA_SESSION_IMAGE_SHA,NORMAL_ALPHA_FIDELITY_IMAGE_SHA,NORMAL_ALPHA_RECOVERABLE_MAP_IMAGE_SHA,NORMAL_ALPHA_BUNKER_WORLD_IMAGE_SHA,NORMAL_ALPHA_JOIN_BROWSER_IMAGE_SHA,*NORMAL_ALPHA_CARRIAGE_IMAGES)
                    or context==3 and image_sha256 in(ROCKFALLS_ENDING_IMAGE_SHA,ROCKFALLS_RETURN_IMAGE_SHA,NORMAL_ALPHA_V1_IMAGE_SHA,NORMAL_ALPHA_V2_IMAGE_SHA,NORMAL_ALPHA_V3_IMAGE_SHA,NORMAL_ALPHA_V4_IMAGE_SHA,NORMAL_ALPHA_V6_IMAGE_SHA,NORMAL_ALPHA_IMAGE_SHA,NORMAL_ALPHA_WINDOWS_IMAGE_SHA,NORMAL_ALPHA_TERMINAL_IMAGE_SHA,NORMAL_ALPHA_AI_DEADLINE_IMAGE_SHA,NORMAL_ALPHA_M1_AUTO_IMAGE_SHA,NORMAL_ALPHA_SESSION_IMAGE_SHA,NORMAL_ALPHA_FIDELITY_IMAGE_SHA,NORMAL_ALPHA_RECOVERABLE_MAP_IMAGE_SHA,NORMAL_ALPHA_BUNKER_WORLD_IMAGE_SHA,NORMAL_ALPHA_JOIN_BROWSER_IMAGE_SHA,*NORMAL_ALPHA_CARRIAGE_IMAGES))
                if (type(context)is not int or not accepted
                        or type(load_sequence)is not int or not 0<load_sequence<=0xffffffff):
                    raise ValueError('Exact loaded M2/M3 terminal image and native request required')
                story=getattr(getattr(loaded,'mission',None),'number',0)
                mission=loaded.mission.map if story else ROCKFALLS_MAP if context==3 else FREEPORT_MAP
                # V1.2: Mission 1 as a story mission runs on the path of the completed cache and is not an admitted story.
                native_files=dict(loaded.native_files)
                first=story==1 and 'bunker01.sav'not in native_files      # else Mission 1 entered again
                self.story_mission1=story==1
                retained=authored_names(native_files)
                if (story and(context!=3 or (mission!=MAP if story==1 else _story(mission)is None))
                        or set(native_files)!=set((*mission_files(mission,native_files),*retained))):
                    raise ValueError('Complete original loaded-mission input history required')
                campaign(native_files['save.cam'],mission=mission,roster=True,cached_specials=retained,
                         first_mission=first,
                         **(dict(members=tuple(native_files))if story or mission==ROCKFALLS_MAP else{}))
                if retained:
                    from tools import campaign_bunker_load as bunker
                    bunker.authored_history(native_files)
                rows=loaded.report.get('actors')
                if (not isinstance(rows,list)or not 1<=len(rows)<=6
                        or len({r['native_full_id']for r in rows})!=len(rows)
                        or any(type(r['native_full_id'])is not int or not 0<r['native_full_id']<=0xffffffff
                               or type(r['owner'])is not int or r['owner']not in(1,38)for r in rows)):
                    raise ValueError('Complete admitted current mission identities required')
                self.bindings={r['native_full_id']:template_path(r['native_template'])for r in rows}
                self.owners={r['native_full_id']:r['owner']for r in rows}
                package_sha=loaded.report.get('package_sha256')
                if not isinstance(package_sha,str)or not re.fullmatch(r'[0-9a-f]{64}',package_sha):
                    raise ValueError('Exact admitted native package identity required')
                self.loaded=native_files;self.load_sequence=load_sequence;self.mission=mission
                self.loaded_package_sha256=package_sha
                self.mission_sha256=sha(native_files[mission.rsplit('/',1)[-1]])
                return
            if not isinstance(new_mission,bytes)or sha(new_mission)!=mission_sha256:
                raise ValueError('Exact loaded native New mission required')
            self.bindings=new_bindings(new_mission)
            if new_variants is not None:
                # The Host picks one of several co-op New Campaign maps after this monitor exists: bind each by its base name, and adopt the one the
                # native lobby actually named when the live party is first observed.
                self.variants={name.casefold():(sha(raw),new_bindings(raw)) for name,raw in new_variants.items()}

    def observe(self,row):
        if self.loaded is not None:return self.observe_loaded_roster(row)
        if self.roster:return self.observe_roster(row)
        if self.result:return self.result
        if row.get('role')!='host':return dict(status='ignored-guest')
        state=row.get('campaign',{});handoff=state.get('terminal_handoff_raw',[])
        actors=state.get('unarmed',[])
        if (handoff and handoff[0]==0 and len(actors)==3
                and {a['internal_key']:a['owner'] for a in actors}==KEYS
                and len({a['full_id'] for a in actors})==3
                and state.get('mode')==1
                and state.get('current_mission')=='campaigns/missions/core/mission01.mis'):
            self.world=int(state['world'],16)
            self.assignment=[dict(internal_key=a['internal_key'],pre_terminal_owner=a['owner'],
                human_role='guest' if a['owner']==38 else 'host',source_native_full_id=a['full_id'])
                for a in sorted(actors,key=lambda a:a['internal_key'])]
        writer=row.get('native_save_result',[])
        if (len(handoff)!=21 or handoff[0]!=3 or handoff[2:5]!=[2,0,0]
                or len(writer)!=2 or writer[1]!=1 or writer[0]&255!=1 or self.assignment is None):
            self.previous=None
            return dict(status='waiting-for-native-success')
        if handoff[1]!=self.world or state.get('world')!=hex(self.world):
            self.previous=None
            return dict(status='not-published',reason='Native export World changed')
        try:
            files={};stamps={}
            for name in FILES:files[name],stamps[name]=read(self.source/name)
            if any(stamps[name]==self.initial.get(name) for name in FILES):
                raise ValueError('Native output has not replaced the prelaunch checkpoint')
            parsed=campaign(files['save.cam']);world=tactical(files['mission01.sav'])
            current={name:sha(raw) for name,raw in files.items()}
            sample=dict(hashes=current,signatures=stamps)
            if sample!=self.previous:
                self.previous=sample
                return dict(status='waiting-for-stable-pair',files=current)
            ownership=dict(schema='fot-coop-ownership-1',scope='Private automatic initial-squad checkpoint',
                campaign_sha256=current['save.cam'],source_run=self.run,
                source_actor_keys_and_assignments=self.assignment,native_campaign_actor_owner_after_export=1,
                runtime_assignment_restored=False)
            files['ownership.json']=encoded(ownership)
            receipt=dict(source_run=self.run,executable_sha256=self.image,host_observation=row,
                         source_signatures=stamps,campaign=parsed,tactical=world)
            self.result=dict(status='published',**publish(self.root,files,receipt))
        except (OSError,ValueError,KeyError,TypeError,struct.error) as error:
            self.previous=None
            return dict(status='not-published',reason=str(error))
        return self.result

    def observe_roster(self,row):
        """Fresh real-New M1 only; current identities and immutable native bytes.

        Source mission records supply templates for their registered full IDs;
        actual native player lists supply current control and casualties. Match
        survivors to unique native templates, then bind the exact portable blob
        and ordinal. Ambiguous templates refuse; captions are never identities.
        """
        if row.get('role')!='host':return dict(status='ignored-guest')
        if self.result:return self.result
        def forget():
            self.assignment=None;self.before=None;self.world=None;self.previous=None
        census=row.get('startup_census',{})
        if not isinstance(census,dict):
            forget();return dict(status='waiting-for-native-success')
        raw=census.get('m1_handoff',[]);flow=census.get('coop_flow',{})
        if (not isinstance(raw,list)or len(raw)!=104
                or any(type(v)is not int or not 0<=v<=255 for v in raw)):
            forget();return dict(status='waiting-for-native-success')
        if self.loaded_m1:
            episode=census.get('session_lifecycle',{});request=census.get('coop_load_host',{})
            eligible=(isinstance(episode,dict)and type(episode.get('episode'))is int and episode['episode']>0
                and episode.get('load_episode')==1 and episode.get('new_episode')==0 and episode.get('join_episode')==0
                and isinstance(request,dict)and request.get('state')==3 and request.get('sequence')==self.load_sequence)
        elif self.image in (NORMAL_ALPHA_SESSION_IMAGE_SHA,NORMAL_ALPHA_FIDELITY_IMAGE_SHA,NORMAL_ALPHA_RECOVERABLE_MAP_IMAGE_SHA,NORMAL_ALPHA_BUNKER_WORLD_IMAGE_SHA,NORMAL_ALPHA_JOIN_BROWSER_IMAGE_SHA,*NORMAL_ALPHA_CARRIAGE_IMAGES):
            episode=census.get('session_lifecycle',{})
            eligible=(isinstance(flow,dict)and flow.get('intent')==1
                and isinstance(episode,dict)and type(episode.get('episode'))is int
                and episode['episode']>0 and episode.get('new_episode')==1
                and episode.get('join_episode')==0 and episode.get('load_episode')==0)
        else:
            # Preserve exact historical replay contracts; new images use only
            # the owned current episode plus genuine native completion below.
            eligible=(isinstance(flow,dict)and all(type(flow.get(k))is int and flow[k]==v
                for k,v in (('new_clicks',1),('load_attempts',0),('intent',1))))
        if not eligible:
            forget();return dict(status='waiting-for-real-new',reason='No current Host New campaign episode')
        try:
            terminal=list(struct.unpack('<26I',bytes(raw)))
            state=row.get('campaign',{})
            if terminal[0]==0:
                if (state.get('mode')!=1
                        or state.get('multiplayer')!=1
                        # After a tactical Save (or a Load) the engine names the saved World as the current mission.
                        or state.get('current_mission')not in('campaigns/missions/core/mission01.mis',MAP)):
                    forget()
                    return dict(status='waiting-for-real-new')
                world=census.get('world');actors=census.get('goal04_runtime',{}).get('party',[])
                if (type(world)is not int or not world or state.get('world')!=hex(world)
                        or not isinstance(actors,list)or not 1<=len(actors)<=6
                        or any(not isinstance(a,dict)for a in actors)):
                    raise ValueError('Current native New World and party required')
                if self.variants is not None:
                    named=state.get('coop_flow')
                    name=named.get('map_name')if isinstance(named,dict)else None
                    if not isinstance(name,str)or name.casefold()not in self.variants:
                        raise ValueError('The native New map is not a supported co-op New Campaign map')
                    self.mission_sha256,self.bindings=self.variants[name.casefold()]
                ids=set();survivors=[]
                for actor in actors:
                    ident=actor.get('full_id');owner=actor.get('owner');hp=actor.get('hp')
                    if (type(ident)is not int or ident not in self.bindings or ident in ids
                            or type(owner)is not int or owner not in(1,38)or type(hp)is not int):
                        raise ValueError('Current native full IDs and owners differ from New input')
                    ids.add(ident)
                    if hp>0:
                        survivors.append(dict(internal_key=f'actor:{ident:08x}',source_native_full_id=ident,
                            pre_terminal_owner=owner,human_role='guest'if owner==38 else'host',
                            native_template=self.bindings[ident],hp=hp))
                if set(self.bindings)-ids-set(self.fallen):raise ValueError('Complete native New cohort required')
                if not survivors:raise ValueError('No living soldier to checkpoint')
                if len({a['native_template']for a in survivors})!=len(survivors):
                    raise ValueError('Ambiguous native survivor templates; no ownership guessed')
                self.world=world;self.assignment=survivors;self.before=json.loads(encoded(row))
            if (terminal[0]!=3 or terminal[2:5]!=[2,0,0]or terminal[22]!=1
                    or terminal[21]&255!=1 or self.assignment is None):
                self.previous=None
                return dict(status='waiting-for-native-success')
            if (terminal[1]!=self.world or type(census.get('world'))is not int
                    or census['world']not in(0,self.world)):
                forget()
                raise ValueError('Native export World changed')
            files={};stamps={}
            for name in FILES:files[name],stamps[name]=read(self.source/name)
            if any(stamps[n]==self.initial.get(n)for n in FILES):
                raise ValueError('Native output has not replaced prelaunch input')
            parsed=campaign(files['save.cam'],roster=True);cached=tactical(files['mission01.sav'],roster=True)
            # Preserve native HP/blob; the asynchronous pre-export census may
            # precede original regeneration. Loaded-M2 terminal rows are stricter.
            bound=bind_portable_survivors(parsed['party'],self.assignment)
            current={name:sha(value)for name,value in files.items()}
            sample=dict(hashes=current,signatures=stamps)
            if sample!=self.previous:
                self.previous=sample
                return dict(status='waiting-for-stable-pair',files=current)
            ownership=dict(schema='fot-coop-portable-ownership-1',campaign_sha256=current['save.cam'],
                source_run=self.run,source_mission_sha256=self.mission_sha256,
                source_actor_keys_and_assignments=bound,native_campaign_actor_owner_after_export=1,
                runtime_assignment_restored=False)
            files['ownership.json']=encoded(ownership)
            receipt=dict(source_run=self.run,executable_sha256=self.image,source_mission_sha256=self.mission_sha256,
                pre_export_observation=self.before,host_observation=row,source_signatures=stamps,
                stable_pair_samples=2,campaign=parsed,tactical=cached,
                limits='Fresh native New M1 survivor capture; template ambiguity refuses. '
                       'No arbitrary imported roster, continuation or full character fidelity acceptance.')
            self.result=dict(status='published',**publish(self.root,files,receipt,roster=True))
            return self.result
        except (OSError,ValueError,KeyError,TypeError,struct.error)as error:
            self.previous=None
            # A failed pre-terminal census must not retain an older live cohort.
            if 'terminal'in locals()and terminal[0]==0:forget()
            return dict(status='not-published',reason=str(error))

    def observe_loaded_roster(self,row):
        """Loaded M2/M3: existing native merge/writer and stable publication."""
        if row.get('role')!='host':return dict(status='ignored-guest')
        if self.result:return self.result
        census=row.get('startup_census',{})
        try:
            if not isinstance(census,dict):raise ValueError('Current native census required')
            request=census.get('coop_load_host',{});carried=request.get('carried',{})
            context=3 if self.mission==MAP or self.mission==ROCKFALLS_MAP or _story(self.mission)is not None else 2
            active=self.mission.rsplit('/',1)[-1]
            if self.carriage_baseline is None:
                # Archived diagnostics only recorded absolute carriage counters.
                paired = all(type(carried.get(k)) is int and carried[k] >= 1 for k in ('host', 'guest'))
            else:
                from tools.campaign_freeport_departure import paired_carriage
                paired = paired_carriage({'carriage_baseline': self.carriage_baseline}, request)
            if (request.get('state')!=3 or request.get('sequence')!=self.load_sequence
                    or census.get('unified_context')!=context or not paired):
                raise ValueError('Current paired native loaded-mission request required')
            terminal=census.get('goal05_mission_handoff',{})
            barrier=census.get('goal05_runtime_debrief',{})
            actors=census.get('goal04_runtime',{}).get('party',[])
            if (actors and {a.get('full_id'):a.get('owner')for a in actors}==self.owners
                    and row.get('campaign',{}).get('multiplayer')==1):
                self.before=json.loads(encoded(row))
            writer=terminal.get('writer_result')
            if (terminal.get('state')not in(4,6)or terminal.get('role')!=1
                    or terminal.get('writer_calls')!=1 or type(writer)is not int
                    or not 0<=writer<=0xffffffff or writer&255!=1
                    or terminal.get('error')!=0 or terminal.get('qualification_step')!=5
                    or terminal.get('terminal_phase')!=2 or barrier.get('terminal_phase')!=2
                    or barrier.get('state')!=1 or barrier.get('local_done')!=1):
                self.previous=None;return dict(status='waiting-for-native-success')
            world=terminal.get('world');client=terminal.get('client')
            if (type(world)is not int or not 0<world<=0xffffffff or census.get('world')not in(0,world)
                    or carried.get('world')!=world or barrier.get('world')!=world
                    or type(client)is not int or not 0<client<=0xffffffff
                    or barrier.get('client')!=client or barrier.get('game')!=terminal.get('game')
                    or census.get('coop_flow',{}).get('client')!=client):
                raise ValueError('Same native host World/Client required through export')
            rows=terminal.get('original_roster')
            if (not isinstance(rows,list)or any(not isinstance(a,dict)for a in rows)
                    or len(rows)!=len(self.bindings)
                    or terminal.get('count')!=len(rows)
                    or {a.get('full_id'):a.get('owner')for a in rows}!=self.owners
                    or len({a.get('full_id')for a in rows})!=len(rows)
                    or any(type(a.get('hp'))is not int for a in rows)):
                raise ValueError('Complete native pre-transfer mission cohort required')
            survivors=[dict(internal_key=f'actor:{a["full_id"]:08x}',source_native_full_id=a['full_id'],
                pre_terminal_owner=a['owner'],human_role='guest'if a['owner']==38 else'host',
                native_template=self.bindings[a['full_id']],hp=a['hp'])for a in rows if a['hp']>0]
            if (not survivors or terminal.get('living_count')!=len(survivors)
                    or terminal.get('transfers')!=sum(a['pre_terminal_owner']==38 for a in survivors)):
                raise ValueError('One complete living-soldier native transfer required')
            files={};stamps={}
            for name in (*mission_files(self.mission,self.loaded),*authored_names(self.loaded)):
                files[name],stamps[name]=read(self.source/name)
            if any(stamps[n]==self.initial.get(n)for n in ('save.cam',active)):
                raise ValueError('Fresh native mission CAM/World output required')
            for name in self.loaded:
                if name in ('save.cam',active):continue
                if files[name]!=self.loaded[name]:raise ValueError('Earlier native campaign history changed: '+name)
            # Mission 1's plain parse (without ``first_mission``) is what demands its completion, on its first visit and
            # (V1.2) when it is entered again; ``completed`` is for the later missions only.
            parsed=campaign(files['save.cam'],mission=self.mission,completed=self.mission!=MAP,roster=True,
                            cached_specials=authored_names(files),
                            **({}if _story(self.mission)is None and self.mission!=ROCKFALLS_MAP
                               else dict(members=tuple(files))))
            cached=tactical(files[active],roster=True)
            bound=bind_portable_survivors(parsed['party'],survivors,exact_hp=True)
            current={name:sha(raw)for name,raw in files.items()}
            sample=dict(hashes=current,signatures=stamps)
            if sample!=self.previous:
                self.previous=sample;return dict(status='waiting-for-stable-pair',files=current)
            files['ownership.json']=encoded(dict(schema='fot-coop-portable-ownership-1',
                campaign_sha256=current['save.cam'],source_run=self.run,
                source_mission_sha256=self.mission_sha256,source_actor_keys_and_assignments=bound,
                native_campaign_actor_owner_after_export=1,runtime_assignment_restored=False))
            receipt=dict(source_run=self.run,executable_sha256=self.image,load_sequence=self.load_sequence,
                loaded_package_sha256=self.loaded_package_sha256,
                source_mission_sha256=self.mission_sha256,pre_export_observation=self.before,
                native_terminal=terminal,native_debrief=barrier,source_signatures=stamps,
                stable_pair_samples=2,campaign=parsed,tactical=cached,
                limits='Current loaded mission immutable native completion; subsequent Bunker/cold continuation requires native proof.')
            completed_load = None
            if self.carriage_baseline is not None:
                receipt['carriage_baseline'] = self.carriage_baseline
                completed_load = terminal_load(self.load_sequence, request['native_pid'],
                                               request['epoch_utc'], world, terminal['game'], client)
            self.result=dict(status='published',**publish(self.root,files,receipt,roster=True,
                             mission=self.mission,completed_load=completed_load))
            return self.result
        except(OSError,ValueError,KeyError,TypeError,struct.error)as error:
            self.previous=None;return dict(status='not-published',reason=str(error))


def stage(root,current,checkpoint_id=None):
    snapshot=load(root,checkpoint_id);current=Path(current).absolute()
    root=directory(root)
    if current.name!='$$current$$' or current==root or root in current.parents or current in root.parents:
        raise ValueError('Native current directory must be separate from checkpoint storage')
    current=directory(current,create=True)
    # Replace private disposable native files atomically, breaking hardlinks and
    # leaving any original symlink target untouched. Manual save files are absent.
    with tempfile.TemporaryDirectory(prefix='.resume-',dir=current) as temporary:
        for name in (*mission_files(snapshot['manifest']['mission'],snapshot['files']),*authored_names(snapshot['files'])):
            raw=snapshot['files'][name];target=Path(temporary)/name;write(target,raw)
            os.replace(target,current/name)
        sync_directory(current)
    return dict(checkpoint_id=snapshot['checkpoint_id'],files=snapshot['manifest']['files'])
