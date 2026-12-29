"""Prepare the native World from a single Host-generated original encounter."""
from collections import Counter
from dataclasses import dataclass
from io import BytesIO
import json
import re
import struct
from types import MappingProxyType
from zipfile import ZipFile

from tools import campaign_bunker_load as load
from tools import campaign_checkpoint as checkpoint
from tools import campaign_freeport_departure as departure
from tools import campaign_warrior as warrior
from tools.campaign_intermission_ownership import bind_rows
from tools import mission_freeport_continuation as native


LANDSCAPE_STEM = 'campaigns/missions/random/missionY'
SOURCE_PATTERN = re.compile(re.escape(LANDSCAPE_STEM) + r'(0[1-9]|[1-3][0-9]|4[0-2])\.mis')
AUTHORED_PATTERN = re.compile(r'campaigns/missions/special/[Mm]ission([TZ][0-9]{2})\.mis', re.ASCII)
BASE_NAME = 'missions/alpha02-continuation/Encounter-Base.mis'
ARCHIVE_SHA = 'bf6e8e9719cf86e4b84973f46996bc5c4300f4f5a17fe8cdd83be66ae9af89ee'
ORIGINAL_TEAM_NAMES = tuple(f'Team {index}' for index in range(1, 9))
ZONE = b'<world_zone>\x002\0'
MAP_MANAGER = b'<mapManager>\0'
LANDSCAPE_LOBBY_TAIL = bytes.fromhex('040000002e74787400000000000000000000000000000101')


def owner_of(fields, authored):
    """The controller index of a generated Actor.

    Several original authored encounters place ambient actors without a ``Player Index`` property (Z19's brahmin, Z23's
    citizen, ten of Z24's twelve actors).  The game files such an actor under controller 0 (the map's scenery controller):
    the story missions' map units carry no field either (``campaign_story_scenery_gate``) and an authored encounter's controller
    set is compared with the original map's afterwards.  An authored encounter therefore reads a missing field as controller 0;
    every other World (the ordinary landscapes) still requires the field, as before."""
    if authored and 'Player Index' not in fields:
        return 0
    return fields['Player Index'].integer()


def party_member(fields, authored):
    """A controller 1 Actor that belongs to the travelling party.

    A party soldier killed in an authored encounter stays on its map as a corpse, as in the original game: its
    authored cache keeps it on controller 1 (the single player's controller), dead, with its equipment.  That corpse
    never travels again, so it is campaign history, not party: on a later visit or a retained history check only the
    living controller 1 Actors are the party.  Found natively on Z04 (final campaign content preparation, 2026-12-21):
    the Guest's soldier died there and the cache was refused, which stranded both players on the world map.  A corpse is
    an Actor with the native dead flag set; a non-positive HP without it still counts (and is then refused as a party
    member that is not alive).  The ordinary landscapes keep their previous rule (their World is never retained)."""
    if owner_of(fields, authored) != 1:
        return False
    return not authored or not checkpoint.marked_dead(fields)


def authored_base_name(cache, *, authored_mode=3):
    """Keep the derived terrain identity stable and distinct for each original map."""
    code = checkpoint.special_cache_code(cache)
    if code is None or type(authored_mode) is not int or authored_mode not in (1,3):
        raise ValueError('Exact original authored cache name required')
    separator='_' if authored_mode==1 else '-'
    return f'missions/alpha02-continuation/Encounter{separator}{code}.mis'


def native_package(raw, *, authored_special=None):
    cache = authored_special if authored_special is not None else 'random.sav'
    files = load.members(raw, encounter=authored_special is None, authored_special=authored_special)
    prefix = load.campaign_prefix(files['save.cam'], files, active=cache)
    if prefix['completion']['M1'] != 'TRUE':
        raise ValueError('Encounter requires original completed-M1 campaign history')
    return files, prefix


def _authored_history(files, active_cache=None):
    history={}
    for name,raw in files.items():
        code=checkpoint.special_cache_code(name)
        if code is None or name==active_cache:
            continue
        _,path,_,_,_,_,_,_,party,_=_inspect_world(raw,authored=True)
        original=f'campaigns/missions/special/Mission{code}.mis'
        if path.casefold()!=original.casefold() or party:
            raise ValueError('Persistent authored World must match its original party-free cache')
        history[name]=checkpoint.sha(raw)
    return history


