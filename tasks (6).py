"""Tasks: what's running now, what Microsoft is still doing, and what ran before (including what was interrupted)."""

import time
import tkinter as tk
from datetime import datetime

import customtkinter as ctk

from core.exo import fmt_gb

from .. import theme as T
from .. import widgets as W
from .base import Page

LANE_NAMES = {"exo": "Exchange", "ipps": "Purview", "graph": "Entra ID", "spo": "SharePoint"}
STATUS = {"done": "✓ Done", "failed": "✕ Failed", "canceled": "Canceled", "interrupted": "⚠ Interrupted",
          "running": "Running"}


def _when(iso):
    try:
        d = datetime.fromisoformat(iso)
    except Exception:
        return iso or ""
    return d.strftime("%I:%M %p").lstrip("0") if d.date() == datetime.now().date() else d.strftime("%b %d, %I:%M %p").replace(" 0", " ")


def _took(a, b):
    try:
        s = int((datetime.fromisoformat(b) - datetime.fromisoformat(a)).total_seconds())
    except Exception:
        return ""
    return f"{s // 3600}:{s % 3600 // 60:02d}:{s % 60:02d}" if s >= 3600 else f"{s // 60}:{s % 60:02d}"


HIST_COLS = [
    {"key": "started", "title": "Started", "width": 130, "fmt": lambda v, r: _when(v), "sort": lambda r: r.get("started", "")},
    {"key": "name", "title": "Task", "width": 230},
    {"key": "account", "title": "Account", "width": 120},
    {"key": "took", "title": "Took", "width": 70, "anchor": "e"},
    {"key": "status", "title": "Result", "width": 110, "fmt": lambda v, r: STATUS.get(v, v)},
    {"key": "detail", "title": "Details", "width": 520, "stretch": True},
]


def check_cloud(ctx, entries):
    """Ask Microsoft how each tracked piece of cloud work is doing."""
    out = []
    for c in entries:
        ctx.check()
        sess = ctx.session(c.get("session") or "ipps")
        if not sess.connected:
            out.append((c["id"], None, f"Connect {LANE_NAMES.get(c.get('session'), 'Purview')} to check this."))
            continue
        r = ctx.run(sess, ("# tool:cloud_check {}\n" + c["check"], c["check"].split("|")[0].strip()), json_out=True, quiet=True)
        row = r.first() if hasattr(r, "first") else None
        if not r.ok or not row:
            err = (r.errors[0] if r.errors else "Not found (it may have been removed).")
            out.append((c["id"], "NotFound" if "couldn't be found" in err.lower() or "not found" in err.lower() else None, err))
            continue
        out.append((c["id"], str(row.get("Status") or ""), str(row.get("Detail") or "")))
    return out


def check_everything(ctx, entries, purge_users):
    """Tasks › Check now: the tracked cloud work, plus Purge Wizard purges (re-measures DiscoveryHolds and moves a
    case to Ready to re-add when it's near 0, the same as Refresh in the Purge Wizard)."""
    from core import workflows as wf
    results = check_cloud(ctx, entries) if entries else []
    if purge_users and ctx.exo.connected:
        wf.purge_refresh(ctx, purge_users)
    return results


