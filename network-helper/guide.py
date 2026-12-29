"""Help / setup-guide content and plain-language error text (no Tk, no networking).

Everything about ports is read from ``network_helper.profile`` at call time, so the guide
stays accurate if a profile changes. app.py only renders these blocks.

A block is ``(style, text)``; styles: title, sub, quote, h2, p, step, note, warn, table.
"""
from __future__ import annotations

import network_helper as nh

TITLE = "FALLOUT TACTICS CO-OP NETWORK HELPER"
SUBTITLE = "Automatic UPnP port forwarding for Fallout Tactics"
SLOGAN = "We set the ports so you don't have to."
MANUAL_TITLE = "BROTHERHOOD COMMUNICATIONS MANUAL"
FOOTER_QUOTE = "Vault-Tec reminds you: unsecured ports are no substitute for proper preparation."

PROFILE_NAMES = {
    "standard": "Standard (reduced)",
    "documented": "Documented (full compatibility)",
    "diagnostics-only": "Diagnostics only (no game ports)",
}
DASH = "–"


def profile_title(name):
    return PROFILE_NAMES.get(name, name)


def ranges(ports):
    """Merge a profile's ports into (protocol, first, last) rows, keeping profile order."""
    rows = []
    for port in ports:
        if rows and rows[-1][0] == port.protocol and port.number == rows[-1][2] + 1:
            rows[-1][2] = port.number
        else:
            rows.append([port.protocol, port.number, port.number])
    return [tuple(row) for row in rows]


def span(first, last):
    return str(first) if first == last else f"{first}{DASH}{last}"


def table(rows, headers=("Protocol", "External port(s)", "Internal port(s)")):
    """Fixed-width table; the guide's text widget uses a monospaced font."""
    body = [(proto, span(a, b), span(a, b)) for proto, a, b in rows]
    widths = [max(len(str(r[i])) for r in [headers, *body]) for i in range(3)]
    def line(cells):
        return "| " + " | ".join(str(c).ljust(w) for c, w in zip(cells, widths)) + " |"
    rule = "+-" + "-+-".join("-" * w for w in widths) + "-+"
    return "\n".join([rule, line(headers), rule, *[line(r) for r in body], rule])


def game_rows(mode, name):
    return [] if name == "diagnostics-only" else ranges(nh.profile(mode, name))


def counts(name):
    """(host game rules, guest game rules) for a profile."""
    if name == "diagnostics-only":
        return 0, 0
    return len(nh.profile("host", name)), len(nh.profile("join", name))


def diag_rows(port):
    return [("TCP", port, port), ("UDP", port, port)]


def effective_profile(name):
    """Manual list for diagnostics-only falls back to the recommended Standard ports."""
    return name if name in ("standard", "documented") else nh.DEFAULT_PROFILE


