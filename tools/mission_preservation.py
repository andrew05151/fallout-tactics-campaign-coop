#!/usr/bin/env python3
"""Bounded, stdlib-only audit and narrowly pinned MP01 preservation repair.

This reads observed world/zlib and <esh> serialization, not the full mission
schema or game behavior. Repair never rolls back other editor changes.
"""

import argparse
from dataclasses import dataclass
import hashlib
import json
import os
from pathlib import Path
import re
import struct
import sys
import threading
from types import MappingProxyType
import zlib

LIMIT = 64 * 1024 * 1024
ROOT = Path(__file__).resolve().parents[1]
OUTPUT_ROOT = ROOT / "poc/overnight-20261030/work"
ORIGINAL_SHA256 = "c34677c79b8eed2585bf94bcd78d7e36256bc832d85895a285d185348cffdc57"
MP01_SHA256 = "68a206b931d2b828c8d71c59eaaea9b955c162e156133b8dc01d3577c67803c4"
ESH = b"<esh>\x001\x00"
DURATION = "Effect[0] Duration"
DURATION_TYPE = "Effect[0] Duration Type"


def sha256(data):
    return hashlib.sha256(data).hexdigest()


class Reader:
    def __init__(self, data, offset=0):
        self.data, self.offset = data, offset

    def take(self, size):
        if size < 0 or self.offset + size > len(self.data):
            raise ValueError(f"Truncated data at payload offset {self.offset}")
        value = self.data[self.offset:self.offset + size]
        self.offset += size
        return value

    def uint(self):
        start = self.offset
        end = start + 4
        if start < 0 or end > len(self.data):
            return struct.unpack("<I", self.take(4))[0]
        value = struct.unpack_from("<I", self.data, start)[0]
        self.offset = end
        return value

    def string(self):
        size = self.uint()
        if size > 4096:
            raise ValueError("Oversized property name/string")
        return self.take(size).decode("utf-8")


@dataclass(frozen=True, slots=True)
class Field:
    kind: int
    raw: bytes
    offset: int

    def integer(self):
        if self.kind != 3 or len(self.raw) != 4:
            raise ValueError("Expected type 3 / size 4 integer field")
        return struct.unpack("<i", self.raw)[0]

    def string(self):
        if (self.kind not in (4, 8, 9) or len(self.raw) < 4
                or struct.unpack_from("<I", self.raw)[0] != len(self.raw) - 4):
            raise ValueError("Expected length-prefixed string field")
        return self.raw[4:].decode("utf-8")


@dataclass(frozen=True, slots=True)
class Table:
    offset: int
    end: int
    fields: dict

    def properties(self):
        # Field order and every serialized byte inside this table matter.
        return [(name, field.kind, field.raw) for name, field in self.fields.items()]


@dataclass(frozen=True, slots=True)
class Mission:
    raw: bytes
    header: bytes
    version: str
    payload: bytes
    tables: tuple


# Alpha 5: bounded content-addressed cache in front of the World parser.  One co-op transition parses the same saved
# Worlds 19-23 times (entry verification, Host preparation, delivery validation, Guest validation and preparation), and the
# next transition parses the unchanged ones again; parsing was ~80 % of the Host's preparation and grows with the campaign
# (``poc/alpha5/ALPHA5_FOUNDATION_INVESTIGATION.md`` 2.3).  ``_parse`` is a pure function of its bytes, so the same bytes
# (SHA-256) give the same Mission.  The result is shared between callers and is read-only: Mission, Table and Field are
# frozen and each Table's fields are a read-only mapping (Sol review of c4, finding 6; ``tests/test_alpha5_parse_cache.py``).  A parsed World costs about
# 5.5 times its payload in Python objects; 16 Worlds / 40 MiB of payload kept the full gain at 336-384 MB launcher RSS
# (one preparation touches 10-12 distinct Worlds).  Least recently used entries are evicted; a failing parse caches nothing.
# The payload bound applies across entries: the most recent World is always kept, even when it alone is larger.
# Missions 16-20: the bound has to hold the whole campaign.  Every checkpoint validation walks all its Worlds in order,
# twice; with more Worlds than the bound an LRU cache never hits.  After Cheyenne Mountain (27 Worlds, 43 MiB) one
# validation parsed 46 times, 3 s of CPU, and a mission return validates three times before it may request the automatic
# save: the request came 7.5-29 s after the ending (16 Wine runs, most of them over 12 s), and the game stops waiting after
# 12 s: no automatic save and no automatic departure.  With the whole campaign held a validation costs 0.2 s.  Shared field
# names and slotted records keep those 27 Worlds in the memory 16 took before (246 MB against 255 MB, parsing alone); a
# launcher in a native run, which also parses originals and new Worlds, uses about 85-120 MB more than with the old bound.
# A full campaign is 22 missions and 5 Bunkers (about 54 MiB) and up to 30 visited specials (0.1-0.3 MiB each).
PARSE_CACHE_WORLDS = 64
PARSE_CACHE_PAYLOAD = 72 * 1024 * 1024
_parse_cache = {}            # digest -> Mission, least recently used first (dict order)
_parse_cache_payload = 0
_parse_cache_lock = threading.Lock()
PARSE_CACHE_STATS = {"calls": 0, "hits": 0, "evicted": 0}


