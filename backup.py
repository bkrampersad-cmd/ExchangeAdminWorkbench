"""Settings › Back up and restore: the Export settings and Import settings dialogs (core/settings_io.py does the work)."""
import os
import tkinter as tk
from tkinter import filedialog

import customtkinter as ctk

from core import settings_io as S
from core import storage
from . import theme as T
from . import widgets as W

MIN_PASSWORD = 8


def _mb(n):
    return f"{n / 1048576:.1f} MB" if n >= 1048576 else f"{max(1, n // 1024)} KB"


def _password_block(parent, title):
    """Password + confirm fields. Returns (frame, pw var, confirm var)."""
    box = ctk.CTkFrame(parent, fg_color="transparent")
    ctk.CTkLabel(box, text=title, font=T.FONT_LABEL, text_color=T.TEXT).grid(row=0, column=0, columnspan=2, sticky="w")
    pw, pw2 = tk.StringVar(), tk.StringVar()
    ctk.CTkLabel(box, text="Password", font=T.FONT_SMALL, text_color=T.MUTED).grid(row=1, column=0, sticky="w", pady=(4, 0))
    ctk.CTkEntry(box, textvariable=pw, show="\u2022", width=240).grid(row=2, column=0, sticky="w", padx=(0, 10))
    ctk.CTkLabel(box, text="Type it again", font=T.FONT_SMALL, text_color=T.MUTED).grid(row=1, column=1, sticky="w", pady=(4, 0))
    ctk.CTkEntry(box, textvariable=pw2, show="\u2022", width=240).grid(row=2, column=1, sticky="w")
    return box, pw, pw2


