"""Home: get-started checklist, at-a-glance numbers, shortcuts, what needs attention."""

import tkinter as tk
import webbrowser
from urllib.parse import quote_plus

import customtkinter as ctk

from core import assistant, exo
from core.storage import STAGE_LABELS
from version import APP_NAME, APP_TAGLINE

from .. import theme as T
from .. import widgets as W
from .base import Page
from .cases import is_stalled


CARDS = [
    ("dashboard", "\u25a6  Dashboard", "Your tenant at a glance: mailboxes, forwarding, suspicious rules, quarantine, holds, "
                                       "inactive mailboxes and key settings. Click a number to open its report."),
    ("reports", "\u25c9  Reports", "Ready-made reports to export to Excel, PDF, Word or CSV: mailbox sizes, employee "
                                    "directory, license use, inactive users, MFA status, groups, forwarding and more."),
    ("checks", "\u25c9  Checks", "Read-only reports: mailbox sizes, Recoverable Items, inbox rules, permissions, quarantine, "
                                  "blocked senders, audit log, protocols and more."),
    ("changes", "\u25c9  Everyday Changes", "Common changes that can be undone: Full Access, Send As, out-of-office, "
                                            "calendar sharing, aliases, groups, forwarding, convert to shared."),
    ("advanced", "\u25c9  Advanced Fixes", "Hard-to-undo fixes: Archive Fix, Purge Wizard, litigation hold, recover deleted "
                                           "email, offboard a leaver, wipe a device."),
    ("tenant", "\u25c9  Tenant-wide", "Settings that change every mailbox: auto-expanding archiving, external forwarding, "
                                      "auditing, archives for everyone."),
    ("entra", "\u25c9  Entra ID", "Users, passwords, licenses, groups, MFA and sign-ins: add a user, reset a password, "
                                   "lock down a hacked account."),
    ("sharepoint", "\u25c9  SharePoint & OneDrive", "Give a manager a leaver's OneDrive, site access and members, sharing, "
                                                    "locks and deleted sites."),
    ("cases", "\u2630  Cases", "Each user's history, size chart and next step, kept separate."),
    ("console", "\u203a  Console", "Every command the Workbench runs, plus your own commands. Export a session as a script."),
]


