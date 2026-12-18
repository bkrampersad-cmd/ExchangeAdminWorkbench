"""Recoverable Items health: check a few users or scan the whole organization."""

import tkinter as tk
from datetime import datetime
from tkinter import filedialog

import customtkinter as ctk

from core import exo, workflows as wf
from core.exo import fmt_gb, RECOMMEND_TEXT

from .. import theme as T
from .. import widgets as W
from .base import Page


def _holds_text(r):
    h = [x.replace(" (org-wide)", "") for x in (r.get("held_by") or [])]
    ex = r.get("excluded_policies") or []
    t = ", ".join(h)
    if ex:
        t += ("; " if t else "") + "excluded: " + ", ".join(x.replace(" (org-wide)", "") for x in ex)
    return t


COLUMNS = [
    {"key": "user", "title": "User", "width": 210},
    {"key": "display_name", "title": "Name", "width": 150},
    {"key": "type", "title": "Type", "width": 70},
    {"key": "ri_bytes", "title": "Recoverable Items", "width": 125, "anchor": "e", "desc_first": True,
     "fmt": lambda v, r: fmt_gb(v) if r.get("level") != "error" else ""},
    {"key": "quota_bytes", "title": "Quota", "width": 70, "anchor": "e", "fmt": lambda v, r: fmt_gb(v, 0) if v else ""},
    {"key": "pct", "title": "% used", "width": 70, "anchor": "e", "desc_first": True,
     "fmt": lambda v, r: f"{v:.0f}%" if v is not None and r.get("level") != "error" else ""},
    {"key": "dh_bytes", "title": "DiscoveryHolds", "width": 110, "anchor": "e", "desc_first": True,
     "fmt": lambda v, r: fmt_gb(v) if r.get("level") != "error" else ""},
    {"key": "archive_status", "title": "Archive", "width": 75},
    {"key": "held_by", "title": "Holds", "width": 220, "fmt": lambda v, r: _holds_text(r)},
    {"key": "verdict", "title": "Verdict", "width": 300, "stretch": True,
     "sort": lambda r: {"over": 0, "critical": 1, "warning": 2, "error": 3, "ok": 4}.get(r.get("level"), 5)},
]


# Long Recoverable Items folder names, shortened for the detail panel (the full name is in the console and exports).
FOLDER_NAMES = {"SearchDiscoveryHoldsUnindexedItemFolder": "Unindexed holds",
                "SearchDiscoveryHoldsFolder": "Search holds"}


