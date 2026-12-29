"""Co-op base adapters and saved-World descriptors for the original story missions M4-M9 (isolated preparation).

Generalizes ``mission_rockfalls_continuation``: the derived *lobby base* is the original mission with the second human
(Guest, player 38) appended to the multiplayer header on a Co-op team, nothing else changed; the saved-World overlay
(``mission_freeport_continuation.build_saved_bytes``) keeps the native entity/script graphs and adds the same Guest
controller, the active Co-op team record and the relation-matrix cells.  Each mission is pinned by the SHA-256 of the
original file the installed game loads, its controller identities, its original trigger count and its header shape.
The Co-op seat is team 8 ``Co-op BOS`` (allied +10 to team 1).  Missions whose original script already names team 8
(M5 Peoria, M6 Quincy, M8 St. Louis) cannot take it, so they use the *shared-team variant*; so do M7 Mardin and M9 Jefferson
by policy (``Story.shared_team``): the Guest is a second
human on the Host's own team 1 (MPH header and Guest controller team 1; no team record, relation or trigger edits).
That variant also makes team-level script predicates (``Quantity - Team`` item counts, team alive-in-zone) include the
Guest's soldiers.  Its native lobby/Join behaviour is NOT yet proven (see OVERNIGHT_RECOVERY.md).

Sequence (owner, 2026-11-22): M4 Macomb ``mission04``, M5 Peoria ``mission05``, M6 Quincy ``mission06``,
M7 Mardin ``mission07``, M8 St. Louis ``mission09``, M9 Jefferson ``mission10``.  The optional Springfield mission
``mission08`` (Track A) is outside that sequence; its ``number`` 10 only places it after Jefferson.  Campaign M10-M15
(Alpha 5 Checkpoint 2) follow as 11-16; the number only orders this table (the campaign's own story number is the file
number, ``campaign_story_table.Story.number``).
"""
from dataclasses import dataclass
import struct

from tools import mission_freeport_continuation as f
from tools import mission_story_audit as audit

m, coop = f.m, f.coop
string, pack = f.string, f.pack
GUEST_TEAM = 8
DERIVED_DIR = 'missions/alpha02-continuation/'


def native_start_path(story):
    """Base path recorded in a World the stock game saved from a Load-rewritten fresh start (see Opus report)."""
    return 'user/$$current$$/%s.mis' % story.stem


@dataclass(frozen=True)
class Story:
    """Pinned facts of one original story mission (from ``tools.mission_story_audit``)."""
    number: int                 # M4..M9 in the owner's sequence
    stem: str                   # original file stem
    place: str
    sha256: str                 # of the file the installed game loads (loose patch copy when present)
    controllers: int
    triggers: int
    names: tuple                # original MPH team names (before Co-op BOS)
    teams: tuple                # original MPH team numbers
    host: str                   # the original human controller name
    mph_offset: int
    team8_free: bool            # original script leaves Team 8 unused (a pin of the original file, verified in ``base_bytes``)
    force_shared_team: bool = False   # policy: use the shared-team variant although Team 8 is free (M7/M9, see ``shared_team``)
    header_host_team: int = 1   # the human's team in the original multiplayer header (Newton: 0, although the stock campaign
                                # puts the player on team 1 in the saved World and the map's relations are authored for team 1)

    @property
    def source_path(self):
        return 'campaigns/missions/core/%s.mis' % self.stem

    @property
    def shared_team(self):
        """True when the Guest is a second human on the Host's team 1 (no Co-op BOS team 8).

        Required where the original script names team 8 (M5/M6/M8).  Also chosen for M7 Mardin and M9 Jefferson although their
        Team 8 is free (Astra review, ``FINAL_STATUS.md``): both original scripts count the BOS team in encounter predicates
        (Mardin's prison and Beast Lord chamber triggers) and change faction relations *toward the BOS team* during play
        (Mardin ``Free Prisoners`` / ``Mother is freed``, Jefferson Erkal and Thelma).  A separate Guest team would be excluded
        from the former and would not inherit the latter, whereas team 1 is the authored identity for both.  M4 Macomb is shared
        for a different reason: its mission-critical Hummer is boarded by a human (the engine then gives the vehicle that owner,
        see the M8 start fixture), and only the shared-team test identity carries the human-owned-Vehicle roster, cache and Save
        hooks.  Every story M4-M9 therefore uses the same Guest policy.
        """
        return self.force_shared_team or not self.team8_free

    @property
    def host_team(self):
        return self.names[0]

    @property
    def base_name(self):
        return '%s%s-Base.mis' % (DERIVED_DIR, self.place)


