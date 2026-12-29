# Automatic Join recovery (0.4.0)

During internet play the Guest's helper connection failed about every 20 minutes. Pressing Stop and Join again
fixed it, usually without interrupting the game. The Join helper now does this itself. Host behaviour is
unchanged, the probe protocol is unchanged (an older Host works), and the router-side cause is not solved.

## What Join does (and what recovery repeats)

1. Discover the router through UPnP (control URL, LAN and public address).
2. Bind the diagnostic TCP and UDP sockets.
3. Check each rule is free, add it, read it back, then read all rules again.
4. Start probing the Host; maintenance re-reads rules about every 120 s and renews leases.

Join sends the Host nothing but those probes. A manual re-Join is **Stop** (delete this session's rules, close
sockets) followed by the four steps. Recovery repeats steps 1, 3, 2 and 4 inside the running session, keeping
the same settings, pairing code and ownership tag.

## When it starts

* **A mapping is lost or maintenance fails** (immediately). Before 0.4.0 this ended the session.
* **3 consecutive failed probe rounds** (about 37 s apart). A round fails only if something that worked earlier
  in this session now gets nothing: no TCP replies, no UDP replies, or no incoming TCP check from the Host for
  75 s. Partial loss does not count; a connection that never worked is left alone. Incoming checks matter
  because a router that stops forwarding can leave the Guest's own outbound probes succeeding.

## Attempts

* In place: each rule that is absent or still ours is added again. **Nothing is deleted** (exception: a rule
  still pointing at this PC's earlier LAN address). Then the diagnostic sockets are reopened.
* Replace (delete and add, one rule at a time): only after a verified in-place attempt did not restore the
  connection, or the router twice refused a registration; after that on every third attempt only.
* Success needs every rule read back and, if a peer had been seen, a good probe round newer than the attempt,
  including a new incoming check, within 90 s.
* Otherwise retry after 30, 60, 120, then every 300 s (at most 60 s while a rule may be missing).
* **Stop** or closing the window ends it at the next step and removes this session's rules as before.
* A rule owned by anything else is never touched. A different router answering is refused.

Status is shown in the window; the log has `RECOVERY` lines (pairing codes are never logged).

## Evidence for the design

In one recorded Guest session all probes were 5/5 until, 22 minutes after setup, maintenance found the TCP 2301
mapping lost; cleanup then found 2301-2303 already absent while 2300 and the diagnostic rules remained. The session
ended with an error and removed the rest. It is one recorded episode, so the probe-based trigger remains for other
failure forms. `test_recorded_guest_failure_is_repaired_without_ending_the_session` replays it.

## Expected timing

* Lost rule: noticed at the next maintenance read (up to about 2 minutes), repaired within seconds.
* Rules listed but not working: about 2-3 minutes to confirm, then up to 90 s to verify; if in-place is not
  enough, replacement follows 30 s later (about 5 minutes in all).

## Limits

* Not yet run against a real router, on native Windows, or during gameplay.
* A Host who restarts the helper has a new pairing code: the Guest must Stop and Join with it.
* If the Guest's public IP changes, the Host (which pins the first address) must restart hosting.
* UPnP has no atomic check-and-delete; replacement shares that race with ordinary Stop.
* With permanent leases, a network change is reported as unverified cleanup. A switch with no recovery attempt
  before Stop behaves as 0.3.2 did.
* If a probe worker thread dies, the existing "restart the session" error is shown; recovery does not cover it.
* The retry message can show the original delay after a retry was moved earlier.

## Tests

`tests/test_recovery.py`: decision rules, in-place and replace registration, the session loop (detection,
repeated failures, Stop during wait/discovery/registration/socket restart, the recorded episode) and real
diagnostic sockets on two loopback addresses with a simulated router. GUI cases are in `tests/test_gui.py`.
