"""Validate native mode-zero campaign saves against a qualified encounter return."""
from dataclasses import dataclass
import json
import re
from types import MappingProxyType

from tools import campaign_bunker_load as load
from tools import campaign_checkpoint as checkpoint
from tools import campaign_freeport_departure as departure
from tools.campaign_load_payload import MAX_PACKAGE
from tools.campaign_roster_format import CONTEXT_WORLD_MAP


@dataclass(frozen=True)
class Prepared:
    native_files: object
    report: dict


@dataclass(frozen=True)
class ColdLoad(Prepared):
    context = CONTEXT_WORLD_MAP

    def lobby_rows(self):
        """Bind the portable Warrior and the previous export IDs as lobby data.

        These rows authenticate preparation and delivery. The map has no live
        tactical actors. The next original admission must bind fresh IDs.
        """
        from tools import campaign_warrior
        party=self.report['campaign']['party'].values()
        campaign_warrior.bind_role(self.report.get('warrior'),self.report['members']['mission01.sav'],party)
        rows=sorted(self.report['party'],key=lambda row:row['source_native_full_id'])
        return tuple((row['source_native_full_id'],row['pre_terminal_owner'],i)
                     for i,row in enumerate(rows))


SCHEMA='fot-coop-world-map-1'
LOAD_SCHEMA='fot-coop-world-map-load-1'


def prepare(raw):
    """Read one native map package. The stock loader still owns the opaque tail."""
    if type(raw) is not bytes or not 0 < len(raw) <= MAX_PACKAGE:
        raise ValueError('Bounded original world-map save required')
    files = load.members(raw, world_map=True)
    prefix = load.campaign_prefix(files['save.cam'], files, active='',
                                  returned_encounter=True, recovery_fields=True)
    completion = prefix['completion']
    if completion['M1'] != 'TRUE':
        raise ValueError('World-map recovery requires the original completed first mission')
    from tools.mission_random_encounter_continuation import _authored_history
    authored = _authored_history(files)
    load.check_retained_bunkers(files)
    # The shared CAM parser requires a visited cache for every completed
    # mission. Keep additional original visited caches if the writer retained
    # them, and qualify every member against the return before publication.
    for name in set(files)-{'save.cam'}-authored.keys():
        world = load.b.native.saved_world(files[name])
        if world.version != '70' or load.b.native.entity_file(world).limit > 8192:
            raise ValueError('Bounded native world-map cache required')
    return Prepared(MappingProxyType(files), dict(
        package_sha256=checkpoint.sha(raw), campaign=prefix,
        members={name:checkpoint.sha(data) for name,data in files.items()},
        authored_history=authored))


# The map view and party position travel with the live map after an encounter returns (verified on the Nov 23
# playtest data: the writer output differs from the return export only there). Everything that conserves campaign
# state - discovery, portable party, variables and location records - stays an exact comparison.
LIVE_MAP_FIELDS = frozenset({'world_map_xy'})


def _conserved(fields):
    return {key: value for key, value in fields.items() if key not in LIVE_MAP_FIELDS}


def validate_returned(raw, exported, *, returned_cache):
    """Require conservation across an actual native return and native map write.

    The caller supplies the stable files from the independently verified
    return, before the map writer runs. Publication and Load remain separate.
    """
    if (returned_cache != 'random.sav' and checkpoint.special_cache_code(returned_cache) is None
            or returned_cache not in exported or 'save.cam' not in exported):
        raise ValueError('Exact original encounter return required')
    resume = prepare(raw)
    expected = set(exported)-{'random.sav'}
    if (set(resume.native_files) != expected
            or any(resume.native_files[name] != exported[name] for name in expected-{'save.cam'})):
        raise ValueError('World-map writer changed the retained native caches')
    returned = load.campaign_prefix(exported['save.cam'], exported, active=returned_cache,
                                    returned_encounter=True, recovery_fields=True)
    if (_conserved(resume.report['campaign']['recovery_fields'])
            != _conserved(returned['recovery_fields'])):
        raise ValueError('World-map writer changed the returned map or portable soldiers')
    return resume


def normalize_returned(raw, exported, encounter, admitted, *, admitted_sha256, casualties=frozenset()):
    """Use the native mode-zero CAM and replace just its proven authored cache."""
    from tools.campaign_authored_cache import normalize_authored
    from tools.mission_random_encounter_continuation import Prepared as Encounter
    if (type(encounter) is not Encounter or type(admitted) is not bytes
            or not departure.digest(admitted_sha256) or checkpoint.sha(admitted)!=admitted_sha256):
        raise ValueError('Exact admitted authored World digest required')
    name=encounter.active_cache
    if checkpoint.special_cache_code(name) is None or name not in exported:
        raise ValueError('Verified authored return required')
    if type(raw) is not bytes or not 0<len(raw)<=MAX_PACKAGE:
        raise ValueError('Bounded original world-map save required')
    original=load.members(raw,world_map=True)
    expected=set(exported)-{'random.sav'}
    if (original.keys()!=expected
            or any(original[member]!=exported[member] for member in expected-{'save.cam'})):
        raise ValueError('World-map writer changed the retained native caches')
    # A party soldier may stay as a corpse only if the native terminal census of this return reports it dead.
    cache=normalize_authored(exported[name],encounter,admitted,casualties)
    normalized=dict(exported,**{name:cache})
    selectable=load.replace_save_member(raw,name,cache)
    verified=validate_returned(selectable,normalized,returned_cache=name)
    if (verified.native_files['save.cam']!=original['save.cam']
            or verified.native_files.keys()!=original.keys()):
        raise ValueError('Authored recovery changed the original native map package')
    return selectable, MappingProxyType(normalized)


