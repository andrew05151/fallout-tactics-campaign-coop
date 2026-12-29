"""Fallout Tactics COOP Network Helper. No game or firewall changes."""
from __future__ import annotations

import argparse
from collections import deque
import ctypes as c
from dataclasses import dataclass
import ipaddress
import io
import json
import logging
from logging.handlers import RotatingFileHandler
import os
from pathlib import Path
import secrets
import shutil
import signal
import socket
import subprocess
import sys
import threading
import time
from urllib.parse import urlsplit
import zipfile

ROOT = Path(__file__).resolve().parent
DIAGNOSTIC_PORT = 47625


class HelperError(Exception):
    pass


class Interrupted(HelperError):
    pass


class RegistrationRefused(HelperError):
    """The router itself repeatedly rejected registering a rule (recovery may then replace rules)."""


class RouterError(HelperError):
    def __init__(self, operation, code):
        self.code = code
        hints = {-1: "UPnP response could not be interpreted (unknown error)",
                 -3: "UPnP HTTP exchange failed", -4: "UPnP response contains invalid values",
                 714: "No such mapping", 718: "Mapping conflict",
                 725: "Router accepts only permanent leases; see --allow-permanent",
                 726: "Router requires wildcard remote host", 727: "Router requires identical ports",
                 728: "Router mapping table is full", 606: "Router denied UPnP permission",
                 -101: "Local networking unavailable or blocked"}
        super().__init__(f"{operation}: {hints.get(code, 'UPnP request failed')} (code {code})")


@dataclass(frozen=True, order=True)
class Port:
    number: int
    protocol: str

    def __str__(self):
        return f"{self.protocol} {self.number}"


@dataclass(frozen=True)
class Mapping:
    client: str
    internal: int
    description: str
    enabled: bool
    lease: int


PROFILES = ("standard", "documented", "diagnostics-only")
DEFAULT_PROFILE = "standard"
# Measured (docs/PORT_RESEARCH.md): DirectPlay binds TCP 2300 and UDP 2350 first and, when a
# port is taken, steps up by one inside the same sub-range (2301 / 2351 ...).
STANDARD_TCP = range(2300, 2304)
STANDARD_UDP = range(2350, 2354)


def profile(mode, name="documented"):
    """Game-port rules for a role.

    standard    -- the validated reduced set: Host TCP 47624 + TCP 2300-2303 + UDP 2350-2353
                   (9 rules); Join TCP 2300-2303 (4 rules). Four slots per sub-range cover
                   DirectPlay's one-step fallback with headroom.
    documented  -- compatibility fallback: the manual's full TCP/UDP 2300-2400 (+ host TCP 47624).
    """
    if name == "standard":
        ports = [Port(p, "TCP") for p in STANDARD_TCP]
        if mode == "host":
            ports = [Port(47624, "TCP")] + ports + [Port(p, "UDP") for p in STANDARD_UDP]
        return ports
    if name != "documented":
        raise HelperError("Unknown game port profile.")
    # Full manual range; client profile omits inbound initial TCP 47624 (outbound only).
    ports = [Port(p, proto) for proto in ("TCP", "UDP") for p in range(2300, 2401)]
    if mode == "host":
        ports.insert(0, Port(47624, "TCP"))
    return ports


def valid_lan(address, control_url, route_ip=None):
    try:
        ip = ipaddress.IPv4Address(address)
        if ip.is_loopback or ip.is_unspecified or ip.is_multicast or ip.is_link_local or ip.is_reserved:
            raise ValueError("not a usable LAN address")
        router = urlsplit(control_url).hostname
        if not router:
            raise ValueError("router has no address")
        if route_ip is None:
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
                sock.connect((router, 9))  # Route selection only; no UDP payload is sent.
                route_ip = sock.getsockname()[0]
        if address != route_ip:
            raise ValueError(f"router route uses {route_ip}")
        return address
    except (ValueError, OSError) as exc:
        raise HelperError(f"Cannot verify host LAN address {address}: {exc}") from exc


def wan_warning(address):
    try:
        ip = ipaddress.IPv4Address(address)
    except ValueError:
        return "Router did not report a usable IPv4 WAN address."
    if not ip.is_global:
        return ("Router WAN address is not public (possible upstream NAT/CGNAT). "
                "UPnP on this router alone cannot establish internet reachability.")
    return None


