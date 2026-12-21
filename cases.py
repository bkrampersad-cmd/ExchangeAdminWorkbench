"""Cases: one per user. Stage, size history chart, event log, notes."""

import tkinter as tk
from datetime import datetime, timedelta
from tkinter import filedialog

import customtkinter as ctk

from core import workflows as wf
from core.exo import fmt_gb, GB
from core.storage import STAGE_LABELS, STAGES

from .. import theme as T
from .. import widgets as W
from .base import Page


def is_stalled(c, cfg):
    """True when an active case's Recoverable Items hasn't dropped in stall_days."""
    if c.get("stage") not in ("archive", "purging"):
        return False
    snaps = c.get("snapshots") or []
    if len(snaps) < 2:
        return False
    days = float(cfg.get("stall_days", 2))
    drop = float(cfg.get("stall_min_drop_gb", 0.5)) * GB
    try:
        last_t = datetime.fromisoformat(snaps[-1]["ts"])
    except Exception:
        return False
    old = [s for s in snaps if datetime.fromisoformat(s["ts"]) <= last_t - timedelta(days=days)]
    if not old:
        return False
    key = "dh" if c.get("stage") == "purging" else "ri"
    return (old[-1].get(key) or 0) - (snaps[-1].get(key) or 0) < drop


LIST_COLS = [
    {"key": "user", "title": "User", "width": 200},
    {"key": "stage", "title": "Stage", "width": 170, "fmt": lambda v, r: STAGE_LABELS.get(v, v) + ("  ⚠" if r.get("_stalled") else "")},
    {"key": "dh", "title": "DiscoveryHolds", "width": 105, "anchor": "e", "fmt": lambda v, r: fmt_gb(v)},
]