def prepare_capture(raw, archive, mp22, *, original_path, departure_record):
    """Bind a freshly captured original World to the departing co-op squad."""
    if type(original_path) is not str:
        raise ValueError('Selected original encounter path required')
    authored = AUTHORED_PATTERN.fullmatch(original_path)
    cache = checkpoint.special_cache_name(authored[1]) if authored else None
    owners = capture_ownership(raw, departure_record, authored_special=cache)
    prepared = prepare(raw, owners, authored_special=cache)
    if prepared.path != original_path:
        raise ValueError('Generated encounter differs from the native map selection')
    return build_bytes(prepared.native_files[prepared.active_cache], prepared.native_files['save.cam'],
                       archive, mp22, original_path=prepared.path, bindings=prepared.bindings,
                       authored=authored is not None)


def capture_ownership(raw, departure_record, *, authored_special=None,
                      authored_mode=3, previous_cache=None):
    """Derive exact current owners from the immutable departure and saved World."""
    if (type(authored_mode) is not int or authored_mode not in (1,3)
            or (authored_mode==1)!=(previous_cache is not None)
            or authored_mode==1 and authored_special is None):
        raise ValueError('Explicit original authored visit or revisit provenance required')
    cache = authored_special if authored_special is not None else 'random.sav'
    files, prefix = native_package(raw, authored_special=authored_special)
    departure.validate(departure_record)
    context = departure.destination(prefix['completion'])
    history = {'mission01.sav': departure_record.get('mission01_sha256')}
    for name in departure.history_members(context):
        history[name] = departure_record.get(name[:-4] + '_sha256')
    history.update(departure.bunker_pins(departure_record))
    history.update(departure.story_pins(departure_record))
    authored_history=_authored_history(files,cache)
    committed_history=dict(departure_record.get('authored_history',{}))
    revisited=committed_history.pop(cache,None) if authored_mode==1 else None
    if (departure_record.get('destination_context', 2) != context
            or set(files) != {*history, 'save.cam', cache, *authored_history}
            or committed_history!=authored_history
            or any(checkpoint.sha(files[name]) != digest
                   for name, digest in history.items())):
        raise ValueError('Generated encounter does not match the committed Bunker departure')
    if authored_mode==1:
        if (type(previous_cache) is not bytes or revisited is None
                or checkpoint.sha(previous_cache)!=revisited
                or checkpoint.sha(files[cache])==revisited):
            raise ValueError('Prior stock authored cache must match the committed revisit')
        _,path,previous_entities,_,_,previous_rows,_,_,squad,_=_inspect_world(previous_cache,authored=True)
        if squad or path.rsplit('/',1)[-1][:-4]+'.sav'!=cache:
            raise ValueError('Committed revisit needs an original party-free authored World')

    world = native.native.saved_world(files[cache])
    entities = native.native.entity_file(world)
    if authored_mode==1:
        from tools.campaign_authored_cache import verify_reopened
        verify_reopened(previous_entities,entities)
        verify_reopened_controllers(previous_rows,_inspect_world(files[cache],authored=True)[5])
    current = []
    for node in entities.slots.values():
        if node.table is None or entities.classes[node.kind] != 'Actor':
            continue
        fields = node.table.fields
        if party_member(fields, authored_special is not None):
            current.append(dict(native_full_id=node.index << 16 | node.generation,
                                native_template=fields['EntPath'].string(), owner=1,
                                hp=checkpoint.actor_health(fields)))
    record = dict(schema='fot-coop-ownership-2', native_encounter=True,
        checkpoint_campaign_sha256=checkpoint.sha(files['save.cam']),
        checkpoint_world_sha256=checkpoint.sha(files[cache]),
        actors=bind_rows(departure_record['rows'], current))
    if 'warrior' in departure_record:
        role=departure_record['warrior']
        warrior.bind_role(role,departure_record['mission01_sha256'],record['actors'])
        record['warrior']=role
    if authored_special is not None:
        record['native_authored_special'] = authored_special
        if revisited is not None:
            record['native_authored_revisit'] = dict(source_cache_sha256=revisited)
    return checkpoint.encoded(record)


