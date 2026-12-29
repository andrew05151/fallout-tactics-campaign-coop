"""MP18: MP17 runtime transfer plus a conservative region guard.

Builds from the exact accepted MP17 transfer diagnostic. It adds NO actors and no
triggers. It adds two start-area zones and two extra conditions to each of the two
existing one-shot Change Player triggers:

* the transferred original (tag COOP_Farsight) must be alive inside COOP_Safe, and
* no living hostile ``Raiders (R)`` unit may be inside the larger COOP_Threat region.

The host's request (Stitch inside the Take/Return zone) is unchanged. A refused
request stays pending while the host remains in the request zone and fires on the
first tick on which every condition holds.

THIS IS A REGION PROXY, NOT A COMBAT-STATE PREDICATE. The native trigger language
has no verified "squad is in combat" condition. The guard only encodes: both
soldiers are confined to a start region and no Raider is alive within a margin
around it. It does not model Raider weapon range, Tribals/other teams that turn
hostile, or enemies that enter the region after the transfer tick. The loss rule
(player1 Alive==0 AND guest38 Alive==0) is inherited unchanged from MP17.
"""
import argparse
import json
import math
from pathlib import Path
import struct

from tools import mission_squad_transfer_probe as probe

squad, m, c = probe.squad, probe.m, probe.c
SOURCE_SHA = '45fe11578a590336395a1c7a86287d0e8f9a44da464b878c926e521cad68b47c'  # accepted MP17
NAME = 'BrahminWood-MP18-GuardedTransfer.mis'
SAFE, THREAT = 'COOP_Safe', 'COOP_Threat'
# (x1, y1, z1, x2, y2, z2). Safe contains both request zones and both originals'
# starting positions; Threat is Safe widened by a 15 tile margin on each side.
BOUNDS = {SAFE: (50., 31.75, 55., 80., 33.75, 80.),
          THREAT: (35., 30.25, 40., 95., 40.25, 95.)}
HOSTILE_TEAM = 'Raiders (R)'
ORIGINAL_HOSTILE_TRIGGER = 'EVENT - All Raiders dead'
MP17_ZONES = ['Guard_House', 'Leader_Domain', 'Start Point', 'BOS', 'outdoors', 'b01',
              'crumble1', 'COOP_Take', 'COOP_Return']
GUARDED = ('COOP - Probe COOP_Take', 'COOP - Probe COOP_Return')


def zone_block(payload):
    """Return (count_offset, first_zone_offset, end_offset) of the nine MP17 zones."""
    start = payload.index(probe.ZONE_MARKER)
    if struct.unpack_from('<I', payload, start-4)[0] != len(MP17_ZONES):
        raise ValueError('Exact nine MP17 zones required')
    reader = m.Reader(payload, start)
    names = []
    for _ in MP17_ZONES:
        if reader.take(len(probe.ZONE_MARKER)) != probe.ZONE_MARKER:
            raise ValueError('MP17 zone marker differs')
        reader.take(12)
        names.append(reader.string())
        reader.take(25)
    if names != MP17_ZONES:
        raise ValueError('MP17 zone names differ')
    return start-4, start, reader.offset


def unit_in_zone(tag, zone):
    return probe.operation('Quantity - Unit', [
        ('Unit', 19, c.spawn._string(tag)),
        ('has', 18, b'\x01'+bytes(4)),
        ('type', 20, c.spawn._string('Alive')+c.spawn._string('awareness')),
        ('at', 21, c.spawn._string(zone))])


def hostile_free(template, zone):
    """Original 'All Raiders dead' Team condition, restricted to a zone."""
    operation, table = template
    props = table.properties()
    if (operation != 'Quantity - Team' or [p[0] for p in props] != ['Team', 'has', 'type', 'esbin']
            or table.fields['Team'].kind != 9 or table.fields['Team'].string() != HOSTILE_TEAM
            or table.fields['has'].raw != b'\x02'+bytes(4)
            or table.fields['type'].raw != c.spawn._string('Alive')+c.spawn._string('awareness')):
        raise ValueError('Exact original Raiders-alive-equals-zero condition required')
    props = props[:3]+[('at', 21, c.spawn._string(zone))]  # probe.operation appends esbin
    return probe.operation(operation, props)


