"""MP06: assign the existing Brahmin Wood Farsight to Guest38.

Offline, reversible ownership experiment; no engine or original-file writes.
All MP05 deviations remain. Serialized ownership is not runtime acceptance.
"""
import argparse
import json
from pathlib import Path
import struct

from tools import mission_team_probe as team

mission, delta = team.mission, team.delta
NAME = "BrahminWood-MP06-GuestFarsight.mis"
OWNER_OFFSET = 3098443
TABLE_SHA = "3ac105b575e46b67dbfc41d5f09fa93edf52f8bdc2500a833b8bb517c0a0c466"


def probe_bytes(raw):
    if mission.sha256(raw) != team.MP05_FILE_SHA256:
        raise ValueError("Expected pinned MP05 source")
    before = mission.parse(raw)
    actors = [t for t in before.tables if "EntPath" in t.fields
              and t.fields["EntPath"].string() == "entities/recruits/hf03.ent"]
    if len(actors) != 1:
        raise ValueError("Expected exactly one original Farsight")
    actor = actors[0]
    field = actor.fields["Player Index"]
    if (field.integer() != 1 or field.offset != OWNER_OFFSET
            or mission.sha256(before.payload[actor.offset:actor.end]) != TABLE_SHA):
        raise ValueError("Farsight identity/ownership differs")
    payload = bytearray(before.payload)
    struct.pack_into("<I", payload, field.offset, 38)
    if ([i for i, (a, b) in enumerate(zip(before.payload, payload)) if a != b]
            != [OWNER_OFFSET]):
        raise ValueError("Unexpected non-owner changes")
    result = before.header + team.mode._stored_zlib(payload)
    after = mission.parse(result)
    if (after.payload[:OWNER_OFFSET] != before.payload[:OWNER_OFFSET]
            or after.payload[OWNER_OFFSET + 4:] != before.payload[OWNER_OFFSET + 4:]):
        raise ValueError("Actor or mission content outside ownership changed")
    return result, {"source_sha256": team.MP05_FILE_SHA256,
                    "output_sha256": mission.sha256(result),
                    "payload_sha256": mission.sha256(after.payload),
                    "changed_payload_byte_offsets": [OWNER_OFFSET],
                    "owner_before": 1, "owner_after": 38,
                    "actor": "entities/recruits/hf03.ent (original Farsight)",
                    "all_other_payload_bytes_identical_MP05": True,
                    "limits": "Ownership experiment only; retains MP05 faction, generated-recruit, "
                              "serialization and campaign-mode deviations. No runtime acceptance."}


def reconstruct(original, recipe):
    if mission.sha256(recipe) != team.mode.DELTA_SHA256:
        raise ValueError("Expected pinned MP02 delta")
    mp05, _ = team.probe_bytes(delta.reconstruct(original, recipe))
    return probe_bytes(mp05)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    source = delta.no_reparse(args.source)
    recipe = mission.ROOT / "packaging/mission.delta.json"
    raw, report = reconstruct(delta.bounded_read(source, mission.LIMIT),
                              delta.bounded_read(recipe, delta.MAX_DELTA_BYTES))
    if args.output.name != NAME:
        raise ValueError("Expected MP06 output name")
    target = mission.write_new_output(args.output, raw,
                                     output_root=mission.ROOT / "poc/campaign-coop-20261105/work")
    if target.read_bytes() != raw:
        raise ValueError("MP06 output read-back mismatch")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