@dataclass(frozen=True)
class Prepared:
    native_files: object
    report: dict
    bindings: tuple
    path: str
    context: int = 4
    base_name: str = BASE_NAME
    active_cache: str = 'random.sav'
    native_mode: int = 2

    def build(self, original_archive, mp22, *, selectable_host=False, native_warrior=False):
        if type(selectable_host) is not bool:
            raise ValueError('Explicit native Host selector option required')
        base, saved, details = build_bytes(self.native_files[self.active_cache],
            self.native_files['save.cam'], original_archive, mp22,
            original_path=self.path, bindings=self.bindings, authored=self.active_cache != 'random.sav',
            native_warrior=native_warrior,warrior_role=self.report.get('warrior'),
            authored_mode=self.native_mode if self.active_cache!='random.sav' else 3)
        files = {'user/alpha02-continuation/'+name: raw for name, raw in self.native_files.items()}
        files.update({self.base_name: base, 'user/alpha02-continuation/'+self.active_cache: saved})
        return files, dict(self.report, adaptation=details,
                          files={name: dict(bytes=len(raw), sha256=checkpoint.sha(raw))
                                 for name, raw in files.items()})

    def bind_return(self, exported, terminal_roster, *, verified_base=False):
        """Bind an observed native return to the living pre-export owners.

        The caller must separately attest the writer, its current World and
        the stability of the exported files. A native co-op writer can retain
        the installed base alias. Accept it only with the selected base's
        exact installed identity verified by the caller.
        """
        active = {'save.cam', self.active_cache}
        if (exported.keys() != self.native_files.keys()
                or any(exported[name] != self.native_files[name] for name in exported.keys()-active)):
            raise ValueError('Earlier native encounter history changed during return')
        if any(exported[name] == self.native_files[name] for name in active):
            raise ValueError('Fresh native encounter CAM and World required')
        campaign = load.campaign_prefix(exported['save.cam'], exported,
                                        active=self.active_cache, returned_encounter=True)
        before = self.report['campaign_prefix']
        if campaign['completion'] != before['completion'] or campaign.get('stories') != before.get('stories'):
            raise ValueError('Native encounter return changed story completion')
        specials = campaign.get('special_locations', {})
        if any(specials.get(name) != value for name, value in before.get('special_locations', {}).items()):
            raise ValueError('Native encounter return lost an original discovered location')
        world = native.native.saved_world(exported[self.active_cache])
        path = native.text(native.m.Reader(world.payload))
        if (type(verified_base) is not bool or world.version != '70'
                or path not in ((self.path,self.base_name) if verified_base else (self.path,))):
            raise ValueError('Native encounter return cached a different World')

        admitted = {row['native_full_id']: row for row in self.bindings}
        if len(terminal_roster) != len(admitted):
            raise ValueError('Complete native encounter pre-export roster required')
        survivors, seen = [], set()
        for row in terminal_roster:
            ident, owner, hp = row['full_id'], row['owner'], row['hp']
            if (type(ident) is not int or ident not in admitted or ident in seen
                    or type(owner) is not int or owner != admitted[ident]['owner'] or type(hp) is not int):
                raise ValueError('Native encounter pre-export identity or owner changed')
            seen.add(ident)
            if hp > 0:
                survivors.append(dict(internal_key=f'actor:{ident:08x}', source_native_full_id=ident,
                    pre_terminal_owner=owner, human_role='guest' if owner == 38 else 'host',
                    hp=hp, native_template=admitted[ident]['native_template']))
        if 'warrior' in self.report:
            warrior.bind_role(self.report['warrior'],checkpoint.sha(exported['mission01.sav']),survivors)
        return checkpoint.bind_portable_survivors(campaign['party'],survivors,exact_hp=True)


