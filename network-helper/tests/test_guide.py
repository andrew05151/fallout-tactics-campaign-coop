"""Help-guide content and error wording: pure logic, no Tk or network (runs on any platform)."""
import unittest
from unittest.mock import patch

import guide
import network_helper as nh


def text_of(blocks):
    return "\n".join(body for _style, body in blocks)


class RangeTests(unittest.TestCase):
    def test_ranges_follow_profile_order_and_merge_contiguous_ports(self):
        rows = guide.ranges(nh.profile("host", "standard"))
        self.assertEqual(rows, [("TCP", 47624, 47624), ("TCP", 2300, 2303), ("UDP", 2350, 2353)])
        self.assertEqual(guide.ranges(nh.profile("join", "standard")), [("TCP", 2300, 2303)])
        full = guide.ranges(nh.profile("host", "documented"))
        self.assertEqual(full, [("TCP", 47624, 47624), ("TCP", 2300, 2400), ("UDP", 2300, 2400)])
        self.assertEqual(guide.ranges(nh.profile("join", "documented")), [("TCP", 2300, 2400), ("UDP", 2300, 2400)])

    def test_table_has_requested_columns_and_ranges(self):
        table = guide.table(guide.game_rows("host", "standard"))
        self.assertIn("Protocol", table)
        self.assertIn("External port(s)", table)
        self.assertIn("Internal port(s)", table)
        for row in ("47624", "2300–2303", "2350–2353"):
            self.assertIn(row, table)
        self.assertEqual(guide.span(54321, 54321), "54321")


class ManualGuideTests(unittest.TestCase):
    def test_standard_manual_matches_active_profile(self):
        text = text_of(guide.manual_blocks("standard", 54321))
        self.assertIn("AUTOMATIC PORT FORWARDING FAILED?", text)
        self.assertIn("NOT to your public internet IP", text)
        self.assertIn("DHCP reservation", text)
        self.assertIn("Host computer — 9 game rules", text)
        self.assertIn("Guest computer — 4 game rules", text)
        self.assertIn("54321", text)
        self.assertIn("simulated-NAT laboratory", text)
        self.assertIn("Real-router and native-Windows compatibility still require testing", text)
        self.assertIn("TCP and UDP are different protocols", text)
        self.assertIn("not a substitute for the Fallout Tactics game ports", text)

    def test_documented_manual_lists_the_full_range(self):
        text = text_of(guide.manual_blocks("documented", 47625))
        self.assertIn("2300–2400", text)
        self.assertIn("Host computer — 203 game rules", text)
        self.assertIn("Guest computer — 202 game rules", text)
        self.assertNotIn("simulated-NAT laboratory", text)
        self.assertIn("compatibility fallback", text)

    def test_ports_are_read_from_the_profile_not_hardcoded(self):
        # Change the profile definition: the guide must follow it (counts and ranges), proving nothing is hardcoded.
        with patch.object(nh, "STANDARD_TCP", range(2400, 2406)), patch.object(nh, "STANDARD_UDP", range(2460, 2463)):
            text = text_of(guide.manual_blocks("standard", 47625))
            listing = guide.port_list_text("standard", 47625)
            self.assertEqual(guide.counts("standard"), (10, 6))
        self.assertIn("2400\u20132405", text)
        self.assertIn("2460\u20132462", text)
        self.assertIn("Host computer \u2014 10 game rules", text)
        self.assertIn("Guest computer \u2014 6 game rules", text)
        self.assertNotIn("2300\u20132303", text)
        self.assertIn("2400\u20132405", listing)
        self.assertEqual(guide.counts("standard"), (9, 4))  # restored after the patch

    def test_diagnostics_only_shows_the_recommended_ports(self):
        self.assertEqual(guide.effective_profile("diagnostics-only"), "standard")
        self.assertIn("2350–2353", guide.port_list_text("diagnostics-only", 47625))
        self.assertEqual(guide.counts("diagnostics-only"), (0, 0))

    def test_copyable_port_list_is_complete_plain_text(self):
        for name, marker in (("standard", "Standard (reduced)"), ("documented", "Documented (full compatibility)")):
            listing = guide.port_list_text(name, 54321)
            self.assertIn(marker, listing)
            for heading in ("Host computer", "Guest computer", "diagnostic mappings"):
                self.assertIn(heading, listing)
            self.assertIn("| TCP      | 54321", listing)
            self.assertIn("| UDP      | 54321", listing)

    def test_manual_text_explains_existing_limits_honestly(self):
        text = text_of(guide.manual_blocks("standard", 47625))
        self.assertIn("always asks your router for UPnP", text)
        self.assertIn("Diagnostics-only", text)