class ExportDialog(W._Dialog):
    def __init__(self, app, parent):
        super().__init__(parent, "Export settings", 640, 640)
        self.app = app
        cfg = app.cfg
        info = S.summary(cfg)
        bar = ctk.CTkFrame(self, fg_color="transparent")
        bar.pack(side="bottom", fill="x", padx=22, pady=16)
        body = ctk.CTkScrollableFrame(self, fg_color="transparent")
        body.pack(fill="both", expand=True, padx=8, pady=(10, 0))
        ctk.CTkLabel(body, text="Export settings", font=T.FONT_H2, text_color=T.TEXT).pack(anchor="w", padx=12, pady=(6, 2))
        W.WrapLabel(body, text="Saves one file you can import on another PC, for another Windows user, or after "
                    "reinstalling. Tick what to include.", font=T.FONT_BODY, text_color=T.TEXT, inset=40).pack(
            anchor="w", fill="x", padx=12)

        self.v = {k: tk.BooleanVar(value=k in ("accounts", "favorites", "settings")) for k in S.PARTS}
        opts = ctk.CTkFrame(body, fg_color="transparent")
        opts.pack(fill="x", padx=12, pady=(10, 0))

        def row(key, text, note=None, color=None):
            cb = ctk.CTkCheckBox(opts, text=text, variable=self.v[key], command=self._update, font=T.FONT_BODY,
                                 text_color=T.TEXT)
            cb.pack(anchor="w", pady=(8, 0))
            if note:
                W.WrapLabel(opts, text=note, font=T.FONT_SMALL, text_color=color or T.MUTED, inset=80).pack(
                    anchor="w", fill="x", padx=(28, 0))
            return cb

        n = info["accounts"]
        row("accounts", f"Accounts ({n})", "Names, tenants, admin sign-in names, sign-in method and the retention "
            "policy each one manages. Microsoft sign-ins aren't saved here: you sign in once on the new PC.")
        self.cb_pw = row("passwords", f"Saved passwords ({info['passwords']} account{'s' if info['passwords'] != 1 else ''})",
                         "Only for accounts that sign in with a saved password. The file is then protected with a "
                         "password you choose below.")
        if not info["passwords"]:
            self.v["passwords"].set(False)
            self.cb_pw.configure(state="disabled")
        row("favorites", "Favorites")
        row("settings", "Settings", "Everything on this page and other preferences. Not window positions.")
        size = _mb(info["data_bytes"]) if info["data_files"] else "none saved yet"
        self.cb_data = row("data", f"Saved reports and Purge Wizard cases ({size})",
                           "Off by default: this can be very large. Every saved report keeps the full results of its last "
                           "two runs (for Compare with previous), with names, mailboxes and other details from your "
                           "tenants, and it grows with each tenant. Include it only if you want that history on the "
                           "other PC; the file is then protected with a password.", color=T.LEVEL_COLORS["warning"])
        if not info["data_files"]:
            self.cb_data.configure(state="disabled")

        self.v_protect = tk.BooleanVar(value=False)
        self.cb_protect = ctk.CTkCheckBox(body, text="Protect the file with a password", variable=self.v_protect,
                                          command=self._update, font=T.FONT_BODY, text_color=T.TEXT)
        self.cb_protect.pack(anchor="w", padx=12, pady=(16, 0))
        self.pw_box, self.pw, self.pw2 = _password_block(body, "")
        self.pw_note = W.WrapLabel(body, text=f"At least {MIN_PASSWORD} characters. You'll need it to import the file, and "
                                   "it can't be recovered if you forget it.", font=T.FONT_SMALL, text_color=T.MUTED, inset=90)
        self.err = ctk.CTkLabel(body, text="", font=T.FONT_LABEL, text_color=T.DANGER)
        self.err.pack(anchor="w", padx=12, pady=(8, 0))
        self.ok = W.button(bar, "Save file\u2026", self._save, width=140)
        self.ok.pack(side="right")
        W.button(bar, "Cancel", self.destroy, kind="secondary", width=100).pack(side="right", padx=8)
        for var in (self.pw, self.pw2):
            var.trace_add("write", lambda *_: self._update())
        self._update()

    def parts(self):
        p = {k: v.get() for k, v in self.v.items()}
        if not p["accounts"]:
            p["passwords"] = False
        return p

    def _update(self):
        p = self.parts()
        self.cb_pw.configure(state="normal" if p["accounts"] and S.summary(self.app.cfg)["passwords"] else "disabled")
        if not p["accounts"]:
            self.v["passwords"].set(False)
        need = S.needs_password(p)
        if need:
            self.v_protect.set(True)
            self.cb_protect.configure(state="disabled", text="Protect the file with a password (needed for passwords "
                                                             "and reports)")
        else:
            self.cb_protect.configure(state="normal", text="Protect the file with a password")
        if self.v_protect.get():
            if not self.pw_box.winfo_ismapped():
                self.pw_box.pack(anchor="w", padx=40, pady=(6, 0), before=self.err)
                self.pw_note.pack(anchor="w", fill="x", padx=40, pady=(4, 0), before=self.err)
        else:
            self.pw_box.pack_forget()
            self.pw_note.pack_forget()
        msg = ""
        if not any(p.values()):
            msg = "Tick at least one thing to export."
        elif self.v_protect.get():
            if len(self.pw.get()) < MIN_PASSWORD:
                msg = f"Choose a password of at least {MIN_PASSWORD} characters." if self.pw.get() else ""
            elif self.pw.get() != self.pw2.get():
                msg = "The two passwords don't match." if self.pw2.get() else ""
        ok = any(p.values()) and (not self.v_protect.get() or (len(self.pw.get()) >= MIN_PASSWORD and
                                                               self.pw.get() == self.pw2.get()))
        self.err.configure(text=msg)
        self.ok.configure(state="normal" if ok else "disabled")

    def _save(self):
        path = filedialog.asksaveasfilename(parent=self, title="Export settings", defaultextension=S.EXT,
                                            initialfile=S.default_name(),
                                            filetypes=[("Workbench settings", "*" + S.EXT), ("All files", "*.*")])
        if not path:
            return
        try:
            m = S.write(path, self.app.cfg, self.parts(), self.pw.get() if self.v_protect.get() else None)
        except Exception as e:
            self.err.configure(text=f"Couldn't export: {e}")
            return
        self.result = path
        self.destroy()
        what = ", ".join({"accounts": f"{len(m['accounts'])} account{'s' if len(m['accounts']) != 1 else ''}",
                          "passwords": f"{m['passwords']} saved password{'s' if m['passwords'] != 1 else ''}",
                          "favorites": "Favorites", "settings": "Settings",
                          "data": f"{m['data_files']} report and case file{'s' if m['data_files'] != 1 else ''}"}[k] for k in m["parts"])
        self.app.engine.log("ok", "Workbench", f"Exported settings to {path}: {what}.")
        W.message(self.app, "Settings exported", f"Saved to:\n{path}\n\nIncluded: {what}."
                  + ("\n\nKeep the password safe: the file can't be opened without it." if self.v_protect.get() else
                     "\n\nThe file isn't password-protected, but it holds no passwords or report data."), "info")