class TasksPage(Page):
    def build(self):
        self._last_check = 0
        body = W.ScrollPage(self)
        body.pack(fill="both", expand=True, padx=18, pady=12)
        W.title(body, "Tasks", "What's running now, what Microsoft is still working on, and everything that ran before, "
                "including tasks that stopped because the Workbench was closed.").pack(anchor="w", fill="x", pady=(4, 8))

        # Running on this PC
        p = W.panel(body)
        p.pack(fill="x", pady=6)
        hdr = ctk.CTkFrame(p, fg_color="transparent")
        hdr.pack(fill="x", padx=16, pady=(12, 0))
        W.section(hdr, "Running on this PC").pack(side="left")
        self.b_cancel_all = W.button(hdr, "Cancel all", lambda: self.app.engine.cancel(), kind="secondary", width=100, height=26)
        W.WrapLabel(p, text="Reports, checks and changes run in the Workbench's own PowerShell sessions. You can keep "
                    "working while they run. Closing the Workbench stops them; anything already changed stays changed, "
                    "and the history below shows where each one stopped.", font=T.FONT_SMALL,
                    text_color=T.MUTED).pack(anchor="w", fill="x", padx=16, pady=(2, 4))
        self.run_box = ctk.CTkFrame(p, fg_color="transparent")
        self.run_box.pack(fill="x", padx=16, pady=(0, 12))
        self._run_rows = {}

        # Microsoft is still working on
        p = W.panel(body)
        p.pack(fill="x", pady=6)
        hdr = ctk.CTkFrame(p, fg_color="transparent")
        hdr.pack(fill="x", padx=16, pady=(12, 0))
        W.section(hdr, "Still running in Microsoft 365").pack(side="left")
        W.button(hdr, "Check now", self.check_now, kind="secondary", width=100, height=26).pack(side="right")
        W.WrapLabel(p, text="Work Microsoft carries on by itself, even with the Workbench closed: email searches and "
                    "deletions (Remove an email from mailboxes), Purge Wizard purges and retention policy deployments. "
                    "The Workbench checks them when you open this page, and you can check any time.",
                    font=T.FONT_SMALL, text_color=T.MUTED).pack(anchor="w", fill="x", padx=16, pady=(2, 4))
        self.cloud_box = ctk.CTkFrame(p, fg_color="transparent")
        self.cloud_box.pack(fill="x", padx=16, pady=(0, 12))

        # History
        p = W.panel(body)
        p.pack(fill="both", expand=True, pady=6)
        hdr = ctk.CTkFrame(p, fg_color="transparent")
        hdr.pack(fill="x", padx=16, pady=(12, 4))
        W.section(hdr, "History").pack(side="left")
        self.v_show = tk.StringVar(value="All")
        ctk.CTkSegmentedButton(hdr, values=["All", "Problems only"], variable=self.v_show,
                               command=lambda v: self.refresh_history()).pack(side="left", padx=14)
        W.button(hdr, "Clear history", self.clear, kind="secondary", width=110, height=26).pack(side="right")
        ctk.CTkLabel(p, text="Double-click a task to open the tool it came from.", font=T.FONT_SMALL,
                     text_color=T.MUTED).pack(anchor="w", padx=16)
        self.hist = W.DataTable(p, HIST_COLS, "tasks_history", self.app, height=12, selectmode="browse",
                                on_double=self._open_hist, on_select=self._show_detail)
        self.hist.pack(fill="both", expand=True, padx=12, pady=(4, 4))
        # The Details column is cut off when it's long: the selected task's full text shows here.
        self.detail = W.WrapLabel(p, text="Click a task to see its full details here.", font=T.FONT_SMALL,
                                  text_color=T.MUTED, inset=40)
        self.detail.pack(anchor="w", fill="x", padx=16, pady=(0, 12))

    def _show_detail(self, rows):
        r = rows[0] if rows else None
        if not r:
            self.detail.configure(text="Click a task to see its full details here.", text_color=T.MUTED)
            return
        bits = [str(r.get("name") or ""), STATUS.get(r.get("status"), str(r.get("status") or ""))]
        bits = [b for b in bits if b]
        self.detail.configure(text=" \u00b7 ".join(bits) + ": " + str(r.get("detail") or ""), text_color=T.TEXT)

    # -------------------------------------------------------------- refresh
    def on_show(self):
        self.refresh()
        self._tick()
        st = self.app.tasks
        acct = (self.app.profile or {}).get("id")
        if st.open_cloud(acct) and time.time() - self._last_check > 300 and self.app.engine.ipps.connected:
            self.check_now(quiet=True)

    def _tick(self):
        if not self.winfo_ismapped():
            return
        self.refresh_running()
        self.after(1000, self._tick)

    def refresh(self):
        self.refresh_running()
        self.refresh_cloud()
        self.refresh_history()

    def refresh_running(self):
        e = self.app.engine
        jobs = [(j, False) for j in e.jobs_running()] + [(j, True) for j in list(e.queued)]
        ids = {j.id for j, _ in jobs}
        for jid in list(self._run_rows):
            if jid not in ids:
                self._run_rows.pop(jid)[0].destroy()
        if not jobs:
            if not getattr(self, "_idle_lbl", None) or not self._idle_lbl.winfo_exists():
                self._idle_lbl = ctk.CTkLabel(self.run_box, text="Nothing is running.", font=T.FONT_LABEL,
                                              text_color=T.MUTED)
                self._idle_lbl.pack(anchor="w")
            self.b_cancel_all.pack_forget()
            return
        if getattr(self, "_idle_lbl", None) and self._idle_lbl.winfo_exists():
            self._idle_lbl.destroy()
        if len(jobs) > 1:
            self.b_cancel_all.pack(side="right")
        else:
            self.b_cancel_all.pack_forget()
        for j, waiting in jobs:
            if j.id not in self._run_rows:
                f = ctk.CTkFrame(self.run_box, fg_color=T.PANEL_ALT, corner_radius=8)
                f.pack(fill="x", pady=3)
                top = ctk.CTkFrame(f, fg_color="transparent")
                top.pack(fill="x", padx=10, pady=(8, 2))
                ctk.CTkLabel(top, text=j.name, font=T.FONT_H3, text_color=T.TEXT).pack(side="left")
                W.button(top, "Cancel", lambda jid=j.id: self.app.engine.cancel(jid), kind="secondary", width=70,
                         height=24).pack(side="right")
                origin = self.app._origin.get(j.id)
                if origin and origin != "tasks":
                    W.button(top, "Open", lambda o=origin: self.app.show(o), kind="secondary", width=60,
                             height=24).pack(side="right", padx=6)
                bar = ctk.CTkProgressBar(f, height=8, progress_color=T.ACCENT)
                bar.pack(fill="x", padx=10)
                lbl = ctk.CTkLabel(f, text="", font=T.FONT_SMALL, text_color=T.MUTED, anchor="w")
                lbl.pack(fill="x", padx=10, pady=(2, 8))
                self._run_rows[j.id] = (f, bar, lbl)
            f, bar, lbl = self._run_rows[j.id]
            lane = LANE_NAMES.get(j.lane, j.lane)
            if waiting:
                bar.configure(mode="determinate")
                bar.set(0)
                lbl.configure(text=f"{lane} · waiting for the task ahead of it on this connection")
                continue
            d, t, x = self.app._job_progress.get(j.id, (0, 0, ""))
            if t:
                bar.configure(mode="determinate")
                bar.set(min(1, d / t))
            elif bar.cget("mode") != "indeterminate":
                bar.configure(mode="indeterminate")
                bar.start()
            started = datetime.fromtimestamp(j.started).strftime("%I:%M %p").lstrip("0") if j.started else ""
            bits = [lane, f"started {started}", f"{self.app.elapsed(time.time() - j.started)} so far" if j.started else ""]
            if t:
                bits.append(f"{d} of {t}" + (f": {x}" if x else ""))
            elif d:
                bits.append(f"{d} loaded")
            lbl.configure(text=" · ".join(b for b in bits if b))

    def refresh_cloud(self):
        for w in self.cloud_box.winfo_children():
            w.destroy()
        acct = (self.app.profile or {}).get("id")
        items = []
        for c in self.app.tasks.open_cloud(acct):
            info = c.get("state", "") + (f" · {c['detail']}" if c.get("detail") else "")
            checked = f" · checked {_when(c['checked'])}" if c.get("checked") else ""
            items.append((c["name"], f"Started {_when(c['started'])} · {info}{checked}", c.get("origin")))
        try:
            cases = self.app.engine.cases.open_cases()
        except Exception:
            cases = []
        for cs in cases:
            if cs.get("stage") == "purging":
                snap = (cs.get("snapshots") or [None])[-1]
                size = (f" DiscoveryHolds was {fmt_gb(snap.get('dh') or 0)} when checked {_when(snap['ts'])}."
                        if snap and snap.get("ts") else "")
                items.append((f"Purge: {cs['user']}", "Microsoft is clearing DiscoveryHolds (usually 1\u20132 days)." + size +
                              " Check now re-measures it; the Workbench also does every few hours while Exchange is "
                              "signed in, and moves it to Ready to re-add when it's near 0.", "purge"))
            elif cs.get("stage") == "excluded":
                items.append((f"Retention policy deployment: {cs['user']}", "Waiting for the policy to show Success "
                              "(Purge Wizard › Check).", "purge"))
        if not items:
            ctk.CTkLabel(self.cloud_box, text="Nothing in progress.", font=T.FONT_LABEL,
                         text_color=T.MUTED).pack(anchor="w")
            return
        for name, text, origin in items:
            f = ctk.CTkFrame(self.cloud_box, fg_color=T.PANEL_ALT, corner_radius=8)
            f.pack(fill="x", pady=3)
            top = ctk.CTkFrame(f, fg_color="transparent")
            top.pack(fill="x", padx=10, pady=(8, 0))
            ctk.CTkLabel(top, text=name, font=T.FONT_H3, text_color=T.TEXT).pack(side="left")
            if origin:
                W.button(top, "Open", lambda o=origin: self.app.show(o), kind="secondary", width=60,
                         height=24).pack(side="right")
            W.WrapLabel(f, text=text, font=T.FONT_SMALL, text_color=T.MUTED).pack(anchor="w", fill="x", padx=10, pady=(2, 8))

    def refresh_history(self):
        names = {p["id"]: p.get("name", "") for p in (self.app.cfg.get("profiles") or [])}
        rows = []
        for t in list(self.app.tasks.local) + [dict(c, name=c["name"] + " (Microsoft 365)") for c in self.app.tasks.cloud]:
            if t.get("status") == "running":
                continue
            if self.v_show.get() == "Problems only" and t.get("status") not in ("failed", "interrupted"):
                continue
            rows.append({"id": t["id"], "started": t.get("started", ""), "name": t.get("name", ""),
                         "account": names.get(t.get("account"), ""), "took": _took(t.get("started"), t.get("ended")),
                         "status": t.get("status", ""), "detail": t.get("detail", ""), "origin": t.get("origin")})
        rows.sort(key=lambda r: r["started"], reverse=True)
        self.hist.clear() if hasattr(self.hist, "clear") else None
        for r in rows:
            self.hist.upsert(r["id"], r, ("over",) if r["status"] in ("failed", "interrupted") else ())

    # -------------------------------------------------------------- actions
    def _open_hist(self, rows):
        if rows and rows[0].get("origin"):
            self.app.show(rows[0]["origin"])

    def clear(self):
        if W.confirm(self, "Clear history", "Remove finished tasks from the history? Running tasks and work still in "
                     "progress in Microsoft 365 are kept.", "Clear"):
            self.app.tasks.clear_finished()
            self.refresh_history()

    def check_now(self, quiet=False):
        acct = (self.app.profile or {}).get("id")
        entries = self.app.tasks.open_cloud(acct)
        try:
            purging = [c["user"] for c in self.app.engine.cases.open_cases() if c.get("stage") == "purging"]
        except Exception:
            purging = []
        if quiet and not self.app.engine.exo.connected:
            purging = []                     # opening the page never asks to sign in just to refresh purges
        if not entries and not purging:
            if not quiet:
                W.message(self, "Nothing to check", "Nothing tracked is still running in Microsoft 365.")
            return
        self._last_check = time.time()
        need = "both" if entries and purging else ("ipps" if entries else "exo")
        self.app.run_job("Check work in Microsoft 365", check_everything, entries, purging,
                         on_done=self._checked, need=need)

    def _checked(self, results):
        st = self.app.tasks
        for cid, status, detail in results or []:
            if status is None:
                st.update_cloud(cid, "Couldn't check", detail)
            elif status == "NotFound":
                st.update_cloud(cid, "Not found", detail, failed=True)
            elif status.startswith("Completed"):
                st.update_cloud(cid, "Completed", detail or None, finished=True)
            elif status in ("Failed", "Stopped"):
                st.update_cloud(cid, status, detail or None, failed=True)
            else:
                st.update_cloud(cid, status, detail or None)
        self.app._notify_pages("on_cases_changed")
        self.refresh()