def parse(raw):
    if type(raw) is not bytes:
        return _parse(raw)
    global _parse_cache_payload
    key = hashlib.sha256(raw).digest()
    with _parse_cache_lock:
        PARSE_CACHE_STATS["calls"] += 1
        value = _parse_cache.pop(key, None)
        if value is not None:
            PARSE_CACHE_STATS["hits"] += 1
            _parse_cache[key] = value
            return value
    value = _parse(raw)
    with _parse_cache_lock:
        if key not in _parse_cache:
            _parse_cache_payload += len(value.payload)
        _parse_cache[key] = value
        while len(_parse_cache) > 1 and (len(_parse_cache) > PARSE_CACHE_WORLDS
                                         or _parse_cache_payload > PARSE_CACHE_PAYLOAD):
            dropped = _parse_cache.pop(next(iter(_parse_cache)))
            _parse_cache_payload -= len(dropped.payload)
            PARSE_CACHE_STATS["evicted"] += 1
    return value


def clear_parse_cache():
    global _parse_cache_payload
    with _parse_cache_lock:
        _parse_cache.clear()
        _parse_cache_payload = 0


def _parse(raw):
    if len(raw) > LIMIT or not raw.startswith(b"<world>\0"):
        raise ValueError("Invalid or oversized world header")
    try:
        version_end = raw.index(b"\0", 8, 16)
    except ValueError as error:
        raise ValueError("Missing bounded world version terminator") from error
    version = raw[8:version_end].decode("ascii")
    if not version or not version.isdecimal():
        raise ValueError("World version is not decimal")
    header_end = version_end + 9
    if len(raw) < header_end:
        raise ValueError("Truncated world lengths")
    length_a, length_b = struct.unpack_from("<II", raw, version_end + 1)
    if length_a != length_b or length_a > LIMIT:
        raise ValueError("Invalid duplicate payload lengths")
    stream = zlib.decompressobj()
    try:
        payload = stream.decompress(raw[header_end:], LIMIT + 1)
    except zlib.error as error:
        raise ValueError(f"Invalid zlib stream: {error}") from error
    if (len(payload) > LIMIT or len(payload) != length_a or not stream.eof
            or stream.unused_data or stream.unconsumed_tail):
        raise ValueError("Incomplete/trailing zlib stream or payload length mismatch")
    payload_end = len(payload)
    tables = []
    for match in re.finditer(re.escape(b"<esh>\0"), payload):
        start = match.start()
        if not payload.startswith(ESH, start):
            raise ValueError(f"Unsupported <esh> version at {start}")
        reader = Reader(payload, start + len(ESH))
        count = reader.uint()
        if count > 10000:
            raise ValueError("Oversized property count")
        fields = {}
        offset = reader.offset
        for _ in range(count):
            if offset + 4 > payload_end:
                raise ValueError(f"Truncated data at payload offset {offset}")
            name_size = struct.unpack_from("<I", payload, offset)[0]
            if name_size > 4096:
                raise ValueError("Oversized property name/string")
            name_start = offset + 4
            offset = name_start + name_size
            if offset > payload_end:
                raise ValueError(f"Truncated data at payload offset {name_start}")
            name = sys.intern(payload[name_start:offset].decode("utf-8"))      # a few hundred names, shared
            if name in fields:
                raise ValueError(f"Duplicate property {name!r}")
            if offset + 8 > payload_end:
                raise ValueError(f"Truncated data at payload offset {offset}")
            kind, size = struct.unpack_from("<II", payload, offset)
            value_start = offset + 8
            offset = value_start + size
            if offset > payload_end:
                raise ValueError(f"Truncated data at payload offset {value_start}")
            fields[name] = Field(kind, payload[value_start:offset], value_start)
        # Read-only view: a parsed Mission may be shared through the parse cache (Sol review of c4, finding 6).
        tables.append(Table(start, offset, MappingProxyType(fields)))
    if not tables:
        raise ValueError("No observed property tables")
    return Mission(raw, raw[:header_end], version, payload, tuple(tables))


