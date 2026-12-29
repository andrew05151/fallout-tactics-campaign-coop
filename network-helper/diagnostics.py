"""Small bounded diagnostic exchange. Never carries or proxies game traffic."""
from __future__ import annotations

import hmac
import json
import os
import queue
import secrets
import socket
import statistics
import threading
import time

MAX_PACKET = 512


def encode(kind, code, nonce):
    return json.dumps({"v": 1, "kind": kind, "code": code, "nonce": nonce},
                      separators=(",", ":")).encode()


def decode(data, code):
    if len(data) > MAX_PACKET:
        return None
    try:
        message = json.loads(data)
        if (not isinstance(message, dict) or message.get("v") != 1 or
                not isinstance(message.get("code"), str) or
                not hmac.compare_digest(message["code"], code) or
                message.get("kind") not in ("ping", "pong") or
                not isinstance(message.get("nonce"), str) or
                len(message["nonce"]) != 24 or
                any(x not in "0123456789abcdef" for x in message["nonce"])):
            return None
        return message
    except (ValueError, TypeError, UnicodeError):
        return None


class Diagnostics:
    HEARTBEAT = 600
    def __init__(self, lan, code, log, peer=None, port=47625, peer_port=None,
                 interval=30, samples=5, timeout=0.7, event_sink=None):
        self.lan, self.code, self.log = lan, code, log
        self.peer, self.port, self.peer_port = peer, port, peer_port or port
        self.interval, self.samples, self.timeout = interval, samples, timeout
        self.stop = threading.Event()
        self.events = queue.Queue(maxsize=100)
        self.lock = threading.Lock()
        self.pending = {}
        self.received = set()
        self.threads = []
        self.event_sink = event_sink
        # Evidence only (0.3.2): plain counters, no behaviour depends on them.
        self.started = time.monotonic()
        self.inbound = {"TCP": [0, None], "UDP": [0, None]}   # valid pings seen: count, last monotonic time
        self.rejected = [0, None, ""]                            # pings from a non-pinned address: count, last time, last address
        self.udp_dropped = 0                                     # valid UDP pings dropped by the 20/s limiter
        self.tcp_errors = 0
        self.outbound = [0, 0]                                   # complete probes, incomplete probes
        self.consecutive_failures = 0
        self.last_good = None
        self.reachable = None                                    # None until the first probe
        self.transitions = []
        self.next_heartbeat = self.started + self.HEARTBEAT
        # Read by the Join helper's automatic recovery.
        self.peer_tcp_at = None                                  # last accepted incoming TCP check from the peer
        self.rounds = []                                         # finished probe rounds not yet drained
        self.tcp = self.udp = None
        try:
            self.tcp = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            if os.name == "posix":
                self.tcp.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            self.tcp.bind((lan, port))
            self.port = self.tcp.getsockname()[1]
            self.peer_port = peer_port or self.port
            self.tcp.listen(4)
            self.tcp.settimeout(0.2)
            self.udp = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            self.udp.bind((lan, self.port))
            self.udp.settimeout(0.2)
        except BaseException:
            self.close()
            raise

    def emit(self, message, event=None):
        self.log.info(message)
        try:
            self.events.put_nowait(message)
        except queue.Full:
            pass
        if event is not None and self.event_sink:
            self.event_sink(event)

    def messages(self):
        while True:
            try:
                yield self.events.get_nowait()
            except queue.Empty:
                return

    def note_inbound(self, protocol, address):
        with self.lock:
            entry = self.inbound[protocol]
            entry[0] += 1
            entry[1] = time.monotonic()

    @staticmethod
    def ago(moment, now):
        return "never" if moment is None else f"{now - moment:.0f}s ago"

    def facts(self):
        """One line of plain facts for the evidence log: counters and ages, no interpretation."""
        now = time.monotonic()
        with self.lock:
            tcp, udp = self.inbound["TCP"], self.inbound["UDP"]
            rejected = self.rejected
            return (f"session {now - self.started:.0f}s old; inbound valid pings TCP {tcp[0]} (last {self.ago(tcp[1], now)}), "
                    f"UDP {udp[0]} (last {self.ago(udp[1], now)}); pings from a non-pinned address {rejected[0]}"
                    f"{' (last ' + rejected[2] + ' ' + self.ago(rejected[1], now) + ')' if rejected[0] else ''}; "
                    f"UDP pings dropped by the rate limit {self.udp_dropped}; TCP accept/read errors {self.tcp_errors}; "
                    f"outbound probes complete {self.outbound[0]}, incomplete {self.outbound[1]}, "
                    f"consecutive incomplete {self.consecutive_failures}, last complete {self.ago(self.last_good, now)}; "
                    f"sockets open TCP={self.tcp is not None and self.tcp.fileno() != -1} "
                    f"UDP={self.udp is not None and self.udp.fileno() != -1}; pinned peer {self.peer}")

    def record_probe(self, good):
        """Account one finished probe round; returns a transition record on a change of reachability."""
        now = time.monotonic()
        before = self.reachable
        with self.lock:
            self.outbound[0 if good else 1] += 1
            self.consecutive_failures = 0 if good else self.consecutive_failures + 1
            if good:
                self.last_good = now
            self.reachable = good
        # A transition needs the previous state; the very first probe only sets the baseline.
        if before is None or before == good:
            return None
        record = {"kind": "recovered" if good else "lost", "at": now}
        with self.lock:
            self.transitions.append(record)
        return record

    def drain_transitions(self):
        with self.lock:
            records, self.transitions = self.transitions, []
        return records

    def record_round(self, result):
        with self.lock:
            self.rounds.append({"at": time.monotonic(), "tcp_received": result["tcp_received"],
                                "udp_received": result["udp_received"], "inbound_tcp": self.peer_tcp_at})
            del self.rounds[:-20]

    def drain_rounds(self):
        with self.lock:
            rounds, self.rounds = self.rounds, []
        return rounds

    def set_peer(self, address, protocol):
        with self.lock:
            if self.peer and self.peer != address:
                self.rejected[0] += 1
                self.rejected[1] = time.monotonic()
                self.rejected[2] = address
                return False
            self.peer = address
            first = protocol not in self.received
            self.received.add(protocol)
        if first:
            self.emit(f"Peer {address}: inbound {protocol} diagnostic received (pairing code matched).",
                      {"kind": "peer", "ip": address, "protocol": protocol})
        return True

    def tcp_server(self):
        while not self.stop.is_set():
            try:
                connection, address = self.tcp.accept()
            except socket.timeout:
                continue
            except OSError as exc:
                if self.stop.is_set() or self.tcp.fileno() == -1:
                    return
                self.tcp_errors += 1
                self.emit(f"Diagnostic TCP accept error; retrying: {exc}")
                self.stop.wait(0.2)
                continue
            with connection:
                try:
                    connection.settimeout(1)
                    # Total frame deadline stops a slow sender from holding this single worker.
                    start = time.monotonic()
                    data = bytearray()
                    while len(data) <= MAX_PACKET and time.monotonic() - start < 1:
                        connection.settimeout(max(.001, 1 - (time.monotonic() - start)))
                        byte = connection.recv(1)
                        if not byte or byte == b"\n":
                            break
                        data.extend(byte)
                    else:
                        continue
                    if byte != b"\n":
                        continue
                    message = decode(data, self.code)
                    if message and message["kind"] == "ping":
                        self.note_inbound("TCP", address[0])
                    if message and message["kind"] == "ping" and self.set_peer(address[0], "TCP"):
                        with self.lock:
                            self.peer_tcp_at = time.monotonic()
                        connection.sendall(encode("pong", self.code, message["nonce"]) + b"\n")
                except (OSError, ValueError):
                    self.tcp_errors += 1
                    continue

    def udp_server(self):
        window, count = time.monotonic(), 0
        while not self.stop.is_set():
            try:
                data, address = self.udp.recvfrom(MAX_PACKET + 1)
                now = time.monotonic()
                if now - window >= 1:
                    window, count = now, 0
                message = decode(data, self.code)
                if not message:
                    continue
                count += 1
                if count > 20:
                    if message["kind"] == "ping":
                        self.udp_dropped += 1
                    continue
                if message["kind"] == "ping":
                    self.note_inbound("UDP", address[0])
                    # Reply only to the datagram's source; no supplied callback addresses.
                    if self.set_peer(address[0], "UDP"):
                        self.udp.sendto(encode("pong", self.code, message["nonce"]), address)
                else:
                    with self.lock:
                        pending = self.pending.get(message["nonce"])
                        if pending and address == pending[0]:
                            pending[1].set()
            except socket.timeout:
                continue
            except OSError:
                if self.stop.is_set():
                    return

    def probe(self, peer):
        tcp_times, udp_times = [], []
        for _ in range(self.samples):
            if self.stop.is_set():
                return None
            nonce = secrets.token_hex(12)
            begin = time.monotonic()
            try:
                with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as connection:
                    connection.settimeout(self.timeout)
                    connection.bind((self.lan, 0))
                    connection.connect((peer, self.peer_port))
                    connection.sendall(encode("ping", self.code, nonce) + b"\n")
                    # Each response is tiny. Per-read timeouts are bounded by a total deadline.
                    response = bytearray()
                    deadline = begin + self.timeout
                    while len(response) <= MAX_PACKET:
                        remaining = deadline - time.monotonic()
                        if remaining <= 0:
                            raise OSError("Diagnostic TCP response timed out")
                        connection.settimeout(remaining)
                        byte = connection.recv(1)
                        if byte == b"\n":
                            break
                        if not byte:
                            raise OSError("Diagnostic TCP response closed")
                        response.extend(byte)
                    else:
                        raise OSError("Oversized diagnostic reply")
                    message = decode(response, self.code)
                    if message and message["kind"] == "pong" and message["nonce"] == nonce:
                        tcp_times.append((time.monotonic() - begin) * 1000)
            except OSError:
                pass
            nonce, event = secrets.token_hex(12), threading.Event()
            with self.lock:
                self.pending[nonce] = ((peer, self.peer_port), event)
            begin = time.monotonic()
            try:
                self.udp.sendto(encode("ping", self.code, nonce), (peer, self.peer_port))
                if event.wait(self.timeout):
                    udp_times.append((time.monotonic() - begin) * 1000)
            except OSError:
                pass
            finally:
                with self.lock:
                    self.pending.pop(nonce, None)
        return {"tcp_received": len(tcp_times), "udp_received": len(udp_times),
                "samples": self.samples,
                "tcp_median_ms": statistics.median(tcp_times) if tcp_times else None,
                "udp_median_ms": statistics.median(udp_times) if udp_times else None}

    def probe_loop(self):
        while not self.stop.is_set():
            with self.lock:
                peer = self.peer
            if not peer:
                self.stop.wait(0.2)
                continue
            if self.event_sink:
                self.event_sink({"kind": "probing", "ip": peer})
            result = self.probe(peer)
            if result is None or self.stop.is_set():
                return
            count = result["samples"]
            tcp, udp = result["tcp_received"], result["udp_received"]
            good = tcp == count and udp == count
            details = []
            for protocol in ("tcp", "udp"):
                value = result[f"{protocol}_median_ms"]
                details.append(f"{protocol.upper()} RTT {value:.1f} ms" if value is not None else
                               f"{protocol.upper()} RTT unavailable")
            self.emit(f"Local -> {peer}: TCP {tcp}/{count}, UDP {udp}/{count}; "
                      f"UDP probe loss {(count - udp) / count:.0%}; {', '.join(details)}. "
                      f"{'Diagnostic exchange VERIFIED in this direction' if good else 'Diagnostic exchange INCOMPLETE/interrupted'}. "
                      "Reverse direction is tested independently by the peer. Game connectivity: NOT VERIFIED.",
                      {"kind": "probe", "ip": peer, **result})
            transition = self.record_probe(good)
            self.record_round(result)
            if transition:
                self.emit(f"EVIDENCE reachability {transition['kind']}: {self.facts()}")
            elif time.monotonic() >= self.next_heartbeat:
                self.next_heartbeat = time.monotonic() + self.HEARTBEAT
                self.emit(f"EVIDENCE heartbeat: {self.facts()}")
            if not good:
                self.emit("Check the peer's helper, pairing code, UPnP and manual firewall allowances. "
                          "If direct connectivity remains unavailable, use a VPN fallback.")
            self.stop.wait(self.interval)

    def start(self):
        for worker in (self.tcp_server, self.udp_server, self.probe_loop):
            def guarded(function=worker):
                try:
                    function()
                except Exception as exc:
                    if not self.stop.is_set():
                        self.emit(f"Diagnostic worker {function.__name__} FAILED: {type(exc).__name__}: {exc}. "
                                  "Diagnostic connectivity is not verified; restart the helper.",
                                  {"kind": "diagnostic_error", "text": f"{function.__name__} stopped. Restart the session."})
            thread = threading.Thread(target=guarded, daemon=True)
            thread.start()
            self.threads.append(thread)

    def close(self):
        self.stop.set()
        with self.lock:
            for _, event in self.pending.values():
                event.set()
        for sock in (self.tcp, self.udp):
            if sock:
                sock.close()
        deadline = time.monotonic() + 2
        for thread in self.threads:
            thread.join(max(0, deadline - time.monotonic()))
