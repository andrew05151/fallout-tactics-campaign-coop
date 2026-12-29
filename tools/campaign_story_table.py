"""Story-mission descriptors and launcher resolvers (pure data; no files, process, network or assembler).

Step 0 of ``poc/alpha4/ALPHA4_OPUS_STORY_ARCHITECTURE_REPORT.md``: one table for everything that differs between story
missions, and resolvers that reproduce today's Mission 2/3 behaviour exactly, so later steps replace the literals ``2``,
``3``, ``'mission02.sav'`` by lookups.  **Not yet used by the launcher or the installer.**

Facts for Mission 4 onward come from the preparation branch (``prep/missions-4-9``, ``tools/mission_story_continuation.py``
and its FINAL_STATUS); the original-map digests and controller counts are checked against the original game files by
``tests/test_alpha4_story_table.py``.  A mission is ``admitted`` only when the co-op product can actually play it.  Still to be added before the table can drive
integration: derived-base digest, briefing id, content gating and the debrief rule (Macomb's completion flag does not
establish its Hummer-gated debrief).
"""
from dataclasses import dataclass
import re

from tools import campaign_alpha4_progression as progression

PREFIX = 'user/$$current$$/'
ORIGINAL = 'campaigns/missions/core/'
LOBBY = 'missions/alpha02-continuation/{}-Base.mis'


@dataclass(frozen=True)
class Story:
    stem: str                       # original map file stem (mission09 = St. Louis)
    place: str                      # lobby alias stem
    sha256: str                     # of the original map the installed game loads (loose copy when present)
    controllers: int                # original multiplayer-header controller count
    saved_controllers: int = 0      # controller records of the captured single-player start World
    guest_team: int = 1             # 8 = separate "Co-op BOS" team (Missions 2-3 as shipped); 1 = shared team (prep, Sol)
    width: int = 39                 # controller-table width the emitted 39-record gates must admit
    guest_relocation: int = 0       # original controller 38 moves to this index (0: no conflict)
    vehicle: str = ''               # original vehicle template the mission uses
    admitted: bool = False
    # lobby alias stem when it differs from ``place``: new aliases are as long as Rock Falls' name, which the original
    # lobby readability probes and name comparisons were sized for
    alias: str = ''

    @property
    def number(self):
        return int(self.stem[-2:])

    @property
    def cache(self):
        return self.stem + '.sav'

    @property
    def source_path(self):
        return ORIGINAL + self.stem + '.mis'

    @property
    def cache_path(self):
        return PREFIX + self.cache

    @property
    def lobby(self):
        return LOBBY.format(self.alias or self.place)

    @property
    def completion(self):
        return progression.BY_STEM[self.stem].completion


