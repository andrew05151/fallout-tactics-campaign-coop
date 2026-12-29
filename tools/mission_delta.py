#!/usr/bin/env python3
"""Build/apply a pinned asset delta; install only in an independent test copy.

Only standard-library data parsing is used. No game executable is launched.
"""

import argparse
from collections import defaultdict
import hashlib
import json
import os
from pathlib import Path
import stat
import struct
import sys
import zlib

if __package__:
    from . import mission_preservation as mission
else:
    import mission_preservation as mission

EXE_SHA256 = "c5b91fe56ef8de118ce22ccd5e6512f217ca16c8b8758ea14c626229eb5a4e40"
SOURCE_PAYLOAD_SHA256 = "9132c144304810b7979088e52df3a8fdd829604dc973f5636fff696d126d6f2a"
TARGET_PAYLOAD_SHA256 = "a5e3b674a96cf4c80c40b79356209a66b103f6d916f97b7622697f7a269c10dc"
CANONICAL_SHA256 = "b5bd71d641c66431846ee931d3edcae5dc4359fb3588d8e29c04b9ceb27d773b"
TARGET_HEADER_HEX = "3c776f726c643e00373000d2db3c00d2db3c00"
SOURCE_PAYLOAD_BYTES = 3986843
TARGET_PAYLOAD_BYTES = 3988434
CANONICAL_BYTES = 3988764
FILENAME = "BrahminWood-MP02-Diagnostic.mis"
RELATIVE_SOURCE = Path("core/campaigns/missions/core/mission01.mis")
RELATIVE_OUTPUT = Path("core/missions/coop") / FILENAME
MAX_DELTA_BYTES = 500000
MAX_OPERATIONS = 10000
BLOCK_BYTES = 32
MAX_CANDIDATES = 8
MAX_MATCH_WORK = 128 * 1024 * 1024


def canonical_json(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True)


def manifest():
    return {
        "format": "fot-mission-copy-insert", "version": 1,
        "source_file_sha256": mission.ORIGINAL_SHA256,
        "source_payload_sha256": SOURCE_PAYLOAD_SHA256,
        "source_payload_bytes": SOURCE_PAYLOAD_BYTES,
        "target_payload_sha256": TARGET_PAYLOAD_SHA256,
        "target_payload_bytes": TARGET_PAYLOAD_BYTES,
        "target_header_hex": TARGET_HEADER_HEX,
        "output_filename": FILENAME,
        "output_file_sha256": CANONICAL_SHA256,
        "output_file_bytes": CANONICAL_BYTES,
        "encoding": "rfc1950-rfc1951-stored-65535",
        "limits": {"max_input_bytes": mission.LIMIT, "max_delta_bytes": MAX_DELTA_BYTES,
                   "max_operations": MAX_OPERATIONS, "max_literal_percent": 10},
    }


def stored_world(payload):
    if len(payload) != TARGET_PAYLOAD_BYTES or mission.sha256(payload) != TARGET_PAYLOAD_SHA256:
        raise ValueError("Target payload identity mismatch")
    output = bytearray(bytes.fromhex(TARGET_HEADER_HEX) + b"\x78\x01")
    for offset in range(0, len(payload), 65535):
        block = payload[offset:offset + 65535]
        output.append(int(offset + len(block) == len(payload)))
        output.extend(struct.pack("<HH", len(block), 65535 - len(block)))
        output.extend(block)
    output.extend(struct.pack(">I", zlib.adler32(payload) & 0xffffffff))
    raw = bytes(output)
    if len(raw) != CANONICAL_BYTES or mission.sha256(raw) != CANONICAL_SHA256:
        raise ValueError("Canonical output identity mismatch")
    return raw


def payload_delta(source, target):
    """32-byte source-aligned index; bounded candidate extension, coalesced ops."""
    if len(source) > mission.LIMIT or len(target) > mission.LIMIT:
        raise ValueError("Oversized delta input")
    index = defaultdict(list)
    for offset in range(0, len(source) - BLOCK_BYTES + 1, BLOCK_BYTES):
        offsets = index[source[offset:offset + BLOCK_BYTES]]
        if len(offsets) < MAX_CANDIDATES:
            offsets.append(offset)
    operations, literal = [], bytearray()
    cursor, work = 0, 0

    def append_copy(offset, count):
        if operations and "copy" in operations[-1] and sum(operations[-1]["copy"]) == offset:
            operations[-1]["copy"][1] += count
        else:
            operations.append({"copy": [offset, count]})

    while cursor < len(target):
        best_offset, best_count = 0, 0
        for offset in index.get(target[cursor:cursor + BLOCK_BYTES], ()):
            count = BLOCK_BYTES
            maximum = min(len(source) - offset, len(target) - cursor)
            while count + 4096 <= maximum:
                work += 4096
                if work > MAX_MATCH_WORK:
                    raise ValueError("Delta matching work limit exceeded")
                if source[offset + count:offset + count + 4096] != target[cursor + count:cursor + count + 4096]:
                    break
                count += 4096
            while count < maximum:
                work += 1
                if work > MAX_MATCH_WORK:
                    raise ValueError("Delta matching work limit exceeded")
                if source[offset + count] != target[cursor + count]:
                    break
                count += 1
            if count > best_count:
                best_offset, best_count = offset, count
        if best_count:
            if literal:
                operations.append({"insert": literal.hex()})
                literal.clear()
            append_copy(best_offset, best_count)
            cursor += best_count
        else:
            literal.append(target[cursor])
            cursor += 1
            if len(literal) > len(target) // 10:
                raise ValueError("Literal bytes exceed 10% packaging limit")
        if len(operations) > MAX_OPERATIONS:
            raise ValueError("Operation count exceeds packaging limit")
    if literal:
        operations.append({"insert": literal.hex()})
    return operations