class ImportDialog(W._Dialog):
    def __init__(self, app, parent, doc, payload):
        super().__init__(parent, "Import settings", 640, 600)
        self.app, self.doc, self.payload = app, doc, payload
        m = doc.get("manifest") or {}
        bar = ctk.CTkFrame(self, fg_color="transparent")
        bar.pack(side="bottom", fill="x", padx=22, pady=16)
        body = ctk.CTkScrollableFrame(self, fg_color="transparent")
        body.pack(fill="both", expand=True, padx=8, pady=(10, 0))
        ctk.CTkLabel(body, text="Import settings", font=T.FONT_H2, text_color=T.TEXT).pack(anchor="w", padx=12, pady=(6, 2))
        when = (m.get("exported") or "").replace("T", " ")[:16]
        W.WrapLabel(body, text=f"Exported {when} from {m.get('computer') or 'another PC'} by Workbench "
                    f"{m.get('app_version') or '?'}. Tick what to bring in.", font=T.FONT_BODY, text_color=T.TEXT,
                    inset=40).pack(anchor="w", fill="x", padx=12)
        has = set(m.get("parts") or [])
        names = m.get("accounts") or []
        labels = {"accounts": f"Accounts ({len(names)}): " + (", ".join(names[:6]) + ("\u2026" if len(names) > 6 else "")),
                  "passwords": f"Saved passwords ({m.get('passwords', 0)})",
                  "favorites": "Favorites", "settings": "Settings",
                  "data": f"Saved reports and Purge Wizard cases ({m.get('data_files', 0)} file{'s' if m.get('data_files', 0) != 1 else ''})"}
        self.v = {}
        opts = ctk.CTkFrame(body, fg_color="transparent")
        opts.pack(fill="x", padx=12, pady=(10, 0))
        for k in S.PARTS:
            if k in has:
                self.v[k] = tk.BooleanVar(value=True)
                ctk.CTkCheckBox(opts, text=labels[k], variable=self.v[k], font=T.FONT_BODY, text_color=T.TEXT).pack(
                    anchor="w", pady=(6, 0))
        if not self.v:
            ctk.CTkLabel(opts, text="This file is empty.", font=T.FONT_BODY, text_color=T.MUTED).pack(anchor="w")
        ctk.CTkLabel(body, text="How", font=T.FONT_LABEL, text_color=T.TEXT).pack(anchor="w", padx=12, pady=(16, 2))
        self.mode = tk.StringVar(value="merge")
        ctk.CTkRadioButton(body, text="Merge with what's here (recommended)", variable=self.mode, value="merge",
                           font=T.FONT_BODY).pack(anchor="w", padx=18, pady=3)
        W.WrapLabel(body, text="Adds accounts that aren't here, and asks before replacing one that is. Your other accounts, "
                    "and reports or cases newer than the file's, stay as they are.", font=T.FONT_SMALL,
                    text_color=T.MUTED, inset=80).pack(anchor="w", fill="x", padx=(46, 12))
        ctk.CTkRadioButton(body, text="Replace what's here", variable=self.mode, value="replace",
                           font=T.FONT_BODY).pack(anchor="w", padx=18, pady=(8, 3))
        W.WrapLabel(body, text="The ticked parts replace yours: accounts not in the file are removed from this list.",
                    font=T.FONT_SMALL, text_color=T.MUTED, inset=80).pack(anchor="w", fill="x", padx=(46, 12))
        W.WrapLabel(body, text="The Workbench restarts afterward to load everything.", font=T.FONT_SMALL,
                    text_color=T.MUTED, inset=40).pack(anchor="w", fill="x", padx=12, pady=(12, 0))
        W.button(bar, "Import", self._import, width=140).pack(side="right")
        W.button(bar, "Cancel", self.destroy, kind="secondary", width=100).pack(side="right", padx=8)

    def _import(self):
        parts = {k: v.get() for k, v in self.v.items()}
        if not any(parts.values()):
            return
        replace = self.mode.get() == "replace"
        replace_existing = True
        if replace:
            if not W.confirm(self, "Replace what's here?", "The ticked parts of the file replace yours. Accounts that "
                             "aren't in the file are removed from the Workbench (nothing changes in Microsoft 365).",
                             "Replace", kind="danger"):
                return
        elif parts.get("accounts"):
            clash = S.conflicts(self.app.cfg, self.payload)
            if clash:
                pick = W.two_choice(self, "Accounts already here",
                                    "These accounts are already in the Workbench:\n\n" + "\n".join("\u2022 " + c for c in clash)
                                    + "\n\nReplace them with the imported versions, or keep yours as they are? Either way "
                                    "the other accounts in the file are added.", "Keep mine", "Replace them",
                                    kind_second="primary")
                if pick is None:
                    return
                replace_existing = pick == 2
        try:
            done = S.apply(self.app.cfg, self.payload, parts, replace=replace, replace_existing=replace_existing)
            storage.save_config(self.app.cfg)
        except Exception as e:
            W.message(self, "Import failed", f"Nothing was restarted. The error was:\n{e}", "error")
            return
        self.result = True
        self.destroy()
        self.app.engine.log("ok", "Workbench", "Imported settings: " + "; ".join(done) + ".")
        if W.confirm(self.app, "Settings imported", "\n".join("\u2022 " + d for d in done) + "\n\nRestart the Workbench now "
                     "to load them? (Until then, some pages still show the old settings.)", "Restart now"):
            self.app.restart_app()