def local_address_toward(host):
    """The LAN address this machine would use to reach `host` (a UDP connect sends no packet)."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
            probe.connect((host, 9))
            return probe.getsockname()[0]
    except OSError as exc:
        return f"unavailable ({exc})"


class Gateway:
    """ctypes calls a tiny adapter compiled against the installed MiniUPnPc headers."""
    def __init__(self, interface=None):
        name = "network_helper.dll" if os.name == "nt" else "libnetwork_helper.so"
        try:
            self.lib = c.CDLL(str(ROOT / "build" / name))
        except OSError as exc:
            raise HelperError("MiniUPnPc adapter unavailable. Run build.sh; see README for Windows.") from exc
        lib = self.lib
        ptr, string, integer = c.c_void_p, c.c_char_p, c.c_int
        for name, args, result in (
            ("nh_discover", [string, c.POINTER(integer)], ptr),
            ("nh_close", [ptr], None), ("nh_lan", [ptr], string),
            ("nh_url", [ptr], string), ("nh_wan", [ptr, string], integer),
            ("nh_get", [ptr, integer, string] + [string] * 5, integer),
            ("nh_add", [ptr, integer, string, string, string, c.c_uint], integer),
            ("nh_delete", [ptr, integer, string], integer),
        ):
            function = getattr(lib, name)
            function.argtypes, function.restype = args, result
        result = integer()
        self.handle = lib.nh_discover(interface.encode() if interface else None, c.byref(result))
        if not self.handle:
            raise HelperError(f"No connected UPnP Internet Gateway Device (code {result.value}). "
                              "UPnP may be disabled, blocked, or unsupported. Check the local network/router.")
        try:
            self.url = lib.nh_url(self.handle).decode()
            self.lan = valid_lan(lib.nh_lan(self.handle).decode(), self.url)
            self.wan = self.public_ip()
        except BaseException:
            self.close()
            raise

    @staticmethod
    def check(operation, result):
        if result != 0:
            raise RouterError(operation, result)

    def public_ip(self):
        output = c.create_string_buffer(40)
        self.check("Read WAN IP", self.lib.nh_wan(self.handle, output))
        return output.value.decode()

    def get(self, port):
        outputs = [c.create_string_buffer(size) for size in (40, 6, 80, 4, 16)]
        result = self.lib.nh_get(self.handle, port.number, port.protocol.encode(), *outputs)
        if result == 714:  # Only a definite NoSuchEntryInArray proves absence.
            return None
        self.check(f"Read {port}", result)
        client, internal, description, enabled, lease = [x.value.decode() for x in outputs]
        try:
            return Mapping(client, int(internal), description, enabled == "1", int(lease))
        except ValueError as exc:
            raise HelperError(f"Malformed router readback for {port}; no safe ownership decision.") from exc

    def add(self, port, lan, description, lease):
        self.check(f"Create {port}", self.lib.nh_add(self.handle, port.number,
                   port.protocol.encode(), lan.encode(), description.encode(), lease))

    def delete(self, port):
        self.check(f"Delete {port}", self.lib.nh_delete(self.handle, port.number, port.protocol.encode()))

    def close(self):
        if self.handle:
            self.lib.nh_close(self.handle)
            self.handle = None


class Mappings:
    IO_GAP = 0.5
    CHECK_INTERVAL = 120
    RETRY_WINDOW = 60
    SUMMARY_INTERVAL = 600
    SHORTENED_MARGIN = 300
    FAILED_RECHECK = 30
    UNREAD = object()
    SETUP_READ_GAP = 0.05
    SETUP_SETTLE = 0.1
    SETUP_BACKOFF = (0.25, 0.75)
    RETRYABLE_READ_CODES = frozenset((-1, -3, -4, 501))

    def __init__(self, gateway, stop, log, lease=3600, allow_permanent=False, clock=time.monotonic, progress=None):
        self.gateway, self.stop, self.log = gateway, stop, log
        self.lease, self.allow_permanent, self.clock = lease, allow_permanent, clock
        self.tag = "FTCOOP-" + secrets.token_hex(12)
        self.owned = set()  # Includes attempted writes with uncertain outcomes.
        self.former_lans = set()  # This PC's earlier LAN addresses, if it changed during the session.
        self.next_check = {}
        self.renew_at = {}
        self.leases = {}
        self.expires_at = {}
        self.born = {}          # port -> clock at first verification (diagnostics only)
        self.last_read = {}     # port -> (clock, lease the router reported) at the last maintenance read
        self.shortened = set()  # ports already reported as shortened by the router
        self.evidence_ports = set()   # ports whose next maintenance read-back is logged as evidence
        self.next_summary = 0
        self.failures = {}
        self.notices = deque()
        self.next_io = 0
        self.transient_errors = 0
        self.progress = progress
        self.setup_next_read = 0
        self.setup_read_attempts = 0
        self.setup_read_retries = 0

    def setup_pause(self, seconds):
        if self.stop.is_set() or (seconds > 0 and self.stop.wait(seconds)):
            raise Interrupted("Interrupted during mapping setup; removing owned mappings.")

    def setup_read(self, port, phase):
        """Retry only reads, never reinterpret failure as absence or replay a write."""
        attempts = len(self.SETUP_BACKOFF) + 1
        for index in range(attempts):
            self.setup_pause(max(0, self.setup_next_read - self.clock()))
            began = self.clock()
            self.setup_read_attempts += 1
            try:
                entry = self.gateway.get(port)
            except RouterError as exc:
                elapsed = (self.clock() - began) * 1000
                if exc.code not in self.RETRYABLE_READ_CODES or index == attempts - 1:
                    self.log.error("Setup read %s phase=%s failed code=%s attempt=%s/%s elapsed=%.1fms; "
                                   "mapping state unverified", port, phase, exc.code, index + 1, attempts, elapsed)
                    raise
                delay = self.SETUP_BACKOFF[index]
                self.setup_read_retries += 1
                self.log.warning("Setup read %s phase=%s returned code=%s in %.1fms; "
                                 "retry %s/%s after %.2fs", port, phase, exc.code, elapsed,
                                 index + 2, attempts, delay)
                self.setup_pause(delay)
            else:
                self.setup_pause(0)
                if index:
                    self.log.info("Setup read %s phase=%s recovered on attempt %s/%s: %s", port,
                                  phase, index + 1, attempts,
                                  "definite absence (714)" if entry is None else "mapping returned")
                return entry
            finally:
                self.setup_next_read = self.clock() + self.SETUP_READ_GAP

    def ours(self, entry, port):
        return (entry is not None and entry.client == self.gateway.lan and
                entry.internal == port.number and entry.description == self.tag)

    def owns(self, entry, port):
        """This run's rule, including one still pointing at an address this PC had earlier."""
        return (entry is not None and entry.description == self.tag and entry.internal == port.number and
                entry.client in {self.gateway.lan, *self.former_lans})

    def adopt(self, gateway):
        """Continue this run's ownership through a freshly discovered router session."""
        if gateway.lan != self.gateway.lan:
            self.former_lans.add(self.gateway.lan)
            self.former_lans.discard(gateway.lan)
        self.gateway = gateway

    def verify(self, port, entry=UNREAD, renewed=False):
        if entry is self.UNREAD:
            entry = self.gateway.get(port)
        if not self.ours(entry, port) or not entry.enabled:
            raise HelperError(f"{port}: mapping verification failed or ownership changed.")
        if entry.lease < 0:
            raise HelperError(f"{port}: invalid lease readback.")
        if entry.lease == 0 and not self.allow_permanent:
            raise HelperError(f"{port}: router returned a permanent lease. See --allow-permanent.")
        if entry.lease == 0:
            self.log.warning("%s has a permanent lease; crash expiry is unavailable", port)
        # Poll permanent rules too, to detect removal/router reboot.
        self.born.setdefault(port, self.clock())
        renewal = self.clock() + entry.lease / 2 if entry.lease else float("inf")
        self.renew_at[port] = renewal if renewed else min(self.renew_at.get(port, renewal), renewal)
        self.next_check[port] = min(self.clock() + self.CHECK_INTERVAL, self.renew_at[port])
        self.leases[port] = entry.lease
        self.expires_at[port] = self.clock() + entry.lease if entry.lease else float("inf")
        # Reject leases too short to maintain this many rules at a conservative rate.
        load = sum(self.IO_GAP / (lease / 2) for lease in self.leases.values() if lease)
        if load > 0.7:
            raise HelperError("Router leases are too short to maintain this profile at a safe request rate. "
                              "Use diagnostics-only or request a longer lease.")
        return entry

    def create(self, ports):
        conflicts = []
        for port in ports:
            if self.stop.is_set():
                raise Interrupted("Interrupted before mappings were complete.")
            if self.setup_read(port, "preflight") is not None:
                conflicts.append(str(port))
        if conflicts:
            raise HelperError("Existing mappings left untouched: " + ", ".join(conflicts))
        for index, port in enumerate(ports):
            if self.stop.is_set():
                raise Interrupted("Interrupted during setup; removing owned mappings.")
            # Recheck immediately before each add. IGD has no atomic create-if-absent.
            if self.setup_read(port, "before create") is not None:
                raise HelperError(f"{port}: mapping appeared during setup; left untouched.")
            self.add_owned(port)
            self.setup_pause(self.SETUP_SETTLE)
            entry = self.verify(port, self.setup_read(port, "created rule readback"))
            self.log.info("Verified mapping %s -> %s:%s lease=%ss (%s/%s)",
                          port, entry.client, entry.internal, entry.lease, index + 1, len(ports))
            if self.progress:
                self.progress(index + 1, len(ports))
            elif sys.stdout is not None and ((index + 1) % 25 == 0 or index + 1 == len(ports)):
                print(f"Verified {index + 1}/{len(ports)} mappings", flush=True)
            self.tick()
        # Read every rule after setup; partial coverage is never ready.
        for port in ports:
            if self.stop.is_set():
                raise Interrupted("Interrupted during final verification.")
            self.verify(port, self.setup_read(port, "final verification"))
        self.log.info("Mapping setup complete: %s rules, %s read attempts, %s read retries; "
                      "setup read gap=%.0fms write settle=%.0fms", len(ports), self.setup_read_attempts,
                      self.setup_read_retries, self.SETUP_READ_GAP * 1000, self.SETUP_SETTLE * 1000)

    def add_owned(self, port):
        self.owned.add(port)  # Track before the network call: reply may be lost.
        try:
            self.gateway.add(port, self.gateway.lan, self.tag, self.lease)
        except RouterError as exc:
            if exc.code != 725 or not self.allow_permanent:
                raise
            # A failed finite attempt must still not overwrite a newly appeared entry.
            current = self.setup_read(port, "before permanent retry")
            if current is not None and not self.ours(current, port):
                raise HelperError(f"{port}: ownership changed before compatibility retry.") from exc
            self.gateway.add(port, self.gateway.lan, self.tag, 0)

    def rejoin(self, ports, replace=False):
        """Register this session's rules again, one port at a time (automatic Join recovery).

        Without `replace`, a rule that still points here is re-added over itself and never deleted. With
        `replace`, each owned rule is deleted and immediately added again, so at most one is missing at once.
        A rule this run does not own is never touched. Every rule is read back again at the end, as at setup."""
        conflicts = []
        for port in ports:
            entry = self.setup_read(port, "rejoin check")
            if entry is not None and not self.owns(entry, port):
                conflicts.append(str(port))
                continue
            if entry is not None and (replace or entry.client != self.gateway.lan):
                failure = None
                try:
                    self.gateway.delete(port)
                except RouterError as exc:      # the reply may be lost after the router removed the rule
                    failure = exc
                    self.log.warning("Rejoin %s: %s; checking whether the rule is still there", port, exc)
                self.setup_pause(self.SETUP_SETTLE)
                if self.setup_read(port, "rejoin removal") is not None:
                    raise HelperError(f"{port}: rule still present after removal; not replaced yet."
                                      + (f" {failure}" if failure else ""))
            try:
                self.add_owned(port)
            except RouterError as exc:
                # Do not leave a removed rule missing until the next attempt over one failed request.
                self.log.warning("Rejoin %s: %s; retrying once", port, exc)
                self.setup_pause(self.SETUP_BACKOFF[-1])
                current = self.setup_read(port, "before rejoin retry")
                if current is not None and not self.owns(current, port):
                    raise HelperError(f"{port}: ownership changed before retry.") from exc
                try:
                    self.add_owned(port)
                except RouterError as again:
                    if again.code <= 0:     # no usable answer (reply lost, say): not evidence of a refusal
                        raise
                    raise RegistrationRefused(str(again)) from again
            self.setup_pause(self.SETUP_SETTLE)
            entry = self.setup_read(port, "rejoin readback")
            for state in (self.born, self.last_read, self.failures, self.expires_at):
                state.pop(port, None)
            self.shortened.discard(port)
            self.verify(port, entry, renewed=True)
            self.log.info("Re-registered mapping %s -> %s:%s lease=%ss", port, entry.client, entry.internal, entry.lease)
        if conflicts:
            raise HelperError("Existing mappings left untouched: " + ", ".join(conflicts))
        for port in ports:      # partial coverage is never reported as restored
            self.verify(port, self.setup_read(port, "rejoin final verification"))

    def tick(self):
        # At most one due port per call; pace completed operations, never catch up in a burst.
        if self.stop.is_set() or self.clock() < self.next_io or not self.next_check:
            return
        due = [p for p, at in self.next_check.items() if self.clock() >= at]
        if not due:
            return
        port = min(due, key=lambda p: (p not in self.failures, self.next_check[p]))
        try:
            entry = self.gateway.get(port)
            if not self.ours(entry, port) or not entry.enabled:
                raise HelperError(f"{port}: mapping lost/expired/changed; coverage is no longer complete." + self.history(port))
            self.observe(port, entry)
            if self.stop.is_set():
                return
            renewed = bool(entry.lease and self.clock() >= self.renew_at[port])
            if renewed:
                self.gateway.add(port, self.gateway.lan, self.tag, self.lease)
                self.log.info("Refreshed lease for %s", port)
            self.verify(port, self.UNREAD if renewed else entry, renewed=renewed)
            if self.failures.pop(port, None) is not None:
                self.notices.append(f"UPnP maintenance recovered for {port}.")
                self.log.info("Maintenance recovered for %s", port)
        except RouterError as exc:
            if exc.code not in (-1, -3, -4, 501):
                self.postpone(port)
                raise
            self.transient_errors += 1
            first = port not in self.failures
            since = self.failures.setdefault(port, self.clock())
            self.log.warning("Transient maintenance error %s: %s", port, exc)
            if self.clock() - since >= self.RETRY_WINDOW or self.clock() + 5 >= self.expires_at[port]:
                self.postpone(port)
                raise HelperError(f"{port}: router errors persisted or lease expiry is near.") from exc
            self.next_check[port] = self.clock() + 5
            if first:
                self.notices.append(f"UPnP maintenance DEGRADED for {port}; retrying transient router error. "
                                    "Mapping coverage is not freshly verified.")
        except HelperError:
            self.postpone(port)
            raise
        finally:
            self.next_io = self.clock() + self.IO_GAP

    def postpone(self, port):
        """A failed rule waits its turn, so a Join session that is recovering keeps maintaining the others."""
        self.next_check[port] = self.clock() + self.FAILED_RECHECK

    def history(self, port):
        """Evidence for a lost mapping (Alpha 3.2 network investigation): its age and the last lease the router reported."""
        now = self.clock()
        text = f" The helper requested a {self.lease}s lease; this mapping was {now - self.born.get(port, now):.0f}s old"
        if port in self.last_read:
            at, lease = self.last_read[port]
            text += f"; the router last reported {lease}s remaining {now - at:.0f}s ago."
        else:
            text += "; it was never read back by maintenance."
        return text

    def evidence_begin(self, gateway, transition, started_lan=None):
        """Record router and mapping facts at a change of peer reachability (facts only, no interpretation).
        Runs on the maintenance thread; the per-port read-backs go through the normal paced tick."""
        now = self.clock()
        try:
            wan = gateway.public_ip()
        except Exception as exc:                      # a failed router read is itself evidence
            wan = f"unavailable ({exc})"
        host = urlsplit(getattr(gateway, "url", "") or "").hostname
        lan = local_address_toward(host) if host else "unavailable (no router address)"
        self.log.info("EVIDENCE router at reachability %s: WAN now %s (at start %s); LAN now %s (at start %s); %s mappings owned, "
                      "oldest %.0fs old; failures pending %s",
                      transition.get("kind"), wan, getattr(gateway, "wan", None), lan, getattr(gateway, "lan", None),
                      len(self.born), max((now - at for at in self.born.values()), default=0), len(self.failures))
        for port in list(self.born):
            self.evidence_ports.add(port)
            self.next_check[port] = min(self.next_check.get(port, now), now)

    def observe(self, port, entry):
        now = self.clock()
        if port in self.evidence_ports:
            self.evidence_ports.discard(port)
            age = now - self.born.get(port, now)
            self.log.info("EVIDENCE readback %s: present for %s, lease %ss remaining, mapping %.0fs old", port,
                          entry.client, entry.lease, age)
        self.last_read[port] = (now, entry.lease)
        expected = self.expires_at.get(port, float("inf")) - now
        if entry.lease and port not in self.shortened and entry.lease < expected - self.SHORTENED_MARGIN:
            self.shortened.add(port)
            self.log.warning("Router reports %ss remaining for %s but the helper expected about %.0fs; "
                             "the router may be shortening leases.", entry.lease, port, expected)
        if now >= self.next_summary:
            self.next_summary = now + self.SUMMARY_INTERVAL
            leases = [lease for _, lease in self.last_read.values() if lease]
            age = max((now - at for at in self.born.values()), default=0)
            self.log.info("Maintenance: %s mappings read back; shortest remaining lease %ss; oldest mapping %.0fs old.",
                          len(self.last_read), min(leases) if leases else "n/a", age)

    def cleanup(self, budget=None, abort=None):
        # Graceful exit has no arbitrary size-dependent cutoff. A second Ctrl+C can abort.
        deadline = self.clock() + budget if budget is not None else float("inf")
        problems, verify, pending = [], set(), set(self.owned)
        consecutive_errors = 0

        def interrupted():
            return self.clock() >= deadline or (abort is not None and abort.is_set())

        def operation_error(port, exc):
            nonlocal consecutive_errors
            problems.append(f"{port}: {exc}")
            self.log.error("Cleanup %s failed: %s", port, exc)
            consecutive_errors = consecutive_errors + 1 if isinstance(exc, RouterError) and exc.code < 0 else 0

        # Attempt deletions for all rules before the verification sweep.
        for port in sorted(self.owned, key=lambda p: (p.number != DIAGNOSTIC_PORT, p)):
            if interrupted() or consecutive_errors >= 2:
                break
            try:
                current = self.gateway.get(port)
                if current is None:
                    self.log.info("Cleanup %s: already absent", port)
                elif self.owns(current, port):
                    self.gateway.delete(port)
                    verify.add(port)
                    self.log.info("Deleted %s; readback pending", port)
                else:
                    self.log.warning("Cleanup %s: ownership differs; left untouched", port)
                pending.discard(port)
                consecutive_errors = 0
            except Exception as exc:
                operation_error(port, exc)
        for port in sorted(verify):
            if interrupted() or consecutive_errors >= 2:
                break
            try:
                after = self.gateway.get(port)
                if self.owns(after, port):
                    raise HelperError(f"{port}: deletion readback still shows owned mapping")
                self.log.info("Removal verified %s", port)
                verify.discard(port)
                consecutive_errors = 0
            except Exception as exc:
                operation_error(port, exc)
        unresolved = pending | verify
        if unresolved:
            entries = ", ".join(f"{p} ({'permanent' if self.leases.get(p) == 0 else 'finite/unknown lease'})"
                                for p in sorted(unresolved))
            detail = "Cleanup not verified for: " + entries
            problems.append(detail)
            self.log.error(detail)
            problems.append(f"Inspect the router UPnP table. Remove only entries described {self.tag} "
                            f"and targeting {self.gateway.lan}; permanent rules need manual removal.")
        self.log.info("Tolerated transient maintenance errors: %s", self.transient_errors)
        return problems


