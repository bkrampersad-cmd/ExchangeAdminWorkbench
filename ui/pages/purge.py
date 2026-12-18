"""Purge Wizard: exclude -> wait for Success -> purge -> monitor -> re-add."""

import tkinter as tk

import customtkinter as ctk

from core import exo, workflows as wf
from core.exo import fmt_gb
from core.storage import STAGE_LABELS

from .. import theme as T
from .. import widgets as W
from .base import Page

DASH = "\u2013"

STEPS = [
    ("open", "1  Add"),
    ("exclude", "2  Exclude"),
    ("excluded", "3  Policy"),
    ("purge", "4  Purge"),
    ("purging", "5  Monitor"),
    ("ready", "6  Re-add"),
]

NEXT_STEP = {
    "open": "Exclude from policy",
    "archive": "Exclude from policy",
    "excluded": "Check policy status",
    "purging": "Refresh daily until DiscoveryHolds is near 0",
    "ready": "Re-add to policy",
    "done": "Done",
}


def row_text(stage, pol, ipps):
    """(stage label, next step) for a row, taking the policy's deployment status into account."""
    label = STAGE_LABELS.get(stage, stage)
    nxt = NEXT_STEP.get(stage, "")
    if stage == "excluded":
        if pol == "Success":
            label, nxt = "Excluded \u2013 policy ready", "Start purge"
        elif not ipps:
            nxt = "Connect Purview, then Check policy"
        elif pol == "Error":
            nxt = "Policy shows Error: wait the day, then Retry deployment"
        elif pol:
            nxt = f"Policy shows {pol}: click Check policy again later"
        else:
            nxt = "Click Check policy"
    return label, nxt

COLS = [
    {"key": "user", "title": "User", "width": 220},
    {"key": "display_name", "title": "Name", "width": 140},
    {"key": "stage", "title": "Stage", "width": 215, "fmt": lambda v, r: r.get("stage_label") or STAGE_LABELS.get(v, v)},
    {"key": "dh", "title": "DiscoveryHolds", "width": 110, "anchor": "e", "fmt": lambda v, r: fmt_gb(v)},
    {"key": "ri", "title": "Recoverable Items", "width": 125, "anchor": "e", "fmt": lambda v, r: fmt_gb(v)},
    {"key": "delay", "title": "Delay hold", "width": 80, "fmt": lambda v, r: "Yes" if v else ("No" if v is False else "")},
    {"key": "updated", "title": "Last update", "width": 130, "fmt": lambda v, r: (v or "").replace("T", " ")[:16]},
    {"key": "next", "title": "Next step", "width": 280, "stretch": True},
]


