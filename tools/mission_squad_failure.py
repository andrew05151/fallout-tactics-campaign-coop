"""MP16: explicit native failure after both MP15 original soldiers die.

Finite one-original-per-human, no-purchase/no-respawn experiment only. Reuses the
existing native player casualty conditions and original failure terminal action.
This is not a general six-soldier, reassignment, resurrection or respawn policy.
"""
import argparse
import json
from pathlib import Path
import struct

from tools import mission_squad_assignment as squad

m, campaign = squad.m, squad.campaign
SOURCE_SHA = 'c06bc8434e420f8734bdcaddf444185c7d9771d41f403c33345302f75b2efb81'
NAME = 'BrahminWood-MP16-OriginalSquadFailure.mis'
TRIGGER_NAME = 'COOP - Both original soldiers dead'


def build_bytes(raw):
    if m.sha256(raw) != SOURCE_SHA:
        raise ValueError('Exact default MP15 original-only assignment required')
    before = m.parse(raw)
    triggers = campaign.audit.triggers(before)
    by_name = {t['name']: t for t in triggers}
    if len(triggers) != 48 or len(by_name) != 48:
        raise ValueError('Exact original MP15 trigger set required')
    conditions = []
    for name, owner in (('EVENT - Player takes Casualties', 1),
                        (campaign.GUEST_CASUALTIES, 38)):
        trigger = by_name[name]
        if len(trigger['conditions']) != 1:
            raise ValueError('Original casualty condition count differs')
        operation, table = trigger['conditions'][0]
        if (operation != 'Quantity - Player' or table.fields['Player'].kind != 17
                or table.fields['Player'].raw != bytes((1, owner))
                or table.fields['has'].kind != 18 or table.fields['has'].raw != b'\x01'+bytes(4)
                or table.fields['type'].kind != 20
                or table.fields['type'].raw != campaign.spawn._string('Deaths')+campaign.spawn._string('awareness')):
            raise ValueError('Exact native player death-count predicate required')
        conditions.append(campaign.operation(before.payload, operation, table))
    failure = by_name['MISSION_FAILED - Elder dead']
    operation, table = failure['actions'][-1]
    if (operation != 'MP - Team Victory' or table.fields['Winning Team'].kind != 9
            or table.fields['Winning Team'].string() != 'Raiders (R)'):
        raise ValueError('Accepted original MP failure terminal differs')
    action = campaign.operation(before.payload, operation, table)
    extra = campaign.trigger_bytes(TRIGGER_NAME, by_name['EVENT - Player takes Casualties']['flags'],
                                   [action], conditions)
    manager = before.payload.index(b'<TriggerManager>\x001\0')+len(b'<TriggerManager>\x001\0')
    end = triggers[-1]['end']
    if struct.unpack_from('<I', before.payload, manager)[0] != 48 or manager+4 > triggers[0]['start']:
        raise ValueError('Original trigger manager count differs')
    payload = bytearray(before.payload[:end]+extra+before.payload[end:])
    struct.pack_into('<I', payload, manager, 49)
    header = before.header[:-8]+struct.pack('<II', len(payload), len(payload))
    result = header+campaign.team.mode._stored_zlib(payload)
    after = m.parse(result)
    revised = campaign.audit.triggers(after)
    if len(revised) != 49 or revised[-1]['name'] != TRIGGER_NAME:
        raise ValueError('All-originals-dead trigger roundtrip differs')
    for old, new in zip(triggers, revised):
        if before.payload[old['start']:old['end']] != after.payload[new['start']:new['end']]:
            raise ValueError('Existing original trigger changed')
    restored = bytearray(after.payload[:end]+after.payload[end+len(extra):])
    struct.pack_into('<I', restored, manager, 48)
    if restored != before.payload:
        raise ValueError('Non-failure mission payload changed')
    return result, dict(source_sha256=SOURCE_SHA, output_sha256=m.sha256(result),
                        original_triggers_unchanged=48, added_triggers=1, added_actors=0,
                        conditions='Native player1 Deaths>0 AND guest38 Deaths>0; one original each',
                        action='Existing MP - Team Victory Raiders (R), failing both humans',
                        limits='Exact two-original, fixed one-each, no-purchase/no-respawn prototype. '
                               'Not a six-soldier or runtime reassignment failure policy.')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    files = squad.previous.team.delta
    raw = files.bounded_read(files.no_reparse(args.source), m.LIMIT)
    result, report = build_bytes(raw)
    if args.output.name != NAME:
        raise ValueError('Exact MP16 output filename required')
    target = m.write_new_output(args.output, result,
                               output_root=m.ROOT/'poc/campaign-coop-20261105/work')
    if target.read_bytes() != result:
        raise ValueError('MP16 output readback differs')
    print(json.dumps(report, indent=2))


if __name__ == '__main__':
    main()