def firewall_status():
    """Read only; an unavailable ruleset must never be called an open firewall."""
    if os.name != "posix" or not shutil.which("nft"):
        return "Firewall: not verified. Manually allow the documented game and diagnostic ports."
    try:
        result = subprocess.run(["nft", "-j", "list", "ruleset"], capture_output=True,
                                text=True, timeout=2, check=False)
        if result.returncode:
            return "Firewall: rules could not be read as this user; manual port checks required."
        rules = json.loads(result.stdout).get("nftables", [])
        if any(item.get("chain", {}).get("policy") == "drop" for item in rules):
            return "Firewall: a default-drop policy is present. Check explicit game/diagnostic allowances."
        return "Firewall: no default-drop nftables policy detected; end-to-end reachability remains unverified."
    except (OSError, subprocess.TimeoutExpired, ValueError):
        return "Firewall: check unavailable; manual port checks required."


class PrivateLogHandler(RotatingFileHandler):
    def _open(self):
        return open(self.baseFilename, self.mode, encoding=self.encoding, errors=self.errors,
                    opener=lambda path, flags: os.open(path, flags, 0o600))


def session_logger():
    base = Path(os.environ.get("LOCALAPPDATA", str(Path.home() / ".local" / "state")))
    directory = base / "fallout-tactics-network-helper"
    directory.mkdir(parents=True, exist_ok=True, mode=0o700)
    path = directory / (time.strftime("session-%Y%m%d-%H%M%S-") + secrets.token_hex(3) + ".log")
    log = logging.getLogger("ftcoop." + path.stem)
    log.setLevel(logging.INFO)
    handler = PrivateLogHandler(path, maxBytes=2_000_000, backupCount=1, encoding="utf-8")
    if os.name != "nt":
        path.chmod(0o600)
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
    log.addHandler(handler)
    return log, path


