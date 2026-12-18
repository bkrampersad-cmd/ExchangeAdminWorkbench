"""Console: full command log plus a prompt for your own commands."""

import os
import re
import subprocess
import sys
import tkinter as tk
from datetime import datetime
from tkinter import filedialog

import customtkinter as ctk

from core.paths import logs_dir

from .. import theme as T
from .. import widgets as W
from .base import Page


SESSIONS = {"Exchange": "exo", "Purview": "ipps", "Entra ID": "graph", "SharePoint": "spo"}


def export_script(history, full):
    """Text of a .ps1 with every command run this session (passwords never included)."""
    out = ["# Exchange Admin Workbench \u2013 commands run this session",
           f"# Exported {datetime.now():%Y-%m-%d %H:%M}. " + ("Full scripts as they ran." if full else "Commands as shown in the console."),
           "# Review before running anything again. Each block notes the session it ran in:",
           "#   Exchange   -> Connect-ExchangeOnline        Purview    -> Connect-IPPSSession -EnableSearchOnlySession",
           "#   Entra      -> Connect-MgGraph               SharePoint -> Connect-SPOService (Windows PowerShell 5.1)",
           "# Commands that set a password are listed without the script.", ""]
    for h in history:
        status = {True: "OK", False: "FAILED", None: ""}[h.get("ok")]
        out.append(f"# --- {h['time']}  [{h['session']}]  {status}")
        if full and h.get("script"):
            body = "\n".join(l for l in h["script"].splitlines() if not l.startswith("# tool:"))
        elif full:
            body = "# (script hidden: it contained a password)\n# " + h["display"]
        else:
            body = h["display"]
        body = re.sub(r"ConvertTo-SecureString\s+'[^']*'", "ConvertTo-SecureString '<saved password removed>'", body)
        out.append(body.rstrip())
        out.append("")
    return "\n".join(out)


def _run_custom(ctx, which, script):
    s = ctx.session(SESSIONS.get(which, "exo"))
    if not s.connected:
        ctx.log(f"Note: the {which} session isn't signed in; only local PowerShell commands will work.", "warn")
    # Through ctx.run so known errors get the same tips and fixes as the app's own commands.
    return ctx.run(s, (script, script), timeout=3600)


