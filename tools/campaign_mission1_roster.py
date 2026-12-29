"""Mission 1 (Brahmin Wood) as an ordinary co-op story mission of context 3 (V1.2).

New Campaign's single-player Mission 1 World, taken before its first tick, is prepared like the start World of any later
story mission: the Guest is added as controller 38, the soldiers are divided between the players, the original script's
Player 1 rules are extended to the Guest, and the result is opened as a Co-op Load.  The co-op maps that today's New
Campaign opens (``mission_m1_story`` and its builders) are untouched; campaigns started on them keep their own routes.

This mission is deliberately NOT in ``campaign_story_table.STORIES``.  Its World has the path of the completed Mission 1
cache (``campaign_checkpoint.MAP``), which the first Bunker, the Mission 1 export and the workers read with the opposite
meaning.  "Mission 1 running" is told apart by what the package holds (the campaign and this one World, no soldier in the
campaign's party, nothing completed), never by the path.

The protagonist rule is the other missions' (``campaign_warrior``): the co-op map's own "Protagonist dead" trigger has no
counterpart here.
"""
from functools import lru_cache
import struct

from tools import campaign_checkpoint as checkpoint
from tools import campaign_freeport_roster as shared
from tools import mission_campaign_failure as failure
from tools import mission_freeport_continuation as native
from tools import mission_story_continuation as sc
from tools import mission_story_quests as sq
from tools import mission_story_roster as prepared
from tools.mission_preset_registry import PRESETS

SLUG = 'mission01'
WORLD = 'mission01.sav'
LOBBY = shared.FIRST_MISSION_LOBBY
ENEMY = 'Raiders (R)'       # wins when both squads are lost: the first enemy team that fights the party
ZONES = 7

STORY = sc.Story(1, SLUG, 'BrahminWood', 'c34677c79b8eed2585bf94bcd78d7e36256bc832d85895a285d185348cffdc57', 38, 47,
                 ('BOS', 'Tribals (T)', 'Raiders (R)', 'Sentries (B)', 'Hostages', 'Brahmin'), (1, 2, 3, 5, 6, 7), 'BOS',
                 151, True, True)      # shared team 1, as Missions 4 to 20: the original relations toward BOS then include the Guest

CONTROLLERS = (
    'Scenery', 'BOS', '(T) Outcasts (B)', '(R) Patrol (C)', '(R) Dog (C)', '(R) Sentry (D)', '(R) Guards (D)', '(R) Guard-1 (F)',
    '(R) Guard-2 (F)', '(R) Dog1 (G)', '(R) Dog2 (G)', '(E) Elder (H)', '(R) Guard (H)', '(R) Sentry (I)', '(R) Guard (I)',
    '(R) Snipers (J)', '(R) Ambush (K)', '(R) Sniper (L)', '(R) Bunker (L)', '(R) Patrol1 (K)', '(R) Dog (K)', '(R) Patrol2 (K)',
    '(B) BOS (A)', '(E) Elder2 (B)', 'Tower Sniper', 'Tribal Hostages', 'Leader Bunker Patrol', 'Ruins Ambushers',
    'Bunker Front Patrol', 'Ruins Patrol', 'Sleeping Dogs', 'EXTRA Brahmin', 'X_Wolf', 'X_RaidWolf', 'X_RaidPat', 'X_Mourners',
    'Horus', 'Long Patrol')
KINDS = (0, 2) + (1,) * 36

# The squad at the start: the chosen premade (the Host's) and two recruits.  Each recruit's template and the player who
# gets the soldier; the Guest's share is every row of this list, so no rule below names a particular recruit.
HOST = 1
GUEST_SOLDIERS = (('entities/recruits/hm09.ent', 38), ('entities/recruits/hf03.ent', 38))
PREMADES = frozenset(template.casefold() for _, _, template in PRESETS)

_EXIT_DEBRIEFS = ('DEBRIEF - All BOS survived, no Tribals lost - 150 XP - Gain Reputation',
                  'DEBRIEF - All BOS survived, Tribals lost - lose Reputation',
                  'DEBRIEF - some BOS survived, NO Tribals lost - Gain Reputation',
                  'DEBRIEF - some BOS survived, Tribals lost - Lose Reputation')
_CASUALTIES = ('EVENT - Player takes Casualties', 'CVAR_M01_INITIATES_DEAD')

