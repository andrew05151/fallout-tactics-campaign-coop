"""Response-sequence regressions; no assumption about the cause of an unknown reply."""
import logging
import threading
import unittest
from unittest.mock import Mock, patch

import network_helper as nh
from test_helper import FakeGateway

P, Q = nh.Port(2300, "TCP"), nh.Port(2301, "TCP")


class SetupRetryTests(unittest.TestCase):
    def setUp(self):
        self.g = FakeGateway()
        self.stop = threading.Event()
        self.log = logging.getLogger("retry-tests")
        self.log.addHandler(logging.NullHandler())
        self.m = nh.Mappings(self.g, self.stop, self.log, lease=3600, clock=lambda: self.g.clock)
        self.m.SETUP_READ_GAP = self.m.SETUP_SETTLE = 0
        self.waits = []
        def wait(seconds):
            self.waits.append(seconds)
            self.g.clock += seconds
            return self.stop.is_set()
        self.wait_patch = patch.object(self.stop, "wait", side_effect=wait)
        self.wait_patch.start()
        self.addCleanup(self.wait_patch.stop)

    def test_unknown_read_retries_then_definite_absence(self):
        with patch.object(self.g, "get", side_effect=[nh.RouterError("Read", -1),
                                                    nh.RouterError("Read", -3), None]) as get:
            self.assertIsNone(self.m.setup_read(Q, "before create"))
        self.assertEqual(get.call_count, 3)
        self.assertEqual(self.waits, [.25, .75])
        self.assertEqual(self.m.setup_read_retries, 2)
        self.assertEqual(self.g.adds, [])

    def test_persistent_read_failure_exhausts_exactly_three_attempts(self):
        with patch.object(self.g, "get", side_effect=nh.RouterError("Read", -1)) as get:
            with self.assertRaises(nh.RouterError):
                self.m.create([P])
        self.assertEqual(get.call_count, 3)
        self.assertEqual(self.g.adds, [])
        self.assertEqual(self.m.owned, set())

    def test_nonretryable_errors_do_not_wait_or_write(self):
        for code in (606, 718, 725, -2):
            with self.subTest(code=code), patch.object(self.g, "get", side_effect=nh.RouterError("Read", code)) as get:
                with self.assertRaises(nh.RouterError):
                    self.m.create([P])
                self.assertEqual(get.call_count, 1)
        self.assertEqual(self.waits, [])
        self.assertEqual(self.g.adds, [])

    def test_permanent_first_rule_then_unknown_next_lookup_recovers(self):
        self.g.permanent, self.m.allow_permanent = True, True
        original = self.g.get
        failed = False
        def get(port):
            nonlocal failed
            if port == Q and P in self.g.entries and not failed:
                failed = True
                raise nh.RouterError("Read TCP 2301", -1)
            return original(port)
        self.g.get = get
        self.m.create([P, Q])
        self.assertTrue(failed)
        self.assertEqual(self.m.setup_read_retries, 1)
        self.assertEqual(self.g.adds, [(P, 3600), (P, 0), (Q, 3600), (Q, 0)])
        self.assertFalse(self.m.cleanup())
        self.assertFalse(self.g.entries)

    def test_next_rule_unreadable_stays_unwritten_and_first_rule_rolls_back(self):
        original = self.g.get
        def get(port):
            if port == Q and P in self.g.entries:
                raise nh.RouterError("Read TCP 2301", -1)
            return original(port)
        self.g.get = get
        with self.assertRaises(nh.RouterError):
            self.m.create([P, Q])
        self.assertEqual([p for p, _ in self.g.adds], [P])
        self.assertFalse(self.m.cleanup())
        self.assertEqual(self.g.deletes, [P])

    def test_recovered_lookup_reveals_unrelated_rule_and_does_not_overwrite(self):
        original = self.g.get
        calls = 0
        def get(port):
            nonlocal calls
            if port == Q and P in self.g.entries:
                calls += 1
                if calls == 1:
                    raise nh.RouterError("Read", -1)
                self.g.entries[Q] = nh.Mapping(self.g.lan, Q.number, "another-app", True, 0)
            return original(port)
        self.g.get = get
        with self.assertRaisesRegex(nh.HelperError, "appeared"):
            self.m.create([P, Q])
        self.assertEqual([p for p, _ in self.g.adds], [P])
        self.assertFalse(self.m.cleanup())
        self.assertEqual(self.g.entries[Q].description, "another-app")
        self.assertNotIn(Q, self.g.deletes)

    def test_cancel_during_backoff_stops_before_another_read(self):
        def wait(_seconds):
            self.stop.set()
            return True
        self.stop.wait.side_effect = wait
        with patch.object(self.g, "get", side_effect=nh.RouterError("Read", -1)) as get:
            with self.assertRaises(nh.Interrupted):
                self.m.setup_read(Q, "before create")
        self.assertEqual(get.call_count, 1)
        self.assertEqual(self.g.adds, [])

    def test_setup_reads_are_spaced_and_writes_have_settle_time(self):
        self.m.SETUP_READ_GAP, self.m.SETUP_SETTLE = .05, .1
        original_get, original_add = self.g.get, self.g.add
        reads, writes = [], []
        def get(port):
            reads.append(self.g.clock)
            return original_get(port)
        def add(*args):
            writes.append(self.g.clock)
            return original_add(*args)
        self.g.get, self.g.add = get, add
        self.m.create([P, Q])
        self.assertTrue(all(b - a >= .05 - 1e-8 for a, b in zip(reads, reads[1:])))
        self.assertTrue(all(next(t for t in reads if t > at) - at >= .1 - 1e-8 for at in writes))
        self.assertFalse(self.m.cleanup())

    def test_uncertain_add_reply_is_never_retried(self):
        self.g.lost_reply = True
        with self.assertRaises(nh.RouterError):
            self.m.create([P])
        self.assertEqual(len(self.g.adds), 1)
        self.assertFalse(self.m.cleanup())

    def test_post_create_readback_error_recovers_without_repeating_add(self):
        original = self.g.get
        failed = False
        def get(port):
            nonlocal failed
            if port in self.g.entries and not failed:
                failed = True
                raise nh.RouterError("Read", -1)
            return original(port)
        self.g.get = get
        self.m.create([P])
        self.assertEqual(len(self.g.adds), 1)
        self.assertEqual(self.m.setup_read_retries, 1)
        self.assertFalse(self.m.cleanup())