def _receipt(prepared, committed, departure_id):
    campaign=prepared.report['campaign']
    members=prepared.report['members']
    if (departure.destination(campaign['completion'])!=committed.get('destination_context',2)
            or {name:members[name]for name in load.retained_bunkers(members)}!=departure.bunker_pins(committed)
            or {name:members[name]for name in departure.story_caches(members)}!=departure.story_pins(committed)
            or members['mission01.sav']!=committed['mission01_sha256']
            or members.get('mission02.sav')!=committed.get('mission02_sha256')
            or ('mission03_sha256' in committed or committed.get('destination_context')==departure.POST_STORY)
            and members.get('mission03.sav')!=committed.get('mission03_sha256')
            or prepared.report['authored_history']!=committed.get('authored_history',{})):
        raise ValueError('World-map package differs from committed encounter history')
    owners={row['native_template']:row for row in committed['rows']}
    party=campaign['party']
    if len(owners)!=len(party) or owners.keys()!={row['native_template'] for row in party.values()}:
        raise ValueError('Committed ownership differs from portable map party')
    return dict(schema=SCHEMA,package_sha256=prepared.report['package_sha256'],
        departure_id=departure_id,members=members,
        party=[dict(owners[row['native_template']],portable_index=row['portable_index'],
                    portable_entity_sha256=row['entity_sha256']) for row in party.values()])


def load_receipt(root,raw):
    """Rebind a private selectable package to the exact committed owners."""
    prepared=prepare(raw)
    root=checkpoint.directory(root)
    path=root/('map-'+prepared.report['package_sha256']+'.json')
    data,_=checkpoint.read(path,65536)
    record=json.loads(data,object_pairs_hook=load.unique_object)
    if not isinstance(record,dict) or type(record.get('departure_id')) is not str:
        raise ValueError('Exact world-map receipt required')
    departure_id=record['departure_id']
    # Validate the basename before any attempt to read it from the directory.
    if not re.fullmatch(departure.NAME,departure_id):
        raise ValueError('Exact world-map departure identity required')
    committed=departure.load(root/departure_id)
    expected=_receipt(prepared,committed,departure_id)
    if data!=checkpoint.encoded(expected):
        raise ValueError('World-map receipt differs from committed ownership')
    for name in prepared.report['authored_history']:
        if departure.prior_authored(root,committed,name)!=prepared.native_files[name]:
            raise ValueError('Retained authored map cache differs from the selected package')
    return prepared,expected


def load_ownership(root,raw):
    """Frame a local map resume only after immutable owner and history readback."""
    _,receipt=load_receipt(root,raw)
    committed=departure.load(checkpoint.directory(root)/receipt['departure_id'])
    return checkpoint.encoded(dict(schema=LOAD_SCHEMA,receipt=receipt,departure=committed))


def prepare_load(raw,ownership):
    """Check the exact map and owners from an independently bound Host delivery."""
    if type(ownership) is not bytes or not 0<len(ownership)<=65536:
        raise ValueError('Bounded world-map Load ownership required')
    details=json.loads(ownership,object_pairs_hook=load.unique_object)
    if (not isinstance(details,dict) or set(details)!={'schema','receipt','departure'}
            or details['schema']!=LOAD_SCHEMA):
        raise ValueError('Exact world-map Load ownership framing required')
    committed=departure.validate(details['departure'])
    prepared=prepare(raw)
    departure_id='depart-'+checkpoint.sha(checkpoint.encoded(committed))+'.json'
    receipt=_receipt(prepared,committed,departure_id)
    canonical=checkpoint.encoded(dict(schema=LOAD_SCHEMA,receipt=receipt,departure=committed))
    if ownership!=canonical:
        raise ValueError('Delivered world-map Load ownership differs')
    report=dict(prepared.report,party=receipt['party'],departure_id=departure_id)
    if 'warrior' in committed:
        report['warrior']=committed['warrior']
    return ColdLoad(prepared.native_files,report)