def _unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"Duplicate JSON key: {key}")
        result[key] = value
    return result


def decode_delta(raw):
    if len(raw) > MAX_DELTA_BYTES:
        raise ValueError("Delta JSON exceeds packaging size limit")
    try:
        text = raw.decode("ascii")
        document = json.loads(text, object_pairs_hook=_unique_object)
    except (UnicodeError, json.JSONDecodeError) as error:
        raise ValueError("Invalid delta JSON") from error
    if not isinstance(document, dict) or set(document) != {"manifest", "operations", "integrity_sha256"}:
        raise ValueError("Unexpected delta document schema")
    # Exact types/serialization also reject boolean-vs-integer equality and NaN.
    if canonical_json(document["manifest"]) != canonical_json(manifest()):
        raise ValueError("Delta manifest does not match the pinned MP02")
    if text != canonical_json(document):
        raise ValueError("Delta must use the canonical package JSON encoding")
    unsigned = {"manifest": document["manifest"], "operations": document["operations"]}
    if document["integrity_sha256"] != mission.sha256(canonical_json(unsigned).encode("ascii")):
        raise ValueError("Delta integrity checksum mismatch")
    validate_operations(document["operations"])
    return document


def validate_operations(operations):
    if not isinstance(operations, list) or not 1 <= len(operations) <= MAX_OPERATIONS:
        raise ValueError("Invalid operation count")
    total, literals = 0, 0
    for operation in operations:
        if not isinstance(operation, dict) or len(operation) != 1:
            raise ValueError("Each operation must have exactly one known key")
        if "copy" in operation:
            pair = operation["copy"]
            if (not isinstance(pair, list) or len(pair) != 2
                    or any(type(value) is not int for value in pair)):
                raise ValueError("Invalid copy operand types")
            offset, count = pair
            if offset < 0 or count <= 0 or offset + count > SOURCE_PAYLOAD_BYTES:
                raise ValueError("Copy range outside source payload")
        elif "insert" in operation:
            literal = operation["insert"]
            if (not isinstance(literal, str) or not literal or len(literal) % 2
                    or any(char not in "0123456789abcdef" for char in literal)):
                raise ValueError("Invalid insert hex bytes")
            count = len(literal) // 2
            literals += count
        else:
            raise ValueError("Unknown delta operation")
        total += count
        if total > TARGET_PAYLOAD_BYTES or literals > TARGET_PAYLOAD_BYTES // 10:
            raise ValueError("Output length/literal limit exceeded")
    if total != TARGET_PAYLOAD_BYTES:
        raise ValueError("Output payload length mismatch")
    return {"operations": len(operations), "literal_bytes": literals,
            "literal_percent": 100 * literals / TARGET_PAYLOAD_BYTES, "payload_bytes": total}


def reconstruct(source_raw, delta_raw):
    document = decode_delta(delta_raw)
    if mission.sha256(source_raw) != mission.ORIGINAL_SHA256:
        raise ValueError("Source mission file SHA-256 mismatch")
    source = mission.parse(source_raw).payload
    if len(source) != SOURCE_PAYLOAD_BYTES or mission.sha256(source) != SOURCE_PAYLOAD_SHA256:
        raise ValueError("Source payload identity mismatch")
    payload = bytearray()
    for operation in document["operations"]:
        if "copy" in operation:
            offset, count = operation["copy"]
            payload.extend(source[offset:offset + count])
        else:
            payload.extend(bytes.fromhex(operation["insert"]))
    if len(payload) != TARGET_PAYLOAD_BYTES or mission.sha256(payload) != TARGET_PAYLOAD_SHA256:
        raise ValueError("Reconstructed target payload checksum mismatch")
    return stored_world(payload)


def build(source_path, target_path):
    source, target = mission.read_mission(source_path), mission.read_mission(target_path)
    if (mission.sha256(source.raw) != mission.ORIGINAL_SHA256
            or mission.sha256(source.payload) != SOURCE_PAYLOAD_SHA256):
        raise ValueError("Build source identity mismatch")
    if (mission.sha256(target.payload) != TARGET_PAYLOAD_SHA256
            or target.header.hex() != TARGET_HEADER_HEX):
        raise ValueError("Build target identity mismatch")
    unsigned = {"manifest": manifest(), "operations": payload_delta(source.payload, target.payload)}
    document = {**unsigned, "integrity_sha256": mission.sha256(canonical_json(unsigned).encode("ascii"))}
    raw = canonical_json(document).encode("ascii")
    stats = validate_operations(document["operations"])
    stats["delta_json_bytes"] = len(raw)
    stats["delta_sha256"] = mission.sha256(raw)
    reconstructed = reconstruct(source.raw, raw)
    if mission.parse(reconstructed).payload != target.payload:
        raise ValueError("Build round-trip failed")
    stats["output_file_sha256"] = mission.sha256(reconstructed)
    stats["output_file_bytes"] = len(reconstructed)
    return raw, stats


