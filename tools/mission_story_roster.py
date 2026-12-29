"""Current-roster preparation of a story mission from a genuine native start Save (isolated M4-M9 preparation).

``campaign_freeport_roster.Mission`` descriptors for the story missions.  ``harness_context3`` carries a mission through
the UNCHANGED Alpha 3.1 Rock Falls (context 3) admission chain for native test runs only: the lobby base takes the
context-3 name and the World travels as ``mission03.sav`` (see ``story_fixture.context3_package``).
"""
from tools import campaign_checkpoint as checkpoint
from tools import campaign_freeport_roster as shared
from tools import campaign_rockfalls_roster as rockfalls
from tools import mission_campaign_failure as failure
from tools import mission_freeport_continuation as f
from tools import mission_m1015_fixes as fixes
from tools import mission_story_continuation as sc
from tools import mission_story_quests as sq

ENEMY_TEAM = {'mission04': 'General Raiders', 'mission05': '4 Surface Critters (S)', 'mission06': 'Beastlords',
              'mission07': 'Beast Lords (T)', 'mission08': 'Assassins', 'mission09': 'SuperMutants', 'mission10': 'SuperMutants',
              'mission11': 'Invaders', 'mission12': 'Team 2', 'mission15': '(R) Reavers', 'mission16': 'Robots (R)',
              'mission17': 'Thevz', 'mission19': 'Robots', 'mission21': 'Robots', 'mission22': 'Robots', 'mission23': 'Robot',
              'mission24': 'Robots', 'mission25': 'Robots', 'mission26': 'Robots'}
_UNUSED = {'mission04': 'General Raiders'}   # first enabled hostile team of the original script (teams[2])
HARNESS_BASE = rockfalls.BASE_NAME          # 'missions/alpha02-continuation/RockFalls-Base.mis'


class Adapter:
    """Module-shaped adapter (``BASE_NAME``/``base_bytes``/``build_bytes``) of one story mission."""

    def __init__(self, story, *, base_name, source_path=None):
        # ``source_path``: the base path of an original (single-player) World; the preparation fixtures record a
        # Load-rewritten path, the stock campaign records the original map (the product passes it)
        self.story, self.BASE_NAME = story, base_name
        self.mission = sc.saved_mission(story, source_path=source_path or sc.native_start_path(story),
                                        derived_path=base_name)

    def base_bytes(self, raw):
        return sc.base_bytes(raw, self.story)

    def build_bytes(self, save, original_base, mp22, *, profile, ownership=None, roster=None,
                    remaining_triggers=None):
        return f.build_saved_bytes(save, original_base, mp22, profile=profile, ownership=ownership, roster=roster,
                                   remaining_triggers=remaining_triggers, mission=self.mission)


def quest_adapter(story):
    script = sq.SCRIPTS[story.stem]

    def adapt(saved, *, roster, fresh, **options):
        saved, report = sq.adapt_saved(saved, script, roster=roster, fresh=fresh)
        saved, authoring = fixes.apply_saved(saved, story.stem, fresh=fresh)        # shipped authoring defects (M10-M15 only)
        if authoring['applied']:
            report = dict(report, saved_sha256=authoring['saved_sha256'], authoring_fixes=authoring)
        return saved, report
    adapt.accepts_fresh = True       # `Prepared.build` tells it whether this is an original import or a canonical reload
    return adapt


def harness_context3(story, zones, controllers, kinds):
    """A context-3 ``Mission`` for ``story`` (TEST HARNESS ONLY)."""
    adapter = Adapter(story, base_name=HARNESS_BASE)
    # shared squad-lost rule: the first enabled enemy team of the original script wins when both squads fall
    failure.register_context(story.stem, HARNESS_BASE, ENEMY_TEAM[story.stem], host=story.host_team,
                             shared=story.shared_team)
    return shared.Mission(3, story.stem, 'mission03.sav', checkpoint.ROCKFALLS_MAP, sc.native_start_path(story),
                          zones, tuple(controllers), tuple(kinds), adapter, quest_adapter(story), lobby_rename=False, ownerless_units=True)


def coop_package(native_package, split, mp22, original, *, story):
    """TEST HARNESS: a canonical co-op context-3 save (39 controllers, embedded owners) from a native start package.

    ``split`` maps the native party's ``Display Name`` keys to owner 1 (Host) or 38 (Guest).  Returns
    ``(package bytes, prepared, report)``; the package carries exactly the members the Alpha 3.1 chain loads for
    context 3 (``bunker01.sav``, ``mission01..02.sav``, ``mission03.sav`` = the story World, ``save.cam``).
    """
    from tools import story_fixture as fixture
    files = fixture.context3_package(native_package, story_world=story.stem + '.sav')
    order = ['bunker01.sav', 'mission01.sav', 'mission02.sav', 'mission03.sav', 'save.cam']
    raw = fixture.package(native_package, files, order=order)
    world = f.native.saved_world(files['mission03.sav'])
    entities = f.native.entity_file(world)
    count = f.m.Reader(world.payload, entities.end).uint()
    starts = f.coop.team._positions(world.payload, f.PLAYER)
    rows, _ = f.players(world.payload, starts[0] - 4, len(starts))
    mission = harness_context3(story, count, [x['name'] for x in rows], [x['kind'] for x in rows])
    actors = [(n.index << 16 | n.generation, checkpoint.template_path(n.table.fields['EntPath'].string()),
               n.table.fields['Display Name'].string()) for n in entities.slots.values()
              if n.table and entities.classes[n.kind] == 'Actor' and 'Player Index' in n.table.fields
              and n.table.fields['Player Index'].integer() == 1]
    record = checkpoint.encoded(dict(schema='fot-coop-ownership-2',
                                     checkpoint_campaign_sha256=checkpoint.sha(files['save.cam']),
                                     checkpoint_world_sha256=checkpoint.sha(files['mission03.sav']),
                                     actors=[dict(native_full_id=i, native_template=t, owner=split[n])
                                             for i, t, n in actors]))
    prepared = shared.prepare(raw, record, mission=mission)
    built, report = prepared.build(original, mp22)
    members = {name.split('/')[-1]: data for name, data in built.items() if name.startswith('user/alpha02-continuation/')}
    return fixture.package(native_package, members, order=order), prepared, report


FIXTURE_DIR = 'poc/missions4-9/fixtures'
_TAG = {'mission04': 'm4', 'mission05': 'm5', 'mission06': 'm6', 'mission07': 'm7', 'mission08': 'sf', 'mission09': 'm8', 'mission10': 'm9'}


def native_census(stem, root=None):
    """(facts, count, rows) of the genuine native start World of ``stem``: zones, remaining triggers, controller names/kinds."""
    from pathlib import Path
    import struct
    root = Path(root) if root else Path(f.m.ROOT)
    raw = (root / FIXTURE_DIR / ('%s-native-%s.sav' % (_TAG[stem], stem))).read_bytes()
    world = f.native.saved_world(raw)
    entities = f.native.entity_file(world)
    zones = f.m.Reader(world.payload, entities.end).uint()
    starts = f.coop.team._positions(world.payload, f.PLAYER)
    rows, _ = f.players(world.payload, starts[0] - 4, len(starts))
    triggers = struct.unpack_from('<I', world.payload, world.payload.index(f.MANAGER) + len(f.MANAGER))[0]
    return (dict(zones=zones, triggers=triggers, names=tuple(x['name'] for x in rows), kinds=tuple(x['kind'] for x in rows)),
            len(rows), rows)
