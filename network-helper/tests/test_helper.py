import ctypes as c
import io
import logging
from pathlib import Path
import socket
import tempfile
import threading
import time
import unittest
from unittest.mock import Mock, patch
import zipfile

import network_helper as nh
from diagnostics import Diagnostics, decode, encode

LOG = logging.getLogger("tests")
LOG.addHandler(logging.NullHandler())
P = nh.Port(55000, "TCP")
Q = nh.Port(55001, "UDP")


class FakeGateway:
    lan = "192.168.1.25"

    def __init__(self):
        self.entries, self.adds, self.deletes = {}, [], []
        self.failure = None
        self.read_error = False
        self.permanent = False
        self.lost_reply = False
        self.clock = 0
        self.expiries = {}

    def get(self, port):
        if self.read_error:
            raise nh.RouterError("Read", -1)
        if port in self.expiries and self.expiries[port] <= self.clock:
            self.entries.pop(port, None)
        entry = self.entries.get(port)
        if entry and entry.lease and port in self.expiries:
            return nh.Mapping(entry.client, entry.internal, entry.description,
                              entry.enabled, int(self.expiries[port] - self.clock))
        return entry

    def add(self, port, lan, description, lease):
        self.adds.append((port, lease))
        if self.failure == port:
            raise nh.RouterError(f"Create {port}", 728)
        if self.permanent and lease:
            raise nh.RouterError("Create", 725)
        self.entries[port] = nh.Mapping(lan, port.number, description, True, lease)
        if lease:
            self.expiries[port] = self.clock + lease
        if self.lost_reply:
            raise nh.RouterError("Reply lost", -3)

    def delete(self, port):
        self.deletes.append(port)
        self.entries.pop(port, None)