def prepare(raw, ownership, *, authored_special=None, allow_authored=False, authored_mode=3):
    """Validate one received native package and its exact Host-bound ownership."""
    if type(allow_authored) is not bool or allow_authored and authored_special is not None:
        raise ValueError('Explicit authenticated authored encounter mode required')
    if not isinstance(ownership, bytes) or not 0 < len(ownership) <= 65536:
        raise ValueError('Bounded current encounter ownership record required')
    record = json.loads(ownership, object_pairs_hook=load.unique_object)
    if allow_authored and isinstance(record,dict):
        authored_special=record.get('native_authored_special')
    if (type(authored_mode) is not int or authored_mode not in (1,3)
            or authored_mode==1 and authored_special is None):
        raise ValueError('Original authored visit or revisit mode required')
    cache = authored_special if authored_special is not None else 'random.sav'
    files, prefix = native_package(raw, authored_special=authored_special)
    world_hash = checkpoint.sha(files[cache])
    campaign_hash = checkpoint.sha(files['save.cam'])
    if (not isinstance(record, dict) or record.get('schema') != 'fot-coop-ownership-2'
            or record.get('native_encounter') is not True or 'native_import' in record
            or (record.get('native_authored_special') != authored_special
                or authored_special is None and 'native_authored_special' in record)
            or record.get('checkpoint_campaign_sha256') != campaign_hash
            or record.get('checkpoint_world_sha256') != world_hash):
        raise ValueError('Ownership must bind this exact encounter CAM and World')
    revisit=record.get('native_authored_revisit')
    if authored_mode==1:
        if (type(revisit) is not dict or set(revisit)!={'source_cache_sha256'}
                or not departure.digest(revisit['source_cache_sha256'])
                or revisit['source_cache_sha256']==world_hash):
            raise ValueError('Exact committed stock cache digest required for authored revisit')
    elif 'native_authored_revisit' in record:
        raise ValueError('Original authored revisit cannot use a fresh-visit admission')
    rows = record.get('actors')
    if not isinstance(rows, list) or not 1 <= len(rows) <= 6:
        raise ValueError('One to six current encounter ownership rows required')
    world, path, _, _, _, _, controllers, _, squad, _ = _inspect_world(
        files[cache], authored=authored_special is not None)
    if authored_special is not None and path.rsplit('/',1)[1][:-4]+'.sav' != cache:
        raise ValueError('Authored encounter cached World differs from the native map selection')
    actors = {}
    for row in rows:
        if not isinstance(row, dict):
            raise ValueError('Current encounter ownership row required')
        ident, owner = row.get('native_full_id'), row.get('owner')
        if (type(ident) is not int or ident not in squad or ident in actors
                or type(owner) is not int or owner not in (1, 38)):
            raise ValueError('Distinct current full IDs and exclusive owners required')
        fields = squad[ident].table.fields
        name = fields['EntPath'].string()
        hp = checkpoint.actor_health(fields)
        if row.get('native_template') != name or hp <= 0:
            raise ValueError('Encounter ownership must bind a living native soldier')
        actors[ident] = dict(native_full_id=ident, native_template=name, owner=owner, hp=hp)
    if actors.keys() != squad.keys():
        raise ValueError('Encounter ownership must cover the whole current squad')
    context = departure.destination(prefix['completion'])
    if load.ALPHA_CACHE not in files and not load.before_first_bunker(files):
        raise ValueError('Encounter must retain exact native predecessor Worlds')
    expected = {'save.cam', *load.retained_bunkers(files), cache,
                # the missions before the destination, and every completed later story (in either order)
                *(f'mission{i:02d}.sav' for i in {*range(1, min(context, 4)),
                                                  *(int(k[1:]) for k, v in prefix['completion'].items() if v == 'TRUE'),
                                                  *prefix.get('stories', ())})}
    authored_history=_authored_history(files,cache)
    expected.update(authored_history)
    if set(files) != expected:
        raise ValueError('Encounter must retain exact native predecessor Worlds')
    for name in load.WORLDS:
        if name in files:
            checkpoint.tactical(files[name], roster=True)
    load.check_retained_bunkers(files)
    for name in load.retained_bunkers(files):
        bunker = native.native.saved_world(files[name])
        if bunker.version != world.version:
            raise ValueError('Bounded native cached Bunker required')
    ordered = tuple(actors[ident] for ident in sorted(actors))
    report = dict(package_sha256=checkpoint.sha(raw), world_sha256=world_hash,
                  campaign_sha256=campaign_hash, campaign_prefix=prefix,
                  actors=list(ordered), saved_controller_count=controllers, original_map=path)
    if 'warrior' in record:
        role=record['warrior']
        warrior.bind_role(role,checkpoint.sha(files['mission01.sav']),ordered)
        report['warrior']=role
    if authored_history:report['authored_history']=authored_history
    if revisit is not None:report['authored_revisit']=revisit
    base_name = authored_base_name(cache,authored_mode=authored_mode) if authored_special is not None else BASE_NAME
    return Prepared(MappingProxyType(files),report,ordered,path,base_name=base_name,active_cache=cache,
                    native_mode=authored_mode if authored_special is not None else 2)


def _lobby_vectors(world):
    vectors, at, mode, maximum = native.coop.team._mph(world.payload)
    values = [[value for _, value in row] for row in vectors]
    if values != [list(ORIGINAL_TEAM_NAMES), list(range(1, 9)),
                  ['Human'], [1], [0], [0]] or (mode, maximum) != (0, 2):
        raise ValueError('Original landscape lobby shape differs')
    values[0][-1] = 'Co-op BOS'
    return _shared_lobby(world, values), at+8


def _shared_lobby(world, values):
    values[2:] = [['Host', 'Guest'], [1, 38], [1, 8], [0, 0]]
    pieces = [world.payload[:8]]
    for ordinal, row in enumerate(values):
        pieces.append(struct.pack('<I', len(row)))
        pieces.extend(native.string(value) if ordinal in (0, 2) else struct.pack('<I', value)
                      for value in row)
    pieces.append(struct.pack('<II', 2, 2))
    return b''.join(pieces)


def base_bytes(raw):
    """Change only the stock terrain base's lobby metadata."""
    world = native.m.parse(raw)
    header, end = _lobby_vectors(world)
    return native.pack(world, header+world.payload[end:]), list(ORIGINAL_TEAM_NAMES[:7])