STORY = {s.stem: s for s in (
    Story(4, 'mission04', 'Macomb', 'e0a67ee5570bab3a4e5a9b20105b0829079f6f7981eb79a1990a31f1ce21bb5e', 28, 28,
          ('BOS', 'General Raiders', 'Dogs on corpse', 'Rocket guy', 'The Library Person', 'Car guy'),
          (1, 2, 3, 4, 5, 6), 'BOS', 166, True, True),
    Story(5, 'mission05', 'Peoria', '111ab414a66c394406704c06e321d0088fd9579695e6942e073cffcdcf3dfb60', 48, 39,
          ('1 BOS (B)', '2 Elder (E)', '3 Tribals (T)', '4 Surface Critters (S)', '5 Turrets (G)',
           '6 Underground Critters (U)', '7 Tribal Animals (A)', '8 Sleeping Turrets'),
          (1, 2, 3, 4, 5, 6, 7, 8), '(B) BOS', 251, False),
    Story(6, 'mission06', 'Quincy', '99c8b1ca15fdd807c120bf7dbdeae4270f4be77c5c7ab8d8b59de320c3d1b4dd', 48, 100,
          ('BOS', 'Beastlords', 'Civilians', 'Beasts', 'Ghouls', 'Captives', 'Freed Captives', 'Hostage Killers'),
          (1, 2, 3, 4, 5, 6, 7, 8), 'BOS', 186, False),
    Story(7, 'mission07', 'Mardin', '4c6f9cbef4d840086f09ee467226e9fd45157b0362fab155757631359935b9af', 54, 52,
          ('BOS (B)', 'Beast Lords (T)', 'Baby Deathclaws(D)', 'Deathclaw Matriarch (M)', 'Critters (C)',
           'Prisoners (P)'), (1, 2, 3, 4, 5, 6), 'BOS', 187, True, True),
    Story(8, 'mission09', 'StLouis', 'e0fabd3b68d49090d57096cc190c9ef3937c177b7c9f45b0930bd265c22bd67f', 33, 24,
          ('BOS', 'SuperMutants', 'Dummy_BOS', 'Dummy_SM', 'Burke', 'Talon Squad', 'SM_Interogator', 'Barnaky'),
          (1, 2, 3, 4, 5, 6, 7, 8), 'BOS', 184, False),
    Story(9, 'mission10', 'Jefferson', '820808192cc7c4470e544f45e8d560d828b9ed5ded4bb9d3446619bdb6e7e2ed', 35, 39,
          ('BOS', 'SuperMutants', 'MutantFreaks', 'SMCommander', 'SMScientist', 'RunningMutants'),
          (1, 2, 3, 4, 6, 7), 'BOS', 162, True, True),
    Story(10, 'mission08', 'Springfield', '578c4816aa69f100b000c0893596fa2635b58859202be6b1ffceaf8aab38b48d', 34, 33,
          ('Bos', 'Ghouls', 'Assassins', 'Civilians', 'Avellone', 'RightWing_Nutral', 'Crowd', 'Angry Crowd'),
          (1, 2, 3, 4, 5, 6, 7, 8), 'BOS', 182, False),
    # Campaign M10-M15 (original files 11, 12, 15, 16, 17, 19), numbered 11-16 here after Springfield.  All use the
    # shared team 1.
    Story(11, 'mission11', 'KansasCity', '8255bbaba5f91573433e64d88268be5da719961afbcbebf7025d4ff411f8c5de', 31, 61,
          ('BOS', 'Ghouls', 'Invaders', 'Acolytes', 'First Wave', 'Second Wave', 'Third Wave'),
          (1, 2, 3, 4, 5, 6, 7), 'BOS', 163, True, True),
    Story(12, 'mission12', 'Osceola', '21d1cb082db9679c1fd193fd54a018a0fda1d8d75b576c3070db644bbe90a425', 32, 48,
          ('BOS', 'Team 2', 'Team 3', 'Team 4', 'Team 5', 'Team 6', 'Team 7', 'Team 8'),
          (1, 2, 3, 4, 5, 6, 7, 8), 'BOS', 160, True, True),
    Story(13, 'mission15', 'JunctionCity', '651dd93daf9e3c59a779e2b212abcc44b35ea6b525dd446f2c9cda4c38653222', 35, 51,
          ('(B) BOS', '(R) Reavers', '(C) Civillian Fodder', '(S) Civillian Survivor', "(G) Chuck's Gang",
           '(U) Critters', 'Mayor', '(R) Entrenched Reavers'),
          (1, 2, 3, 4, 5, 6, 7, 8), 'BOS Squad (B)', 240, False, True),
    Story(14, 'mission16', 'GreatBend', '0dc3d3b3b03f4d175ac8e31a8b173a92c71f30d43f46d6b94104992c0b1dff37', 28, 23,
          ('Human (BOS)', 'Robots (R)', 'NPC Civilians (C)', 'Explodable Tanks (X)', 'Panicked Civilians (P)'),
          (1, 2, 3, 4, 5), 'Human', 173, True, True),
    Story(15, 'mission17', 'Coldwater', '22778deba02d8817a682d7f0dab29b822afb372289fb74acca9141da6666d852', 32, 42,
          ('BOS', 'Thevz', 'Critters', 'Tier 1', 'Tier 2', 'Tier 3', 'Tier 4', 'Tier 5'),
          (1, 2, 3, 4, 5, 6, 7, 8), 'BOS', 161, False, True),
    Story(16, 'mission19', 'Newton', '7471a75bafd3eb7c92cf639cb1fcdd7bd840668f9367a88452ea814f713efe1d', 34, 50,
          ('Bos', 'Robots', 'Reavers', 'SG Guns', 'SG Guns_Deactivated'),
          (1, 2, 3, 4, 5), 'BOS', 133, True, True, header_host_team=0),
    # Campaign M16-M20 and the Calculator (original files 21-26), numbered 17-22 here.  Shared team 1 for all (as M10-M15); Vault 0
    # and the Calculator name their human controller ``Human`` (the lobby relabels it ``Host``), Vault 0 has empty records for
    # teams 7 and 8 (``team8_free`` False).
    Story(17, 'mission21', 'CanyonCity', '935d59b532f34b7f9bec1d5b5f8f9367d772fb2916b6fcfb8f68f39d4e22d68a', 28, 24,
          ('BOS', 'Robots', 'Nodes', 'Terminals'), (1, 2, 3, 4), 'BOS', 106, True, True),
    Story(18, 'mission22', 'BuenaVista', 'e1dda734f98317a651338ff512291090d0615dbe254c2960baa17c563b044d4e', 40, 68,
          ('BOS', 'Robots', 'Brahmin', 'Disabled_SG'), (1, 2, 3, 4), 'BOS', 110, True, True),
    Story(19, 'mission23', 'ScottCity', '771cdc16d5541548cba3e98768627a7db9dc4b702e5c665296eaf423c7dfd61f', 75, 53,
          ('BOS', 'Robot', 'Prisoners', 'Critters', 'Kerr', 'Sebastion'), (1, 2, 3, 4, 5, 6), 'BOS', 137, True, True),
    Story(20, 'mission24', 'CheyenneMountain', 'c73b6d66cfae8c8732edb8415cce87bdd32e2a5dc74b9648ba1a46f90060681a', 40, 38,
          ('BOS', 'Robots', 'machines'), (1, 2, 3), 'BOS', 92, True, True),
    Story(21, 'mission25', 'Vault0', '59cf3fc9c95a5a20e7c79bc66a98488c6e11fd67eec8271cf51e5d4c7d3065fb', 37, 43,
          ('BOS', 'Robots', 'Prisoners', 'Confused Robots', 'Vault 0 Citizens', 'Dagger Squad'),
          (1, 2, 3, 4, 5, 6), 'Human', 162, False, True),
    Story(22, 'mission26', 'Calculator', '9f6f067d2774850568edec42aec5408b1a2aad51ccf9c8fd54ebd4b3c2d9d8c1', 14, 41,
          ('Bos', 'Robots', 'Brains', 'Calculator', 'Converted General'), (1, 2, 3, 4, 5), 'Human', 135, True, True),
)}