class MappingTests(unittest.TestCase):
    def setUp(self):
        self.g = FakeGateway()
        self.stop = threading.Event()
        self.m = nh.Mappings(self.g, self.stop, LOG, lease=120, clock=lambda: self.g.clock)
        self.m.SETUP_READ_GAP = 0
        self.m.SETUP_SETTLE = 0
        self.m.SETUP_BACKOFF = (0, 0)

    def unrelated(self, port=P):
        return nh.Mapping(self.g.lan, port.number, "another-app", True, 0)

    def test_create_verify_cleanup(self):
        self.m.create([P, Q])
        self.assertEqual(len(self.g.entries), 2)
        self.assertEqual(self.m.cleanup(), [])
        self.assertEqual(self.g.entries, {})
        self.assertEqual(set(self.g.deletes), {P, Q})

    def test_documented_profiles(self):
        host, join = nh.profile("host"), nh.profile("join")
        self.assertEqual(len(host), 203)
        self.assertEqual(len(join), 202)
        self.assertIn(nh.Port(47624, "TCP"), host)
        self.assertNotIn(nh.Port(47624, "TCP"), join)
        for protocol in ("TCP", "UDP"):
            self.assertTrue(all(nh.Port(p, protocol) in join for p in range(2300, 2401)))

    def test_standard_profile_is_reduced_and_measured(self):
        host, join = nh.profile("host", "standard"), nh.profile("join", "standard")
        self.assertEqual(len(host), 9)
        self.assertEqual(len(join), 4)
        self.assertEqual(sorted(p.number for p in host if p.protocol == "TCP"), [2300, 2301, 2302, 2303, 47624])
        self.assertEqual(sorted(p.number for p in host if p.protocol == "UDP"), [2350, 2351, 2352, 2353])
        self.assertEqual(set(join), {nh.Port(p, "TCP") for p in range(2300, 2304)})
        # Evidence (docs/PORT_RESEARCH.md): the minimum observed set is covered by the standard profile.
        measured_host = {nh.Port(47624, "TCP"), nh.Port(2300, "TCP"), nh.Port(2350, "UDP")}
        self.assertTrue(measured_host <= set(host))
        self.assertTrue({nh.Port(2300, "TCP")} <= set(join))
        # The historical 2300-2310 example would have missed the measured UDP data port.
        self.assertNotIn(nh.Port(2350, "UDP"), {nh.Port(p, "UDP") for p in range(2300, 2311)})
        self.assertEqual(nh.DEFAULT_PROFILE, "standard")
        self.assertEqual(len(nh.profile("host")), 203)  # documented remains the unchanged fallback
        with self.assertRaises(nh.HelperError):
            nh.profile("host", "tiny")

    def test_full_profile(self):
        self.m.lease = 3600
        ports = nh.profile("host")
        self.m.create(ports)
        self.assertEqual(len(self.m.owned), 203)
        self.assertFalse(self.m.cleanup())
        self.assertFalse(self.g.entries)

    def test_conflicts_prevent_all_writes(self):
        self.g.entries[Q] = self.unrelated(Q)
        with self.assertRaisesRegex(nh.HelperError, "Existing mappings"):
            self.m.create([P, Q])
        self.assertEqual(self.g.adds, [])
        self.m.cleanup()
        self.assertEqual(self.g.entries[Q].description, "another-app")

    def test_same_target_other_description_still_conflicts(self):
        self.g.entries[P] = self.unrelated()
        with self.assertRaises(nh.HelperError):
            self.m.create([P])
        self.assertEqual(self.g.deletes, [])

    def test_partial_failure_rolls_back_owned_only(self):
        self.g.entries[nh.Port(55555, "TCP")] = self.unrelated()
        self.g.failure = Q
        with self.assertRaisesRegex(nh.RouterError, "full"):
            self.m.create([P, Q])
        self.assertFalse(self.m.cleanup())
        self.assertNotIn(P, self.g.entries)
        self.assertEqual(len(self.g.entries), 1)

    def test_read_error_is_not_absence(self):
        self.g.read_error = True
        with self.assertRaises(nh.RouterError):
            self.m.create([P])
        self.assertEqual(self.g.adds, [])

    def test_mapping_appearing_after_preflight_is_preserved(self):
        original = self.g.get
        calls = 0
        def get(port):
            nonlocal calls
            calls += 1
            if calls == 2:
                self.g.entries[P] = self.unrelated()
            return original(port)
        self.g.get = get
        with self.assertRaisesRegex(nh.HelperError, "appeared"):
            self.m.create([P])
        self.assertFalse(self.m.cleanup())
        self.assertEqual(self.g.adds, [])
        self.assertEqual(self.g.deletes, [])

    def test_lost_add_reply_is_cleaned(self):
        self.g.lost_reply = True
        with self.assertRaises(nh.RouterError):
            self.m.create([P])
        self.assertIn(P, self.g.entries)
        self.assertFalse(self.m.cleanup())
        self.assertNotIn(P, self.g.entries)

    def test_readback_wrong_target_fails_without_deletion(self):
        original = self.g.add
        def changed(*args):
            original(*args)
            self.g.entries[P] = nh.Mapping("192.168.1.99", P.number, "other", True, 120)
        self.g.add = changed
        with self.assertRaisesRegex(nh.HelperError, "verification"):
            self.m.create([P])
        self.m.cleanup()
        self.assertEqual(self.g.deletes, [])

    def test_disabled_readback_fails_and_is_cleaned(self):
        original = self.g.add
        def disabled(*args):
            original(*args)
            e = self.g.entries[P]
            self.g.entries[P] = nh.Mapping(e.client, e.internal, e.description, False, e.lease)
        self.g.add = disabled
        with self.assertRaises(nh.HelperError):
            self.m.create([P])
        self.assertFalse(self.m.cleanup())
        self.assertFalse(self.g.entries)

    def test_renewal_uses_actual_remaining_lease(self):
        self.m.create([P])
        self.g.clock = 20
        self.m.tick()
        self.assertEqual(len(self.g.adds), 1)
        self.g.clock = 60
        self.m.tick()
        self.assertEqual(len(self.g.adds), 2)
        self.assertEqual(self.g.get(P).lease, 120)

    def test_short_router_lease(self):
        original = self.g.add
        self.g.add = lambda p, lan, tag, lease: original(p, lan, tag, min(lease, 10))
        self.m.create([P])
        self.g.clock = 5
        self.m.tick()
        self.assertEqual(len(self.g.adds), 2)

    def test_expired_lease_does_not_recreate(self):
        self.m.create([P])
        self.g.clock = 121
        with self.assertRaisesRegex(nh.HelperError, "expired"):
            self.m.tick()
        self.assertEqual(len(self.g.adds), 1)

    def test_lost_mapping_error_reports_age_and_last_lease(self):
        self.m.create([P])
        self.g.clock = 60
        self.m.tick()
        self.g.entries.pop(P)
        self.g.clock = 100
        self.m.next_check[P] = 0
        with self.assertRaisesRegex(nh.HelperError, r"mapping lost.*100s old.*router last reported 60s remaining 40s ago") as caught:
            self.m.tick()
        self.assertIn("requested a 120s lease", str(caught.exception))

    def test_router_shortening_a_lease_is_logged_once(self):
        self.m.create([P])
        self.g.expiries[P] = 1000        # the router silently ends the mapping far earlier than the helper expects
        self.m.expires_at[P] = 100000
        self.g.clock = 10
        self.m.tick()
        self.m.next_check[P] = 0
        self.m.tick()
        self.assertEqual(self.m.shortened, {P})
        self.g.clock = 20
        self.m.next_check[P] = 0
        self.m.tick()
        self.assertEqual(self.m.shortened, {P})        # reported once, not on every read

    def test_evidence_snapshot_logs_router_facts_and_readbacks_through_the_paced_tick(self):
        records = []
        handler = logging.Handler()
        handler.emit = lambda record: records.append(record.getMessage())
        log = logging.getLogger("tests.evidence")
        log.setLevel(logging.INFO)
        log.addHandler(handler)
        self.addCleanup(log.removeHandler, handler)
        m = nh.Mappings(self.g, self.stop, log, lease=120, clock=lambda: self.g.clock)
        m.SETUP_READ_GAP = m.SETUP_SETTLE = 0
        m.SETUP_BACKOFF = (0, 0)
        m.create([P, Q])
        self.g.url = "http://192.168.1.1:5000/rootDesc.xml"
        self.g.wan = "203.0.113.9"
        self.g.public_ip = lambda: "203.0.113.10"
        self.g.clock = 30
        m.evidence_begin(self.g, {"kind": "lost"})
        text = "\n".join(records)
        self.assertIn("EVIDENCE router at reachability lost: WAN now 203.0.113.10 (at start 203.0.113.9)", text)
        self.assertIn("2 mappings owned", text)
        self.assertEqual(m.evidence_ports, {P, Q})
        for _ in range(2):                                   # one port per tick, paced
            m.next_io = 0
            m.tick()
        text = "\n".join(records)
        self.assertIn(f"EVIDENCE readback {P}: present for {self.g.lan}, lease 90s remaining, mapping 30s old", text)
        self.assertIn(f"EVIDENCE readback {Q}:", text)
        self.assertEqual(m.evidence_ports, set())
        m.next_io = 0
        m.next_check[P] = 0
        before = len(records)
        m.tick()                                              # a later ordinary read is not evidence
        self.assertFalse([r for r in records[before:] if "EVIDENCE readback" in r])

    def test_evidence_snapshot_records_a_failed_router_read_instead_of_hiding_it(self):
        records = []
        handler = logging.Handler()
        handler.emit = lambda record: records.append(record.getMessage())
        log = logging.getLogger("tests.evidence2")
        log.setLevel(logging.INFO)
        log.addHandler(handler)
        self.addCleanup(log.removeHandler, handler)
        m = nh.Mappings(self.g, self.stop, log, lease=120, clock=lambda: self.g.clock)
        def broken():
            raise nh.RouterError("Read WAN IP", -1)
        self.g.public_ip = broken
        m.evidence_begin(self.g, {"kind": "recovered"})
        self.assertIn("WAN now unavailable", "\n".join(records))

    def test_replacement_is_never_renewed_or_deleted(self):
        self.m.create([P])
        self.g.entries[P] = self.unrelated()
        self.g.clock = 60
        with self.assertRaises(nh.HelperError):
            self.m.tick()
        self.m.cleanup()
        self.assertEqual(self.g.deletes, [])
        self.assertEqual(len(self.g.adds), 1)

    def test_permanent_default_is_rejected(self):
        self.g.permanent = True
        with self.assertRaisesRegex(nh.RouterError, "permanent"):
            self.m.create([P])
        self.assertFalse(self.m.cleanup())

    def test_permanent_explicit_compatibility(self):
        self.g.permanent = True
        self.m.allow_permanent = True
        self.m.create([P])
        self.assertEqual(self.g.entries[P].lease, 0)
        self.g.clock = 20
        self.m.tick()
        self.assertEqual(self.g.adds, [(P, 120), (P, 0)])
        self.assertFalse(self.m.cleanup())

    def test_silent_permanent_rejected(self):
        original = self.g.add
        self.g.add = lambda p, lan, tag, lease: original(p, lan, tag, 0)
        with self.assertRaisesRegex(nh.HelperError, "permanent lease"):
            self.m.create([P])
        self.assertFalse(self.m.cleanup())

    def test_interruption_during_add(self):
        original = self.g.add
        def interrupted(*args):
            original(*args)
            self.stop.set()
        self.g.add = interrupted
        with self.assertRaisesRegex(nh.HelperError, "Interrupted"):
            self.m.create([P, Q])
        self.assertFalse(self.m.cleanup())
        self.assertFalse(self.g.entries)

    def test_exception_interrupt_still_tracks_attempt(self):
        original = self.g.add
        def interrupted(*args):
            original(*args)
            raise KeyboardInterrupt
        self.g.add = interrupted
        with self.assertRaises(KeyboardInterrupt):
            self.m.create([P])
        self.assertFalse(self.m.cleanup())
        self.assertFalse(self.g.entries)

    def test_failed_cleanup_continues_and_reports(self):
        self.m.create([P, Q])
        original = self.g.delete
        def fail(port):
            if port == P:
                raise nh.RouterError("Delete", -3)
            original(port)
        self.g.delete = fail
        self.assertTrue(any(str(P) in problem for problem in self.m.cleanup()))
        self.assertIn(P, self.g.entries)
        self.assertNotIn(Q, self.g.entries)

    def test_cleanup_read_failure_never_deletes(self):
        self.m.create([P])
        self.g.read_error = True
        self.assertTrue(self.m.cleanup())
        self.assertEqual(self.g.deletes, [])

    def test_deleted_rule_must_read_back_absent(self):
        self.m.create([P])
        self.g.delete = lambda port: None
        self.assertTrue(self.m.cleanup())

    def test_crash_finite_lease_expires_without_cleanup(self):
        self.m.create([P])
        self.g.clock = 121
        self.assertIsNone(self.g.get(P))
        self.assertEqual(self.g.deletes, [])

    def test_tick_is_paced_single_read_not_full_sweep(self):
        self.m.lease = 3600
        self.m.create([P, Q])
        self.g.clock = 121
        with patch.object(self.g, "get", wraps=self.g.get) as get:
            self.m.tick()
            self.assertEqual(get.call_count, 1)
            self.m.tick()
            self.assertEqual(get.call_count, 1)
            self.g.clock += .5
            self.m.tick()
            self.assertEqual(get.call_count, 2)
        self.assertEqual(len(self.g.adds), 2)

    def test_stopped_tick_makes_no_requests(self):
        self.m.create([P])
        self.g.clock = 60
        self.stop.set()
        with patch.object(self.g, "get", wraps=self.g.get) as get:
            self.m.tick()
            get.assert_not_called()

    def test_transient_router_error_recovers_without_teardown(self):
        self.m.create([P])
        self.g.clock = 60
        self.g.read_error = True
        self.m.tick()
        self.assertIn(P, self.g.entries)
        self.assertEqual(self.m.transient_errors, 1)
        self.assertIn("DEGRADED", self.m.notices[0])
        self.g.read_error = False
        self.g.clock = 65
        self.m.tick()
        self.assertFalse(self.m.failures)
        self.assertIn("recovered", self.m.notices[-1])

    def test_persistent_error_is_bounded(self):
        self.m.lease = 3600
        self.m.create([P])
        self.g.read_error = True
        self.g.clock = 120
        self.m.tick()
        self.g.clock = 181
        with self.assertRaisesRegex(nh.HelperError, "persisted"):
            self.m.tick()

    def test_normal_cleanup_has_no_25_second_profile_cutoff(self):
        self.m.lease = 3600
        ports = nh.profile("host") + [nh.Port(47625, "TCP"), nh.Port(47625, "UDP")]
        self.m.create(ports)
        get, delete = self.g.get, self.g.delete
        def slow_get(port):
            self.g.clock += .1
            return get(port)
        def slow_delete(port):
            self.g.clock += .1
            return delete(port)
        self.g.get, self.g.delete = slow_get, slow_delete
        self.assertFalse(self.m.cleanup())
        self.assertGreater(self.g.clock, 60)
        self.assertEqual(len(self.g.deletes), 205)
        self.assertFalse(self.g.entries)

    def test_shutdown_budget_reports_exact_unchecked_ports(self):
        self.m.create([P, Q])
        abort = threading.Event()
        abort.set()
        problems = self.m.cleanup(budget=3, abort=abort)
        self.assertTrue(any(str(P) in item and str(Q) in item for item in problems))
        self.assertEqual(self.g.deletes, [])

    def test_short_lease_full_profile_is_explicitly_refused(self):
        with self.assertRaisesRegex(nh.HelperError, "too short"):
            self.m.create(nh.profile("host"))
        self.assertFalse(self.m.cleanup())
        self.assertFalse(self.g.entries)


