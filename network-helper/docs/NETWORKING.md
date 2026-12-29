# Networking details

Normal use is through the graphical Host/Join window. Profiles, finite leases, and compatibility are available under
**Advanced options** in the application.

## What the statuses mean

- **UPnP mappings ACTIVE:** every requested rule was read back with this run's
  unique description, actual LAN target, matching internal port, and enabled state.
- **Diagnostic exchange VERIFIED in this direction:** all five TCP exchanges and
  five UDP round trips to the peer succeeded in that sample. The other helper
  independently tests the reverse direction. Both show incoming peer connections.
  Results repeat about every 30 seconds; interruptions and sample loss are reported.
  The paired peer's IP is pinned for the session; restart/re-pair if it changes.
- **Game connectivity NOT VERIFIED:** always remains distinct. Diagnostics use
  different ports and do not prove DirectPlay lobby entry or gameplay.

There is no automatic all-clear based on UPnP. Loss is **observed UDP probe loss**
in a small sample, not a measurement of game packet loss. RTT is a median of
successful round trips (TCP includes connecting), not one-way latency. Local or
same-LAN tests do not prove internet connectivity or router hairpin support.

## Profiles and ports

The [original Fallout Tactics manual, printed p. 11](https://shared.fastly.steamstatic.com/store_item_assets/steam/apps/38420/manuals/Fallout_tactics_manual_EN.pdf)
documents inbound host TCP 47624 and TCP/UDP 2300–2400, with inbound TCP/UDP
2300–2400 on clients too. Initial TCP 47624 is outbound on the client.

| Mode | Game mappings | Separate diagnostic mappings | Total |
| --- | --- | --- | --- |
| Host, default `standard` | TCP 47624; TCP 2300–2303; UDP 2350–2353 | TCP/UDP selected port | 11 |
| Join, default `standard` | TCP 2300–2303 | TCP/UDP selected port | 6 |
| Host, `documented` (compatibility) | TCP 47624; TCP/UDP 2300–2400 | TCP/UDP selected port | 205 |
| Join, `documented` (compatibility) | TCP/UDP 2300–2400 | TCP/UDP selected port | 204 |
| Diagnostics only (Advanced) | None; **not game-ready coverage** | TCP/UDP selected port | 2 |

The `standard` profile is derived from measured traffic, not from the manual alone
(see [PORT_RESEARCH.md](PORT_RESEARCH.md)): the game uses TCP 47624 for discovery, TCP 2300 for its
session connections in **both** directions, and UDP 2350 for game data. The guest does need an
inbound TCP mapping, because the host connects back to it; it does not need inbound UDP. Four
slots per sub-range cover DirectPlay's measured one-step fallback when a port is already taken.
If the game or a second DirectPlay program already holds all four, DirectPlay selects an unmapped
port and joining fails with "A connection to the game failed": switch to the `documented`
compatibility profile. The historical "2300–2310" shortcut does **not** work for this game: its UDP
data port 2350 lies outside it. These measurements came from two Wine clients in a Linux NAT lab;
they do not prove consumer-router or internet behaviour. Diagnostic-only mode and the
documented range are unchanged. Command line: `--profile standard|documented|diagnostics-only`.

The shared diagnostic port defaults to 47625. Set **Advanced options → Diagnostic
port** to the same value on both helpers; 54321 passed the reported external
diagnostic test. The host's Copy invite includes it; the guest enters it manually.
Both TCP and UDP use that port. Values 1–65535 are accepted, except the documented
game ports 2300–2400 and 47624. Changing it does not alter any game mapping.

A 3600-second lease is the default one-hour request. The helper honors shorter readback
leases and renews around half-life. Maintenance handles at most one due port per
half-second, with ownership checks scheduled about every two minutes (a full
profile can take longer to sweep). Leases too short to maintain the requested
number of rules at that conservative rate are refused explicitly.
Some routers return error 725 or silently use permanent leases. The default
refuses them and rolls back. If needed, explicitly choose compatibility mode:

Open **Advanced options**, then select **Permanent-lease compatibility**.

This still requests finite leases first. Only error 725 permits a permanent retry.
Permanent mappings cannot expire after a crash. **Use Stop or close the window, and inspect cleanup
warnings.** No silent fallback to permanent rules or an incomplete smaller range.

## Router and firewall limitations

- UPnP must be enabled and permitted on the actual router. Discovery can be blocked
  by guest Wi-Fi isolation, multicast restrictions, a VPN route, or local filtering.
  The optional LAN interface field in Advanced selects a discovery interface when necessary. The
  helper also checks that MiniUPnPc's chosen LAN address matches the socket route
  to the discovered router; loopback, link-local, and mismatching virtual addresses
  are rejected. Wine and Windows discovery still need their own validation.
- A private, shared CGNAT (100.64/10), or otherwise nonpublic WAN address produces
  a warning. UPnP cannot open the ISP's upstream NAT. Even a public-looking router
  IP does not establish external reachability. IPv4 only; no IPv6 pinholes.
- Finite lease support and mapping-table capacity vary. A conflict, denied request,
  unsupported entry, expiry, or lost ownership fails the session during setup, and on a
  Host at any time, and removes its own rules. An active **Join** session instead keeps
  running and recovers ([automatic recovery](AUTO_RECOVERY.md)); the "closes the session"
  statements below apply to Host sessions. Existing entries, including entries pointing at this
  same PC, are never adopted. Failed cleanup is reported, not hidden.
  Transient maintenance read/HTTP failures show DEGRADED and retry for up to about
  60 seconds, bounded by the last known lease expiry; persistent failure closes
  the session. An ambiguous specific read is never itself absence. On MiniUPnPc unknown
  error, the adapter enumerates at most 4096 entries; only an explicit 713 end
  with no matching external port/protocol proves absence. Matching entries,
  malformed responses, other errors and exhaustion stay unverified. This does
  not provide atomicity, and enumeration can be slow on a large table.
- Forwarding exposes any application listening on those forwarded ports on this
  computer. Use any game profile only while playing; close the helper afterward.
- A unique per-run description, LAN address, and internal port identify ownership.
  If a router truncates/rewrites descriptions, verification refuses success; an
  unidentifiable rule is left for finite expiry or explicit manual inspection.
  UPnP IGD has no atomic compare-and-create/delete operation: another controller
  changing a rule between the immediate read and write is an unavoidable race.
  Do not run competing helpers/controllers for the same external ports.
- Normal Stop and window-close cleanup attempts every owned rule without a fixed
  profile-size deadline. The window stays open while cleanup completes. Deletions
  precede a final readback sweep. If two consecutive network failures indicate an
  unreachable router, cleanup stops and lists the exact unverified ports and
  ownership description. A failed cleanup blocks a new session in that window;
  export the log and inspect the listed router rules before restarting. Closing
  with an unresolved warning requires explicit acknowledgement.
  Task Manager termination, power loss, logoff/shutdown deadlines and SIGKILL can
  prevent cleanup. Finite leases should expire; permanent rules need manual care.
- No firewall is changed. Windows/Linux filtering is not proven permissive by
  mapping creation. If tests fail, check manual inbound allowances for the helper
  TCP/UDP selected diagnostic port (default 47625; tested 54321) and the game's documented ports, and outbound permissions. Wine
  uses the Linux firewall. No administrator password is requested.
- Both helpers presently need usable UPnP for this automatic workflow. Guest-side
  NAT restrictions may prevent reverse diagnostics even if a game client could
  connect outbound. Two helpers behind the same router will conflict on external
  ports; local automated tests use isolated loopback ports and mock mappings.
- If direct networking remains unavailable, use an existing VPN as a fallback.
  This helper does not install, configure, or implement one.

## Logs and troubleshooting

Timestamped logs show mode, LAN/WAN addresses, mapping results, conflicts, probes,
latency, interruptions, and verified cleanup. Logs are stored at:
`%LOCALAPPDATA%\fallout-tactics-network-helper\session-*.log` on Windows/Wine.
Each session retains up to two roughly 2 MB files. Old sessions remain until you
delete them. **Export log…** exports only the current session and its rotation,
refusing to overwrite an existing file. It works during a session or after Stop. Logs contain network addresses;
inspect them before sharing. Pairing codes and game traffic are not logged.

No packet capture is performed. No privileged capture is required. A future
optional capture must be bounded and filter only the documented game ports.

## Build and tests

See [BUILD.md](BUILD.md) for the isolated Windows build.
The native Linux adapter is a development aid; the distributed product is the
Windows executable.
