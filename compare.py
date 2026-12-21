"""Compare window: what changed between a saved report's previous run and its latest run, with export."""

import os
import sys
import tkinter as tk
from datetime import datetime

import customtkinter as ctk

from core import export as EX
from core import saved_reports as SR

from . import theme as T
from . import widgets as W


def _when(d):
    return f"{d:%a %b %d, %Y %I:%M %p}".replace(" 0", " ") if d else "?"


class CompareWindow(W.Window):
    """prev/latest: saved_reports.load() dicts. key: columns that identify a row (None = work it out).
    label_cols: columns shown to say which row it is (default: the key). project: row -> dict to compare."""

    def __init__(self, parent, app, title, prev, latest, key=None, label_cols=None, project=None, preferred_key=None):
        super().__init__(parent, show_delay=60)
        self.app, self.title_text = app, title
        self.prev, self.latest = prev, latest
        self.key, self.label_cols, self.project, self.preferred_key = key, label_cols, project, preferred_key
        self.title(f"What changed: {title}")
        self.configure(fg_color=T.BG)
        try:
            sc = self._get_window_scaling() or 1.0
        except Exception:
            sc = 1.0
        w, h = 1000, 640
        top = parent.winfo_toplevel()
        x = top.winfo_rootx() + max(0, (top.winfo_width() - int(w * sc)) // 2)
        y = top.winfo_rooty() + max(0, (top.winfo_height() - int(h * sc)) // 4)
        self.geometry(f"{w}x{h}+{x}+{y}")
        self.minsize(720, 420)
        self.transient(top)

        head = ctk.CTkFrame(self, fg_color="transparent")
        head.pack(fill="x", padx=18, pady=(14, 4))
        ctk.CTkLabel(head, text=f"What changed: {title}", font=T.FONT_H2, text_color=T.TEXT, anchor="w").pack(anchor="w")
        ctk.CTkLabel(head, text=f"Previous run: {_when(prev['when'])}  ({len(prev['rows'])} rows)      →      "
                                f"Latest run: {_when(latest['when'])}  ({len(latest['rows'])} rows)",
                     font=T.FONT_LABEL, text_color=T.MUTED, anchor="w").pack(anchor="w")
        if (prev.get("values") or {}) != (latest.get("values") or {}):
            ctk.CTkLabel(head, text="The two runs used different options, so some differences may come from that.",
                         font=T.FONT_SMALL, text_color="#B7791F", anchor="w").pack(anchor="w")
        self.lbl_sum = ctk.CTkLabel(head, text="", font=T.FONT_H3, text_color=T.TEXT, anchor="w")
        self.lbl_sum.pack(anchor="w", pady=(6, 0))

        bar = ctk.CTkFrame(self, fg_color="transparent")
        bar.pack(fill="x", padx=18, pady=(4, 4))
        ctk.CTkLabel(bar, text="Show:", font=T.FONT_LABEL, text_color=T.TEXT).pack(side="left")
        self.v_show = tk.StringVar(value="All changes")
        ctk.CTkSegmentedButton(bar, values=["All changes", "Added", "Removed", "Changed"], variable=self.v_show,
                               command=lambda _v: self._fill()).pack(side="left", padx=8)
        self.v_vol = tk.BooleanVar(value=False)
        ctk.CTkCheckBox(bar, text="Include sign-in, sync and other times", variable=self.v_vol, font=T.FONT_LABEL,
                        command=self._recompute).pack(side="left", padx=12)

        foot = ctk.CTkFrame(self, fg_color="transparent")
        foot.pack(side="bottom", fill="x", padx=18, pady=(4, 14))
        W.button(foot, "Close", self.destroy, kind="secondary", width=90).pack(side="right")
        self.export_btn = W.button(foot, "Export changes…", self._export_menu, width=150)
        self.export_btn.pack(side="right", padx=8)
        ctk.CTkLabel(foot, text="Rows are matched by: ", font=T.FONT_SMALL, text_color=T.MUTED).pack(side="left")
        self.lbl_key = ctk.CTkLabel(foot, text="", font=T.FONT_SMALL, text_color=T.MUTED)
        self.lbl_key.pack(side="left")

        self.detail = W.WrapLabel(self, text="Select a row to see everything that changed in it.", font=T.FONT_LABEL,
                                  text_color=T.MUTED, anchor="w", justify="left")
        self.detail.pack(side="bottom", fill="x", padx=18, pady=(2, 0))
        self.box = ctk.CTkFrame(self, fg_color="transparent")
        self.box.pack(fill="both", expand=True, padx=18, pady=4)
        self.table = None
        self._recompute()
        try:
            self.lift()
            self.focus_force()
        except Exception:
            pass

    def _rows(self, which):
        rows = which["rows"]
        return [self.project(r) for r in rows] if self.project else rows

    def _recompute(self):
        old, new = self._rows(self.prev), self._rows(self.latest)
        key = self.key or SR.pick_key(old, new, self.preferred_key)
        self.changes, self.summary, self.used_key = SR.compare(old, new, key=key, include_volatile=self.v_vol.get())
        if self.label_cols and self.used_key:              # show readable columns, not ids
            by = {}
            for r in new + old:
                by.setdefault(tuple(SR._text(r.get(k)).lower() for k in self.used_key), r)
            fixed = []
            for c in self.changes:
                src = by.get(tuple(str(c.get(k, "")).lower() for k in self.used_key), {})
                other = {k: v for k, v in c.items() if k not in ("Change", "What changed") and k not in self.used_key}
                fixed.append({"Change": c["Change"], **{lc: SR._text(src.get(lc)) for lc in self.label_cols}, **other,
                              "What changed": c.get("What changed", "")})
            self.changes = fixed
        s = self.summary
        bits = [f"{s['added']} added", f"{s['removed']} removed"] + ([f"{s['changed']} changed"] if self.used_key else [])
        self.lbl_sum.configure(text=("No changes." if not self.changes else "  ·  ".join(bits)))
        self.lbl_key.configure(text=", ".join(self.label_cols or self.used_key or []) or "whole rows (no unique column)")
        self._fill()

    def _fill(self):
        want = self.v_show.get()
        rows = [r for r in self.changes if want == "All changes" or r.get("Change") == want]
        if self.table:
            self.table.destroy()
        cols = []
        for r in self.changes[:1] or [{"Change": "", "What changed": ""}]:
            for k in r:
                cols.append({"key": k, "title": k, "width": 520 if k == "What changed" else (90 if k == "Change" else 200),
                             "stretch": k == "What changed"})
        self.table = W.DataTable(self.box, cols, "compare", self.app, height=14, on_select=self._show_detail)
        self.table.pack(fill="both", expand=True)
        for i, r in enumerate(rows):
            self.table.upsert(str(i), r, ("over",) if r.get("Change") == "Removed" else ())
        self.table.autosize(cap=700)
        self._shown = rows

    def _show_detail(self, rows):
        if not rows:
            return
        r = rows[0]
        who = ", ".join(str(v) for k, v in r.items() if k not in ("Change", "What changed") and v)
        what = (r.get("What changed") or "").replace("; ", "\n")
        self.detail.configure(text=f"{r.get('Change')}: {who}\n{what}", text_color=T.TEXT)

    def _export_menu(self):
        if not self.changes:
            W.message(self, "Nothing to export", "There are no changes between the two runs.")
            return
        m = tk.Menu(self, tearoff=False, font=T.FONT_LABEL)
        for f in ("xlsx", "csv"):
            m.add_command(label=EX.FORMATS[f][0], command=lambda f=f: self._export(f))
        b = self.export_btn
        try:
            m.tk_popup(b.winfo_rootx(), b.winfo_rooty() + b.winfo_height())
        finally:
            m.grab_release()

    def _export(self, fmt):
        from tkinter import filedialog
        rows = self._shown
        p, l = self.prev["when"], self.latest["when"]
        name = f"{self.title_text} changes {p:%Y-%m-%d %H%M} to {l:%Y-%m-%d %H%M}"
        name = "".join(ch for ch in name if ch.isalnum() or ch in " ._-()").strip()
        ext = EX.FORMATS[fmt][1]
        last_dir = self.app.cfg.get("export_dir") or os.path.expanduser("~/Documents")
        path = filedialog.asksaveasfilename(parent=self, defaultextension=ext, initialfile=name + ext,
                                            initialdir=last_dir if os.path.isdir(last_dir) else None,
                                            filetypes=[(EX.FORMATS[fmt][0], "*" + ext), ("All files", "*.*")])
        if not path:
            return
        cols = list(rows[0].keys()) if rows else ["Change", "What changed"]
        data = [dict(r) for r in rows]
        if fmt == "csv":
            cols = cols + ["Previous run", "Latest run"]
            for d in data:
                d["Previous run"], d["Latest run"] = f"{p:%Y-%m-%d %H:%M}", f"{l:%Y-%m-%d %H:%M}"
        prof = self.app.profile or {}
        s = self.summary
        sub = [f"Previous run: {_when(p)}   Latest run: {_when(l)}",
               f"{s['added']} added, {s['removed']} removed, {s['changed']} changed"
               + ("" if self.v_show.get() == "All changes" else f" (exported: {self.v_show.get()} only)"),
               f"Tenant: {prof.get('tenant_name') or prof.get('name') or ''}".rstrip(": ")]
        try:
            EX.export(path, fmt, f"What changed: {self.title_text}", cols, data, sub)
        except PermissionError:
            W.message(self, "Couldn't export", f"{os.path.basename(path)} is open in another program. Close it and try again.", "error")
            return
        except Exception as e:
            W.message(self, "Couldn't export", str(e), "error")
            return
        self.app.cfg["export_dir"] = os.path.dirname(path)
        self.app.save_config_soon()
        self.app.engine.log("ok", "Workbench", f"Exported {len(rows)} change(s) to {path}")
        if W.confirm(self, "Exported", f"Saved {len(rows)} change(s) to:\n{path}", "Open it"):
            try:
                if sys.platform == "win32":
                    os.startfile(path)
            except Exception:
                pass
