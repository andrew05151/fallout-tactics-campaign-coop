#!/usr/bin/env python3
"""Experimental MP04 specific-player spawn builder from the owner's original.

Changes only two pinned MP03 property tables. This does not diagnose a crash,
establish ownership/faction semantics, or provide a release installer.
"""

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
MP04_FILE_SHA256 = "5d32a0b3ca1565caac260b0a807ea5b8be3452e8d8b6b227ef47dcbed1a68535"
MP04_PAYLOAD_SHA256 = "a39aa2d5760a0c1fa077c09d19d324550a20014ac2696767e342456bef7b5e46"
MP04_PAYLOAD_BYTES = 3988444
MP04_FILE_BYTES = 3988774
SPAWNS = (
    {"old_sha256": "3250ce9a73534d6b1fd4b3d9d57372288694a441c6d5fe635f2a85d6a9c4331a",
     "new_sha256": "11684468c6ac4f2ac5def3122eb056fc3749f494c591d7fa0375e3b1fc5dc732", "player": 1},
    {"old_sha256": "593e815ec9a75ac155b2c792c4c1245e4ae0ebb013acd84f17c07fee6584c35e",
     "new_sha256": "130566a0da6378069b0c175b700ce1ccc33b942f65d1b5d6393b3879fe8d7d6b", "player": 38},
)
TEAM_PATH = "entities/misc/SpawnTeam.ent"
PLAYER_PATH = "entities/misc/SpawnPlayer.ent"


def _string(value):
    raw = value.encode("utf-8")
    return struct.pack("<I", len(raw)) + raw


def _serialize(properties):
    return mission.ESH + struct.pack("<I", len(properties)) + b"".join(
        _string(name) + struct.pack("<II", kind, len(raw)) + raw for name, kind, raw in properties)


def _with_path(parsed, path):
    return [table for table in parsed.tables if "EntPath" in table.fields
            and table.fields["EntPath"].string() == path]


def _rewrite(table, old_raw, pin):
    if mission.sha256(old_raw) != pin["old_sha256"]:
        raise ValueError("Spawn table does not match the pinned MP03 record")
    fields = table.fields
    if ("Player Index" in fields or fields["EntPath"].kind != 4
            or fields["EntPath"].string() != TEAM_PATH
            or fields["Type"].kind != 9 or fields["Type"].string() != "Specific Team"
            or fields["desiredTeam"].integer() != 1):
        raise ValueError("Expected explicit Specific Team / desiredTeam 1 spawn schema")
    properties = table.properties()
    if _serialize(properties) != old_raw:
        raise ValueError("Observed property serialization failed to round-trip")
    rewritten = []
    for name, kind, raw in properties:
        if name == "EntPath":
            raw = _string(PLAYER_PATH)
        elif name == "Type":
            raw = _string("Specific Player")
        elif name == "desiredTeam":
            name, raw = "Player Index", struct.pack("<i", pin["player"])
        rewritten.append((name, kind, raw))
    new_raw = _serialize(rewritten)
    if len(new_raw) != len(old_raw) + 5 or mission.sha256(new_raw) != pin["new_sha256"]:
        raise ValueError("Rewritten specific-player table identity mismatch")
    return new_raw, rewritten


def _sections(payload):
    players = [match.start() for match in re.finditer(re.escape(b"<Player>\x008\x00"), payload)]
    teams = [match.start() for match in re.finditer(re.escape(b"<Team>\x002\x00"), payload)]
    timers = [match.start() for match in re.finditer(re.escape(b"timerTableHeader\0"), payload)]
    if (not players or not teams or len(timers) != 1
            or not max(players) < min(teams) <= max(teams) < timers[0]):
        raise ValueError("Unexpected player/team/timer marker ordering")
    return {"player_controllers": payload[players[0]:teams[0]],
            "teams": payload[teams[0]:timers[0]], "timer_speech_trigger_tail": payload[timers[0]:]}


