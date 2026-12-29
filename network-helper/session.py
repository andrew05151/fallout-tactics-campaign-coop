"""GUI session lifecycle. Networking stays off the window's event thread."""
from __future__ import annotations

from collections import deque
from dataclasses import dataclass
import ipaddress
import logging
from pathlib import Path
import secrets
import threading
import time
from urllib.parse import urlsplit

from diagnostics import Diagnostics
from network_helper import (DEFAULT_PROFILE, DIAGNOSTIC_PORT, PROFILES, Gateway, HelperError, Interrupted,
                            Mappings, Port, RegistrationRefused, build_log_archive, firewall_status, profile,
                            session_logger, wan_warning, write_log_archive)
from recovery import Recovery


@dataclass(frozen=True)
class Options:
    mode: str = "host"
    peer: str = ""
    code: str = ""
    port_profile: str = DEFAULT_PROFILE
    allow_permanent: bool = False
    interface: str = ""
    lease: int = 3600
    diagnostic_port: int = DIAGNOSTIC_PORT

    def validate(self):
        if self.mode not in ("host", "join"):
            raise HelperError("Choose Host or Join.")
        if self.port_profile not in PROFILES:
            raise HelperError("Choose a supported port profile.")
        if not 60 <= self.lease <= 86400:
            raise HelperError("Lease duration must be between 60 and 86400 seconds.")
        if not 1 <= self.diagnostic_port <= 65535:
            raise HelperError("Diagnostic ports must be between 1 and 65535.")
        if any(p.number == self.diagnostic_port for p in profile("host", "documented")):
            raise HelperError("Choose a diagnostic port outside the game port profile.")
        if self.interface:
            try:
                ipaddress.IPv4Address(self.interface)
            except ValueError as exc:
                raise HelperError("Enter a valid local IPv4 address, or leave the interface blank.") from exc
        if self.mode == "join":
            try:
                address = ipaddress.IPv4Address(self.peer)
                if address.is_unspecified or address.is_multicast or address.is_reserved or address.is_loopback:
                    raise ValueError("unusable address")
            except ValueError as exc:
                raise HelperError("Enter the IPv4 address displayed by your host's helper.") from exc
            if len(self.code) != 12 or any(x not in "0123456789abcdef" for x in self.code):
                raise HelperError("Enter the host's 12-character pairing code.")


class Events:
    """Bounded queue: terminal state is newest, log history cannot grow forever."""
    def __init__(self):
        self.items = deque(maxlen=2000)
        self.lock = threading.Lock()

    def put(self, event):
        with self.lock:
            self.items.append(event)

    def drain(self, limit=300):
        with self.lock:
            return [self.items.popleft() for _ in range(min(limit, len(self.items)))]


class EventLog(logging.Handler):
    def __init__(self, events):
        super().__init__()
        self.events = events
        self.setFormatter(logging.Formatter("%(asctime)s  %(message)s", datefmt="%H:%M:%S"))

    def emit(self, record):
        self.events.put({"kind": "log", "text": self.format(record)})


