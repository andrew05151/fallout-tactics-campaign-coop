#!/usr/bin/env python3
"""MP05 distinct-friendly-team ENTRY DIAGNOSTIC, with an explicit faction deviation."""
import argparse
import json
from pathlib import Path
import re
import struct
import sys

if __package__:
    from . import mission_mode_probe as mode
else:
    import mission_mode_probe as mode

mission, delta = mode.mission, mode.delta
OUTPUT_ROOT = mission.ROOT / "poc/entry-blockers-20261030/work"
OUTPUT_NAME = "BrahminWood-MP05-FriendlyTeams.mis"
MP02_FILE_SHA256 = delta.CANONICAL_SHA256
MP02_PAYLOAD_SHA256 = delta.TARGET_PAYLOAD_SHA256
MP05_FILE_SHA256 = "ec2ea32ed0e40c74691ecfbf224469a2da3e5533649881016ef6d9f15b88a3fe"
MP05_PAYLOAD_SHA256 = "9c5936e43793e19790ffc809c6bc5a3ebcd0130d85774db869969f206db3affc"
PLAYER = b"<Player>\x008\x00"
TEAM = b"<Team>\x002\x00"
PINFO = b"<PInfoH>\x001\x00"


def _positions(data, marker):
    return [match.start() for match in re.finditer(re.escape(marker), data)]


def _mph(payload):
    if not payload.startswith(b"<mph>\x008\x00"):
        raise ValueError("Unsupported observed mph header")
    reader = mission.Reader(payload, 8)
    vectors = []
    for kind in ("string", "u32", "string", "u32", "u32", "u32"):
        count = reader.uint()
        if count > 256:
            raise ValueError("Oversized mph vector")
        items = []
        for _ in range(count):
            offset = reader.offset
            items.append((offset, reader.string() if kind == "string" else reader.uint()))
        vectors.append(items)
    mode_offset, mode_value, maximum = reader.offset, reader.uint(), reader.uint()
    return vectors, mode_offset, mode_value, maximum


def _controller_context(payload):
    starts, teams, timer = _positions(payload, PLAYER), _positions(payload, TEAM), _positions(payload, b"timerTableHeader\0")
    if len(starts) != 39 or len(teams) != 9 or len(timer) != 1 or not starts[-1] < teams[0] < timer[0]:
        raise ValueError("Unexpected controller/team/timer sections")
    reader = mission.Reader(payload, starts[38] + len(PLAYER))
    if reader.string() != "Guest" or reader.uint() != 2:
        raise ValueError("Expected appended Guest38 Human controller")
    pinfo = _positions(payload[starts[38]:teams[0]], PINFO)
    if len(pinfo) != 1:
        raise ValueError("Expected one Guest PInfoH record")
    # Editor/map-correlated field, not an asserted complete PInfoH schema.
    offset = starts[38] + pinfo[0] + len(PINFO) + 13
    return offset, {"first_38_controllers": payload[starts[0]:starts[38]],
                    "teams": payload[teams[0]:timer[0]], "timer_speech_trigger_tail": payload[timer[0]:]}