def _authored_base(raw):
    world = native.m.parse(raw)
    vectors, end, mode, maximum = native.coop.team._mph(world.payload)
    names, teams, *players = [[value for _, value in row] for row in vectors]
    if names == list(ORIGINAL_TEAM_NAMES) and teams == list(range(1, 9)):
        # The stock default eight-team vector (as in every landscape): team eight is declared but unused.
        names, teams = names[:7], teams[:7]
    if (world.version != '68' or (mode, maximum) != (0, 2)
            or players[0] not in (['Human'], ['BOS']) or players[1] != [1] or players[2] not in ([0], [1])
            or players[3] != [0]
            or not 1 <= len(teams) == len(names) <= 7 or teams != sorted(set(teams))
            or teams[0] != 1 or teams[-1] > 7 or len(set(names)) != len(names)):
        raise ValueError('Stock authored encounter with an unused team eight required')
    # The map's own team table is authoritative (a few maps name teams the lobby vector does not list).
    starts = native.coop.team._positions(world.payload, native.PLAYER)
    rows, rows_end = native.players(world.payload, starts[0]-4, len(starts))
    team_reader = native.m.Reader(world.payload, rows_end)
    record_names = []
    for _ in range(9):
        if team_reader.take(len(native.TEAM)) != native.TEAM:
            raise ValueError('Nine original authored team records required')
        record_names.append(native.text(team_reader))
        team_reader.take(5)
    full_names = record_names[1:8]
    if any(full_names[team-1] != name for team, name in zip(teams, names)):
        raise ValueError('Authored lobby team names differ from the original team records')
    normalized_names = {name.casefold() for name in full_names}
    if len(normalized_names) != 7 or 'co-op bos' in normalized_names:
        raise ValueError('Distinct authored encounter team names required')
    reserved_label = (b'team 8', 'team 8'.encode('utf-16-le'))
    for trigger in native.coop.audit.triggers(world):
        for _, table in trigger['actions'] + trigger['conditions']:
            if any(label in field.raw.lower() for field in table.fields.values()
                   for label in reserved_label):
                raise ValueError('Original authored script uses team eight')
    header = _shared_lobby(world, [names+['Co-op BOS'], teams+[8], *players])
    return native.pack(world, header+world.payload[end+8:]), full_names


def _original_base(archive, original_path):
    if not isinstance(archive, bytes) or checkpoint.sha(archive) != ARCHIVE_SHA:
        raise ValueError('Exact original campaign encounter archive required')
    with ZipFile(BytesIO(archive)) as originals:
        try:
            return originals.read(original_path)
        except KeyError:
            # The archive stores some originals under a different letter case than the campaign spelling.
            matches = [name for name in originals.namelist() if name.casefold() == original_path.casefold()]
            if len(matches) != 1:
                raise
            return originals.read(matches[0])


def lobby_header(archive):
    """Serialize the common original landscape lobby header with two seats."""
    source = _original_base(archive, LANDSCAPE_STEM+'01.mis')
    world = native.m.parse(source)
    header, end = _lobby_vectors(world)
    tail_end = end+len(LANDSCAPE_LOBBY_TAIL)
    if (world.version != '68' or world.payload[end:tail_end] != LANDSCAPE_LOBBY_TAIL
            or not world.payload.startswith(MAP_MANAGER,tail_end)):
        raise ValueError('Exact native landscape lobby boundary required')
    metadata = header+LANDSCAPE_LOBBY_TAIL
    return (world.header[:-8]+struct.pack('<II',len(metadata),len(metadata))
            +native.coop.team.mode._stored_zlib(metadata))


def is_derived_base(raw, archive):
    """Recognize a complete previous base from the pinned original landscapes."""
    if not isinstance(archive, bytes) or checkpoint.sha(archive) != ARCHIVE_SHA:
        raise ValueError('Exact original campaign encounter archive required')
    previous = native.m.parse(raw)
    if previous.version != '68':
        return False
    with ZipFile(BytesIO(archive)) as originals:
        for path in originals.namelist():
            if SOURCE_PATTERN.fullmatch(path) is None:
                continue
            world = native.m.parse(originals.read(path))
            header, end = _lobby_vectors(world)
            if previous.payload == header+world.payload[end:]:
                return raw == native.pack(world,previous.payload)
    return False