class NativeAdapterTests(unittest.TestCase):
    def stub(self):
        lib = Mock()
        lib.nh_discover.return_value = 1
        lib.nh_lan.return_value = b"192.168.1.25"
        lib.nh_url.return_value = b"http://192.168.1.1/control"
        def wan(handle, output):
            output.value = b"8.8.4.4"
            return 0
        lib.nh_wan.side_effect = wan
        return lib

    def test_discovery_success(self):
        lib = self.stub()
        with patch.object(nh.c, "CDLL", return_value=lib), patch.object(nh, "valid_lan", return_value="192.168.1.25"):
            g = nh.Gateway()
            self.assertEqual(g.lan, "192.168.1.25")
            self.assertEqual(g.wan, "8.8.4.4")
            g.close()
            lib.nh_close.assert_called_once()

    def test_discovery_failure(self):
        lib = self.stub()
        lib.nh_discover.return_value = None
        with patch.object(nh.c, "CDLL", return_value=lib), self.assertRaisesRegex(nh.HelperError, "No connected UPnP"):
            nh.Gateway()

    def test_native_error_preserved_and_only_714_absent(self):
        lib = self.stub()
        with patch.object(nh.c, "CDLL", return_value=lib), patch.object(nh, "valid_lan", return_value="192.168.1.25"):
            g = nh.Gateway()
            lib.nh_get.return_value = 714
            self.assertIsNone(g.get(P))
            for error in (-1, -3, 501, 606):
                lib.nh_get.return_value = error
                with self.assertRaises(nh.RouterError):
                    g.get(P)
            g.close()

    def test_invalid_lan_closes_native_handle(self):
        lib = self.stub()
        with patch.object(nh.c, "CDLL", return_value=lib), patch.object(nh, "valid_lan", side_effect=nh.HelperError("bad LAN")):
            with self.assertRaises(nh.HelperError):
                nh.Gateway()
            lib.nh_close.assert_called_once()