def manual_blocks(name, diagnostic_port):
    name = effective_profile(name)
    host_n, guest_n = counts(name)
    blocks = [
        ("h2", "AUTOMATIC PORT FORWARDING FAILED?"),
        ("p", "Some routers have UPnP turned off, do not implement it correctly, or refuse automatic "
              "mapping requests. If that happens you can create the same forwards by hand in your router's "
              "Port Forwarding / NAT / Virtual Server settings."),
        ("warn", "Forward to the LOCAL IPv4 address of the computer running Fallout Tactics (for example "
                 "192.168.1.25; run ipconfig and read \"IPv4 Address\"), NOT to your public internet IP. "
                 "Give that PC a DHCP reservation or static local address so the rule keeps pointing at the "
                 "right machine."),
        ("h2", f"PORT LIST · {profile_title(name).upper()} PROFILE"),
        ("p", f"Host computer — {host_n} game rules:"),
        ("table", table(game_rows("host", name))),
        ("p", f"Guest computer — {guest_n} game rules:"),
        ("table", table(game_rows("join", name))),
        ("p", "Optional helper diagnostic mappings — BOTH computers (both players must use the same "
              f"diagnostic port; currently {diagnostic_port}, changeable in Advanced options):"),
        ("table", table(diag_rows(diagnostic_port))),
        ("p", "The diagnostic mappings only let the helpers test each other. They are not a substitute for the "
              "Fallout Tactics game ports above."),
        ("p", "Reading the tables: external and internal ports are the same in every row. TCP and UDP are different "
              "protocols; some routers offer a \"TCP/UDP\" or \"Both\" option, but many need one rule per protocol."),
    ]
    if name == "standard":
        blocks.append(("note", "These are the reduced Standard ports validated in our simulated-NAT laboratory "
                               "(two Wine clients behind Linux NAT routers). Real-router and native-Windows "
                               "compatibility still require testing. If a game fails with only these ports, try the "
                               "Documented profile."))
    else:
        blocks.append(("note", "The Documented profile is the full range from the original manual. It is a compatibility "
                               "fallback: it needs many forwarding entries, and some routers accept only a few dozen. "
                               "Most sessions work with the Standard profile."))
    blocks += [
        ("h2", "MANUAL FORWARDS ALREADY IN PLACE?"),
        ("p", "Once the ports above are forwarded by hand, Fallout Tactics itself does not need this helper: start "
              "the game and connect normally. At present the helper always asks your router for UPnP access before "
              "it starts a session, even in Diagnostics-only mode, so its pairing/diagnostic checks cannot run "
              "when UPnP is unavailable. Use the game's own lobby as the test."),
    ]
    return blocks


def port_list_text(name, diagnostic_port):
    """Plain-text copy of the complete manual forwarding list for a profile."""
    out = [TITLE, f"Manual port forwarding list — {profile_title(effective_profile(name))} profile", ""]
    for style, text in manual_blocks(name, diagnostic_port):
        out.append(text.upper() if style == "h2" else text)
        out.append("")
    return "\n".join(out).rstrip() + "\n"


def overview_blocks():
    s_host, s_guest = counts(nh.DEFAULT_PROFILE)
    d_host, d_guest = counts("documented")
    return [
        ("title", TITLE),
        ("sub", SUBTITLE + "."),
        ("quote", f"\"{SLOGAN}\""),
        ("h2", "WHAT THIS PROGRAM DOES"),
        ("p", "This utility helps two players connect to Fallout Tactics multiplayer over the internet by "
              "automatically asking supported home routers (using UPnP) to forward the network ports the game needs. "
              "It does not replace Fallout Tactics multiplayer, and it does not start the game for you."),
        ("warn", "Run the Network Helper BEFORE launching or joining Fallout Tactics multiplayer. Keep it running "
                 "while you play. When you are finished, click \"Stop & remove mappings\" (or close the window) so "
                 "the helper can remove the router rules it created."),
        ("h2", "TWO DIFFERENT CONNECTIONS"),
        ("p", "1) The helper's own pairing and diagnostic connection: a small TCP/UDP check between the two helpers "
              "on the diagnostic port (both players must use the same one). It only shows that the two computers "
              "can reach each other."),
        ("p", "2) The game connection, made by Fallout Tactics itself on the game ports. Successful diagnostics do "
              "NOT guarantee that the game will connect or that a mission will run. The helper never claims "
              "gameplay works; \"Gameplay\" always says it has not verified it."),
        ("h2", "PORT PROFILES (ADVANCED OPTIONS)"),
        ("p", f"Standard (default, recommended): the reduced set measured in our test lab — Host {s_host} game rules, "
              f"Guest {s_guest}, plus 2 diagnostic rules each."),
        ("p", f"Documented (compatibility): the full range from the original manual — Host {d_host} game rules, "
              f"Guest {d_guest}. Use it only when troubleshooting or if a router insists on it."),
        ("p", "Diagnostics only: maps just the diagnostic port; game ports are NOT configured."),
        ("h2", "THE MAIN WINDOW"),
        ("p", "Router mappings: whether UPnP rules were created and verified on your router. TCP / UDP diagnostics: "
              "the helper-to-helper check. Gameplay: always \"not verified by this helper\". Show activity opens "
              "the detailed log; Export log saves it for troubleshooting."),
    ]


