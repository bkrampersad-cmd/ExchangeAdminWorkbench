"""Generic page for a catalog tool (core/tools_catalog.py): form, confirmation, results table."""

import tkinter as tk
from datetime import datetime

import customtkinter as ctk

import os
import sys

from core import exo, export as EX, saved_reports as SR, workflows as wf
from core.tools_catalog import BY_ID, RISKS, risk_of

from .. import theme as T
from .. import widgets as W
from .base import Page


def risk_pill(parent, risk):
    r = RISKS[risk]
    return W.Pill(parent, r["label"], r["color"])


class ToolPage(Page):
    def __init__(self, parent, app, tool_id):
        self.tool = BY_ID[tool_id]
        self.vars = {}
        self.rows = []
        self.table = None
        self._saved_loaded = False
        self.ran_at = None
        super().__init__(parent, app)

    # ---------------------------------------------------------------- saved results (whole-tenant runs)
    def can_save(self):
        """Tools that can scan the whole tenant: no person field, or a person field with an Everyone option."""
        t = self.tool
        if t.get("no_save"):
            return False
        uf = next((f for f in t["fields"] if f["kind"] == "users"), None)
        return uf is None or bool(uf.get("all_label"))

    def _save_key(self):
        return "tool:" + self.tool["id"]

    def _account(self):
        return (self.app.profile or {}).get("id")

    def on_show(self):
        if not self._saved_loaded and not self.rows and not self._job and self.can_save():
            self._load_saved()
        self._paint_compare()

    def on_profile(self):
        """Another account: its own saved results."""
        if self._job:
            return
        self._saved_loaded = False
        self.rows = []
        if self.table:
            self.table.destroy()
            self.table = None
        self.count.configure(text="")
        self.ran_at = None
        if self.winfo_ismapped():
            self.on_show()

    def _load_saved(self):
        self._saved_loaded = True
        d = SR.load(self._account(), self._save_key())
        if not d:
            return
        self.rows = []
        if self.table:
            self.table.destroy()
            self.table = None
        for r in d["rows"]:
            self._add(dict(r))
        if self.table:
            self.table.autosize()
        self.ran_at = d["when"]
        self._last_run = (d.get("values") or {}, True)
        n = len(self.rows)
        self.count.configure(text=(f"{n} result(s)" if n else "Nothing found") + "  \u00b7  saved run, as of "
                             + f"{d['when']:%b %d, %I:%M %p}".replace(" 0", " ") + "  \u00b7  run it again to refresh")

    def _paint_compare(self):
        if not hasattr(self, "compare_btn"):
            return
        latest, prev = SR.info(self._account(), self._save_key()) if self.can_save() else (None, None)
        if prev and latest:
            self.compare_btn.configure(state="normal")
            tip = (f"What changed between the run of {prev:%b %d %I:%M %p} and the latest "
                   f"({latest:%b %d %I:%M %p})").replace(" 0", " ")
            if getattr(self, "_cmp_tip", None):
                self._cmp_tip.text = tip
            else:
                self._cmp_tip = W.Tooltip(self.compare_btn, tip)
        else:
            self.compare_btn.configure(state="disabled")

    def compare(self):
        acct = self._account()
        prev, latest = SR.load(acct, self._save_key(), "previous"), SR.load(acct, self._save_key())
        if not (prev and latest):
            W.message(self, "Nothing to compare yet", "Compare needs two saved runs of this report on the whole tenant. "
                      "Run it again later and the two most recent runs can be compared.")
            return
        from ..compare import CompareWindow
        CompareWindow(self, self.app, self.tool["title"], prev, latest, preferred_key=self.tool.get("compare_key"))

    def build(self):
        t = self.tool
        body = W.ScrollPage(self)
        body.pack(fill="both", expand=True, padx=14, pady=10)
        self.body = body
        hdr = ctk.CTkFrame(body, fg_color="transparent")
        hdr.pack(fill="x", pady=(2, 2))
        # The star is packed first so a long title can never push it out of the window.
        self.star_btn = W.button(hdr, "", self._star_menu, kind="secondary", width=112, height=28)
        self.star_btn.pack(side="right")
        self._paint_star()
        ctk.CTkLabel(hdr, text=t["title"], font=T.FONT_H1 if len(t["title"]) <= 34 else T.FONT_H2,
                     text_color=T.TEXT).pack(side="left")
        self.pill = risk_pill(hdr, t["risk"])
        self.pill.pack(side="left", padx=12)
        W.WrapLabel(body, text=t["summary"], font=T.FONT_BODY, text_color=T.MUTED).pack(anchor="w", fill="x")

        # What happens / can it be undone
        if t["risk"] != "read" or t.get("risk_for"):
            self.banner = ctk.CTkFrame(body, corner_radius=8)
            self.banner.pack(fill="x", pady=(8, 0))
            self.banner_lbl = W.WrapLabel(self.banner, text="", font=T.FONT_LABEL)
            self.banner_lbl.pack(anchor="w", fill="x", padx=12, pady=8)
        if t.get("note"):
            W.WrapLabel(body, text="Note: " + t["note"], font=T.FONT_SMALL, text_color=T.MUTED).pack(
                anchor="w", fill="x", pady=(6, 0))

        # Form
        form = W.panel(body)
        form.pack(fill="x", pady=8)
        grid = ctk.CTkFrame(form, fg_color="transparent", height=1)
        if t["fields"]:                 # a tool with no options shows just its Run button (no empty box)
            grid.pack(fill="x", padx=14, pady=12)
        grid.grid_columnconfigure(1, weight=1)
        r = 0
        self._change_rows = []          # rows only used when making a change: hidden while the tool is read-only
        for f in t["fields"]:
            ctk.CTkLabel(grid, text=f["label"] + (" *" if f.get("required") else ""), font=T.FONT_LABEL,
                         text_color=T.TEXT, anchor="w", justify="left",
                         wraplength=260).grid(row=r, column=0, sticky="nw", padx=(0, 14), pady=4)
            self._field(grid, f, r)
            if f.get("change_only"):
                self._change_rows.append(grid.grid_slaves(row=r))
            r += 1
        btns = ctk.CTkFrame(form, fg_color="transparent")
        btns.pack(fill="x", padx=14, pady=(0 if t["fields"] else 12, 12))
        self.run_btn = W.button(btns, self._run_label("read") if t["risk"] == "read" else "Review and apply…", self.run, width=180)
        self.run_btn.pack(side="left")
        self.err = ctk.CTkLabel(btns, text="", font=T.FONT_LABEL, text_color=T.DANGER)
        self.err.pack(side="left", padx=12)

        # Results
        rh = ctk.CTkFrame(body, fg_color="transparent")
        rh.pack(fill="x", pady=(4, 2))
        self.count = ctk.CTkLabel(rh, text="", font=T.FONT_LABEL, text_color=T.MUTED)
        self.count.pack(side="left")
        fmts = t.get("formats") or list(EX.DEFAULT_FORMATS)
        self.export_btn = W.button(rh, "Export\u2026" if len(fmts) > 1 else f"Export {fmts[0].upper()}\u2026",
                                   self.export_menu, kind="primary" if t["cat"] == "reports" else "secondary",
                                   width=110, height=28)
        self.export_btn.pack(side="right")
        if self.can_save():
            self.compare_btn = W.button(rh, "Compare with previous\u2026", self.compare, kind="secondary", width=170, height=28)
            self.compare_btn.pack(side="right", padx=(8, 0))
            self.compare_btn.configure(state="disabled")
        self.v_find = tk.StringVar()
        W.Entry(rh, textvariable=self.v_find, width=220, height=28,
                     placeholder_text="Filter results…").pack(side="right", padx=8)
        self.v_find.trace_add("write", lambda *a: self._apply_find())
        # Actions on selected rows (reports that can also fix what they find)
        self.act_btns = []
        if t.get("row_actions") or t.get("open"):
            ab = ctk.CTkFrame(body, fg_color=T.PANEL_ALT, corner_radius=8)
            ab.pack(fill="x", pady=(2, 4))
            top = ctk.CTkFrame(ab, fg_color="transparent")
            top.pack(fill="x")
            ctk.CTkLabel(top, text="Selected rows:", font=T.FONT_LABEL, text_color=T.TEXT).pack(side="left", padx=(12, 6), pady=(6, 2))
            if t.get("open"):                      # Users / Groups / Teams: the detail window
                b = W.button(top, "Open\u2026", self.open_row, height=28, width=80)
                b.pack(side="left", padx=3, pady=(6, 2))
                b.configure(state="disabled")
                self.act_btns.append(b)
            for i, a in enumerate(t.get("row_actions") or []):
                kind = "danger" if a["risk"] in ("danger", "tenant") else "secondary"
                b = W.button(top, a["label"], lambda i=i: self.row_action(i), kind=kind, height=28)
                b.pack(side="left", padx=3, pady=(6, 2))
                b.configure(state="disabled")
                self.act_btns.append(b)
            # On its own line, so it never gets cut off when a report has several actions
            self.sel_lbl = ctk.CTkLabel(ab, text=("Double-click a row to open it  \u00b7  " if t.get("open") else "")
                                        + "Ctrl+click to select several", font=T.FONT_SMALL,
                                        text_color=T.MUTED, height=16)
            self.sel_lbl.pack(anchor="w", padx=12, pady=(0, 6))
        # While it runs: progress, time, cancel. The rest of the app stays usable.
        self._job = None
        self.busy_box = ctk.CTkFrame(body, fg_color=T.PANEL_ALT, corner_radius=8)
        row1 = ctk.CTkFrame(self.busy_box, fg_color="transparent")
        row1.pack(fill="x", padx=12, pady=(10, 2))
        self.busy_bar = ctk.CTkProgressBar(row1, height=10, progress_color=T.ACCENT)
        self.busy_bar.pack(side="left", fill="x", expand=True)
        self.busy_cancel = W.button(row1, "Cancel", self._cancel_job, kind="secondary", width=80, height=26)
        self.busy_cancel.pack(side="left", padx=(12, 0))
        self.busy_lbl = ctk.CTkLabel(self.busy_box, text="", font=T.FONT_LABEL, text_color=T.TEXT, anchor="w")
        self.busy_lbl.pack(fill="x", padx=12)
        W.WrapLabel(self.busy_box, text="You can keep using the Workbench while this runs: open other tools and sections, "
                    "or run things on Entra ID or SharePoint. Results appear here, and you'll get a note when it's done. "
                    "Big tenants can take several minutes.", font=T.FONT_SMALL, text_color=T.MUTED).pack(
            anchor="w", fill="x", padx=12, pady=(0, 10))
        self.results = ctk.CTkFrame(body, fg_color="transparent", height=260)
        self.results.pack(fill="both", expand=True)
        self.undo_lbl = W.WrapLabel(body, text="", font=T.FONT_SMALL, text_color=T.MUTED)
        self.undo_lbl.pack(anchor="w", fill="x", pady=(4, 8))
        self._update_risk()

    # ---------------------------------------------------------------- form
    def _field(self, grid, f, r):
        k = f["kind"]
        if k == "users":
            box = ctk.CTkFrame(grid, fg_color="transparent")
            box.grid(row=r, column=1, sticky="ew", pady=4)
            if f.get("single"):
                v = tk.StringVar()
                W.Entry(box, textvariable=v, placeholder_text=f.get("placeholder") or "name@company.com").pack(fill="x")
                self.vars[f["key"]] = ("entry", v)
            else:
                tb = ctk.CTkTextbox(box, height=70, font=T.FONT_MONO)
                tb.pack(fill="x")
                self.vars[f["key"]] = ("text", tb)
                if self.app.shared_users and self.tool["risk"] == "read" and not f.get("noun"):   # never pre-fill targets of a change
                    tb.insert("1.0", "\n".join(self.app.shared_users))
            if f.get("all_label"):
                va = tk.BooleanVar(value=False)
                cb = ctk.CTkCheckBox(box, text=f["all_label"], variable=va, font=T.FONT_LABEL,
                                     command=lambda: self._toggle_all(f["key"]))
                cb.pack(anchor="w", pady=(4, 0))
                self.vars[f["key"] + "__all"] = ("bool", va)
        elif k == "bool":
            v = tk.BooleanVar(value=bool(f.get("default", False)))
            ctk.CTkCheckBox(grid, text="", variable=v).grid(row=r, column=1, sticky="w", pady=4)
            self.vars[f["key"]] = ("bool", v)
        elif k == "choice":
            v = tk.StringVar(value=f.get("default") or f["options"][0])
            ctk.CTkOptionMenu(grid, variable=v, values=f["options"], width=280,
                              command=lambda _v: self._update_risk()).grid(row=r, column=1, sticky="w", pady=4)
            self.vars[f["key"]] = ("str", v)
        elif k == "multiline":
            tb = ctk.CTkTextbox(grid, height=60, font=T.FONT_BODY)
            tb.grid(row=r, column=1, sticky="ew", pady=4)
            self.vars[f["key"]] = ("text", tb)
        elif k == "password":
            v = tk.StringVar()
            ctk.CTkEntry(grid, textvariable=v, width=320, show="\u2022", font=T.FONT_BODY).grid(row=r, column=1, sticky="w", pady=4)
            self.vars[f["key"]] = ("str", v)
        else:
            v = tk.StringVar(value="" if f.get("default") is None else str(f["default"]))
            W.Entry(grid, textvariable=v, width=320 if k != "number" else 100,
                         placeholder_text=f.get("placeholder", "")).grid(row=r, column=1, sticky="w", pady=4)
            self.vars[f["key"]] = ("str", v)

    def _toggle_all(self, key):
        kind, w = self.vars[key]
        on = self.vars[key + "__all"][1].get()
        if kind == "text":
            w.configure(state="disabled" if on else "normal")

    def values(self):
        out = {}
        for k, (kind, w) in self.vars.items():
            if kind == "text":
                out[k] = w.get("1.0", "end").strip()
            else:
                out[k] = w.get()
        return out

    def _update_risk(self):
        risk = risk_of(self.tool, self.values())
        for widgets in getattr(self, "_change_rows", []):
            for w in widgets:
                if risk == "read":
                    w.grid_remove()
                else:
                    w.grid()
        r = RISKS[risk]
        self.pill.set(r["label"], r["color"])
        if hasattr(self, "banner"):
            undo = self.tool.get("undo", "")
            if risk == "read":
                text, colors = "Preview: read-only, nothing is changed.", (("#E3F5EC", "#12301F"), ("#1E7F4F", "#7EDBA8"))
            elif risk == "safe":
                text, colors = "Can be undone. " + undo, (("#E8F0FE", "#14264A"), ("#1A4FB0", "#9CC1FF"))
            elif risk == "caution":
                text, colors = "⚠ Hard to undo. " + undo, (("#FFF4E5", "#3A2A12"), ("#7A4B00", "#F5C97A"))
            else:
                text = "⚠ " + (("Tenant-wide: changes every mailbox. " if risk == "tenant" else "") + undo).strip()
                colors = (("#FDECEC", "#3A1618"), ("#9A1C20", "#FF9B9E"))
            self.banner.configure(fg_color=colors[0])
            self.banner_lbl.configure(text=text, text_color=colors[1])
        self.run_btn.configure(text=self._run_label(risk),
                               fg_color=T.DANGER if risk in ("danger", "tenant") else T.ACCENT)

    # ---------------------------------------------------------------- favorites
    def _paint_star(self):
        on = self.app.favorites.is_fav("tool:" + self.tool["id"])
        self.star_btn.configure(text="\u2605 Favorite" if on else "\u2606 Favorite",
                                text_color="#B07D00" if on else T.TEXT)

    def on_favorites(self):
        self._paint_star()

    def _star_menu(self):
        key = "tool:" + self.tool["id"]
        fav = self.app.favorites
        m = tk.Menu(self, tearoff=False, font=T.FONT_LABEL)
        if fav.is_fav(key):
            m.add_command(label="\u2605 Remove from Favorites", command=lambda: fav.toggle(key))
        else:
            m.add_command(label="\u2606 Add to Favorites", command=lambda: fav.toggle(key))
        if self.tool["fields"]:
            m.add_command(label="Add with these inputs\u2026 (opens ready to run)", command=self._fav_with_inputs)
        m.add_separator()
        m.add_command(label="Open Favorites", command=lambda: self.app.show("favorites"))
        b = self.star_btn
        try:
            m.tk_popup(b.winfo_rootx(), b.winfo_rooty() + b.winfo_height())
        finally:
            m.grab_release()

    def _fav_with_inputs(self):
        from .favorites import describe_values
        vals = {k: v for k, v in self.values().items() if v not in ("", None)}
        for f in self.tool["fields"]:
            if f["kind"] == "password":
                vals.pop(f["key"], None)
        key = "tool:" + self.tool["id"]
        desc = describe_values(key, vals)
        name = W.ask_text(self, "Add with these inputs", "Name for this favorite (shown on its card):",
                          f"{self.tool['title']}: {desc[:40]}" if desc else self.tool["title"])
        if name is None:
            return
        self.app.favorites.add(key, label=name.strip() or None, values=vals)
        self.app.notify("\u2605 Added to Favorites with these inputs", "favorites", seconds=6, open_text="Favorites")

    def _run_label(self, risk):
        if risk != "read":
            return "Review and apply\u2026"
        if self.tool["cat"] == "reports":
            return "Run report"
        return "Show" if any(f["key"] == "action" for f in self.tool["fields"]) else "Run check"

    # ---------------------------------------------------------------- run
    def _targets(self, v):
        uf = next((f for f in self.tool["fields"] if f["kind"] == "users"), None)
        if not uf:
            return None, None
        if v.get(uf["key"] + "__all"):
            return None, None
        users = exo.parse_user_list(v.get(uf["key"], ""))
        noun = uf.get("noun", "mailbox")
        if not users:
            return None, f"Enter at least one {noun if uf.get('single') else noun + ' (one per line)'}" + \
                (f", or tick “{uf['all_label']}”." if uf.get("all_label") else ".")
        if uf.get("single"):
            users = users[:1]
        return users, None

    def run(self):
        t = self.tool
        v = self.values()
        self.err.configure(text="")
        reading = risk_of(t, v) == "read"
        for f in t["fields"]:
            if f.get("change_only") and reading:          # only needed when making a change (e.g. aliases: Show needs none)
                continue
            if f.get("required") and not str(v.get(f["key"], "")).strip():
                self.err.configure(text=f"“{f['label']}” is required.")
                return
        if t.get("validate"):                               # tool-specific check before anything runs
            problem = t["validate"](v)
            if problem:
                self.err.configure(text=problem)
                return
        targets, problem = self._targets(v)
        if problem:
            self.err.configure(text=problem)
            return
        if t.get("each") or (t.get("custom") and not any(f.get("all_label") for f in t["fields"])):
            if targets is None and any(f["kind"] == "users" for f in t["fields"]):
                self.err.configure(text="Enter at least one.")
                return
        risk = risk_of(t, v)
        fv = {k: val for k, val in v.items() if k != "targets" and not k.endswith("__all")}
        if risk != "read" and not self._confirm(risk, fv, targets):
            return
        self._clear()
        self._last_run = (fv, targets is None)
        job = self.app.run_job(t["title"], wf.run_tool, t["id"], fv, targets, self._add,
                               on_done=lambda r: self._done(risk), on_error=self._failed,
                               need=t.get("session", "exo"), on_progress=self._on_progress)
        if job:
            self._busy(job)

    def _confirm(self, risk, values, targets):
        t = self.tool
        if t.get("batch"):
            cmds = [t["batch"](values, targets)[1]]
        elif t.get("each"):
            cmds = [t["each"](u, values)[1] for u in (targets or [])[:3]]
        else:
            cmds = []
        who = ""
        uf = next((f for f in t["fields"] if f["kind"] == "users"), {})
        if targets:
            who = (f"\n\nApplies to {len(targets)} {uf.get('noun', 'mailbox')}(s): " + ", ".join(targets[:8])
                   + ("…" if len(targets) > 8 else ""))
        elif t["cat"] == "tenant" or risk == "tenant":
            who = "\n\nApplies to the whole tenant."
        text = (RISKS[risk]["text"] + who + ("\n\nCommands:\n  " + "\n  ".join(cmds) if cmds else "")
                + ("\n  …" if targets and len(targets) > 3 and t.get("each") else ""))
        undo = t.get("undo")
        if risk == "safe":
            return W.confirm(self, t["title"], text, "Proceed", undo_text=("Can be undone: " + undo) if undo else None)
        if risk == "caution":
            return W.confirm(self, t["title"], text, "Proceed", kind="danger", undo_text="Hard to undo: " + (undo or ""),
                             aware_text="I understand this is hard to undo")
        word = t.get("typed") or "PROCEED"
        return W.confirm(self, t["title"], text, "Proceed", kind="danger",
                         undo_text=(undo or "This can't be undone."),
                         aware_text="I am aware this can't be undone" if (risk == "danger" or t.get("irreversible"))
                         else "I am aware this changes every mailbox in the tenant",
                         typed_word=word)

    # ---------------------------------------------------------------- running
    def _busy(self, job):
        self._job = job
        self.run_btn.configure(state="disabled", text="Running\u2026")
        self.busy_box.pack(fill="x", pady=(2, 6), before=self.results)
        self.busy_bar.configure(mode="indeterminate")
        self.busy_bar.start()
        self.busy_cancel.configure(state="normal", text="Cancel")
        self._on_progress(0, 0, "")

    def _on_progress(self, done, total, text):
        job = self._job
        if not job:
            return
        import time as _t
        waiting = job.started is None
        took = self.app.elapsed(_t.time() - job.started) if job.started else ""
        if total:
            if self.busy_bar.cget("mode") != "determinate":
                self.busy_bar.stop()
                self.busy_bar.configure(mode="determinate")
            self.busy_bar.set(min(1, done / total))
            what = f"{done} of {total}" + (f": {text}" if text else "")
        elif done:
            what = f"{done} loaded so far" + (f": {text}" if text else "")
        elif text and not waiting:
            what = text + "\u2026"     # a step with no count ("Finding teams")
        else:
            what = "Waiting for another task on this connection to finish\u2026" if waiting else "Working\u2026"
        rows = f"  \u00b7  {len(self.rows)} result(s) so far" if self.rows else ""
        self.busy_lbl.configure(text=what + (f"  \u00b7  {took} elapsed" if took else "") + rows)
        self.count.configure(text="Running\u2026")

    def _idle(self):
        self._job = None
        self.busy_bar.stop()
        self.busy_box.pack_forget()
        self.run_btn.configure(state="normal")
        self._update_risk()

    def _cancel_job(self):
        if self._job:
            self.busy_cancel.configure(state="disabled", text="Stopping\u2026")
            self.app.engine.cancel(self._job.id)

    def _failed(self, msg):
        self._idle()
        n = len(self.rows)
        self.count.configure(text=("Canceled" if msg == "Canceled." else "Didn't finish")
                             + (f": {n} result(s) before it stopped" if n else "."))

    # ---------------------------------------------------------------- results
    def _clear(self):
        self.rows = []
        if self.table:
            self.table.destroy()
            self.table = None
        self.count.configure(text="Running…")
        self.undo_lbl.configure(text="")

    def _add(self, row):
        self.rows.append(row)
        row["_iid"] = str(len(self.rows))
        if not self.table:
            cols = []
            for k in row.keys():
                if k == "_iid" or k in (self.tool.get("hide_cols") or []):
                    continue
                w = max(90, min(420, 8 * max(len(k), len(str(row.get(k, ""))) + 2)))
                cols.append({"key": k, "title": k, "width": w,
                             "anchor": "e" if isinstance(row.get(k), (int, float)) and not isinstance(row.get(k), bool) else "w",
                             "fmt": lambda val, r: "" if val is None else ("Yes" if val is True else "No" if val is False else str(val))})
            self.table = W.DataTable(self.results, cols, "tool_" + self.tool["id"], self.app, height=12,
                                     on_select=self._on_select, on_double=self.open_row if self.tool.get("open") else None)
            self.table.pack(fill="both", expand=True)
        tags = ()
        hl = self.tool.get("highlight")
        if hl:
            col, want = hl
            val = row.get(col)
            if (want == "*" and val) or (want is not None and want != "*" and val == want):
                tags = ("over",)
        if str(row.get("Result", "")).startswith("Error"):
            tags = ("over",)
        self.table.upsert(row["_iid"], row, tags)
        self.count.configure(text=f"{len(self.rows)} result(s)")

    def _done(self, risk):
        self._idle()
        if self.table:
            self.table.autosize()
        try:
            self.app.favorites.record_run("tool:" + self.tool["id"])
        except Exception:
            pass
        n = len(self.rows)
        errs = sum(1 for r in self.rows if str(r.get("Result", "")).startswith("Error"))
        self.ran_at = datetime.now()
        when = f"  ·  as of {self.ran_at:%b %d, %I:%M %p}".replace(" 0", " ")
        self.count.configure(text=(f"{n} result(s)" if n else "Nothing found.") + (f"  ·  {errs} error(s)" if errs else "") + when)
        if risk != "read" and self.tool.get("undo"):
            self.undo_lbl.configure(text="To undo: " + self.tool["undo"])
        if risk == "read":
            values, everyone = getattr(self, "_last_run", ({}, False))
            if self.can_save() and everyone and self._account():
                try:
                    when = SR.save(self._account(), self._save_key(), self.tool["title"], self.rows,
                                   {k: v for k, v in values.items() if isinstance(v, (str, int, float, bool))})
                    self.ran_at = when or self.ran_at
                    self._saved_loaded = True
                except Exception as e:
                    self.app.engine.log("warn", "Workbench", f"Couldn't save the results of {self.tool['title']}: {e}")
                self._paint_compare()
            self._remember_result()                  # after saving, so the section list shows the new date
        if self.tool.get("links"):                       # e.g. OneDrive access: show the links to copy or open
            items = [(self.tool["links"]["label"](r), r.get("Link")) for r in self.rows
                     if r.get("Link") and str(r.get("Result", "")) == "Done" and r.get("Action") != "Access removed"]
            if items:
                W.show_links(self, self.tool["links"]["title"], self.tool["links"]["intro"], items)

    def _remember_result(self):
        """Keep a small summary of this report's last run for the Dashboard tiles."""
        prof = self.app.profile
        if not prof:
            return
        values, everyone = getattr(self, "_last_run", ({}, False))
        flagged = sum(1 for r in self.rows if self._row_tags(r))
        cache = dict(self.app.cfg.get("report_cache") or {})
        mine = dict(cache.get(prof["id"]) or {})
        mine[self.tool["id"]] = {"rows": len(self.rows), "flagged": flagged, "all": everyone,
                                 "values": {k: v for k, v in values.items() if isinstance(v, (str, int, float, bool))},
                                 "when": datetime.now().isoformat(timespec="seconds")}
        cache[prof["id"]] = mine
        self.app.cfg["report_cache"] = cache
        self.app.save_config_soon()
        self.app._notify_pages("on_report_cached", self.tool["id"])

    def preset(self, values=None, everyone=False, autorun=False):
        """Fill the form (used by Dashboard tiles), optionally tick All and run it."""
        for k, val in (values or {}).items():
            if k not in self.vars:
                continue
            kind, w = self.vars[k]
            if kind == "text":
                w.configure(state="normal")
                w.delete("1.0", "end")
                w.insert("1.0", str(val))
            else:
                w.set(val)
        for k, (kind, w) in list(self.vars.items()):
            if k.endswith("__all"):
                w.set(bool(everyone))
                self._toggle_all(k[:-5])
        self._update_risk()
        if autorun and self.app.engine.session(self.tool.get("session", "exo")).connected and \
                risk_of(self.tool, self.values()) == "read":
            self.after(150, self.run)

    def _row_tags(self, row):
        tags = ()
        hl = self.tool.get("highlight")
        if hl:
            col, want = hl
            val = row.get(col)
            if (want == "*" and val) or (want is not None and want != "*" and val == want):
                tags = ("over",)
        if str(row.get("Result", "")).startswith("Error"):
            tags = ("over",)
        return tags

    def _apply_find(self):
        if not self.table:
            return
        qx = self.v_find.get().strip().lower()
        keep = [r["_iid"] for r in self.rows if r["_iid"] in self.table.rows and
                (not qx or any(qx in str(v).lower() for k, v in r.items() if k != "_iid"))]
        self.table.detach_all_except(keep)
        self.count.configure(text=f"Showing {len(keep)} of {len(self.table.rows)}")

    def _on_select(self, rows):
        for b in self.act_btns:
            b.configure(state="normal" if rows else "disabled")
        if hasattr(self, "sel_lbl"):
            self.sel_lbl.configure(text=f"{len(rows)} selected" if rows else
                                   ("Double-click a row to open it  \u00b7  " if self.tool.get("open") else "") + "Ctrl+click to select several")

    def open_row(self, rows=None):
        rows = rows or (self.table.selected() if self.table else [])
        if rows and self.tool.get("open"):
            from ..directory import open_detail
            open_detail(self.app, self, self.tool["open"], rows[0])

    def row_action(self, i):
        act = self.tool["row_actions"][i]
        rows = self.table.selected() if self.table else []
        if not rows:
            return
        built = [act["build"](r) for r in rows]
        usable = [b for b in built if b and not isinstance(b, str)]      # a build can return a reason it skips a row
        reasons = sorted({b for b in built if isinstance(b, str)})
        cmds = [b[1] for b in usable[:4]]
        n = len(usable)
        if not n:
            W.message(self, act["label"], "None of the selected rows can be changed this way."
                      + ("\n\n" + "\n".join("\u2022 " + r[:1].upper() + r[1:] + "." for r in reasons[:5]) if reasons else ""))
            return
        label = act["label"].rstrip("…")
        text = (f"{label} for {n} selected row(s).\n\nCommands:\n  " + "\n  ".join(cmds) + ("\n  …" if n > 4 else ""))
        if reasons:
            text += f"\n\n{len(rows) - n} row(s) will be skipped: " + "; ".join(reasons[:3]) + "."
        risk = act["risk"]
        if risk == "safe":
            u = act.get("undo", "")
            ok = W.confirm(self, label, text, "Proceed", undo_text=u if u.startswith("Nothing") else "Can be undone: " + u)
        elif risk == "caution":
            ok = W.confirm(self, label, text, "Proceed", kind="danger", undo_text=act.get("undo", ""),
                           aware_text="I understand this is hard to undo")
        else:
            ok = W.confirm(self, label, text, "Proceed", kind="danger", undo_text=act.get("undo", ""),
                           aware_text="I am aware this can't be undone", typed_word=act.get("typed") or "PROCEED")
        if not ok:
            return
        self.app.run_job(label, wf.run_row_action, self.tool["id"], i, rows,
                         lambda r, good, msg, a=act: self._row_result(r, good, msg, a),
                         need=act.get("session") or self.tool.get("session", "exo"))

    def _row_result(self, row, good, msg, act):
        if good and act.get("remove"):
            self.table.remove(row["_iid"])
            self.rows = [r for r in self.rows if r["_iid"] != row["_iid"]]
        elif good and act.get("update"):
            row.update(act["update"])
            self.table.upsert(row["_iid"], row, self._row_tags(row))
        elif not good:
            row["Result"] = msg
            self.app.engine.log("err", "Workbench", f"{act['label']}: {msg}")
        self.count.configure(text=f"{len(self.table.rows)} result(s)")

    def export_menu(self):
        """Export menu: the formats this tool/report offers (Reports: Excel, PDF, Word, CSV; other tools: Excel, CSV)."""
        if not self.rows:
            W.message(self, "Nothing to export", "Run it first; the results can then be exported.")
            return
        fmts = self.tool.get("formats") or list(EX.DEFAULT_FORMATS)
        if len(fmts) == 1:
            self.export(fmts[0])
            return
        m = tk.Menu(self, tearoff=False, font=T.FONT_LABEL)
        for f in fmts:
            m.add_command(label=EX.FORMATS[f][0], command=lambda f=f: self.export(f))
        b = self.export_btn
        try:
            m.tk_popup(b.winfo_rootx(), b.winfo_rooty() + b.winfo_height())
        finally:
            m.grab_release()

    def _export_rows(self):
        """The rows the table shows (filter applied, in its current sort order)."""
        if not self.table:
            return list(self.rows)
        by = {r["_iid"]: r for r in self.rows}
        try:
            order = list(self.table.tree.get_children(""))
        except Exception:
            order = []
        rows = [by[i] for i in order if i in by]
        return rows if rows or not order else list(self.rows)

    def export(self, fmt="csv"):
        from tkinter import filedialog
        rows = self._export_rows()
        if not rows:
            return
        hidden = set(self.tool.get("hide_cols") or [])
        keys = []
        for r in rows:
            for k in r:
                if k != "_iid" and k not in hidden and k not in keys:
                    keys.append(k)
        label, ext = EX.FORMATS[fmt]
        ran = getattr(self, "ran_at", None) or datetime.now()
        name = f"{self.tool['title']} as of {ran:%Y-%m-%d %H%M}{ext}"
        name = "".join(ch for ch in name if ch.isalnum() or ch in " ._-()").strip()
        last_dir = self.app.cfg.get("export_dir") or os.path.expanduser("~/Documents")
        path = filedialog.asksaveasfilename(parent=self, title=f"Export {label}", defaultextension=ext,
                                            initialfile=name, initialdir=last_dir if os.path.isdir(last_dir) else None,
                                            filetypes=[(label, "*" + ext), ("All files", "*.*")])
        if not path:
            return
        prof = self.app.profile or {}
        sub = [f"Results as of {ran:%B %d, %Y %I:%M %p}".replace(" 0", " "),
               f"Tenant: {prof.get('tenant_name') or prof.get('name') or ''}".rstrip(": ")]
        if self.v_find.get().strip():
            sub.append(f"Filtered: \u201c{self.v_find.get().strip()}\u201d ({len(rows)} of {len(self.rows)} rows)")
        values, _ = getattr(self, "_last_run", ({}, False))
        opts = []
        for f in self.tool["fields"]:
            val = values.get(f["key"])
            if f["kind"] in ("users", "password") or val in (None, "", False):
                continue
            opts.append(f"{f['label']}: {'Yes' if val is True else val}")
        if opts:
            sub.append("Options: " + "; ".join(opts))
        if fmt == "csv":                          # a CSV has no title area: the date goes in a last column
            stamp = f"{ran:%Y-%m-%d %H:%M}"
            keys = keys + ["Results as of"]
            rows = [dict(r, **{"Results as of": stamp}) for r in rows]
        try:
            EX.export(path, fmt, self.tool["title"], keys, rows, sub)
        except ImportError as e:
            W.message(self, "Couldn't export", f"This export needs a Python package that isn't installed ({e.name}). "
                      "Run build_exe.bat again (it installs requirements.txt), or: pip install openpyxl python-docx", "error")
            return
        except PermissionError:
            W.message(self, "Couldn't export", f"{os.path.basename(path)} is open in another program. Close it and try again.", "error")
            return
        except Exception as e:
            W.message(self, "Couldn't export", str(e), "error")
            return
        self.app.cfg["export_dir"] = os.path.dirname(path)
        self.app.save_config_soon()
        self.app.engine.log("ok", "Workbench", f"Exported {len(rows)} rows to {path}")
        if W.confirm(self, "Exported", f"Saved {len(rows)} row(s) to:\n{path}", "Open it"):
            try:
                if sys.platform == "win32":
                    os.startfile(path)
                else:
                    import subprocess
                    subprocess.Popen(["xdg-open", path])
            except Exception as e:
                W.message(self, "Couldn't open it", str(e), "error")

    def receive_users(self, users):
        for k, (kind, w) in self.vars.items():
            if k == "targets":
                if kind == "text":
                    w.delete("1.0", "end")
                    w.insert("1.0", "\n".join(users))
                else:
                    w.set(users[0] if users else "")