class AddressAndLogTests(unittest.TestCase):
    def test_real_route_address(self):
        self.assertEqual(nh.valid_lan("192.168.1.25", "http://192.168.1.1/", "192.168.1.25"), "192.168.1.25")

    def test_loopback_virtual_or_wrong_address_rejected(self):
        for address in ("127.0.0.1", "0.0.0.0", "169.254.1.2", "224.0.0.1", "192.168.122.1", "::1"):
            with self.subTest(address=address), self.assertRaises(nh.HelperError):
                nh.valid_lan(address, "http://192.168.1.1/", "192.168.1.25")

    def test_upstream_nat_warning(self):
        for address in ("10.0.0.1", "192.168.1.1", "100.64.5.1", "0.0.0.0", "bad"):
            self.assertIsNotNone(nh.wan_warning(address))
        self.assertIsNone(nh.wan_warning("8.8.4.4"))

    def test_export_only_session_and_rotation_no_overwrite(self):
        with tempfile.TemporaryDirectory() as directory:
            base = Path(directory)
            path = base / "session.log"
            path.write_text("timestamp this session")
            Path(str(path) + ".1").write_text("rotated")
            (base / "unrelated.log").write_text("unrelated")
            target = base / "support.zip"
            nh.export_log(path, target)
            with zipfile.ZipFile(target) as archive:
                self.assertEqual(set(archive.namelist()), {"session.log", "session.log.1"})
            with self.assertRaises(FileExistsError):
                nh.export_log(path, target)

    def test_failed_archive_write_removes_own_partial_file(self):
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory) / "partial.zip"
            actual_open = open
            class BrokenWriter:
                def __init__(self, file): self.file = file
                def fileno(self): return self.file.fileno()
                def __enter__(self): return self
                def __exit__(self, *_): self.file.close()
                def write(self, data):
                    self.file.write(data[:5])
                    self.file.flush()
                    raise OSError("simulated full destination")
            def broken_open(*args, **kwargs):
                return BrokenWriter(actual_open(*args, **kwargs))
            with patch.object(nh, "open", side_effect=broken_open, create=True):
                with self.assertRaisesRegex(OSError, "full destination"):
                    nh.write_log_archive(target, b"archive data")
            self.assertFalse(target.exists())
            target.write_bytes(b"unrelated existing data")
            with self.assertRaises(FileExistsError):
                nh.write_log_archive(target, b"new archive")
            self.assertEqual(target.read_bytes(), b"unrelated existing data")

    def test_main_partial_failure_runs_cleanup_and_never_prints_active(self):
        g = FakeGateway()
        g.url, g.wan = "http://192.168.1.1/control", "8.8.4.4"
        g.failure = nh.Port(2300, "TCP")
        g.close = Mock()
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "session.log"
            path.write_text("")
            with patch.object(nh, "Gateway", return_value=g), \
                 patch.object(nh, "session_logger", return_value=(LOG, path)), \
                 patch.object(nh, "firewall_status", return_value="Firewall unverified"), \
                 patch("diagnostics.Diagnostics"), patch("sys.stdout", new_callable=io.StringIO) as out, \
                 patch("sys.stderr", new_callable=io.StringIO):
                self.assertEqual(nh.main(["host", "--duration", "1"]), 1)
                self.assertNotIn("UPnP mappings: ACTIVE", out.getvalue())
                self.assertIn("Cleanup complete", out.getvalue())
            self.assertFalse(g.entries)
            self.assertIn(nh.Port(47624, "TCP"), g.deletes)
            g.close.assert_called_once()