class ConsolePage(Page):
    def build(self):
        self.history = []
        self.hpos = 0
        top = ctk.CTkFrame(self, fg_color="transparent")
        top.pack(fill="x", padx=18, pady=(14, 6))
        W.title(top, "Console", "Every command the Workbench runs, with its result. You can also run your own commands in the "
                "signed-in Exchange Online, Purview, Entra ID or SharePoint session; variables you set stay for the rest of the "
                "session. Export session commands saves everything that ran as a PowerShell script.").pack(
            anchor="w", fill="x")
        bar = ctk.CTkFrame(self, fg_color="transparent")
        bar.pack(fill="x", padx=18, pady=4)
        self.v_full = tk.BooleanVar(value=self.app.cfg.get("show_full_scripts", False))
        ctk.CTkCheckBox(bar, text="Show full scripts (not just the main cmdlets)", variable=self.v_full,
                        command=self._full, font=T.FONT_LABEL).pack(side="left")
        W.button(bar, "Restart sessions", self._restart, kind="secondary", width=130, height=28).pack(side="right")
        W.button(bar, "Open log folder", self._open_logs, kind="secondary", width=120, height=28).pack(side="right", padx=6)
        W.button(bar, "Save log…", self._save, kind="secondary", width=80, height=28).pack(side="right")
        W.button(bar, "Export session commands…", self._export, width=190, height=28).pack(side="right", padx=6)
        W.button(bar, "Clear", self.app.clear_console, kind="secondary", width=70, height=28).pack(side="right", padx=6)
        self.view = W.ConsoleView(self, border_width=1, border_color=T.BORDER)
        self.view.pack(fill="both", expand=True, padx=18, pady=4)
        for rec in self.app.log_history:
            self.view.append(rec)
        self.app.log_views.append(self.view)

        inp = W.panel(self)
        inp.pack(fill="x", padx=18, pady=(4, 12))
        self.v_sess = tk.StringVar(value="Exchange")
        ctk.CTkSegmentedButton(inp, values=list(SESSIONS), variable=self.v_sess).pack(side="left", padx=(10, 6), pady=10)
        ctk.CTkLabel(inp, text="PS>", font=T.FONT_MONO, text_color=T.ACCENT).pack(side="left")
        self.v_cmd = tk.StringVar()
        self.entry = W.Entry(inp, textvariable=self.v_cmd, font=T.FONT_MONO,
                                  placeholder_text="Get-Mailbox user@company.com | fl RecoverableItemsQuota")
        self.entry.pack(side="left", fill="x", expand=True, padx=6, pady=10)
        self.entry.bind("<Return>", lambda e: self.run())
        self.entry.bind("<Up>", lambda e: self._hist(-1))
        self.entry.bind("<Down>", lambda e: self._hist(1))
        W.button(inp, "Run", self.run, width=70).pack(side="right", padx=10)

    def on_theme(self):
        self.view.recolor()

    def on_show(self):
        self.after(100, self.entry.focus_set)

    def run(self):
        cmd = self.v_cmd.get().strip()
        if not cmd:
            return
        self.history.append(cmd)
        self.hpos = len(self.history)
        self.v_cmd.set("")
        self.app.run_job("Console command", _run_custom, self.v_sess.get(), cmd, need=None)

    def _hist(self, d):
        if not self.history:
            return
        self.hpos = max(0, min(len(self.history), self.hpos + d))
        self.v_cmd.set(self.history[self.hpos] if self.hpos < len(self.history) else "")
        self.entry.icursor("end")

    def _full(self):
        self.app.cfg["show_full_scripts"] = bool(self.v_full.get())
        self.app.save_config_soon()

    def _save(self):
        p = filedialog.asksaveasfilename(parent=self, defaultextension=".txt",
                                         initialfile=f"Workbench console {datetime.now():%Y-%m-%d %H%M}.txt")
        if p:
            with open(p, "w", encoding="utf-8") as f:
                for r in self.app.log_history:
                    pre = "PS> " if r["kind"] == "cmd" else ""
                    f.write(f"{r['ts']} [{r['session']}] {pre}{r['text']}\n")

    def _export(self):
        hist = self.app.engine.history
        if not hist:
            W.message(self, "Nothing to export", "No commands have run in this session yet.")
            return
        c = W.choose(self, "Export session commands",
                     f"{len(hist)} command(s) ran since the Workbench started. Save them as a PowerShell script (.ps1):",
                     ["Commands as shown in the console (short, easy to read)",
                      "Full scripts exactly as they ran (to rerun or audit)"], "Save\u2026")
        if not c:
            return
        p = filedialog.asksaveasfilename(parent=self, defaultextension=".ps1", filetypes=[("PowerShell script", "*.ps1"), ("Text", "*.txt")],
                                         initialfile=f"Workbench session {datetime.now():%Y-%m-%d %H%M}.ps1")
        if not p:
            return
        with open(p, "w", encoding="utf-8-sig") as f:
            f.write(export_script(hist, c.startswith("Full")))
        self.app.engine.log("ok", "Workbench", f"Exported {len(hist)} command(s) to {p}.")

    def _open_logs(self):
        d = logs_dir()
        if sys.platform == "win32":
            os.startfile(d)
        else:
            subprocess.Popen(["xdg-open", d])

    def _restart(self):
        if W.confirm(self, "Restart sessions", "Stop all PowerShell sessions? You'll need to sign in again. "
                     "Use this if a command is stuck.", "Restart"):
            self.app.engine.cancel()
            self.app.engine.reset_sessions()
            self.app.refresh_connection()
