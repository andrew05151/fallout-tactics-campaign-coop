"""Resolve the campaign Warrior without replacing original story tags."""
import re
import struct
import zlib

from tools import campaign_checkpoint as checkpoint
from tools import mission_freeport_continuation as native
from tools import mission_original_squad as squad
from tools.mission_preset_registry import PRESETS

TAG = 'COOP_Warrior'
SELECTOR_PREFIX = 'FOTCoopWarrior:'
# Existing campaigns were seeded from the exact native premade graph. `Tag
# Name` is the durable role going forward, including for a custom Warrior.
LEGACY_TEMPLATE = 'entities/special/prefab/prefab1.ent'
LEGACY_ORIGIN = 'legacy-prefab1-migrated'
# Alpha 3.2: a New Campaign may start with any original premade protagonist.  Mick keeps the legacy role exactly (existing campaigns and their committed
# records are unchanged); the four others are bound the same way under their own origin.
PRESET_ORIGIN = 'original-premade'
PREMADE_TEMPLATES = tuple(template for _, _, template in PRESETS)
ORIGINS = {template: LEGACY_ORIGIN if template == LEGACY_TEMPLATE else PRESET_ORIGIN for template in PREMADE_TEMPLATES}


def bind_role(role, mission01_sha256, rows):
    """Bind a durable legacy role to a qualified current roster.

    The completed original M1 World is an unchanged lineage anchor through
    Bunker, tactical arrivals and the world map. Current full IDs and owners
    belong to the separately qualified roster and may change on admission.
    """
    if (type(role) is not dict
            or set(role) != {'origin','native_template','mission01_sha256'}
            or type(role['native_template']) is not str
            or role['native_template'] not in ORIGINS
            or role['origin'] != ORIGINS[role['native_template']]
            or type(mission01_sha256) is not str
            or re.fullmatch(r'[0-9a-f]{64}',mission01_sha256) is None
            or role['mission01_sha256'] != mission01_sha256):
        raise ValueError('Canonical Warrior must bind the original M1 lineage')
    matches=[]
    for row in rows:
        if type(row) is not dict or type(row.get('native_template')) is not str:
            raise ValueError('Original native template required for Warrior roster binding')
        if row['native_template'].casefold()==role['native_template']:
            matches.append(row)
    if len(matches)!=1:
        raise ValueError('One living canonical Warrior required in the current campaign roster')
    match=matches[0]
    hp=match.get('hp',1)
    if type(hp) is not int or hp<=0:
        raise ValueError('One living canonical Warrior required in the current campaign roster')
    return match


def migrate_legacy(mission01_sha256, rows):
    """Derive the campaign's premade role from verified lineage and roster rows.

    Exactly one original premade protagonist belongs to a campaign (recruits are never premade templates); with none present the Mick role is attempted so
    the refusal is the established one.
    """
    present=sorted({row['native_template'].casefold() for row in rows
                    if type(row) is dict and type(row.get('native_template')) is str
                    and row['native_template'].casefold() in ORIGINS})
    if len(present)>1:
        raise ValueError('One living canonical Warrior required in the current campaign roster')
    template=present[0] if present else LEGACY_TEMPLATE
    role=dict(origin=ORIGINS[template],native_template=template,mission01_sha256=mission01_sha256)
    bind_role(role,mission01_sha256,rows)
    return role


def actors(entities):
    return [node for node in entities.slots.values()
            if node.table is not None and entities.classes[node.kind] == 'Actor']


def tagged_warrior(entities):
    tagged = []
    for node in actors(entities):
        field = node.table.fields.get('Tag Name')
        if field is not None and field.string().casefold() == TAG.casefold():
            if field.string() != TAG or checkpoint.owner_of(node.table.fields) not in (1, 38):
                raise ValueError('Canonical Warrior tag must name an original squad Actor')
            tagged.append(node)
    if len(tagged) > 1:
        raise ValueError('Duplicate campaign Warrior tag')
    return tagged[0] if tagged else None


def canonical_actor(entities, *, stock_entry=False):
    """Resolve initial or legacy Warrior identity independently of story tags."""
    tagged = tagged_warrior(entities)
    if stock_entry:
        root = squad.native_warrior_root(entities)
        if tagged is not None and tagged.index != root.index:
            raise ValueError('Stock campaign Warrior differs from the existing tag')
        return root
    if tagged is not None:
        return tagged
    matches = [node for node in actors(entities)
               if checkpoint.owner_of(node.table.fields) in (1, 38)
               and node.table.fields['EntPath'].string().casefold() in ORIGINS]
    if len(matches) > 1:
        raise ValueError('Ambiguous legacy Warrior provenance')
    return matches[0] if matches else None


def condition_selector(entities, *, stock_entry=False, require_living=False, role=None):
    """Bind a derived defeat condition to the canonical Actor in this World.

    The original Tag Name remains untouched. Mission entry can rebind the
    selector from the canonical Actor if the native registry slot changes.
    """
    root = canonical_actor(entities, stock_entry=stock_entry)
    if role is not None and (root is None or root.table.fields['EntPath'].string().casefold()!=role['native_template']):
        raise ValueError('Native Warrior selector differs from the verified campaign role')
    if require_living and (root is None or checkpoint.actor_health(root.table.fields) <= 0):
        raise ValueError('One living canonical Warrior required for tactical admission')
    if root is None:
        return None
    if root.table.fields['Player Index'].integer() not in (1, 38):
        raise ValueError('Campaign Warrior must occupy the original shared squad')
    if not 1 <= root.index < entities.limit or not 0 <= root.generation <= 65535:
        raise ValueError('Canonical Warrior needs a current native registry entry')
    return f'{SELECTOR_PREFIX}{root.index << 16 | root.generation:08X}'


def mark_payload(world, *, stock_entry):
    """Mark the stock entry Warrior or migrate the verified legacy premade."""
    root = canonical_actor(squad.entity_file(world), stock_entry=stock_entry)
    if root is None:
        return world.payload, None
    table = root.table
    existing = table.fields.get('Tag Name')
    if existing is not None and existing.string():
        if existing.string() != TAG:
            raise ValueError('Warrior already has a different original native tag')
        return world.payload, root.index
    fields = [(name, field.kind, field.raw) for name, field in table.fields.items() if name != 'Tag Name']
    serialize = native.coop.spawn._serialize
    if serialize(table.properties()) != world.payload[table.offset:table.end]:
        raise ValueError('Original native Warrior property table differs')
    updated = serialize(fields + [('Tag Name', 4, native.coop.spawn._string(TAG))])
    return native.replace(world.payload, [(table.offset, table.end, updated)]), root.index


def mark(raw, *, stock_entry=False, saved=True):
    """Return a derived World with the canonical tag. Source saves stay immutable."""
    world = squad.saved_world(raw) if saved else squad.m.parse(raw)
    payload, index = mark_payload(world, stock_entry=stock_entry)
    if payload == world.payload:
        return raw, index
    packed = world.header[:-8] + struct.pack('<II', len(payload), len(payload)) + zlib.compress(payload)
    marker = tagged_warrior(squad.entity_file(squad.m.parse(packed)))
    if marker is None or marker.index != index:
        raise ValueError('Canonical Warrior tag did not roundtrip')
    if saved:
        packed = raw[:raw.index(b'<world>\0')] + packed
    return packed, index