def _store_receipt(root,raw,exported,record,returned_cache):
    from tools.mission_random_encounter_continuation import AUTHORED_PATTERN
    prepared=validate_returned(raw,exported,returned_cache=returned_cache)
    departure.validate(record)
    returned=record.get('encounter_return',{})
    special=AUTHORED_PATTERN.fullmatch(returned.get('original_path',''))
    expected_cache='random.sav' if special is None else checkpoint.special_cache_name(special[1])
    if (returned_cache.casefold()!=expected_cache.casefold()
            or returned.get('campaign_sha256')!=checkpoint.sha(exported['save.cam'])
            or returned.get('world_sha256')!=checkpoint.sha(exported[returned_cache])):
        raise ValueError('World-map save must follow the exact committed native return')
    departure_id='depart-'+checkpoint.sha(checkpoint.encoded(record))+'.json'
    receipt=_receipt(prepared,record,departure_id)
    # Install the ownership receipt before exposing the chooser entry.
    # A partial transaction remains invisible and an exact retry is safe.
    package_sha=receipt['package_sha256']
    departure.publish_record(root,'map-'+package_sha+'.json',checkpoint.encoded(receipt))
    departure.publish(root,record,authored_files=exported)
    if load_receipt(root,raw)[1]!=receipt:
        raise ValueError('World-map receipt readback differs')
    return package_sha


def retain_manual(root,raw,departure_id):
    """The receipt of a Host's own world-map save, bound to the committed departure of the live campaign.

    The package must hold exactly the Worlds and the portable party that departure pinned (``_receipt``); map position,
    date, healing and discovery travel with the save as in single player.
    """
    prepared=prepare(raw)
    root=checkpoint.directory(root)
    if not isinstance(departure_id,str) or not re.fullmatch(departure.NAME,departure_id):
        raise ValueError('Exact world-map departure identity required')
    committed=departure.load(root/departure_id)
    expected=set(departure_members(committed))
    if set(prepared.native_files)!=expected:
        raise ValueError('World-map save holds other Worlds than the committed departure')
    receipt=_receipt(prepared,committed,departure_id)
    package_sha=receipt['package_sha256']
    departure.publish_record(root,'map-'+package_sha+'.json',checkpoint.encoded(receipt))
    if load_receipt(root,raw)[1]!=receipt:
        raise ValueError('World-map receipt readback differs')
    return package_sha


def recover_manual(root,raw):
    """Qualify a world-map save that has no receipt, from its own contents and the committed departures.

    The launcher publishes a receipt as it sees each save, but two saves between observations, or a game closed right
    after a save, leave a good file without one.  The receipt is determined by the package and a departure: the same
    checks as ``retain_manual`` are tried against every committed departure, and the save qualifies only when all that
    accept it give the same owners and campaign stage.  False: not a world-map package, or no departure accepts it (the
    ordinary Load then refuses it as before).
    """
    try:
        prepared=prepare(raw)
    except (ValueError,LookupError):
        return False
    root=checkpoint.directory(root)
    paths=sorted(path for path in root.iterdir()if re.fullmatch(departure.NAME,path.name))
    if len(paths)>departure.MAX_RECORDS:raise ValueError('Bounded departure search required')
    matches={}
    for path in paths:
        try:
            committed=departure.load(path)
            if set(prepared.native_files)!=departure_members(committed):continue
            receipt=_receipt(prepared,committed,path.name)
            for name in prepared.report['authored_history']:
                if departure.prior_authored(root,committed,name)!=prepared.native_files[name]:
                    raise ValueError('Retained authored map cache differs')
        except (ValueError,LookupError,OSError):
            continue
        # Ownership only.  The soldiers' runtime handles differ between sessions, and only a mission-return departure
        # names a completed mission (an encounter return after it does not); the stage is fixed by _receipt's checks.
        party=[{key:value for key,value in row.items()if key!='source_native_full_id'}for row in receipt['party']]
        meaning=checkpoint.encoded(dict(party=party,warrior=committed.get('warrior'),
            destination=committed.get('destination_context',2)))
        matches.setdefault(meaning,path.name)
    if not matches:return False
    if len(matches)!=1:raise ValueError('World-map save matches departures that differ in owners or stage')
    retain_manual(root,raw,next(iter(matches.values())))
    return True


def departure_members(committed):
    """The campaign members a world-map save made after this departure holds."""
    from tools.campaign_intermission_ownership import departure_pins
    return {'save.cam',*departure_pins(committed)}


def retain(root,raw,exported,record,*,returned_cache):
    """Keep a verified map package private pending paired cold Load admission."""
    package_sha=_store_receipt(root,raw,exported,record,returned_cache)
    return departure._publish_immutable(root,'map-native-'+package_sha+'.sav',raw,MAX_PACKAGE)


def publish(app,root,raw,exported,record,*,returned_cache):
    """Publish a qualified native mode-zero save and its ownership create-only."""
    from tools.campaign_m1_auto_worker import publish_save
    package_sha=_store_receipt(root,raw,exported,record,returned_cache)
    return publish_save(app,'FOTCoopAuto-Map-'+package_sha+'.sav',raw)
