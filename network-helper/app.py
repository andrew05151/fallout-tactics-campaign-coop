"""Graphical Windows entry point. Opening the application never opens router ports."""
from __future__ import annotations

import ctypes
from pathlib import Path
import os
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
import tkinter.font as tkfont

import guide
from network_helper import HelperError
from session import NetworkSession, Options

VERSION = "0.4.0"
APP_NAME = "Fallout Tactics Co-Op Network Helper"
PROFILE_LABELS = {
    "standard": "Fallout Tactics — Standard (reduced, recommended)",
    "documented": "Fallout Tactics — Documented range 2300–2400 (compatibility)",
    "diagnostics-only": "Diagnostics only — no game ports",
}


def profile_from_label(label):
    for name, text in PROFILE_LABELS.items():
        if text == label:
            return name
    return "standard"


# Pip-Boy phosphor palette. Contrast on PANEL: TEXT ~12:1, MUTED ~5.5:1, AMBER ~10:1, RED ~6:1.
BG, PANEL, PANEL_ALT, FIELD = "#050a05", "#0b160c", "#10261a", "#040804"
LINE, LINE_DIM = "#1f8a2e", "#14501c"
TEXT, MUTED, GLOW = "#6cf27a", "#43a950", "#a8ffb0"
GREEN, AMBER, RED = "#8dff7a", "#ffb52e", "#ff6a5c"
BTN, BTN_HOT, BTN_TEXT_DARK = "#12381c", "#1d5c2b", "#03140a"
ROOT = Path(__file__).resolve().parent


def pick_mono(root):
    families = set(tkfont.families(root))
    for name in ("Consolas", "Lucida Console", "Courier New", "DejaVu Sans Mono", "Liberation Mono"):
        if name in families:
            return name
    return "Courier"


class Led:
    """Small status lamp beside a status line (colour follows the line's tone)."""
    def __init__(self, parent):
        self.canvas = tk.Canvas(parent, width=12, height=12, bg=PANEL, highlightthickness=0)
        self.box = self.canvas.create_rectangle(2, 2, 10, 10, fill=MUTED, outline=LINE_DIM)

    def set(self, color):
        self.canvas.itemconfigure(self.box, fill=color, outline=color)