def export_settings(app, parent):
    ExportDialog(app, parent).wait()


def import_settings(app, parent):
    path = filedialog.askopenfilename(parent=parent, title="Import settings",
                                      filetypes=[("Workbench settings", "*" + S.EXT), ("All files", "*.*")])
    if not path:
        return
    try:
        doc = S.read(path)
    except ValueError as e:
        W.message(parent, "Can't import this file", str(e), "error")
        return
    payload = None
    if doc.get("encrypted"):
        prompt = f"{os.path.basename(path)} is protected with a password. Enter it to open the file:"
        while payload is None:
            pw = ask_password(parent, "Import settings", prompt)
            if pw is None:
                return
            try:
                payload = S.open_payload(doc, pw)
            except S.WrongPassword:
                prompt = "That password doesn't open this file. Try again:"
            except Exception as e:
                W.message(parent, "Can't import this file", str(e), "error")
                return
    else:
        payload = S.open_payload(doc)
    ImportDialog(app, parent, doc, payload).wait()


def ask_password(parent, title_text, prompt):
    d = W._Dialog(parent, title_text, 480, 210)
    W.WrapLabel(d, text=prompt, font=T.FONT_BODY, text_color=T.TEXT, inset=44).pack(anchor="w", fill="x", padx=22, pady=(20, 6))
    var = tk.StringVar()
    e = ctk.CTkEntry(d, textvariable=var, show="\u2022", width=430)
    e.pack(padx=22)
    bar = ctk.CTkFrame(d, fg_color="transparent")
    bar.pack(side="bottom", fill="x", padx=22, pady=16)
    W.button(bar, "Open", lambda: (setattr(d, "result", var.get()), d.destroy()), width=100).pack(side="right")
    W.button(bar, "Cancel", d.destroy, kind="secondary", width=100).pack(side="right", padx=8)
    e.bind("<Return>", lambda ev: (setattr(d, "result", var.get()), d.destroy()))
    d.after(150, e.focus_set)
    return d.wait()
