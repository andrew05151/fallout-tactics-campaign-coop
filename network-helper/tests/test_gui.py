"""Real Tk widget tests; opt in when a desktop or Xvfb is available."""
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

from session import Events


class FakeSession:
    def __init__(self, options):
        self.options = options
        self.events = Events()
        self.path = None
        self.started = False
        self.cancelled = False

    def start(self):
        self.started = True

    def cancel(self):
        self.cancelled = True


@unittest.skipUnless(os.environ.get("FT_HELPER_GUI_TESTS") == "1", "GUI desktop test not enabled")
class GuiTests(unittest.TestCase):
    def setUp(self):
        import tkinter as tk
        import app as app_module
        from app import App
        self.am = app_module
        self.root = tk.Tk()
        self.app = App(self.root, session_factory=FakeSession)
        self.root.title("GUI validation — no router access")
        self.root.update()

    def tearDown(self):
        if not self.app.destroyed:
            self.app.destroy()

    def activate(self):
        self.app.start()
        self.app.handle({"kind": "active", "count": 205, "mode": "host", "public": "8.8.4.4",
                         "code": "abcdef123456", "profile": "documented"})

    def test_launch_is_idle_and_both_roles_are_obvious(self):
        self.assertIsNone(self.app.session)
        self.assertFalse(self.app.active)
        self.assertEqual([str(b.cget("text")) for b in self.app.role_buttons], ["Host a co-op session", "Join a host"])
        self.assertEqual(self.app.game.get(), "Not verified by this helper")
        self.assertIn("disabled", self.app.copy_button.state())

    def test_custom_diagnostic_port_reaches_session_and_invite(self):
        self.app.diagnostic_port.set("54321")
        self.app.start()
        self.assertEqual(self.app.session.options.diagnostic_port, 54321)
        self.app.handle({"kind": "active", "count": 2, "mode": "host", "public": "8.8.4.4",
                         "code": "a" * 12, "profile": "diagnostics-only"})
        self.app.copy_invite()
        self.assertIn("Host diagnostic port: 54321", self.root.clipboard_get())
        self.assertIn("disabled", self.app.diagnostic_entry.state())
        self.app.handle({"kind": "finished", "error": "", "cleanup_ok": True, "problems": [], "path": ""})
        self.app.mode.set("join")
        self.app.role_changed()
        self.app.peer.set("8.8.4.4")
        self.app.code.set("a" * 12)
        self.app.start()
        self.assertEqual(self.app.session.options.diagnostic_port, 54321)
        self.assertEqual(self.app.session.options.mode, "join")

    def test_advanced_port_and_done_controls_fit(self):
        self.app.toggle_advanced()
        self.root.update()
        bottom = self.app.advanced_window.winfo_rooty() + self.app.advanced_window.winfo_height()
        for widget in (self.app.diagnostic_entry, self.app.permanent_check,
                       self.app.advanced.winfo_children()[-1]):
            self.assertTrue(widget.winfo_ismapped())
            self.assertLessEqual(widget.winfo_rooty() + widget.winfo_height(), bottom)
        self.app.hide_advanced()

    def test_window_title_header_and_help_are_prominent(self):
        self.assertEqual(self.am.APP_NAME, "Fallout Tactics Co-Op Network Helper")
        self.assertIn(self.am.APP_NAME, self.app.advanced_window.title())
        self.assertIn(self.am.APP_NAME, self.app.activity_window.title())
        self.assertEqual(self.app.help_button.cget("text"), "HELP / SETUP GUIDE")
        self.assertTrue(self.app.help_button.winfo_ismapped())
        self.root.update()
        right_edge = self.root.winfo_rootx() + self.root.winfo_width()
        self.assertLessEqual(self.app.help_button.winfo_rootx() + self.app.help_button.winfo_width(), right_edge)

    def test_main_window_is_centred_on_screen_and_popups_have_sizes(self):
        import re
        self.root.update()
        screen_w, screen_h = self.root.winfo_screenwidth(), self.root.winfo_screenheight()
        match = re.fullmatch(r"(\d+)x(\d+)\+(-?\d+)\+(-?\d+)", self.root.geometry())
        self.assertIsNotNone(match, self.root.geometry())
        width, height, x, y = map(int, match.groups())
        self.assertGreaterEqual(x, 0)
        self.assertGreaterEqual(y, 0)
        self.assertLessEqual(x + width, screen_w)
        self.assertLessEqual(abs(x - (screen_w - width) // 2), 12)
        self.app.help()
        self.app.toggle_advanced()
        self.app.toggle_activity()
        self.root.update()
        for win, size in ((self.app.help_window, (900, 720)), (self.app.advanced_window, (460, 500)),
                          (self.app.activity_window, (820, 420))):
            self.assertEqual((win.winfo_width(), win.winfo_height()), size)
        self.app.hide_advanced()

    def test_help_opens_with_all_sections_and_can_be_reopened(self):
        self.app.help()
        self.root.update()
        win = self.app.help_window
        self.assertEqual(win.state(), "normal")
        self.assertIn("BROTHERHOOD COMMUNICATIONS MANUAL", win.title())
        self.assertEqual([self.app.help_notebook.tab(i, "text") for i in range(5)],
                         ["Overview", "Host", "Join", "Manual ports", "Troubleshooting"])
        overview = self.app.help_text["overview"].get("1.0", "end")
        self.assertIn("Automatic UPnP port forwarding for Fallout Tactics", overview)
        self.assertIn("We set the ports so you don't have to.", overview)
        self.assertIn("BEFORE launching", overview)
        self.assertIn("Start hosting", self.app.help_text["host"].get("1.0", "end"))
        self.assertIn("Connect to host", self.app.help_text["join"].get("1.0", "end"))
        self.assertIn("carrier-grade NAT", self.app.help_text["trouble"].get("1.0", "end"))
        # read-only
        self.assertEqual(str(self.app.help_text["host"].cget("state")), "disabled")
        win.withdraw()
        self.assertEqual(win.state(), "withdrawn")
        self.app.help()
        self.assertEqual(win.state(), "normal")
        self.assertIs(self.app.help_window, win)

    def test_manual_guide_follows_selected_profile_and_diagnostic_port(self):
        self.app.diagnostic_port.set("54321")
        self.app.help("manual")
        manual = self.app.help_text["manual"]
        text = manual.get("1.0", "end")
        self.assertEqual(self.app.help_notebook.index("current"), 3)
        for expected in ("AUTOMATIC PORT FORWARDING FAILED?", "47624", "2300\u20132303", "2350\u20132353", "54321",
                         "DHCP reservation", "Real-router and native-Windows"):
            self.assertIn(expected, text)
        self.app.help_profile.set("Documented (full compatibility)")
        self.app.refresh_manual()
        text = manual.get("1.0", "end")
        self.assertIn("2300\u20132400", text)
        self.assertNotIn("simulated-NAT laboratory", text)
        # Advanced-options profile choice is the default the guide opens with.
        self.app.port_profile.set(self.am.PROFILE_LABELS["documented"])
        self.app.help("manual")
        self.assertEqual(self.app.manual_profile(), "documented")

    def test_copy_port_list_and_host_details(self):
        self.app.help("manual")
        self.app.copy_port_list()
        listing = self.root.clipboard_get()
        self.assertIn("Host computer", listing)
        self.assertIn("2350\u20132353", listing)
        self.assertIn("Port list copied", self.app.help_status.get())
        self.app.copy_host_details()
        self.assertIn("Start a Host session first", self.app.help_status.get())
        self.activate()
        self.app.copy_host_details()
        self.assertIn("Pairing code: abcdef123456", self.root.clipboard_get())
        self.assertIn("Host details copied", self.app.help_status.get())

    def test_individual_copy_buttons_follow_session_state(self):
        self.assertIn("disabled", self.app.copy_ip_button.state())
        self.assertIn("disabled", self.app.copy_code_button.state())
        self.app.start()
        self.assertNotIn("disabled", self.app.copy_port_button.state())
        self.app.handle({"kind": "network", "router": "192.168.1.1", "lan": "192.168.1.2", "public": "198.51.100.10",
                         "warning": "", "firewall": "Firewall: not verified."})
        self.app.handle({"kind": "active", "count": 11, "mode": "host", "public": "198.51.100.10",
                         "code": "abcdef123456", "profile": "standard"})
        self.assertNotIn("disabled", self.app.copy_ip_button.state())
        self.assertNotIn("disabled", self.app.copy_code_button.state())
        self.assertTrue(self.app.copy_value("public IP", self.app.public.get()))
        self.assertEqual(self.root.clipboard_get(), "198.51.100.10")
        self.assertTrue(self.app.copy_value("pairing code", self.app.pairing.get(), host_only=True))
        self.assertEqual(self.root.clipboard_get(), "abcdef123456")
        self.assertTrue(self.app.copy_value("diagnostic port", self.app.diag_display.get()))
        self.assertEqual(self.root.clipboard_get(), "47625")
        self.assertIn("Standard", self.app.active_profile.get())
        self.assertIn("11 rules", self.app.active_profile.get())
        self.app.stop_session()
        self.assertIn("disabled", self.app.copy_code_button.state())
        self.assertFalse(self.app.copy_value("pairing code", self.app.pairing.get(), host_only=True))

    def test_profile_summary_and_ip_label_follow_role_and_choice(self):
        self.assertIn("Standard (reduced) \u00b7 9 game rules", self.app.profile_summary.get())
        self.assertEqual(self.app.ip_title.get(), "Host IP")
        self.app.mode.set("join")
        self.app.role_changed()
        self.assertIn("4 game rules", self.app.profile_summary.get())
        self.assertEqual(self.app.ip_title.get(), "Your IP")
        self.app.port_profile.set(self.am.PROFILE_LABELS["documented"])
        self.assertIn("Documented", self.app.profile_summary.get())
        self.assertIn("202 game rules", self.app.profile_summary.get())
        self.app.port_profile.set(self.am.PROFILE_LABELS["diagnostics-only"])
        self.assertIn("no game ports", self.app.profile_summary.get())

    def test_upnp_failure_is_explained_in_plain_language_with_details_kept(self):
        self.app.start()
        technical = "No connected UPnP Internet Gateway Device (code -1). UPnP may be disabled."
        self.app.handle({"kind": "error", "text": technical})
        self.assertIn("did not answer automatic port forwarding", self.app.hint.get())
        self.assertEqual(str(self.app.status_label.cget("fg")), self.am.RED)
        self.app.handle({"kind": "finished", "error": technical, "cleanup_ok": True, "problems": [], "path": ""})
        self.assertIn("manual port list", self.app.hint.get())
        self.assertLess(len(self.app.hint.get()), 330)
        log = self.app.activity.get("1.0", "end")
        self.assertIn("Technical detail: " + technical, log)
        self.assertEqual(log.count("Technical detail: " + technical), 1)
        self.app.manual_button.invoke()
        self.assertEqual(self.app.help_notebook.index("current"), 3)

    def test_help_stays_reachable_during_a_session(self):
        self.activate()
        self.app.help()
        self.assertEqual(self.app.help_window.state(), "normal")
        self.assertTrue(self.app.active)
        self.assertNotIn("disabled", self.app.help_button.state())

    def test_status_lamps_follow_tone(self):
        self.app.start()
        self.assertEqual(str(self.app.upnp_label.cget("foreground")), self.am.AMBER)
        self.activate_events()
        self.assertEqual(str(self.app.upnp_label.cget("foreground")), self.am.GREEN)
        self.app.handle({"kind": "probe", "ip": "8.8.4.4", "samples": 5, "tcp_received": 5,
                         "udp_received": 0, "tcp_median_ms": 12, "udp_median_ms": None})
        self.assertEqual(str(self.app.probe_label.cget("foreground")), self.am.AMBER)
        self.app.handle({"kind": "error", "text": "boom"})
        self.assertEqual(str(self.app.upnp_label.cget("foreground")), self.am.RED)

    def activate_events(self):
        self.app.handle({"kind": "active", "count": 11, "mode": "host", "public": "8.8.4.4",
                         "code": "abcdef123456", "profile": "standard"})

    def test_default_profile_is_standard_and_all_choices_reach_options(self):
        import app as application
        self.assertEqual(application.profile_from_label(self.app.port_profile.get()), "standard")
        self.assertEqual(len(self.app.profile_box.cget("values")), 3)
        for name, label in application.PROFILE_LABELS.items():
            with self.subTest(profile=name):
                self.app.port_profile.set(label)
                self.app.session = None
                self.app.active = False
                self.app.start()
                self.assertEqual(self.app.session.options.port_profile, name)
                self.app.handle({"kind": "finished", "error": "", "cleanup_ok": True, "problems": [], "path": ""})

    def test_invalid_diagnostic_port_never_starts_session(self):
        for value in ("", "text", "0", "65536", "2300", "47624"):
            with self.subTest(value=value), patch("app.messagebox.showerror") as error:
                self.app.diagnostic_port.set(value)
                self.app.start()
                error.assert_called_once()
                self.assertIsNone(self.app.session)
                self.assertFalse(self.app.active)

    def test_primary_controls_fit_the_main_window(self):
        for mode in ("host", "join"):
            self.app.mode.set(mode)
            self.app.role_changed()
            self.root.update()
            bottom = self.root.winfo_rooty() + self.root.winfo_height()
            for widget in (self.app.start_button, self.app.stop_button, self.app.export_button, self.app.notice_label):
                self.assertTrue(widget.winfo_ismapped(), str(widget))
                self.assertLessEqual(widget.winfo_rooty() + widget.winfo_height(), bottom, str(widget))
            self.assertLessEqual(self.app.start_button.winfo_rooty() + self.app.start_button.winfo_height(),
                                 self.app.body_canvas.winfo_rooty() + self.app.body_canvas.winfo_height())

    def test_join_form_and_validation(self):
        self.app.mode.set("join")
        self.app.role_changed()
        self.root.update()
        self.assertTrue(self.app.join_form.winfo_ismapped())
        with patch("app.messagebox.showerror") as error:
            self.app.start()
            error.assert_called_once()
        self.assertFalse(self.app.active)
        self.app.peer.set("8.8.4.4")
        self.app.code.set("abcdef123456")
        self.app.start()
        self.assertTrue(self.app.session.started)
        self.assertEqual(self.app.session.options.mode, "join")

    def test_close_waits_for_cleanup(self):
        self.activate()
        self.app.close()
        self.assertTrue(self.app.session.cancelled)
        self.assertFalse(self.app.destroyed)
        self.app.handle({"kind": "finished", "error": "", "cleanup_ok": True, "problems": [], "path": ""})
        self.assertTrue(self.app.destroyed)

    def test_close_stops_networking_even_during_export(self):
        self.activate()
        self.app.exporting = True
        self.app.close()
        self.assertTrue(self.app.session.cancelled)
        self.assertTrue(self.app.stopping)
        self.assertFalse(self.app.destroyed)

    def test_cleanup_failure_is_not_silently_closed(self):
        self.activate()
        self.app.close()
        with patch("app.messagebox.askyesno", return_value=False):
            self.app.handle({"kind": "finished", "error": "", "cleanup_ok": False,
                             "problems": ["TCP 47625 still mapped"], "path": ""})
        self.assertFalse(self.app.destroyed)
        self.assertFalse(self.app.cleanup_ok)
        self.assertIn("not verified", self.app.upnp.get())

    def test_unresolved_cleanup_cannot_be_erased_by_starting_again(self):
        self.activate()
        previous = self.app.session
        self.app.handle({"kind": "finished", "error": "", "cleanup_ok": False,
                         "problems": ["TCP 47625 still mapped"], "path": ""})
        self.assertEqual(str(self.app.start_button.cget("state")), "disabled")
        with patch("app.messagebox.showerror") as error:
            self.app.start()
            error.assert_called_once()
        self.assertIs(self.app.session, previous)
        self.assertFalse(self.app.cleanup_ok)
        self.assertEqual(self.app.cleanup_problems, ["TCP 47625 still mapped"])
        self.assertIn("log", self.app.hint.get())

    def test_stopping_does_not_accept_late_active_event(self):
        self.app.start()
        self.app.stop_session()
        self.app.handle({"kind": "active", "count": 205, "mode": "host", "public": "8.8.4.4",
                         "code": "abcdef123456", "profile": "documented"})
        self.assertIn("disabled", self.app.copy_button.state())

    def test_probe_status_is_directional_and_game_never_verified(self):
        self.activate()
        self.app.handle({"kind": "probe", "ip": "8.8.4.4", "samples": 5, "tcp_received": 5,
                         "udp_received": 5, "tcp_median_ms": 12, "udp_median_ms": 8})
        self.assertIn("your direction", self.app.probes.get())
        self.assertEqual(self.app.game.get(), "Not verified by this helper")
        self.app.handle({"kind": "diagnostic_error", "text": "worker stopped"})
        self.app.handle({"kind": "probe", "ip": "8.8.4.4", "samples": 5, "tcp_received": 5,
                         "udp_received": 0, "tcp_median_ms": 12, "udp_median_ms": None})
        self.assertIn("Incomplete", self.app.probes.get())
        self.assertIn("100%", self.app.udp.get())

    def recovery_event(self, state, attempt=1, mappings_ok=True, text="Reconnect status text."):
        self.app.handle({"kind": "recovery", "state": state, "attempt": attempt,
                         "mappings_ok": mappings_ok, "text": text})

    def probe_event(self, received):
        self.app.handle({"kind": "probe", "ip": "8.8.4.4", "samples": 5, "tcp_received": received,
                         "udp_received": received, "tcp_median_ms": None, "udp_median_ms": None})

    def test_recovery_status_is_shown_until_recovery_is_verified(self):
        self.app.mode.set("join")
        self.app.role_changed()
        self.app.peer.set("8.8.4.4")
        self.app.code.set("abcdef123456")
        self.app.start()
        self.app.handle({"kind": "active", "count": 6, "mode": "join", "public": "8.8.4.4",
                         "code": "abcdef123456", "profile": "standard"})
        self.recovery_event("suspect", 0, text="Connection check failed 1/3: no TCP replies from the host.")
        self.assertIn("confirming", self.app.probes.get())
        self.assertIn("1/3", self.app.hint.get())
        self.recovery_event("healthy", 0, text="Connection check passed again; no recovery needed.")
        self.assertNotIn("1/3", self.app.hint.get())
        self.recovery_event("restored", 0, text="Port mappings restored. The host has not connected yet.")
        self.assertEqual(self.app.probes.get(), "Waiting for peer")
        self.recovery_event("recovering")
        self.assertIn("reconnecting automatically", self.app.status.get())
        self.assertIn("Re-registering", self.app.upnp.get())
        # Ordinary probe results must not hide the recovery in progress.
        self.app.handle({"kind": "probing", "ip": "8.8.4.4"})
        self.probe_event(5)
        self.assertIn("reconnecting", self.app.status.get())
        self.assertIn("attempt 1", self.app.probes.get())
        self.assertIn("5/5", self.app.tcp.get())
        self.recovery_event("waiting", 1, False, "Reconnect attempt 1 unsuccessful: mapping lost.")
        self.assertIn("will retry", self.app.upnp.get())
        self.assertIn("unsuccessful", self.app.hint.get())
        self.assertNotIn("closed safely", self.app.hint.get())
        self.assertEqual(str(self.app.stop_button.cget("state")), "normal")
        self.recovery_event("verifying", 2)
        self.assertIn("6 / 6", self.app.upnp.get())
        self.recovery_event("recovered", 2, text="Connection recovered after 2 reconnect attempt(s).")
        self.assertEqual(self.app.status.get(), "Connection recovered")
        self.assertEqual(self.app.probes.get(), "Connection recovered")
        self.probe_event(5)
        self.assertIn("your direction", self.app.probes.get())

    def test_stop_during_recovery_is_not_overwritten_by_late_recovery_events(self):
        self.activate()
        self.recovery_event("recovering")
        self.app.stop_session()
        self.recovery_event("waiting")
        self.assertIn("Stopping", self.app.status.get())
        self.app.handle({"kind": "finished", "error": "", "cleanup_ok": True, "problems": [], "path": ""})
        self.assertFalse(self.app.recovering)
        self.assertEqual(self.app.status.get(), "Stopped safely")

    def test_advanced_and_activity_do_not_resize_main_window(self):
        size = self.root.geometry().split("+")[0]
        self.app.toggle_advanced()
        self.root.update()
        self.assertEqual(self.root.geometry().split("+")[0], size)
        self.app.hide_advanced()
        self.app.toggle_activity()
        self.root.update()
        self.assertEqual(self.root.geometry().split("+")[0], size)

    def test_network_error_and_partial_progress_are_not_ready(self):
        self.app.start()
        self.app.handle({"kind": "progress", "current": 20, "total": 205})
        self.assertNotIn("Active", self.app.upnp.get())
        self.app.handle({"kind": "error", "text": "UPnP unavailable"})
        self.app.handle({"kind": "finished", "error": "UPnP unavailable", "cleanup_ok": True, "problems": [], "path": ""})
        self.assertIn("ended with an error", self.app.status.get())
        self.assertIn("UPnP unavailable", self.app.hint.get())

    def test_long_cleanup_details_do_not_push_export_offscreen(self):
        self.activate()
        details = " ".join(f"TCP {port} unverified" for port in range(2300, 2401))
        self.app.handle({"kind": "finished", "error": "", "cleanup_ok": False,
                         "problems": [details], "path": ""})
        self.root.update()
        self.assertEqual(self.app.cleanup_problems, [details])
        self.assertLess(len(self.app.hint.get()), 260)
        self.assertLessEqual(self.app.export_button.winfo_rooty() + self.app.export_button.winfo_height(),
                             self.root.winfo_rooty() + self.root.winfo_height())

    def test_poll_handles_close_without_touching_destroyed_tk(self):
        self.activate()
        self.app.close()
        self.app.session.events.put({"kind": "finished", "error": "", "cleanup_ok": True, "problems": [], "path": ""})
        self.app.poll()
        self.assertTrue(self.app.destroyed)
