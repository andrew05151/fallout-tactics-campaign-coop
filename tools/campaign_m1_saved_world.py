"""Prepare a native co-op Brahmin Wood save without recreating its World."""
from dataclasses import dataclass
from functools import lru_cache
import struct
from types import MappingProxyType

from tools import campaign_bunker_load as load
from tools import campaign_checkpoint as checkpoint
from tools import campaign_m1_load as producer
from tools import campaign_roster_format as roster
from tools import mission_freeport_continuation as native
from tools import mission_freeport_quests as quests
from tools import mission_guest_pair_m1 as guest_pair
from tools import mission_unified_m1 as brahmin
from tools.mission_preset_registry import BY_BASE, INSTALLED_SHA, PRESETS


WORLD = 'mission01.sav'
BASE_NAME = 'missions/coop/' + brahmin.NAME
GUEST_PAIR_BASE_NAME = 'missions/coop/' + guest_pair.NAME      # Alpha 3.2 New Campaign (Mick): Stitch owned by the Guest
HISTORICAL_GUEST_PAIR_BASE_NAME = 'missions/coop/BrahminWood-Alpha32-GuestPair.mis'      # the same map as the d2c9d952 candidate named it
ALIAS = producer.ALIAS      # every M1 Co-op Load starts from this continuation map, so a mission saved after a Load names it as its base
# The canonical records of every co-op M1 base: (registry slot, generation, permitted human owners).  A saved World may have lost any of them (a native casualty); a present one
# keeps its saved owner and must still be that soldier: its original entity template.
PROTAGONIST, STITCH, FARSIGHT = (1307, 0, (1,)), (guest_pair.STITCH_SLOT, guest_pair.STITCH_GENERATION, (1, 38)), (656, 22, (38,))
STITCH_TEMPLATE, FARSIGHT_TEMPLATE = 'entities/recruits/hm09.ent', 'entities/recruits/hf03.ent'
PREMADE_TEMPLATES = tuple(template for _, _, template in PRESETS)
MICK_TEMPLATE = PREMADE_TEMPLATES[0]
# Premade New Campaign bases by lower-cased base name -> installed map bytes; only the launcher knows them, so it installs them once (pinned by the registry).
_PREMADE = {}


def install_variants(variants):
    """``variants``: base name -> installed co-op M1 map bytes (the launcher's pinned inputs).  Only the premade bases are kept; each must match its registry pin."""
    chosen = {}
    for name, raw in (variants or {}).items():
        entry = BY_BASE.get(name)
        if entry is None:
            continue
        if checkpoint.sha(raw) != INSTALLED_SHA[entry['key']]:
            raise ValueError('Premade New Campaign map differs: ' + entry['file'])
        chosen[name.casefold()] = bytes(raw)
    _PREMADE.clear()
    _PREMADE.update(chosen)
ZONE = b'<world_zone>\x002\0'
AMBIENT = b'<ambientSound>\x003\0'


def _controller_signature(rows):
    return tuple((row['name'], row['kind'], struct.unpack_from('<H', row['pinfo'], 13)[0])
                 for row in rows)


def _teams(world, offset):
    reader = native.m.Reader(world.payload, offset)
    teams = []
    for _ in range(9):
        if reader.take(len(native.TEAM)) != native.TEAM:
            raise ValueError('Original Brahmin Wood team records required')
        teams.append((native.text(reader), reader.take(5)[0]))
    return tuple(teams)


def _strings(reader):
    count = reader.uint()
    if count > 128:
        raise ValueError('Bounded native World string vector required')
    for _ in range(count):
        native.text(reader)


def _validate_world_tail(world, offset):
    """Check the post-trigger framing observed in original World70 saves."""
    reader = native.m.Reader(world.payload, offset)
    reader.take(5)
    if reader.uint() != 11:
        raise ValueError('Eleven original Brahmin Wood ambient records required')
    for _ in range(11):
        if reader.take(len(AMBIENT)) != AMBIENT:
            raise ValueError('Native World70 ambient record required')
        native.text(reader)
        reader.take(5)
        _strings(reader)
        reader.take(64)
        native.text(reader)
        _strings(reader)
    reader.take(4)
    native.text(reader)  # Environment music group.
    _strings(reader)
    reader.take(3)
    _strings(reader)  # Active and completed objective vectors.
    _strings(reader)
    reader.take(26)
    if reader.offset != len(world.payload):
        raise ValueError('Trailing Brahmin Wood World70 bytes')


