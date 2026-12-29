"""Original campaign identity and progression for Alpha 4 (pure data and pure checks; no files, process or network).

Source of truth: the original maps, decoded in ``poc/alpha4/evidence`` and checked against them by
``tests/test_alpha4_progression.py``.  Naming trap (dependency report, section "Naming"): campaign variables and map files are
numbered by mission *file*, world-map keys are not (St. Louis is ``mission09`` / ``CVAR_M09`` / ``mission_name_08``;
Springfield is ``mission08`` / ``mission_name_00``).  ``bunker02`` is Beta, ``bunker03`` Gamma, ``bunker04`` Delta.

Progression lives in Bunker triggers that read campaign variables; missions only set their completion flag.  The graph is not
linear: Macomb and Peoria open together and may be done in either order, Quincy needs both, Springfield is optional.
"""
from dataclasses import dataclass
import re


@dataclass(frozen=True)
class Mission:
    stem: str               # original map file (mission08 = Springfield)
    title: str
    location: str           # world-map key written by ``Open Mission``
    opened_by: tuple        # (bunker stem, trigger index) of the original ``Open Mission`` action; () for Mission 1
    requires: tuple         # completion variables the opening trigger tests
    supported: bool         # admitted as co-op content by this branch's current stage

    @property
    def number(self):
        return int(self.stem[-2:])

    @property
    def completion(self):
        return f'CVAR_M{self.number:02d}_COMPLETE'

    @property
    def cache(self):
        return self.stem + '.sav'


MISSIONS = (
    Mission('mission01', 'Brahmin Wood', 'mission_name_01', (), (), True),      # the campaign starts here
    Mission('mission02', 'Freeport', 'mission_name_02', ('bunker01', 13), ('CVAR_M01_COMPLETE',), True),
    Mission('mission03', 'Rock Falls', 'mission_name_03', ('bunker01', 14), ('CVAR_M02_COMPLETE',), True),
    Mission('mission04', 'Macomb', 'mission_name_04', ('bunker02', 15), ('CVAR_M03_COMPLETE',), True),
    Mission('mission05', 'Peoria', 'mission_name_05', ('bunker02', 15), ('CVAR_M03_COMPLETE',), True),
    Mission('mission06', 'Quincy', 'mission_name_06', ('bunker02', 18), ('CVAR_M04_COMPLETE', 'CVAR_M05_COMPLETE'), True),
    Mission('mission07', 'Mardin', 'mission_name_07', ('bunker02', 19), ('CVAR_M06_COMPLETE',), True),
    Mission('mission08', 'Springfield', 'mission_name_00', ('bunker02', 31), ('CVAR_M06_COMPLETE',), True),
    Mission('mission09', 'St. Louis', 'mission_name_08', ('bunker03', 18), ('CVAR_M07_COMPLETE',), True),
    Mission('mission10', 'Jefferson', 'mission_name_09', ('bunker03', 19), ('CVAR_M09_COMPLETE',), True),
    Mission('mission11', 'Kansas City', 'mission_name_10', ('bunker03', 19), ('CVAR_M09_COMPLETE',), True),
    # M11-M15 of the campaign (Alpha 5 Checkpoint 2).  Delta (bunker04) opens the last four.
    Mission('mission12', 'Osceola', 'mission_name_11', ('bunker03', 22),
            ('CVAR_M10_COMPLETE', 'CVAR_M11_COMPLETE'), True),
    Mission('mission15', 'Junction City', 'mission_name_12', ('bunker04', 12), ('CVAR_M12_COMPLETE',), True),
    Mission('mission16', 'Great Bend', 'mission_name_13', ('bunker04', 13), ('CVAR_M15_COMPLETE',), True),
    Mission('mission17', 'Coldwater', 'mission_name_14', ('bunker04', 13), ('CVAR_M15_COMPLETE',), True),
    Mission('mission19', 'Newton', 'mission_name_15', ('bunker04', 16),
            ('CVAR_M16_COMPLETE', 'CVAR_M17_COMPLETE'), True),
    # M16-M20 (preparation branch prep/missions-16-20).  Epsilon (bunker05) opens the first four; Vault 0 and the Calculator are
    # opened by the maps themselves (``Goto Mission`` from Cheyenne Mountain and from Vault 0), not by a Bunker trigger, so
    # ``opened_by`` is empty and the previous mission's completion is what they require.
    Mission('mission21', 'Canyon City', 'mission_name_16', ('bunker05', 9), ('CVAR_M19_COMPLETE',), True),
    Mission('mission22', 'Buena Vista', 'mission_name_17', ('bunker05', 9), ('CVAR_M19_COMPLETE',), True),
    Mission('mission23', 'Scott City', 'mission_name_18', ('bunker05', 12),
            ('CVAR_M21_COMPLETE', 'CVAR_M22_COMPLETE'), True),
    Mission('mission24', 'Cheyenne Mountain', 'mission_name_19', ('bunker05', 13), ('CVAR_M23_COMPLETE',), True),
    Mission('mission25', 'Vault 0', 'mission_name_20', (), ('CVAR_M24_COMPLETE',), True),
    Mission('mission26', 'Calculator', 'mission_name_21', (), ('CVAR_M25_COMPLETE',), True),
)
BY_STEM = {m.stem: m for m in MISSIONS}
BY_COMPLETION = {m.completion: m for m in MISSIONS}
# Owner decision D1: the markers and their original unlock state stay; entering them is refused with a message.
OUT_OF_SCOPE = ()
# Extra condition of the Springfield opening trigger (a campaign variable the engine itself sets).
SPRINGFIELD_EXISTS = 'SPRINGFIELD_EXISTS'