# The original script's Player 1 rules, extended to the Guest.  The same rules today's co-op map has
# (``mission_m1_story`` and the map builders), produced by the story missions' own mechanism.
SCRIPT = sq.Script(
    awards={'MISSION_COMPLETE - Raider Leader Eliminated - 600 XP': 600,
            'SUCCESS - Prisoner Guards Killed - 100 XP': 100,
            _EXIT_DEBRIEFS[0]: 150},
    exits=frozenset(_EXIT_DEBRIEFS + ('CVAR_M01_COMPLETE',)),
    quantities=frozenset(),
    guest_copies=frozenset(_CASUALTIES),
    # the raider leader speaks once, whichever player he sees: one flag per speech, shared by every copy
    guarded=(('SPEECH - Raider Leader Perceives Player', 'M01_COOP_Leader_Greeted'),
             ('SPEECH - Raider Leader Dying', 'M01_COOP_Leader_Dying')),
    adjacent=frozenset(_CASUALTIES),     # a Guest's loss is recorded before the debriefs below it are tested
    views=('MISSION_FAILED - Elder dead',))


def initial_owner(template):
    """The player who gets the soldier of ``template`` in the start squad; any other soldier is refused."""
    folded = template.casefold()
    if folded in PREMADES:
        return HOST
    owner = dict(GUEST_SOLDIERS).get(folded)
    if owner is None:
        raise ValueError('Soldier does not belong to the Mission 1 start squad: ' + template)
    return owner


def check_initial_owners(rows):
    """``rows`` (``native_template``, ``owner``) must be exactly the start squad with its fixed owners."""
    seen = sorted('premade' if row['native_template'].casefold() in PREMADES else row['native_template'].casefold()
                  for row in rows)
    if seen != sorted(['premade', *(template for template, _ in GUEST_SOLDIERS)]):
        raise ValueError('Mission 1 starts with one premade and each of its recruits')
    if any(row['owner'] != initial_owner(row['native_template']) for row in rows):
        raise ValueError('Mission 1 start soldiers have fixed owners')


def _adapt_script(saved, *, roster, fresh, **options):
    return sq.adapt_saved(saved, SCRIPT, roster=roster, fresh=fresh)


_adapt_script.accepts_fresh = True      # `Prepared.build`: an original import receives the Guest's copies, a reload keeps its own


@lru_cache(maxsize=1)
def mission():
    """The ``campaign_freeport_roster.Mission`` of the running first mission."""
    adapter = prepared.Adapter(STORY, base_name=LOBBY, source_path=STORY.source_path)
    failure.register_context(SLUG, LOBBY, ENEMY, host=STORY.host_team, shared=STORY.shared_team)
    return shared.Mission(3, SLUG, WORLD, checkpoint.MAP, STORY.source_path, ZONES, CONTROLLERS, KINDS, adapter,
                          _adapt_script, lobby_rename=False, ownerless_units=True, number=1,
                          import_owners=check_initial_owners)


_ORIGINAL = {}


def install_original(raw):
    """Keep the original Mission 1 map from the launcher's verified references; both games rebuild the lobby map from it.
    Anything else leaves the story Mission 1 unusable (``original`` refuses it) while everything else works."""
    if checkpoint.sha(raw) == STORY.sha256:
        _ORIGINAL[SLUG] = raw


def original():
    if SLUG not in _ORIGINAL:
        raise ValueError('Original story map required: ' + SLUG)
    return _ORIGINAL[SLUG]


def lobby_base(original_map):
    """The staged lobby map ``LOBBY``: the same bytes a preparation builds, so a joining Guest has it before delivery."""
    adapter = mission().adapter
    header, _ = adapter.base_bytes(original_map)
    return shared._audited_base(header, original_map, SLUG, False)[0]


def host_preparation(raw):
    """``(owners, prepared)`` for a running Mission 1 package: New Campaign's start World takes the start squad's fixed
    owners, a World already saved in co-op (it names the lobby map as its base) keeps the owners it holds."""
    saved = native.native.saved_world(shared.bunker.members(raw, first_mission=True)[WORLD])
    if native.text(native.m.Reader(saved.payload)) == LOBBY:
        return shared.prepare_embedded(raw, mission=mission())
    owners = initial_ownership(raw)
    return owners, shared.prepare(raw, owners, mission=mission())