def _identity(raw):
    world = native.m.parse(raw)
    start = world.payload.index(native.PLAYER) - 4
    players, end = native.players(world.payload, start, 39)
    return raw, _controller_signature(players), _teams(world, end)


@lru_cache(maxsize=4)
def _derived(mp22, guest):
    raw, _ = brahmin.build_bytes(mp22)
    if guest:
        raw = guest_pair.build_bytes(raw)
    return _identity(raw)


def _native_casualty(fields):
    """A casualty as every other reader counts one: the engine's death flag, or a soldier at exactly 0 HP."""
    return checkpoint.marked_dead(fields)


def _base(mp22, base_name=BASE_NAME):
    """(map bytes, controller signature, teams) of one supported co-op M1 base, else ValueError.

    The continuation alias stands for whichever variant the campaign started from: every co-op M1 base (Unified and each premade New Campaign map) has the same controller and team records, so one pinned signature checks
    them all, and the protagonist, the owners and every other record come from the saved World itself.
    """
    if base_name == BASE_NAME:
        return _derived(mp22, False)
    if base_name in (GUEST_PAIR_BASE_NAME, HISTORICAL_GUEST_PAIR_BASE_NAME, ALIAS):
        return _derived(mp22, True)
    raw = _PREMADE.get(base_name.casefold())
    if raw is None:
        raise ValueError('Original co-op Brahmin Wood World70 required')
    return _identity(raw)


def _protagonists(base_name):
    """The protagonist templates one supported base admits: its own variant's, or any of the five original premades for the continuation alias."""
    if base_name == ALIAS:
        return PREMADE_TEMPLATES
    for name, entry in BY_BASE.items():
        if name.casefold() == base_name.casefold():
            return (entry['template'],)
    return (MICK_TEMPLATE,)      # Unified and both spellings of the Guest-pair map


def _canonical_records(entities, base_name):
    """Check every present canonical record against its identity; return the protagonist's full registry id.  A retired record is skipped: nothing is recreated or guessed."""
    expected = ((PROTAGONIST, _protagonists(base_name)), (STITCH, (STITCH_TEMPLATE,)), (FARSIGHT, (FARSIGHT_TEMPLATE,)))
    for (slot, generation, owners), templates in expected:
        node = entities.slots.get(slot)
        if node is None or not node.table or node.generation != generation:
            continue
        refusal = ('Original co-op Brahmin Wood ' + ('Farsight' if slot == FARSIGHT[0] else 'protagonist or Stitch') + ' record differs')
        if entities.classes[node.kind] != 'Actor':
            raise ValueError(refusal)
        fields = node.table.fields
        template, casualty = fields.get('EntPath'), _native_casualty(fields)
        if (template is None and not casualty) or (template is not None and template.string().casefold() not in templates):
            raise ValueError(refusal)
        owner = fields.get('Player Index')
        if owner is None and casualty:
            continue
        if owner is None or owner.integer() not in owners:
            raise ValueError(refusal)
    return PROTAGONIST[0] << 16 | PROTAGONIST[1]


def _validate_roster(rows, protagonist):
    """Every shared soldier must be one of the original three, whatever registry record carries it (a retired canonical slot gives no licence).

    No Mission 1 action ever gives a player another Actor: the premade only as the Host's protagonist, Stitch for either player, Farsight only for the Guest; one living soldier per
    template (the later checkpoint and Warrior resolution identify soldiers by template).
    """
    owners = {STITCH_TEMPLATE: STITCH[2], FARSIGHT_TEMPLATE: FARSIGHT[2]}
    living = [row['native_template'].casefold() for row in rows if row['hp'] > 0]
    for row in rows:
        template = row['native_template'].casefold()
        if template in PREMADE_TEMPLATES:
            allowed = PROTAGONIST[2] if row['native_full_id'] == protagonist else ()
        else:
            allowed = owners.get(template, ())
        if row['owner'] not in allowed:
            raise ValueError('Original co-op Brahmin Wood soldier identities differ')
    if len(set(living)) != len(living):
        raise ValueError('Original co-op Brahmin Wood soldier identities differ')


def alias_bytes(mp22):
    """The one continuation alias map, installed on both machines (the Guest needs it to join the lobby before the package arrives): the Mick New Campaign map.

    Every co-op M1 variant shares its lobby header and terrain, and the saved World carries the whole mission state, so one constant map serves every save.
    """
    return _derived(mp22, True)[0]


