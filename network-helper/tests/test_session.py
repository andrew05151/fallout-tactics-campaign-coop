import json
import logging
from pathlib import Path
import tempfile
import threading
import time
import unittest
from unittest.mock import Mock, patch
import zipfile

import network_helper as nh
import session as engine
from test_helper import FakeGateway


class FakeDiagnostics:
    instances = []

    def __init__(self, *args, **kwargs):
        self.sink = kwargs["event_sink"]
        self.port = kwargs["port"]
        self.peer_port = kwargs["peer_port"]
        self.closed = False
        self.instances.append(self)

    def start(self):
        pass

    def messages(self):
        return []

    def drain_rounds(self):
        return []

    def drain_transitions(self):
        return []

    def close(self):
        self.closed = True


class OptionTests(unittest.TestCase):
    def test_join_input_is_validated_before_networking(self):
        for values in ({"peer": "bad", "code": "abcdef123456"},
                       {"peer": "127.0.0.1", "code": "abcdef123456"},
                       {"peer": "8.8.4.4", "code": "wrong"}):
            with self.subTest(values=values), self.assertRaises(nh.HelperError):
                engine.Options(mode="join", **values).validate()
        engine.Options(mode="join", peer="8.8.4.4", code="abcdef123456").validate()

    def test_invalid_options(self):
        for options in (engine.Options(mode="unknown"), engine.Options(lease=0),
                        engine.Options(port_profile="partial"), engine.Options(interface="wrong"),
                        engine.Options(diagnostic_port=0), engine.Options(diagnostic_port=65536),
                        engine.Options(diagnostic_port=2300), engine.Options(diagnostic_port=47624)):
            with self.assertRaises(nh.HelperError):
                engine.NetworkSession(options)

    def test_event_buffer_is_bounded_and_retains_terminal_state(self):
        queue = engine.Events()
        for i in range(3000):
            queue.put({"kind": "log", "text": str(i)})
        queue.put({"kind": "finished"})
        events = queue.drain(3000)
        self.assertEqual(len(events), 2000)
        self.assertEqual(events[-1]["kind"], "finished")


class SessionTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.g = FakeGateway()
        self.g.url, self.g.wan = "http://192.168.1.1/control", "8.8.4.4"
        self.g.close = Mock()
        self.path = Path(self.temp.name) / "session.log"
        self.log = logging.getLogger("gui-test." + self.temp.name)
        self.log.setLevel(logging.INFO)
        self.log.addHandler(logging.FileHandler(self.path, encoding="utf-8"))
        self.gateway_patch = patch.object(engine, "Gateway", return_value=self.g)
        self.diag_patch = patch.object(engine, "Diagnostics", FakeDiagnostics)
        self.logger_patch = patch.object(engine, "session_logger", return_value=(self.log, self.path))
        self.firewall_patch = patch.object(engine, "firewall_status", return_value="Firewall not verified")
        self.gap_patch = patch.object(engine.Mappings, "SETUP_READ_GAP", 0)
        self.settle_patch = patch.object(engine.Mappings, "SETUP_SETTLE", 0)
        for item in (self.gateway_patch, self.diag_patch, self.logger_patch, self.firewall_patch,
                     self.gap_patch, self.settle_patch):
            item.start()
            self.addCleanup(item.stop)
        self.worker = engine.NetworkSession(engine.Options(port_profile="documented"))
        self.addCleanup(self.finish)
        self.events = []

    def finish(self):
        self.worker.cancel()
        if self.worker.thread:
            self.worker.thread.join(3)
        for handler in list(self.log.handlers):
            handler.close()
            self.log.removeHandler(handler)

    def wait_for(self, kind):
        deadline = time.monotonic() + 3
        while time.monotonic() < deadline:
            self.events.extend(self.worker.events.drain())
            found = [event for event in self.events if event["kind"] == kind]
            if found:
                return found[-1]
            time.sleep(.01)
        self.fail("Missing event: " + kind)

    def test_host_start_stop_all_205_mappings_and_private_pairing(self):
        self.worker.start()
        active = self.wait_for("active")
        self.assertEqual(active["count"], 205)
        self.assertEqual(len(self.g.entries), 205)
        self.worker.cancel()
        finished = self.wait_for("finished")
        self.assertTrue(finished["cleanup_ok"])
        self.assertFalse(finished["error"])
        self.assertEqual(len(self.g.deletes), 205)
        self.assertFalse(self.g.entries)
        self.assertNotIn(active["code"], self.path.read_text())
        self.assertNotIn(active["code"], " ".join(e.get("text", "") for e in self.events if e["kind"] == "log"))
        self.g.close.assert_called_once()

    def test_join_has_documented_204_mappings(self):
        self.worker = engine.NetworkSession(engine.Options(mode="join", peer="8.8.4.4", code="abcdef123456",
                                                            port_profile="documented"))
        self.worker.start()
        self.assertEqual(self.wait_for("active")["count"], 204)
        self.assertNotIn(nh.Port(47624, "TCP"), self.g.entries)
        self.worker.cancel()
        self.assertTrue(self.wait_for("finished")["cleanup_ok"])

    def test_default_profile_is_the_reduced_standard_set(self):
        self.assertEqual(engine.Options().port_profile, "standard")
        for mode, game, expected in (("host", 9, {nh.Port(47624, "TCP")}), ("join", 4, set())):
            with self.subTest(mode=mode):
                self.worker = engine.NetworkSession(engine.Options(mode=mode, peer="8.8.4.4", code="a" * 12))
                self.events = []
                self.worker.start()
                active = self.wait_for("active")
                self.assertEqual(active["count"], game + 2)  # plus TCP/UDP diagnostic port
                self.assertEqual(active["profile"], "standard")
                self.assertLessEqual(len(self.g.entries), 11)
                self.assertTrue(expected <= set(self.g.entries) or not expected)
                self.assertNotIn(nh.Port(2400, "TCP"), self.g.entries)
                self.assertNotIn(nh.Port(2300, "UDP"), self.g.entries)
                self.worker.cancel()
                finished = self.wait_for("finished")
                self.assertTrue(finished["cleanup_ok"])
                self.worker.thread.join(3)
                self.assertFalse(self.g.entries)
                self.assertEqual(len(self.g.deletes), game + 2)
                self.g.deletes.clear()

    def test_alternate_diagnostic_port_is_mapped_and_cleaned(self):
        for mode in ("host", "join"):
            with self.subTest(mode=mode):
                self.worker = engine.NetworkSession(engine.Options(mode=mode, peer="8.8.4.4", code="a" * 12,
                    port_profile="diagnostics-only", diagnostic_port=54321))
                self.events = []
                self.worker.start()
                self.assertEqual(self.wait_for("active")["count"], 2)
                self.assertEqual(set(self.g.entries), {nh.Port(54321, "TCP"), nh.Port(54321, "UDP")})
                self.assertEqual((FakeDiagnostics.instances[-1].port, FakeDiagnostics.instances[-1].peer_port),
                                 (54321, 54321))
                self.worker.cancel()
                self.assertTrue(self.wait_for("finished")["cleanup_ok"])
                self.worker.thread.join(3)
                self.assertFalse(self.g.entries)

    def test_join_permanent_then_next_lookup_error_recovers_full_profile(self):
        self.worker = engine.NetworkSession(engine.Options(mode="join", peer="8.8.4.4", code="abcdef123456",
                                                            allow_permanent=True, port_profile="documented"))
        self.g.permanent = True
        original = self.g.get
        failed = False
        def get(port):
            nonlocal failed
            if port == nh.Port(2301, "TCP") and nh.Port(2300, "TCP") in self.g.entries and not failed:
                failed = True
                raise nh.RouterError("Read TCP 2301", -1)
            return original(port)
        self.g.get = get
        self.worker.start()
        self.assertEqual(self.wait_for("active")["count"], 204)
        self.assertTrue(failed)
        self.worker.cancel()
        self.assertTrue(self.wait_for("finished")["cleanup_ok"])
        self.assertEqual(len(self.g.deletes), 204)

    def test_partial_failure_never_becomes_active_and_rolls_back(self):
        self.g.failure = nh.Port(2300, "TCP")
        self.worker.start()
        finished = self.wait_for("finished")
        self.assertTrue(finished["error"])
        self.assertTrue(finished["cleanup_ok"])
        self.assertFalse(any(e["kind"] == "active" for e in self.events))
        self.assertFalse(self.g.entries)

    def test_cancel_during_creation_rolls_back(self):
        original = self.g.add
        def cancel(*args):
            original(*args)
            self.worker.cancel()
        self.g.add = cancel
        self.worker.start()
        finished = self.wait_for("finished")
        self.assertFalse(finished["error"])
        self.assertTrue(finished["cleanup_ok"])
        self.assertFalse(self.g.entries)
        self.assertFalse(any(e["kind"] == "active" for e in self.events))

    def test_cancel_while_discovery_is_pending_performs_no_writes(self):
        release = threading.Event()
        def gateway(*_):
            release.wait(2)
            return self.g
        with patch.object(engine, "Gateway", side_effect=gateway):
            self.worker.start()
            self.wait_for("state")
            self.worker.cancel()
            release.set()
            self.assertTrue(self.wait_for("finished")["cleanup_ok"])
        self.assertEqual(self.g.adds, [])

    def test_cleanup_problem_is_preserved_for_gui(self):
        self.g.delete = Mock(side_effect=nh.RouterError("Delete", -3))
        self.worker.start()
        self.wait_for("active")
        self.worker.cancel()
        finished = self.wait_for("finished")
        self.assertFalse(finished["cleanup_ok"])
        self.assertTrue(any("Cleanup not verified" in problem for problem in finished["problems"]))

    def test_export_while_active_and_after_stop(self):
        self.worker.start()
        code = self.wait_for("active")["code"]
        before = Path(self.temp.name) / "before.zip"
        self.worker.export(before)
        self.worker.cancel()
        self.wait_for("finished")
        after = Path(self.temp.name) / "after.zip"
        self.worker.export(after)
        for archive in (before, after):
            with zipfile.ZipFile(archive) as zip_file:
                self.assertNotIn(code, zip_file.read("session.log").decode())
        with self.assertRaises(FileExistsError):
            self.worker.export(after)

    def test_no_console_streams_required(self):
        with patch("sys.stdout", None), patch("sys.stderr", None):
            self.worker.start()
            self.wait_for("active")
            self.worker.cancel()
            self.assertTrue(self.wait_for("finished")["cleanup_ok"])

    def test_blocked_export_destination_cannot_block_all_205_cleanup(self):
        self.worker.start()
        self.wait_for("active")
        writing, release = threading.Event(), threading.Event()
        def blocked_write(destination, data):
            writing.set()
            release.wait(5)
        with patch.object(engine, "write_log_archive", side_effect=blocked_write):
            exporter = threading.Thread(target=self.worker.export, args=(Path(self.temp.name) / "slow.zip",))
            exporter.start()
            try:
                self.assertTrue(writing.wait(2))
                self.worker.cancel()
                # The destination is still blocked: real worker/logger/cleanup must finish anyway.
                finished = self.wait_for("finished")
                self.assertFalse(release.is_set())
                self.assertTrue(exporter.is_alive())
                self.assertTrue(finished["cleanup_ok"])
                self.assertEqual(len(self.g.deletes), 205)
                self.assertFalse(self.g.entries)
            finally:
                release.set()
                exporter.join(2)