def build_log_archive(path):
    """Snapshot the bounded local log files; destination I/O belongs outside log locks."""
    path = Path(path)
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for candidate in (Path(str(path) + ".1"), path):
            if candidate.exists():
                archive.write(candidate, candidate.name)
    return buffer.getvalue()


def write_log_archive(destination, data):
    target = Path(destination).expanduser()
    # Exclusive creation never replaces an existing file. A failed own write is removed.
    file = open(target, "xb", opener=lambda path, flags: os.open(path, flags, 0o600))
    identity = os.fstat(file.fileno())
    try:
        with file:
            file.write(data)
    except BaseException:
        try:
            current = target.stat()
            if (current.st_dev, current.st_ino) == (identity.st_dev, identity.st_ino):
                target.unlink()
        except OSError:
            pass
        raise


def export_log(path, destination):
    write_log_archive(destination, build_log_archive(path))


def parser():
    result = argparse.ArgumentParser(description=__doc__)
    result.add_argument("mode", nargs="?", choices=("host", "join"))
    result.add_argument("peer", nargs="?", help="Host's IPv4 address in Join mode")
    result.add_argument("--code", help="Host's diagnostic pairing code (otherwise prompted)")
    result.add_argument("--interface", help="Local LAN IPv4 address for MiniUPnPc discovery")
    result.add_argument("--profile", choices=PROFILES, default=DEFAULT_PROFILE,
                        help="standard (reduced, default), documented (full 2300-2400 fallback), diagnostics-only")
    result.add_argument("--allow-permanent", action="store_true", help="Explicitly allow non-expiring router leases")
    result.add_argument("--lease", type=int, default=3600, help="Requested finite lease seconds (60..86400)")
    result.add_argument("--duration", type=float, help="Automatically close after this many seconds (bounded tests)")
    result.add_argument("--export-log", metavar="ZIP", help="Export this session's logs on exit")
    result.add_argument("--check", action="store_true", help="Discover router and check conflicts without adding mappings")
    return result