def check_controller_seats(rows, *, authored=False):
    """Reject encounter controllers that conflict with the shared campaign seats (Host team 1, co-op team 8)."""
    stock_pairs = ([('Scenery', 0, 0), ('Human', 2, 1)], [('Scenery', 0, 0), ('BOS', 2, 1)])
    if authored:
        # Authored maps keep their own scenery controller kind (0 or 1).
        stock_pairs += ([('Scenery', 1, 0), ('Human', 2, 1)], [('Scenery', 1, 0), ('BOS', 2, 1)])
    if ([(row['name'], row['kind'], row['claimed']) for row in rows[:2]] not in stock_pairs
            or rows[1]['name'] == 'BOS' and not authored):
        raise ValueError('Expected stock encounter player and scenery controllers')
    teams = [struct.unpack_from('<H', player['pinfo'], 13)[0] for player in rows]
    npc_controllers = {(1, team) for team in range(1, 8)}
    if authored:
        # Authored maps place scenery and NPC controllers on any original team except the Host seat (1) and the
        # reserved co-op team (8): the exact controller set is then compared with the original in _check_authored_controllers.
        npc_controllers |= {(kind, team) for kind in (0, 1) for team in range(0, 8)}
    scenery_teams = {0} | set(range(2, 8)) if authored else {0}
    if teams[0] not in scenery_teams or teams[1] != 1 or any(
            row['claimed'] != 0 or (row['kind'], team) not in npc_controllers
            for row, team in zip(rows[2:], teams[2:])):
        raise ValueError('Generated NPC controller conflicts with shared campaign seats')


def _inspect_world(saved, *, authored=False):
    world = native.native.saved_world(saved)
    r = native.m.Reader(world.payload)
    original_path = native.text(r)
    matched = (AUTHORED_PATTERN if authored else SOURCE_PATTERN).fullmatch(original_path)
    if (world.version != '70' or matched is None
            or authored and matched[1] not in checkpoint.SPECIAL_LOCATION_NAMES
            or r.take(8) != b'<sgd>\x005\0'):
        raise ValueError('Native saved encounter identity differs')
    entities = native.native.entity_file(world)
    if entities.limit > 8192:
        raise ValueError('Encounter registry exceeds existing shared bound')
    r = native.m.Reader(world.payload, entities.end)
    zones = r.uint()
    if not 1 <= zones <= 64:
        raise ValueError('Bounded native landscape zones required')
    for _ in range(zones):
        if r.take(len(ZONE)) != ZONE:
            raise ValueError('Native landscape Zone2 required')
        r.take(12)
        native.text(r)
        r.take(25)
    start = r.offset + 4
    count = struct.unpack_from('<I', world.payload, r.offset)[0]
    if not 2 <= count <= 38:
        raise ValueError('Native encounter controller count exceeds shared capacity')
    rows, end = native.players(world.payload, r.offset, count)
    check_controller_seats(rows, authored=authored)
    if authored:
        r = native.m.Reader(world.payload, end)
        names = []
        for index in range(9):
            if r.take(len(native.TEAM)) != native.TEAM:
                raise ValueError('Original authored encounter team records required')
            name, flags = native.text(r), r.take(5)
            names.append(name)
            # An unused team 8 is stock; an enabled one is stock only on maps whose lobby declares the default
            # eight placeholder teams (every team still named 'Team N'), as in the ordinary landscapes.
            default_eight = names == [names[0]] + [f'Team {i}' for i in range(1, index + 1)]
            if index == 8 and (name != 'Team 8' or flags not in (bytes(5), b'\1'+bytes(4))
                               or flags != bytes(5) and not default_eight):
                raise ValueError('Original authored encounter guest team already in use')
    squad, population = {}, Counter()
    for node in entities.slots.values():
        if node.table is None or entities.classes[node.kind] != 'Actor':
            continue
        fields = node.table.fields
        controller = owner_of(fields, authored)
        if not 0 <= controller < count:
            raise ValueError('Generated Actor has no original controller')
        population[controller] += 1
        if party_member(fields, authored):
            squad[node.index << 16 | node.generation] = node
    if world.payload.count(native.MANAGER) != 1:
        raise ValueError('Expected the original landscape trigger manager')
    manager = world.payload.index(native.MANAGER) + len(native.MANAGER)
    remaining = struct.unpack_from('<I', world.payload, manager)[0]
    if not 0 <= remaining <= (127 if authored else 1):
        raise ValueError('Unexpected original encounter trigger count')
    return world, original_path, entities, start, end, rows, count, population, squad, remaining


# One authored map places a non-player ally on the player's own team: Z08's "Riddock" (team 1; surveyed over all thirty originals).  The
# game does not keep that value reliably when the map starts.  Observed saves: the co-op Host left it on team 1 (one entry) or moved it to
# team 3 (two entries; build35 refused those and the session ended); the unmodified original game, loading the same campaign, moved it to
# team 2 (four entries).  The cause is not established.  Exactly the two moved results are admitted for exactly such a controller, and
# the co-op World keeps the team the original map authors.
ALLY_ENGINE_TEAMS = (2, 3)