@dataclass(frozen=True)
class Service:
    controller: int
    slot: int
    generation: int         # generation in the original map (a saved World may hold a later one)
    tag: str
    roles: tuple            # subset of ('barter', 'scrip', 'quartermaster', 'recruiter', 'general')
    template: str

    def __post_init__(self):
        if not self.roles or any(r not in ('barter', 'scrip', 'quartermaster', 'recruiter', 'general') for r in self.roles):
            raise ValueError('Known service roles required')


def _s(controller, slot, generation, tag, template, *roles):
    return Service(controller, slot, generation, tag, roles, template)


@dataclass(frozen=True)
class Bunker:
    stem: str
    name: str
    location: str
    entered: str            # campaign variable written on entry
    services: tuple
    supported: bool
    requires: tuple = ()    # completion variables that precede the first possible entry (the stage-end transition)

    @property
    def cache(self):
        return self.stem + '.sav'

    def with_role(self, role):
        return tuple(s for s in self.services if role in s.roles)


BUNKERS = (
    Bunker('bunker01', 'Alpha', 'mission_name_B01', 'CVAR_B01_ENTERED', (
        _s(3, 96, 20, 'Octavius', 'B01_QMOctavius.ent', 'barter', 'quartermaster'),
        _s(4, 266, 20, 'Barnaky', 'B01_GenBarnaky.ent', 'general'),
        _s(5, 104, 32, 'Celsius', 'B01_MedCelsius.ent', 'barter', 'scrip'),
        _s(6, 81, 10, 'Recruits', 'B01_Recruits.ent', 'recruiter'),
        _s(7, 349, 2, 'Smith', 'B01_MechSmith.ent', 'barter', 'scrip'),
        _s(8, 274, 26, 'Shauri', 'B01_TribalShauri.ent', 'barter'),
        _s(8, 288, 26, 'Tiduk', 'B01_TribalTiduk.ent', 'barter'),
        _s(11, 278, 28, 'Timothy', 'B01_MedTimothy.ent', 'barter', 'scrip'),
    ), True),
    Bunker('bunker02', 'Beta', 'mission_name_B02', 'CVAR_B02_ENTERED', (
        _s(3, 99, 2, 'Caligari', 'B02_QMCaligari.ent', 'quartermaster'),      # no "Can Barter" in the original
        _s(4, 37, 2, 'Barnaky', 'B02_GenBarnaky.ent', 'general'),
        _s(5, 87, 2, 'Celsius', 'B02_MedCelsius.ent', 'barter', 'scrip'),
        _s(6, 105, 2, 'Recruits', 'B02_Recruits.ent', 'recruiter'),
        _s(7, 81, 2, 'MechPeck', 'B02_MechPeck.ent', 'barter', 'scrip'),
        _s(8, 93, 2, 'Jeffrey', 'B02_MedJeffery.ent', 'barter', 'scrip'),
        _s(9, 100, 22, 'Kerr', 'B02_IncMerchant.ent', 'barter'),
        _s(10, 45, 4, 'Bradley', 'B02_IncBradley.ent', 'barter'),
    ), True, ('CVAR_M01_COMPLETE', 'CVAR_M02_COMPLETE', 'CVAR_M03_COMPLETE')),
    Bunker('bunker03', 'Gamma', 'mission_name_B03', 'CVAR_B03_ENTERED', (
        _s(3, 60, 2, 'QMArugula', 'B03_QMArugula.ent', 'barter', 'quartermaster'),
        _s(4, 34, 2, 'GenDekker', 'B03_GenDekker.ent', 'general'),
        _s(5, 55, 2, 'MedCelsius', 'B03_MedCelsius.ent', 'barter', 'scrip'),
        _s(6, 66, 2, 'Recruits', 'B03_Recruits.ent', 'recruiter'),             # no click speech in the original
        _s(7, 50, 2, 'MechMurdock', 'B03_MechMurdock.ent', 'barter', 'scrip'),
        _s(9, 27, 14, 'Kerr', 'B03_IncMerchant.ent', 'barter'),
        _s(10, 63, 4, 'Hazmat', 'B03_IncHazmat.ent', 'barter'),
        _s(11, 97, 22, 'Tiduk', 'B03_TribalTiduk.ent', 'barter'),
        _s(14, 81, 2, 'Mother', 'B03_IncMatriarch.ent', 'barter'),
    # The original opens Gamma at the end of Stage 2: ``bunker02`` trigger 20 fires on ``CVAR_M07_COMPLETE`` (Mardin, which in
    # turn needs Quincy, Macomb and Peoria) and arms the General's stage-end speech that marks Gamma visited.  M4-M7 are
    # admitted co-op content, so a retained Gamma World needs all of them (Neon final review M9).
    ), True, ('CVAR_M01_COMPLETE', 'CVAR_M02_COMPLETE', 'CVAR_M03_COMPLETE',
              'CVAR_M04_COMPLETE', 'CVAR_M05_COMPLETE', 'CVAR_M06_COMPLETE', 'CVAR_M07_COMPLETE')),
    # M10-M15 (Alpha 5 Checkpoint 2).  Percy (13) only talks.
    Bunker('bunker04', 'Delta', 'mission_name_B04', 'CVAR_B04_ENTERED', (
        _s(3, 79, 2, 'QMHassan', 'B04_QMHassan.ent', 'quartermaster'),        # no "Can Barter" in the original
        _s(4, 32, 2, 'GenDekker', 'B04_GenDekker.ent', 'general'),
        _s(5, 27, 6, 'MedHyland', 'B04_MedHyland.ent', 'barter', 'scrip'),
        _s(6, 42, 2, 'Recruits', 'B04_Recruits.ent', 'recruiter'),
        _s(7, 50, 2, 'MechMidas', 'B04_MechMidas.ent', 'barter', 'scrip'),
        _s(10, 73, 8, 'MedBlythe', 'B04_MedBlythe.ent', 'barter', 'scrip'),
        _s(11, 58, 14, 'IncMerchant', 'B04_IncMerchant.ent', 'barter'),
        _s(12, 110, 118, 'IncCasey', 'B04_IncCasey.ent', 'barter'),
        _s(14, 113, 2, 'IncAndrew', 'B04_IncAndrew.ent', 'barter', 'scrip'),
    # Admitted in Alpha 5 Checkpoint 2.  The original opens it at the end of Stage 3 (after Osceola).
    ), True, ('CVAR_M01_COMPLETE', 'CVAR_M02_COMPLETE', 'CVAR_M03_COMPLETE', 'CVAR_M12_COMPLETE')),     # Delta
    # M16-M20 (preparation branch).  Tiduk (11) only talks.  The original opens Epsilon at the end of Stage 4 (Delta's trigger 17,
    # after Newton, Mission 19).
    Bunker('bunker05', 'Epsilon', 'mission_name_B05', 'CVAR_B05_ENTERED', (
        _s(3, 35, 2, 'QMFoletto', 'B05_QMFoletto.ent', 'quartermaster'),     # no "Can Barter" in the original
        _s(4, 44, 2, 'GenDekker', 'B05_GenDekker.ent', 'general'),
        _s(5, 50, 2, 'MedHyland', 'B05_MedHyland.ent', 'barter', 'scrip'),
        _s(6, 55, 2, 'Recruits', 'B05_Recruits.ent', 'recruiter'),
        _s(7, 63, 2, 'MechAllen', 'B05_MechAllen.ent', 'barter', 'scrip'),
        _s(10, 68, 6, 'IncCaldriss', 'B05_IncCaldriss.ent', 'barter', 'scrip'),
    ), True, ('CVAR_M01_COMPLETE', 'CVAR_M02_COMPLETE', 'CVAR_M03_COMPLETE', 'CVAR_M19_COMPLETE')),     # Epsilon
)
BUNKER_BY_STEM = {b.stem: b for b in BUNKERS}
# Admitted as co-op content.  The emitted Bunker identity layer admits exactly the same set (checked by its test).
ADMITTED_BUNKERS = tuple(b.stem for b in BUNKERS if b.supported)
BUNKER_CACHES = tuple(b.cache for b in BUNKERS if b.supported)


