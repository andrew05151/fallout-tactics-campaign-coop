# Fallout Tactics direct-IP ports: documented vs. measured

Research date: 2026-11-11/12. Helper baseline: v0.2.2. Result: **version 0.3.0 maps 9 game rules for a Host and 4 for a
guest by default, instead of 203/202.** External (real-internet) reliability is still
**unverified** by this research.

## 1. What the documentation says

| Source | Statement | Scope |
| --- | --- | --- |
| Fallout Tactics manual p. 11 | Host inbound TCP 47624, then TCP and UDP 2300–2400; same range for clients | Original game, Direct TCP/IP |
| [Microsoft KB 240429](https://infania.net/misc/kbarchive/kb/240/Q240429/index.html), "DirectX 7 method" | Initial TCP 47624 (client outbound / host inbound); subsequent TCP+UDP 2300–2400, inbound and outbound, both roles. No subsets, no NAT notes in this section | DirectPlay 4 / DX7 |
| [MS-DPL4CS Transport](https://learn.microsoft.com/en-us/openspecs/windows_protocols/mc-dpl4cs/e61a374b-be48-42a1-9fd4-c7a6efbd8b4b) | DirectPlay 4 clients MUST use TCP/UDP 2300–2400; enumeration to the host MUST go to 47624; broadcasts to 255.255.255.255 | DirectPlay 4 protocol |
| DirectX 9 SDK "DirectPlay and Ports" (documentation.help mirror; page returned 403 to our fetcher, content as summarised by search) | DirectPlay 8 default 2302–2400, DPNSVR 6073, 47624 "deprecated" enumeration, 2234 reserved | **DirectPlay 8 — not what this game uses** |
| Microsoft KB for Age of Empires III and similar | "UDP 2300–2310" | Game-specific advice, not a DirectPlay rule |

The 2300–2310 figure is therefore **game-specific folklore, not a DirectPlay specification**, and the
DirectPlay 8 and GameSpy Arcade requirements (6073, 2234, 2302+) do not apply to direct-IP
play of this DirectPlay 4 game. The measurements below show that 2300–2310 is in fact
**insufficient** for this game.

## 2. Measurement method

The capture tools and raw captures are not part of this repository. Everything ran unprivileged inside a user + network namespace lab
(`unshare -Urnm`), so nothing touches the real network or router:

```
host PC 192.168.1.2 ── router R1 (WAN 198.51.100.10) ──┐
                                                       ├── "internet" hub
guest PC 192.168.2.2 ── router R2 (WAN 203.0.113.20) ──┘
```

R1/R2 are Linux conntrack NAT routers: masquerade outbound, **drop unsolicited inbound unless an
explicit DNAT forward exists**, exactly the behaviour a UPnP/port-forward profile has to satisfy.
The guest types the host's *public* address, as a real player does. Each client is an
independent Wine process (separate prefix, display, game directory, namespace and IP) running
an early instrumented build of the co-op mod with native DirectPlay. Packets are captured
as headers only (AF_PACKET → pcap) on both NICs and both router WAN
sides; sockets are sampled at 1 Hz with `ss -tuanp`. Stage markers separate lobby, discovery/join,
ready/start, gameplay, exit and shutdown.

Scenario (every run): (1) host opens the Direct TCP/IP lobby; (2) guest enters the host IP,
discovers and joins; (3) guest Ready, host Start, both finish recruits (empty purchases) and enter
the mission; (4) both issue independent movement orders (verified visually on both screens);
(5) guest exits to the main menu — the host shows that the guest has left the game and the debrief; the host
exits as well; (6) both reach the main menu and the clients are terminated.

Limits: a Linux-NAT lab with two Wine clients on one machine **does not prove consumer-router
behaviour, Windows behaviour, UPnP behaviour, or internet reachability**. Combat was not
exercised (no hostile actor is reachable in the bounded scenario); game state travels through the
same DirectPlay send path as movement, but combat-specific traffic is **untested**. The mission was
left by "Exit to main", not by completing its objective. Raw pcaps are not committed.

## 3. What the game actually uses (no NAT, then NAT)

Identical in all passing runs (flat network, full-profile NAT, reduced NAT, and fresh-process
repeats; 8 independent launches of the host/guest pair):

| Role | Listening sockets that carried game traffic | Other sockets (no inbound traffic seen) |
| --- | --- | --- |
| Host | **TCP 47624** and UDP 47624 (`dplaysvr.exe`); **TCP 2300**, **UDP 2350** (`BOS.exe`) | ~6 dynamic UDP sockets (e.g. 49175, 54039, 29500); UDP 47624 broadcast at lobby open |
| Guest | **TCP 2300**, **UDP 2350** | ~4 dynamic UDP sockets |

| Flow | Direction | Volume in a ~3.5 min session | Needed behind NAT? |
| --- | --- | --- | --- |
| Enumeration, TCP 47624 | guest → host, short connections repeated every few seconds (52-byte request) | tiny | **Yes** (run L) |
| Enumeration, UDP 47624 | guest → host, one 52-byte datagram per attempt | tiny | **No** (never forwarded in the passing reduced runs; session still listed) |
| Session TCP, host → guest:2300 | host opens a long-lived connection **to the guest**, ~10 packets / 1.2 kB | tiny | **Yes — guest needs inbound TCP 2300** (run A) |
| Session TCP, guest → host:2300 | guest opens a second connection to the host, ~9 packets / 0.7 kB | tiny | **Yes** (run J) |
| Game data, UDP 2350 ↔ 2350 | both ways, source and destination both 2350 | 249 packets each way; 4.4 kB guest→host, 16.8 kB host→guest | **Yes on the host** (runs H, K); the guest needs **no** inbound UDP mapping because it sends first and the router's connection tracking admits the replies |

Outside the documented range: outbound UDP to the gateway at 1900 (SSDP) and 2234 from
`BOS.exe`/`dplaysvr.exe` (DirectPlay's NAT helper probing for UPnP), plus the LAN-only broadcast
to 255.255.255.255:47624. No traffic on 6073, 2302–2400 outside TCP 2300 / UDP 2350, or any other port
was seen. The lab routers do not answer SSDP, so whether the game itself requests UPnP
mappings on a real router is **unverified** (it could explain why an earlier internet join
worked with a closed guest helper; this is a hypothesis, not a finding).

Port selection is deterministic: DirectPlay binds TCP from 2300 upward and UDP from 2350 upward.
With TCP 2300/UDP 2350 pre-occupied it moved to **TCP 2301 / UDP 2351**; with three taken it used
**2303 / 2353**; with TCP 2300–2303 taken it used 2304. Two clients on one machine therefore
use consecutive ports: the same-host run (X5) listened on TCP 2300/2301 and UDP 2350/2351, with a
single shared TCP+UDP 47624 listener, and completed all stages. A first same-host attempt (not kept as
evidence) failed with "Disconnected from TCP/IP" on both clients because my lab namespace had no
default route; adding one fixed it, so DirectPlay's TCP/IP service evidently needs a routable
default interface. That was a lab setup error, not a port finding.

## 4. Ablation results (NAT lab, full scenario each)

| Run | Host forwards | Guest forwards | Result |
| --- | --- | --- | --- |
| nat-full | TCP 47624, TCP+UDP 2300–2400 | TCP+UDP 2300–2400 | **PASS** — all stages (v0.2.2 profile equivalent) |
| A | TCP 47624, TCP 2300, UDP 2350 | none | **FAIL** — guest server list stays empty; host's TCP connect to guest:2300 is dropped |
| G | TCP 47624, TCP 2300, UDP 2350 | TCP 2300 | **PASS** — all stages |
| H | TCP 47624, TCP+UDP 2300–2310 | TCP+UDP 2300–2310 | **FAIL** — lobby/join work over TCP, UDP 2350 never answered (10 datagrams each way), both clients crash at mission start |
| J | TCP 47624, UDP 2350 | TCP 2300 | **FAIL** — session listed, join: "A connection to the game failed" |
| K | TCP 47624, TCP 2300 | TCP 2300 | **FAIL** — same UDP failure and crash as H; no TCP fallback |
| L | TCP 2300, UDP 2350 | TCP 2300 | **FAIL** — no session listed |
| X1 | standard host set, 3 ports pre-occupied per sub-range | standard guest set, 3 TCP ports occupied | **PASS** — game moved to TCP 2303 / UDP 2353 |
| X2 | standard host set, host TCP 2300–2303 occupied | standard guest set | **FAIL** — game bound TCP 2304 (unmapped): "A connection to the game failed" |
| X3 | standard host set | standard guest set | **PASS** — fresh processes, all stages |
| X5 (same host, no NAT) | — | — | **PASS** — second client used TCP 2301 / UDP 2351 |

## 5. Resulting profiles

| Profile | Host mappings | Guest mappings | Notes |
| --- | --- | --- | --- |
| Measured minimum (not shipped alone) | TCP 47624, TCP 2300, UDP 2350 (3) | TCP 2300 (1) | exact ports of a default session; fails if another DirectPlay application already holds 2300/2350 |
| **standard (default, 0.3.0)** | TCP 47624, TCP 2300–2303, UDP 2350–2353 (**9**) | TCP 2300–2303 (**4**) | adds headroom for DirectPlay's one-step fallback (verified to the edge, X1) |
| documented (compatibility) | TCP 47624, TCP+UDP 2300–2400 (203) | TCP+UDP 2300–2400 (202) | v0.2.2 behaviour, for routers/sessions that need it |
| diagnostics-only | none | none | unchanged |

Add 2 mappings (TCP+UDP) per helper for the unchanged diagnostic port (default 47625; 54321
also tested by the players). **Totals: Host 11, Guest 6** — about a quarter of the ~40
entries one player's router accepted, versus 205/204 before.

Evidence for each removed mapping: UDP 47624 (runs G, X3 passed without it); guest UDP (runs G, X3
passed without it); TCP/UDP 2301–2349 and 2304–2400 except the 2350 group (never used except by
fallback, X1/X2). Evidence for each retained mapping: TCP 47624 (L), host TCP 2300 (J), host UDP
2350 (H, K), guest TCP 2300 (A). Headroom entries are retained on evidence from X1/X2 and the
occupied-port measurement, not because a default session needs them.

## 6. Open items

* **Real-internet validation on two machines was not part of this research.**
* Real UPnP behaviour of the reduced profile (mapping creation/cleanup, error 402/725 handling on
  real routers) is covered by the existing mock tests only; no live router was touched in this work.
* Windows-native DirectPlay might choose ports differently from Wine's native-DirectPlay install;
  the lab cannot say. The compatibility profile exists for that case.
* Combat traffic and a completed-objective mission exit were not exercised.
* Consumer routers may be stricter or looser than Linux conntrack (port-restricted cone vs.
  symmetric NAT). Symmetric NAT on the guest could break UDP 2350 return traffic regardless of mappings.