def build_bytes(raw, bounds=None):
    zones = dict(BOUNDS if bounds is None else bounds)
    if (set(zones) != {SAFE, THREAT} or any(len(v) != 6 for v in zones.values())
            or any(not math.isfinite(n) for v in zones.values() for n in v)
            or any(v[0] >= v[3] or v[1] >= v[4] or v[2] >= v[5] for v in zones.values())):
        raise ValueError('Exactly two valid COOP_Safe/COOP_Threat boxes required')
    if m.sha256(raw) != SOURCE_SHA:
        raise ValueError('Exact accepted MP17 transfer diagnostic required')
    before = m.parse(raw)
    triggers = c.audit.triggers(before)
    by_name = {t['name']: t for t in triggers}
    if len(triggers) != 51 or len(by_name) != 51 or [t['name'] for t in triggers[-2:]] != list(GUARDED):
        raise ValueError('Exact MP17 trigger set required')
    count_at, first, end = zone_block(before.payload)
    template = by_name[ORIGINAL_HOSTILE_TRIGGER]['conditions']
    if len(template) != 1:
        raise ValueError('Original Raiders-dead condition count differs')
    loss = by_name[probe.failure.TRIGGER_NAME]
    if [(op, t.fields['Player'].raw, t.fields['has'].raw) for op, t in loss['conditions']] != [
            ('Quantity - Player', b'\x01\x01', b'\x02'+bytes(4)),
            ('Quantity - Player', b'\x01\x26', b'\x02'+bytes(4))]:
        raise ValueError('MP17 all-soldiers-lost Alive==0 rule required')
    edits = [(count_at, count_at+4, struct.pack('<I', len(MP17_ZONES)+2)),
             (end, end, b''.join(probe.ZONE_MARKER+struct.pack('<3f', 1., 0., 0.)
                                 +c.spawn._string(name)+struct.pack('<6f', *zones[name])+b'\0'
                                 for name in (SAFE, THREAT)))]
    for trigger in triggers[-2:]:
        actions = [c.operation(before.payload, op, t) for op, t in trigger['actions']]
        conditions = [c.operation(before.payload, op, t) for op, t in trigger['conditions']]
        conditions += [unit_in_zone(probe.TAGS['Farsight'], SAFE), hostile_free(template[0], THREAT)]
        edits.append((trigger['start'], trigger['end'],
                      c.trigger_bytes(trigger['name'], trigger['flags'], actions, conditions)))
    output, cursor, inverse = bytearray(), 0, []
    for start, stop, replacement in sorted(edits):
        if start < cursor or stop < start:
            raise ValueError('Overlapping guard edits')
        output += before.payload[cursor:start]
        inverse.append((len(output), len(output)+len(replacement), before.payload[start:stop]))
        output += replacement
        cursor = stop
    output += before.payload[cursor:]
    restored = bytes(output)
    for start, stop, old in reversed(inverse):
        restored = restored[:start]+old+restored[stop:]
    if restored != before.payload:
        raise ValueError('Unrelated mission bytes changed')
    result = before.header[:-8]+struct.pack('<II', len(output), len(output))+c.team.mode._stored_zlib(output)
    after = m.parse(result)
    revised = c.audit.triggers(after)
    if len(revised) != 51 or len(after.tables) != len(before.tables)+2*2:
        raise ValueError('Guard roundtrip count differs')
    for old, new in zip(triggers[:-2], revised[:-2]):
        if before.payload[old['start']:old['end']] != after.payload[new['start']:new['end']]:
            raise ValueError('Existing trigger changed')
    return result, dict(source_sha256=SOURCE_SHA, output_sha256=m.sha256(result), added_actors=0,
                        added_triggers=0, added_zones=2, zone_bounds=zones,
                        original_triggers_unchanged=49, hostile_team=HOSTILE_TEAM,
                        loss_rule='player1 Alive==0 AND guest38 Alive==0 (inherited from MP17)',
                        guard='Farsight alive in COOP_Safe AND no living Raiders in COOP_Threat, '
                              'added to both Change Player requests',
                        limits='REGION PROXY, not a combat-state predicate; Raider weapon range, '
                               'other hostile teams and later enemy arrival are not modelled.')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    files = squad.previous.team.delta
    result, report = build_bytes(files.bounded_read(files.no_reparse(args.source), m.LIMIT))
    if args.output.name != NAME:
        raise ValueError('Exact guarded-transfer filename required')
    target = m.write_new_output(args.output, result, output_root=m.ROOT/'poc/campaign-coop-20261105/work')
    if target.read_bytes() != result:
        raise ValueError('MP18 output readback differs')
    print(json.dumps(report, indent=2))


if __name__ == '__main__':
    main()
