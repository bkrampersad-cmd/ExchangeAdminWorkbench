"""Archive Fix: enable archive + auto-expanding, wait for Active, start the MFA."""

import tkinter as tk

import customtkinter as ctk

from core import exo, workflows as wf

from .. import theme as T
from .. import widgets as W
from .base import Page

STEP_COLS = [
    {"key": "user", "title": "User", "width": 260},
    {"key": "archive", "title": "1. Archive", "width": 200},
    {"key": "wait", "title": "2. Wait for Active", "width": 220},
    {"key": "mfa", "title": "3. Managed Folder Assistant", "width": 240, "stretch": True},
]


class ArchivePage(Page):
    def build(self):
        top = ctk.CTkFrame(self, fg_color="transparent")
        top.pack(fill="x", padx=18, pady=(14, 6))
        self.fav_star = W.FavStar(top, self.app, "archive")
        self.fav_star.pack(side="right", anchor="n", padx=(12, 0))
        W.title(top, "Archive Fix", "Turns on the archive and auto-expanding archive, waits until the archive is Active, "
                "then starts the Managed Folder Assistant. The Default MRM Policy's “Recoverable Items 14 days move "
                "to archive” tag then moves older Recoverable Items into the archive over the next days. Items held "
                "in DiscoveryHolds move slowly; for those, use the Purge Wizard.").pack(side="left", anchor="w", fill="x", expand=True)

        p = W.panel(self)
        p.pack(fill="x", padx=18, pady=6)
        # Options column is packed first so it always gets its full width.
        opts = ctk.CTkFrame(p, fg_color="transparent")
        opts.pack(side="right", padx=14, pady=10, anchor="n")
        left = ctk.CTkFrame(p, fg_color="transparent")
        left.pack(side="left", fill="both", expand=True, padx=(14, 6), pady=10)
        ctk.CTkLabel(left, text="Users (one per line):", font=T.FONT_LABEL, text_color=T.TEXT).pack(anchor="w")
        self.txt = ctk.CTkTextbox(left, height=90, font=T.FONT_MONO)
        self.txt.pack(fill="x", pady=(2, 0))
        self.v_enable = tk.BooleanVar(value=True)
        self.v_wait = tk.BooleanVar(value=True)
        self.v_mfa = tk.BooleanVar(value=True)
        ctk.CTkCheckBox(opts, text="Enable archive + auto-expanding", variable=self.v_enable, font=T.FONT_LABEL).pack(anchor="w", pady=2)
        ctk.CTkCheckBox(opts, text="Wait until the archive is Active", variable=self.v_wait, font=T.FONT_LABEL).pack(anchor="w", pady=2)
        ctk.CTkCheckBox(opts, text="Start Managed Folder Assistant", variable=self.v_mfa, font=T.FONT_LABEL).pack(anchor="w", pady=2)
        W.button(opts, "Run Archive Fix", self.run).pack(fill="x", pady=(8, 0))

        # What's next (shown after a run)
        self.next_card = ctk.CTkFrame(self, fg_color=T.PANEL, corner_radius=12, border_width=2, border_color=T.ACCENT)
        nt = ctk.CTkFrame(self.next_card, fg_color="transparent")
        nt.pack(fill="x", padx=16, pady=(10, 0))
        ctk.CTkLabel(nt, text="WHAT'S NEXT", font=T.FONT_SMALL, text_color=T.ACCENT).pack(side="left")
        W.button(nt, "Open Purge Wizard", self._to_purge, kind="secondary", width=150, height=30).pack(side="right")
        W.button(nt, "Track in Cases", lambda: self.app.show("cases"), width=140, height=30).pack(side="right", padx=8)
        W.WrapLabel(self.next_card, text="The archive move runs in the background over the next few days. Check progress in "
                    "Cases (refresh once a day). If DiscoveryHolds is most of the space, the archive won't free it while the "
                    "retention policy holds it; use the Purge Wizard for those users.",
                    font=T.FONT_LABEL, text_color=T.TEXT).pack(anchor="w", fill="x", padx=16, pady=(4, 12))
        self._last_users = []

        self.table = W.DataTable(self, STEP_COLS, "archive", self.app, height=6)
        self.table.pack(fill="both", expand=True, padx=18, pady=6)

        note = W.panel(self)
        note.pack(fill="x", padx=18, pady=(0, 12))
        ctk.CTkLabel(note, text="Good to know", font=T.FONT_H3, text_color=T.TEXT).pack(anchor="w", padx=14, pady=(10, 2))
        for t in ("Auto-expanding archiving can't be turned off once it's on. Leave the archive on afterward.",
                  "Archiving regular mail doesn't shrink Recoverable Items; they're separate quotas.",
                  "Tell users not to delete mail to free space: under a hold it goes straight into Recoverable Items.",
                  "If Start-ManagedFolderAssistant fails with 0x80040200, the Workbench retries with the ExchangeGuid and waits between tries. "
                  "The assistant also runs on its own about every 7 days."):
            W.WrapLabel(note, text="\u2022 " + t, font=T.FONT_SMALL, text_color=T.MUTED).pack(anchor="w", fill="x", padx=14)
        ctk.CTkLabel(note, text="", height=6).pack()

    def receive_users(self, users):
        self.txt.delete("1.0", "end")
        self.txt.insert("1.0", "\n".join(users))

    def _status(self, user, step, text, kind):
        key = user.lower()
        row = dict(self.table.rows.get(key) or {"user": user, "archive": "", "wait": "", "mfa": ""})
        icon = {"ok": "✔ ", "err": "✖ ", "warn": "⚠ "}.get(kind, "… ")
        row[step] = icon + text
        tag = {"err": "over", "warn": "warning"}.get(kind)
        self.table.upsert(key, row, (tag,) if tag else ())

    def run(self):
        users = exo.parse_user_list(self.txt.get("1.0", "end"))
        if not users:
            W.message(self, "No users", "Enter at least one user.")
            return
        steps = []
        if self.v_enable.get():
            steps.append("enable the archive and auto-expanding archive")
        if self.v_wait.get():
            steps.append(f"wait up to {self.app.cfg.get('archive_wait_minutes', 30)} minutes for Active")
        if self.v_mfa.get():
            steps.append("start the Managed Folder Assistant")
        text = f"For {len(users)} user(s), the Workbench will " + ", then ".join(steps) + "."
        if self.v_enable.get():
            if not W.confirm(self, "Run Archive Fix", text, "Proceed", kind="danger",
                             undo_text="Can't be undone: Microsoft doesn't allow turning auto-expanding archiving off, and "
                                       "disabling an archive deletes its contents after 30 days. Leave the archive on.",
                             aware_text="I am aware auto-expanding archiving can't be turned off"):
                return
        elif not W.confirm(self, "Run Archive Fix", text, "Proceed",
                           undo_text="Starting the assistant applies retention now; it doesn't change any settings."):
            return
        self.table.clear()
        self.next_card.pack_forget()
        self._last_users = users
        for u in users:
            self.table.upsert(u.lower(), {"user": u, "archive": "Queued", "wait": "", "mfa": ""})
        self.app.run_job(f"Archive Fix ({len(users)})", wf.archive_fix, users, enable=self.v_enable.get(),
                         wait=self.v_wait.get(), mfa=self.v_mfa.get(), on_status=self._status,
                         on_done=lambda r: self._finished())

    def _finished(self):
        self.app._notify_pages("on_cases_changed")
        self.next_card.pack(fill="x", padx=18, pady=(0, 6), before=self.table)

    def _to_purge(self):
        self.app.send_users("purge", self._last_users) if self._last_users else self.app.show("purge")

    def on_favorites(self):
        if hasattr(self, "fav_star"):
            self.fav_star.paint()
