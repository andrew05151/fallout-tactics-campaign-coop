"""MP07: bridge Brahmin Wood's Elder failure to native multiplayer termination.

Retains the original failure condition, text, camera and waits. Replaces only
End Mission(Fail Screen) with MP - Team Victory(Raiders), so neither human team
wins. This is a candidate, not campaign-completion or runtime acceptance.
"""
import argparse
import json
from pathlib import Path
import struct

from tools import mission_campaign_audit as audit
from tools import mission_spawn_probe as spawn

m, team = audit.m, audit.team
NAME = 'BrahminWood-MP07-FailureBridge.mis'
OLD_ACTION_SHA = '127b967a6ade5155abc04b657f54d9c00ed88164eb9b84c2d50c748e7d4903a3'


def probe_bytes(raw):
    if m.sha256(raw) != team.MP05_FILE_SHA256:
        raise ValueError('Pinned MP05 required')
    before = m.parse(raw)
    triggers = audit.triggers(before)
    selected = [t for t in triggers if t['name'] == 'MISSION_FAILED - Elder dead']
    if len(selected) != 1:
        raise ValueError('Expected one original Elder failure trigger')
    target = selected[0]
    name, table = target['actions'][-1]
    if name != 'End Mission' or table.fields['Exit to'].string() != 'Fail Screen':
        raise ValueError('Expected original terminal failure action')
    start, end = table.offset - len(name) - 4, table.end
    if m.sha256(before.payload[start:end]) != OLD_ACTION_SHA:
        raise ValueError('Original failure action differs')
    # Native MP - Team Victory property registration at 0x68c7e6 -> 0x5f04f0
    # uses property kind9. Team name matching/scheduling is 0x68c610 -> 0x4fcff0.
    replacement = (spawn._string('MP - Team Victory') + spawn._serialize([
        ('Winning Team', 9, spawn._string('Raiders (R)')),
        ('esbin', 11, struct.pack('<I', 0))]))
    payload = before.payload[:start] + replacement + before.payload[end:]
    header = before.header[:-8] + struct.pack('<II', len(payload), len(payload))
    result = header + team.mode._stored_zlib(payload)
    after = m.parse(result)
    current = audit.triggers(after)
    if len(current) != len(triggers):
        raise ValueError('Trigger count changed')
    for old, new in zip(triggers, current):
        if old['name'] != new['name']:
            raise ValueError('Trigger ordering changed')
        if old['name'] != target['name']:
            if before.payload[old['start']:old['end']] != after.payload[new['start']:new['end']]:
                raise ValueError('Unrelated trigger changed')
        else:
            if ([x[0] for x in new['actions']] != [x[0] for x in old['actions'][:-1]] + ['MP - Team Victory']
                    or new['actions'][-1][1].fields['Winning Team'].string() != 'Raiders (R)'):
                raise ValueError('Replacement action failed reparse')
    if after.payload[:start] != before.payload[:start] or after.payload[start + len(replacement):] != before.payload[end:]:
        raise ValueError('Non-action payload bytes changed')
    return result, dict(source_sha256=team.MP05_FILE_SHA256, output_sha256=m.sha256(result),
                        payload_sha256=m.sha256(payload), action_start=start, old_end=end,
                        replacement_bytes=len(replacement), unchanged_other_triggers=46,
                        all_non_action_payload_bytes_identical=True,
                        failure_condition_text_camera_waits_preserved=True,
                        limits='Candidate failure transition only; no success, ownership, progression, '
                               'campaign preservation or runtime acceptance.')


def reconstruct(original, recipe):
    if m.sha256(recipe) != team.mode.DELTA_SHA256:
        raise ValueError('Pinned MP02 recipe required')
    raw, _ = team.probe_bytes(team.delta.reconstruct(original, recipe))
    return probe_bytes(raw)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    source = team.delta.no_reparse(args.source)
    raw, report = reconstruct(team.delta.bounded_read(source, m.LIMIT),
                              (m.ROOT / 'packaging/mission.delta.json').read_bytes())
    if args.output.name != NAME:
        raise ValueError('Expected MP07 output filename')
    out = m.write_new_output(args.output, raw, output_root=m.ROOT / 'poc/campaign-coop-20261105/work')
    if out.read_bytes() != raw:
        raise ValueError('Output read-back differs')
    print(json.dumps(report, indent=2))


if __name__ == '__main__':
    main()