def probe_bytes(mp03_raw):
    if mission.sha256(mp03_raw) != mode.MP03_FILE_SHA256:
        raise ValueError("Expected the pinned canonical MP03 file")
    original = mission.parse(mp03_raw)
    if (mission.sha256(original.payload) != mode.MP03_PAYLOAD_SHA256
            or len(original.payload) != delta.TARGET_PAYLOAD_BYTES
            or original.header.hex() != delta.TARGET_HEADER_HEX):
        raise ValueError("MP03 payload/header identity mismatch")
    tables = _with_path(original, TEAM_PATH)
    if len(tables) != 2:
        raise ValueError("Expected exactly two pinned SpawnTeam property tables")
    pieces, changes, expected_properties = [], [], []
    cursor, new_cursor = 0, 0
    for table, pin in zip(tables, SPAWNS):
        unchanged = original.payload[cursor:table.offset]
        pieces.append(unchanged)
        new_cursor += len(unchanged)
        replacement, properties = _rewrite(table, original.payload[table.offset:table.end], pin)
        pieces.append(replacement)
        changes.append({"old_start": table.offset, "old_end": table.end,
                        "new_start": new_cursor, "new_end": new_cursor + len(replacement),
                        "old_sha256": pin["old_sha256"], "new_sha256": pin["new_sha256"],
                        "specific_player": pin["player"]})
        expected_properties.append(properties)
        new_cursor += len(replacement)
        cursor = table.end
    pieces.append(original.payload[cursor:])
    payload = b"".join(pieces)
    if len(payload) != MP04_PAYLOAD_BYTES or mission.sha256(payload) != MP04_PAYLOAD_SHA256:
        raise ValueError("MP04 payload identity mismatch")
    # Account for the two five-byte growths and compare every unchanged span.
    old_cursor, new_cursor, preserved_spans = 0, 0, []
    for change in changes:
        before = original.payload[old_cursor:change["old_start"]]
        after = payload[new_cursor:change["new_start"]]
        if before != after:
            raise ValueError("Non-spawn payload span changed")
        preserved_spans.append({"old_start": old_cursor, "new_start": new_cursor,
                                "bytes": len(before), "sha256": mission.sha256(before)})
        old_cursor, new_cursor = change["old_end"], change["new_end"]
    if original.payload[old_cursor:] != payload[new_cursor:]:
        raise ValueError("Non-spawn payload suffix changed")
    preserved_spans.append({"old_start": old_cursor, "new_start": new_cursor,
                            "bytes": len(original.payload) - old_cursor,
                            "sha256": mission.sha256(original.payload[old_cursor:])})
    header = original.header[:-8] + struct.pack("<II", len(payload), len(payload))
    raw = header + mode._stored_zlib(payload)
    if len(raw) != MP04_FILE_BYTES or mission.sha256(raw) != MP04_FILE_SHA256:
        raise ValueError("MP04 canonical file identity mismatch")
    current = mission.parse(raw)
    rewritten_tables = _with_path(current, PLAYER_PATH)
    if len(current.tables) != len(original.tables) or len(rewritten_tables) != 2:
        raise ValueError("Unexpected MP04 property table count")
    if [table.properties() for table in rewritten_tables] != expected_properties:
        raise ValueError("Reparsed MP04 spawn properties differ")
    sections_before, sections_after = _sections(original.payload), _sections(current.payload)
    if sections_before != sections_after:
        raise ValueError("Player/controller/team/timer-trigger section changed")
    healing_before, healing_after = mission.healing_tables(original), mission.healing_tables(current)
    if (len(healing_before) != 4 or len(healing_after) != 4
            or [table.properties() for table in healing_before] != [table.properties() for table in healing_after]
            or any(table.fields[mission.DURATION].integer() != 36
                   or table.fields[mission.DURATION_TYPE].string() != "Hours" for table in healing_after)):
        raise ValueError("Original 36-Hours healing-powder tables not preserved")
    single_path = "entities/misc/SinglePlayerSpawn.ent"
    old_single, new_single = _with_path(original, single_path), _with_path(current, single_path)
    if (len(old_single) != 1 or len(new_single) != 1
            or old_single[0].properties() != new_single[0].properties()
            or new_single[0].fields["Player Index"].integer() != 1):
        raise ValueError("Original SinglePlayerSpawn Player1 not preserved")
    return raw, {
        "source_original_sha256": mission.ORIGINAL_SHA256, "tracked_delta_sha256": mode.DELTA_SHA256,
        "mp03_file_sha256": mode.MP03_FILE_SHA256, "mp03_payload_sha256": mode.MP03_PAYLOAD_SHA256,
        "mp04_file_sha256": MP04_FILE_SHA256, "mp04_payload_sha256": MP04_PAYLOAD_SHA256,
        "file_bytes": len(raw), "payload_bytes": len(payload), "changed_spawn_tables": changes,
        "allowed_changed_fields": ["EntPath", "Type", "desiredTeam replaced by Player Index"],
        "all_non_spawn_payload_spans_identical": True, "preserved_spans": preserved_spans,
        "header_only_duplicate_lengths_adjusted": header[:-8] == original.header[:-8],
        "sections_preserved_from_mp03": {key: {"bytes": len(value), "sha256": mission.sha256(value)}
                                         for key, value in sections_after.items()},
        "four_healing_powder_tables_preserved_36_Hours": True,
        "original_SinglePlayerSpawn_Player1_retained": True,
        "limits": "Experimental specific-player spawn diagnostic only. No crash fix, faction/ownership, "
                  "original AI/balance/campaign or multiplayer acceptance. Original duplicate Player1 spawn remains.",
    }


