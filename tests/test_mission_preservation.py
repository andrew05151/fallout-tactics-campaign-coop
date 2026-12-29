"""Structural/refusal tests; deliberately no simulated gameplay acceptance."""

import contextlib
import io
from pathlib import Path
import struct
import tempfile
import unittest
from unittest.mock import patch
import zlib

from tools import mission_preservation as mp


def string(value):
    raw = value.encode()
    return struct.pack("<I", len(raw)) + raw


def table(duration=5, *, kind=3, hours="Hours", extra=0):
    fields = [("EntPath", 8, string("entities/items/Drugs/healingPowder.ent")),
              (mp.DURATION, kind, struct.pack("<i", duration)),
              (mp.DURATION_TYPE, 8, string(hours)), ("other", 3, struct.pack("<i", extra))]
    return mp.ESH + struct.pack("<I", len(fields)) + b"".join(
        string(name) + struct.pack("<II", field_kind, len(raw)) + raw
        for name, field_kind, raw in fields)


def mission(payload):
    return b"<world>\0" + b"70\0" + struct.pack("<II", len(payload), len(payload)) + zlib.compress(payload)


class ParserTests(unittest.TestCase):
    def test_observed_schema_offsets(self):
        loaded = mp.parse(mission(b"prefix" + table() + b"tail"))
        field = mp.healing_tables(loaded)[0].fields[mp.DURATION]
        self.assertEqual(field.integer(), 5)
        self.assertEqual(loaded.payload[field.offset:field.offset + 4], struct.pack("<i", 5))
        self.assertEqual(mp.audit(loaded)["healing_powder"][0]["duration_type"], "Hours")

    def test_malformed_headers_and_streams(self):
        valid = mission(table())
        header_end = 19
        bad = [b"", b"<world>\0" + b"x\0" + b"\0" * 8,
               b"<world>\0" + b"12345678", valid[:12], valid[:-1], valid + b"trailing",
               valid[:header_end] + b"bad zlib", valid[:header_end] + valid[header_end:] * 2,
               b"<world>\0" + b"70\0" + struct.pack("<II", 1, 2) + valid[header_end:],
               b"<world>\0" + b"70\0" + struct.pack("<II", mp.LIMIT + 1, mp.LIMIT + 1),
               mission(b"no property tables"), mission(mp.ESH + struct.pack("<I", 10001)),
               mission(b"<esh>\x002\0"), mission(table()[:-1])]
        for raw in bad:
            with self.subTest(raw_prefix=raw[:25]):
                with self.assertRaises(ValueError):
                    mp.parse(raw)

    def test_bounded_decompression(self):
        raw = mission(table() + b"a" * 4096)
        # Advertise a small payload so decompression must enforce its own limit.
        raw = raw[:11] + struct.pack("<II", 64, 64) + raw[19:]
        with patch.object(mp, "LIMIT", 1024):
            with self.assertRaises(ValueError):
                mp.parse(raw)

    def test_bounded_file_read(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "oversized.mis"
            path.write_bytes(b"x" * 128)
            with patch.object(mp, "LIMIT", 64):
                with self.assertRaises(ValueError):
                    mp.read_mission(path)


class RepairLogicTests(unittest.TestCase):
    def run_fixture(self, original_payload, candidate_payload):
        original, candidate = mp.parse(mission(original_payload)), mp.parse(mission(candidate_payload))
        with patch.object(mp, "ORIGINAL_SHA256", mp.sha256(original.raw)), patch.object(
                mp, "MP01_SHA256", mp.sha256(candidate.raw)):
            return mp.repaired_bytes(original, candidate)

    def test_four_byte_mask_and_whole_tables(self):
        raw, evidence = self.run_fixture(table(36) * 4, table() * 4)
        self.assertEqual(mp.parse(raw).payload, table(36) * 4)
        self.assertEqual(evidence["payload_changed_bytes"], 4)
        self.assertTrue(evidence["all_four_repaired_item_property_tables_equal_original"])

    def test_wrong_count_values_types_and_other_properties_refused(self):
        cases = [(table(36) * 4, table() * 3), (table(35) * 4, table() * 4),
                 (table(36) * 4, table(6) * 4), (table(36) * 4, table(kind=4) * 4),
                 (table(36) * 4, table(hours="Minutes") * 4),
                 (table(36) * 4, table(extra=1) * 4)]
        for original, candidate in cases:
            with self.subTest(candidate_sha=mp.sha256(candidate)):
                with self.assertRaises(ValueError):
                    self.run_fixture(original, candidate)

    def test_wrong_source_and_candidate_hashes_refused(self):
        original, candidate = mp.parse(mission(table(36) * 4)), mp.parse(mission(table() * 4))
        with self.assertRaisesRegex(ValueError, "Original SHA"):
            mp.repaired_bytes(original, candidate)
        with patch.object(mp, "ORIGINAL_SHA256", mp.sha256(original.raw)):
            with self.assertRaisesRegex(ValueError, "Candidate SHA"):
                mp.repaired_bytes(original, candidate)


class OutputTests(unittest.TestCase):
    def test_existing_file_never_truncated_and_outside_root_refused(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder) / "work"
            root.mkdir()
            existing = root / "existing.mis"
            existing.write_bytes(b"preserve")
            with self.assertRaises(ValueError):
                mp.write_new_output(existing, b"replace", output_root=root)
            self.assertEqual(existing.read_bytes(), b"preserve")
            with self.assertRaises(ValueError):
                mp.write_new_output(root / "../escape.mis", b"x", output_root=root)
            self.assertFalse((root.parent / "escape.mis").exists())

    def test_immutable_trees_even_with_override(self):
        for name in ("game/app/new.mis", "poc/brahmin-wood-mp01/reference/new.mis",
                     "poc/brahmin-wood-01/app/new.mis", "poc/overnight-20261030/evidence/new.mis"):
            with self.subTest(name=name):
                with self.assertRaisesRegex(ValueError, "Immutable"):
                    mp.write_new_output(mp.ROOT / name, b"x", output_root=mp.ROOT)

    def test_symlink_final_parent_and_dangling_refusals(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder) / "work"
            root.mkdir()
            target = Path(folder) / "unchanged"
            target.write_bytes(b"keep")
            final = root / "final.mis"
            final.symlink_to(target)
            parent = root / "link"
            parent.symlink_to(Path(folder), target_is_directory=True)
            dangling = root / "dangling.mis"
            dangling.symlink_to(root / "missing")
            for path in (final, parent / "new.mis", dangling):
                with self.assertRaisesRegex(ValueError, "Symlink"):
                    mp.write_new_output(path, b"x", output_root=root)
            self.assertEqual(target.read_bytes(), b"keep")

    def test_partial_failed_write_removed(self):
        with tempfile.TemporaryDirectory() as folder:
            output = Path(folder) / "new.mis"
            with patch.object(mp.os, "fsync", side_effect=OSError("simulated disk failure")):
                with self.assertRaises(OSError):
                    mp.write_new_output(output, b"x", output_root=Path(folder))
            self.assertFalse(output.exists())


ORIGINAL = mp.ROOT / "game/app/core/campaigns/missions/core/mission01.mis"
CANDIDATE = mp.ROOT / "poc/brahmin-wood-mp01/reference/MP01-two-team-spawns.mis"


@unittest.skipUnless(ORIGINAL.is_file() and CANDIDATE.is_file(),
                     "ACTUAL-DATA INTEGRATION SKIPPED: original/MP01 mission fixtures absent")
class ActualDataTests(unittest.TestCase):
    def test_actual_data_repair_exact_mask_and_source_preservation(self):
        original_bytes, candidate_bytes = ORIGINAL.read_bytes(), CANDIDATE.read_bytes()
        original_stat, candidate_stat = ORIGINAL.stat(), CANDIDATE.stat()
        self.assertEqual(mp.sha256(original_bytes), mp.ORIGINAL_SHA256)
        self.assertEqual(mp.sha256(candidate_bytes), mp.MP01_SHA256)
        with tempfile.TemporaryDirectory() as folder:
            output = Path(folder) / "repaired.mis"
            evidence = mp.repair(ORIGINAL, CANDIDATE, output, output_root=Path(folder))
            repaired = mp.read_mission(output)
            candidate, original = mp.parse(candidate_bytes), mp.parse(original_bytes)
            differences = [i for i, (a, b) in enumerate(zip(candidate.payload, repaired.payload)) if a != b]
            self.assertEqual(differences, evidence["payload_changed_byte_offsets"])
            self.assertEqual(len(differences), 4)
            self.assertEqual(len(candidate.payload), len(repaired.payload))
            self.assertEqual(candidate.header, repaired.header)
            for before, after in zip(mp.healing_tables(original), mp.healing_tables(repaired)):
                self.assertEqual(before.properties(), after.properties())
            with self.assertRaises(ValueError):
                mp.repair(ORIGINAL, CANDIDATE, output, output_root=Path(folder))
        self.assertEqual(ORIGINAL.read_bytes(), original_bytes)
        self.assertEqual(CANDIDATE.read_bytes(), candidate_bytes)
        self.assertEqual(ORIGINAL.stat().st_mtime_ns, original_stat.st_mtime_ns)
        self.assertEqual(CANDIDATE.stat().st_mtime_ns, candidate_stat.st_mtime_ns)

    def test_actual_audit_cli(self):
        stdout = io.StringIO()
        with contextlib.redirect_stdout(stdout):
            self.assertEqual(mp.main(["audit", str(CANDIDATE)]), 0)
        self.assertIn(mp.MP01_SHA256, stdout.getvalue())


if __name__ == "__main__":
    unittest.main()