STORIES = (
    Story('mission02', 'Freeport', 'b4b5b20b80ad66a015e4271a0c1ca3456cfd90ced8327fe2e6435d714c9a4761', 0, 23, 8, admitted=True),
    Story('mission03', 'RockFalls', '6b365585e32e16ecee459093530c5d964c17b559a342e3f343b726d619f231cf', 0, 27, 8, admitted=True),
    Story('mission04', 'Macomb', 'e0a67ee5570bab3a4e5a9b20105b0829079f6f7981eb79a1990a31f1ce21bb5e', 28, 28,
          vehicle='vehicleHummer.ent', admitted=True, alias='Macomb-04'),
    Story('mission05', 'Peoria', '111ab414a66c394406704c06e321d0088fd9579695e6942e073cffcdcf3dfb60', 48, 48, width=49,
          guest_relocation=48, admitted=True, alias='Peoria-05'),
    Story('mission06', 'Quincy', '99c8b1ca15fdd807c120bf7dbdeae4270f4be77c5c7ab8d8b59de320c3d1b4dd', 48, 48, width=49,
          guest_relocation=48, admitted=True, alias='Quincy-06'),
    Story('mission07', 'Mardin', '4c6f9cbef4d840086f09ee467226e9fd45157b0362fab155757631359935b9af', 54, 54, width=55,
          guest_relocation=54, admitted=True, alias='Mardin-07'),
    Story('mission08', 'Springfield', '578c4816aa69f100b000c0893596fa2635b58859202be6b1ffceaf8aab38b48d', 34, 34,
          vehicle='vehicleBuggy.ent', admitted=True, alias='Spring-08'),
    Story('mission09', 'StLouis', 'e0fabd3b68d49090d57096cc190c9ef3937c177b7c9f45b0930bd265c22bd67f', 33, 33,
          vehicle='vehicleAPC.ent', admitted=True, alias='StLoui-09'),
    Story('mission10', 'Jefferson', '820808192cc7c4470e544f45e8d560d828b9ed5ded4bb9d3446619bdb6e7e2ed', 35, 35,
          vehicle='vehicleScouter.ent', admitted=True, alias='Jeffer-10'),
    # Campaign M10-M15 (Track B preparation poc/missions10-15/PREPARATION.md), admitted in Alpha 5 Checkpoint 2
    Story('mission11', 'KansasCity', '8255bbaba5f91573433e64d88268be5da719961afbcbebf7025d4ff411f8c5de', 31, 31,
          admitted=True, alias='Kansas-11'),
    Story('mission12', 'Osceola', '21d1cb082db9679c1fd193fd54a018a0fda1d8d75b576c3070db644bbe90a425', 32, 32,
          admitted=True, alias='Osceol-12'),
    Story('mission15', 'JunctionCity', '651dd93daf9e3c59a779e2b212abcc44b35ea6b525dd446f2c9cda4c38653222', 35, 35,
          admitted=True, alias='Juncti-15'),
    Story('mission16', 'GreatBend', '0dc3d3b3b03f4d175ac8e31a8b173a92c71f30d43f46d6b94104992c0b1dff37', 28, 28,
          admitted=True, alias='GreatB-16'),
    Story('mission17', 'Coldwater', '22778deba02d8817a682d7f0dab29b822afb372289fb74acca9141da6666d852', 32, 32,
          admitted=True, alias='Coldwa-17'),
    Story('mission19', 'Newton', '7471a75bafd3eb7c92cf639cb1fcdd7bd840668f9367a88452ea814f713efe1d', 34, 34,
          admitted=True, alias='Newton-19'),
    # Campaign M16-M20 and the Calculator (preparation branch prep/missions-16-20).  Buena Vista (40), Scott City (75) and
    # Cheyenne Mountain (40) own controller 38: the Guest takes it and the original moves to the end (width = count + 1).
    Story('mission21', 'CanyonCity', '935d59b532f34b7f9bec1d5b5f8f9367d772fb2916b6fcfb8f68f39d4e22d68a', 28, 28,
          admitted=True, alias='Canyon-21'),
    Story('mission22', 'BuenaVista', 'e1dda734f98317a651338ff512291090d0615dbe254c2960baa17c563b044d4e', 40, 40, width=41,
          guest_relocation=40, admitted=True, alias='BuenaV-22'),
    Story('mission23', 'ScottCity', '771cdc16d5541548cba3e98768627a7db9dc4b702e5c665296eaf423c7dfd61f', 75, 75, width=76,
          guest_relocation=75, admitted=True, alias='ScottC-23'),
    Story('mission24', 'CheyenneMountain', 'c73b6d66cfae8c8732edb8415cce87bdd32e2a5dc74b9648ba1a46f90060681a', 40, 40, width=41,
          guest_relocation=40, vehicle='vehicleNuke.ent', admitted=True, alias='Cheyen-24'),
    Story('mission25', 'Vault0', '59cf3fc9c95a5a20e7c79bc66a98488c6e11fd67eec8271cf51e5d4c7d3065fb', 37, 37,
          admitted=True, alias='Vault0-25'),
    Story('mission26', 'Calculator', '9f6f067d2774850568edec42aec5408b1a2aad51ccf9c8fd54ebd4b3c2d9d8c1', 14, 14,
          admitted=True, alias='Calcul-26'),
)
BY_STEM = {s.stem: s for s in STORIES}
ADMITTED = tuple(s.stem for s in STORIES if s.admitted)
_PATH = re.compile(r'(?:campaigns/missions/core/(mission[0-9]{2})\.mis|user/\$\$current\$\$/(mission[0-9]{2})\.sav)')


def story_of(path):
    """The story a campaign mission name or world-map location names (original map or cached World), else None."""
    match = _PATH.fullmatch(path) if isinstance(path, str) else None
    if match is None:
        return None
    return BY_STEM.get(match[1] or match[2])


def completed(completion):
    """Completed mission stems of a ``{'M1': 'TRUE', ...}`` report or a ``{stem: bool}`` progression result."""
    if all(key.startswith('M') for key in completion):
        return tuple(f'mission{int(key[1:]):02d}' for key, value in sorted(completion.items()) if value == 'TRUE')
    return tuple(stem for stem, done in sorted(completion.items()) if done)


def history_caches(completion):
    """The completed mission caches a departure pins besides Mission 1's (today: ``departure.history_members``)."""
    return tuple(stem + '.sav' for stem in completed(completion) if stem != 'mission01')


def open_stories(variables, admitted=ADMITTED):
    """Admitted stories the original Bunker triggers open and the campaign has not completed, in file order."""
    done = progression.completion(variables)
    return tuple(stem for stem in progression.available(variables) if stem in admitted and not done[stem])
