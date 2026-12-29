"""MP11 endpoint diagnostic: original Horus near the first bridge.

Retains MP09 human starts and all scripts. Shortens only the leader approach so
the original physical exit/debrief conditions can be tested. Not a full mission.
"""
import argparse
import json
from pathlib import Path
import struct

from tools import mission_objective_probe as objective

m, team, audit, factions = objective.m, objective.team, objective.audit, objective.factions
SOURCE_SHA = objective.SOURCE_SHA
NAME = 'BrahminWood-MP11-HorusExitProbe.mis'
OLD_POSITION = (141.75, 32.0, 132.25)
NEW_POSITION = (100.625, 32.0, 86.875)
LEADER_PATH = 'entities/Special/Mission01/Mis01_Raider_Leader.ent'


def probe_bytes(raw):
    if m.sha256(raw) != SOURCE_SHA:
        raise ValueError('Pinned MP09 required')
    before = m.parse(raw)
    leaders = [t for t in before.tables if 'EntPath' in t.fields
               and t.fields['EntPath'].string() == LEADER_PATH]
    if len(leaders) != 1:
        raise ValueError('Expected one original Horus')
    leader = leaders[0]
    frame = leader.fields['frame']
    if (leader.fields['Player Index'].integer() != 36
            or leader.fields['Display Name'].string() != 'CORE_Mis01_RaiderLeader'
            or leader.fields['Tag Name'].string() != 'Leader'
            or frame.kind != 13 or len(frame.raw) != 48
            or struct.unpack('<fff', frame.raw[-12:]) != OLD_POSITION):
        raise ValueError('Original leader identity/translation differs')
    offset = frame.offset + 36
    payload = before.payload[:offset] + struct.pack('<fff', *NEW_POSITION) + before.payload[offset+12:]
    result = before.header + team.mode._stored_zlib(payload)
    after = m.parse(result)
    old_triggers, new_triggers = audit.triggers(before), audit.triggers(after)
    if len(old_triggers) != 47 or len(new_triggers) != 47:
        raise ValueError('Trigger count differs')
    for old, new in zip(old_triggers, new_triggers):
        if before.payload[old['start']:old['end']] != after.payload[new['start']:new['end']]:
            raise ValueError('MP09 trigger content changed')
    if after.payload[:offset] != before.payload[:offset] or after.payload[offset+12:] != before.payload[offset+12:]:
        raise ValueError('Non-translation payload changed')
    return result, dict(source_sha256=SOURCE_SHA, output_sha256=m.sha256(result),
                        payload_sha256=m.sha256(payload), offset=offset,
                        before=OLD_POSITION, after=NEW_POSITION,
                        all_non_leader_translation_payload_bytes_identical=True,
                        all_47_MP09_triggers_identical=True,
                        limits='DIAGNOSTIC ONLY: original leader approach shortened. '
                        'No faithful full-route completion or progression acceptance.')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    source = team.delta.no_reparse(args.source)
    original = team.delta.bounded_read(source, m.LIMIT)
    mp07, _ = factions.failure.reconstruct(original, (m.ROOT/'packaging/mission.delta.json').read_bytes())
    mp09, _ = factions.probe_bytes(mp07)
    result, report = probe_bytes(mp09)
    if args.output.name != NAME:
        raise ValueError('Expected MP11 diagnostic filename')
    out = m.write_new_output(args.output, result, output_root=m.ROOT/'poc/campaign-coop-20261105/work')
    if out.read_bytes() != result:
        raise ValueError('MP11 output read-back differs')
    print(json.dumps(report, indent=2))


if __name__ == '__main__':
    main()