def by_number(number):
    for story in STORY.values():
        if story.number == number:
            return story
    raise ValueError('Story mission M4-M20 required')


def team_names(parsed_payload):
    """The nine native Team v2 record names of an original World (index 0 is the unassigned team)."""
    starts = coop.team._positions(parsed_payload, f.TEAM)
    return [f.text(m.Reader(parsed_payload, s + len(f.TEAM))) for s in starts]


def lobby_host(story):
    """The Host's label in the lobby base.  The stock lobby never offers player 1 under the SP placeholder name ``Human``
    (Great Bend), so it is relabelled as ``campaign_bunker_load.selectable_base`` does; the saved World keeps its name."""
    return 'Host' if story.host == 'Human' else story.host


def base_bytes(raw, story):
    """The co-op lobby base: the pinned original with Guest (38) appended to the MPH header.

    Free team 8: the Guest sits on a new ``Co-op BOS`` team 8.  Occupied team 8: shared-team variant, the Guest is on
    team 1 and no team is added.

    Returns ``(bytes, names)`` where ``names`` are native team records 1..7 exactly as the saved-World overlay
    expects them (``build_saved_bytes`` compares the saved World's teams 1..7 with this list).
    """
    if m.sha256(raw) != story.sha256:
        raise ValueError('Exact original %s base required' % story.place)
    before = m.parse(raw)
    vectors, at, mode, maximum = coop.team._mph(before.payload)
    values = [[v for _, v in row] for row in vectors]
    if (values[0] != list(story.names) or values[1] != list(story.teams)
            or values[2:] != [[story.host], [1], [story.header_host_team], [0]]
            or (at, mode, maximum) != (story.mph_offset, 0, 2)):
        raise ValueError('Original %s metadata differs' % story.place)
    records = team_names(before.payload)
    # Each MPH (name, team number) must name that native team record; the other enabled records (Team 7, an
    # unlisted team such as Jefferson's Dogs) are carried as they are.
    if len(records) != 9 or any(records[t] != n for n, t in zip(story.names, story.teams)):
        raise ValueError('Original %s team records differ' % story.place)
    if story.team8_free != (records[8] == 'Team 8'):
        raise ValueError('Original %s team 8 occupancy differs from its pin' % story.place)
    old_names = records[1:8]
    team = 1 if story.shared_team else GUEST_TEAM
    values[4][0] = 1                    # the lobby seats the Host where the campaign does
    values[2][0] = lobby_host(story)
    if not story.shared_team:
        values[0].append('Co-op BOS')
        values[1].append(GUEST_TEAM)
    values[2].append('Guest')
    values[3].append(38)
    values[4].append(team)
    values[5].append(0)
    prefix = before.payload[:8]
    for index, row in enumerate(values):
        prefix += struct.pack('<I', len(row)) + b''.join(string(v) if index in (0, 2) else struct.pack('<I', v)
                                                         for v in row)
    payload = prefix + struct.pack('<II', 2, 2) + before.payload[at + 8:]
    result = pack(before, payload)
    _, new_at, _, _ = coop.team._mph(payload)
    if payload[new_at + 8:] != before.payload[at + 8:]:
        raise ValueError('%s base body changed' % story.place)
    return result, old_names


def saved_mission(story, *, source_path=None, derived_path=None):
    """The ``SavedMission`` descriptor for ``mission_freeport_continuation.build_saved_bytes``.

    ``source_path`` defaults to the original campaign path; a World saved by the stock game from a Load-rewritten
    start records ``user/$$current$$/<stem>.mis`` instead (``NATIVE_START_PATH``).  ``derived_path`` lets a test
    harness name the lobby base of an existing context.
    """
    return f.SavedMission(story.place, source_path or story.source_path, derived_path or story.base_name,
                          story.sha256, story.controllers,
                          story.host, story.triggers, lambda raw, s=story: base_bytes(raw, s),
                          guest_team=1 if story.shared_team else GUEST_TEAM, ownerless_units=True)


def original(story):
    raw, _ = audit.original_bytes(story.stem)
    return raw
