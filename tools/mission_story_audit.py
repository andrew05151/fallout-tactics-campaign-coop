"""Offline structural audit of the original story mission Worlds (M4-M9 preparation).

Reads the pinned original ``.mis`` files (the loose install copy when present, otherwise the original
archive), parses them with the same readers the Freeport/Rock Falls adapters use and reports the facts a
``SavedMission`` descriptor needs: controllers, MPH team vectors, team names, trigger count.
Read-only; nothing is written to the game directory.
"""
import hashlib
import json
import struct
import sys
import zipfile
from pathlib import Path

from tools import mission_freeport_continuation as f

m, coop, native = f.m, f.coop, f.native
ROOT = Path(m.ROOT)
CORE = ROOT / 'game/app/core'
# Intended story sequence: Macomb, Peoria, Quincy, Mardin, St. Louis, Jefferson (M4-M9). Mission08 is the optional
# Springfield bonus mission and is deliberately NOT part of it.
ARCHIVES = {'mission04': 'B', 'mission05': 'B', 'mission06': 'B', 'mission07': 'B', 'mission08': 'B',
            'mission09': 'C', 'mission10': 'C',
            # next preparation batch (campaign M10-M15: Kansas City, Osceola, Junction City, Great Bend, Coldwater, Newton)
            'mission11': 'C', 'mission12': 'C', 'mission15': 'D', 'mission16': 'D', 'mission17': 'D', 'mission19': 'D',
            # campaign M16-M20 (Canyon City, Buena Vista, Scott City, Cheyenne Mountain, Vault 0 with its Calculator map)
            'mission21': 'E', 'mission22': 'E', 'mission23': 'E', 'mission24': 'E', 'mission25': 'E', 'mission26': 'E'}
STORY = ('mission04', 'mission05', 'mission06', 'mission07', 'mission09', 'mission10')
SEQUENCE = dict(zip(('M4', 'M5', 'M6', 'M7', 'M8', 'M9'), STORY))
# Campaign M10-M15.  The file numbers are not consecutive: the campaign has no mission13/14/18 (core location table of bos.cam).
NEXT = ('mission11', 'mission12', 'mission15', 'mission16', 'mission17', 'mission19')
NEXT_SEQUENCE = dict(zip(('M10', 'M11', 'M12', 'M13', 'M14', 'M15'), NEXT))
# Campaign M16-M20 (Epsilon opens them).  Vault 0 (M20) is two maps: mission25 and, by ``Goto Mission``, mission26.
LAST = ('mission21', 'mission22', 'mission23', 'mission24', 'mission25', 'mission26')


def original_bytes(stem):
    """The bytes the game loads: the loose campaign file when installed, else the original archive member."""
    loose = CORE / 'campaigns/missions/core' / (stem + '.mis')
    if loose.is_file():
        return loose.read_bytes(), 'loose'
    with zipfile.ZipFile(CORE / ('mis-core_%s.bos' % ARCHIVES[stem])) as archive:
        return archive.read('campaigns/missions/core/%s.mis' % stem), 'archive'


def archive_bytes(stem):
    with zipfile.ZipFile(CORE / ('mis-core_%s.bos' % ARCHIVES[stem])) as archive:
        return archive.read('campaigns/missions/core/%s.mis' % stem)


def audit(stem):
    raw, origin = original_bytes(stem)
    parsed = m.parse(raw)
    payload = parsed.payload
    result = dict(mission=stem, origin=origin, sha256=m.sha256(raw), world_version=parsed.header[:20].split(b'\0')[1].decode(),
                  payload_bytes=len(payload))
    vectors, at, mode, maximum = coop.team._mph(payload)
    values = [[v for _, v in row] for row in vectors]
    result['mph'] = dict(names=values[0], teams=values[1], human_names=values[2], human_ids=values[3],
                         human_teams=values[4], human_extra=values[5], offset=at, mode=mode, maximum=maximum)
    starts = coop.team._positions(payload, f.PLAYER)
    rows, end = f.players(payload, starts[0] - 4, len(starts)) if starts else ([], None)
    result['controllers'] = [dict(name=r['name'], kind=r['kind'], claimed=r['claimed']) for r in rows]
    result['controller_count'] = len(rows)
    tstarts = coop.team._positions(payload, f.TEAM)
    teams = []
    for s in tstarts:
        r = m.Reader(payload, s + len(f.TEAM))
        teams.append(f.text(r))
    result['team_records'] = teams
    manager = payload.index(f.MANAGER) + len(f.MANAGER)
    result['trigger_count'] = struct.unpack_from('<I', payload, manager)[0]
    result['trigger_names_head'] = [t['name'] for t in coop.audit.triggers(parsed)[:6]]
    return result


def main(argv):
    names = argv[1:] or STORY
    out = {}
    for stem in names:
        try:
            out[stem] = audit(stem)
        except Exception as error:  # report, never hide
            out[stem] = dict(mission=stem, error='%s: %s' % (type(error).__name__, error))
    print(json.dumps(out, indent=1, default=str))


if __name__ == '__main__':
    main(sys.argv)