def verify_reopened_controllers(prior, current):
    """A revisit's reopened World keeps the controllers of the retained, digest-bound cache of the previous exit.

    Alpha 4 (Sol, build36 verdict Q2): comparing only with the map and every team a ``Change Team`` action could assign
    accepted histories that disagree with the retained World (a team change whose trigger never fired, or a reverted one).
    The one engine rearm observed stays: an ally that the cache seats on the player's team may be moved to team 2 or 3 again
    when the map starts (the co-op World then restores team 1)."""
    def signature(row):
        return (row['name'], row['kind'], struct.unpack_from('<H', row['pinfo'], 13)[0])
    if len(prior) != len(current):
        raise ValueError('Revisited authored World changed the retained controller set')
    for index, (old, new) in enumerate(zip(prior, current)):
        before, after = signature(old), signature(new)
        if before == after:
            continue
        if not (index >= 2 and before[:2] == after[:2] and before[2] == 1 and after[2] in ALLY_ENGINE_TEAMS):
            raise ValueError(f'Revisited authored World changed a retained controller ({before[0]}: team {before[2]} to {after[2]})')


def authored_team_changes(original):
    """{controller index: teams}: what the map's own "Change Team" trigger actions can assign (found natively: a first Z08 visit moves two
    deathclaw groups, so the revisit's saved controllers legitimately differ from the untouched map; Z03, Z04 and Z18 also change teams).

    A target that names no team of the map (Z25) admits nothing: what the game stores then has not been observed."""
    from tools import mission_campaign_audit
    starts = native.coop.team._positions(original.payload, native.PLAYER)
    _, end = native.players(original.payload, starts[0]-4, len(starts))
    reader, teams = native.m.Reader(original.payload, end), {}
    for index in range(9):
        if reader.take(len(native.TEAM)) != native.TEAM:
            raise ValueError('Nine original authored team records required')
        teams.setdefault(native.text(reader).casefold(), index)
        reader.take(5)
    changes = {}
    for trigger in mission_campaign_audit.triggers(original):
        for action, table in trigger['actions']:
            if action != 'Change Team':
                continue
            selected, target = table.fields['Player'].raw, table.fields['Team'].string().casefold()
            if target in teams:
                for controller in selected[1:1+selected[0]]:
                    changes.setdefault(controller, set()).add(teams[target])
    return changes


def _check_authored_controllers(original_base, saved_rows, *, revisit=False):
    """Compare the saved controllers with the original map; return the indexes of non-player controllers of the player's team that the game moved.

    A revisit's World carries the earlier visit's authored team changes: such a controller may also hold a team the map's own triggers assign to it."""
    original = native.m.parse(original_base)
    starts = native.coop.team._positions(original.payload, native.PLAYER)
    if len(starts) != len(saved_rows):
        raise ValueError('Authored encounter original controller count differs')
    original_rows, _ = native.players(original.payload, starts[0]-4, len(starts))
    def signature(rows):
        return [(row['name'], row['kind'], struct.unpack_from('<H', row['pinfo'], 13)[0])
                for row in rows]
    expected = signature(original_rows)
    if len(expected) > 1 and expected[1][2] == 0:
        # Maps whose lobby declares the player on team zero (as every landscape does): the native Host
        # seats its own local player on team one when the world starts.
        expected[1] = (expected[1][0], expected[1][1], 1)
    found = signature(saved_rows)
    moved = tuple(index for index in range(2, len(expected))
                  if expected[index][2] == 1 and found[index][:2] == expected[index][:2] and found[index][2] in ALLY_ENGINE_TEAMS)
    for index in moved:
        expected[index] = found[index]
    if revisit and len(found) == len(expected):
        for index, teams in authored_team_changes(original).items():
            if 2 <= index < len(expected) and found[index][:2] == expected[index][:2] and found[index][2] in teams:
                expected[index] = found[index]
    if expected != found:
        raise ValueError('Authored encounter saved controllers differ from the original base')
    return moved


def _seat_moved_allies(adapted, moved):
    """Write the authored team (the player's, one) back into each moved ally's controller record; every other byte of the World is unchanged."""
    world = native.native.saved_world(adapted)
    starts = native.coop.team._positions(world.payload, native.PLAYER)
    rows, _ = native.players(world.payload, starts[0]-4, len(starts))
    edits = []
    for index in moved:
        at = rows[index]['end'] - 12 - 47 + 13          # trailer, PInfo record, team word inside it
        if struct.unpack_from('<H', world.payload, at)[0] not in ALLY_ENGINE_TEAMS:
            raise ValueError('Authored encounter ally team differs from the checked record')
        edits.append((at, at+2, struct.pack('<H', 1)))
    payload = native.replace(world.payload, edits)
    return adapted[:adapted.index(b'<world>\0')] + native.pack(world, payload)


