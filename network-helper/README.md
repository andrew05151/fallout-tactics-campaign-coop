# Fallout Tactics Co-Op Network Helper

*Automatic UPnP port forwarding for Fallout Tactics. "We set the ports so you don't have to."*

A lightweight Windows application for preparing a Fallout Tactics connection, in a Pip-Boy-style
window. **Double-click the `.exe`.** Never used UPnP or port forwarding? Click **HELP / SETUP GUIDE**
(top right): a built-in offline manual covers hosting, joining, manual router forwarding with the
exact ports for your selected profile, and troubleshooting.

Host and Join, connection status, pairing details, and diagnostic logs are all in the window. No
terminal, arguments, Python installation, router password, or administrator launch is required for
normal use.

## Play together

1. **Host:** choose **Host** and click **Start hosting**. Wait for every mapping
   to be verified. Click **Copy invite** and send it privately to your friend.
2. **Guest:** choose **Join**, enter the host's public IPv4 address and pairing
   code, then click **Connect to host**.
3. Check TCP/UDP diagnostic results on **both** helpers. Each tests its direction;
   incoming probes and round-trip replies are displayed separately.
4. Leave both helpers running. Launch Fallout Tactics yourself. The host creates
   a multiplayer game; the guest uses its normal Direct TCP/IP interface.
5. Click **Stop & remove mappings**, or close the window. Cleanup stays visible
   until the helper has attempted removal and readback of its own rules.

**Router mappings**, **TCP/UDP diagnostics**, and **gameplay** have separate
statuses. A successful helper connection never claims gameplay has been tested.
Opening the application alone does not discover the router or create mappings.

## Automatic reconnection (Guest, 0.4.0)

If the router drops a rule, or a working connection fails several checks in a row, the **Join** helper repeats
Join by itself with the same settings: it re-registers the rules in place first, replaces them one at a time only
if that is not enough, verifies the result and retries until it works or you press **Stop**. Allow a few minutes.
The game is not touched. Details and limits: [automatic recovery](docs/AUTO_RECOVERY.md).

## Status and troubleshooting

- The window displays router, LAN/public addresses, host pairing code, peer,
  TCP/UDP replies, median round-trip latency, and observed UDP probe loss.
- **Show activity** opens the timestamped details. **Export log…** saves only the
  current session's log files to a new ZIP. Logs include network addresses but
  no pairing codes or game traffic; inspect them before sharing.
- UPnP must be available on both routers for this automatic workflow. Guest Wi-Fi
  isolation, upstream NAT/CGNAT, and firewall restrictions can prevent connectivity.
  The helper explains errors and never changes firewall settings. Use an existing
  VPN as a fallback when direct networking cannot work.
- **Default game ports (0.3.0, "standard" profile), measured in a NAT test lab:** Host maps
  TCP 47624, TCP 2300–2303 and UDP 2350–2353 (9 rules); a guest maps TCP 2300–2303 (4 rules);
  each also maps the diagnostic TCP+UDP port (Host 11 total, Guest 6 total). Version 0.2.2 mapped
  205/204. The full documented range (TCP/UDP 2300–2400) remains available in Advanced options
  as **compatibility** profile if a router or session needs it. Evidence and limits:
  [port research](docs/PORT_RESEARCH.md).
- **Advanced options** provides diagnostic-only mode, lease duration, interface
  selection, and explicit permanent-lease compatibility. Finite leases are the
  default. Permanent rules cannot expire after a crash; use only when required.
- The diagnostic port defaults to 47625 and can be changed in Advanced options.
  Both players must use the same diagnostic port (54321 passed the reported
  Windows 11 ↔ Arch/Wine external diagnostic test); the host invitation includes it.
  Use the updated helper on both computers when changing it. This setting does
  not change the game's documented port profile.
- Version **0.2.1** retries transient mapping reads up to three times, with short
  backoff and setup pacing. The full compatibility profile takes roughly a minute
  plus router response time; the default 9/4-rule profile takes a few seconds; Stop remains available. An unreadable rule is
  never treated as absent or ready.
- Existing mappings are never adopted. Conflicts and incomplete coverage fail
  clearly. Failed cleanup lists the exact unresolved rules; check the activity
  log and router. Power loss or ending the process in Task Manager can prevent
  cleanup; finite leases provide the fallback.

The helper never launches or modifies the game, tunnels game traffic, or requests
router credentials. Pairing codes are sent unencrypted by the small probe protocol;
they are not game passwords or an encrypted connection.

## Files and platform

The installer of Fallout Tactics Co-op contains this program (version 0.4.0) and opens it from the launcher. It is
unsigned; Windows may display a publisher notice. Windows 11 is the target. On Linux the Windows program runs under Wine.

[Automatic recovery](docs/AUTO_RECOVERY.md) · [Port research](docs/PORT_RESEARCH.md) · [Networking limitations](docs/NETWORKING.md) · [Build instructions](docs/BUILD.md)