def build(source_mission, recipe_path, output, *, output_root=mission.OUTPUT_ROOT):
    source_path, recipe_path = delta.no_reparse(source_mission), delta.no_reparse(recipe_path)
    source_raw = delta.bounded_read(source_path, mission.LIMIT)
    recipe_raw = delta.bounded_read(recipe_path, delta.MAX_DELTA_BYTES)
    if mission.sha256(recipe_raw) != mode.DELTA_SHA256:
        raise ValueError("Expected the unchanged tracked MP02 delta recipe")
    mp02 = delta.reconstruct(source_raw, recipe_raw)
    mp03, _ = mode.probe_bytes(mp02)
    raw, report = probe_bytes(mp03)
    # Confirm each full restored item table against the legitimate original too.
    original_items = mission.healing_tables(mission.parse(source_raw))
    final_items = mission.healing_tables(mission.parse(raw))
    if [table.properties() for table in original_items] != [table.properties() for table in final_items]:
        raise ValueError("MP04 healing-powder properties differ from original")
    if Path(output).suffix.lower() != ".mis":
        raise ValueError("Experimental output must be a new .mis file")
    if (delta.bounded_read(source_path, mission.LIMIT) != source_raw
            or delta.bounded_read(recipe_path, delta.MAX_DELTA_BYTES) != recipe_raw):
        raise ValueError("Input changed during spawn-probe build")
    written = mission.write_new_output(output, raw, output_root=output_root)
    if mission.read_mission(written).raw != raw:
        raise ValueError("Written MP04 read-back mismatch")
    report["output_path"] = str(written)
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-mission", type=Path, required=True)
    parser.add_argument("--delta", type=Path, default=mission.ROOT / "packaging/mission.delta.json")
    parser.add_argument("--output", type=Path, required=True,
                        help="NEW .mis under repository poc/overnight-20261030/work")
    args = parser.parse_args(argv)
    try:
        print(json.dumps(build(args.source_mission, args.delta, args.output), indent=2))
    except (OSError, ValueError, KeyError) as error:
        print(f"Mission spawn probe refused: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