def barter_owners(stem):
    """Controllers of the authored barter NPCs of one Bunker (owner decision D2: every one of them trades)."""
    return tuple(sorted({s.controller for s in BUNKER_BY_STEM[stem].with_role('barter')}))


_COMPLETE = re.compile('|'.join(re.escape(m.completion) for m in MISSIONS))      # every admitted completion variable (M01-M12, M15-M17, M19, M21-M26)


# Every original world-map marker: the map it opens and its name record (identical in all native campaigns examined).
MARKERS = {**{f'mission{stem:02d}': f'mission_name_{name:02d}' for stem, name in (
    (1, 1), (2, 2), (3, 3), (4, 4), (5, 5), (6, 6), (7, 7), (8, 0), (9, 8), (10, 9), (11, 10), (12, 11), (15, 12),
    (16, 13), (17, 14), (19, 15), (21, 16), (22, 17), (23, 18), (24, 19), (25, 20), (26, 21))},
    **{f'bunker{n:02d}': f'mission_name_B{n:02d}' for n in range(1, 6)}}


# and its fixed world-map position
MARKER_POSITIONS = {
    **{f'mission{n:02d}': at for n, at in (
        (1, (4326, 868)), (2, (3984, 692)), (3, (3984, 932)), (4, (3802, 1292)), (5, (3978, 1190)), (6, (3672, 1458)),
        (7, (3820, 1678)), (8, (4001, 1421)), (9, (3890, 1756)), (10, (3514, 1803)), (11, (3012, 1684)),
        (12, (3231, 2036)), (15, (2562, 1748)), (16, (2195, 1956)), (17, (2082, 2284)), (19, (1988, 1484)),
        (21, (1623, 2092)), (22, (770, 1684)), (23, (1751, 1901)), (24, (927, 1381)), (25, (797, 1389)),
        (26, (707, 1385)))},
    **{f'bunker{n:02d}': at for n, at in (
        (1, (4210, 774)), (2, (3791, 1109)), (3, (3967, 1645)), (4, (2702, 1995)), (5, (1912, 2084)))}}