@dataclass(frozen=True)
class Prepared:
    native_files: object
    report: dict
    claim_offsets: tuple
    mp22: bytes
    context: int = roster.CONTEXT_FIRST_MISSION
    base_name: str = BASE_NAME
    base_end: int = 0

    def build(self):
        """Retain every native record except the two departed session claims; the World starts from the constant alias base."""
        source = self.native_files[WORLD]
        world = native.native.saved_world(source)
        edits = [(0, self.base_end, native.string(ALIAS, wide=True))] + [(p, p+1, b'\0') for p in self.claim_offsets]
        payload = native.replace(world.payload, edits)
        saved = source[:source.index(b'<world>\0')] + native.pack(world, payload)
        return {ALIAS: alias_bytes(self.mp22),
                'user/alpha02-continuation/save.cam': self.native_files['save.cam'],
                'user/alpha02-continuation/' + WORLD: saved}


def prepare_embedded(raw, mp22):
    """Return canonical embedded owner bytes and an offline M1 preparation."""
    files = load.members(raw, first_mission=True)
    cam = files['save.cam']
    prefix = load.campaign_prefix(cam, files, active=WORLD)
    world = native.native.saved_world(files[WORLD])
    reader = native.m.Reader(world.payload)
    base_name = native.text(reader)
    base_end = reader.offset
    if world.version != '70' or reader.take(8) != b'<sgd>\x005\0':
        raise ValueError('Original co-op Brahmin Wood World70 required')
    _, controllers, teams = _base(mp22, base_name)
    entities = native.native.entity_file(world)
    if entities.limit > 8192:
        raise ValueError('Brahmin Wood registry exceeds the native Load bound')
    reader = native.m.Reader(world.payload, entities.end)
    if reader.uint() != 7:
        raise ValueError('Seven original Brahmin Wood zones required')
    for name in brahmin.ZONES[:7]:
        if reader.take(len(ZONE)) != ZONE:
            raise ValueError('Native Brahmin Wood Zone2 required')
        reader.take(12)
        if native.text(reader) != name:
            raise ValueError('Original Brahmin Wood zone order differs')
        reader.take(25)
    players, end = native.players(world.payload, reader.offset, 39)
    if (_controller_signature(players) != controllers
            or any(row['claimed'] != 0 for row in players if row['kind'] != 2)
            or any(players[i]['claimed'] not in (0, 1) or players[i]['pinfo'][3] != i
                   for i in (1, 38))):
        raise ValueError('Original co-op Brahmin Wood controller identities differ')
    if _teams(world, end) != teams:
        raise ValueError('Original co-op Brahmin Wood team identities differ')
    triggers = quests.triggers(world, remaining=True)
    _validate_world_tail(world, triggers[-1].end)
    protagonist = _canonical_records(entities, base_name)
    rows = []
    for node in entities.slots.values():
        if not node.table or entities.classes[node.kind] != 'Actor':
            continue
        fields = node.table.fields
        if 'Player Index' not in fields and _native_casualty(fields):
            continue      # the engine cleared a casualty's owner: it is nobody's soldier now
        owner = fields['Player Index'].integer()
        if owner in (1, 38):
            rows.append(dict(native_full_id=node.index << 16 | node.generation, owner=owner,
                native_template=checkpoint.template_path(fields['EntPath'].string()),
                hp=checkpoint.actor_health(fields)))
    if not 1 <= len(rows) <= roster.MAX_ACTORS or not any(row['hp'] > 0 for row in rows):
        raise ValueError('One to six active shared soldiers with a living survivor required')
    _validate_roster(rows, protagonist)
    world_hash, cam_hash = checkpoint.sha(files[WORLD]), checkpoint.sha(cam)
    ownership = checkpoint.encoded(dict(schema='fot-coop-ownership-2',
        checkpoint_world_sha256=world_hash, checkpoint_campaign_sha256=cam_hash,
        actors=[{key: row[key] for key in ('native_full_id', 'owner', 'native_template')}
                for row in rows]))
    report = dict(context=roster.CONTEXT_FIRST_MISSION, package_sha256=checkpoint.sha(raw), world_sha256=world_hash,
                  campaign_sha256=cam_hash, campaign_prefix=prefix, actors=rows,
                  saved_controller_count=39, ownership_source='native World')
    return ownership, Prepared(MappingProxyType(files), report,
                               tuple(players[i]['claimed_at'] for i in (1, 38)), mp22, base_name=base_name, base_end=base_end)


def prepare(raw, ownership, mp22):
    """Require delivery metadata to agree with the save's embedded owners."""
    canonical, prepared = prepare_embedded(raw, mp22)
    if type(ownership) is not bytes or ownership != canonical:
        raise ValueError('Delivery ownership differs from the original Brahmin Wood save')
    return prepared