class ContentTests(unittest.TestCase):
    def test_overview_names_the_product_and_the_run_order(self):
        text = text_of(guide.overview_blocks())
        self.assertIn("FALLOUT TACTICS CO-OP NETWORK HELPER", text)
        self.assertIn("Automatic UPnP port forwarding for Fallout Tactics", text)
        self.assertIn("We set the ports so you don't have to.", text)
        self.assertIn("BEFORE launching or joining", text)
        self.assertIn("does not replace Fallout Tactics multiplayer", text)
        self.assertIn("do NOT guarantee", text)
        self.assertEqual(guide.MANUAL_TITLE, "BROTHERHOOD COMMUNICATIONS MANUAL")
        self.assertTrue(guide.FOOTER_QUOTE.startswith("Vault-Tec reminds you"))

    def test_host_and_join_steps_use_the_real_control_names(self):
        host, join = text_of(guide.host_blocks()), text_of(guide.join_blocks())
        for name in ("Host a co-op session", "Start hosting", "Copy invite", "Stop & remove mappings", "Standard"):
            self.assertIn(name, host)
        for name in ("Join a host", "Connect to host", "pairing code", "Stop & remove mappings", "Optional Server IP"):
            self.assertIn(name, join)
        self.assertIn("separate from the game connection", host)
        self.assertIn("Diagnostics alone do not prove", join)
        self.assertEqual(sum(1 for style, _ in guide.host_blocks() if style == "step"), 10)
        self.assertEqual(sum(1 for style, _ in guide.join_blocks() if style == "step"), 9)

    def test_troubleshooting_covers_each_requested_problem(self):
        text = text_of(guide.troubleshooting_blocks())
        for topic in ("UPnP unavailable", "Host not visible", "Lobby works", "Port already in use",
                      "Diagnostics succeed, but the game does not", "Manual forwarding still fails",
                      "double NAT", "carrier-grade NAT", "Documented compatibility profile"):
            self.assertIn(topic, text)
        self.assertIn("cannot fix every network", text)


class FriendlyErrorTests(unittest.TestCase):
    def test_known_failures_get_plain_language_and_keep_technical_text(self):
        cases = {
            "No connected UPnP Internet Gateway Device (code -1). UPnP may be disabled": "did not answer automatic port forwarding",
            "Create TCP 2300: Router accepts only permanent leases; see --allow-permanent (code 725)": "Permanent-lease compatibility",
            "Create TCP 2300: Router mapping table is full (code 728)": "table is full",
            "Existing mappings left untouched: TCP 2300": "already forwarded",
            "Cannot verify host LAN address 10.0.0.5: router route uses 10.0.0.9": "LAN interface",
        }
        for technical, expected in cases.items():
            shown = guide.friendly_error(technical)
            self.assertIn(expected, shown)
            self.assertIn(technical, shown)
            self.assertNotIn("--allow-permanent", shown.split("(Technical detail")[0])

    def test_unrecognised_errors_are_returned_unchanged(self):
        self.assertEqual(guide.friendly_error("UPnP unavailable"), "UPnP unavailable")
        self.assertIsNone(guide.friendly_message("something new"))


if __name__ == "__main__":
    unittest.main()