SPRINGFIELD_RECORD = 20
# The Calculator's marker (``mission_name_21``, no entry in the shipped locale) is the last record of the core location list, after
# the five Bunkers (indices 21-25); number - 1 would collide with Springfield's record 20 (genuine campaign file ``save.cam``).
LATE_RECORDS = {'mission26': 26}


def location_index(stem):
    """The core location record of a map: its marker name number, from zero (St. Louis, ``mission09``, is record 7:
    file numbers and marker numbers differ from Mission 8 on).  The optional Springfield marker ``mission_name_00`` is
    record 20 (genuine campaign files)."""
    if stem in LATE_RECORDS:
        return LATE_RECORDS[stem]
    number = int(MARKERS[stem].rsplit('_', 1)[1])
    return number - 1 if number else SPRINGFIELD_RECORD


def own_marker(stem, fields):
    """Whether a location record naming map ``stem`` is that map's own original marker (name and position)."""
    name, position = MARKERS.get(stem), MARKER_POSITIONS.get(stem)
    field = fields.get('Name')
    if (name is None or field is None
            or field.raw != len(name).to_bytes(4, 'little') + name.encode('ascii')):
        return False
    return all(held is not None and held.kind == 3 and held.raw == value.to_bytes(4, 'little', signed=True)
               for held, value in ((fields.get('Loc x'), position[0]), (fields.get('Loc y'), position[1])))