class DiagnosticTests(unittest.TestCase):
    code = "abcdef123456"

    def test_invalid_untrusted_messages(self):
        nonce = "a" * 24
        self.assertIsNotNone(decode(encode("ping", self.code, nonce), self.code))
        for data in (b"{}", b"[]", b"null", b"x" * 513, b"\xff", b'{"v":1}',
                     encode("ping", "wrong", nonce), encode("ping", self.code, "short")):
            self.assertIsNone(decode(data, self.code))

    def peers(self):
        a = Diagnostics("127.0.0.1", self.code, LOG, port=0, interval=100, timeout=.15, samples=3)
        b = Diagnostics("127.0.0.1", self.code, LOG, port=0, interval=100, timeout=.15, samples=3)
        a.peer_port, b.peer_port = b.port, a.port
        # Start just servers; exercise each direction explicitly and deterministically.
        for endpoint in (a, b):
            for worker in (endpoint.tcp_server, endpoint.udp_server):
                thread = threading.Thread(target=worker, daemon=True)
                thread.start()
                endpoint.threads.append(thread)
        self.addCleanup(a.close)
        self.addCleanup(b.close)
        return a, b

    def test_reachability_transitions_are_recorded_once_and_the_first_probe_is_only_a_baseline(self):
        d = Diagnostics("127.0.0.1", self.code, LOG, port=0)
        self.addCleanup(d.close)
        self.assertIsNone(d.record_probe(False))                 # baseline, not a transition
        self.assertIsNone(d.record_probe(False))
        self.assertEqual(d.record_probe(True)["kind"], "recovered")
        self.assertIsNone(d.record_probe(True))
        self.assertEqual(d.record_probe(False)["kind"], "lost")
        self.assertEqual(d.consecutive_failures, 1)
        self.assertEqual([x["kind"] for x in d.drain_transitions()], ["recovered", "lost"])
        self.assertEqual(d.drain_transitions(), [])
        self.assertEqual(d.outbound, [2, 3])

    def test_facts_report_inbound_rejected_and_dropped_pings(self):
        a, b = self.peers()
        nonce = "b" * 24
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sender:
            sender.sendto(encode("ping", self.code, nonce), ("127.0.0.1", a.port))
        deadline = time.monotonic() + 2
        while a.inbound["UDP"][0] < 1 and time.monotonic() < deadline:
            time.sleep(0.02)
        self.assertEqual(a.inbound["UDP"][0], 1)
        a.peer = "198.51.100.7"                                   # a different pinned peer: further pings are rejected
        a.set_peer("127.0.0.1", "UDP")
        text = a.facts()
        self.assertIn("inbound valid pings TCP 0 (last never), UDP 1 (last", text)
        self.assertIn("pings from a non-pinned address 1 (last 127.0.0.1", text)
        self.assertIn("sockets open TCP=True UDP=True; pinned peer 198.51.100.7", text)
        for _ in range(25):                                       # the 20/s limiter drops the rest and counts them
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sender:
                sender.sendto(encode("ping", self.code, nonce), ("127.0.0.1", a.port))
        deadline = time.monotonic() + 3
        while a.udp_dropped < 1 and time.monotonic() < deadline:
            time.sleep(0.02)
        self.assertGreaterEqual(a.udp_dropped, 1)

    def test_real_local_tcp_udp_both_directions(self):
        a, b = self.peers()
        for local, remote in ((a, b), (b, a)):
            result = local.probe("127.0.0.1")
            self.assertEqual(result["tcp_received"], 3)
            self.assertEqual(result["udp_received"], 3)
            self.assertIsNotNone(result["tcp_median_ms"])
            self.assertIsNotNone(result["udp_median_ms"])
        self.assertEqual(a.received, {"TCP", "UDP"})
        self.assertEqual(b.received, {"TCP", "UDP"})

    def test_wrong_code_does_not_pair_or_succeed(self):
        a, b = self.peers()
        a.code = "123456abcdef"
        result = a.probe("127.0.0.1")
        self.assertEqual(result["tcp_received"], 0)
        self.assertEqual(result["udp_received"], 0)
        self.assertIsNone(b.peer)

    def test_peer_interruption_is_measured_as_loss(self):
        a, b = self.peers()
        b.close()
        result = a.probe("127.0.0.1")
        self.assertEqual(result["tcp_received"], 0)
        self.assertEqual(result["udp_received"], 0)

    def test_local_port_conflict(self):
        a, _ = self.peers()
        with self.assertRaises(OSError):
            Diagnostics("127.0.0.1", self.code, LOG, port=a.port)

    def test_unrelated_peer_rejected(self):
        a, _ = self.peers()
        a.peer = "192.0.2.1"
        self.assertFalse(a.set_peer("192.0.2.2", "TCP"))

    def test_transient_accept_error_does_not_kill_listener(self):
        a = Diagnostics("127.0.0.1", self.code, LOG, port=0)
        self.addCleanup(a.close)
        a.tcp.close()
        fake = Mock()
        fake.fileno.return_value = 1
        calls = 0
        def accept():
            nonlocal calls
            calls += 1
            if calls == 1:
                raise OSError("simulated connection reset")
            a.stop.set()
            raise OSError("stopped")
        fake.accept.side_effect = accept
        a.tcp = fake
        a.tcp_server()
        self.assertEqual(calls, 2)
        self.assertTrue(any("accept error" in m for m in a.messages()))

    def test_unexpected_worker_failure_is_visible(self):
        a = Diagnostics("127.0.0.1", self.code, LOG, port=0)
        self.addCleanup(a.close)
        def broken():
            raise RuntimeError("simulated worker failure")
        a.tcp_server = broken
        a.start()
        deadline = time.monotonic() + 1
        found = False
        while time.monotonic() < deadline and not found:
            found = any("worker broken FAILED" in m for m in a.messages())
            time.sleep(.01)
        self.assertTrue(found)


if __name__ == "__main__":
    unittest.main()
