"""Automatic Join recovery: decision rules, in-place re-registration, the session loop and real local sockets."""
import functools
import logging
from pathlib import Path
import socket
import tempfile
import threading
import time
import unittest
from unittest.mock import Mock, patch

import network_helper as nh
import session as engine
from diagnostics import Diagnostics
from recovery import Recovery
from test_helper import LOG, P, Q, FakeGateway

R = nh.Port(55002, "TCP")


class Clock:
    now = 1000.0

    def __call__(self):
        return self.now


def states(notices):
    return [notice["state"] for notice in notices]


class RecoveryRuleTests(unittest.TestCase):
    def setUp(self):
        self.clock = Clock()
        self.r = Recovery(self.clock)

    def round(self, tcp=5, udp=5, inbound="now", after=37):
        self.clock.now += after
        if inbound == "now":
            inbound = self.clock.now - 5
        return self.r.probe({"at": self.clock.now, "tcp_received": tcp, "udp_received": udp, "inbound_tcp": inbound})

    def lose(self):
        self.round()
        for _ in range(3):
            result = self.round(0, 0)
        return result

    def test_failure_is_confirmed_by_three_consecutive_rounds(self):
        self.assertEqual(self.round(), [])
        self.assertEqual(states(self.round(0, 0)), ["suspect"])
        self.assertIsNone(self.r.due())
        self.assertEqual(states(self.round(0, 0)), ["suspect"])
        self.assertIsNone(self.r.due())
        self.assertEqual(states(self.round(0, 0)), ["waiting"])
        replace, notices = self.r.due()
        self.assertFalse(replace)
        self.assertEqual(states(notices), ["recovering"])
        self.assertIsNone(self.r.due(), "one attempt at a time")

    def test_a_good_round_resets_the_count(self):
        self.round()
        for _ in range(5):
            self.round(0, 0)
            self.round(0, 0)
            self.assertEqual(states(self.round()), ["healthy"])
        self.assertIsNone(self.r.due())

    def test_partial_loss_is_not_failure(self):
        self.round()
        for _ in range(10):
            self.assertEqual(self.round(2, 5), [])
            self.assertEqual(self.round(5, 1), [])

    def test_one_protocol_totally_lost_is_failure(self):
        for tcp, udp in ((0, 5), (5, 0)):
            self.setUp()
            self.round()
            for _ in range(3):
                result = self.round(tcp, udp)
            self.assertEqual(states(result), ["waiting"])

    def test_a_connection_that_never_worked_is_left_alone(self):
        for _ in range(20):
            self.assertEqual(self.round(0, 0, inbound=None), [])
        self.assertIsNone(self.r.due())

    def test_a_protocol_that_never_worked_is_ignored(self):
        for _ in range(10):
            self.assertEqual(self.round(5, 0, inbound=None), [])

    def test_stopped_incoming_checks_detected_while_outbound_still_works(self):
        self.round()
        last = self.clock.now - 5
        self.assertEqual(self.round(inbound=last), [])                      # one missed check (42s): fine
        for expected in ("suspect", "suspect", "waiting"):                  # 79s, 116s, 153s
            result = self.round(inbound=last)
            self.assertEqual(states(result), [expected])
        self.assertIn("incoming", result[0]["text"])

    def test_incoming_never_seen_is_not_required(self):
        for _ in range(20):
            self.assertEqual(self.round(inbound=None), [])

    def test_attempts_escalate_and_back_off(self):
        self.lose()
        delays, modes = [], []
        for _ in range(6):
            replace, _ = self.r.due()
            modes.append(replace)
            self.assertEqual(states(self.r.attempted("router did not answer", "discovery")), ["waiting"])
            delays.append(self.r.next_at - self.clock.now)
            self.clock.now = self.r.next_at - 1
            self.assertIsNone(self.r.due())
            self.clock.now += 1
        self.assertEqual(modes, [False] * 6, "an unexplained or non-router failure never deletes anything")
        self.assertEqual(delays, [30, 60, 120, 300, 300, 300])

    def attempt(self):
        self.clock.now = max(self.clock.now, self.r.next_at)
        return self.r.due()[0]

    def test_router_not_found_never_escalates_or_invalidates_the_mappings(self):
        self.lose()
        for _ in range(5):
            self.assertFalse(self.attempt())
            self.r.attempted("no router", "discovery", True)
        self.assertTrue(self.r.mappings_ok)
        self.assertEqual(states(self.round(after=5)), ["recovered"])

    def test_replacement_only_after_in_place_registration_proved_insufficient(self):
        self.lose()
        self.assertFalse(self.attempt())
        self.r.attempted()                          # verified, but the connection stays down
        self.clock.now += 90
        self.r.tick()
        self.assertTrue(self.attempt())

    def test_router_refusing_twice_escalates(self):
        self.lose()
        for expected in (False, False, True):
            self.assertEqual(self.attempt(), expected)
            self.r.attempted("code 718", "mappings", True)
        self.assertFalse(self.r.mappings_ok)

    def test_replacement_is_not_repeated_on_every_attempt(self):
        self.lose()
        modes = []
        for _ in range(8):
            modes.append(self.attempt())
            self.r.attempted()
            self.clock.now += 90
            self.r.tick()
        self.assertEqual(modes, [False, True, False, False, True, False, False, True])

    def test_retry_is_prompt_while_a_rule_may_be_missing(self):
        self.lose()
        for _ in range(5):
            self.attempt()
            self.r.attempted("conflict", "mappings")
        self.assertEqual(self.r.next_at - self.clock.now, 60)

    def test_a_rule_lost_during_a_long_wait_is_restored_promptly(self):
        self.lose()
        for _ in range(5):
            self.attempt()
            self.r.attempted("no router", "discovery")
        self.assertEqual(self.r.next_at - self.clock.now, 300)
        self.r.mapping_failure("TCP 2300 lost")
        self.assertEqual(self.r.next_at - self.clock.now, 60)

    def test_escalation_is_forgotten_after_recovery(self):
        self.lose()
        self.attempt()
        self.r.attempted()
        self.clock.now += 90
        self.r.tick()
        self.round(after=5)
        for _ in range(3):
            self.round(0, 0)
        self.assertFalse(self.attempt())

    def test_diagnostics_failure_keeps_verified_mappings(self):
        self.lose()
        self.attempt()
        self.r.attempted("address in use", "diagnostics")
        self.assertTrue(self.r.mappings_ok)

    def test_success_requires_checks_newer_than_the_attempt(self):
        self.lose()
        old_inbound = self.clock.now - 5
        self.r.due()
        self.assertEqual(states(self.r.attempted()), ["verifying"])
        since = self.clock.now
        # An old round, and a round without a new incoming check, prove nothing.
        self.assertEqual(self.r.probe({"at": since - 1, "tcp_received": 5, "udp_received": 5,
                                       "inbound_tcp": since - 1}), [])
        self.assertEqual(self.round(inbound=None, after=5), [])
        self.assertEqual(self.round(inbound=old_inbound, after=5), [])
        self.assertEqual(self.round(0, 0, after=5), [])
        result = self.round(after=20)
        self.assertEqual(states(result), ["recovered"])
        self.assertEqual(self.r.state, "watching")
        self.assertEqual(self.r.attempts, 0)

    def test_unverified_attempt_times_out_and_retries(self):
        self.lose()
        self.r.due()
        self.r.attempted()
        self.clock.now += self.r.VERIFY_WINDOW - 1
        self.assertEqual(self.r.tick(), [])
        self.clock.now += 1
        self.assertEqual(states(self.r.tick()), ["waiting"])
        self.clock.now += 30
        self.assertTrue(self.r.due()[0])

    def test_connection_returning_between_attempts_ends_recovery(self):
        self.lose()
        self.r.due()
        self.r.attempted()
        self.clock.now += 90
        self.r.tick()
        self.assertEqual(states(self.round(after=5)), ["recovered"])
        self.clock.now += 1000
        self.assertIsNone(self.r.due())

    def test_checks_cannot_end_recovery_while_mappings_are_unverified(self):
        self.lose()
        self.r.due()
        self.r.attempted("TCP 2300: conflict")
        self.assertEqual(self.round(after=5), [])
        self.assertEqual(self.r.state, "pending")

    def test_lost_mapping_triggers_at_once_and_success_without_a_peer_is_complete(self):
        self.assertEqual(states(self.r.mapping_failure("TCP 2300: mapping lost")), ["waiting"])
        self.assertFalse(self.r.mappings_ok)
        self.assertFalse(self.r.due()[0])
        notices = self.r.attempted()
        self.assertEqual(states(notices), ["restored"])
        self.assertNotIn("Connection recovered", notices[0]["text"])
        self.assertTrue(self.r.mappings_ok)
        # A rule that keeps disappearing is retried at a reasonable interval, never in a tight loop.
        self.r.mapping_failure("TCP 2300: mapping lost")
        self.assertIsNone(self.r.due())
        self.clock.now += 30
        self.assertIsNotNone(self.r.due())

    def test_mapping_failure_during_verification_counts_the_attempt(self):
        self.lose()
        self.r.due()
        self.r.attempted()
        self.assertEqual(states(self.r.mapping_failure("gone")), ["waiting"])
        self.clock.now += 30
        self.assertFalse(self.r.due()[0], "a lost rule is re-added; nothing needs deleting")