class PurgePage(Page):
    def build(self):
        body = W.ScrollPage(self)
        body.pack(fill="both", expand=True, padx=18, pady=10)
        hdr = ctk.CTkFrame(body, fg_color="transparent")
        hdr.pack(fill="x", pady=(4, 8))
        W.button(hdr, "\u21bb  Refresh", self.refresh_all, width=120, height=32).pack(side="right", anchor="n", padx=(12, 0))
        self.fav_star = W.FavStar(hdr, self.app, "purge")
        self.fav_star.pack(side="right", anchor="n", padx=(12, 0))
        W.title(hdr, "Purge Wizard", "Clears DiscoveryHolds when a retention policy holds it. Follow the Next step card: "
                "it always shows what to do now, with the button that does it. Refresh checks the policy status and "
                "everyone's sizes.").pack(side="left", anchor="w", fill="x", expand=True)

        # Next step card (the main thing on this page)
        self.next_card = ctk.CTkFrame(body, fg_color=T.PANEL, corner_radius=12, border_width=2, border_color=T.ACCENT)
        self.next_card.pack(fill="x", pady=(0, 10))
        top = ctk.CTkFrame(self.next_card, fg_color="transparent")
        top.pack(fill="x", padx=16, pady=(12, 0))
        ctk.CTkLabel(top, text="NEXT STEP", font=T.FONT_SMALL, text_color=T.ACCENT).pack(side="left")
        self.card_pill = W.Pill(top, "Policy: not checked", "#8C95A8")
        self.card_pill.pack(side="left", padx=10)
        self.card_checked = ctk.CTkLabel(top, text="", font=T.FONT_SMALL, text_color=T.MUTED)
        self.card_checked.pack(side="left")
        self.next_btn2 = W.button(top, "", lambda: None, kind="secondary", width=150, height=30)
        self.next_btn = W.button(top, "", lambda: None, width=220, height=34)
        self.next_btn.pack(side="right")
        self.next_title = W.WrapLabel(self.next_card, text="", font=T.FONT_H2, text_color=T.TEXT)
        self.next_title.pack(anchor="w", fill="x", padx=16, pady=(2, 0))
        self.next_text = W.WrapLabel(self.next_card, text="", font=T.FONT_LABEL, text_color=T.MUTED)
        self.next_text.pack(anchor="w", fill="x", padx=16, pady=(2, 4))
        W.WrapLabel(self.next_card, text="\u2193 The six step buttons below can be clicked too: each one runs that step for the "
                    "users at that stage (or the rows you select). The Steps row under the user box has every action, "
                    "including Nudge.", font=T.FONT_SMALL, text_color=T.ACCENT).pack(anchor="w", fill="x", padx=16, pady=(0, 12))

        # Stepper: clickable, shows done / current / upcoming
        self.stepper = ctk.CTkFrame(body, fg_color="transparent")
        self.stepper.pack(fill="x", pady=(0, 8))
        self.step_btns = []
        actions = [self._focus_add, self.exclude, self.check_policy, self.start, lambda: self.refresh_sizes(False), self.restore]
        for i, (_, text) in enumerate(STEPS):
            b = ctk.CTkButton(self.stepper, text=text, font=T.FONT_LABEL, corner_radius=14, height=30,
                              fg_color=T.PANEL_ALT, text_color=T.MUTED, hover_color=T.NAV_HOVER, command=actions[i])
            b.grid(row=0, column=i, sticky="ew", padx=3)
            self.stepper.grid_columnconfigure(i, weight=1, uniform="steps")
            self.step_btns.append(b)

        # Users + actions toolbar (above the table so it's always in view)
        bar = ctk.CTkFrame(body, fg_color="transparent")
        bar.pack(fill="x", pady=(4, 4))
        W.section(bar, "Users in the wizard").pack(side="left")
        self.v_add = tk.StringVar()
        self.add_entry = W.Entry(bar, textvariable=self.v_add, width=280, placeholder_text="Add users: a@x.com, b@x.com")
        self.add_entry.pack(side="left", padx=(14, 4))
        self.add_entry.bind("<Return>", lambda ev: self.add_users())
        W.button(bar, "Add", self.add_users, kind="secondary", width=60, height=28).pack(side="left")
        acts = ctk.CTkFrame(body, fg_color="transparent")
        acts.pack(fill="x", pady=(0, 4))
        ctk.CTkLabel(acts, text="Steps (click one):", font=T.FONT_LABEL, text_color=T.MUTED).pack(side="left", padx=(0, 6))
        for label, cmd, w in (("Exclude\u2026", self.exclude, 90), ("\u21bb Check policy", self.check_policy, 120),
                              ("Start purge\u2026", self.start, 100), ("Refresh sizes", lambda: self.refresh_sizes(False), 110),
                              ("Nudge", lambda: self.refresh_sizes(True), 70), ("Re-add\u2026", self.restore, 80)):
            W.button(acts, label, cmd, kind="secondary", width=w, height=28).pack(side="left", padx=(0, 6))
        self.table = W.DataTable(body, COLS, "purge", self.app, height=6, on_select=lambda r: self._update_next())
        self.table.pack(fill="x", pady=4)
        W.WrapLabel(body, text="Buttons act on the selected rows, or on every user at the right stage when nothing is "
                    "selected. Adding several users at once restarts the policy deployment only once.",
                    font=T.FONT_SMALL, text_color=T.MUTED).pack(anchor="w", fill="x")

        # Policy
        pol = W.panel(body)
        pol.pack(fill="x", pady=8)
        pr = ctk.CTkFrame(pol, fg_color="transparent")
        pr.pack(fill="x", padx=14, pady=(10, 2))
        W.section(pr, "Retention policy").pack(side="left")
        self.pol_pill = W.Pill(pr, "Not checked", "#8C95A8")
        self.pol_pill.pack(side="left", padx=10)
        W.button(pr, "Retry deployment", self.retry, kind="secondary", width=130, height=28).pack(side="right")
        W.button(pr, "\u21bb Check status", self.check_policy, kind="secondary", width=120, height=28).pack(side="right", padx=6)
        self.pol_lbl = W.WrapLabel(pol, text="", font=T.FONT_SMALL, text_color=T.MUTED)
        self.pol_lbl.pack(anchor="w", fill="x", padx=14, pady=(0, 10))

        warn = ctk.CTkFrame(body, fg_color=("#FFF4E5", "#3A2A12"), corner_radius=8)
        warn.pack(fill="x", pady=(4, 8))
        W.WrapLabel(warn, text="\u26a0  Purging permanently deletes the held items in DiscoveryHolds for these users. "
                    "Make sure no legal or business hold needs them. Never shorten the policy's retention period to free space: "
                    "with \u201cdelete automatically\u201d that deletes old content in every mailbox, site and OneDrive.",
                    font=T.FONT_LABEL, text_color=("#7A4B00", "#F5C97A")).pack(anchor="w", fill="x", padx=14, pady=10)

        tips = W.panel(body)
        tips.pack(fill="x", pady=(0, 10))
        W.section(tips, "How long each step takes").pack(anchor="w", padx=14, pady=(10, 2))
        for t in ("Exclusion deployment: a few hours, up to 24. Adding another user restarts it. "
                  "\u201cEnabled (Error) \u2013 We're still processing\u201d usually means wait the day, then Retry deployment.",
                  "Purge: about 1\u20132 days after Start purge. A user shows Ready when DiscoveryHolds drops to "
                  f"{self.app.cfg.get('restore_threshold_gb', 1)} GB or less.",
                  "Calendar test: once Recoverable Items is under about 90 GB, ask the user to drag a calendar appointment.",
                  "Re-add only when DiscoveryHolds is close to 0. Re-adding earlier stops the purge partway through."):
            W.WrapLabel(tips, text="\u2022 " + t, font=T.FONT_SMALL, text_color=T.MUTED).pack(anchor="w", fill="x", padx=14)
        ctk.CTkLabel(tips, text="", height=6).pack()

    # ---------------------------------------------------------------- data
    def on_show(self):
        self.refresh()
        st = getattr(self.app.engine, "policy_status", None)
        if st:
            self.on_policy_status(st)
        else:
            self._policy_text(None)
        if self.app.engine.ipps.connected and not self.app.engine.busy and self.app.profile and self.app.profile.get("policy_guid"):
            self.check_policy(quiet=True)

    on_profile = on_show

    def on_cases_changed(self):
        self.refresh()

    def refresh(self):
        sel = [r["user"] for r in self.table.selected()]
        self.table.clear()
        pol = (getattr(self.app.engine, "policy_status", None) or {}).get("status")
        ipps = self.app.engine.ipps.connected
        for c in self.cases.all():
            if c.get("stage") == "done":
                continue
            lh = c.get("last_health") or {}
            label, nxt = row_text(c.get("stage"), pol, ipps)
            row = {"user": c["user"], "display_name": c.get("display_name"), "stage": c.get("stage"),
                   "stage_label": label, "dh": lh.get("dh_bytes"), "ri": lh.get("ri_bytes"), "delay": lh.get("delay_hold"),
                   "updated": c.get("updated"), "next": nxt}
            self.table.upsert(c["user"], row, ("stage_" + c.get("stage", "open"),))
        if sel:
            self.table.select_ids([u for u in sel if u in self.table.rows])
        self._update_next()

    def receive_users(self, users):
        for u in users:
            self.cases.ensure(u)
        self.refresh()
        self.table.select_ids([u.lower() for u in users])
        self._update_next()

    def add_users(self):
        users = exo.parse_user_list(self.v_add.get())
        if users:
            self.v_add.set("")
            self.receive_users(users)

    def _focus_add(self):
        self.add_entry.focus_set()

    def _targets(self, stages):
        sel = self.table.selected()
        rows = sel if sel else self.table.visible_rows()
        return [r["user"] for r in rows if r["stage"] in stages], bool(sel)

    def _set_next(self, title, text, btn=None, cmd=None, btn2=None, cmd2=None):
        self.next_title.configure(text=title)
        self.next_text.configure(text=text)
        if btn:
            self.next_btn.configure(text=btn, command=cmd)
            self.next_btn.pack(side="right")
        else:
            self.next_btn.pack_forget()
        if btn2:
            self.next_btn2.configure(text=btn2, command=cmd2)
            self.next_btn2.pack(side="right", padx=8)
        else:
            self.next_btn2.pack_forget()

    def _update_next(self):
        """Work out the single most useful next action and show it at the top."""
        rows = self.table.selected() or self.table.visible_rows()
        by = {}
        for r in rows:
            by.setdefault(r["stage"], []).append(r["user"])
        st = getattr(self.app.engine, "policy_status", None) or {}
        pol = st.get("status")
        name = (self.app.profile or {}).get("policy_name") or "the retention policy"
        thr = self.app.cfg.get("restore_threshold_gb", 1)
        color = {"Success": T.LEVEL_COLORS["ok"], "Pending": T.LEVEL_COLORS["warning"],
                 "Error": T.LEVEL_COLORS["over"], "PolicySyncTimeout": T.LEVEL_COLORS["over"]}.get(pol, "#8C95A8")
        self.card_pill.set("Policy: " + (pol or "not checked"), color)
        ck = str(st.get("checked", "")).replace("T", " ")[11:16]
        self.card_checked.configure(text=f"checked {ck}" if ck else "")

        def who(us):
            return us[0] if len(us) == 1 else f"{len(us)} users"
        done_upto = -1
        if not rows:
            self._set_next("Add the users to clean up",
                           "Type their addresses in the box below and click Add, or select them on Recoverable Items and "
                           "click Purge Wizard \u2192.", "Go to Recoverable Items", lambda: self.app.show("health"))
        elif by.get("ready"):
            us = by["ready"]
            done_upto = 4
            self._set_next(f"Re-add {who(us)} to {name}",
                           f"DiscoveryHolds is {thr} GB or less, so the purge is done. Re-adding puts the retention policy "
                           "back on and restores any setting that changed. The archive stays on.",
                           "Re-add to policy\u2026", self.restore)
        elif by.get("excluded") and pol == "Success":
            us = by["excluded"]
            done_upto = 2
            self._set_next(f"Start the purge for {who(us)}",
                           f"{name} shows Success, so the exclusion is in place. Start purge removes the 30-day delay hold and "
                           "starts the Managed Folder Assistant. Expect 1\u20132 days.", "Start purge\u2026", self.start)
        elif by.get("open") or by.get("archive"):
            us = by.get("open", []) + by.get("archive", [])
            done_upto = 0
            self._set_next(f"Exclude {who(us)} from {name}",
                           "The Workbench records their current settings, then adds them to the policy's exclusion list in one "
                           "change. You'll type PURGE to confirm. Deployment then takes a few hours, up to 24.",
                           "Exclude from policy\u2026", self.exclude)
        elif by.get("excluded"):
            us = by["excluded"]
            done_upto = 1
            checked = str(st.get("checked", "")).replace("T", " ")[11:16]
            if not self.app.engine.ipps.connected:
                self._set_next("Connect Purview to check the deployment",
                               f"{who(us)} {'is' if len(us) == 1 else 'are'} excluded. Connect Purview so the Workbench can see "
                               "when the policy shows Success.", "Connect Purview", self.app.connect_purview)
            else:
                self._set_next(f"Waiting for {name} to show Success" + (f" (now: {pol})" if pol else ""),
                               "Deployment takes a few hours, up to 24. Click Check policy status to look now: the Policy "
                               "badge at the top of this card (and the Retention policy box below) turns green and says "
                               "Success when it's done, and this card then shows Start purge. The Workbench also checks every "
                               f"{self.app.cfg.get('poll_policy_minutes', 15)} minutes while it's open"
                               + (f" (last checked {checked})." if checked else " (not checked yet).")
                               + (" It shows Error: wait the day, then Retry deployment." if pol == "Error" else ""),
                               "\u21bb  Check policy status", self.check_policy,
                               "Retry deployment" if pol == "Error" else None, self.retry)
        elif by.get("purging"):
            us = by["purging"]
            done_upto = 3
            self._set_next(f"Purging {who(us)}: refresh once a day",
                           f"DiscoveryHolds empties over 1\u20132 days. Click Refresh sizes once a day; a user becomes Ready "
                           f"to re-add at {thr} GB or less, and this card then shows Re-add. If the size hasn't dropped in "
                           "2 days, click Nudge: it starts the Managed Folder Assistant again (the background process that "
                           "does the purging) and then refreshes. It's safe to repeat. You can close the app: the purge "
                           "continues at Microsoft.", "Refresh sizes", lambda: self.refresh_sizes(False),
                           "Nudge", lambda: self.refresh_sizes(True))
        for i, b in enumerate(self.step_btns):
            if i <= done_upto:
                b.configure(fg_color=T.LEVEL_COLORS["ok"], text_color="#FFFFFF", text="\u2714 " + STEPS[i][1][3:])
            elif i == done_upto + 1:
                b.configure(fg_color=T.ACCENT, text_color="#FFFFFF", text=STEPS[i][1])
            else:
                b.configure(fg_color=T.PANEL_ALT, text_color=T.MUTED, text=STEPS[i][1])

    # ---------------------------------------------------------------- policy
    def _policy_text(self, st):
        p = self.app.profile or {}
        if not p.get("policy_guid"):
            self.pol_pill.set("No policy selected", "#8C95A8")
            self.pol_lbl.configure(text="Pick the retention policy on Accounts & Connect (Detect policies needs Purview).")
            return
        if not st:
            self.pol_pill.set("Not checked", "#8C95A8")
            self.pol_lbl.configure(text=f"{p.get('policy_name')}  \u00b7  {p.get('policy_guid')}\n"
                                   "Connect Purview, then Check status.")
            return
        s = st.get("status") or "Unknown"
        color = {"Success": T.LEVEL_COLORS["ok"], "Pending": T.LEVEL_COLORS["warning"],
                 "Error": T.LEVEL_COLORS["over"], "PolicySyncTimeout": T.LEVEL_COLORS["over"]}.get(s, "#8C95A8")
        self.pol_pill.set(s, color)
        exc = st.get("exceptions") or []
        names = [e.split("|")[0] for e in exc]
        dur = st.get("duration")
        txt = (f"{st.get('name')}  \u00b7  {st.get('guid')}  \u00b7  Enabled: {st.get('enabled')}  \u00b7  "
               f"Locations: {', '.join(st.get('locations') or []) or DASH}"
               + (f"  \u00b7  Retention: {dur} days, then {st.get('action')}" if dur else "")
               + f"\nExcluded mailboxes ({len(names)}): {', '.join(names) or 'none'}"
               + f"\nChecked {str(st.get('checked', '')).replace('T', ' ')}")
        if s == "Error":
            txt += "\n\u201cStill processing\u201d errors usually clear on their own. Wait the day, then Retry deployment."
        self.pol_lbl.configure(text=txt)

    def on_policy_status(self, st):
        self._policy_text(st)
        self.refresh()

    def on_connection(self):
        self.refresh()   # connecting Purview changes the row hints

    def refresh_all(self):
        """Refresh button: check the policy (when Purview is connected) and everyone's sizes."""
        e = self.app.engine
        if not e.exo.connected:
            W.message(self, "Not signed in", "Sign in to Exchange Online first (Accounts & Connect).", "warn")
            return
        if e.ipps.connected and (self.app.profile or {}).get("policy_guid"):
            e.submit("Check policy deployment", wf.policy_status, on_done=self.on_policy_status)
        users = [r["user"] for r in self.table.visible_rows() if r["stage"] != "done"]
        if users:
            self.app.run_job(f"Refresh sizes ({len(users)})", wf.purge_refresh, users, nudge=False,
                             on_done=lambda r: (self.refresh(), self.app._notify_pages("on_cases_changed")))
        elif not e.ipps.connected:
            W.message(self, "Nothing to refresh", "Add users first. To check the policy, connect Purview.")

    def check_policy(self, quiet=False):
        if quiet:
            self.app.engine.submit("Check policy deployment", wf.policy_status, on_done=self.on_policy_status)
        else:
            self.app.run_job("Check policy deployment", wf.policy_status, on_done=self.on_policy_status, need="ipps")

    def retry(self):
        if W.confirm(self, "Retry deployment", "Ask Purview to retry distributing the policy? "
                     "(Set-RetentionCompliancePolicy -RetryDistribution)", "Retry"):
            self.app.run_job("Retry deployment", wf.retry_distribution, on_done=self.on_policy_status, need="ipps")

    # ---------------------------------------------------------------- steps
    def exclude(self):
        users, sel = self._targets({"open", "archive"})
        if not users:
            W.message(self, "Nobody to exclude", "Add users (or select users at the Open / Archive fix stage) first.")
            return
        p = self.app.profile or {}
        if not p.get("policy_guid"):
            W.message(self, "No policy", "Pick the retention policy on Accounts & Connect first.", "warn")
            return
        msg = (f"Exclude {len(users)} user(s) from \u201c{p.get('policy_name')}\u201d:\n  " + "\n  ".join(users[:8])
               + ("\n  \u2026" if len(users) > 8 else "")
               + "\n\nthe Workbench first records each user's original settings. Once the exclusion deploys and you start the purge, "
                 "the items held in DiscoveryHolds for these users are permanently deleted.")
        if not W.confirm(self, "Exclude from retention policy", msg, "Proceed", kind="danger", typed_word="PURGE",
                         undo_text="The exclusion itself can be undone (Re-add to policy), but once the purge runs the "
                                   "deleted items can't be recovered.",
                         aware_text="I am aware the purged items can't be recovered"):
            return
        self.app.run_job(f"Exclude from policy ({len(users)})", wf.purge_exclude, users, need="both",
                         on_done=lambda st: (self.on_policy_status(st), self.refresh()))

    def start(self):
        users, sel = self._targets({"excluded"})
        if not users:
            W.message(self, "Nobody ready", "Start purge is for users at the \u201cExcluded \u2013 waiting for policy\u201d stage.")
            return
        st = getattr(self.app.engine, "policy_status", None) or {}
        extra = "" if st.get("status") == "Success" else (
            f"\n\nThe last policy check shows \u201c{st.get('status') or 'not checked'}\u201d. The Workbench checks again "
            "and stops if it isn't Success.")
        if not W.confirm(self, "Start purge", f"Remove the delay hold and start the Managed Folder Assistant for "
                         f"{len(users)} user(s)? Held items in DiscoveryHolds will be permanently deleted over the next 1\u20132 days."
                         + extra, "Proceed", kind="danger",
                         undo_text="Can't be undone: purged items are permanently deleted.",
                         aware_text="I am aware this permanently deletes the held items"):
            return
        self.app.run_job(f"Start purge ({len(users)})", wf.purge_start, users, need="exo",
                         on_done=lambda r: (self.refresh(), self.app._notify_pages("on_cases_changed")))

    def refresh_sizes(self, nudge=False):
        users, sel = self._targets({"open", "archive", "excluded", "purging", "ready"})
        if not users:
            return
        self.app.run_job(("Nudge + refresh" if nudge else "Refresh sizes") + f" ({len(users)})", wf.purge_refresh, users,
                         nudge=nudge, on_done=lambda r: (self.refresh(), self.app._notify_pages("on_cases_changed")))

    def restore(self):
        users, sel = self._targets({"ready", "purging"})
        if not users:
            W.message(self, "Nobody ready", "Users show \u201cReady to re-add\u201d once DiscoveryHolds is close to zero.")
            return
        early = [u for u in users if (self.cases.get(u) or {}).get("stage") != "ready"]
        if early:
            if not W.confirm(self, "Re-add early?", f"{len(early)} user(s) aren't marked Ready yet:\n  " + "\n  ".join(early[:6])
                             + "\n\nRe-adding now stops their purge partway through.", "Proceed", kind="danger",
                             typed_word="EARLY", undo_text="Hard to undo: you'd have to exclude them again and wait for "
                             "another deployment.", aware_text="I understand the purge stops partway"):
                return
        elif not W.confirm(self, "Re-add to policy", f"Remove {len(users)} user(s) from the exclusion list so the retention "
                           "policy applies again? Any changed settings go back to their recorded originals. "
                           "The archive stays on.", "Proceed",
                           undo_text="Can be undone: exclude them again from the Purge Wizard."):
            return
        self.app.run_job(f"Re-add to policy ({len(users)})", wf.purge_restore, users, need="both",
                         on_done=lambda st: (self.on_policy_status(st), self.refresh(),
                                             self.app._notify_pages("on_cases_changed")))

    def on_favorites(self):
        if hasattr(self, "fav_star"):
            self.fav_star.paint()