class HomePage(Page):
    def build(self):
        self.body = W.ScrollPage(self)
        self.body.pack(fill="both", expand=True, padx=18, pady=12)
        b = self.body

        # Welcome banner
        hero = ctk.CTkFrame(b, fg_color=("#1E5BD8", "#13306E"), corner_radius=14)
        hero.pack(fill="x", pady=(2, 12))
        btns = ctk.CTkFrame(hero, fg_color="transparent")
        btns.pack(side="right", padx=18, pady=16, anchor="n")
        W.button(btns, "User Manual", self._manual, kind="secondary", width=150, height=32,
                 fg_color="#FFFFFF", text_color="#13306E", hover_color="#DCE7FB", border_width=0).pack(pady=(0, 6))
        W.button(btns, "?  Help", lambda: self.app.show("help"), kind="secondary", width=150, height=32,
                 fg_color=("#3D72E0", "#1F428A"), text_color="#FFFFFF", hover_color=("#2F63CF", "#24509F"),
                 border_width=0).pack()
        try:
            from PIL import Image
            from core.paths import asset
            self._logo = ctk.CTkImage(Image.open(asset("icon-256.png")), size=(72, 72))
            ctk.CTkLabel(hero, image=self._logo, text="").pack(side="left", padx=(18, 12), pady=16)
        except Exception:
            pass
        ht = ctk.CTkFrame(hero, fg_color="transparent")
        ht.pack(side="left", fill="x", expand=True, pady=16)
        ctk.CTkLabel(ht, text=f"Welcome to {APP_NAME}", font=T.FONT_H1, text_color="#FFFFFF", anchor="w").pack(anchor="w")
        self.sub = W.WrapLabel(ht, text="", font=T.FONT_BODY, text_color="#CFE0FF", inset=10)
        self.sub.pack(anchor="w", fill="x", pady=(2, 0))

        # What are you looking to do?
        ask = W.panel(b)
        ask.pack(fill="x", pady=(0, 12))
        ctk.CTkLabel(ask, text="What are you looking to do?", font=T.FONT_H2, text_color=T.TEXT).pack(
            anchor="w", padx=16, pady=(14, 6))
        row = ctk.CTkFrame(ask, fg_color="transparent")
        row.pack(fill="x", padx=16)
        self.v_q = tk.StringVar()
        W.button(row, "Ask", self.ask, width=90, height=38).pack(side="right")
        self.q_entry = W.Entry(row, textvariable=self.v_q, height=38, font=T.FONT_BODY,
                                    placeholder_text="Ask in your own words, or paste an error message\u2026")
        self.q_entry.pack(side="left", fill="x", expand=True, padx=(0, 8))
        self.q_entry.bind("<Return>", lambda e: self.ask())
        chips = ctk.CTkFrame(ask, fg_color="transparent")
        chips.pack(fill="x", padx=16, pady=(8, 4))
        ctk.CTkLabel(chips, text="Try:", font=T.FONT_SMALL, text_color=T.MUTED).pack(side="left", padx=(0, 6))
        for ex in assistant.EXAMPLES:
            ctk.CTkButton(chips, text=ex, font=T.FONT_SMALL, height=24, corner_radius=12, fg_color=T.PANEL_ALT,
                          text_color=T.TEXT, hover_color=T.NAV_HOVER, border_width=1, border_color=T.BORDER,
                          command=lambda q=ex: (self.v_q.set(q), self.ask())).pack(side="left", padx=3)
        self.answers = ctk.CTkFrame(ask, fg_color="transparent", height=1)
        self.answers.pack(fill="x", padx=16, pady=(4, 12))

        # Your favorites
        self.fav_panel = W.panel(b)
        self.fav_panel.pack(fill="x", pady=(0, 12))
        fh = ctk.CTkFrame(self.fav_panel, fg_color="transparent")
        fh.pack(fill="x", padx=16, pady=(12, 4))
        W.section(fh, "\u2605 Your favorites").pack(side="left")
        W.button(fh, "All favorites \u203a", lambda: self.app.show("favorites"), kind="secondary", width=120,
                 height=26).pack(side="right")
        self.fav_chips = ctk.CTkFrame(self.fav_panel, fg_color="transparent")
        self.fav_chips.pack(fill="x", padx=16, pady=(0, 12))

        # Get started
        self.start_panel = W.panel(b)
        self.start_panel.pack(fill="x", pady=(0, 12))
        W.section(self.start_panel, "Get started").pack(anchor="w", padx=16, pady=(12, 4))
        self.steps = ctk.CTkFrame(self.start_panel, fg_color="transparent")
        self.steps.pack(fill="x", padx=16, pady=(0, 12))

        # Tiles
        tiles = ctk.CTkFrame(b, fg_color="transparent")
        tiles.pack(fill="x", pady=(0, 12))
        self.tiles = {}
        for i, (key, label) in enumerate([("open", "Open cases"), ("excluded", "Waiting for policy"),
                                          ("purging", "Purging"), ("ready", "Ready to re-add"),
                                          ("stalled", "Stalled")]):
            p = W.panel(tiles)
            p.grid(row=0, column=i, sticky="nsew", padx=(0 if i == 0 else 6, 0))
            tiles.grid_columnconfigure(i, weight=1)
            n = ctk.CTkLabel(p, text="0", font=T.FONT_BIG_NUM, text_color=T.TEXT)
            n.pack(anchor="w", padx=16, pady=(10, 0))
            ctk.CTkLabel(p, text=label, font=T.FONT_LABEL, text_color=T.MUTED).pack(anchor="w", padx=16, pady=(0, 10))
            self.tiles[key] = n

        # Cards
        grid = ctk.CTkFrame(b, fg_color="transparent")
        grid.pack(fill="x", pady=(0, 12))
        for i, (key, ttl, desc) in enumerate(CARDS):
            card = W.panel(grid)
            card.grid(row=i // 3, column=i % 3, sticky="nsew", padx=(0 if i % 3 == 0 else 8, 0), pady=(0, 8))
            grid.grid_columnconfigure(i % 3, weight=1, uniform="cards")
            ctk.CTkLabel(card, text=ttl, font=T.FONT_H3, text_color=T.TEXT).pack(anchor="w", padx=16, pady=(14, 2))
            ctk.CTkLabel(card, text=desc, font=T.FONT_LABEL, text_color=T.MUTED, wraplength=280, justify="left",
                         anchor="w").pack(anchor="w", padx=16, fill="x")
            W.button(card, "Open", lambda k=key: self.app.show(k), kind="secondary", width=80, height=28).pack(
                anchor="w", padx=16, pady=(8, 14))

        # Needs attention
        self.att_panel = W.panel(b)
        self.att_panel.pack(fill="x", pady=(0, 12))
        W.section(self.att_panel, "Needs attention").pack(anchor="w", padx=16, pady=(12, 4))
        self.att = ctk.CTkFrame(self.att_panel, fg_color="transparent")
        self.att.pack(fill="x", padx=16, pady=(0, 12))

    def on_show(self):
        self.refresh()

    def on_favorites(self):
        self._fill_favorites()

    def _fill_favorites(self):
        from .favorites import key_info
        for w in self.fav_chips.winfo_children():
            w.destroy()
        items = self.app.favorites.items()
        if not items:
            ctk.CTkLabel(self.fav_chips, text="None yet. Click \u2606 Favorite at the top of any tool's page.",
                         font=T.FONT_LABEL, text_color=T.MUTED).pack(anchor="w")
            return
        row = None
        for n, it in enumerate(items[:12]):
            if n % 4 == 0:
                row = ctk.CTkFrame(self.fav_chips, fg_color="transparent")
                row.pack(fill="x", pady=2)
                for c in range(4):
                    row.grid_columnconfigure(c, weight=1, uniform="fav")
            info = key_info(it["key"])
            cell = ctk.CTkFrame(row, fg_color=T.PANEL_ALT, corner_radius=8)
            cell.grid(row=0, column=n % 4, sticky="ew", padx=(0 if n % 4 == 0 else 6, 0))
            ctk.CTkFrame(cell, width=4, height=10, corner_radius=2, fg_color=info["color"]).pack(side="left", fill="y", pady=6, padx=(6, 4))
            b = ctk.CTkButton(cell, text=it.get("label") or info["title"], anchor="w", height=32, fg_color="transparent",
                              hover_color=T.NAV_HOVER, text_color=T.TEXT, font=T.FONT_LABEL,
                              command=lambda it=it: self.app.open_favorite(it))
            b.pack(side="left", fill="x", expand=True)
            b.bind("<Configure>", lambda e, b=b, t=(it.get("label") or info["title"]): W.fit_button_text(b, t), add="+")
        if len(items) > 12:
            ctk.CTkLabel(self.fav_chips, text=f"+ {len(items) - 12} more in Favorites", font=T.FONT_SMALL,
                         text_color=T.MUTED).pack(anchor="w", pady=(4, 0))

    on_connection = on_show
    on_profile = on_show
    on_cases_changed = on_show

    def refresh(self):
        self._fill_favorites()
        prof = self.app.profile
        if prof:
            t = f"{APP_TAGLINE}  \u00b7  Account: {self.app.profile_label(prof)}"
            if prof.get("tenant_name") and prof.get("tenant_name") != prof.get("name"):
                t += f"  ({prof['tenant_name']})"
            self.sub.configure(text=t)
        else:
            self.sub.configure(text=f"{APP_TAGLINE}. Add your Exchange admin account to get started.")
        # steps
        for w in self.steps.winfo_children():
            w.destroy()
        e = self.app.engine
        steps = [
            ("Add an account (company + admin sign-in)", bool(prof), "Accounts", lambda: self.app.show("connect")),
            ("Sign in to Exchange Online (the only sign-in you need to start)", e.exo.connected, "Sign in", self.app.connect),
            ("Run the mailbox size report", bool(getattr(self.app.existing("mailboxes"), "has_report", False)),
             "Mailboxes", lambda: self.app.show("mailboxes")),
            ("Scan Recoverable Items for the whole company", bool(getattr(self.app.existing("health"), "has_scan", False)),
             "Scan", lambda: (self.app.show("health"), self.app.page("health").scan_org())),
        ]
        for i, (text, done, btn, cmd) in enumerate(steps):
            row = ctk.CTkFrame(self.steps, fg_color="transparent")
            row.pack(fill="x", pady=2)
            mark = "✔" if done else str(i + 1)
            ctk.CTkLabel(row, text=mark, width=26, height=26, corner_radius=13,
                         fg_color=T.LEVEL_COLORS["ok"] if done else T.PANEL_ALT,
                         text_color="#FFFFFF" if done else T.TEXT, font=T.FONT_LABEL).pack(side="left")
            ctk.CTkLabel(row, text=text, font=T.FONT_BODY, text_color=T.MUTED if done else T.TEXT).pack(side="left", padx=10)
            if not done and i == 1 and "exo" in self.app.connecting:
                ctk.CTkLabel(row, text="\u23f3 Connecting\u2026", font=T.FONT_LABEL, text_color="#B7791F").pack(side="right")
            elif not done:
                W.button(row, btn, cmd, kind="secondary", height=26, width=110).pack(side="right")
        # the other sign-ins are optional: asked for when a tool needs them
        others = [("Purview", e.ipps.connected), ("Entra ID", e.graph.connected), ("SharePoint", e.spo.connected)]
        row = ctk.CTkFrame(self.steps, fg_color="transparent")
        row.pack(fill="x", pady=(8, 2))
        ctk.CTkLabel(row, text="i", width=26, height=26, corner_radius=13, fg_color=T.PANEL_ALT, text_color=T.MUTED,
                     font=T.FONT_LABEL).pack(side="left", anchor="n")
        W.WrapLabel(row, text="Purview, Entra ID and SharePoint have their own sign-ins. You don't need them to start: "
                    "the first time you open a tool that needs one, the Workbench asks you to sign in and then carries "
                    "on. Connected now: " + (", ".join(n for n, c in others if c) or "none") + ".",
                    font=T.FONT_BODY, text_color=T.MUTED, inset=170).pack(side="left", fill="x", expand=True, padx=10)
        if self.app.connecting:
            ctk.CTkLabel(row, text="\u23f3 Connecting\u2026", font=T.FONT_LABEL, text_color="#B7791F").pack(side="right", anchor="n")
        elif not all(c for _, c in others):
            W.button(row, "Sign in to all", lambda: self.app.connect_all(), kind="secondary", height=26,
                     width=110).pack(side="right", anchor="n")
        if self.app.connecting:
            note = ctk.CTkFrame(self.steps, fg_color=("#FFF4E5", "#3A2A12"), corner_radius=8)
            note.pack(fill="x", pady=(8, 2))
            W.WrapLabel(note, text="\u23f3 " + self.app.connecting_text(), font=T.FONT_LABEL,
                        text_color=("#7A4B00", "#F5C97A")).pack(anchor="w", fill="x", padx=12, pady=8)
        # tiles
        cases = self.cases.all() if self.cases else []
        openc = [c for c in cases if c.get("stage") != "done"]
        self.tiles["open"].configure(text=str(len(openc)))
        for k in ("excluded", "purging", "ready"):
            self.tiles[k].configure(text=str(sum(1 for c in openc if c.get("stage") == k)))
        stalled = [c for c in openc if is_stalled(c, self.app.cfg)]
        self.tiles["stalled"].configure(text=str(len(stalled)),
                                        text_color=T.LEVEL_COLORS["over"] if stalled else T.TEXT)
        # attention
        for w in self.att.winfo_children():
            w.destroy()
        items = []
        for c in openc:
            st = c.get("stage")
            dh = (c.get("last_health") or {}).get("dh_bytes")
            who = c.get("display_name") or c.get("user")
            if st == "ready":
                items.append((T.LEVEL_COLORS["ok"], f"{who}: DiscoveryHolds is {exo.fmt_gb(dh)}. Safe to re-add to the policy.", "purge"))
            elif st == "excluded":
                items.append((T.LEVEL_COLORS["warning"], f"{who}: waiting for the policy deployment to show Success.", "purge"))
            if is_stalled(c, self.app.cfg):
                items.append((T.LEVEL_COLORS["over"], f"{who}: no size drop in {self.app.cfg.get('stall_days', 2)} days "
                              f"({STAGE_LABELS.get(st, st)}). Try a nudge or check the console.", "cases"))
        if not items:
            ctk.CTkLabel(self.att, text="Nothing needs attention right now.", font=T.FONT_BODY,
                         text_color=T.MUTED).pack(anchor="w")
        for color, text, page in items[:12]:
            row = ctk.CTkFrame(self.att, fg_color="transparent")
            row.pack(fill="x", pady=2)
            W.Dot(row, 10, color).pack(side="left", padx=(0, 8))
            ctk.CTkLabel(row, text=text, font=T.FONT_BODY, text_color=T.TEXT, anchor="w").pack(side="left")
            W.button(row, "Open", lambda p=page: self.app.show(p), kind="secondary", width=60, height=24).pack(side="right")

    # ------------------------------------------------------------ assistant
    def ask(self):
        for w in self.answers.winfo_children():
            w.destroy()
        q = self.v_q.get().strip()
        if not q:
            return
        colors = {"feature": T.ACCENT, "error": T.LEVEL_COLORS["critical"], "notyet": T.LEVEL_COLORS["warning"],
                  "none": "#8C95A8"}
        for r in assistant.ask(q):
            card = ctk.CTkFrame(self.answers, fg_color=T.PANEL_ALT, corner_radius=10, border_width=1, border_color=T.BORDER)
            card.pack(fill="x", pady=4)
            stripe = ctk.CTkFrame(card, fg_color=colors.get(r["kind"], T.ACCENT), width=5, corner_radius=3)
            stripe.pack(side="left", fill="y", padx=(6, 0), pady=8)
            inner = ctk.CTkFrame(card, fg_color="transparent")
            inner.pack(side="left", fill="x", expand=True, padx=12, pady=8)
            ctk.CTkLabel(inner, text=r["title"], font=T.FONT_H3, text_color=T.TEXT, anchor="w").pack(anchor="w")
            W.WrapLabel(inner, text=r["text"], font=T.FONT_LABEL, text_color=T.TEXT, inset=20).pack(anchor="w", fill="x")
            if r.get("search"):
                ctk.CTkLabel(inner, text="Search: " + r["search"], font=T.FONT_SMALL, text_color=T.MUTED, anchor="w",
                             wraplength=900, justify="left").pack(anchor="w", pady=(2, 0))
            if r.get("command"):
                cmd = ctk.CTkTextbox(inner, height=48, font=T.FONT_MONO, fg_color=T.CONSOLE_BG, wrap="word")
                cmd.insert("1.0", r["command"])
                cmd.configure(state="disabled")
                cmd.pack(fill="x", pady=(4, 2))
            acts = ctk.CTkFrame(inner, fg_color="transparent")
            acts.pack(anchor="w", pady=(6, 0))
            for i, (label, action) in enumerate(r.get("actions") or []):
                W.button(acts, label, lambda a=action: self.do(a), kind="primary" if i == 0 else "secondary",
                         height=28).pack(side="left", padx=(0, 6))

    def do(self, action):
        kind, _, arg = action.partition(":")
        if kind == "page":
            self.app.show(arg)
        elif kind == "help":
            self.app.show("help")
            self.app.page("help").show_topic_id(arg)
        elif kind == "manual":
            self._manual()
        elif kind == "scan_org":
            self.app.show("health")
            self.app.page("health").scan_org()
        elif kind == "console":
            self.app.show("console")
            p = self.app.page("console")
            p.v_cmd.set(arg)
            p.entry.icursor("end")
        elif kind == "web":
            q = arg if any(w in arg.lower() for w in assistant.PRODUCT_WORDS) else "Microsoft 365 " + arg
            engines = {"Bing": "https://www.bing.com/search?q=", "Google": "https://www.google.com/search?q=",
                       "DuckDuckGo": "https://duckduckgo.com/?q="}
            base = engines.get(self.app.cfg.get("web_search", "Bing"), engines["Bing"])
            webbrowser.open(base + quote_plus(q))    # the default browser

    def _manual(self):
        self.app.page("help").open_manual()
