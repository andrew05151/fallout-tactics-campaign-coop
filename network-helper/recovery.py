"""Automatic Join recovery: when has the Guest's connection failed, and when should Join be repeated?

A small state machine with no sockets, router calls or Tk. It reads the existing probe rounds and
mapping-maintenance errors; session.py performs each attempt by repeating the Join operations.

watching -> (CONFIRM failed rounds, or a lost mapping) -> pending -> attempt -> verifying -> watching
                                                            ^______ unsuccessful ______|
"""
from __future__ import annotations

import time


class Recovery:
    CONFIRM = 3                    # consecutive failed probe rounds (about 37 s apart)
    INBOUND_STALE = 75             # the Host checks us every 30-37 s: this long means two checks were missed
    VERIFY_WINDOW = 90             # time for a repeated Join to prove itself (at least two Host checks)
    DELAYS = (30, 60, 120, 300)    # pause after the 1st, 2nd, 3rd and every later unsuccessful attempt
    REPLACE_EVERY = 3              # once escalated, only every third attempt deletes and re-adds

    def __init__(self, clock=time.monotonic):
        self.clock = clock
        self.seen = set()          # what has worked at least once: "TCP", "UDP" replies and "incoming" checks
        self.state = "watching"
        self.failures = 0          # consecutive failed rounds while watching
        self.attempts = 0          # attempts in the current outage
        self.mappings_ok = True    # False: ordinary maintenance pauses until an attempt restores the rules
        self.escalate = False      # True: the next attempt may replace (delete and add) the mappings
        self.refusals = 0          # attempts in which the router refused to register a rule
        self.replaced_at = None    # attempt number of the latest replacement in this outage
        self.next_at = self.since = self.deadline = self.not_before = 0.0

    def notice(self, state, text):
        return [{"state": state, "text": text, "attempt": self.attempts, "mappings_ok": self.mappings_ok}]

    def problems(self, result):
        """Only something that has worked before can fail; a connection that never worked is left alone."""
        found = [f"no {name} replies from the host" for name in ("TCP", "UDP")
                 if name in self.seen and not result[name.lower() + "_received"]]
        # A router that stops forwarding to us can leave our own outbound checks working, so also watch for
        # the Host's incoming TCP checks. (UDP replies can slip through on our own outbound NAT state.)
        last = result["inbound_tcp"]
        if "incoming" in self.seen and (last is None or result["at"] - last > self.INBOUND_STALE):
            found.append("the host's incoming checks stopped arriving")
        return found

    def probe(self, result):
        """One finished probe round: {at, tcp_received, udp_received, inbound_tcp}."""
        for name in ("TCP", "UDP"):
            if result[name.lower() + "_received"]:
                self.seen.add(name)
        problems = self.problems(result)
        if result["inbound_tcp"] is not None:
            self.seen.add("incoming")
        if self.state == "watching":
            if not problems:
                cleared, self.failures = self.failures, 0
                return self.notice("healthy", "Connection check passed again; no recovery needed.") if cleared else []
            self.failures += 1
            reason = "; ".join(problems)
            if self.failures < self.CONFIRM:
                return self.notice("suspect", f"Connection check failed {self.failures}/{self.CONFIRM}: {reason}.")
            return self.begin(f"Connection lost ({reason})")
        if problems or not self.mappings_ok:
            return []
        if self.state == "verifying":
            # Proof must be newer than the attempt, including a new incoming check if those ever worked.
            fresh = result["inbound_tcp"] is not None and result["inbound_tcp"] >= self.since
            if result["at"] < self.since or ("incoming" in self.seen and not fresh):
                return []
        return self.recovered()

    def mapping_failure(self, reason):
        """Maintenance found a rule lost or the router persistently failing."""
        if self.state == "pending" and self.mappings_ok:   # newly missing: do not sit out a long backoff
            self.next_at = min(self.next_at, self.clock() + self.DELAYS[min(1, len(self.DELAYS) - 1)])
        self.mappings_ok = False
        if self.state == "watching":
            return self.begin(f"Router mapping problem: {reason}")
        if self.state == "verifying":
            return self.unsuccessful(f"router mapping problem: {reason}")
        return []

    def begin(self, why):
        self.state, self.failures = "pending", 0
        self.next_at = max(self.clock(), self.not_before)
        return self.notice("waiting", f"Reconnecting automatically. {why}")

    def due(self):
        """(replace_mappings, notices) when the next attempt should run now, otherwise None.

        Attempts re-register the mappings in place until that is shown not to be enough: a verified
        registration did not bring the connection back, or the router refused it twice. Then the mappings are
        replaced (delete and add one rule at a time), as pressing Stop and Join does, but only on every third
        attempt: the cause may be on the Host's side, where deleting rules here cannot help. An attempt that
        never reached the mappings (router not found, failed reads) does not escalate."""
        if self.state != "pending" or self.clock() < self.next_at:
            return None
        self.attempts += 1
        self.state = "attempting"
        replace = self.escalate and (self.replaced_at is None or
                                     self.attempts - self.replaced_at >= self.REPLACE_EVERY)
        if replace:
            self.replaced_at = self.attempts
        how = "replacing the port mappings one at a time" if replace else "re-registering the port mappings in place"
        return replace, self.notice("recovering", f"Reconnect attempt {self.attempts}: finding the router and {how}…")

    def attempted(self, error="", stage="mappings", refused=False):
        """The repeated Join operations finished; an empty error means every mapping was verified.

        On error, `stage` is where it stopped: "discovery" (mappings untouched), "mappings", or "diagnostics"
        (mappings already verified). `refused` marks a router operation that failed."""
        if error:
            if stage == "mappings":
                self.mappings_ok = False
                self.refusals += bool(refused)
                self.escalate = self.escalate or self.refusals >= 2
            elif stage == "diagnostics":
                self.mappings_ok = True
            return self.unsuccessful(error)
        self.mappings_ok = True
        if not self.seen:          # the peer never connected: verified mappings are all there is to restore
            return self.recovered("restored")
        self.state, self.since = "verifying", self.clock()
        self.deadline = self.since + self.VERIFY_WINDOW
        return self.notice("verifying", f"Reconnect attempt {self.attempts}: mappings verified; "
                                        "waiting for the connection checks…")

    def tick(self):
        if self.state == "verifying" and self.clock() >= self.deadline:
            self.escalate = True   # registered and verified, yet the connection did not return
            return self.unsuccessful(f"the connection did not return within {self.VERIFY_WINDOW:.0f}s")
        return []

    def unsuccessful(self, why):
        delay = self.DELAYS[max(0, min(self.attempts, len(self.DELAYS)) - 1)]
        if not self.mappings_ok:   # a rule may be missing: do not leave it so for long
            delay = min(delay, self.DELAYS[min(1, len(self.DELAYS) - 1)])
        self.state, self.next_at = "pending", self.clock() + delay
        return self.notice("waiting", f"Reconnect attempt {self.attempts} unsuccessful; trying again in {delay:.0f}s "
                                      f"(Stop ends retries). Reason: {why}")

    def recovered(self, state="recovered"):
        how = f"after {self.attempts} reconnect attempt(s)" if self.attempts else "without a reconnect attempt"
        text = (f"Connection recovered {how}." if state == "recovered" else
                f"Port mappings restored {how}. The host has not connected yet.")
        self.state, self.failures, self.escalate, self.refusals = "watching", 0, False, 0
        self.replaced_at = None
        result = self.notice(state, text)
        self.attempts = 0
        self.not_before = self.clock() + self.DELAYS[0]    # never repeat Join in a tight loop
        return result