class RejoinTests(unittest.TestCase):
    def setUp(self):
        self.g = FakeGateway()
        self.stop = threading.Event()
        self.m = nh.Mappings(self.g, self.stop, LOG, lease=3600, clock=lambda: self.g.clock)
        self.m.SETUP_READ_GAP = self.m.SETUP_SETTLE = 0
        self.m.SETUP_BACKOFF = (0, 0)
        self.m.create([P, Q, R])
        self.g.adds.clear()

    def test_refresh_never_deletes_working_mappings(self):
        self.g.clock = 1500
        self.m.rejoin([P, Q, R])
        self.assertEqual(self.g.deletes, [])
        self.assertEqual([port for port, _ in self.g.adds], [P, Q, R])
        self.assertEqual(self.m.renew_at[P], 1500 + 1800)
        self.assertEqual(self.m.born[P], 1500)

    def test_refresh_restores_a_lost_mapping_under_the_same_ownership(self):
        self.g.entries.pop(Q)
        with self.assertRaisesRegex(nh.HelperError, "lost"):
            self.g.clock = 200
            self.m.next_check = {Q: 0}
            self.m.tick()
        self.m.rejoin([P, Q, R])
        self.assertEqual(self.g.entries[Q].description, self.m.tag)
        self.g.clock = 400
        self.m.tick()
        self.assertEqual(self.m.cleanup(), [])
        self.assertEqual(self.g.entries, {})

    def test_replace_removes_at_most_one_rule_at_a_time(self):
        present = []
        delete, add = self.g.delete, self.g.add
        def watched_delete(port):
            delete(port)
            present.append(len(self.g.entries))
        def watched_add(*args):
            add(*args)
            present.append(len(self.g.entries))
        self.g.delete, self.g.add = watched_delete, watched_add
        self.m.rejoin([P, Q, R], replace=True)
        self.assertEqual(present, [2, 3, 2, 3, 2, 3])
        self.assertEqual(self.g.adds, [(P, 3600), (Q, 3600), (R, 3600)])
        self.assertEqual(self.g.deletes, [P, Q, R])

    def test_a_rule_owned_by_someone_else_is_never_touched(self):
        foreign = nh.Mapping("192.168.1.99", Q.number, "another-app", True, 0)
        self.g.entries[Q] = foreign
        for replace in (False, True):
            with self.assertRaisesRegex(nh.HelperError, "left untouched"):
                self.m.rejoin([P, Q, R], replace)
        self.assertEqual(self.g.entries[Q], foreign)
        self.assertNotIn(Q, self.g.deletes)
        self.assertEqual(self.m.cleanup(), [])
        self.assertEqual(self.g.entries, {Q: foreign})

    def test_changed_lan_address_moves_and_still_cleans_up_this_runs_rules(self):
        moved = FakeGateway()
        moved.entries, moved.lan = self.g.entries, "192.168.1.77"
        self.m.adopt(moved)
        self.m.rejoin([P, Q])          # R is not re-registered: cleanup must still recognise it
        self.assertEqual(moved.entries[P].client, "192.168.1.77")
        self.assertEqual(moved.deletes, [P, Q])
        self.assertEqual(self.m.cleanup(), [])
        self.assertEqual(moved.entries, {})

    def test_one_failed_add_after_removal_is_retried_immediately(self):
        add, failed = self.g.add, []
        def flaky(port, *args):
            if port == Q and not failed:
                failed.append(port)
                raise nh.RouterError("Create", -3)
            add(port, *args)
        self.g.add = flaky
        self.m.rejoin([P, Q, R], replace=True)
        self.assertEqual(set(self.g.entries), {P, Q, R})

    def test_a_rule_lost_during_the_pass_is_not_reported_as_restored(self):
        add = self.g.add
        def drop_first(port, *args):
            add(port, *args)
            if port == R:
                self.g.entries.pop(P)
        self.g.add = drop_first
        with self.assertRaisesRegex(nh.HelperError, "verification failed"):
            self.m.rejoin([P, Q, R])

    def test_lost_removal_reply_still_restores_the_rule(self):
        delete = self.g.delete
        def reply_lost(port):
            delete(port)
            raise nh.RouterError("Delete", -3)
        self.g.delete = reply_lost
        self.m.rejoin([P, Q, R], replace=True)
        self.assertEqual(set(self.g.entries), {P, Q, R})

    def test_only_a_refused_registration_counts_as_refused(self):
        self.g.read_error = True
        with self.assertRaises(nh.RouterError):
            self.m.rejoin([P])
        self.g.read_error, self.g.failure = False, P
        with self.assertRaises(nh.RegistrationRefused):
            self.m.rejoin([P])
        self.g.failure, self.g.lost_reply = None, True        # applied, but both replies lost
        with self.assertRaises(nh.RouterError):
            self.m.rejoin([P])

    def test_a_failed_rule_does_not_stop_maintenance_of_the_others(self):
        self.g.entries[P] = nh.Mapping("192.168.1.99", P.number, "another-app", True, 0)
        self.g.clock = 2000
        with self.assertRaises(nh.HelperError):
            self.m.tick()
        for _ in range(2):
            self.g.clock += 1
            self.m.tick()
        self.assertEqual([port for port, _ in self.g.adds], [Q, R])

    def test_removal_that_does_not_take_effect_is_reported(self):
        self.g.delete = Mock()
        with self.assertRaisesRegex(nh.HelperError, "still present"):
            self.m.rejoin([P], replace=True)

    def test_permanent_only_router(self):
        self.m.allow_permanent = self.g.permanent = True
        self.m.rejoin([P], replace=True)
        self.assertEqual(self.g.entries[P].lease, 0)

    def test_stop_interrupts_and_cleanup_removes_everything(self):
        delete = self.g.delete
        def stop_after_delete(port):
            delete(port)
            self.stop.set()
        self.g.delete = stop_after_delete
        with self.assertRaises(nh.Interrupted):
            self.m.rejoin([P, Q, R], replace=True)
        self.assertEqual(self.g.adds, [])
        self.g.delete = delete
        self.assertEqual(self.m.cleanup(), [])
        self.assertEqual(self.g.entries, {})


