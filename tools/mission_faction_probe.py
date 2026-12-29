"""MP09: restore original enabled-team reactions in runtime variable startup.

Adds existing native alignment actions before the original variable initialization.
The finite preload variant reproduces failed MP08 for historical comparison.
Preserves the MP07 failure bridge and every other payload span. Guest38 remains
on Hostages6, including its original neutral Raider relationship: squad/faction
fidelity beyond this restoration is a separate milestone.
"""
import argparse
import json
from pathlib import Path
import re
import struct

from tools import mission_failure_probe as failure

m, team, audit, spawn = failure.m, failure.team, failure.audit, failure.spawn
NAME = 'BrahminWood-MP09-CampaignReactions.mis'
MP07_SHA = '773a4bdf1d88f78b101f3126fc1c698044f777c20adeb546b090920dfbc9a9a3'
ACTION = 'Set Team Alignment Matrix'
SCORE = 'to (-10enemy..0neutral..10friend)'


def source_factions(parsed):
    starts = [v.start() for v in re.finditer(re.escape(team.TEAM), parsed.payload)]
    if len(starts) != 9:
        raise ValueError('Expected nine original teams')
    teams = []
    for index, start in enumerate(starts):
        reader = m.Reader(parsed.payload, start + len(team.TEAM))
        name = reader.string()
        enabled = reader.take(5)
        if enabled not in (b'\0'*5, b'\x01'+b'\0'*4):
            raise ValueError('Unexpected original team flags')
        if enabled[0]:
            teams.append((index, name))
    if teams != [(1, 'BOS'), (2, 'Tribals (T)'), (3, 'Raiders (R)'),
                 (5, 'Sentries (B)'), (6, 'Hostages'), (7, 'Brahmin')]:
        raise ValueError('Original enabled teams differ')
    end = parsed.payload.index(b'<speechList>\x001\0')
    matrix = parsed.payload[end-81:end]
    # Exact source rows, retained in both original and pinned MP05/MP07.
    expected = ((0, 0, 0, 0, 0, 0, 0, 0, 0),
                (0, 10, 3, -10, 0, 0, 2, 0, 0),
                (0, 0, 10, -5, 10, 0, 10, 0, 0),
                (0, -10, -5, 10, 0, 0, 0, 0, 0),
                (0, 0, 10, 0, 10, 0, 10, 0, 0),
                (0, 0, 0, 0, 0, 10, 0, 0, 0),
                (0, 2, 10, 0, 10, 0, 10, 0, 0),
                (0, 0, 0, 0, 0, 0, 0, 10, 0),
                (0, 0, 0, 0, 0, 0, 0, 0, 10))
    if matrix != b''.join(struct.pack('<9b', *row) for row in expected):
        raise ValueError('Original serialized reaction matrix differs')
    return teams, expected


def probe_bytes(raw, phase='runtime'):
    if phase not in ('preload', 'runtime'):
        raise ValueError('Expected finite preload/runtime phase')
    if m.sha256(raw) != MP07_SHA:
        raise ValueError('Pinned MP07 required')
    before = m.parse(raw)
    teams, matrix = source_factions(before)
    triggers = audit.triggers(before)
    if len(triggers) != 47 or triggers[0]['name'] != 'before_first_tick':
        raise ValueError('Original startup trigger differs')
    target_name = 'before_first_tick' if phase == 'preload' else 'MISSION - Variables'
    selected = [t for t in triggers if t['name'] == target_name]
    if len(selected) != 1:
        raise ValueError('Expected one selected startup trigger')
    first = selected[0]
    expected_actions = (['Set Death Text', 'Add Objective', 'Play Bink Movie'] if phase == 'preload'
                        else ['Set Variable']*8)
    if [name for name, _ in first['actions']] != expected_actions:
        raise ValueError('Original startup actions differ')
    additions, relations = [], []
    for source, source_name in teams:
        for target, target_team_name in teams:
            if source == target:
                continue  # Native action deliberately ignores diagonal changes.
            score = matrix[source][target]
            properties = [('Change', 9, spawn._string(source_name)),
                          ('Alignment towards', 9, spawn._string(target_team_name)),
                          (SCORE, 3, struct.pack('<i', score)),
                          ('esbin', 11, struct.pack('<I', 0))]
            additions.append(spawn._string(ACTION) + spawn._serialize(properties))
            relations.append(dict(source=source, target=target, score=score))
    count_offset = first['start'] + len(audit.TRIGGER) + 4 + len(first['name']) + len(first['flags'])
    count = len(expected_actions)
    if struct.unpack_from('<I', before.payload, count_offset)[0] != count:
        raise ValueError('Startup action count differs')
    added = b''.join(additions)
    payload = (before.payload[:count_offset] + struct.pack('<I', count+len(additions))
               + added + before.payload[count_offset+4:])
    header = before.header[:-8] + struct.pack('<II', len(payload), len(payload))
    raw = header + team.mode._stored_zlib(payload)
    after = m.parse(raw)
    current = audit.triggers(after)
    if len(current) != len(triggers):
        raise ValueError('Trigger count changed')
    for old, new in zip(triggers, current):
        if old['name'] == target_name:
            continue
        if before.payload[old['start']:old['end']] != after.payload[new['start']:new['end']]:
            raise ValueError('Non-startup trigger changed')
    revised = next(t for t in current if t['name'] == target_name)
    if ([name for name, _ in revised['actions']] != [ACTION]*30 + [name for name, _ in first['actions']]
            or after.payload[:count_offset] != before.payload[:count_offset]
            or after.payload[count_offset+4+len(added):] != before.payload[count_offset+4:]):
        raise ValueError('Payload preservation check failed')
    return raw, dict(source_sha256=MP07_SHA, output_sha256=m.sha256(raw),
                     payload_sha256=m.sha256(payload), added_startup_actions=len(additions),
                     action_count_offset=count_offset, added_bytes=len(added), relations=relations,
                     phase=phase, target_trigger=target_name,
                     every_other_payload_span_identical=True, unchanged_other_triggers=46,
                     limits='Candidate original enabled-team reaction restoration only. Disabled teams '
                     'and NoTeam retain MP defaults. Guest38 remains Hostages6. No dialogue, mission '
                     'completion or runtime acceptance until separately demonstrated.')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    source = team.delta.no_reparse(args.source)
    mp07, _ = failure.reconstruct(team.delta.bounded_read(source, m.LIMIT),
                                  (m.ROOT/'packaging/mission.delta.json').read_bytes())
    raw, report = probe_bytes(mp07)
    if args.output.name != NAME:
        raise ValueError('Expected MP08 output filename')
    out = m.write_new_output(args.output, raw, output_root=m.ROOT/'poc/campaign-coop-20261105/work')
    if out.read_bytes() != raw:
        raise ValueError('Output read-back differs')
    print(json.dumps(report, indent=2))


if __name__ == '__main__':
    main()
