"""MP15: host-prepared original companion assignments, with original attributes.

This does not recruit actors or implement runtime transfers. No purchased actor
is needed for the two-companion test. Main-character integration and a combined
six-soldier recruitment policy remain separate work.
"""
import argparse
import json
from pathlib import Path
import struct

from tools import mission_shared_squad as previous

campaign, m = previous.campaign, previous.m
NAME = 'BrahminWood-MP15-OriginalSquad.mis'
COMPANIONS = {'Farsight': 'entities/recruits/hf03.ent',
              'Stitch': 'entities/recruits/hm09.ent'}
DEFAULT_ASSIGNMENTS = {'Farsight': 38, 'Stitch': 1}


def companion(parsed, path):
    matches = [t for t in parsed.tables if 'EntPath' in t.fields
               and t.fields['EntPath'].string() == path]
    if len(matches) != 1:
        raise ValueError('Exactly one existing original companion required')
    return matches[0]


def build_bytes(raw, original, assignments=None):
    owners = dict(DEFAULT_ASSIGNMENTS) if assignments is None else assignments
    if (type(owners) is not dict or owners.keys() != COMPANIONS.keys()
            or any(type(v) is not int or v not in (1, 38) for v in owners.values())):
        raise ValueError('Assign exactly Farsight and Stitch to native player1 or guest38')
    if m.sha256(raw) != previous.SOURCE_SHA or m.sha256(original) != m.ORIGINAL_SHA256:
        raise ValueError('Exact normal MP12 and original mission required')
    before, stock = m.parse(raw), m.parse(original)
    payload = bytearray(before.payload)
    allowed, records = set(), []
    for name, path in COMPANIONS.items():
        old, original_actor = companion(before, path), companion(stock, path)
        owner, attributes = old.fields['Player Index'], old.fields['Attributes']
        source_attributes = original_actor.fields['Attributes']
        if (owner.integer() != 1 or attributes.kind != 11 or source_attributes.kind != 11
                or len(attributes.raw) != len(source_attributes.raw)):
            raise ValueError('Original companion owner/attribute layout differs')
        struct.pack_into('<i', payload, owner.offset, owners[name])
        payload[attributes.offset:attributes.offset+len(attributes.raw)] = source_attributes.raw
        allowed.update(range(owner.offset, owner.offset+4))
        allowed.update(range(attributes.offset, attributes.offset+len(attributes.raw)))
        records.append(dict(name=name, owner=owners[name], entpath=path,
                            original_attributes_sha256=m.sha256(source_attributes.raw)))
    differences = [i for i, (a, b) in enumerate(zip(before.payload, payload)) if a != b]
    if len(payload) != len(before.payload) or not set(differences) <= allowed:
        raise ValueError('Non-assignment/non-attribute mission bytes changed')
    result = before.header + previous.team.mode._stored_zlib(payload)
    after = m.parse(result)
    if after.header != before.header or after.payload != payload:
        raise ValueError('Original-squad mission roundtrip differs')
    for name, path in COMPANIONS.items():
        actor = companion(after, path)
        if (actor.fields['Player Index'].integer() != owners[name]
                or actor.fields['Attributes'].raw != companion(stock, path).fields['Attributes'].raw):
            raise ValueError('Assignment/original attribute verification failed')
    return result, dict(source_sha256=previous.SOURCE_SHA, output_sha256=m.sha256(result),
                        companions=records, added_actors=0,
                        changed_payload_byte_offsets=differences,
                        unchanged_other_payload_bytes=True,
                        limits='Host-prepared initial assignment only; two preplaced original '
                               'companions. Submit zero purchases on both clients. No original '
                               'main-character integration, runtime transfer, combined-six '
                               'recruitment enforcement or final reward/balance acceptance.')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--assignments', type=Path,
                        help='Host-prepared JSON, e.g. {"Farsight":38,"Stitch":1}')
    args = parser.parse_args()
    files = previous.team.delta
    original = files.bounded_read(files.no_reparse(args.source), m.LIMIT)
    mp07, _ = campaign.factions.failure.reconstruct(
        original, (m.ROOT/'packaging/mission.delta.json').read_bytes())
    mp09, _ = campaign.factions.probe_bytes(mp07)
    mp12, _ = campaign.probe_bytes(mp09)
    owners = None if args.assignments is None else json.loads(
        files.bounded_read(files.no_reparse(args.assignments), 1024))
    result, report = build_bytes(mp12, original, owners)
    if args.output.name != NAME:
        raise ValueError('Exact MP15 output filename required')
    target = m.write_new_output(args.output, result,
                               output_root=m.ROOT/'poc/campaign-coop-20261105/work')
    if target.read_bytes() != result:
        raise ValueError('MP15 output readback differs')
    print(json.dumps(report, indent=2))


if __name__ == '__main__':
    main()