def host_blocks():
    n_host, _ = counts(nh.DEFAULT_PROFILE)
    return [
        ("h2", "HOW TO HOST A GAME"),
        ("step", "1. Launch the Fallout Tactics Co-Op Network Helper (before the game)."),
        ("step", "2. Under \"Choose your role\", select Host a co-op session."),
        ("step", "3. Leave the port profile on Standard unless you are troubleshooting (Advanced options)."),
        ("step", f"4. Click Start hosting. The helper finds your router and asks it, using UPnP, to forward the "
                 f"Host ports ({n_host} game rules plus the diagnostic rules; see Manual ports)."),
        ("step", "5. Wait until Router mappings shows Active with every mapping verified."),
        ("step", "6. Click Copy invite and send your friend the Host IP, pairing code and diagnostic port "
                 "privately. Your friend needs all three."),
        ("step", "7. Open Fallout Tactics: Multiplayer, choose TCP/IP, then Host. Set up your co-op game and wait in "
                 "the lobby."),
        ("step", "8. Your friend connects with the game's normal flow: Multiplayer, TCP/IP, type your Host IP into "
                 "Optional Server IP, press Enter, pick your game, Join."),
        ("step", "9. Keep the helper running for the whole session."),
        ("step", "10. When finished, quit the game, then click Stop & remove mappings."),
        ("note", "The helper's pairing code and diagnostics are separate from the game connection. Passing "
                 "diagnostics is a good sign, not a guarantee."),
    ]


def join_blocks():
    _, n_guest = counts(nh.DEFAULT_PROFILE)
    return [
        ("h2", "HOW TO JOIN A GAME"),
        ("step", "1. Launch the Network Helper before Fallout Tactics."),
        ("step", "2. Under \"Choose your role\", select Join a host."),
        ("step", "3. Enter the Host's public IPv4 address and the 12-character pairing code from the invite. "
                 "Use the same diagnostic port as the Host (Advanced options)."),
        ("step", f"4. Click Connect to host. The helper maps the guest ports ({n_guest} game rules plus the "
                 "diagnostic rules) and starts the diagnostic exchange with the Host."),
        ("step", "5. Check TCP / UDP diagnostics. Each helper tests its own direction, so look at both screens."),
        ("step", "6. Open Fallout Tactics and go to Multiplayer, then TCP/IP."),
        ("step", "7. Type the Host's IP into Optional Server IP, press Enter, select the Host's game and Join "
                 "using the original game interface."),
        ("step", "8. Keep the helper running while you play."),
        ("note", "Automatic reconnection: if a working connection fails several checks in a row, the Join helper "
                 "repeats Join by itself with the same settings and retries until the connection checks pass again. "
                 "Allow a few minutes. You do not need to press anything, and the game is not restarted. Press Stop to end the session "
                 "and the retries."),
        ("step", "9. When finished, quit the game, then click Stop & remove mappings."),
        ("warn", "Guests need forwarded ports too: during joining the Host opens a connection back to you. If UPnP "
                 "is unavailable on your router, forward the Guest ports by hand (Manual ports tab)."),
        ("note", "The pairing/diagnostic connection belongs to the helper. The game connection is made separately "
                 "by Fallout Tactics. Diagnostics alone do not prove the game will work."),
    ]