class NetworkSession:
    def __init__(self, options):
        options.validate()
        self.options = options
        self.events = Events()
        self.stop = threading.Event()
        self.done = threading.Event()
        self.path = None
        self.log = None
        self.thread = None
        self.export_lock = threading.Lock()
        self.gateway = self.manager = self.diagnostics = None   # owned by the worker thread
        self.stage = "discovery"                                # how far the latest rejoin got
        self.stranded = False                                   # permanent rules may be on another network's router

    def start(self):
        if self.thread is not None:
            raise RuntimeError("This session has already been started")
        # A normal close keeps the GUI/process alive until this worker finishes cleanup.
        self.thread = threading.Thread(target=self.run, name="network-session", daemon=False)
        self.thread.start()

    def cancel(self):
        self.stop.set()

    def event(self, kind, **values):
        self.events.put({"kind": kind, **values})

    def cancelled(self):
        if self.stop.is_set():
            raise Interrupted("Stopped by player.")

    def export(self, destination):
        """Only the bounded local snapshot holds locks; destination writes never do."""
        with self.export_lock:
            if self.path is None:
                raise HelperError("Start a session before exporting its diagnostic log.")
            handlers = list(self.log.handlers) if self.log else []
            for handler in handlers:
                handler.acquire()
            try:
                for handler in handlers:
                    handler.flush()
                data = build_log_archive(self.path)
            finally:
                for handler in reversed(handlers):
                    handler.release()
        write_log_archive(destination, data)

    def network_event(self, gateway):
        warning = wan_warning(gateway.wan)
        firewall = firewall_status()
        self.log.info(firewall)
        if warning:
            self.log.warning(warning)
        self.event("network", router=urlsplit(gateway.url).hostname, lan=gateway.lan,
                   public=gateway.wan, warning=warning or "", firewall=firewall)

    def open_diagnostics(self, code):
        port = self.options.diagnostic_port
        return Diagnostics(self.gateway.lan, code, self.log,
                           peer=self.options.peer if self.options.mode == "join" else None,
                           port=port, peer_port=port, event_sink=lambda event: self.events.put(event))

    def report(self, notices):
        for notice in notices:
            self.log.info("RECOVERY %s: %s", notice["state"], notice["text"])
            self.event("recovery", **notice)

    def rejoin(self, ports, code, replace):
        """Repeat what Join does, with the same settings and this session's mapping ownership: discover the
        router, register and verify the mappings, reopen diagnostics. Nothing is torn down first."""
        self.stage = "discovery"
        previous = self.gateway
        fresh = Gateway(self.options.interface or None)
        if self.stop.is_set():
            fresh.close()
            self.cancelled()
        found, expected = urlsplit(fresh.url).hostname, urlsplit(previous.url).hostname
        if found != expected:
            self.note_network(True)
            # Adopting it would strand this session's rules on the first router.
            fresh.close()
            raise HelperError(f"A different router answered ({found}, not {expected}); left unused. If this PC changed "
                              "networks, press Stop and Join again.")
        if fresh.wan != previous.wan:
            self.log.warning("RECOVERY public IP changed from %s to %s. The host only accepts the address it first "
                             "saw: ask the host to stop and start hosting if this does not recover.", previous.wan, fresh.wan)
        changed = (fresh.wan, fresh.lan) != (previous.wan, previous.lan)
        self.note_network(changed)
        if changed and self.stranded:
            # Routers often share an address. Permanent rules must not be stranded on another network's router.
            fresh.close()
            raise HelperError("The network addresses changed while permanent rules are in use; left unchanged. "
                              "Press Stop and check the previous router's UPnP table.")
        self.manager.adopt(fresh)
        self.gateway = fresh
        try:
            previous.close()
        except Exception as exc:
            self.log.warning("RECOVERY previous router session did not close cleanly: %s", exc)
        self.network_event(fresh)
        self.stage = "mappings"
        self.manager.rejoin(ports, replace)
        self.stage = "diagnostics"
        self.cancelled()
        if self.diagnostics is not None:
            old, self.diagnostics = self.diagnostics, None
            old.close()
        self.cancelled()                    # closing takes a moment: Stop may have been pressed meanwhile
        self.diagnostics = self.open_diagnostics(code)   # assigned first, so teardown closes it even if start fails
        self.cancelled()
        self.diagnostics.start()

    def note_network(self, changed):
        """Remember a network change while permanent rules exist; seeing the original network again clears it."""
        self.stranded = changed and 0 in self.manager.leases.values()

    def recover(self, recovery, ports, code):
        self.report(recovery.tick())
        due = recovery.due()
        if due is None:
            return
        replace, notices = due
        self.report(notices)
        try:
            self.rejoin(ports, code, replace)
        except Interrupted:
            raise
        except Exception as exc:            # a failed attempt must never end the session; retry later
            why = str(exc) if isinstance(exc, HelperError) else f"{type(exc).__name__}: {exc}"
            self.report(recovery.attempted(why, self.stage, isinstance(exc, RegistrationRefused)))
        else:
            self.report(recovery.attempted())

    def maintain(self, recovery, ports, code):
        """The active session: mapping maintenance, evidence logging and (Join only) automatic recovery."""
        while not self.stop.wait(.25):
            if recovery is not None:
                if self.diagnostics is not None:
                    for result in self.diagnostics.drain_rounds():
                        self.report(recovery.probe(result))
                self.recover(recovery, ports, code)
            try:
                self.manager.tick()     # continues during recovery, so unaffected rules do not expire
            except Interrupted:
                raise
            except HelperError as exc:
                if recovery is None:
                    raise
                self.log.warning("Maintenance failed: %s", exc)
                self.report(recovery.mapping_failure(str(exc)))
            if self.diagnostics is not None:
                for transition in self.diagnostics.drain_transitions():
                    self.manager.evidence_begin(self.gateway, transition)
                # Text is already delivered by the log handler. Drain the legacy console queue.
                list(self.diagnostics.messages())
            while self.manager.notices:
                self.event("maintenance", degraded=bool(self.manager.failures), text=self.manager.notices.popleft())

    def run(self):
        self.gateway = self.manager = self.diagnostics = None
        error, problems = "", []
        code = secrets.token_hex(6) if self.options.mode == "host" else self.options.code
        count = 0
        try:
            with self.export_lock:
                self.log, self.path = session_logger()
                self.log.addHandler(EventLog(self.events))
            self.event("log_path", path=str(self.path))
            self.cancelled()
            self.event("state", state="discovering", text="Finding your router…")
            gateway = self.gateway = Gateway(self.options.interface or None)
            self.cancelled()
            self.log.info("mode=%s router=%s LAN=%s WAN=%s profile=%s diagnostic_port=%s", self.options.mode,
                          urlsplit(gateway.url).hostname, gateway.lan, gateway.wan, self.options.port_profile, self.options.diagnostic_port)
            self.network_event(gateway)
            ports = [] if self.options.port_profile == "diagnostics-only" else profile(self.options.mode, self.options.port_profile)
            ports += [Port(self.options.diagnostic_port, "TCP"), Port(self.options.diagnostic_port, "UDP")]
            # Bind before any router writes, just as in the accepted console helper.
            self.diagnostics = self.open_diagnostics(code)
            self.cancelled()
            self.manager = Mappings(gateway, self.stop, self.log, self.options.lease,
                                    self.options.allow_permanent,
                                    progress=lambda current, total: self.event("progress", current=current, total=total))
            self.event("state", state="mapping", text=f"Creating and verifying {len(ports)} mappings…")
            self.manager.create(ports)
            self.cancelled()
            count = len(ports)
            self.diagnostics.start()
            # Pairing details are a UI event only; never put the code in a log message.
            self.event("active", count=count, mode=self.options.mode, public=gateway.wan,
                       code=code, profile=self.options.port_profile)
            # Only the Guest recovers automatically; Host behaviour is unchanged.
            self.maintain(Recovery() if self.options.mode == "join" else None, ports, code)
        except Interrupted:
            if self.log:
                self.log.info("Session stopped by player")
        except Exception as exc:
            error = str(exc) if isinstance(exc, (HelperError, OSError, ValueError)) else (
                f"Unexpected {type(exc).__name__}. Export the session log for troubleshooting.")
            error = error.replace("--allow-permanent", "Advanced → Permanent-lease compatibility")
            if self.log:
                self.log.error("Session failed: %s: %s", type(exc).__name__, exc)
            self.event("error", text=error)
        finally:
            self.event("state", state="stopping", text="Removing owned mappings… Please keep this window open.")
            gateway, manager, diagnostics = self.gateway, self.manager, self.diagnostics
            if diagnostics is not None:
                try:
                    diagnostics.close()
                except Exception as exc:
                    if self.log:
                        self.log.error("Diagnostic socket cleanup failed: %s", exc)
                    problems.append(f"Diagnostic sockets could not close cleanly: {exc}")
            if self.stranded:
                problems.append("The network changed while permanent rules were in use, so their removal cannot be "
                                f"proven. Inspect the first router's UPnP table for entries described {manager.tag}.")
            if manager is not None:
                try:
                    problems.extend(manager.cleanup())
                except Exception as exc:
                    problems.append(f"Mapping cleanup could not be completed: {exc}")
            if gateway is not None:
                try:
                    gateway.close()
                except Exception as exc:
                    problems.append(f"Router session could not close cleanly: {exc}")
            if self.log:
                for problem in problems:
                    self.log.error(problem)
                self.log.info("Session closed: cleanup_verified=%s error=%s mappings_active_before_stop=%s",
                              not problems, bool(error), count)
                with self.export_lock:
                    for handler in list(self.log.handlers):
                        try:
                            handler.close()
                        except Exception as exc:
                            problems.append(f"Session log could not close cleanly: {exc}")
                        finally:
                            self.log.removeHandler(handler)
            self.event("finished", error=error, cleanup_ok=not problems, problems=problems,
                       path=str(self.path) if self.path else "")
            self.done.set()
