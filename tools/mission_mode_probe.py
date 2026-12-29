#!/usr/bin/env python3
"""Experimental MP03 Custom-mode data builder, not a release installer.

Reconstruct pinned MP02 from the owner's original plus the tracked asset delta,
then change only the editor-isolated four-byte mission-mode field. No game code,
hooks, network behavior or other serialization is changed.
"""

import argparse
import json
from pathlib import Path
import struct
import sys
import zlib

if __package__:
    from . import mission_delta as delta
else:
    import mission_delta as delta

mission = delta.mission
MP02_FILE_SHA256 = delta.CANONICAL_SHA256
MP02_PAYLOAD_SHA256 = delta.TARGET_PAYLOAD_SHA256
MP03_FILE_SHA256 = "b0a32a00f03fa0a47d24f73235524b7b7ac2189ba301b4082e67b5a395d127ea"
MP03_PAYLOAD_SHA256 = "a2861e247fcaace0c42998c1c4fc9adb63493055e182066524431d6f9b280127"
DELTA_SHA256 = "62c06ed04a7f22958e9f32d044ad91fa2a004c50be7ebf383c478c82f920e340"
MODE_OFFSET = 172
MODE_BYTES = 4


def _stored_zlib(payload):
    output = bytearray(b"\x78\x01")
    for offset in range(0, len(payload), 65535):
        block = payload[offset:offset + 65535]
        output.append(int(offset + len(block) == len(payload)))
        output.extend(struct.pack("<HH", len(block), 65535 - len(block)))
        output.extend(block)
    output.extend(struct.pack(">I", zlib.adler32(payload) & 0xffffffff))
    return bytes(output)


def probe_bytes(mp02_raw):
    """Only this pinned observed mission supports the isolated mode offset."""
    if mission.sha256(mp02_raw) != MP02_FILE_SHA256:
        raise ValueError("Expected the pinned canonical MP02 file")
    original = mission.parse(mp02_raw)
    if (mission.sha256(original.payload) != MP02_PAYLOAD_SHA256
            or len(original.payload) != delta.TARGET_PAYLOAD_BYTES
            or original.header.hex() != delta.TARGET_HEADER_HEX):
        raise ValueError("MP02 payload/header identity mismatch")
    before = original.payload[MODE_OFFSET:MODE_OFFSET + MODE_BYTES]
    if before != struct.pack("<I", 2):
        raise ValueError("Observed MP02 mode field must be u32 2 (Assault)")
    payload = bytearray(original.payload)
    payload[MODE_OFFSET:MODE_OFFSET + MODE_BYTES] = struct.pack("<I", 0)
    changes = [index for index, (old, new) in enumerate(zip(original.payload, payload)) if old != new]
    if len(payload) != len(original.payload) or changes != [MODE_OFFSET]:
        raise ValueError("Mode-only payload byte mask failed")
    if mission.sha256(payload) != MP03_PAYLOAD_SHA256:
        raise ValueError("MP03 payload identity mismatch")
    raw = original.header + _stored_zlib(payload)
    if len(raw) != delta.CANONICAL_BYTES or mission.sha256(raw) != MP03_FILE_SHA256:
        raise ValueError("MP03 canonical file identity mismatch")
    reparsed = mission.parse(raw)
    if reparsed.payload != payload or reparsed.header != original.header:
        raise ValueError("MP03 stored-zlib round-trip failed")
    return raw, {
        "source_original_file_sha256": mission.ORIGINAL_SHA256,
        "tracked_delta_sha256": DELTA_SHA256,
        "mp02_file_sha256": MP02_FILE_SHA256,
        "mp02_payload_sha256": MP02_PAYLOAD_SHA256,
        "mp03_file_sha256": MP03_FILE_SHA256,
        "mp03_payload_sha256": MP03_PAYLOAD_SHA256,
        "file_bytes": len(raw), "payload_bytes": len(payload),
        "mode_field": {"payload_offset": MODE_OFFSET, "bytes": MODE_BYTES,
                       "before_u32": 2, "after_u32": 0,
                       "before_hex": before.hex(), "after_hex": payload[MODE_OFFSET:MODE_OFFSET + MODE_BYTES].hex()},
        "changed_payload_byte_offsets": changes,
        "all_other_payload_bytes_identical_mp02": True,
        "header_identical_mp02": True,
        "basis": "Official-editor Assault to Custom comparison isolated this field for the pinned mission; "
                 "the broadly reserialized editor output is not promoted.",
        "limits": "Experimental mode-only probe. No original AI/dialogue/balance, ownership, "
                  "campaign persistence, Windows installer or multiplayer acceptance implied.",
    }


def build(source_mission, delta_path, output, *, output_root=mission.OUTPUT_ROOT):
    source_path, recipe_path = delta.no_reparse(source_mission), delta.no_reparse(delta_path)
    source_raw = delta.bounded_read(source_path, mission.LIMIT)
    recipe = delta.bounded_read(recipe_path, delta.MAX_DELTA_BYTES)
    if mission.sha256(recipe) != DELTA_SHA256:
        raise ValueError("Expected the unchanged tracked MP02 delta recipe")
    mp02_raw = delta.reconstruct(source_raw, recipe)
    raw, report = probe_bytes(mp02_raw)
    if Path(output).suffix.lower() != ".mis":
        raise ValueError("Experimental output must be a new .mis file")
    if (delta.bounded_read(source_path, mission.LIMIT) != source_raw
            or delta.bounded_read(recipe_path, delta.MAX_DELTA_BYTES) != recipe):
        raise ValueError("Input changed during mode-probe build")
    result = mission.write_new_output(output, raw, output_root=output_root)
    if mission.read_mission(result).raw != raw:
        raise ValueError("Written MP03 read-back mismatch")
    report["output_path"] = str(result)
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-mission", type=Path, required=True,
                        help="Owner's matching original mission01.mis; read-only")
    parser.add_argument("--delta", type=Path, default=mission.ROOT / "packaging/mission.delta.json")
    parser.add_argument("--output", type=Path, required=True,
                        help="NEW .mis inside repository poc/overnight-20261030/work (no overwrite)")
    args = parser.parse_args(argv)
    try:
        print(json.dumps(build(args.source_mission, args.delta, args.output), indent=2))
    except (OSError, ValueError) as error:
        print(f"Mission mode probe refused: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