def probe_bytes(mp02_raw):
    if mission.sha256(mp02_raw) != MP02_FILE_SHA256:
        raise ValueError("Expected pinned canonical MP02")
    before = mission.parse(mp02_raw)
    if mission.sha256(before.payload) != MP02_PAYLOAD_SHA256 or before.header.hex() != delta.TARGET_HEADER_HEX:
        raise ValueError("MP02 payload/header identity mismatch")
    vectors, mode_offset, game_mode, maximum = _mph(before.payload)
    if ([x[1] for x in vectors[2]] != ["BOS", "Guest"] or [x[1] for x in vectors[3]] != [1, 38]
            or [x[1] for x in vectors[4]] != [1, 1] or [x[1] for x in vectors[5]] != [0, 0]
            or (mode_offset, game_mode, maximum) != (172, 2, 2)
            or [x[1] for x in vectors[0]][4] != "Hostages" or [x[1] for x in vectors[1]][4] != 6):
        raise ValueError("Unexpected MP02 Human/team mapping or Assault settings")
    cache = vectors[4][1][0]
    body, sections = _controller_context(before.payload)
    spawns = [table for table in before.tables if "EntPath" in table.fields
              and table.fields["EntPath"].string() == "entities/misc/SpawnTeam.ent"]
    if len(spawns) != 2 or any(t.fields["Type"].string() != "Specific Team" or t.fields["desiredTeam"].integer() != 1 for t in spawns):
        raise ValueError("Expected exactly two Specific Team1 spawns")
    spawn = spawns[1].fields["desiredTeam"].offset
    if (cache, body, spawn) != (156, 3936702, 3531516):
        raise ValueError("Observed correlated field offsets changed")
    payload = bytearray(before.payload)
    writes = {"Guest mapped-team header cache": cache, "Guest38 PInfoH-correlated team": body,
              "second SpawnTeam desiredTeam": spawn}
    for offset in writes.values():
        if struct.unpack_from("<I", payload, offset)[0] != 1:
            raise ValueError("Expected u32 team1 before each team6 write")
        struct.pack_into("<I", payload, offset, 6)
    mask = [i for i, (a, b) in enumerate(zip(before.payload, payload)) if a != b]
    if len(payload) != len(before.payload) or mask != sorted(writes.values()):
        raise ValueError("Payload changed outside the three expected low bytes")
    if mission.sha256(payload) != MP05_PAYLOAD_SHA256:
        raise ValueError("MP05 payload identity mismatch")
    raw = before.header + mode._stored_zlib(payload)
    if len(raw) != delta.CANONICAL_BYTES or mission.sha256(raw) != MP05_FILE_SHA256:
        raise ValueError("MP05 canonical file identity mismatch")
    after = mission.parse(raw)
    _, after_sections = _controller_context(after.payload)
    if sections != after_sections or after.header != before.header:
        raise ValueError("Original controllers/team bytes/trigger tail or header changed")
    old_items, new_items = mission.healing_tables(before), mission.healing_tables(after)
    if (len(new_items) != 4 or [t.properties() for t in old_items] != [t.properties() for t in new_items]
            or any(t.fields[mission.DURATION].integer() != 36 or t.fields[mission.DURATION_TYPE].string() != "Hours" for t in new_items)):
        raise ValueError("Original healing-powder36 Hours not preserved")
    return raw, {"source_mp02_sha256": MP02_FILE_SHA256, "source_payload_sha256": MP02_PAYLOAD_SHA256,
                 "output_sha256": MP05_FILE_SHA256, "payload_sha256": MP05_PAYLOAD_SHA256,
                 "file_bytes": len(raw), "payload_bytes": len(payload),
                 "u32_writes": [{"field": field, "payload_offset": offset, "before": 1, "after": 6} for field, offset in writes.items()],
                 "changed_payload_byte_offsets": mask, "every_other_payload_byte_identical_mp02": True,
                 "Assault_mode_and_max_humans_unchanged": True, "header_identical": True,
                 "preserved_sections": {name: {"bytes": len(data), "sha256": mission.sha256(data)} for name, data in sections.items()},
                 "four_original_healing_powder_tables_36_Hours_preserved": True,
                 "diagnostic_deviation": "Guest38 changes from BOS team1 to existing Hostages team6. "
                    "Editor observations: 1↔6 both+2, but6↔Raiders3 both0. This changes AI/faction behavior; "
                    "not original campaign preservation or shared-squad ownership proof.",
                 "limits": "ENTRY DIAGNOSTIC only; no accepted entry/crash fix or two-client connectivity, AI/combat/campaign acceptance. "
                    "PInfoH identification is editor-correlated; complete schema and runtime grouping semantics remain unknown."}


def build(source_mission, recipe_path, output, *, output_root=OUTPUT_ROOT):
    source_path, recipe_path = delta.no_reparse(source_mission), delta.no_reparse(recipe_path)
    original = delta.bounded_read(source_path, mission.LIMIT)
    recipe = delta.bounded_read(recipe_path, delta.MAX_DELTA_BYTES)
    if mission.sha256(recipe) != mode.DELTA_SHA256:
        raise ValueError("Expected unchanged tracked MP02 recipe")
    raw, report = probe_bytes(delta.reconstruct(original, recipe))
    if [t.properties() for t in mission.healing_tables(mission.parse(original))] != [t.properties() for t in mission.healing_tables(mission.parse(raw))]:
        raise ValueError("Healing-powder properties differ from legitimate original")
    if Path(output).name != OUTPUT_NAME:
        raise ValueError(f"Output must be named {OUTPUT_NAME}")
    if delta.bounded_read(source_path, mission.LIMIT) != original or delta.bounded_read(recipe_path, delta.MAX_DELTA_BYTES) != recipe:
        raise ValueError("Source/recipe changed during build")
    written = mission.write_new_output(output, raw, output_root=output_root)
    if mission.read_mission(written).raw != raw:
        raise ValueError("Written MP05 read-back mismatch")
    report["output_path"] = str(written)
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-mission", type=Path, required=True)
    parser.add_argument("--delta", type=Path, default=mission.ROOT / "packaging/mission.delta.json")
    parser.add_argument("--output", type=Path, default=OUTPUT_ROOT / OUTPUT_NAME)
    args = parser.parse_args(argv)
    try:
        print(json.dumps(build(args.source_mission, args.delta, args.output), indent=2))
    except (OSError, ValueError, KeyError, IndexError) as error:
        print(f"Mission team probe refused: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
