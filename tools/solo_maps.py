"""Solo Play: the release's corrected campaign and special encounter maps as loose files for a single-player game folder.

The co-op build corrects the original maps with the row tables of ``mission_authoring_fixes``, ``mission_m1015_fixes`` and
``mission_m1_fixes``.  Solo Play applies the same tables to the player's own original maps, minus the groups in ``SOLO_EXCLUDED``: those
rows rely on the co-op-only direct departure (``campaign_direct_departure``) or on the co-op party, and in single player they would leave
the player on the World Map or with a condition that can never be true.  Party adapters are not used.  Nothing here writes a file.
"""
import contextlib
from hashlib import sha256
import io
import struct
import zipfile
import zlib

from tools import mission_authoring_fixes as authoring
from tools import mission_chain_rows as chain
from tools import mission_m1_fixes as m1
from tools import mission_m1015_fixes as m1015
from tools import mission_m19_cheyenne_mountain as cheyenne
from tools import mission_m20_locale as vault0_locale
from tools import mission_m20_vault0 as vault0
from tools import mission_preservation as mm

ENGINES = dict(authoring=authoring, m1015=m1015)
CAMPAIGN = 'campaigns/missions/core/%s.mis'
SPECIAL = 'campaigns/missions/special/M%s.mis'      # the special encounters are spelled MissionZ06.mis there
ARCHIVES = tuple('core/mis-core_%s.bos' % part for part in 'ABCDE') + ('core/Mis-Main_0.bos',)
LIMIT = 64 * 1024 * 1024

# (engine, table, stem, the exact rows left out)
SOLO_EXCLUDED = (
    # Missions 24 and 25 end with the original Goto Mission; the co-op rows replace it by a visit and an ordinary mission ending.
    ('m1015', 'REPLACED_ACTIONS', 'mission24', chain.REPLACED_ACTIONS['mission24']),
    ('m1015', 'APPENDED', 'mission24', chain.APPENDED['mission24']),
    ('m1015', 'REPLACED_ACTIONS', 'mission25', chain.REPLACED_ACTIONS['mission25']),
    ('m1015', 'APPENDED', 'mission25', chain.APPENDED['mission25']),
    # Their rewritten conditions ask the co-op party where single player asks the main character.
    ('authoring', 'REPLACED_CONDITIONS', 'mission24', cheyenne.FIXES['mission24']['authoring']['REPLACED_CONDITIONS']),
    ('authoring', 'REPLACED_CONDITIONS', 'mission26', vault0.FIXES['mission26']['authoring']['REPLACED_CONDITIONS']),
    # A co-op insurance (V1.2): single player keeps the original completion condition of Mission 2.
    ('authoring', 'REPLACED_ON_IMPORT', 'mission02', authoring.REPLACED_ON_IMPORT['mission02']),
)


@contextlib.contextmanager
def solo_tables():
    """The engines' row tables without the excluded rows, restored on exit.  A row that is no longer in its table is an error: the
    list must be looked at again when the tables change."""
    saved = []
    try:
        for engine, name, stem, rows in SOLO_EXCLUDED:
            table = getattr(ENGINES[engine], name)
            present = table.get(stem, ())
            if not all(row in present for row in rows):
                raise ValueError('Excluded Solo row is not in its table: %s %s %s' % (engine, name, stem))
            saved.append((table, stem, present))
            table[stem] = tuple(row for row in present if row not in rows)
        yield
    finally:
        for table, stem, present in reversed(saved):
            table[stem] = present


def stems():
    return tuple(sorted({'mission01'} | authoring.STEMS | m1015.STEMS))


def member(stem):
    """Archive member name of a map; the loose file the game prefers is the same name under ``core/``."""
    return SPECIAL % stem[1:] if stem.startswith('missionZ') else CAMPAIGN % stem


def path(stem):
    return 'core/' + member(stem)


def _packed(world, payload):
    return world.header[:-8] + struct.pack('<II', len(payload), len(payload)) + zlib.compress(payload, 6)


def corrected(stem, raw):
    """One original map with the single-player corrections."""
    if stem == 'mission01':
        world = mm.parse(m1.apply(raw))
        return _packed(world, world.payload)
    world = mm.parse(raw)
    with solo_tables():
        payload = world.payload
        for engine in (authoring, m1015):
            if stem in engine.STEMS:
                payload, _ = engine.apply_payload(mm.parse(_packed(world, payload)), stem, fresh=True)
    return _packed(world, payload)


def originals(source, read):
    """{stem: the map the game would open}: a loose campaign copy wins over the mission archive.  ``read(path, limit)`` reads a file."""
    folders = {}
    result, wanted = {}, []
    for stem in stems():
        place = source / path(stem)
        if place.parent not in folders:
            folders[place.parent] = {entry.name.casefold(): entry for entry in place.parent.iterdir()} if place.parent.is_dir() else {}
        loose = folders[place.parent].get(place.name.casefold())
        if loose is None:
            wanted.append(stem)
        else:
            result[stem] = read(loose, LIMIT)
    for name in ARCHIVES:
        if not wanted:
            break
        with zipfile.ZipFile(io.BytesIO(read(source / name, LIMIT))) as archive:
            members = set(archive.namelist())
            for stem in [s for s in wanted if member(s) in members]:
                result[stem] = archive.read(member(stem))
                wanted.remove(stem)
    if wanted:
        raise ValueError('Original campaign maps missing: ' + ', '.join(wanted))
    return result


def build(source, read):
    """{game path: bytes} of every Solo file, from the original game folder ``source``: the corrected maps and Vault 0's speech file."""
    files = {path(stem): corrected(stem, raw) for stem, raw in originals(source, read).items()}
    files[vault0_locale.PATH] = vault0_locale.from_archive(read(source / vault0_locale.ARCHIVE, LIMIT))
    return files


def pins(files):
    """What the package records about them.  A map is pinned by its unpacked payload, because deflate output depends on the zlib version."""
    return {name: sha256(mm.parse(raw).payload if name.endswith('.mis') else raw).hexdigest() for name, raw in sorted(files.items())}