def main(argv=None):
    args = parser().parse_args(argv)
    if not 60 <= args.lease <= 86400 or (args.duration is not None and not 0 < args.duration <= 86400):
        print("Lease must be 60..86400 seconds; duration must be positive and at most 86400.", file=sys.stderr)
        return 2
    gateway = manager = diagnostics = None
    stop = threading.Event()
    cleanup_abort = threading.Event()
    console_closing = threading.Event()
    previous = {}
    try:
        log, path = session_logger()
    except OSError as exc:
        print(f"Cannot create session log: {exc}", file=sys.stderr)
        return 1
    code = 0
    print("Fallout Tactics COOP Network Helper", flush=True)
    print(f"Session log: {path}", flush=True)
    console_handler = None
    cleanup_done = threading.Event()
    try:
        if os.name == "nt":
            try:
                version = c.WinDLL("ntdll").wine_get_version
                version.restype = c.c_char_p
                runtime = "Wine " + version().decode()
            except AttributeError:
                runtime = "native Windows"
            print(f"Runtime: {runtime}", flush=True)
            log.info("Runtime: %s", runtime)
            # Console close/logoff/shutdown are not Python SIGINT events.
            @c.WINFUNCTYPE(c.c_int, c.c_uint)
            def console_handler(event):
                if event in (2, 5, 6):
                    console_closing.set()
                    stop.set()
                    cleanup_done.wait(4)  # Windows may enforce a short close deadline.
                    return True
                return False
            c.windll.kernel32.SetConsoleCtrlHandler(console_handler, True)
        if not args.mode:
            args.mode = input("Select Host or Join [host]: ").strip().lower() or "host"
        if args.mode not in ("host", "join"):
            raise HelperError("Choose host or join.")
        if args.mode == "join" and not args.check:
            args.peer = args.peer or input("Host IPv4 address: ").strip()
            peer = ipaddress.IPv4Address(args.peer)
            if peer.is_unspecified or peer.is_multicast or peer.is_reserved:
                raise HelperError("Enter a usable host IPv4 address.")
            args.peer = str(peer)
            args.code = args.code or input("Host pairing code: ").strip()
        else:
            args.code = args.code or secrets.token_hex(6)
        if not args.check and (len(args.code) != 12 or any(x not in "0123456789abcdef" for x in args.code)):
            raise HelperError("Pairing code must be the host's 12 lowercase hexadecimal characters.")
        for sig in (signal.SIGINT, signal.SIGTERM):
            def on_signal(*_):
                if stop.is_set():
                    cleanup_abort.set()
                stop.set()
            previous[sig] = signal.signal(sig, on_signal)
        print("Discovering local UPnP router...", flush=True)
        gateway = Gateway(args.interface)
        router = urlsplit(gateway.url).hostname
        log.info("mode=%s router=%s LAN=%s WAN=%s profile=%s", args.mode, router,
                 gateway.lan, gateway.wan, args.profile)
        print(f"Router:       {router} (connected UPnP IGD)\nUPnP:         Available\n"
              f"Host LAN IP:  {gateway.lan}\nPublic IP:    {gateway.wan}", flush=True)
        warning = wan_warning(gateway.wan)
        if warning:
            print("Warning: " + warning, flush=True)
            log.warning(warning)
        firewall = firewall_status()
        print(firewall, flush=True)
        log.info(firewall)
        ports = ([] if args.profile == "diagnostics-only" else profile(args.mode, args.profile))
        ports += [Port(DIAGNOSTIC_PORT, "TCP"), Port(DIAGNOSTIC_PORT, "UDP")]
        if args.check:
            began = time.monotonic()
            for port in ports:
                if gateway.get(port) is not None:
                    print(f"Conflict: {port} already mapped; left untouched.", flush=True)
                    code = 1
            elapsed = time.monotonic() - began
            log.info("Read-only check: %s entries in %.3fs; %.1f ms/request", len(ports), elapsed,
                     elapsed * 1000 / len(ports))
            print(f"Read-only check finished ({len(ports)} entries, {elapsed:.1f}s). No mappings created.", flush=True)
        else:
            from diagnostics import Diagnostics
            # Bind before opening router ports; bind errors cannot leave mappings behind.
            diagnostics = Diagnostics(gateway.lan, args.code, log,
                                      peer=args.peer if args.mode == "join" else None)
            manager = Mappings(gateway, stop, log, args.lease, args.allow_permanent)
            print(f"Creating and verifying {len(ports)} mappings...", flush=True)
            manager.create(ports)
            print(f"UPnP mappings: ACTIVE ({len(ports)}/{len(ports)} verified)", flush=True)
            if args.profile == "diagnostics-only":
                print("Diagnostics-only profile: game ports are NOT configured.", flush=True)
            if args.allow_permanent:
                print("Permanent lease compatibility enabled: crash cleanup cannot be guaranteed.", flush=True)
            if args.mode == "host":
                print(f"Share public IP {gateway.wan} and pairing code {args.code} with your guest.", flush=True)
            print("Helper diagnostics: waiting for peer. Game connectivity: NOT VERIFIED.\n"
                  "Leave this helper running. Launch Fallout Tactics separately.\n"
                  "Press Ctrl+C to close and remove owned mappings.", flush=True)
            diagnostics.start()
            deadline = time.monotonic() + args.duration if args.duration else float("inf")
            while not stop.wait(0.25) and time.monotonic() < deadline:
                manager.tick()
                while manager.notices:
                    print(manager.notices.popleft(), flush=True)
                for message in diagnostics.messages():
                    print(message, flush=True)
    except Interrupted as exc:
        print(str(exc), flush=True)
        log.info("User interrupted setup; cleaning up")
    except (HelperError, OSError, ValueError, EOFError) as exc:
        print(f"Status: FAILED — {exc}", file=sys.stderr, flush=True)
        log.error("Session failed: %s", exc)
        print("Check router UPnP, network isolation and manual firewall allowances. "
              "If direct connectivity remains unavailable, use a VPN fallback.", flush=True)
        code = 1
    except KeyboardInterrupt:
        stop.set()
    except Exception as exc:
        print(f"Status: FAILED — unexpected {type(exc).__name__}; see session log.", file=sys.stderr, flush=True)
        log.error("Unexpected failure: %s: %s", type(exc).__name__, exc)
        code = 1
    finally:
        if diagnostics:
            diagnostics.close()
        if manager:
            print("Removing owned mappings...", flush=True)
            problems = manager.cleanup(budget=3 if console_closing.is_set() else None, abort=cleanup_abort)
            if problems:
                code = 1
                for problem in problems:
                    print("Cleanup warning: " + problem, file=sys.stderr, flush=True)
                print("Some mappings could not be verified absent. Finite leases should expire; "
                      "permanent leases require manual router inspection.", file=sys.stderr, flush=True)
            else:
                print("Cleanup complete: owned mappings absent; unrelated mappings left untouched.", flush=True)
        if gateway:
            gateway.close()
        cleanup_done.set()
        if console_handler:
            c.windll.kernel32.SetConsoleCtrlHandler(console_handler, False)
        for sig, handler in previous.items():
            signal.signal(sig, handler)
        log.info("Session closed exit_code=%s", code)
        for handler in log.handlers:
            handler.flush()
        if args.export_log:
            try:
                export_log(path, args.export_log)
                print(f"Diagnostic logs exported to {args.export_log}", flush=True)
            except (OSError, ValueError) as exc:
                print(f"Log export failed: {exc}", file=sys.stderr)
                code = 1
        for handler in list(log.handlers):
            handler.close()
            log.removeHandler(handler)
    return code


if __name__ == "__main__":
    result = main()
    if getattr(sys, "frozen", False) and len(sys.argv) == 1:
        try:
            input("Press Enter to close this window.")
        except (EOFError, KeyboardInterrupt):
            pass
    sys.exit(result)