def _seat_riders(adapted, report):
    """Put soldiers aboard a party vehicle at the vehicle's position, as the Bunker staging does: a passenger keeps the
    position of the previous map, and the game takes the first camera from a selected soldier's saved position.  A World
    whose seat links do not check out is left as it is (the view can still be scrolled)."""
    world = native.native.saved_world(adapted)
    try:
        edits, rows = load.aboard_positions(world)
    except ValueError:
        return adapted, report
    if not edits:
        return adapted, report
    payload = native.replace(world.payload, sorted(edits))
    adapted = adapted[:adapted.index(b'<world>\0')] + native.pack(world, payload)
    return adapted, dict(report, saved_sha256=checkpoint.sha(adapted), aboard_positions_normalized=rows)


def _authoring_defects(saved, report, original_path):
    """Defects of an authored special's shipped script (Release V1, Unofficial Patch P-06: a Z06 merchant's line), corrected
    in the co-op World only.  The exit keeps them in the revisit cache; applying them again changes nothing."""
    from tools import mission_authoring_fixes as authoring
    stem = original_path.rsplit('/', 1)[-1][:-4].casefold()
    name = next((known for known in authoring.STEMS if known.casefold() == stem), None)
    if name is None:
        return saved, report
    adapted, notes = authoring.apply_saved(saved, name, fresh=False)
    if not notes['applied']:
        return saved, report
    return adapted, dict(report, saved_sha256=checkpoint.sha(adapted), authoring_fixes=notes)


def build_bytes(saved, campaign, archive, mp22, *, original_path, bindings, authored=False,
                native_warrior=False,warrior_role=None,authored_mode=3):
    """Transfer existing exclusive owners without recreating the generated scene."""
    if type(authored) is not bool:
        raise ValueError('Explicit authored encounter option required')
    if type(authored_mode) is not int or authored_mode not in (1,3) or authored_mode==1 and not authored:
        raise ValueError('Explicit original authored encounter mode required')
    if type(native_warrior) is not bool:
        raise ValueError('Explicit native Warrior condition option required')
    (world, path, entities, start, end, rows, count, population, squad, remaining) = _inspect_world(saved, authored=authored)
    if path != original_path:
        raise ValueError('Native saved encounter identity differs')
    original_base = _original_base(archive,original_path)
    moved = _check_authored_controllers(original_base, rows, revisit=authored_mode == 1) if authored else ()
    actors = []
    owned = {row['native_full_id']: row for row in bindings}
    if len(owned) != len(bindings) or not 1 <= len(owned) <= 6:
        raise ValueError('One to six distinct current encounter ownership bindings required')
    if owned.keys() != squad.keys():
        raise ValueError('Current ownership does not bind the native encounter squad')
    for key, node in squad.items():
        fields = node.table.fields
        row = owned[key]
        if row['native_template'] != fields['EntPath'].string():
            raise ValueError('Current ownership does not bind the native encounter squad')
        tag = f'actor:{key:08x}'
        actors.append((tag, tag, node.index, row['owner'], fields['Player Index'].offset))
    base_name = (authored_base_name(path.rsplit('/',1)[1][:-4]+'.sav',authored_mode=authored_mode)
                 if authored else BASE_NAME)
    mission = native.SavedMission('encounter', original_path, base_name,
        checkpoint.sha(original_base), count, rows[1]['name'], remaining, _authored_base if authored else base_bytes,
        allow_empty_triggers=True, ownerless_actors=authored)
    profile = native.Checkpoint('encounter-' + checkpoint.sha(saved)[:16], checkpoint.sha(saved),
        checkpoint.sha(campaign), entities.live, start, end, rows[1]['claimed_at'], tuple(actors))
    base, adapted, report = native.build_saved_bytes(saved, original_base, mp22,
        profile=profile, ownership=None, roster=bindings, remaining_triggers=remaining, mission=mission)
    if moved:
        adapted = _seat_moved_allies(adapted, moved)
        report = dict(report, saved_sha256=checkpoint.sha(adapted),
                      reseated_allies={rows[i]['name']: struct.unpack_from('<H', rows[i]['pinfo'], 13)[0] for i in moved})   # name: the team the game had saved
    adapted, report = _seat_riders(adapted, report)
    if authored:
        adapted, report = _authoring_defects(adapted, report, path)
    if native_warrior:
        from tools import mission_campaign_failure
        adapted,report['campaign_failure']=mission_campaign_failure.adapt_encounter(
            adapted,warrior_role=warrior_role)
        report['saved_sha256']=checkpoint.sha(adapted)
    return base, adapted, dict(report, native_actor_population=dict(population))
