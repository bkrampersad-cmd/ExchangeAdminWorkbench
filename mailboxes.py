"""Mailboxes: size/quota report with live filters, single-mailbox detail, Excel/CSV export.

The last two complete reports are saved per account (core/saved_reports, encrypted) and the latest is shown again the
next time, with "Report as of <date>"; Refresh report replaces it, and Compare shows what changed since the one before."""

import os
import tkinter as tk
from datetime import datetime

import customtkinter as ctk

from core import saved_reports as SR
from core import workflows as wf
from core.exo import fmt_gb, GB

from .. import theme as T
from .. import widgets as W
from .base import Page

PRESETS = [
    "All mailboxes",
    "Largest mailboxes (over a size)",
    "Near quota (over % used)",
    "Inactive mailboxes",
    "Forwarding audit",
    "Email addresses & aliases",
    "Archive not enabled",
]


def _pct_tag(r):
    p = r.get("pct") or 0
    if r.get("error"):
        return ("error",)
    if p >= 100:
        return ("over",)
    if p >= 90:
        return ("critical",)
    if p >= 75:
        return ("warning",)
    return ()


def _days_since(iso):
    if not iso:
        return None
    try:
        return (datetime.now() - datetime.fromisoformat(iso[:19])).days
    except Exception:
        return None


COLUMNS = [
    {"key": "name", "title": "Name", "width": 170},
    {"key": "smtp", "title": "Email", "width": 220},
    {"key": "type", "title": "Type", "width": 80},
    {"key": "total_bytes", "title": "Size", "width": 85, "anchor": "e", "fmt": lambda v, r: fmt_gb(v, 2) if v is not None else "…",
     "desc_first": True},
    {"key": "pct", "title": "% quota", "width": 75, "anchor": "e", "fmt": lambda v, r: f"{v:.0f}%" if v is not None else "",
     "desc_first": True},
    {"key": "items", "title": "Items", "width": 80, "anchor": "e", "fmt": lambda v, r: f"{v:,}" if v is not None else "",
     "desc_first": True},
    {"key": "deleted_bytes", "title": "Deleted items", "width": 95, "anchor": "e", "fmt": lambda v, r: fmt_gb(v, 2) if v is not None else "",
     "desc_first": True},
    {"key": "quota_bytes", "title": "Send quota", "width": 85, "anchor": "e", "fmt": lambda v, r: fmt_gb(v, 0) if v else ""},
    {"key": "archive_status", "title": "Archive", "width": 80,
     "fmt": lambda v, r: (v or "") + (f" {fmt_gb(r.get('archive_bytes'), 1)}" if r.get("archive_bytes") else "")},
    {"key": "last_logon", "title": "Last sign-in", "width": 105, "fmt": lambda v, r: (v or "Never")[:10],
     "sort": lambda r: r.get("last_logon") or ""},
    {"key": "forwarding", "title": "Forwarding", "width": 170},
    {"key": "aliases", "title": "Aliases", "width": 220, "fmt": lambda v, r: "; ".join(v or []),
     "sort": lambda r: len(r.get("aliases") or [])},
    {"key": "created", "title": "Created", "width": 95},
]


