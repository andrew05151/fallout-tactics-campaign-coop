"""MP17: finite NONCOMBAT-ONLY native Change Player diagnostic.

Not a deployable assignment feature: no general active-combat guard is known.
Use only a fresh two-original, zero-purchase session near the safe starting area.
Host moves Stitch into Take then Return zones to transfer existing Farsight.
No native memory writes, actor creation, damage, XP or inventory operations.
"""
import argparse
import json
from pathlib import Path
import struct

from tools import mission_squad_failure as failure

squad, m, c = failure.squad, failure.m, failure.campaign
SOURCE_SHA = '6a831b00f12b0a9f3042e531a5178027d0014a4e2e820868c4913ea4da010f98'
NAME = 'BrahminWood-MP17-TransferProbe.mis'
PHASE = 'COOP_Transfer_Probe'
TAGS = {'Farsight': 'COOP_Farsight', 'Stitch': 'COOP_Stitch'}
ZONES = {'COOP_Take': (64., 31.75, 67., 66., 33.75, 69.),
         'COOP_Return': (60., 31.75, 70., 62., 33.75, 72.)}
ZONE_MARKER = b'<world_zone>\x002\0'


def operation(name, properties):
    return c.spawn._string(name) + c.spawn._serialize(properties + [('esbin', 11, bytes(4))])


def variable(value, condition=False):
    return operation('Variable' if condition else 'Set Variable', [
        ('Variable', 4, c.spawn._string(PHASE)),
        ('is Value' if condition else 'Value', 4, c.spawn._string(str(value)))])


def alive(owner):
    return operation('Quantity - Player', [('Player', 17, bytes((1, owner))),
        ('has', 18, b'\x02'+bytes(4)),
        ('type', 20, c.spawn._string('Alive')+c.spawn._string('awareness'))])


def zones(payload):
    """Read the exact original seven contiguous zone records without modifying them."""
    start = payload.index(ZONE_MARKER)
    if struct.unpack_from('<I', payload, start-4)[0] != 7:
        raise ValueError('Exact original seven zones required')
    reader = m.Reader(payload, start)
    names = []
    for _ in range(7):
        if reader.take(len(ZONE_MARKER)) != ZONE_MARKER:
            raise ValueError('Original zone marker differs')
        reader.take(12)
        names.append(reader.string())
        reader.take(25)
    if names != ['Guard_House', 'Leader_Domain', 'Start Point', 'BOS', 'outdoors', 'b01', 'crumble1']:
        raise ValueError('Original zone names differ')
    return start, reader.offset


def build_bytes(raw):
    if m.sha256(raw) != SOURCE_SHA:
        raise ValueError('Exact accepted default MP16 required')
    before = m.parse(raw)
    triggers = c.audit.triggers(before)
    if len(triggers) != 49:
        raise ValueError('Exact MP16 trigger count required')
    by_name = {t['name']: t for t in triggers}
    edits = []
    for name, path in squad.COMPANIONS.items():
        table = squad.companion(before, path)
        if 'Tag Name' in table.fields or c.spawn._serialize(table.properties()) != before.payload[table.offset:table.end]:
            raise ValueError('Original companion table differs')
        edits.append((table.offset, table.end, c.spawn._serialize(
            table.properties()+[('Tag Name', 4, c.spawn._string(TAGS[name]))])))
    start, end = zones(before.payload)
    edits.append((start-4, start, struct.pack('<I', 9)))
    added_zones = b''.join(ZONE_MARKER+struct.pack('<3f', 1., 0., 0.)
        +c.spawn._string(name)+struct.pack('<6f', *bounds)+b'\0' for name, bounds in ZONES.items())
    edits.append((end, end, added_zones))
    init = by_name['MISSION - Variables']
    actions = [c.operation(before.payload, op, t) for op, t in init['actions']]+[variable(0)]
    conditions = [c.operation(before.payload, op, t) for op, t in init['conditions']]
    edits.append((init['start'], init['end'], c.trigger_bytes(init['name'], init['flags'], actions, conditions)))
    loss = by_name[failure.TRIGGER_NAME]
    actions = [c.operation(before.payload, op, t) for op, t in loss['actions']]
    # Unlike MP16 Deaths>0, empty owners must not cause premature loss after transfer.
    edits.append((loss['start'], loss['end'], c.trigger_bytes(
        loss['name'], loss['flags'], actions, [alive(1), alive(38)])))
    extra = b''
    for phase, (zone, owner) in enumerate(zip(ZONES, (1, 38))):
        change = operation('Change Player', [('Change Unit', 19, c.spawn._string(TAGS['Farsight'])),
                                             ('to Player', 17, bytes((1, owner)))])
        location = operation('Quantity - Unit', [('Unit', 19, c.spawn._string(TAGS['Stitch'])),
            ('has', 18, b'\x01'+bytes(4)),
            ('type', 20, c.spawn._string('Alive')+c.spawn._string('awareness')),
            ('at', 21, c.spawn._string(zone))])
        extra += c.trigger_bytes('COOP - Probe '+zone, init['flags'],
                                 [change, variable(phase+1)], [variable(phase, True), location])
    edits.append((triggers[-1]['end'], triggers[-1]['end'], extra))
    manager = before.payload.index(b'<TriggerManager>\x001\0')+len(b'<TriggerManager>\x001\0')
    if struct.unpack_from('<I', before.payload, manager)[0] != 49:
        raise ValueError('MP16 manager differs')
    edits.append((manager, manager+4, struct.pack('<I', 51)))
    output, cursor, inverse = bytearray(), 0, []
    for start, end, replacement in sorted(edits):
        if start < cursor or end < start:
            raise ValueError('Overlapping probe edits')
        output += before.payload[cursor:start]
        inverse.append((len(output), len(output)+len(replacement), before.payload[start:end]))
        output += replacement
        cursor = end
    output += before.payload[cursor:]
    restored = bytes(output)
    for start, end, old in reversed(inverse):
        restored = restored[:start]+old+restored[end:]
    if restored != before.payload:
        raise ValueError('Unrelated mission bytes changed')
    result = before.header[:-8]+struct.pack('<II', len(output), len(output))+c.team.mode._stored_zlib(output)
    after = m.parse(result)
    if len(c.audit.triggers(after)) != 51 or len(after.tables) != len(before.tables)+9:
        raise ValueError('Probe roundtrip count differs')
    for name, path in squad.COMPANIONS.items():
        a, b = squad.companion(before, path), squad.companion(after, path)
        if b.properties() != a.properties()+[('Tag Name', 4, c.spawn._string(TAGS[name]))]:
            raise ValueError('Companion changed beyond native tag')
    return result, dict(source_sha256=SOURCE_SHA, output_sha256=m.sha256(result),
        added_actors=0, original_zones_unchanged=7, original_triggers_unchanged=47,
        transfers='Stitch enters Take: Farsight38->1; enters Return: Farsight1->38; one cycle',
        limits='NONCOMBAT DIAGNOSTIC ONLY. No active-combat guard. Not a general assignment feature.')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    files = squad.previous.team.delta
    result, report = build_bytes(files.bounded_read(files.no_reparse(args.source), m.LIMIT))
    if args.output.name != NAME:
        raise ValueError('Exact diagnostic filename required')
    m.write_new_output(args.output, result, output_root=m.ROOT/'poc/campaign-coop-20261105/work')
    print(json.dumps(report, indent=2))


if __name__ == '__main__':
    main()