class HealthPage(Page):
    has_scan = False

    def build(self):
        self.results = {}
        top = ctk.CTkFrame(self, fg_color="transparent")
        top.pack(fill="x", padx=18, pady=(14, 6))
        self.fav_star = W.FavStar(top, self.app, "health")
        self.fav_star.pack(side="right", anchor="n", padx=(12, 0))
        W.title(top, "Recoverable Items", "The hidden Recoverable Items folder has its own quota (100 GB under a hold, "
                "30 GB otherwise). When it fills, users see “Something went wrong” saving calendar items. "
                "Check a few people, or scan everyone.").pack(side="left", anchor="w", fill="x", expand=True)

        inp = W.panel(self)
        inp.pack(fill="x", padx=18, pady=6)
        bx = ctk.CTkFrame(inp, fg_color="transparent")       # packed first so the buttons keep their width
        bx.pack(side="right", padx=14, pady=10)
        left = ctk.CTkFrame(inp, fg_color="transparent")
        left.pack(side="left", fill="x", expand=True, padx=(14, 6), pady=10)
        ctk.CTkLabel(left, text="Users to check (one per line, or separated by commas):", font=T.FONT_LABEL,
                     text_color=T.TEXT).pack(anchor="w")
        self.txt = ctk.CTkTextbox(left, height=74, font=T.FONT_MONO)
        self.txt.pack(fill="x", pady=(2, 0))
        self.txt.insert("1.0", self.app.cfg.get("last_users", ""))
        W.button(bx, "Check users", self.check_users, width=170).pack(pady=2)
        W.button(bx, "Scan whole organization", self.scan_org, kind="secondary", width=170).pack(pady=2)
        W.button(bx, "Load list from file…", self.load_file, kind="secondary", width=170).pack(pady=2)

        mid = ctk.CTkFrame(self, fg_color="transparent")
        mid.pack(fill="both", expand=True, padx=18, pady=6)
        mid.grid_columnconfigure(0, weight=3)
        mid.grid_columnconfigure(1, weight=2, minsize=340)
        mid.grid_rowconfigure(0, weight=1)
        self.table = W.DataTable(mid, COLUMNS, "health", self.app, height=12, on_select=self.show_detail)
        self.table.grid(row=0, column=0, sticky="nsew", padx=(0, 8))
        self.detail = W.panel(mid)
        self.detail.grid(row=0, column=1, sticky="nsew")
        self.detail_body = ctk.CTkScrollableFrame(self.detail, fg_color="transparent")
        self.detail_body.pack(fill="both", expand=True, padx=4, pady=4)
        self._empty_detail()

        foot = ctk.CTkFrame(self, fg_color="transparent")
        foot.pack(fill="x", padx=18, pady=(0, 4))
        self.lbl = ctk.CTkLabel(foot, text="", font=T.FONT_LABEL, text_color=T.MUTED)
        self.lbl.pack(side="left")
        self.v_problems = tk.BooleanVar(value=False)
        ctk.CTkCheckBox(foot, text="Only show problems", variable=self.v_problems, command=self._filter,
                        font=T.FONT_LABEL).pack(side="left", padx=14)
        btns = ctk.CTkFrame(self, fg_color="transparent")        # own line: five buttons don't fit beside the count
        btns.pack(fill="x", padx=18, pady=(0, 10))
        ctk.CTkLabel(btns, text="Selected rows:", font=T.FONT_LABEL, text_color=T.TEXT).pack(side="left")
        for text, cmd, w in (("Full check", self.full_check, 90), ("Open case", self.open_case, 90),
                             ("Archive Fix \u2192", lambda: self._send("archive"), 120),
                             ("Purge Wizard \u2192", lambda: self._send("purge"), 130)):
            W.button(btns, text, cmd, kind="secondary", width=w).pack(side="left", padx=3)
        W.button(btns, "Export CSV\u2026", self.export, kind="secondary", width=110).pack(side="right")

    # ---------------------------------------------------------------- input
    def receive_users(self, users):
        self.txt.delete("1.0", "end")
        self.txt.insert("1.0", "\n".join(users))
        self.after(100, self.check_users)

    def _users(self):
        users = exo.parse_user_list(self.txt.get("1.0", "end"))
        self.app.cfg["last_users"] = "\n".join(users)
        self.app.save_config_soon()
        return users

    def load_file(self):
        p = filedialog.askopenfilename(parent=self, filetypes=[("Text or CSV", "*.txt *.csv"), ("All files", "*.*")])
        if not p:
            return
        with open(p, "r", encoding="utf-8-sig", errors="replace") as f:
            found = [w for w in exo.parse_user_list(f.read()) if "@" in w]
        self.txt.delete("1.0", "end")
        self.txt.insert("1.0", "\n".join(found))
        self.lbl.configure(text=f"Loaded {len(found)} addresses from the file.")

    # ---------------------------------------------------------------- run
    def _add(self, h):
        key = (h.get("user") or "").lower()
        self.results[key] = h
        tags = (h.get("level"),)
        self.table.upsert(key, h, tags)
        self._filter(quiet=True)
        self._count()

    def check_users(self, users=None):
        users = users or self._users()
        if not users:
            W.message(self, "No users", "Enter at least one email address.")
            return
        self.app.run_job(f"Recoverable Items check ({len(users)})", wf.check_users, users, on_row=self._add,
                         on_done=lambda rows: self._after_run(rows))

    def scan_org(self):
        if not self.app.engine.exo.connected:
            self.app.run_job("Scan organization", wf.scan_org)
            return
        if self.results and not W.confirm(self, "Scan organization",
                                          "This clears the current results and scans every mailbox. "
                                          "It takes about a second or two per mailbox.", "Scan"):
            return
        self.results.clear()
        self.table.clear()
        self._empty_detail()
        self.app.run_job("Scan organization", wf.scan_org, on_row=self._add,
                         on_total=lambda n: self.lbl.configure(text=f"Scanning {n} mailboxes…"),
                         on_done=lambda rows: self._after_run(rows, scan=True))

    def _after_run(self, rows, scan=False):
        if scan:
            self.has_scan = True
            self.table.sort_by("pct", toggle=False) if self.table._sort[0] == "pct" else self.table.sort_by("pct")
        self._count()
        sel = self.table.selected()
        if not sel and rows:
            worst = sorted(rows, key=lambda r: -(r.get("pct") or 0))[0]
            self.table.select_ids([(worst.get("user") or "").lower()])
        self.app._notify_pages("on_cases_changed")

    def full_check(self):
        sel = self.table.selected()
        if not sel:
            W.message(self, "Select rows", "Select one or more mailboxes first.")
            return
        self.check_users([r["user"] for r in sel])

    def _count(self):
        rs = list(self.results.values())
        bad = sum(1 for r in rs if r.get("level") in ("over", "critical", "warning"))
        over = sum(1 for r in rs if r.get("level") == "over")
        self.lbl.configure(text=f"{len(rs)} checked  ·  {bad} need attention  ·  {over} over quota")

    def _filter(self, quiet=False):
        if self.v_problems.get():
            keep = [k for k, r in self.results.items() if r.get("level") in ("over", "critical", "warning", "error")]
        else:
            keep = list(self.results.keys())
        self.table.detach_all_except(keep)

    # ---------------------------------------------------------------- detail
    def _empty_detail(self):
        for w in self.detail_body.winfo_children():
            w.destroy()
        ctk.CTkLabel(self.detail_body, text="Select a mailbox to see the details.", font=T.FONT_BODY,
                     text_color=T.MUTED).pack(anchor="w", padx=10, pady=10)

    def show_detail(self, rows):
        if not rows:
            return
        r = rows[0]
        b = self.detail_body
        for w in b.winfo_children():
            w.destroy()
        W.WrapLabel(b, text=r.get("display_name") or r.get("user"), font=T.FONT_H2, text_color=T.TEXT,
                    justify="left", anchor="w").pack(anchor="w", fill="x", padx=10, pady=(6, 0))
        ctk.CTkLabel(b, text=r.get("user"), font=T.FONT_LABEL, text_color=T.MUTED).pack(anchor="w", padx=10)
        W.Pill(b, r.get("verdict", ""), T.LEVEL_COLORS.get(r.get("level"), "#888")).pack(anchor="w", padx=10, pady=8)
        if r.get("level") == "error":
            return
        pct = min(1.0, (r.get("pct") or 0) / 100)
        ctk.CTkLabel(b, text=f"{fmt_gb(r['ri_bytes'])} of {fmt_gb(r['quota_bytes'], 0)} used ({r['pct']}%)",
                     font=T.FONT_LABEL, text_color=T.TEXT).pack(anchor="w", padx=10)
        bar = ctk.CTkProgressBar(b, height=10, progress_color=T.LEVEL_COLORS.get(r["level"]))
        bar.set(pct)
        bar.pack(fill="x", padx=10, pady=(2, 8))

        def kv(k, v):
            f = ctk.CTkFrame(b, fg_color="transparent")
            f.pack(fill="x", padx=10)
            k = FOLDER_NAMES.get(k, k)
            ctk.CTkLabel(f, text=k, font=T.FONT_SMALL, text_color=T.MUTED, width=120, height=20, anchor="nw",
                         wraplength=118, justify="left").pack(side="left", anchor="n")
            W.WrapLabel(f, inset=150, text=str(v), font=T.FONT_SMALL, text_color=T.TEXT, anchor="nw", height=20,
                        justify="left").pack(side="left", fill="x", expand=True, anchor="n")

        W.section(b, "Folders").pack(anchor="w", padx=10, pady=(6, 2))
        if r.get("folders"):
            for f in r["folders"]:
                if f.get("type") == "RecoverableItemsRoot":
                    continue
                kv(f.get("name"), f"{fmt_gb(f.get('bytes'))}  ·  {f.get('items') or 0:,} items")
        else:
            kv("DiscoveryHolds", fmt_gb(r.get("dh_bytes")))
            W.WrapLabel(b, text="Scan results are a quick view. Click Full check for the folder breakdown and archive.",
                        font=T.FONT_SMALL, text_color=T.MUTED, justify="left", anchor="w").pack(anchor="w", fill="x", padx=10)
        W.section(b, "Holds and settings").pack(anchor="w", padx=10, pady=(8, 2))
        kv("Held by", ", ".join(r.get("held_by") or []) or "Nothing")
        kv("Excluded from", ", ".join(r.get("excluded_policies") or []) or "–")
        kv("Raw InPlaceHolds", ", ".join(r.get("mailbox_holds") or []) or "(empty)")
        kv("Archive", f"{r.get('archive_status')}" + (", auto-expanding" if r.get("auto_expanding") else ""))
        if r.get("archive"):
            a = r["archive"]
            kv("Archive size", f"{fmt_gb(a.get('total_bytes'))} (deleted {fmt_gb(a.get('deleted_bytes'))})")
        kv("Retention policy", r.get("retention_policy") or "–")
        kv("Delay hold", "Yes" if r.get("delay_hold") else "No")
        W.section(b, "Recommended").pack(anchor="w", padx=10, pady=(8, 2))
        for rec in r.get("recommend") or []:
            W.WrapLabel(b, text="\u2022 " + RECOMMEND_TEXT.get(rec, rec), font=T.FONT_SMALL, text_color=T.TEXT,
                        justify="left", anchor="w").pack(anchor="w", fill="x", padx=10, pady=1)
        bx = ctk.CTkFrame(b, fg_color="transparent")
        bx.pack(anchor="w", padx=10, pady=8)
        if "archive" in (r.get("recommend") or []):
            W.button(bx, "Archive Fix", lambda: self.app.send_users("archive", [r["user"]]), width=100, height=28).pack(side="left", padx=(0, 4))
        if "purge" in (r.get("recommend") or []) or "delay" in (r.get("recommend") or []):
            W.button(bx, "Purge Wizard", lambda: self.app.send_users("purge", [r["user"]]), width=110, height=28).pack(side="left", padx=(0, 4))
        c = self.cases.get(r["user"])
        W.button(bx, "View case" if c else "Open case", lambda: self.open_case([r]), kind="secondary", width=90,
                 height=28).pack(side="left")

    # ---------------------------------------------------------------- actions
    def _send(self, page):
        sel = self.table.selected()
        if not sel:
            W.message(self, "Select rows", "Select one or more mailboxes first (Ctrl+click or Shift+click).")
            return
        self.app.send_users(page, [r["user"] for r in sel if r.get("level") != "error"])

    def open_case(self, rows=None):
        rows = rows or self.table.selected()
        if not rows:
            W.message(self, "Select rows", "Select one or more mailboxes first.")
            return
        for r in rows:
            if r.get("level") == "error":
                continue
            self.cases.ensure(r["user"], r.get("display_name", ""), r.get("guid", ""))
            if not r.get("light"):
                self.cases.snapshot(r["user"], r)
        self.app.page("cases").select_user(rows[0]["user"])
        self.app.show("cases")

    def export(self):
        rows = self.table.visible_rows()
        if not rows:
            return
        cols = [("User", lambda r: r.get("user")), ("Name", lambda r: r.get("display_name")), ("Type", lambda r: r.get("type")),
                ("Recoverable Items (GB)", lambda r: round((r.get("ri_bytes") or 0) / exo.GB, 2)),
                ("Quota (GB)", lambda r: round((r.get("quota_bytes") or 0) / exo.GB, 0)), ("% used", lambda r: r.get("pct")),
                ("DiscoveryHolds (GB)", lambda r: round((r.get("dh_bytes") or 0) / exo.GB, 2)),
                ("Archive", lambda r: r.get("archive_status")), ("Held by", lambda r: "; ".join(r.get("held_by") or [])),
                ("Excluded from", lambda r: "; ".join(r.get("excluded_policies") or [])), ("Verdict", lambda r: r.get("verdict"))]
        p = W.export_csv(self, rows, cols, f"Recoverable Items {datetime.now():%Y-%m-%d}.csv")
        if p:
            self.app.engine.log("ok", "Workbench", f"Exported {len(rows)} rows to {p}")

    def on_profile(self):
        self.results.clear()
        self.table.clear()
        self._empty_detail()
        self.lbl.configure(text="")

    def on_favorites(self):
        if hasattr(self, "fav_star"):
            self.fav_star.paint()