class App:
    def __init__(self, root, session_factory=NetworkSession):
        self.root, self.session_factory = root, session_factory
        self.session = None
        self.active = self.stopping = self.closing = self.exporting = False
        self.destroyed = False
        self.cleanup_ok = True
        self.cleanup_problems = []
        self.diagnostic_error = False
        self.recovering = False
        self.mapping_count = 0
        self.inbound = set()
        self.async_events = []
        self.async_lock = threading.Lock()
        self.help_window = None
        self.explained = set()
        self.leds = {}
        root.title(APP_NAME)
        self.place_main_window()
        root.minsize(940, 760)
        root.configure(bg=BG)
        self.mono = pick_mono(root)
        self.font = (self.mono, 10)
        self.font_bold = (self.mono, 10, "bold")
        root.option_add("*Font", self.font)
        root.option_add("*TCombobox*Listbox.background", FIELD)
        root.option_add("*TCombobox*Listbox.foreground", TEXT)
        root.option_add("*TCombobox*Listbox.selectBackground", LINE)
        root.option_add("*TCombobox*Listbox.selectForeground", "#ffffff")
        root.option_add("*TCombobox*Listbox.font", self.font)
        root.protocol("WM_DELETE_WINDOW", self.close)
        root.bind("<Return>", lambda _event: self.start())
        self.theme()
        self.mode = tk.StringVar(value="host")
        self.peer, self.code = tk.StringVar(), tk.StringVar()
        self.port_profile = tk.StringVar(value=PROFILE_LABELS["standard"])
        self.interface, self.lease = tk.StringVar(), tk.StringVar(value="3600")
        self.diagnostic_port = tk.StringVar(value="47625")
        self.permanent = tk.BooleanVar(value=False)
        self.router, self.lan, self.public = (tk.StringVar(value="—") for _ in range(3))
        self.pairing = tk.StringVar(value="Available after starting Host")
        self.status = tk.StringVar(value="Choose Host or Join to begin")
        self.hint = tk.StringVar(value="The helper will prepare your router. You launch Fallout Tactics separately.")
        self.upnp = tk.StringVar(value="Not started")
        self.game = tk.StringVar(value="Not verified by this helper")
        self.probes = tk.StringVar(value="Waiting for a session")
        self.peer_status = tk.StringVar(value="No peer connected")
        self.tcp = tk.StringVar(value="TCP   —")
        self.udp = tk.StringVar(value="UDP   —")
        self.incoming = tk.StringVar(value="Incoming probes: not received")
        self.notice = tk.StringVar(value="Firewall permissions stay under your control; no settings are changed.")
        self.profile_summary = tk.StringVar()
        self.active_profile = tk.StringVar(value="—")
        self.diag_display = tk.StringVar(value="—")
        self.ip_title = tk.StringVar(value="Host IP")
        self._build()
        self.port_profile.trace_add("write", lambda *_: self.refresh_profile_summary())
        self.refresh_profile_summary()
        try:
            self.icon = tk.PhotoImage(file=str(ROOT / "assets" / "icon.png"))
            root.iconphoto(True, self.icon)
        except tk.TclError:
            pass
        self.poll_id = root.after(100, self.poll)

    def place_main_window(self):
        """Explicit size and position: centred, clamped to small screens.

        Pop-up windows (help, advanced, activity) deliberately get a size only: measured under Wine without a
        window manager, pop-ups given an explicit x/y offset were never painted, while the OS default
        placement always painted. Windows places new dialogs sensibly on its own."""
        screen_w, screen_h = self.root.winfo_screenwidth(), self.root.winfo_screenheight()
        width, height = min(980, screen_w - 20), min(820, screen_h - 60)
        self.root.geometry(f"{width}x{height}+{max(0, (screen_w - width) // 2)}+{max(0, (screen_h - height) // 3)}")

    # ---- theme -------------------------------------------------------------------------

    def theme(self):
        style = ttk.Style(self.root)
        if "clam" in style.theme_names():
            style.theme_use("clam")  # honours colours on Windows and Wine alike
        f, fb = self.font, self.font_bold
        style.configure(".", background=PANEL, foreground=TEXT, font=f, bordercolor=LINE,
                        lightcolor=LINE, darkcolor=LINE, troughcolor=FIELD, focuscolor=LINE)
        style.configure("TFrame", background=BG)
        style.configure("TLabel", background=PANEL, foreground=TEXT, font=f)
        style.configure("Muted.TLabel", foreground=MUTED)
        style.configure("Heading.TLabel", font=(self.mono, 11, "bold"), foreground=GLOW, background=PANEL_ALT)
        style.configure("TButton", background=BTN, foreground=TEXT, bordercolor=LINE, lightcolor=BTN, darkcolor=BTN,
                        focuscolor=BTN, padding=(12, 6), font=f, relief="flat")
        style.map("TButton", background=[("disabled", PANEL), ("pressed", LINE), ("active", BTN_HOT)],
                  foreground=[("disabled", "#3d7d47"), ("active", GLOW)],
                  bordercolor=[("disabled", LINE_DIM), ("active", GLOW)],
                  lightcolor=[("active", BTN_HOT)], darkcolor=[("active", BTN_HOT)])
        style.configure("Small.TButton", padding=(8, 2), font=(self.mono, 9))
        style.configure("Primary.TButton", background=TEXT, foreground=BTN_TEXT_DARK, bordercolor=GLOW,
                        lightcolor=TEXT, darkcolor=TEXT, focuscolor=TEXT, padding=(12, 11), font=(self.mono, 12, "bold"))
        style.map("Primary.TButton", background=[("disabled", BTN), ("pressed", GREEN), ("active", GLOW)],
                  foreground=[("disabled", "#3d7d47"), ("active", BTN_TEXT_DARK)],
                  lightcolor=[("disabled", BTN), ("active", GLOW)], darkcolor=[("disabled", BTN), ("active", GLOW)],
                  bordercolor=[("disabled", LINE_DIM)])
        style.configure("Help.TButton", background="#3a2905", foreground=AMBER, bordercolor=AMBER,
                        lightcolor="#3a2905", darkcolor="#3a2905", padding=(14, 9), font=(self.mono, 11, "bold"))
        style.map("Help.TButton", background=[("active", "#5a4108")], foreground=[("active", "#ffd47a")],
                  lightcolor=[("active", "#5a4108")], darkcolor=[("active", "#5a4108")])
        style.configure("Stop.TButton", foreground=AMBER, bordercolor=AMBER)
        style.map("Stop.TButton", foreground=[("disabled", "#7a5a1c"), ("active", "#ffd47a")],
                  bordercolor=[("disabled", LINE_DIM), ("active", "#ffd47a")])
        style.configure("Role.Toolbutton", background=BTN, foreground=TEXT, bordercolor=LINE, lightcolor=BTN,
                        darkcolor=BTN, padding=(16, 10), font=(self.mono, 11, "bold"), anchor="w")
        style.map("Role.Toolbutton", background=[("disabled", PANEL), ("selected", TEXT), ("active", BTN_HOT)],
                  foreground=[("disabled", "#3d7d47"), ("selected", BTN_TEXT_DARK), ("active", GLOW)],
                  lightcolor=[("selected", TEXT)], darkcolor=[("selected", TEXT)])
        style.configure("TEntry", fieldbackground=FIELD, foreground=TEXT, insertcolor=TEXT, bordercolor=LINE,
                        lightcolor=LINE_DIM, darkcolor=LINE_DIM, padding=6, selectbackground=LINE,
                        selectforeground="#ffffff")
        style.map("TEntry", fieldbackground=[("readonly", "#0a140b"), ("disabled", "#070d07")],
                  foreground=[("disabled", MUTED)], bordercolor=[("focus", GLOW)])
        style.configure("TCombobox", fieldbackground=FIELD, foreground=TEXT, background=BTN, arrowcolor=TEXT,
                        bordercolor=LINE, lightcolor=LINE_DIM, darkcolor=LINE_DIM, padding=5,
                        selectbackground=FIELD, selectforeground=TEXT)
        style.map("TCombobox", fieldbackground=[("readonly", FIELD), ("disabled", "#070d07")],
                  foreground=[("readonly", TEXT), ("disabled", MUTED)], arrowcolor=[("disabled", MUTED)],
                  selectbackground=[("readonly", FIELD)], selectforeground=[("readonly", TEXT)])
        style.configure("TCheckbutton", background=PANEL, foreground=TEXT, indicatorcolor=FIELD, indicatorbackground=FIELD,
                        indicatorforeground=TEXT, upperbordercolor=LINE, lowerbordercolor=LINE, font=f)
        style.map("TCheckbutton", indicatorcolor=[("selected", TEXT), ("disabled", PANEL)],
                  indicatorbackground=[("selected", TEXT), ("disabled", PANEL)],
                  foreground=[("disabled", MUTED)], background=[("active", PANEL)])
        style.configure("Horizontal.TProgressbar", background=TEXT, troughcolor=FIELD, bordercolor=LINE,
                        lightcolor=TEXT, darkcolor=TEXT)
        style.configure("Vertical.TScrollbar", background=BTN, troughcolor=FIELD, bordercolor=LINE,
                        arrowcolor=TEXT, lightcolor=BTN, darkcolor=BTN)
        style.map("Vertical.TScrollbar", background=[("active", BTN_HOT)])
        style.configure("TSeparator", background=LINE_DIM)
        style.configure("TNotebook", background=BG, bordercolor=LINE, lightcolor=BG, darkcolor=BG, tabmargins=(0, 4, 0, 0))
        style.configure("TNotebook.Tab", background=PANEL_ALT, foreground=MUTED, padding=(14, 7), font=fb,
                        bordercolor=LINE_DIM, lightcolor=PANEL_ALT, darkcolor=PANEL_ALT)
        style.map("TNotebook.Tab", background=[("selected", BTN_HOT), ("active", BTN)],
                  foreground=[("selected", GLOW), ("active", TEXT)])

    def label(self, parent, text=None, variable=None, **kwargs):
        return ttk.Label(parent, text=text, textvariable=variable, **kwargs)

    def card(self, parent):
        return tk.Frame(parent, bg=PANEL, highlightbackground=LINE, highlightthickness=1)

    def card_header(self, parent, text):
        bar = tk.Frame(parent, bg=PANEL_ALT)
        bar.pack(fill="x")
        ttk.Label(bar, text=text, style="Heading.TLabel").pack(anchor="w", padx=14, pady=7)
        tk.Frame(parent, bg=LINE, height=1).pack(fill="x")

    def tone(self, label, color):
        """Colour a status line and its lamp together."""
        label.configure(foreground=color)
        led = self.leds.get(label)
        if led:
            led.set(color)

    # ---- layout ------------------------------------------------------------------------

    def _build(self):
        outer = tk.Frame(self.root, bg=BG)
        outer.pack(fill="both", expand=True, padx=24, pady=16)
        header = tk.Frame(outer, bg=BG)
        header.pack(fill="x", pady=(0, 12))
        titles = tk.Frame(header, bg=BG)
        titles.pack(side="left", fill="x", expand=True)
        tk.Label(titles, text="> " + guide.TITLE, bg=BG, fg=GLOW, font=(self.mono, 17, "bold")).pack(anchor="w")
        tk.Label(titles, text=guide.SUBTITLE, bg=BG, fg=TEXT, font=(self.mono, 11)).pack(anchor="w", pady=(3, 0))
        tk.Label(titles, text=f"\"{guide.SLOGAN}\"", bg=BG, fg=MUTED, font=(self.mono, 9, "italic")).pack(anchor="w", pady=(2, 0))
        self.help_button = ttk.Button(header, text="HELP / SETUP GUIDE", style="Help.TButton", command=self.help)
        self.help_button.pack(side="right", anchor="n")
        tk.Frame(outer, bg=LINE, height=2).pack(fill="x", pady=(0, 12))
        body_area = tk.Frame(outer, bg=BG)
        body_area.pack(fill="both", expand=True)
        self.body_canvas = tk.Canvas(body_area, bg=BG, highlightthickness=0)
        body_scroll = ttk.Scrollbar(body_area, orient="vertical", command=self.body_canvas.yview)
        self.body_canvas.configure(yscrollcommand=body_scroll.set)
        self.body_canvas.pack(side="left", fill="both", expand=True)
        body = tk.Frame(self.body_canvas, bg=BG)
        body_window = self.body_canvas.create_window((0, 0), window=body, anchor="nw")
        def resize_body(_event=None):
            width, height = self.body_canvas.winfo_width(), self.body_canvas.winfo_height()
            needed = body.winfo_reqheight()
            self.body_canvas.itemconfigure(body_window, width=width, height=max(height, needed))
            self.body_canvas.configure(scrollregion=self.body_canvas.bbox("all"))
            if needed > height + 1:
                body_scroll.pack(side="right", fill="y")
            else:
                body_scroll.pack_forget()
        self.body_canvas.bind("<Configure>", resize_body)
        body.bind("<Configure>", resize_body)
        body.columnconfigure(0, weight=1, uniform="body")
        body.columnconfigure(1, weight=1, uniform="body")
        body.rowconfigure(0, weight=1)
        left, right = self.card(body), self.card(body)
        left.grid(row=0, column=0, sticky="nsew", padx=(0, 8))
        right.grid(row=0, column=1, sticky="nsew", padx=(8, 0))
        self.card_header(left, "[ 1 ]  CHOOSE YOUR ROLE")
        setup = tk.Frame(left, bg=PANEL)
        setup.pack(fill="both", expand=True, padx=18, pady=14)
        choices = tk.Frame(setup, bg=PANEL)
        choices.pack(fill="x", pady=(0, 6))
        self.role_buttons = []
        for mode, title in (("host", "Host a co-op session"), ("join", "Join a host")):
            button = ttk.Radiobutton(choices, text=title, variable=self.mode, value=mode,
                                     style="Role.Toolbutton", command=self.role_changed)
            button.pack(fill="x", pady=2)
            self.role_buttons.append(button)
        self.role_hint = self.label(setup, "Host a co-op game and invite a friend.",
                                    style="Muted.TLabel", wraplength=340)
        self.role_hint.pack(anchor="w", pady=(0, 10))
        self.join_form = tk.Frame(setup, bg=PANEL)
        self.label(self.join_form, "Host's public IPv4 address").pack(anchor="w")
        self.peer_entry = ttk.Entry(self.join_form, textvariable=self.peer)
        self.peer_entry.pack(fill="x", pady=(4, 8))
        self.label(self.join_form, "Host's pairing code").pack(anchor="w")
        self.code_entry = ttk.Entry(self.join_form, textvariable=self.code)
        self.code_entry.pack(fill="x", pady=(4, 10))
        self.host_info = self.label(setup, "Your public IP and a private pairing code will appear here after setup.",
                                    style="Muted.TLabel", wraplength=340)
        self.host_info.pack(anchor="w", pady=(0, 10))
        self.profile_line = self.label(setup, variable=self.profile_summary, wraplength=340)
        self.profile_line.pack(anchor="w", pady=(0, 8))
        self.advanced_toggle = ttk.Button(setup, text="Advanced options ▾", command=self.toggle_advanced)
        self.advanced_toggle.pack(anchor="w", pady=(0, 8))
        self._build_advanced()
        self.start_button = ttk.Button(setup, text="Start hosting", command=self.start, style="Primary.TButton",
                                       cursor="hand2")
        self.start_button.pack(fill="x", side="bottom", pady=(10, 0))
        self.card_header(right, "[ 2 ]  CONNECTION STATUS")
        view = tk.Frame(right, bg=PANEL)
        view.pack(fill="both", expand=True, padx=18, pady=10)
        self.upnp_label = self.status_row(view, "Port mappings", self.upnp)
        self.probe_label = self.status_row(view, "Diagnostics", self.probes)
        self.game_label = self.status_row(view, "Gameplay", self.game)
        ttk.Separator(view).pack(fill="x", pady=7)
        self.label(view, variable=self.peer_status, style="Muted.TLabel", wraplength=340).pack(anchor="w")
        self.label(view, variable=self.tcp).pack(anchor="w")
        self.label(view, variable=self.udp).pack(anchor="w")
        self.label(view, variable=self.incoming, style="Muted.TLabel", wraplength=340).pack(anchor="w")
        ttk.Separator(view).pack(fill="x", pady=7)
        for title, variable in (("Router", self.router), ("Local IP", self.lan)):
            self.detail_row(view, title, variable)
        self.copy_ip_button = self.detail_row(view, "Host IP", self.public, title_var=self.ip_title,
                                              copy=lambda: self.copy_value("public IP", self.public.get()))
        self.copy_port_button = self.detail_row(view, "Diag. port", self.diag_display,
                                                copy=lambda: self.copy_value("diagnostic port", self.diag_display.get()))
        self.detail_row(view, "Profile", self.active_profile)
        self.label(view, "Pairing code", style="Muted.TLabel").pack(anchor="w", pady=(8, 3))
        invite = tk.Frame(view, bg=PANEL)
        invite.pack(fill="x")
        self.pairing_entry = ttk.Entry(invite, textvariable=self.pairing, state="readonly", font=(self.mono, 11), width=16)
        self.pairing_entry.pack(side="left", fill="x", expand=True)
        self.copy_code_button = ttk.Button(invite, text="Copy code", style="Small.TButton", state="disabled",
                                           command=lambda: self.copy_value("pairing code", self.pairing.get(), host_only=True))
        self.copy_code_button.pack(side="right", padx=(6, 0))
        self.copy_button = ttk.Button(invite, text="Copy invite", style="Small.TButton", command=self.copy_invite, state="disabled")
        self.copy_button.pack(side="right", padx=(6, 0))
        self.label(view, "Share privately with your guest.", style="Muted.TLabel").pack(anchor="w", pady=(3, 0))
        self.copy_ip_button.configure(state="disabled")
        self.copy_port_button.configure(state="disabled")
        footer = tk.Frame(outer, bg=BG)
        footer.pack(fill="x", side="bottom", pady=(12, 0), before=body_area)
        self.status_label = tk.Label(footer, textvariable=self.status, bg=BG, fg=GLOW,
                                     font=(self.mono, 12, "bold"), anchor="w")
        self.status_label.pack(fill="x")
        self.hint_label = tk.Label(footer, textvariable=self.hint, bg=BG, fg=MUTED, anchor="w", justify="left",
                                   wraplength=900)
        self.hint_label.pack(fill="x", pady=(3, 7))
        self.progress = ttk.Progressbar(footer, mode="determinate", maximum=100)
        self.progress.pack(fill="x", pady=(0, 9))
        buttons = tk.Frame(footer, bg=BG)
        buttons.pack(fill="x")
        self.stop_button = ttk.Button(buttons, text="Stop & remove mappings", style="Stop.TButton",
                                      command=self.stop_session, state="disabled")
        self.stop_button.pack(side="left")
        self.export_button = ttk.Button(buttons, text="Export log…", command=self.export_logs, state="disabled")
        self.export_button.pack(side="left", padx=8)
        self.activity_button = ttk.Button(buttons, text="Show activity", command=self.toggle_activity)
        self.activity_button.pack(side="left")
        self.manual_button = ttk.Button(buttons, text="Manual port guide", command=lambda: self.help("manual"))
        self.manual_button.pack(side="right")
        self.activity_window = tk.Toplevel(self.root)
        self.activity_window.withdraw()
        self.activity_window.title("Connection activity — " + APP_NAME)
        self.activity_window.geometry("820x420")
        self.activity_window.configure(bg=BG)
        self.activity_window.protocol("WM_DELETE_WINDOW", self.activity_window.withdraw)
        self.activity = tk.Text(self.activity_window, height=5, bg=FIELD, fg=TEXT, font=(self.mono, 9),
                                insertbackground=TEXT, selectbackground=LINE, relief="flat", borderwidth=0,
                                wrap="word", state="disabled", padx=8, pady=6)
        scroll = ttk.Scrollbar(self.activity_window, command=self.activity.yview)
        scroll.pack(side="right", fill="y")
        self.activity.configure(yscrollcommand=scroll.set)
        self.activity.pack(side="left", fill="both", expand=True)
        self.notice_label = tk.Label(footer, textvariable=self.notice, bg=BG, fg=MUTED,
                                     anchor="w", justify="left", wraplength=900, font=(self.mono, 9))
        self.notice_label.pack(fill="x", pady=(8, 0))
        self.inputs = [*self.role_buttons, self.peer_entry, self.code_entry, self.profile_box,
                       self.lease_entry, self.interface_entry, self.diagnostic_entry, self.permanent_check]

    def _build_advanced(self):
        self.advanced_window = tk.Toplevel(self.root)
        self.advanced_window.withdraw()
        self.advanced_window.title("Advanced options — " + APP_NAME)
        self.advanced_window.resizable(False, False)
        self.advanced_window.configure(bg=PANEL)
        self.advanced_window.protocol("WM_DELETE_WINDOW", self.hide_advanced)
        self.advanced = tk.Frame(self.advanced_window, bg=PANEL)
        self.advanced.pack(fill="both", expand=True, padx=22, pady=16)
        self.label(self.advanced, "Port profile").pack(anchor="w")
        self.profile_box = ttk.Combobox(self.advanced, textvariable=self.port_profile, state="readonly",
                                       values=tuple(PROFILE_LABELS.values()))
        self.profile_box.pack(fill="x", pady=(4, 9))
        row = tk.Frame(self.advanced, bg=PANEL)
        row.pack(fill="x")
        self.label(row, "Lease (seconds)").pack(side="left")
        self.lease_entry = ttk.Entry(row, textvariable=self.lease, width=8)
        self.lease_entry.pack(side="right")
        self.label(self.advanced, "LAN interface IPv4 (optional)").pack(anchor="w", pady=(9, 0))
        self.interface_entry = ttk.Entry(self.advanced, textvariable=self.interface)
        self.interface_entry.pack(fill="x", pady=(4, 9))
        self.label(self.advanced, "Diagnostic port (both players use the same value)", wraplength=380).pack(anchor="w")
        self.diagnostic_entry = ttk.Entry(self.advanced, textvariable=self.diagnostic_port)
        self.diagnostic_entry.pack(fill="x", pady=(4, 9))
        self.permanent_check = ttk.Checkbutton(self.advanced, text="Permanent-lease compatibility",
                                              variable=self.permanent)
        self.permanent_check.pack(anchor="w")
        self.label(self.advanced, "Use only if required by your router. Crash expiry is unavailable for permanent rules.",
                   style="Muted.TLabel", wraplength=380).pack(anchor="w", pady=(4, 8))
        ttk.Button(self.advanced, text="Show manual port list", command=lambda: (self.hide_advanced(), self.help("manual"))
                   ).pack(anchor="w", pady=(2, 0))
        ttk.Button(self.advanced, text="Done", command=self.hide_advanced).pack(anchor="e", pady=(12, 0))

    def status_row(self, parent, title, variable):
        row = tk.Frame(parent, bg=PANEL)
        row.pack(fill="x", pady=(0, 7))
        led = Led(row)
        led.canvas.pack(side="left", padx=(0, 8), anchor="n", pady=3)
        self.label(row, title, style="Muted.TLabel").pack(side="left", anchor="n")
        label = self.label(row, variable=variable, font=self.font_bold, wraplength=220, justify="right")
        label.pack(side="right", anchor="n")
        self.leds[label] = led
        led.set(MUTED)
        return label

    def detail_row(self, parent, title, variable, copy=None, title_var=None):
        row = tk.Frame(parent, bg=PANEL)
        row.pack(fill="x", pady=1)
        if title_var is not None:
            self.label(row, variable=title_var, style="Muted.TLabel", width=11).pack(side="left")
        else:
            self.label(row, title, style="Muted.TLabel", width=11).pack(side="left")
        self.label(row, variable=variable, font=self.font_bold).pack(side="left")
        if copy:
            button = ttk.Button(row, text="Copy", style="Small.TButton", command=copy)
            button.pack(side="right")
            return button
        return None

    def refresh_profile_summary(self):
        name = profile_from_label(self.port_profile.get())
        host, guest = guide.counts(name)
        if name == "diagnostics-only":
            text = "Port profile: Diagnostics only — no game ports"
        else:
            rules = host if self.mode.get() == "host" else guest
            text = f"Port profile: {guide.profile_title(name)} · {rules} game rules"
        self.profile_summary.set(text)

    def role_changed(self):
        if self.active:
            return
        joining = self.mode.get() == "join"
        self.host_info.pack_forget()
        self.join_form.pack_forget()
        if joining:
            self.join_form.pack(fill="x", before=self.profile_line)
        else:
            self.host_info.pack(anchor="w", pady=(0, 10), before=self.profile_line)
        self.role_hint.configure(text="Connect to a friend who is hosting." if joining else "Host a co-op game and invite a friend.")
        self.start_button.configure(text="Connect to host" if joining else "Start hosting")
        self.pairing.set("Entered on the left" if joining else "Available after starting Host")
        self.ip_title.set("Your IP" if joining else "Host IP")
        self.refresh_profile_summary()

    def toggle_advanced(self):
        self.advanced_window.transient(self.root)
        self.advanced_window.geometry("460x500")
        self.advanced_window.deiconify()
        self.advanced_window.grab_set()

    def hide_advanced(self):
        self.advanced_window.grab_release()
        self.advanced_window.withdraw()

    def toggle_activity(self):
        self.activity_window.deiconify()
        self.activity_window.lift()

    def controls(self, busy):
        for widget in self.inputs:
            widget.configure(state="disabled" if busy else ("readonly" if widget is self.profile_box else "normal"))
        self.start_button.configure(state="disabled" if busy else "normal")
        self.stop_button.configure(state="normal" if busy and not self.stopping else "disabled")

    def set_copy(self, enabled):
        state = "normal" if enabled else "disabled"
        self.copy_button.configure(state=state)
        self.copy_code_button.configure(state=state)

    def start(self):
        if self.active or self.closing or self.exporting:
            return
        if not self.cleanup_ok:
            messagebox.showerror("Cleanup needs attention", "The previous session has unresolved cleanup. "
                                 "Export its log and inspect the listed rules on your router. "
                                 "Restart the helper only after resolving those rules.", parent=self.root)
            return
        try:
            options = Options(mode=self.mode.get(), peer=self.peer.get().strip(), code=self.code.get().strip().lower(),
                              port_profile=profile_from_label(self.port_profile.get()),
                              interface=self.interface.get().strip(), lease=int(self.lease.get()),
                              diagnostic_port=int(self.diagnostic_port.get()),
                              allow_permanent=self.permanent.get())
            options.validate()
            self.session = self.session_factory(options)
        except (HelperError, ValueError) as exc:
            messagebox.showerror("Check connection details", guide.friendly_error(str(exc)), parent=self.root)
            return
        self.active, self.stopping, self.cleanup_ok, self.diagnostic_error = True, False, True, False
        self.recovering, self.mapping_count = False, 0
        self.inbound.clear()
        self.router.set("—")
        self.lan.set("—")
        self.public.set("—")
        self.pairing.set("Waiting for setup…")
        self.peer_status.set("Waiting for peer")
        self.probes.set("Waiting for peer")
        self.tcp.set("TCP   —")
        self.udp.set("UDP   —")
        self.incoming.set("Incoming probes: not received")
        self.upnp.set("Finding router…")
        self.diag_display.set(str(options.diagnostic_port))
        self.active_profile.set(guide.profile_title(options.port_profile))
        self.tone(self.upnp_label, AMBER)
        self.tone(self.probe_label, MUTED)
        self.status_label.configure(fg=GLOW)
        self.hint.set("Keep this window open while networking is prepared.")
        self.notice.set("Firewall permissions are manual. Gameplay has not been verified.")
        self.set_copy(False)
        self.copy_ip_button.configure(state="disabled")
        self.copy_port_button.configure(state="normal")
        self.export_button.configure(state="disabled")
        self.controls(True)
        self.progress.configure(mode="indeterminate")
        self.progress.start(12)
        try:
            self.session.start()
        except Exception as exc:
            self.active = False
            self.progress.stop()
            self.controls(False)
            self.status.set("Could not start session")
            self.hint.set(guide.friendly_error(str(exc)))

    def stop_session(self):
        if not self.active or self.stopping:
            return
        self.stopping = True
        self.session.cancel()
        self.status.set("Stopping safely…")
        self.hint.set("Removing only this session's mappings. Keep this window open until cleanup finishes.")
        self.set_copy(False)
        self.stop_button.configure(state="disabled")
        self.progress.configure(mode="indeterminate")
        self.progress.start(12)

    def close(self):
        if self.active:
            self.closing = True
            self.stop_session()
        elif self.exporting:
            self.closing = True
            self.hint.set("Finishing log export before closing…")
        elif not self.cleanup_ok:
            if messagebox.askyesno("Cleanup needs attention", "Some mappings could not be verified absent. "
                                   "Check the activity log and your router before leaving them unattended.\n\nClose anyway?",
                                   parent=self.root, default="no"):
                self.destroy()
        else:
            self.destroy()

    def destroy(self):
        if self.destroyed:
            return
        self.destroyed = True
        self.progress.stop()
        self.root.after_cancel(self.poll_id)
        self.root.destroy()

    def log_line(self, text):
        self.activity.configure(state="normal")
        self.activity.insert("end", text + "\n")
        if int(self.activity.index("end-1c").split(".")[0]) > 400:
            self.activity.delete("1.0", "100.0")
        self.activity.see("end")
        self.activity.configure(state="disabled")

    @staticmethod
    def brief(text):
        return text if len(text) <= 260 else text[:230] + "… Open activity for full details."

    def explain(self, text):
        """Plain-language error text; the technical text stays in the activity log (and beside short messages)."""
        message = guide.friendly_message(text)
        if message is None:
            return text
        if text not in self.explained:
            self.explained.add(text)
            self.log_line("Technical detail: " + text)
        if len(message) + len(text) <= 235:
            return f"{message} (Technical detail: {text})"
        return message + " (Technical detail: Show activity.)"

    def handle(self, event):
        kind = event["kind"]
        if kind == "log":
            self.log_line(event["text"])
        elif kind == "log_path":
            self.export_button.configure(state="normal")
        elif kind == "state":
            if not self.stopping or event["state"] == "stopping":
                self.status.set(event["text"])
            if event["state"] == "mapping":
                self.upnp.set("Creating mappings…")
            elif event["state"] == "stopping":
                self.stopping = True
                self.upnp.set("Removing mappings…")
                self.set_copy(False)
        elif kind == "network":
            self.router.set(event["router"])
            self.lan.set(event["lan"])
            self.public.set(event["public"])
            self.notice.set(event["warning"] or event["firewall"])
            if not self.stopping:
                self.copy_ip_button.configure(state="normal")
        elif kind == "progress":
            if not self.stopping:
                self.progress.stop()
                self.progress.configure(mode="determinate", maximum=event["total"], value=event["current"])
                self.upnp.set(f"Verifying {event['current']} / {event['total']}")
        elif kind == "active" and not self.stopping:
            self.progress.stop()
            self.progress.configure(mode="determinate", maximum=100, value=100)
            self.mapping_count = event["count"]
            self.upnp.set(f"Active · {event['count']} / {event['count']} verified")
            self.tone(self.upnp_label, GREEN)
            self.active_profile.set(f"{guide.profile_title(event['profile'])} · {event['count']} rules")
            self.status.set("Mappings prepared · waiting for peer")
            self.hint.set("Leave this helper running. Launch Fallout Tactics and use the game's Direct TCP/IP multiplayer.")
            if event["profile"] == "diagnostics-only":
                self.hint.set("Diagnostics only: game ports are not configured. Gameplay is not verified.")
            if event["mode"] == "host":
                self.pairing.set(event["code"])
                self.set_copy(True)
            else:
                self.pairing.set("Paired with the code you entered")
        elif kind == "peer" and not self.stopping:
            self.peer_status.set("Peer: " + event["ip"])
            self.inbound.add(event["protocol"])
            self.incoming.set("Incoming probes received: " + " + ".join(sorted(self.inbound)))
        elif kind == "probing" and not self.stopping:
            self.peer_status.set("Peer: " + event["ip"])
            if not self.recovering:
                self.probes.set("Testing replies…")
                self.tone(self.probe_label, AMBER)
        elif kind == "probe" and not self.stopping:
            count = event["samples"]
            for protocol, variable in (("tcp", self.tcp), ("udp", self.udp)):
                received, rtt = event[protocol + "_received"], event[protocol + "_median_ms"]
                latency = f"{rtt:.1f} ms RTT" if rtt is not None else "no reply"
                suffix = f" · {(count - received) / count:.0%} probe loss" if protocol == "udp" else ""
                variable.set(f"{protocol.upper()}   {received}/{count} replies · {latency}{suffix}")
            good = event["tcp_received"] == count and event["udp_received"] == count
            if self.recovering:      # the recovery status stays visible until recovery is verified
                return
            self.probes.set("Replies verified in your direction" if good and not self.diagnostic_error else "Incomplete · check activity")
            self.tone(self.probe_label, GREEN if good and not self.diagnostic_error else AMBER)
            self.status.set("Peer diagnostics received · game not verified" if good else "Connection test incomplete")
            if not good:
                self.hint.set("Check both helpers, pairing code, router and manual firewall permissions. If direct access fails, use a VPN fallback.")
        elif kind == "recovery" and not self.stopping:
            self.show_recovery(event)
        elif kind == "diagnostic_error":
            self.diagnostic_error = True
            self.probes.set("Diagnostic worker stopped")
            self.tone(self.probe_label, RED)
            self.hint.set(self.brief(self.explain(event["text"])))
        elif kind == "maintenance":
            self.upnp.set("Verification delayed · retrying" if event["degraded"] else "Active · verification recovered")
            self.tone(self.upnp_label, AMBER if event["degraded"] else GREEN)
            self.hint.set(event["text"])
        elif kind == "error":
            self.status_label.configure(fg=RED)
            self.tone(self.upnp_label, RED)
            self.hint.set(self.brief(self.explain(event["text"])))
        elif kind == "finished":
            self.active = self.stopping = self.recovering = False
            self.cleanup_ok = event["cleanup_ok"]
            self.cleanup_problems = list(event["problems"])
            self.progress.stop()
            self.progress.configure(mode="determinate", maximum=100, value=0)
            self.set_copy(False)
            self.copy_ip_button.configure(state="disabled")
            self.copy_port_button.configure(state="disabled")
            self.pairing.set("Session ended")
            self.controls(False)
            if not self.cleanup_ok:
                self.start_button.configure(state="disabled")
            self.status.set("Cleanup needs attention" if not self.cleanup_ok else ("Session ended with an error" if event["error"] else "Stopped safely"))
            self.upnp.set("Cleanup not verified" if not self.cleanup_ok else "Inactive · owned mappings absent")
            self.tone(self.upnp_label, GREEN if self.cleanup_ok else RED)
            self.probes.set("Session ended")
            self.tone(self.probe_label, MUTED)
            if not self.cleanup_ok:
                self.hint.set("Some owned resources could not be verified closed. Open activity or export the log "
                              "for the exact rules; inspect your router before restarting.")
            elif event["error"]:
                shown = self.explain(event["error"])
                tail = "" if shown != event["error"] else (" Check your router and firewall; the manual port guide "
                                                           "or a VPN is a fallback if direct access is unavailable.")
                self.hint.set(self.brief(shown) + tail)
            else:
                self.hint.set("Only this session's mappings were removed. You can close the helper or start again.")
            if self.closing and not self.exporting:
                self.closing = False
                self.close()

    def show_recovery(self, event):
        state = event["state"]
        self.recovering = state in ("waiting", "recovering", "verifying")
        if state == "suspect":
            self.probes.set("Check failed · confirming")
            self.tone(self.probe_label, AMBER)
            self.hint.set(self.brief(event["text"]))
        elif self.recovering:
            if state == "recovering":
                self.diagnostic_error = False
            self.status.set("Connection lost · reconnecting automatically")
            self.probes.set(f"Reconnecting · attempt {event['attempt']}" if event["attempt"] else "Reconnecting…")
            self.tone(self.probe_label, AMBER)
            if state == "recovering":
                self.upnp.set("Re-registering mappings…")
            elif event["mappings_ok"]:
                self.upnp.set(f"Active · {self.mapping_count} / {self.mapping_count} verified")
            else:
                self.upnp.set("Not verified · will retry")
            self.tone(self.upnp_label, GREEN if event["mappings_ok"] and state != "recovering" else AMBER)
            self.hint.set(self.brief(event["text"]))
        elif state == "healthy":     # the probe result itself already set the status lines
            self.hint.set(event["text"] + " Leave this helper running.")
        elif state == "restored":
            self.status.set("Port mappings restored · waiting for peer")
            self.upnp.set(f"Active · {self.mapping_count} / {self.mapping_count} verified")
            self.tone(self.upnp_label, GREEN)
            self.probes.set("Waiting for peer")
            self.tone(self.probe_label, MUTED)
            self.hint.set(event["text"] + " Leave this helper running.")
        elif state == "recovered":
            self.status.set("Connection recovered")
            self.upnp.set(f"Active · {self.mapping_count} / {self.mapping_count} verified")
            self.tone(self.upnp_label, GREEN)
            self.probes.set("Connection recovered")
            self.tone(self.probe_label, GREEN)
            self.hint.set(event["text"] + " Leave this helper running.")

    def poll(self):
        if self.session:
            for event in self.session.events.drain():
                self.handle(event)
                if self.destroyed:
                    return
        with self.async_lock:
            updates, self.async_events = self.async_events, []
        for error, destination in updates:
            self.exporting = False
            self.export_button.configure(state="normal")
            if error:
                messagebox.showerror("Log export failed", error, parent=self.root)
            else:
                self.log_line("Exported diagnostic log to " + destination)
                if self.cleanup_ok and not self.closing:
                    self.hint.set("Diagnostic log exported. Logs include network addresses; inspect before sharing.")
            if self.closing:
                self.closing = False
                self.close()
                if self.destroyed:
                    return
        if not self.destroyed:
            self.poll_id = self.root.after(100, self.poll)

    # ---- copy helpers ------------------------------------------------------------------

    def put_clipboard(self, text):
        self.root.clipboard_clear()
        self.root.clipboard_append(text)

    def invite_text(self):
        return (f"{APP_NAME}\nHost IP: {self.public.get()}\n"
                f"Pairing code: {self.pairing.get()}\nHost diagnostic port: {self.diagnostic_port.get()}")

    def host_ready(self):
        return not (not self.active or self.stopping or self.mode.get() != "host" or self.pairing.get().startswith("Waiting"))

    def copy_invite(self):
        if not self.host_ready():
            return False
        self.put_clipboard(self.invite_text())
        self.hint.set("Invitation copied. Send it privately to your guest; leave this helper running.")
        return True

    def copy_value(self, what, value, host_only=False):
        if value in ("", "—") or (host_only and not self.host_ready()):
            return False
        self.put_clipboard(value)
        self.hint.set(f"Copied the {what}.")
        return True

    # ---- help / setup guide ------------------------------------------------------------

    HELP_TABS = (("overview", "Overview"), ("host", "Host"), ("join", "Join"),
                 ("manual", "Manual ports"), ("trouble", "Troubleshooting"))

    def configure_text_tags(self, text):
        m = self.mono
        text.tag_configure("title", font=(m, 15, "bold"), foreground=GLOW, spacing3=4)
        text.tag_configure("sub", font=(m, 11), foreground=TEXT, spacing3=2)
        text.tag_configure("quote", font=(m, 10, "italic"), foreground=MUTED, spacing3=6)
        text.tag_configure("h2", font=(m, 11, "bold"), foreground=GLOW, spacing1=16, spacing3=6)
        text.tag_configure("p", foreground=TEXT, spacing3=6, lmargin1=2, lmargin2=2)
        text.tag_configure("step", foreground=TEXT, spacing3=6, lmargin1=12, lmargin2=32)
        text.tag_configure("note", foreground="#bfe9c4", spacing3=6, lmargin1=12, lmargin2=12, background=PANEL_ALT)
        text.tag_configure("warn", foreground=AMBER, font=(m, 10, "bold"), spacing3=6, lmargin1=12, lmargin2=12)
        text.tag_configure("table", font=(m, 10), foreground=TEXT, lmargin1=12, lmargin2=12, spacing3=8)

    def render_blocks(self, text, blocks):
        text.configure(state="normal")
        text.delete("1.0", "end")
        for style, body in blocks:
            text.insert("end", body + "\n", style)
        text.configure(state="disabled")
        text.yview_moveto(0)

    def _build_help(self):
        win = tk.Toplevel(self.root)
        win.withdraw()
        win.title(guide.MANUAL_TITLE + " — " + APP_NAME)
        win.geometry("900x720")
        win.minsize(760, 560)
        win.configure(bg=BG)
        win.protocol("WM_DELETE_WINDOW", win.withdraw)
        self.help_window = win
        head = tk.Frame(win, bg=BG)
        head.pack(fill="x", padx=20, pady=(14, 6))
        tk.Label(head, text="> " + guide.MANUAL_TITLE, bg=BG, fg=GLOW, font=(self.mono, 15, "bold")).pack(anchor="w")
        tk.Label(head, text=guide.SUBTITLE + " · \"" + guide.SLOGAN + "\"", bg=BG, fg=MUTED,
                 font=(self.mono, 9, "italic")).pack(anchor="w", pady=(2, 0))
        tk.Frame(win, bg=LINE, height=2).pack(fill="x", padx=20, pady=(6, 0))
        bottom = tk.Frame(win, bg=BG)
        bottom.pack(side="bottom", fill="x", padx=20, pady=(6, 12))
        tk.Label(bottom, text=guide.FOOTER_QUOTE, bg=BG, fg=MUTED, font=(self.mono, 9, "italic"),
                 wraplength=840, justify="left").pack(side="bottom", anchor="w", pady=(8, 0))
        bar = tk.Frame(bottom, bg=BG)
        bar.pack(side="bottom", fill="x")
        self.help_copy_ports = ttk.Button(bar, text="Copy port list", command=self.copy_port_list)
        self.help_copy_ports.pack(side="left")
        self.help_copy_host = ttk.Button(bar, text="Copy host details", command=self.copy_host_details)
        self.help_copy_host.pack(side="left", padx=8)
        ttk.Button(bar, text="Close", command=win.withdraw).pack(side="right")
        self.help_status = tk.StringVar(value="")
        tk.Label(bar, textvariable=self.help_status, bg=BG, fg=GREEN, font=(self.mono, 9), anchor="w").pack(
            side="left", padx=10, fill="x", expand=True)
        self.help_notebook = ttk.Notebook(win)
        self.help_notebook.pack(fill="both", expand=True, padx=20, pady=(10, 0))
        self.help_text = {}
        self.help_profile = tk.StringVar(value=guide.PROFILE_NAMES["standard"])
        for key, title in self.HELP_TABS:
            frame = tk.Frame(self.help_notebook, bg=PANEL)
            self.help_notebook.add(frame, text=title)
            if key == "manual":
                picker = tk.Frame(frame, bg=PANEL)
                picker.pack(fill="x", padx=12, pady=(10, 0))
                self.label(picker, "Show ports for profile:").pack(side="left")
                self.help_profile_box = ttk.Combobox(picker, textvariable=self.help_profile, state="readonly", width=34,
                                                     values=(guide.PROFILE_NAMES["standard"], guide.PROFILE_NAMES["documented"]))
                self.help_profile_box.pack(side="left", padx=8)
                self.help_profile_box.bind("<<ComboboxSelected>>", lambda _e: self.refresh_manual())
            scroll = ttk.Scrollbar(frame)
            scroll.pack(side="right", fill="y")
            text = tk.Text(frame, bg=PANEL, fg=TEXT, wrap="word", relief="flat", borderwidth=0, padx=16, pady=10,
                           insertbackground=TEXT, selectbackground=LINE, font=(self.mono, 10), state="disabled",
                           cursor="arrow", yscrollcommand=scroll.set)
            scroll.configure(command=text.yview)
            text.pack(side="left", fill="both", expand=True)
            self.configure_text_tags(text)
            self.help_text[key] = text
        self.render_blocks(self.help_text["overview"], guide.overview_blocks())
        self.render_blocks(self.help_text["host"], guide.host_blocks())
        self.render_blocks(self.help_text["join"], guide.join_blocks())
        self.render_blocks(self.help_text["trouble"], guide.troubleshooting_blocks())
        self.refresh_manual()

    def manual_profile(self):
        label = self.help_profile.get()
        return "documented" if label == guide.PROFILE_NAMES["documented"] else "standard"

    def diag_port_value(self):
        try:
            port = int(self.diagnostic_port.get())
            return port if 1 <= port <= 65535 else 47625
        except ValueError:
            return 47625

    def refresh_manual(self):
        if self.help_window is None:
            return
        self.render_blocks(self.help_text["manual"], guide.manual_blocks(self.manual_profile(), self.diag_port_value()))

    def help(self, tab=None):
        if self.help_window is None:
            self._build_help()
        selected = guide.effective_profile(profile_from_label(self.port_profile.get()))
        self.help_profile.set(guide.PROFILE_NAMES[selected])
        self.refresh_manual()
        self.help_status.set("")
        if tab:
            index = [key for key, _ in self.HELP_TABS].index(tab)
            self.help_notebook.select(index)
        self.help_window.deiconify()
        self.help_window.lift()

    def copy_port_list(self):
        self.put_clipboard(guide.port_list_text(self.manual_profile(), self.diag_port_value()))
        self.help_status.set("Port list copied to the clipboard.")

    def copy_host_details(self):
        if self.copy_invite():
            self.help_status.set("Host details copied. Send them privately to your guest.")
        else:
            self.help_status.set("Start a Host session first: details appear once mappings are active.")

    def export_logs(self):
        if self.exporting or self.session is None or self.session.path is None:
            return
        destination = filedialog.asksaveasfilename(parent=self.root, title="Export session log",
                                                  defaultextension=".zip", initialfile="coop-network-diagnostics.zip",
                                                  confirmoverwrite=False,
                                                  filetypes=[("ZIP diagnostic log", "*.zip")])
        if not destination:
            return
        self.exporting = True
        self.export_button.configure(state="disabled")
        def export():
            error = ""
            try:
                self.session.export(destination)
            except Exception as exc:
                error = str(exc)
            with self.async_lock:
                self.async_events.append((error, destination))
        threading.Thread(target=export, name="log-export", daemon=False).start()


def main():
    if os.name == "nt":
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except (AttributeError, OSError):
            pass
    root = tk.Tk()
    App(root)
    root.mainloop()


if __name__ == "__main__":
    main()