def no_reparse(path):
    path = Path(os.path.abspath(path))
    for component in (path, *path.parents):
        if os.path.lexists(component):
            info = component.lstat()
            if stat.S_ISLNK(info.st_mode) or getattr(info, "st_file_attributes", 0) & 0x400:
                raise ValueError(f"Symlink/reparse path refused: {component}")
    return path


def bounded_read(path, limit):
    with Path(path).open("rb") as handle:
        if os.fstat(handle.fileno()).st_size > limit:
            raise ValueError("Input exceeds size limit")
        result = handle.read(limit + 1)
    if len(result) > limit:
        raise ValueError("Input exceeds size limit")
    return result


def install_roots(source_root, test_root):
    source_root, test_root = no_reparse(source_root), no_reparse(test_root)
    if (source_root == test_root or source_root in test_root.parents or test_root in source_root.parents):
        raise ValueError("Source/test roots must differ and must not be nested")
    if test_root == mission.ROOT / "game/app" or (mission.ROOT / "game") in test_root.parents:
        raise ValueError("Immutable original game tree refused")
    for root in (source_root, test_root):
        if not root.is_dir() or not no_reparse(root / "core").is_dir():
            raise ValueError("Expected an existing full game copy with core directory")
        exe = no_reparse(root / "BOS.exe")
        if mission.sha256(bounded_read(exe, mission.LIMIT)) != EXE_SHA256:
            raise ValueError("BOS.exe SHA-256 mismatch")
    if os.path.samefile(source_root / "BOS.exe", test_root / "BOS.exe"):
        raise ValueError("Test BOS.exe must be an independent copy, not a hard link")
    source = no_reparse(source_root / RELATIVE_SOURCE)
    output = no_reparse(test_root / RELATIVE_OUTPUT)
    source_raw = bounded_read(source, mission.LIMIT)
    if mission.sha256(source_raw) != mission.ORIGINAL_SHA256:
        raise ValueError("Source mission file SHA-256 mismatch")
    return source_raw, output


def apply(source_root, test_root, delta_path):
    source_raw, output = install_roots(source_root, test_root)
    if os.path.lexists(output):
        raise ValueError("Existing output refused; no overwrite")
    raw = reconstruct(source_raw, bounded_read(no_reparse(delta_path), MAX_DELTA_BYTES))
    output.parent.mkdir(parents=True, exist_ok=True)
    no_reparse(output)
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0)
    descriptor = os.open(output, flags, 0o644)
    try:
        with os.fdopen(descriptor, "wb") as handle:
            handle.write(raw)
            handle.flush()
            os.fsync(handle.fileno())
        if bounded_read(output, mission.LIMIT) != raw:
            raise ValueError("Installed file read-back mismatch")
    except BaseException:
        output.unlink()
        raise
    return {"action": "installed", "path": str(output), "sha256": CANONICAL_SHA256,
            "bytes": len(raw), "runtime_acceptance": "NOT TESTED"}


def rollback(source_root, test_root):
    _, output = install_roots(source_root, test_root)
    if mission.sha256(bounded_read(output, mission.LIMIT)) != CANONICAL_SHA256:
        raise ValueError("Modified/unknown output refused; rollback deletes only the pinned file")
    no_reparse(output)
    output.unlink()
    return {"action": "removed", "path": str(output), "sha256": CANONICAL_SHA256}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    developer = commands.add_parser("build", help="Build delta JSON only; no game-tree writes")
    developer.add_argument("--source", type=Path, required=True)
    developer.add_argument("--target", type=Path, required=True)
    developer.add_argument("--output", type=Path, required=True)
    for action in ("apply", "rollback"):
        command = commands.add_parser(action)
        command.add_argument("--source-game-root", type=Path, required=True)
        command.add_argument("--test-game-root", type=Path, required=True)
        if action == "apply":
            command.add_argument("--delta", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        if args.command == "build":
            raw, result = build(args.source, args.target)
            output = no_reparse(args.output)
            allowed = mission.ROOT / "poc/overnight-20261030"
            recipe = mission.ROOT / "packaging/mission.delta.json"
            if (allowed not in output.parents and output != recipe) or output.suffix != ".json":
                raise ValueError("Developer build output must be a NEW recipe or overnight-tree .json file")
            output.parent.mkdir(parents=True, exist_ok=True)
            with output.open("xb") as handle:
                handle.write(raw)
        elif args.command == "apply":
            result = apply(args.source_game_root, args.test_game_root, args.delta)
        else:
            result = rollback(args.source_game_root, args.test_game_root)
        print(json.dumps(result, indent=2))
    except (OSError, ValueError) as error:
        print(f"Mission delta refused: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