class CasesPage(Page):
    def build(self):
        self.sel_user = None
        top = ctk.CTkFrame(self, fg_color="transparent")
        top.pack(fill="x", padx=18, pady=(14, 6))
        W.title(top, "Cases", "Every user the Workbench works on gets their own case: stage, original settings, every action "
                "taken, and a size history. One person at a time, so nothing gets mixed up.").pack(anchor="w", fill="x")

        mid = ctk.CTkFrame(self, fg_color="transparent")
        mid.pack(fill="both", expand=True, padx=18, pady=6)
        mid.grid_columnconfigure(0, weight=0, minsize=340)
        mid.grid_columnconfigure(1, weight=1)
        mid.grid_rowconfigure(0, weight=1)

        left = ctk.CTkFrame(mid, fg_color="transparent")
        left.grid(row=0, column=0, sticky="nsew", padx=(0, 10))
        fr = ctk.CTkFrame(left, fg_color="transparent")
        fr.pack(fill="x", pady=(0, 4))
        self.v_show = tk.StringVar(value="Open cases")
        ctk.CTkSegmentedButton(fr, values=["Open cases", "All cases"], variable=self.v_show,
                               command=lambda v: self.refresh()).pack(side="left")
        W.button(fr, "Refresh all open", self.refresh_all, kind="secondary", width=130, height=28).pack(side="right")
        self.table = W.DataTable(left, LIST_COLS, "cases", self.app, height=16, selectmode="browse",
                                 on_select=lambda rows: rows and self.show_case(rows[0]["user"]))
        self.table.pack(fill="both", expand=True)

        self.detail = W.panel(mid)
        self.detail.grid(row=0, column=1, sticky="nsew")
        self.d_body = ctk.CTkFrame(self.detail, fg_color="transparent")
        self.d_body.pack(fill="both", expand=True, padx=14, pady=10)
        hdr = ctk.CTkFrame(self.d_body, fg_color="transparent")
        hdr.pack(fill="x")
        self.d_name = ctk.CTkLabel(hdr, text="Select a case", font=T.FONT_H2, text_color=T.TEXT)
        self.d_name.pack(side="left")
        self.d_pill = W.Pill(hdr, "", "#8C95A8")
        self.d_pill.pack(side="left", padx=10)
        self.d_sub = W.WrapLabel(self.d_body, text="", font=T.FONT_LABEL, text_color=T.MUTED)
        self.d_sub.pack(anchor="w", fill="x")
        self.chart = W.TrendChart(self.d_body, height=210)
        self.chart.pack(fill="x", pady=8)
        tabs = ctk.CTkTabview(self.d_body, height=200, fg_color=T.PANEL_ALT)
        tabs.pack(fill="both", expand=True)
        self.t_log = W.ConsoleView(tabs.add("Activity"), height=160, wrap="word")
        self.t_log.pack(fill="both", expand=True)
        notes_tab = tabs.add("Notes")
        self.t_notes = ctk.CTkTextbox(notes_tab, height=140, font=T.FONT_BODY)
        self.t_notes.pack(fill="both", expand=True)
        W.button(notes_tab, "Save notes", self.save_notes, kind="secondary", width=100, height=26).pack(anchor="e", pady=4)
        self.t_orig = ctk.CTkTextbox(tabs.add("Original settings"), height=140, font=T.FONT_MONO)
        self.t_orig.pack(fill="both", expand=True)
        # Two rows, so nothing is cut off in a narrow window
        bar = ctk.CTkFrame(self.d_body, fg_color="transparent")
        bar.pack(fill="x", pady=(8, 0))
        W.button(bar, "Refresh now", self.refresh_one, width=110, height=30).pack(side="left")
        W.button(bar, "Open in Purge Wizard", lambda: self.sel_user and self.app.send_users("purge", [self.sel_user]),
                 kind="secondary", width=160, height=30).pack(side="left", padx=6)
        W.button(bar, "Export log…", self.export_log, kind="secondary", width=100, height=30).pack(side="right")
        W.button(bar, "Delete case", self.delete_case, kind="secondary", width=110, height=30).pack(side="right", padx=6)
        bar2 = ctk.CTkFrame(self.d_body, fg_color="transparent")
        bar2.pack(fill="x", pady=(6, 0))
        ctk.CTkLabel(bar2, text="Stage (set it by hand if needed):", font=T.FONT_LABEL,
                     text_color=T.TEXT).pack(side="left")
        self.v_stage = tk.StringVar(value="\u2014")
        self.stage_menu = ctk.CTkOptionMenu(bar2, variable=self.v_stage, values=[l for _, l in STAGES], width=200,
                                            command=self.set_stage, state="disabled")
        self.stage_menu.pack(side="left", padx=8)

    # ------------------------------------------------------------------ list
    def on_show(self):
        self.refresh()

    on_profile = on_show
    on_cases_changed = on_show

    def on_theme(self):
        self.chart.redraw()
        self.t_log.recolor()

    def refresh(self):
        cases = self.cases.all()
        if self.v_show.get() == "Open cases":
            cases = [c for c in cases if c.get("stage") != "done"]
        self.table.clear()
        for c in cases:
            stalled = is_stalled(c, self.app.cfg)
            row = {"user": c["user"], "stage": c.get("stage"), "dh": (c.get("last_health") or {}).get("dh_bytes"),
                   "_stalled": stalled}
            self.table.upsert(c["user"], row, ("over",) if stalled else ("stage_" + c.get("stage", "open"),))
        if self.sel_user and self.sel_user in self.table.rows:
            self.table.select_ids([self.sel_user])
            self.show_case(self.sel_user)
        elif cases:
            self.table.select_ids([cases[0]["user"]])
        else:
            self._clear()

    def select_user(self, user):
        self.sel_user = (user or "").lower()

    def _clear(self):
        self.sel_user = None
        self.d_name.configure(text="No cases yet")
        self.d_pill.set("", T.pick(T.PANEL, W.mode()))
        self.d_sub.configure(text="Open a case from Recoverable Items, or run Archive Fix / Purge Wizard on a user.")
        self.v_stage.set("\u2014")
        self.stage_menu.configure(state="disabled")
        self.chart.set_series([])
        self.t_log.clear()

    def show_case(self, user):
        c = self.cases.get(user)
        if not c:
            return
        self.sel_user = c["user"]
        self.d_name.configure(text=c.get("display_name") or c["user"])
        self.d_pill.set(STAGE_LABELS.get(c.get("stage"), c.get("stage")), T.STAGE_COLORS.get(c.get("stage"), "#888"))
        self.v_stage.set(STAGE_LABELS.get(c.get("stage"), ""))
        self.stage_menu.configure(state="normal")
        lh = c.get("last_health") or {}
        sub = f"{c['user']}  ·  opened {c.get('created', '')[:10]}  ·  updated {c.get('updated', '').replace('T', ' ')[:16]}"
        if lh:
            sub += (f"\nRecoverable Items {fmt_gb(lh.get('ri_bytes'))} of {fmt_gb(lh.get('quota_bytes'), 0)} "
                    f"({lh.get('pct')}%)  ·  DiscoveryHolds {fmt_gb(lh.get('dh_bytes'))}  ·  Archive {lh.get('archive_status')}")
        if is_stalled(c, self.app.cfg):
            sub += f"\n⚠ No meaningful drop in {self.app.cfg.get('stall_days', 2)} days. Try Nudge assistant, or check the console for errors."
        self.d_sub.configure(text=sub)
        snaps = c.get("snapshots") or []

        def pts(key):
            out = []
            for s in snaps:
                try:
                    v = s.get(key)
                    out.append((datetime.fromisoformat(s["ts"]), None if v is None else v / GB))
                except Exception:
                    pass
            return out
        self.chart.set_series([("Recoverable Items", T.LEVEL_COLORS["critical"], pts("ri")),
                               ("DiscoveryHolds", T.LEVEL_COLORS["over"], pts("dh")),
                               ("Archive deleted", T.pick(T.ACCENT, W.mode()), pts("arch_deleted"))])
        self.t_log.clear()
        for ev in c.get("events") or []:
            kind = {"stage": "cmd", "ok": "ok", "err": "err", "warn": "warn"}.get(ev.get("kind"), "out")
            self.t_log.append({"ts": ev["ts"].replace("T", " ")[:16], "kind": kind, "session": "case", "text": ev["text"]})
        self.t_notes.delete("1.0", "end")
        self.t_notes.insert("1.0", c.get("notes") or "")
        self.t_orig.configure(state="normal")
        self.t_orig.delete("1.0", "end")
        orig = c.get("originals") or {}
        self.t_orig.insert("1.0", "\n".join(f"{k:<30} {v}" for k, v in orig.items()) or
                           "Recorded automatically before the Purge Wizard excludes this user.")
        self.t_orig.configure(state="disabled")

    # --------------------------------------------------------------- actions
    def refresh_one(self):
        if self.sel_user:
            self.app.run_job(f"Refresh {self.sel_user}", wf.purge_refresh, [self.sel_user],
                             on_done=lambda r: self.app._notify_pages("on_cases_changed"))

    def refresh_all(self):
        self.app.run_job("Refresh open cases", wf.refresh_open_cases,
                         on_done=lambda r: self.app._notify_pages("on_cases_changed"))

    def save_notes(self):
        if self.sel_user:
            self.cases.set_notes(self.sel_user, self.t_notes.get("1.0", "end").rstrip())
            self.app.engine.log("ok", "Workbench", f"Notes saved for {self.sel_user}.")

    def set_stage(self, label):
        if not self.sel_user:
            return
        key = next((k for k, l in STAGES if l == label), None)
        c = self.cases.get(self.sel_user)
        if key and c and key != c.get("stage"):
            if W.confirm(self, "Change stage", f"Set {self.sel_user} to “{label}” by hand? Use this to adopt a case "
                         "you started outside the Workbench, or to close one.", "Change"):
                self.cases.set_stage(self.sel_user, key, "Changed by hand.")
                self.app._notify_pages("on_cases_changed")
            else:
                self.v_stage.set(STAGE_LABELS.get(c.get("stage"), ""))

    def delete_case(self):
        if self.sel_user and W.confirm(self, "Delete case", f"Delete the case for {self.sel_user}, including its history? "
                                       "This doesn't change anything in Exchange.", "Delete", kind="danger"):
            self.cases.delete(self.sel_user)
            self.sel_user = None
            self.app._notify_pages("on_cases_changed")

    def export_log(self):
        c = self.cases.get(self.sel_user) if self.sel_user else None
        if not c:
            return
        p = filedialog.asksaveasfilename(parent=self, defaultextension=".txt",
                                         initialfile=f"Case {c['user'].split('@')[0]} {datetime.now():%Y-%m-%d}.txt")
        if not p:
            return
        with open(p, "w", encoding="utf-8") as f:
            f.write(f"Exchange Admin Workbench case: {c.get('display_name')} <{c['user']}>\nStage: {STAGE_LABELS.get(c.get('stage'))}\n\n")
            f.write("Original settings:\n" + "".join(f"  {k}: {v}\n" for k, v in (c.get("originals") or {}).items()) + "\n")
            f.write("Activity:\n" + "".join(f"  {e['ts']}  {e['text']}\n" for e in c.get("events") or []) + "\n")
            f.write("Size history (GB): time, Recoverable Items, DiscoveryHolds, archive deleted\n")
            for s in c.get("snapshots") or []:
                f.write(f"  {s['ts']}, {(s.get('ri') or 0) / GB:.2f}, {(s.get('dh') or 0) / GB:.2f}, "
                        f"{'' if s.get('arch_deleted') is None else round(s['arch_deleted'] / GB, 2)}\n")
            if c.get("notes"):
                f.write("\nNotes:\n" + c["notes"] + "\n")
        self.app.engine.log("ok", "Workbench", f"Case log saved to {p}")