class MailboxesPage(Page):
    has_report = False

    def build(self):
        self.rows = []
        top = ctk.CTkFrame(self, fg_color="transparent")
        top.pack(fill="x", padx=18, pady=(14, 6))
        self.fav_star = W.FavStar(top, self.app, "mailboxes")
        self.fav_star.pack(side="right", anchor="n", padx=(12, 0))
        W.title(top, "Mailboxes", "Sizes, quotas, sign-in activity, forwarding and email addresses for every mailbox. "
                "Run the report once, then filter instantly.").pack(side="left", anchor="w", fill="x", expand=True)

        # One person
        one = W.panel(self)
        one.pack(fill="x", padx=18, pady=(4, 6))
        orow = ctk.CTkFrame(one, fg_color="transparent")
        orow.pack(fill="x", padx=14, pady=(10, 0))
        ctk.CTkLabel(orow, text="One mailbox:", font=T.FONT_LABEL, text_color=T.TEXT).pack(side="left", padx=(0, 6))
        self.v_one = tk.StringVar()
        e = W.Entry(orow, textvariable=self.v_one, width=300, placeholder_text="name@company.com")
        e.pack(side="left")
        e.bind("<Return>", lambda ev: self.view_one())
        W.button(orow, "View details", self.view_one, width=110, height=30).pack(side="left", padx=8)
        W.WrapLabel(one, text="Size, quota, aliases, archive, Recoverable Items, permissions and auto-reply for one person.",
                    font=T.FONT_SMALL, text_color=T.MUTED).pack(anchor="w", fill="x", padx=14, pady=(2, 8))

        # Report controls
        ctl = W.panel(self)
        ctl.pack(fill="x", padx=18, pady=6)
        r1 = ctk.CTkFrame(ctl, fg_color="transparent")
        r1.pack(fill="x", padx=14, pady=(10, 4))
        ctk.CTkLabel(r1, text="Include:", font=T.FONT_LABEL, text_color=T.TEXT).pack(side="left")
        self.types = {}
        for t, lbl, default in (("UserMailbox", "User", True), ("SharedMailbox", "Shared", True),
                                ("RoomMailbox", "Room", False), ("EquipmentMailbox", "Equipment", False)):
            v = tk.BooleanVar(value=default)
            ctk.CTkCheckBox(r1, text=lbl, variable=v, font=T.FONT_LABEL, width=70).pack(side="left", padx=4)
            self.types[t] = v
        self.v_arch = tk.BooleanVar(value=False)
        ctk.CTkCheckBox(r1, text="Archive sizes (slower)", variable=self.v_arch, font=T.FONT_LABEL).pack(side="left", padx=10)
        self.b_run = W.button(r1, "Run mailbox report", self.run_report, width=150)
        self.b_run.pack(side="right")
        self.report_time = None
        self.report_running = False

        r2 = ctk.CTkFrame(ctl, fg_color="transparent")
        r2.pack(fill="x", padx=14, pady=(4, 6))
        ctk.CTkLabel(r2, text="Show:", font=T.FONT_LABEL, text_color=T.TEXT).pack(side="left")
        self.v_preset = tk.StringVar(value=PRESETS[0])
        ctk.CTkOptionMenu(r2, variable=self.v_preset, values=PRESETS, width=230, command=lambda v: self._preset()).pack(
            side="left", padx=6)
        self.v_search = tk.StringVar()
        self.v_size = tk.StringVar(value="")
        self.v_pct = tk.StringVar(value="")
        self.v_days = tk.StringVar(value="")
        s = W.Entry(r2, textvariable=self.v_search, width=260, placeholder_text="Search name or address")
        s.pack(side="left", padx=6)
        W.button(r2, "Clear filters", lambda: (self.v_preset.set(PRESETS[0]), self.v_search.set(""), self._preset()),
                 kind="secondary", width=100, height=26).pack(side="right")
        r3 = ctk.CTkFrame(ctl, fg_color="transparent")
        r3.pack(fill="x", padx=14, pady=(0, 10))
        ctk.CTkLabel(r3, text="Filters:", font=T.FONT_LABEL, text_color=T.TEXT).pack(side="left")
        for lbl, var, w in (("Size over (GB)", self.v_size, 60), ("% of quota over", self.v_pct, 50),
                            ("No sign-in for (days)", self.v_days, 60)):
            ctk.CTkLabel(r3, text=lbl, font=T.FONT_SMALL, text_color=T.MUTED).pack(side="left", padx=(12, 4))
            W.Entry(r3, textvariable=var, width=w).pack(side="left")
        self.v_fwd = tk.BooleanVar(value=False)
        ctk.CTkCheckBox(r3, text="Forwarding only", variable=self.v_fwd, font=T.FONT_SMALL, command=self.apply_filter).pack(
            side="left", padx=12)
        for v in (self.v_search, self.v_size, self.v_pct, self.v_days):
            v.trace_add("write", lambda *a: self._filter_soon())
        self.lbl_asof = ctk.CTkLabel(ctl, text="", font=T.FONT_LABEL, text_color=T.MUTED, anchor="w", height=18)
        self.lbl_asof.pack(fill="x", padx=14, pady=(0, 8))

        # Footer first (packed at the bottom), so the table can't push it out of a short window
        foot = ctk.CTkFrame(self, fg_color="transparent")
        foot.pack(side="bottom", fill="x", padx=18, pady=(0, 10))
        # Table
        self.table = W.DataTable(self, COLUMNS, "mailboxes", self.app, height=14,
                                 on_double=lambda rows: rows and self.view_one(rows[0]["smtp"]))
        self.table.pack(fill="both", expand=True, padx=18, pady=6)
        self.lbl_count = ctk.CTkLabel(foot, text="Run the report to load mailboxes.", font=T.FONT_LABEL, text_color=T.MUTED)
        self.lbl_count.pack(side="left")
        W.button(foot, "Export\u2026", self.export, kind="secondary", width=90).pack(side="right")
        self.b_cmp = W.button(foot, "Compare with previous\u2026", self.compare, kind="secondary", width=170)
        self.b_cmp.pack(side="right", padx=6)
        self.b_cmp.configure(state="disabled")
        W.button(foot, "Check Recoverable Items", self._send_health, kind="secondary", width=170).pack(side="right", padx=6)
        W.button(foot, "Details", lambda: self.table.selected() and self.view_one(self.table.selected()[0]["smtp"]),
                 kind="secondary", width=80).pack(side="right")
        self._fafter = None
        self.after(300, self.load_saved)
        self.after(60_000, self._tick)

    # -------------------------------------------------------------- saved report
    SAVE_KEY = "mailboxes"

    def _account(self):
        return (self.app.profile or {}).get("id")

    def _save(self):
        if not self.report_time or not self._account():
            return
        try:
            when = SR.save(self._account(), self.SAVE_KEY, "Mailbox report", self.rows,
                           {"types": ",".join(t for t, v in self.types.items() if v.get()), "archive": bool(self.v_arch.get())})
            self.report_time = when or self.report_time
        except Exception as e:
            self.app.engine.log("warn", "Workbench", f"Couldn't save the mailbox report: {e}")
        self._paint_compare()
        self.app._notify_pages("on_report_cached", "mailboxes")

    def load_saved(self):
        """Show this account's last report (if any) with its date."""
        if self.report_running:
            return
        self.rows, self.report_time, self.has_report = [], None, False
        self.table.clear()
        d = SR.load(self._account(), self.SAVE_KEY)
        if d:
            self.rows = d["rows"]
            self.report_time = d["when"]
            self.has_report = bool(self.rows)
        if self.rows:
            self.apply_filter()
        else:
            self.lbl_count.configure(text="Run the report to load mailboxes.")
        self._show_asof()
        self._paint_compare()

    def _paint_compare(self):
        latest, prev = SR.info(self._account(), self.SAVE_KEY)
        self.b_cmp.configure(state="normal" if (latest and prev) else "disabled")

    @staticmethod
    def _project(r):
        """A mailbox row as readable columns, for Compare."""
        gb = lambda v: None if v is None else round(v / GB, 2)
        return {"Guid": r.get("guid"), "Name": r.get("name"), "Email": r.get("smtp"), "Type": r.get("type"),
                "Size (GB)": gb(r.get("total_bytes")), "Items": r.get("items"), "Deleted items (GB)": gb(r.get("deleted_bytes")),
                "Send quota (GB)": gb(r.get("quota_bytes")), "% of quota": r.get("pct"), "Archive": r.get("archive_status"),
                "Archive size (GB)": gb(r.get("archive_bytes")), "Last sign-in": (r.get("last_logon") or "")[:10],
                "Forwarding": r.get("forwarding"), "Aliases": "; ".join(sorted(r.get("aliases") or [])),
                "Litigation hold": r.get("litigation"), "Hidden from GAL": r.get("hidden")}

    def compare(self):
        prev, latest = SR.load(self._account(), self.SAVE_KEY, "previous"), SR.load(self._account(), self.SAVE_KEY)
        if not (prev and latest):
            W.message(self, "Nothing to compare yet", "Compare needs two saved mailbox reports. Refresh the report "
                      "later (tomorrow, next week) and you can see what changed since this one.")
            return
        from ..compare import CompareWindow
        CompareWindow(self, self.app, "Mailbox report", prev, latest, key=["Guid"], label_cols=["Name", "Email"],
                      project=self._project)

    def on_profile(self):
        self.load_saved()

    def _asof_text(self):
        t = self.report_time
        if not t:
            return ""
        mins = int((datetime.now() - t).total_seconds() // 60)
        ago = ("just now" if mins < 1 else f"{mins} min ago" if mins < 60 else f"{mins // 60} h ago" if mins < 1440
               else f"{mins // 1440} day(s) ago")
        return f"{t:%a %b %d, %Y %I:%M %p}".replace(" 0", " ") + f" ({ago})"

    def _show_asof(self):
        if self.report_running:
            self.lbl_asof.configure(text="Refreshing\u2026" if self.report_time else "", text_color=T.MUTED)
            return
        if self.report_time:
            old = (datetime.now() - self.report_time).days >= 1
            self.lbl_asof.configure(text="\u23f1 Report as of " + self._asof_text() + "  \u00b7  Refresh report for current numbers",
                                    text_color="#B7791F" if old else T.MUTED)
            self.b_run.configure(text="Refresh report")
        else:
            self.lbl_asof.configure(text="")
            self.b_run.configure(text="Run mailbox report")

    def _tick(self):
        try:
            self._show_asof()
        finally:
            self.after(60_000, self._tick)

    # -------------------------------------------------------------- report
    def run_report(self):
        types = [t for t, v in self.types.items() if v.get()]
        if not types:
            W.message(self, "Pick a type", "Choose at least one mailbox type.", "warn")
            return
        started = {"yes": False}

        def start():                       # the old report stays on screen until new data arrives
            if not started["yes"]:
                started["yes"] = True
                self.report_running = True
                self.rows = []
                self.table.clear()
                self._show_asof()

        def total(n):
            start()
            self.lbl_count.configure(text=f"Found {n} mailboxes. Reading sizes…")

        def add(batch):
            start()
            self.rows += batch
            for r in batch:
                if self._match(r):
                    self.table.upsert(r["guid"], r, _pct_tag(r))
            self._count()

        def done(rows):
            self.report_running = False
            self.rows = rows
            self.has_report = True
            self.report_time = datetime.now()
            self._save()                   # replaces this account's previous report
            self.apply_filter()
            self._show_asof()

        def failed(*_a):                   # canceled or failed: go back to the last complete report
            self.report_running = False
            if started["yes"]:
                self.load_saved()
        if self.app.run_job("Mailbox report", wf.mailbox_report, types, bool(self.v_arch.get()),
                            on_rows=add, on_total=total, on_done=done, on_error=failed):
            self.lbl_count.configure(text="Loading\u2026")

    # -------------------------------------------------------------- filters
    def _preset(self):
        p = self.v_preset.get()
        self.v_size.set("")
        self.v_pct.set("")
        self.v_days.set("")
        self.v_fwd.set(False)
        if p.startswith("Largest"):
            self.v_size.set("25")
            self.table.sort_by("total_bytes") if self.table._sort[0] != "total_bytes" else None
        elif p.startswith("Near quota"):
            self.v_pct.set("75")
        elif p.startswith("Inactive"):
            self.v_days.set("90")
        elif p.startswith("Forwarding"):
            self.v_fwd.set(True)
        self.apply_filter()

    def _filter_soon(self):
        if self._fafter:
            self.after_cancel(self._fafter)
        self._fafter = self.after(250, self.apply_filter)

    @staticmethod
    def _num(v):
        try:
            return float(v.get().strip())
        except Exception:
            return None

    def _match(self, r):
        q = self.v_search.get().strip().lower()
        if q and not any(q in str(x).lower() for x in (r.get("name"), r.get("smtp"), r.get("alias"), " ".join(r.get("aliases") or []))):
            return False
        size = self._num(self.v_size)
        if size is not None and (r.get("total_bytes") or 0) < size * GB:
            return False
        pct = self._num(self.v_pct)
        if pct is not None and (r.get("pct") or 0) < pct:
            return False
        days = self._num(self.v_days)
        if days is not None:
            d = _days_since(r.get("last_logon"))
            if d is not None and d < days:
                return False
        if self.v_fwd.get() and not r.get("forwarding"):
            return False
        p = self.v_preset.get()
        if p.startswith("Email addresses") and not r.get("aliases"):
            return False
        if p.startswith("Archive not") and r.get("archive_status") == "Active":
            return False
        return True

    def apply_filter(self):
        self._fafter = None
        keep = [r for r in self.rows if self._match(r)]
        known = set(self.table.rows)
        for r in keep:
            if str(r["guid"]) not in known:
                self.table.upsert(r["guid"], r, _pct_tag(r))
        self.table.detach_all_except([r["guid"] for r in keep])
        self._count()

    def _count(self):
        vis = self.table.visible_rows()
        tot = sum(r.get("total_bytes") or 0 for r in vis)
        self.lbl_count.configure(text=f"Showing {len(vis)} of {len(self.rows)} mailboxes  ·  {fmt_gb(tot, 1)} total")

    # -------------------------------------------------------------- actions
    def _send_health(self):
        sel = self.table.selected()
        if not sel:
            W.message(self, "Select mailboxes", "Select one or more rows first (Ctrl+click or Shift+click).")
            return
        self.app.send_users("health", [r["smtp"] for r in sel])

    def view_one(self, user=None):
        user = (user or self.v_one.get()).strip()
        if not user:
            return
        self.app.run_job(f"Mailbox details: {user}", wf.mailbox_detail, user,
                         on_done=lambda d: MailboxDetail(self, d))

    def export(self):
        if not self.rows:
            W.message(self, "Nothing to export", "Run the mailbox report first.")
            return
        d = ExportDialog(self)
        opts = d.wait()
        if not opts:
            return
        rows = self.table.visible_rows() if opts["rows"] == "visible" else self.rows
        unit = GB if opts["unit"] == "GB" else 1024 ** 2

        def sz(v):
            return "" if v is None else round(v / unit, 2)
        cols = [("Display name", lambda r: r.get("name")), ("Primary email", lambda r: r.get("smtp")),
                ("UPN", lambda r: r.get("upn")), ("Alias", lambda r: r.get("alias")), ("Type", lambda r: r.get("type")),
                (f"Size ({opts['unit']})", lambda r: sz(r.get("total_bytes"))), ("Items", lambda r: r.get("items")),
                (f"Deleted items ({opts['unit']})", lambda r: sz(r.get("deleted_bytes"))),
                (f"Send quota ({opts['unit']})", lambda r: sz(r.get("quota_bytes"))), ("% of quota", lambda r: r.get("pct")),
                ("Archive", lambda r: r.get("archive_status")), (f"Archive size ({opts['unit']})", lambda r: sz(r.get("archive_bytes"))),
                ("Last sign-in", lambda r: r.get("last_logon")), ("Forwarding to", lambda r: r.get("forwarding")),
                ("Litigation hold", lambda r: r.get("litigation")), ("Hidden from GAL", lambda r: r.get("hidden")),
                ("Created", lambda r: r.get("created"))]
        out_rows = rows
        if opts["aliases"] == "column":
            cols.append(("Aliases", lambda r: "; ".join(r.get("aliases") or [])))
        elif opts["aliases"] == "rows":
            out_rows = []
            for r in rows:
                out_rows.append(dict(r, _addr=r.get("smtp"), _kind="Primary"))
                for a in r.get("aliases") or []:
                    out_rows.append(dict(r, _addr=a, _kind="Alias"))
            cols = cols[:5] + [("Address", lambda r: r.get("_addr")), ("Address type", lambda r: r.get("_kind"))]
        from tkinter import filedialog
        from core import export as EX
        asof = self.report_time or datetime.now()
        asof_text = f"{asof:%B %d, %Y %I:%M %p}".replace(" 0", " ")
        fmt = opts.get("format", "xlsx")
        prof = self.app.profile or {}
        name = f"Mailboxes as of {asof:%Y-%m-%d %H%M}"
        last_dir = self.app.cfg.get("export_dir") or os.path.expanduser("~/Documents")
        path = filedialog.asksaveasfilename(parent=self, defaultextension=EX.FORMATS[fmt][1], initialfile=name + EX.FORMATS[fmt][1],
                                            initialdir=last_dir if os.path.isdir(last_dir) else None,
                                            filetypes=[(EX.FORMATS[fmt][0], "*" + EX.FORMATS[fmt][1]), ("All files", "*.*")])
        if not path:
            return
        heads = [h for h, _ in cols]
        data = [{h: fn(r) for h, fn in cols} for r in out_rows]
        if True:                               # the date next to the data (Excel also has it on "About this report")
            heads.append("Report as of")
            for d in data:
                d["Report as of"] = f"{asof:%Y-%m-%d %H:%M}"
        sub = [f"Mailbox data as of {asof_text}",
               f"Account: {prof.get('name') or prof.get('tenant_name') or ''}".rstrip(": "),
               "Only the mailboxes the filters showed" if opts["rows"] == "visible" else "All mailboxes in the report"]
        try:
            EX.export(path, fmt, "Mailbox report", heads, data, sub)
        except PermissionError:
            W.message(self, "Couldn't save", "The file is open in another program (Excel?). Close it and try again.", "warn")
            return
        self.app.cfg["export_dir"] = os.path.dirname(path)
        self.app.save_config_soon()
        self.app.engine.log("ok", "Workbench", f"Exported {len(out_rows)} rows (data as of {asof_text}) to {path}")
        if W.confirm(self, "Exported", f"Saved {len(out_rows)} row(s), data as of {asof_text}, to:\n{path}", "Open it"):
            try:
                os.startfile(path)            # Windows
            except Exception:
                pass


    def on_favorites(self):
        if hasattr(self, "fav_star"):
            self.fav_star.paint()


class ExportDialog(W._Dialog):
    def __init__(self, parent):
        super().__init__(parent, "Export mailboxes", 480, 450)
        ctk.CTkLabel(self, text="Export mailboxes", font=T.FONT_H2, text_color=T.TEXT).pack(anchor="w", padx=22, pady=(16, 2))
        if getattr(parent, "report_time", None):
            ctk.CTkLabel(self, text=f"Data as of {parent.report_time:%B %d, %Y %I:%M %p}".replace(" 0", " ")
                         + " (in the file name and the file)", font=T.FONT_SMALL, text_color=T.MUTED).pack(anchor="w", padx=22, pady=(0, 6))
        self.v_fmt = tk.StringVar(value="xlsx")
        self.v_rows = tk.StringVar(value="visible")
        self.v_alias = tk.StringVar(value="column")
        self.v_unit = tk.StringVar(value="GB")
        for title, var, opts in (("Format", self.v_fmt, [("xlsx", "Excel (.xlsx)"), ("csv", "CSV (.csv)")]),
                                 ("Rows", self.v_rows, [("visible", "Only what the filters show"), ("all", "All loaded mailboxes")]),
                                 ("Aliases", self.v_alias, [("none", "Without aliases"), ("column", "Aliases in one column"),
                                                            ("rows", "One row per email address")]),
                                 ("Sizes in", self.v_unit, [("GB", "GB"), ("MB", "MB")])):
            ctk.CTkLabel(self, text=title, font=T.FONT_LABEL, text_color=T.MUTED).pack(anchor="w", padx=22, pady=(6, 0))
            f = ctk.CTkFrame(self, fg_color="transparent")
            f.pack(anchor="w", padx=22)
            for val, lbl in opts:
                ctk.CTkRadioButton(f, text=lbl, variable=var, value=val, font=T.FONT_LABEL).pack(side="left", padx=(0, 12), pady=3)
        bar = ctk.CTkFrame(self, fg_color="transparent")
        bar.pack(side="bottom", fill="x", padx=22, pady=16)
        W.button(bar, "Export…", self._ok, width=110).pack(side="right")
        W.button(bar, "Cancel", self.destroy, kind="secondary", width=90).pack(side="right", padx=8)

    def _ok(self):
        self.result = {"rows": self.v_rows.get(), "aliases": self.v_alias.get(), "unit": self.v_unit.get(),
                       "format": self.v_fmt.get()}
        self.destroy()


class MailboxDetail(W.Window):
    """Everything about one mailbox."""

    def __init__(self, page, d):
        super().__init__(page, show_delay=60)
        self.page = page
        self.app = page.app
        self.d = d
        self.title(f"{d.get('name')} – mailbox details")
        self.configure(fg_color=T.BG)
        top = page.winfo_toplevel()
        self.geometry(f"860x700+{top.winfo_rootx() + 80}+{top.winfo_rooty() + 40}")
        self.transient(top)
        W.bring_to_front(self)
        body = W.ScrollPage(self)
        body.pack(fill="both", expand=True, padx=14, pady=10)
        h = d.get("health") or {}
        W.title(body, d.get("name") or d.get("smtp"), f"{d.get('smtp')}  ·  {d.get('type')} mailbox").pack(anchor="w", pady=(0, 10))

        def card(parent, title):
            p = W.panel(parent)
            p.pack(fill="x", pady=5)
            W.section(p, title).pack(anchor="w", padx=14, pady=(10, 4))
            g = ctk.CTkFrame(p, fg_color="transparent")
            g.pack(fill="x", padx=14, pady=(0, 10))
            return g

        def kv(g, rows):
            for i, (k, v) in enumerate(rows):
                ctk.CTkLabel(g, text=k, font=T.FONT_LABEL, text_color=T.MUTED, anchor="w").grid(row=i // 2, column=(i % 2) * 2, sticky="w", padx=(0, 10), pady=2)
                ctk.CTkLabel(g, text=str(v), font=T.FONT_LABEL, text_color=T.TEXT, anchor="w").grid(row=i // 2, column=(i % 2) * 2 + 1, sticky="w", padx=(0, 30), pady=2)

        g = card(body, "Size and quota")
        kv(g, [("Mailbox size", fmt_gb(d.get("total_bytes"), 2)), ("Items", f"{d.get('items') or 0:,}"),
               ("Deleted items", fmt_gb(d.get("deleted_bytes"), 2)), ("% of send quota", f"{d.get('pct') or 0:.0f}%"),
               ("Warning quota", fmt_gb(d.get("warning_bytes"), 0)), ("Send quota", fmt_gb(d.get("quota_bytes"), 0)),
               ("Archive", d.get("archive_status")), ("Archive size", fmt_gb(d.get("archive_bytes"), 2)),
               ("Auto-expanding archive", "Yes" if d.get("auto_expanding") else "No"), ("Last sign-in", (d.get("last_logon") or "Never").replace("T", " ")),
               ("Retention policy", d.get("retention_policy")), ("Litigation hold", "On" if d.get("litigation") else "Off"),
               ("Created", d.get("created")), ("Hidden from address list", "Yes" if d.get("hidden") else "No"),
               ("Forwarding", d.get("forwarding") or "None"), ("Auto-reply", d.get("auto_reply"))])

        g = card(body, "Recoverable Items")
        if h.get("level") == "error":
            ctk.CTkLabel(g, text=h.get("verdict"), font=T.FONT_LABEL, text_color=T.LEVEL_COLORS["error"]).grid(row=0, column=0, sticky="w")
        else:
            W.Pill(g, h.get("verdict", ""), T.LEVEL_COLORS.get(h.get("level"), "#888")).grid(row=0, column=0, columnspan=4, sticky="w", pady=(0, 6))
            sub = ctk.CTkFrame(g, fg_color="transparent")
            sub.grid(row=1, column=0, columnspan=4, sticky="w")
            kv(sub, [("Used", f"{fmt_gb(h.get('ri_bytes'))} of {fmt_gb(h.get('quota_bytes'), 0)} ({h.get('pct')}%)"),
                     ("DiscoveryHolds", fmt_gb(h.get("dh_bytes"))),
                     ("Held by", ", ".join(h.get("held_by") or []) or "Nothing"),
                     ("Excluded from", ", ".join(h.get("excluded_policies") or []) or "–")])

        g = card(body, f"Email addresses ({1 + len(d.get('aliases') or [])})")
        addrs = [d.get("smtp") + "   (primary)"] + list(d.get("aliases") or [])
        tb = ctk.CTkTextbox(g, height=min(140, 24 * len(addrs) + 10), width=760, font=T.FONT_MONO, fg_color=T.PANEL_ALT)
        tb.insert("1.0", "\n".join(addrs))
        tb.configure(state="disabled")
        tb.grid(row=0, column=0, sticky="w")

        g = card(body, "Permissions")
        perms = d.get("permissions") or []
        if not perms:
            ctk.CTkLabel(g, text="No delegated permissions.", font=T.FONT_LABEL, text_color=T.MUTED).grid(row=0, column=0, sticky="w")
        for i, p in enumerate(perms):
            ctk.CTkLabel(g, text=p["type"], font=T.FONT_LABEL, text_color=T.MUTED, width=120, anchor="w").grid(row=i, column=0, sticky="w")
            ctk.CTkLabel(g, text=p["who"], font=T.FONT_LABEL, text_color=T.TEXT, anchor="w").grid(row=i, column=1, sticky="w", padx=8)

        bar = ctk.CTkFrame(body, fg_color="transparent")
        bar.pack(fill="x", pady=10)
        W.button(bar, "Open in Recoverable Items", lambda: (self.destroy(), self.app.send_users("health", [d["smtp"]])),
                 kind="secondary", width=190).pack(side="left")
        W.button(bar, "Copy addresses", self._copy, kind="secondary", width=130).pack(side="left", padx=6)
        W.button(bar, "Close", self.destroy, width=90).pack(side="right")

    def _copy(self):
        self.clipboard_clear()
        self.clipboard_append("\n".join([self.d.get("smtp")] + list(self.d.get("aliases") or [])))