def completion(variables):
    """{mission stem: bool} from a native campaign variable table.

    A completion variable, when present, must be ``TRUE`` or ``FALSE``.  Absent means not completed (a campaign that never ran
    the writing trigger).  Other campaign variables are never value-checked here: ``CVAR_M10_MUTANTLAB`` holds
    ``SALVAGED``/``DESTROYED``.
    """
    done = {}
    for mission in MISSIONS:
        value = variables.get(mission.completion)
        if value not in (None, 'TRUE', 'FALSE'):
            raise ValueError('Original mission completion variable required')
        done[mission.stem] = value == 'TRUE'
    return done


def check_progression(variables, members):
    """Validate completion flags against the original prerequisite graph and the retained cached Worlds.

    ``members``: names of the campaign package members.  Returns ``completion(variables)``.  Missions 1 to 3 keep the accepted
    rule: their variables must be present (the original campaign initialises them).
    """
    done = completion(variables)
    for mission in MISSIONS[:3]:
        if mission.completion not in variables:
            raise ValueError('Original mission completion variable required')
    for mission in MISSIONS:
        if not done[mission.stem]:
            continue
        if mission.cache not in members:
            raise ValueError('Completed mission has no native predecessor World')
        if not all(done[BY_COMPLETION[name].stem] for name in mission.requires):
            raise ValueError('Original completed-mission progression differs')
    for bunker in BUNKERS:
        if bunker.cache in members and not all(done[BY_COMPLETION[name].stem] for name in bunker.requires):
            raise ValueError('Retained Bunker World precedes its original stage')
    return done


def prerequisites(number):
    """The mission numbers the original triggers require before Mission ``number``, transitively (Mission 1 for 2-3)."""
    if f'mission{number:02d}' not in BY_STEM:
        raise ValueError('Original campaign mission number required')
    found, open_ = set(), [f'mission{number:02d}']
    while open_:
        for flag in BY_STEM[open_.pop()].requires:
            stem = BY_COMPLETION[flag].stem
            if BY_STEM[stem].number not in found:
                found.add(BY_STEM[stem].number)
                open_.append(stem)
    return frozenset(found)


def closed(numbers):
    """Whether a set of completed mission numbers holds every prerequisite of each of them.  Later missions may be
    completed in either order where the original opens both (Macomb and Peoria)."""
    return all(prerequisites(n) <= set(numbers) for n in numbers)


def available(variables):
    """Mission stems the original Bunker triggers open for these variables (completed ones included).

    The St. Louis trigger runs in Gamma, so it also needs Gamma to have been entered; that is a fact of the visit, which the
    location table records, not a second prerequisite here.
    """
    done = completion(variables)
    stems = []
    for mission in MISSIONS:
        if not all(done[BY_COMPLETION[name].stem] for name in mission.requires):
            continue
        if mission.stem == 'mission08' and variables.get(SPRINGFIELD_EXISTS) != 'TRUE':
            continue
        stems.append(mission.stem)
    return tuple(stems)