def troubleshooting_blocks():
    return [
        ("h2", "TROUBLESHOOTING"),
        ("p", "UPnP unavailable — Check that UPnP is enabled in your router, that you are not on guest Wi-Fi or "
              "a VPN, then try again. If it still fails, use the manual port list."),
        ("p", "Host not visible — On the Host check the Host IP you gave out, that TCP 47624 is forwarded, and "
              "that TCP 2300 (and its neighbours) is forwarded to BOTH computers: the connection runs in both "
              "directions."),
        ("p", "Lobby works, but the game fails or crashes at mission start — Check the Host's UDP game ports "
              "(Standard: UDP 2350–2353) and your local firewall (allow Fallout Tactics on private and public "
              "networks)."),
        ("p", "Port already in use — Fallout Tactics uses the next free port if its first choice is taken (for "
              "example TCP 2301 and UDP 2351). The Standard profile has four ports of headroom per group; if more "
              "are occupied, close other DirectPlay games or choose the Documented compatibility profile."),
        ("p", "Connection lost during play (Guest) — The helper shows \"reconnecting automatically\" and repeats "
              "Join: first re-registering the router rules in place, then replacing them one at a time. Leave it "
              "running. If it keeps failing, check that the Host's helper is still active. A Host who restarted "
              "the helper has a new pairing code: press Stop, enter the new code and connect again. If your public IP "
              "address changed, the Host must stop and start hosting again."),
        ("p", "Diagnostics succeed, but the game does not — The helper's probes use their own port. They prove "
              "the two helpers can talk, not that the game connection or a mission will work."),
        ("p", "Manual forwarding still fails — Check Windows Firewall, any second router in front of yours "
              "(double NAT), and whether your ISP uses carrier-grade NAT (your router's WAN address is private or "
              "starts with 100.64–100.127). Port forwarding cannot fix every network; an existing VPN is a "
              "fallback."),
        ("h2", "MORE DETAIL"),
        ("p", "Show activity opens the full technical log, and Export log saves a ZIP of this session's logs "
              "(network addresses included; read it before sharing). Error messages are shown in plain language "
              "with the original technical text beside them."),
    ]


# ---- plain-language error text -------------------------------------------------------------

FRIENDLY = (
    (("no connected upnp",),
     "Your router did not answer automatic port forwarding (UPnP). Turn UPnP on in its settings, avoid guest "
     "Wi-Fi or a VPN, then try again, or use the manual port list in Help."),
    (("only permanent", "permanent lease", "code 725", "--allow-permanent"),
     "Your router only accepts permanent port-forwarding rules. Open Advanced options, enable Permanent-lease "
     "compatibility, then start again."),
    (("code 728", "table is full"),
     "Your router's port-forwarding table is full. Remove old entries in the router, or use the Standard profile "
     "(fewer ports)."),
    (("code 606", "denied upnp"),
     "Your router refused the request (UPnP permission denied). Check its UPnP/security settings."),
    (("existing mappings left untouched", "mapping conflict", "code 718", "appeared during setup"),
     "Some of these ports are already forwarded on your router by something else. The helper never changes "
     "rules it did not create. Remove those rules or free the ports, then try again."),
    (("cannot verify host lan address",),
     "The helper could not tell which network adapter reaches your router. Open Advanced options and enter your "
     "computer's local IPv4 address under LAN interface."),
    (("leases are too short",),
     "Your router grants port-forwarding leases that are too short for this profile. Use the Standard profile or "
     "enable Permanent-lease compatibility if your router allows it."),
    (("mapping lost", "ownership changed", "errors persisted", "verification failed"),
     "Your router dropped or changed one of the helper's port rules, so the helper closed safely. Start again; if "
     "it repeats, check the router and use Show activity for details."),
    (("adapter unavailable",),
     "The helper's networking component could not load. Re-extract the ZIP and run the .exe from a normal folder."),
)


def friendly_message(text):
    """The plain-language explanation for a recognised error, else None."""
    lowered = text.lower()
    for needles, message in FRIENDLY:
        if any(needle in lowered for needle in needles):
            return message
    return None


def friendly_error(text):
    """Plain-language explanation with the full technical text kept beside it.

    Unrecognised errors are returned unchanged so nothing is hidden.
    """
    message = friendly_message(text)
    return text if message is None else f"{message} (Technical detail: {text})"
