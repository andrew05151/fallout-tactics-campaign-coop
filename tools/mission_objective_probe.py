"""MP10 diagnostic: place the two added human spawns near original Horus.

Preserves all MP09 original entities, encounters, objectives and triggers. This
shortens an objective-execution test; it cannot certify a full original route.
"""
import argparse
import json
from pathlib import Path
import struct

from tools import mission_faction_probe as factions

m, team, audit = factions.m, factions.team, factions.audit
SOURCE_SHA = '029e5144b244404a0f697c18a5e95d7c8bc080816ccba7ba97b1a109e590fb27'
NAME = 'BrahminWood-MP10-HorusObjectiveProbe.mis'
SPAWNS = ((1, (59.75, 32.0, 63.0), (137.5, 32.0, 129.0)),
          (6, (58.75, 32.0, 64.75), (138.5, 32.0, 129.0)))


def probe_bytes(raw):
    if m.sha256(raw) != SOURCE_SHA:
        raise ValueError('Pinned MP09 required')
    before = m.parse(raw)
    spawns = [t for t in before.tables if 'EntPath' in t.fields
              and t.fields['EntPath'].string() == 'entities/misc/SpawnTeam.ent']
    if len(spawns) != 2:
        raise ValueError('Expected exactly two added MP09 team spawns')
    payload, writes = bytearray(before.payload), []
    for table, (index, old, new) in zip(spawns, SPAWNS):
        frame = table.fields['frame']
        if (table.fields['Type'].string() != 'Specific Team'
                or table.fields['desiredTeam'].integer() != index
                or frame.kind != 13 or len(frame.raw) != 48
                or struct.unpack('<fff', frame.raw[-12:]) != old):
            raise ValueError('Original added spawn identity/translation differs')
        offset = frame.offset + 36
        payload[offset:offset+12] = struct.pack('<fff', *new)
        writes.append(dict(team=index, offset=offset, before=old, after=new))
    cursor = 0
    for w in writes:
        offset = w['offset']
        if payload[cursor:offset] != before.payload[cursor:offset]:
            raise ValueError('Non-translation payload changed')
        cursor = offset+12
    if payload[cursor:] != before.payload[cursor:]:
        raise ValueError('Non-translation suffix changed')
    result = before.header + team.mode._stored_zlib(payload)
    after = m.parse(result)
    old_triggers, new_triggers = audit.triggers(before), audit.triggers(after)
    if len(old_triggers) != 47 or len(new_triggers) != 47:
        raise ValueError('Trigger count differs')
    for old, new in zip(old_triggers, new_triggers):
        if before.payload[old['start']:old['end']] != after.payload[new['start']:new['end']]:
            raise ValueError('MP09 trigger content changed')
    return result, dict(source_sha256=SOURCE_SHA, output_sha256=m.sha256(result),
                        payload_sha256=m.sha256(payload), writes=writes,
                        all_non_spawn_translation_payload_bytes_identical=True,
                        all_47_MP09_triggers_identical=True,
                        limits='DIAGNOSTIC ONLY: changed human starting positions. No faithful '
                        'full-route, dialogue, completion, reward sharing or progression acceptance.')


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
        raise ValueError('Expected MP10 diagnostic filename')
    out = m.write_new_output(args.output, result, output_root=m.ROOT/'poc/campaign-coop-20261105/work')
    if out.read_bytes() != result:
        raise ValueError('MP10 output read-back differs')
    print(json.dumps(report, indent=2))


if __name__ == '__main__':
    main()