def read_mission(path):
    with Path(path).open("rb") as handle:
        if os.fstat(handle.fileno()).st_size > LIMIT:
            raise ValueError("Oversized mission input")
        raw = handle.read(LIMIT + 1)
    return parse(raw)


def healing_tables(mission):
    return [table for table in mission.tables if "EntPath" in table.fields
            and table.fields["EntPath"].string().lower().endswith("/healingpowder.ent")]


def audit(mission):
    for table in healing_tables(mission):
        if DURATION not in table.fields or DURATION_TYPE not in table.fields:
            raise ValueError("Missing explicit healing duration/type in observed item table")
    return {
        "file_bytes": len(mission.raw), "file_sha256": sha256(mission.raw),
        "world_version": mission.version, "header_hex": mission.header.hex(),
        "payload_bytes": len(mission.payload), "payload_sha256": sha256(mission.payload),
        "table_count": len(mission.tables), "zlib_complete_no_trailing_bytes": True,
        "healing_powder": [{"table_offset": table.offset,
                            "duration_offset": table.fields[DURATION].offset,
                            "duration": table.fields[DURATION].integer(),
                            "duration_type": table.fields[DURATION_TYPE].string(),
                            "table_sha256": sha256(mission.payload[table.offset:table.end])}
                           for table in healing_tables(mission)],
        "limits": "Observed serialization only; no runtime or gameplay acceptance.",
    }


def repaired_bytes(original, candidate):
    if sha256(original.raw) != ORIGINAL_SHA256:
        raise ValueError("Original SHA-256 does not match the pinned source")
    if sha256(candidate.raw) != MP01_SHA256:
        raise ValueError("Candidate SHA-256 does not match the pinned MP01")
    originals, candidates = healing_tables(original), healing_tables(candidate)
    if len(originals) != 4 or len(candidates) != 4:
        raise ValueError("Expected exactly four healing-powder instances in each mission")
    payload = bytearray(candidate.payload)
    changes = []
    for before, current in zip(originals, candidates):
        try:
            old_duration, duration = before.fields[DURATION], current.fields[DURATION]
            if old_duration.integer() != 36 or duration.integer() != 5:
                raise ValueError("Expected original 36 and candidate 5 durations")
            if (before.fields[DURATION_TYPE].string() != "Hours"
                    or current.fields[DURATION_TYPE].string() != "Hours"
                    or before.fields[DURATION_TYPE].raw != current.fields[DURATION_TYPE].raw
                    or before.fields[DURATION_TYPE].kind != current.fields[DURATION_TYPE].kind):
                raise ValueError("Expected unchanged explicit Hours duration type")
        except KeyError as error:
            raise ValueError("Missing explicit healing field") from error
        patched_properties = [(name, field.kind, old_duration.raw if name == DURATION else field.raw)
                              for name, field in current.fields.items()]
        if patched_properties != before.properties():
            raise ValueError("Other healing-powder properties differ from original")
        offset = duration.offset
        payload[offset:offset + 4] = old_duration.raw
        changes.append({"payload_offset": offset, "field_bytes": 4,
                        "before_hex": duration.raw.hex(), "after_hex": old_duration.raw.hex(),
                        "original_table_offset": before.offset, "candidate_table_offset": current.offset})
    changed_offsets = [i for i, (a, b) in enumerate(zip(candidate.payload, payload)) if a != b]
    expected_offsets = [change["payload_offset"] for change in changes]
    if len(payload) != len(candidate.payload) or changed_offsets != expected_offsets:
        raise ValueError("Payload change mask is not exactly the four expected bytes")
    raw = candidate.header + zlib.compress(payload, level=9)
    repaired = parse(raw)
    if repaired.payload != payload or repaired.header != candidate.header:
        raise ValueError("Recompressed mission validation failed")
    for before, after in zip(originals, healing_tables(repaired)):
        if before.properties() != after.properties():
            raise ValueError("Reparsed healing table differs from original")
    return raw, {
        "original": audit(original), "candidate": audit(candidate), "repaired": audit(repaired),
        "changes": changes, "payload_changed_byte_offsets": changed_offsets,
        "payload_changed_bytes": len(changed_offsets),
        "payload_length_preserved": True,
        "every_other_payload_byte_equal_to_mp01": True,
        "all_four_repaired_item_property_tables_equal_original": True,
        "unchanged_duration_type": "Hours",
        "compression": "zlib level 9; compressed bytes may change across the stream",
        "unresolved_preserved_from_mp01": ["21 gsid changes (including recruits)",
            "two explicit Voodoo Hours additions with unknown prior defaults",
            "other nested/unknown serialization changes and numeric bytes"],
        "runtime_acceptance": "NOT TESTED; no AI, trigger, ownership, combat or campaign claim",
    }