def start_preparation(raw):
    """``host_preparation`` for New Campaign's staged file, which may only be the untouched single-player start: the
    original map's World (a co-op save names the lobby map).  A start whose triggers have run is refused when the files are
    built (``mission_story_quests``)."""
    saved = native.native.saved_world(shared.bunker.members(raw, first_mission=True)[WORLD])
    if native.text(native.m.Reader(saved.payload)) != STORY.source_path:
        raise ValueError('The New Campaign start must be the original single-player Mission 1')
    return host_preparation(raw)


def chosen_in_lobby(memory):
    """The campaign variables of the Host's two lobby choices, read from the admitted World: difficulty (``World+0x779``)
    and Reserve Recruit XP (``World+0x7c3``: 1 Enabled, 2 Disabled, 0 none shown)."""
    from tools import campaign_reserve_xp as reserve
    from tools.campaign_roster_format import CAMPAIGN_DIFFICULTY_VARIABLE, DIFFICULTY_CHOICES
    world = memory.u32(reserve.WORLD)
    if not world:
        raise ValueError('The admitted World is not there yet')
    difficulty = memory.u32(world + 0x779)
    option = memory.read(world + reserve.OPTION_BYTE, 1)[0]
    if difficulty >= len(DIFFICULTY_CHOICES) or option > reserve.CHOSEN_DISABLED:
        raise ValueError('Unexpected lobby choice words')
    chosen = {CAMPAIGN_DIFFICULTY_VARIABLE: str(difficulty)}
    if option:
        chosen[reserve.VARIABLE] = '1' if option == reserve.CHOSEN_ENABLED else '0'
    return chosen


def published_start(raw, variables):
    """New Campaign's start save as the player keeps it: the captured package with the campaign variables of the choices
    the Host made in the lobby (difficulty, Reserve Recruit XP).  The game writes them into a campaign only at its next
    save, so without them a later Load of this file would start at Normal without reserve experience.  Nothing else changes."""
    files = shared.bunker.members(raw, first_mission=True)
    def sized(data):            # a member's size and bytes; its path in front of them stays as the game wrote it
        return struct.pack('<I', len(data)) + data
    old = sized(files['save.cam'])
    if raw.count(old) != 1:
        raise ValueError('One campaign member required')
    published = raw.replace(old, sized(_with_variables(files['save.cam'], variables)))
    if shared.bunker.members(published, first_mission=True)['mission01.sav'] != files['mission01.sav']:
        raise ValueError('The World of the start save must stay as captured')
    return published


def _with_variables(cam, changes):
    """``cam`` with the named campaign variables set, a new one appended to the table (an ordered list, not a sorted one)."""
    reader = checkpoint.m.Reader(cam, len(checkpoint.CAM_HEADER))
    reader.take(1)
    checkpoint.text(reader)
    width, height = reader.uint(), reader.uint()
    reader.take(width * height * 4)
    checkpoint.text(reader)
    reader.uint()
    reader.take(8)
    count = reader.uint()
    checkpoint.portable_party(reader, count, roster=True)
    if reader.take(len(checkpoint.VAR_HEADER)) != checkpoint.VAR_HEADER:
        raise ValueError('Native campaign variables required')
    start = reader.offset
    number = reader.uint()
    keys = [checkpoint.text(reader) for _ in range(number)]
    if reader.uint() != number:
        raise ValueError('Campaign variable vectors differ')
    table = dict(zip(keys, [checkpoint.text(reader) for _ in range(number)]))
    table.update(changes)

    def strings(items):
        return struct.pack('<I', len(table)) + b''.join(
            struct.pack('<I', len(raw)) + raw for raw in (item.encode() for item in items))

    return cam[:start] + strings(table) + strings(table.values()) + cam[reader.offset:]


def initial_ownership(raw):
    """The ownership record of a package holding New Campaign's start World and campaign (no file of the player's)."""
    files, _, _, _, _, _, _, count, soldiers = shared._parse(raw, mission=mission())
    if count != len(CONTROLLERS):
        raise ValueError('The original single-player Mission 1 World is required')
    rows = []
    for ident, node in sorted(soldiers.items()):
        template = checkpoint.template_path(node.table.fields['EntPath'].string())
        rows.append(dict(native_full_id=ident, native_template=template, owner=initial_owner(template)))
    check_initial_owners(rows)
    return checkpoint.encoded(dict(schema='fot-coop-ownership-2', checkpoint_campaign_sha256=checkpoint.sha(files['save.cam']),
                                   checkpoint_world_sha256=checkpoint.sha(files[WORLD]), actors=rows))