def router():
    gateway = FakeGateway()
    gateway.url, gateway.wan = "http://192.168.1.1/control", "8.8.4.4"
    gateway.close = Mock()
    return gateway


class ScriptedDiagnostics:
    """Probe rounds are pushed by the test."""
    instances = []

    def __init__(self, *args, **kwargs):
        self.arguments, self.options = args, kwargs
        self.pending, self.closed, self.lock = [], False, threading.Lock()
        self.instances.append(self)

    def push(self, good):
        count = 5 if good else 0
        with self.lock:
            now = time.monotonic()
            self.pending.append({"at": now, "tcp_received": count, "udp_received": count,
                                 "inbound_tcp": now if good else None})

    def drain_rounds(self):
        with self.lock:
            rounds, self.pending = self.pending, []
        return rounds

    def start(self):
        pass

    def messages(self):
        return []

    def drain_transitions(self):
        return []

    def close(self):
        self.closed = True


class SessionHarness(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.g = router()
        self.discoveries, self.discovery_error = [], None
        self.path = Path(self.temp.name) / "session.log"
        self.log = logging.getLogger("recovery-test." + self.temp.name)
        self.log.setLevel(logging.INFO)
        self.log.addHandler(logging.FileHandler(self.path, encoding="utf-8"))
        ScriptedDiagnostics.instances = []
        def discover(*_):
            self.discoveries.append(time.monotonic())
            if self.discovery_error:
                raise nh.HelperError(self.discovery_error)
            return self.g
        patches = [patch.object(engine, "Gateway", side_effect=discover),
                   patch.object(engine, "session_logger", return_value=(self.log, self.path)),
                   patch.object(engine, "firewall_status", return_value="Firewall not verified"),
                   patch.object(engine.Mappings, "SETUP_READ_GAP", 0),
                   patch.object(engine.Mappings, "SETUP_SETTLE", 0),
                   patch.object(engine.Mappings, "SETUP_BACKOFF", (0, 0)),
                   patch.object(Recovery, "DELAYS", (.05, .1)),
                   patch.object(Recovery, "VERIFY_WINDOW", self.WINDOW),
                   patch.object(engine, "Diagnostics", self.diagnostics_factory())]
        for item in patches:
            item.start()
            self.addCleanup(item.stop)
        self.worker, self.events = None, []
        self.addCleanup(self.finish)

    WINDOW = .6

    def diagnostics_factory(self):
        return ScriptedDiagnostics

    def start(self, mode="join", **options):
        self.worker = engine.NetworkSession(engine.Options(mode=mode, peer="8.8.4.4", code="abcdef123456", **options))
        self.worker.start()
        self.wait(lambda: self.found("active"), "active")

    def finish(self):
        if self.worker:
            self.worker.cancel()
            self.worker.thread.join(5)
        for handler in list(self.log.handlers):
            handler.close()
            self.log.removeHandler(handler)

    def found(self, kind, state=None):
        self.events.extend(self.worker.events.drain(2000))
        return [e for e in self.events if e["kind"] == kind and (state is None or e["state"] == state)]

    def wait(self, condition, what, timeout=6):
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            value = condition()
            if value:
                return value
            time.sleep(.01)
        self.fail("Timed out waiting for " + what + ": " + str([e for e in self.events if e["kind"] != "log"][-8:]))

    def stop(self):
        self.worker.cancel()
        finished = self.wait(lambda: self.found("finished"), "finished")[-1]
        self.worker.thread.join(5)
        self.assertFalse(self.worker.thread.is_alive())
        return finished


class SessionRecoveryTests(SessionHarness):
    def current(self):
        return ScriptedDiagnostics.instances[-1]

    def lose(self):
        diagnostics = self.current()
        diagnostics.push(True)
        for _ in range(3):
            diagnostics.push(False)
        return diagnostics

    def test_changed_addresses_with_permanent_rules_are_not_adopted(self):
        self.g.permanent = True
        self.start(allow_permanent=True)
        other = router()          # same router address, different network behind it
        other.wan = "8.8.8.8"
        with patch.object(engine, "Gateway", return_value=other):
            self.lose()
            self.wait(lambda: [e for e in self.found("recovery", "waiting") if "permanent rules" in e["text"]], "refusal")
        other.close.assert_called()
        self.assertEqual((other.adds, other.deletes), ([], []))
        finished = self.stop()
        self.assertFalse(finished["cleanup_ok"], "removal on the first router cannot be proven from another network")
        self.assertIn("first router", " ".join(finished["problems"]))

    def test_returning_to_the_original_network_clears_the_warning(self):
        self.g.permanent = True
        self.start(allow_permanent=True)
        other = router()
        other.wan = "8.8.8.8"
        with patch.object(engine, "Gateway", return_value=other):
            self.lose()
            self.wait(lambda: self.found("recovery", "waiting") and self.worker.stranded, "refusal")
        self.wait(lambda: self.found("recovery", "verifying"), "original network again")
        self.assertTrue(self.stop()["cleanup_ok"])
        self.assertEqual(self.g.entries, {})

    def test_a_different_router_is_refused_and_the_original_keeps_ownership(self):
        self.start()
        other = router()
        other.url = "http://10.0.0.1/control"
        with patch.object(engine, "Gateway", return_value=other):
            self.lose()
            notice = self.wait(lambda: [e for e in self.found("recovery", "waiting") if "different router" in e["text"]],
                               "refusal")[0]
            self.assertTrue(notice["mappings_ok"])
        self.assertEqual((other.adds, other.deletes), ([], []))
        self.assertTrue(self.stop()["cleanup_ok"])
        self.assertEqual(self.g.entries, {})
        self.assertEqual(len(self.g.deletes), 6)

    def test_stop_while_old_diagnostics_close_starts_no_new_worker(self):
        self.start()
        first = self.current()
        close = first.close
        def close_and_stop():
            close()
            self.worker.cancel()
        first.close = close_and_stop
        self.lose()
        self.assertTrue(self.wait(lambda: self.found("finished"), "finished")[-1]["cleanup_ok"])
        self.assertEqual(ScriptedDiagnostics.instances, [first])
        self.assertEqual(self.g.entries, {})

    def test_detect_repeat_join_verify(self):
        self.start()
        first = self.lose()
        self.wait(lambda: self.found("recovery", "verifying"), "attempt")
        self.assertEqual(len(self.discoveries), 2)
        self.assertEqual(self.g.deletes, [], "the first attempt removes nothing")
        self.assertEqual(len(self.g.adds), 12)
        self.assertTrue(first.closed)
        second = self.current()
        self.assertIsNot(first, second)
        for key in ("peer", "port", "peer_port"):
            self.assertEqual(first.options[key], second.options[key])
        self.assertEqual(first.arguments[:2], second.arguments[:2])      # same LAN address and pairing code
        second.push(True)
        self.wait(lambda: self.found("recovery", "recovered"), "recovered")
        time.sleep(.5)
        self.assertEqual(len(self.discoveries), 2, "no further attempts once recovered")
        self.assertFalse(self.found("finished"))
        self.assertEqual(self.found("active").__len__(), 1)
        self.assertTrue(self.stop()["cleanup_ok"])
        self.assertEqual(self.g.entries, {})
        text = self.path.read_text()
        self.assertIn("RECOVERY recovered", text)
        self.assertNotIn("abcdef123456", text)

    def test_repeated_failures_keep_retrying_then_recover(self):
        self.start()
        self.discovery_error = "No connected UPnP Internet Gateway Device (code 0)."
        self.lose()
        self.wait(lambda: len(self.discoveries) >= 5, "four failed attempts")
        self.assertEqual(len(self.g.entries), 6, "failed attempts remove nothing")
        self.assertEqual(self.g.deletes, [])
        self.assertFalse(self.found("finished"))
        self.assertFalse(self.found("error"))
        self.discovery_error = None
        self.wait(lambda: self.found("recovery", "verifying"), "successful registration")
        self.assertEqual(self.g.deletes, [], "a router that could not be found never causes removal")
        def verify():
            self.current().push(True)
            return self.found("recovery", "recovered")
        self.wait(verify, "recovered")
        self.assertTrue(self.stop()["cleanup_ok"])

    def test_unverified_attempts_repeat_and_escalate_to_replacement(self):
        self.start()
        self.lose()
        self.wait(lambda: len(self.found("recovery", "recovering")) >= 3, "three attempts")
        self.assertTrue(self.g.deletes, "later attempts replace the rules")
        self.assertTrue(self.stop()["cleanup_ok"])
        self.assertEqual(self.g.entries, {})

    def test_stop_during_the_wait_ends_recovery(self):
        with patch.object(Recovery, "DELAYS", (30,)):
            self.start()
            self.discovery_error = "router away"
            self.lose()
            self.wait(lambda: self.found("recovery", "waiting") and len(self.discoveries) == 2, "waiting")
            began = time.monotonic()
            self.assertTrue(self.stop()["cleanup_ok"])
            self.assertLess(time.monotonic() - began, 2)
        time.sleep(.4)
        self.assertEqual(len(self.discoveries), 2)
        self.assertEqual(self.g.entries, {})

    def test_stop_during_an_attempt_adds_nothing_further_and_cleans_up(self):
        self.start()
        add = self.g.add
        def cancel(*args):
            add(*args)
            self.worker.cancel()
        self.g.add = cancel
        diagnostics_before = len(ScriptedDiagnostics.instances)
        self.g.adds.clear()
        self.lose()
        finished = self.wait(lambda: self.found("finished"), "finished")[-1]
        self.assertTrue(finished["cleanup_ok"])
        self.assertFalse(finished["error"])
        self.assertEqual(len(self.g.adds), 1)
        self.assertEqual(self.g.entries, {})
        self.assertEqual(len(ScriptedDiagnostics.instances), diagnostics_before)
        self.assertTrue(all(d.closed for d in ScriptedDiagnostics.instances))

    def test_stop_during_discovery_closes_the_new_router_session(self):
        self.start()
        fresh = router()
        def slow(*_):
            self.worker.cancel()
            return fresh
        with patch.object(engine, "Gateway", side_effect=slow):
            self.lose()
            self.assertTrue(self.wait(lambda: self.found("finished"), "finished")[-1]["cleanup_ok"])
        fresh.close.assert_called_once()
        self.assertEqual(fresh.adds, [])
        self.g.close.assert_called_once()

    def test_diagnostics_that_cannot_reopen_are_retried(self):
        self.start()
        real, calls = engine.NetworkSession.open_diagnostics, []
        def flaky(session, code):
            calls.append(code)
            if len(calls) == 1:
                raise OSError("address in use")
            return real(session, code)
        with patch.object(engine.NetworkSession, "open_diagnostics", flaky):
            self.lose()
            self.wait(lambda: self.found("recovery", "verifying"), "second attempt")
        self.current().push(True)
        self.wait(lambda: self.found("recovery", "recovered"), "recovered")
        self.assertTrue(self.stop()["cleanup_ok"])

    def test_lost_mapping_is_restored_instead_of_ending_a_join(self):
        with patch.object(engine.Mappings, "CHECK_INTERVAL", .2), patch.object(engine.Mappings, "IO_GAP", .01):
            self.start()
            self.g.entries.pop(nh.Port(2300, "TCP"))
            self.wait(lambda: self.found("recovery", "restored"), "restored")
            self.assertIn(nh.Port(2300, "TCP"), self.g.entries)
            self.assertFalse(self.found("finished"))
            self.assertTrue(self.stop()["cleanup_ok"])
        self.assertEqual(self.g.entries, {})

    def test_recorded_guest_failure_is_repaired_without_ending_the_session(self):
        # Guest log 2026-11-16: 22 minutes in, every probe passing, maintenance found TCP 2301 gone (2302 and 2303
        # too, 2300 still present). 0.3.x ended the session there and removed everything else.
        dropped = [nh.Port(n, "TCP") for n in (2301, 2302, 2303)]
        with patch.object(engine.Mappings, "CHECK_INTERVAL", .2), patch.object(engine.Mappings, "IO_GAP", .01):
            self.start()
            self.current().push(True)
            time.sleep(.3)
            for port in dropped:
                self.g.entries.pop(port)
            def verified():
                self.current().push(True)       # the connection itself keeps working
                return self.found("recovery", "recovered")
            self.wait(verified, "recovered")
            self.assertEqual(len(self.g.entries), 6)
            self.assertEqual(self.g.deletes, [], "the rules the router kept are never removed")
            self.assertFalse(self.found("finished"))
            self.assertEqual(len(self.found("recovery", "recovering")), 1)
            self.assertTrue(self.stop()["cleanup_ok"])
        self.assertEqual(self.g.entries, {})

    def test_host_behaviour_is_unchanged(self):
        with patch.object(engine.Mappings, "CHECK_INTERVAL", .2), patch.object(engine.Mappings, "IO_GAP", .01):
            self.start(mode="host")
            self.current().push(True)
            for _ in range(5):
                self.current().push(False)
            time.sleep(.6)
            self.assertEqual(len(self.discoveries), 1)
            self.assertFalse(self.found("recovery"))
            self.g.entries.pop(nh.Port(2300, "TCP"))
            finished = self.wait(lambda: self.found("finished"), "host ends")[-1]
        self.assertIn("lost", finished["error"])


class RealSocketRecoveryTests(SessionHarness):
    """Real Diagnostics sockets on two loopback addresses; only the router is simulated.

    "Blocked" is what a Guest router that stopped forwarding looks like: the Host's checks never arrive
    while the Guest's own outbound checks still succeed."""
    WINDOW = 1.5

    def setUp(self):
        with socket.socket() as probe:
            probe.bind(("127.0.0.1", 0))
            self.port = probe.getsockname()[1]
        self.blocked = threading.Event()
        super().setUp()
        self.g.lan = "127.0.0.2"
        for item in (patch.object(Recovery, "INBOUND_STALE", .8),):
            item.start()
            self.addCleanup(item.stop)
        test = self
        class HostSide(Diagnostics):
            def probe(self, peer):
                if test.blocked.is_set():
                    return {"tcp_received": 0, "udp_received": 0, "samples": self.samples,
                            "tcp_median_ms": None, "udp_median_ms": None}
                return super().probe(peer)
        self.host_class = HostSide
        self.host = None
        self.addCleanup(lambda: self.host and self.host.close())
        self.open_host()

    def open_host(self):
        self.host = self.host_class("127.0.0.1", "abcdef123456", LOG, port=self.port, interval=.2, samples=2, timeout=.5)
        self.host.start()

    def diagnostics_factory(self):
        def guest(*args, **kwargs):
            kwargs["peer"] = "127.0.0.1"
            return Diagnostics(*args, **kwargs, interval=.2, samples=2, timeout=.5)
        return guest

    def connected(self):
        self.start(diagnostic_port=self.port)
        self.wait(lambda: self.worker.diagnostics.peer_tcp_at and self.worker.diagnostics.outbound[0] >= 2,
                  "both directions working")
        time.sleep(1.2)
        self.assertEqual(self.found("recovery"), [])
        self.assertEqual(len(self.discoveries), 1)

    def test_router_stops_forwarding_and_replacement_restores_it(self):
        delete = self.g.delete
        def repair(port):
            delete(port)
            if port == nh.Port(self.port, "TCP"):
                self.blocked.clear()        # only a fresh rule makes this simulated router forward again
        self.g.delete = repair
        self.connected()
        first = self.worker.diagnostics
        self.blocked.set()
        self.wait(lambda: self.found("recovery", "recovered"), "recovered", timeout=15)
        attempts = self.found("recovery", "recovering")
        self.assertEqual([e["attempt"] for e in attempts], [1, 2])
        self.assertIsNot(self.worker.diagnostics, first)
        self.assertEqual(first.tcp.fileno(), -1)
        self.assertIn("incoming checks stopped", self.path.read_text())
        time.sleep(1.2)
        self.assertEqual(len(self.found("recovery", "recovering")), 2)
        self.assertTrue(self.stop()["cleanup_ok"])
        self.assertEqual(self.g.entries, {})

    def test_host_outage_is_retried_until_it_returns_and_can_repeat(self):
        # Same pairing code on return: a network outage. A restarted Host has a new code (documented limit).
        self.connected()
        for episode in (1, 2):
            before = len(self.found("recovery", "recovered"))
            self.host.close()
            self.wait(lambda: len(self.found("recovery", "recovering")) >= 2 * episode, "retries", timeout=20)
            self.open_host()
            self.wait(lambda: len(self.found("recovery", "recovered")) > before, "recovered", timeout=20)
            time.sleep(1)
        self.assertFalse(self.found("finished"))
        self.assertTrue(self.stop()["cleanup_ok"])
        self.assertEqual(self.g.entries, {})

    def test_stop_while_disconnected_releases_the_port(self):
        self.connected()
        self.host.close()
        self.wait(lambda: self.found("recovery", "recovering"), "recovery", timeout=15)
        self.assertTrue(self.stop()["cleanup_ok"])
        count = len(self.discoveries)
        time.sleep(1)
        self.assertEqual(len(self.discoveries), count)
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as released:     # UDP has no TIME_WAIT
            released.bind(("127.0.0.2", self.port))
        with self.assertRaises(OSError):                      # no listener left on the TCP port either
            socket.create_connection(("127.0.0.2", self.port), timeout=1).close()


if __name__ == "__main__":
    unittest.main()