def _absolute_no_symlinks(path):
    path = Path(os.path.abspath(path))
    for component in (path, *path.parents):
        if component.is_symlink():
            raise ValueError(f"Symlink output path refused: {component}")
    return path


def write_new_output(output, raw, *, output_root=OUTPUT_ROOT):
    """Create exclusively within the work tree; never overwrite/truncate a file.

    output_root is injectable for offline tests/library callers. Immutable game
    and historical mission trees remain refused regardless of that parameter.
    """
    output, allowed = _absolute_no_symlinks(output), _absolute_no_symlinks(output_root)
    protected = [ROOT / "game", ROOT / "poc/brahmin-wood-01",
                 ROOT / "poc/brahmin-wood-mp01", ROOT / "poc/overnight-20261030/reference",
                 ROOT / "poc/overnight-20261030/evidence"]
    if any(output == root or root in output.parents for root in protected):
        raise ValueError("Immutable output tree refused")
    if output == allowed or allowed not in output.parents:
        raise ValueError("Output must be a new file under the allowed work tree")
    if os.path.lexists(output):
        raise ValueError("Existing output refused")
    output.parent.mkdir(parents=True, exist_ok=True)
    _absolute_no_symlinks(output)
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0)
    descriptor = os.open(output, flags, 0o644)
    try:
        with os.fdopen(descriptor, "wb") as handle:
            handle.write(raw)
            handle.flush()
            os.fsync(handle.fileno())
    except BaseException:
        # The exclusively created artifact is ours; never leave truncated output.
        output.unlink()
        raise
    return output


def repair(original_path, candidate_path, output, *, output_root=OUTPUT_ROOT):
    original, candidate = read_mission(original_path), read_mission(candidate_path)
    raw, evidence = repaired_bytes(original, candidate)
    target = _absolute_no_symlinks(output)
    if target in (Path(original_path).resolve(), Path(candidate_path).resolve()):
        raise ValueError("Input overwrite refused")
    # Verify inputs still match their pinned identities immediately before writing.
    if (read_mission(original_path).raw != original.raw
            or read_mission(candidate_path).raw != candidate.raw):
        raise ValueError("Input changed during repair")
    write_new_output(target, raw, output_root=output_root)
    if read_mission(target).raw != raw:
        raise ValueError("Written output verification failed")
    evidence["output_path"] = str(target)
    return evidence


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    audit_command = commands.add_parser("audit", help="Read-only world/property audit; JSON to stdout")
    audit_command.add_argument("mission", type=Path)
    fix = commands.add_parser("repair", help="Pinned MP01 four-duration repair to a NEW work-tree copy")
    fix.add_argument("--original", type=Path, required=True)
    fix.add_argument("--candidate", type=Path, required=True)
    fix.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        result = (audit(read_mission(args.mission)) if args.command == "audit"
                  else repair(args.original, args.candidate, args.output))
        print(json.dumps(result, indent=2, allow_nan=False))
    except (OSError, ValueError, UnicodeError, struct.error) as error:
        print(f"Mission preservation failed: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
