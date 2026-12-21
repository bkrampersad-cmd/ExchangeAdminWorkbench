"""Accounts & Connect: saved tenant profiles, sign-in, module, retention policy."""

import subprocess
import tkinter as tk

import customtkinter as ctk

from core import secure, storage, workflows as wf

from .. import theme as T
from .. import widgets as W
from .base import Page

AUTH_LABELS = {
    "interactive": "Interactive (MFA)",
    "certificate": "Certificate (app-only)",
    "password": "Saved password",
}
AUTH_KEYS = {v: k for k, v in AUTH_LABELS.items()}

AUTH_HELP = {
    "interactive": "Recommended. The Workbench saves the admin account. When you sign in, Microsoft's sign-in window "
                   "opens for the password and MFA approval. Works with every tenant.",
    "certificate": "Fully automatic, no prompts. Needs an app registration in Entra ID with the Exchange.ManageAsApp "
                   "permission, an Exchange admin role, and its certificate installed in your Windows certificate store. "
                   "For Entra ID and SharePoint the same app also needs Microsoft Graph and SharePoint application permissions.",
    "password": "Only for admin accounts that don't use MFA (Microsoft blocks saved passwords for MFA accounts). "
                "The password is encrypted with Windows DPAPI and only works for your Windows user on this PC.",
}


class ProfileDialog(W._Dialog):
    def __init__(self, parent, profile=None, first_run=False):
        super().__init__(parent, "Add account" if not profile else "Edit account", 600, 640)
        self.profile = dict(profile) if profile else storage.new_profile()
        p = self.profile
        # Buttons are packed at the bottom first, so they stay visible however small the dialog gets.
        bar = ctk.CTkFrame(self, fg_color="transparent")
        bar.pack(side="bottom", fill="x", padx=22, pady=14)
        W.button(bar, "Save account", self._save, width=130).pack(side="right")
        W.button(bar, "Cancel", self.destroy, kind="secondary", width=100).pack(side="right", padx=8)
        self.err = ctk.CTkLabel(self, text="", font=T.FONT_LABEL, text_color=T.DANGER)
        self.err.pack(side="bottom", anchor="w", padx=22)
        body = ctk.CTkScrollableFrame(self, fg_color="transparent")
        body.pack(fill="both", expand=True, padx=12, pady=(10, 0))
        if first_run:
            ctk.CTkLabel(body, text="Welcome! Add your Exchange Online admin account.", font=T.FONT_H2,
                         text_color=T.TEXT).pack(anchor="w", padx=10, pady=(4, 2))
            ctk.CTkLabel(body, text="You can add more companies later. Each one keeps its own sign-in, settings and cases.",
                         font=T.FONT_LABEL, text_color=T.MUTED, wraplength=520, justify="left").pack(anchor="w", padx=10, pady=(0, 8))

        def field(label, var, show=None, hint=None):
            f = ctk.CTkFrame(body, fg_color="transparent")
            ctk.CTkLabel(f, text=label, font=T.FONT_LABEL, text_color=T.TEXT).pack(anchor="w")
            e = W.Entry(f, textvariable=var, width=520, show=show)
            e.pack(anchor="w", pady=(2, 0))
            if hint:
                ctk.CTkLabel(f, text=hint, font=T.FONT_SMALL, text_color=T.MUTED, wraplength=520,
                             justify="left").pack(anchor="w")
            return f

        self.v_name = tk.StringVar(value=p.get("name", ""))
        self.v_upn = tk.StringVar(value=p.get("admin_upn", ""))
        self.v_app = tk.StringVar(value=p.get("app_id", ""))
        self.v_thumb = tk.StringVar(value=p.get("cert_thumbprint", ""))
        self.v_org = tk.StringVar(value=p.get("organization", ""))
        self.v_pw = tk.StringVar()
        self.v_spo = tk.StringVar(value=p.get("spo_admin_url", ""))
        self.v_signin = tk.StringVar(value="Browser (recommended)" if p.get("sign_in", "browser") == "browser"
                                     else "Windows account picker (WAM)")

        field("Company name", self.v_name, hint="Shown in the account menu. Leave blank to use the tenant's name after sign-in.").pack(
            anchor="w", padx=10, pady=6)
        ctk.CTkLabel(body, text="Sign-in type", font=T.FONT_LABEL, text_color=T.TEXT).pack(anchor="w", padx=10, pady=(6, 2))
        self.seg = ctk.CTkSegmentedButton(body, values=list(AUTH_LABELS.values()), command=lambda v: self._mode(),
                                          font=T.FONT_LABEL)
        self.seg.set(AUTH_LABELS.get(p.get("auth", "interactive")))
        self.seg.pack(anchor="w", padx=10)
        self.help = ctk.CTkLabel(body, text="", font=T.FONT_SMALL, text_color=T.MUTED, wraplength=520, justify="left")
        self.help.pack(anchor="w", padx=10, pady=(4, 6))

        self.f_upn = field("Admin account", self.v_upn, hint="For example admin@contoso.com. The tenant is found from this sign-in.")
        self.f_signin = ctk.CTkFrame(body, fg_color="transparent")
        ctk.CTkLabel(self.f_signin, text="Sign-in window", font=T.FONT_LABEL, text_color=T.TEXT).pack(anchor="w")
        ctk.CTkOptionMenu(self.f_signin, variable=self.v_signin, width=300,
                          values=["Browser (recommended)", "Windows account picker (WAM)"]).pack(anchor="w", pady=2)
        ctk.CTkLabel(self.f_signin, text="Browser sign-in works reliably from the Workbench's background session. "
                     "Use WAM if your organization requires it.", font=T.FONT_SMALL, text_color=T.MUTED,
                     wraplength=520, justify="left").pack(anchor="w")
        self.f_app = field("Application (client) ID", self.v_app)
        self.f_thumb = field("Certificate thumbprint", self.v_thumb, hint="From the certificate in Cert:\\CurrentUser\\My.")
        self.f_org = field("Organization", self.v_org, hint="The tenant's .onmicrosoft.com domain, e.g. contoso.onmicrosoft.com.")
        pw_hint = "Leave blank to keep the saved password." if p.get("password_blob") else None
        self.f_pw = field("Password", self.v_pw, show="•", hint=pw_hint)
        self.f_spo = field("SharePoint admin URL (optional)", self.v_spo,
                           hint="Like https://contoso-admin.sharepoint.com. Leave blank: the Workbench works it out the "
                                "first time you connect SharePoint.")

        self._mode()

    def _mode(self):
        auth = AUTH_KEYS[self.seg.get()]
        self.help.configure(text=AUTH_HELP[auth])
        for f in (self.f_upn, self.f_signin, self.f_app, self.f_thumb, self.f_org, self.f_pw, self.f_spo):
            f.pack_forget()
        show = {"interactive": [self.f_upn, self.f_signin],
                "certificate": [self.f_app, self.f_thumb, self.f_org, self.f_upn],
                "password": [self.f_upn, self.f_pw]}[auth]
        for f in show + [self.f_spo]:
            f.pack(anchor="w", padx=10, pady=6)

    def _save(self):
        p = self.profile
        auth = AUTH_KEYS[self.seg.get()]
        upn = self.v_upn.get().strip()
        if auth in ("interactive", "password") and "@" not in upn:
            self.err.configure(text="Enter the admin account as an email-style sign-in name.")
            return
        if auth == "certificate" and not (self.v_app.get().strip() and self.v_thumb.get().strip() and self.v_org.get().strip()):
            self.err.configure(text="Certificate sign-in needs the app ID, thumbprint and organization.")
            return
        if auth == "password":
            pw = self.v_pw.get()
            if pw:
                try:
                    p["password_blob"] = secure.protect(pw)
                except Exception as e:
                    self.err.configure(text=f"Couldn't encrypt the password: {e}")
                    return
            elif not p.get("password_blob"):
                self.err.configure(text="Enter the password.")
                return
        else:
            p["password_blob"] = ""
        p.update(name=self.v_name.get().strip(), admin_upn=upn, auth=auth,
                 sign_in="browser" if self.v_signin.get().startswith("Browser") else "wam",
                 app_id=self.v_app.get().strip(), cert_thumbprint=self.v_thumb.get().strip().replace(" ", ""),
                 organization=self.v_org.get().strip(), spo_admin_url=self.v_spo.get().strip().rstrip("/"))
        if not p["name"] and upn:
            p["name"] = upn.split("@")[-1]
        self.result = p
        self.destroy()


class ConnectPage(Page):
    def build(self):
        body = W.ScrollPage(self)
        body.pack(fill="both", expand=True, padx=18, pady=12)
        W.title(body, "Accounts & Connect",
                "Save an account for each company you manage. Signing in links the Workbench to that account's tenant "
                "automatically, and each account keeps its own retention policy and cases.").pack(anchor="w", fill="x", pady=(4, 12))
        cols = ctk.CTkFrame(body, fg_color="transparent")
        cols.pack(fill="both", expand=True)
        cols.grid_columnconfigure(0, weight=3)
        cols.grid_columnconfigure(1, weight=2)

        # Accounts
        left = W.panel(cols)
        left.grid(row=0, column=0, rowspan=3, sticky="nsew", padx=(0, 10))
        top = ctk.CTkFrame(left, fg_color="transparent")
        top.pack(fill="x", padx=16, pady=(12, 6))
        W.section(top, "Accounts").pack(side="left")
        W.button(top, "+ Add account", self.add_profile, width=120, height=28).pack(side="right")
        self.list = ctk.CTkFrame(left, fg_color="transparent")
        self.list.pack(fill="both", expand=True, padx=12, pady=(0, 12))

        # Connection
        right = W.panel(cols)
        right.grid(row=0, column=1, sticky="nsew")
        W.section(right, "Connection").pack(anchor="w", padx=16, pady=(12, 4))
        self.lbl_acct = W.WrapLabel(right, text="", font=T.FONT_BODY, text_color=T.TEXT)
        self.lbl_acct.pack(anchor="w", fill="x", padx=16)
        rows = ctk.CTkFrame(right, fg_color="transparent")
        rows.pack(fill="x", padx=16, pady=8)
        self.dot1 = W.Dot(rows, 12)
        self.dot1.grid(row=0, column=0, padx=(0, 8), pady=4)
        self.st1 = ctk.CTkLabel(rows, text="", font=T.FONT_LABEL, text_color=T.TEXT, anchor="w")
        self.st1.grid(row=0, column=1, sticky="w")
        self.dot2 = W.Dot(rows, 12)
        self.dot2.grid(row=1, column=0, padx=(0, 8), pady=4)
        self.st2 = ctk.CTkLabel(rows, text="", font=T.FONT_LABEL, text_color=T.TEXT, anchor="w")
        self.st2.grid(row=1, column=1, sticky="w")
        self.dot3 = W.Dot(rows, 12)
        self.dot3.grid(row=2, column=0, padx=(0, 8), pady=4)
        self.st3 = ctk.CTkLabel(rows, text="", font=T.FONT_LABEL, text_color=T.TEXT, anchor="w")
        self.st3.grid(row=2, column=1, sticky="w")
        self.dot4 = W.Dot(rows, 12)
        self.dot4.grid(row=3, column=0, padx=(0, 8), pady=4)
        self.st4 = ctk.CTkLabel(rows, text="", font=T.FONT_LABEL, text_color=T.TEXT, anchor="w")
        self.st4.grid(row=3, column=1, sticky="w")
        btns = ctk.CTkFrame(right, fg_color="transparent")
        btns.pack(fill="x", padx=16, pady=(4, 6))
        self.b_sign = W.button(btns, "Sign in", lambda: self.app.connect(purview=False), width=100)
        self.b_sign.pack(side="left")
        self.b_ipps = W.button(btns, "Connect Purview", self.app.connect_purview, kind="secondary", width=130)
        self.b_ipps.pack(side="left", padx=6)
        self.b_out = W.button(btns, "Sign out", self.app.disconnect, kind="secondary", width=90)
        self.b_out.pack(side="left")
        btns2 = ctk.CTkFrame(right, fg_color="transparent")
        btns2.pack(fill="x", padx=16, pady=(0, 6))
        W.button(btns2, "Connect Entra ID", self.app.connect_graph, kind="secondary", width=140).pack(side="left")
        W.button(btns2, "Connect SharePoint", self.app.connect_spo, kind="secondary", width=150).pack(side="left", padx=6)
        W.button(right, "Sign in to all", lambda: self.app.connect_all(), width=200).pack(anchor="w", padx=16, pady=(2, 4))
        self.lbl_connecting = W.WrapLabel(right, text="", font=T.FONT_LABEL, text_color=("#7A4B00", "#F5C97A"))
        self.lbl_connecting.pack(anchor="w", fill="x", padx=16, pady=(0, 4))
        W.WrapLabel(right, text="Connects Exchange Online, Purview, Entra ID and SharePoint one after another (skips any "
                    "that are already connected; if one fails, the rest still connect).", font=T.FONT_SMALL,
                    text_color=T.MUTED, wraplength=300).pack(anchor="w", fill="x", padx=16, pady=(0, 6))
        self.v_auto = tk.BooleanVar(value=bool(self.app.startup_account()))
        also = self.app.connect_also()
        self.v_also = {k: tk.BooleanVar(value=bool(also.get(k))) for k in ("ipps", "graph", "spo")}
        ctk.CTkCheckBox(right, text="Sign in automatically when the Workbench starts", variable=self.v_auto,
                        command=self._opts, font=T.FONT_LABEL).pack(anchor="w", padx=16, pady=(6, 4))
        ctk.CTkLabel(right, text="When I sign in (or at startup), also connect:", font=T.FONT_LABEL,
                     text_color=T.TEXT).pack(anchor="w", padx=16, pady=(2, 0))
        also_row = ctk.CTkFrame(right, fg_color="transparent")
        also_row.pack(anchor="w", padx=28, pady=(2, 6))
        for key, label in (("ipps", "Purview"), ("graph", "Entra ID"), ("spo", "SharePoint")):
            ctk.CTkCheckBox(also_row, text=label, variable=self.v_also[key], command=self._opts,
                            font=T.FONT_LABEL, width=110).pack(side="left", padx=(0, 6))
        W.WrapLabel(right, wraplength=300, text="Each service is its own background session. Purview (Security & Compliance) is needed "
                    "for retention policies (Purge Wizard) and Remove an email from mailboxes. Entra ID (Microsoft Graph) "
                    "is for users, passwords, licenses and groups; SharePoint for sites and OneDrive. Each installs its "
                    "PowerShell module the first time (you're asked first).",
                    font=T.FONT_SMALL, text_color=T.MUTED).pack(anchor="w", fill="x", padx=16, pady=(0, 14))

        # Retention policy
        pol = W.panel(cols)
        pol.grid(row=1, column=1, sticky="nsew", pady=(10, 0))
        W.section(pol, "Retention policy for the Purge Wizard").pack(anchor="w", padx=16, pady=(12, 4))
        self.v_policy = tk.StringVar()
        self.pol_menu = ctk.CTkOptionMenu(pol, variable=self.v_policy, values=["(none)"], width=300,
                                          command=self._pick_policy)
        self.pol_menu.pack(anchor="w", padx=16)
        pr = ctk.CTkFrame(pol, fg_color="transparent")
        pr.pack(fill="x", padx=16, pady=(6, 4))
        W.button(pr, "Detect policies", self._detect, kind="secondary", width=130, height=28).pack(side="left")
        W.button(pr, "Enter GUID…", self._enter_guid, kind="secondary", width=110, height=28).pack(side="left", padx=6)
        self.lbl_pol = W.WrapLabel(pol, text="", font=T.FONT_SMALL, text_color=T.MUTED)
        self.lbl_pol.pack(anchor="w", fill="x", padx=16, pady=(0, 14))

        # Module
        mod = W.panel(cols)
        mod.grid(row=2, column=1, sticky="nsew", pady=(10, 0))
        W.section(mod, "PowerShell and the Exchange module").pack(anchor="w", padx=16, pady=(12, 4))
        self.lbl_mod = W.WrapLabel(mod, text="Not checked yet.", font=T.FONT_LABEL, text_color=T.MUTED)
        self.lbl_mod.pack(anchor="w", fill="x", padx=16)
        mr = ctk.CTkFrame(mod, fg_color="transparent")
        mr.pack(fill="x", padx=16, pady=(6, 4))
        self.btn_modcheck = W.button(mr, "Check for updates", self._check_module, kind="secondary", width=140, height=28)
        self.btn_modcheck.pack(side="left")
        self.btn_mod = W.button(mr, "Install the module", self._install_module, kind="secondary", width=160, height=28)
        self.btn_mod.pack(side="left", padx=6)
        self.btn_ps7 = W.button(mr, "Get PowerShell 7\u2026", self._get_ps7, kind="secondary", width=150, height=28)
        self.lbl_modnote = W.WrapLabel(mod, text="", font=T.FONT_SMALL, text_color=T.MUTED)
        self.lbl_modnote.pack(anchor="w", fill="x", padx=16, pady=(0, 12))

    # ---------------------------------------------------------------- accounts
    def on_show(self):
        self.refresh()
        if self.app.module_info is None and not self.app.engine.busy:
            self._check_module(quiet=True)

    on_profile = on_show

    def on_connection(self):
        self.refresh_status()

    def refresh(self):
        for w in self.list.winfo_children():
            w.destroy()
        active = self.app.profile
        profiles = self.app.profiles()
        if not profiles:
            ctk.CTkLabel(self.list, text="No accounts yet. Click + Add account.", font=T.FONT_BODY,
                         text_color=T.MUTED).pack(anchor="w", padx=4, pady=8)
        for p in profiles:
            is_active = active and p["id"] == active["id"]
            card = ctk.CTkFrame(self.list, fg_color=T.NAV_ACTIVE if is_active else T.PANEL_ALT, corner_radius=8)
            card.pack(fill="x", pady=4)
            info = ctk.CTkFrame(card, fg_color="transparent")
            info.pack(fill="x", padx=12, pady=(8, 2))
            bx = ctk.CTkFrame(card, fg_color="transparent")
            bx.pack(anchor="e", padx=10, pady=(0, 8))
            ctk.CTkLabel(info, text=self.app.profile_label(p) + ("   • active" if is_active else ""),
                         font=T.FONT_H3, text_color=T.TEXT).pack(anchor="w")
            who = p.get("admin_upn") or p.get("app_id")
            line = f"{AUTH_LABELS.get(p.get('auth'))}  ·  {who}"
            if p.get("tenant_name"):
                line += f"\nTenant: {p['tenant_name']}" + (f"  ({p['tenant_id']})" if p.get("tenant_id") else "")
            if p.get("last_connected"):
                line += f"\nLast signed in {p['last_connected'].replace('T', ' ')}"
            W.WrapLabel(info, text=line, font=T.FONT_SMALL, text_color=T.MUTED, inset=10).pack(anchor="w", fill="x")

            if not is_active:
                W.button(bx, "Use", lambda pid=p["id"]: self._use(pid), width=60, height=26).pack(side="left", padx=2)
            W.button(bx, "Edit", lambda pp=p: self.edit_profile(pp), kind="secondary", width=60, height=26).pack(side="left", padx=2)
            W.button(bx, "Remove", lambda pp=p: self.remove_profile(pp), kind="secondary", width=70, height=26).pack(side="left", padx=2)
        self.refresh_status()
        self.refresh_policy()
        if self.app.module_info:
            self._show_module(self.app.module_info)

    def refresh_status(self):
        e = self.app.engine
        p = self.app.profile
        bg = T.pick(T.PANEL, W.mode())
        self.lbl_acct.configure(text=(f"Active account: {self.app.profile_label(p)}" if p else "No active account."))
        busy = self.app.connecting
        amber = T.LEVEL_COLORS["warning"]

        def state(svc, sess, yes):
            if sess.connected:
                return T.LEVEL_COLORS["ok"], yes
            if svc in busy:
                return amber, "connecting\u2026"
            return "#8C95A8", "not connected"
        c, t = state("exo", e.exo, "connected as " + (e.exo.identity or ""))
        self.dot1.set(c, bg)
        self.st1.configure(text=f"Exchange Online: {t}")
        c, t = state("ipps", e.ipps, "connected")
        self.dot2.set(c, bg)
        self.st2.configure(text=f"Purview: {t}")
        c, t = state("graph", e.graph, "connected")
        self.dot3.set(c, bg)
        self.st3.configure(text=f"Entra ID: {t}")
        c, t = state("spo", e.spo, "connected (" + (p or {}).get("spo_admin_url", "") + ")")
        self.dot4.set(c, bg)
        self.st4.configure(text=f"SharePoint: {t}")
        self.lbl_connecting.configure(text=("\u23f3 " + self.app.connecting_text()) if busy else "")

    def _use(self, pid):
        if any(s.connected for s in self.app.engine.all_sessions()):
            if not W.confirm(self, "Switch account", "Switching accounts signs out of the current tenant. Continue?"):
                return
        self.app.set_active_profile(pid)

    def add_profile(self, first_run=False):
        d = ProfileDialog(self, None, first_run=first_run)
        p = d.wait()
        if p:
            self.app.update_profile(p)
            if not self.app.profile or first_run or len(self.app.profiles()) == 1:
                self.app.set_active_profile(p["id"])
            self.refresh()
            if first_run and W.confirm(self, "Sign in now?", f"Sign in to {self.app.profile_label(p)} now?", "Sign in"):
                self.app.connect()

    def edit_profile(self, p):
        d = ProfileDialog(self, p)
        np = d.wait()
        if np:
            self.app.update_profile(np)
            if self.app.profile and np["id"] == self.app.profile["id"] and (
                    np.get("auth") != p.get("auth") or np.get("admin_upn") != p.get("admin_upn")):
                self.app.set_active_profile(np["id"])
            self.refresh()

    def remove_profile(self, p):
        if not W.confirm(self, "Remove account",
                         f"Remove {self.app.profile_label(p)}? Its saved sign-in is deleted. Its cases file stays in "
                         "The Workbench's data folder in case you add the account back.", "Remove", kind="danger"):
            return
        self.app.cfg["profiles"] = [x for x in self.app.profiles() if x["id"] != p["id"]]
        if self.app.profile and self.app.profile["id"] == p["id"]:
            self.app.set_active_profile("")
        self.app.save_config_now()
        self.app.refresh_profile_menu()
        self.refresh()

    def _opts(self):
        on = bool(self.v_auto.get())
        self.app.cfg["auto_connect"] = on
        if on != bool(self.app.startup_account()):    # Settings › Sign-in at startup has the full choice
            self.app.cfg["startup_account"] = "last" if on else ""
        self.app.cfg["connect_also"] = {k: bool(v.get()) for k, v in self.v_also.items()}
        self.app.cfg["connect_purview_too"] = bool(self.v_also["ipps"].get())
        self.app.save_config_soon()

    # ----------------------------------------------------------------- policy
    def refresh_policy(self):
        p = self.app.profile
        if not p:
            self.pol_menu.configure(values=["(none)"])
            self.v_policy.set("(none)")
            self.lbl_pol.configure(text="")
            return
        names = [f"{x['name']}  ({x['guid'][:8]})" for x in p.get("known_policies") or []]
        cur = f"{p.get('policy_name')}  ({p.get('policy_guid', '')[:8]})" if p.get("policy_guid") else "(none)"
        if cur != "(none)" and cur not in names:
            names.insert(0, cur)
        self.pol_menu.configure(values=names or ["(none)"])
        self.v_policy.set(cur)
        self.lbl_pol.configure(text=(f"GUID {p['policy_guid']}" if p.get("policy_guid") else
                                     "Not set. Connect Purview and click Detect policies, or enter the GUID.")
                               + "\nOrg-wide holds for this policy show as its name in Recoverable Items checks.")

    def _pick_policy(self, label):
        p = dict(self.app.profile or {})
        for x in p.get("known_policies") or []:
            if label.startswith(x["name"] + "  (" + x["guid"][:8]):
                p["policy_name"], p["policy_guid"] = x["name"], x["guid"]
                self.app.update_profile(p)
                self.refresh_policy()
                return

    def _detect(self):
        def done(pols):
            p = dict(self.app.profile)
            p["known_policies"] = [{"name": x["name"], "guid": x["guid"]} for x in pols]
            if not p.get("policy_guid") and len(pols) == 1:
                p["policy_name"], p["policy_guid"] = pols[0]["name"], pols[0]["guid"]
            self.app.update_profile(p)
            self.refresh_policy()
            if len(pols) > 1 and not p.get("policy_guid"):
                W.message(self, "Pick a policy", f"Found {len(pols)} retention policies. Pick the one that holds the mailboxes.")
        self.app.run_job("Detect retention policies", wf.list_policies, on_done=done, need="ipps")

    def _enter_guid(self):
        p = dict(self.app.profile or {})
        if not p:
            return
        g = W.ask_text(self, "Retention policy", "Policy GUID (from Get-RetentionCompliancePolicy):", p.get("policy_guid", ""))
        if g is None:
            return
        n = W.ask_text(self, "Retention policy", "Policy name (for display):", p.get("policy_name", "")) or "Retention policy"
        p["policy_guid"], p["policy_name"] = g.strip(), n.strip()
        kp = [x for x in p.get("known_policies") or [] if x["guid"] != p["policy_guid"]]
        kp.append({"name": p["policy_name"], "guid": p["policy_guid"]})
        p["known_policies"] = kp
        self.app.update_profile(p)
        self.refresh_policy()

    # ----------------------------------------------------------------- module
    def _show_module(self, st):
        from core.updates import newer
        lines, warn = [], False
        if st.get("Installed"):
            mline = f"ExchangeOnlineManagement {st.get('Version')}"
            if st.get("Latest") and newer(st["Latest"], st.get("Version")):
                mline += f": version {st['Latest']} is available."
                warn = True
                self.btn_mod.configure(text=f"Update to {st['Latest']}", state="normal")
            elif st.get("Latest"):
                mline += ": up to date."
                self.btn_mod.configure(text="Reinstall the module", state="normal")
            else:
                mline += " (couldn't check for a newer version: no internet?)"
                self.btn_mod.configure(text="Update the module", state="normal")
        else:
            mline = ("ExchangeOnlineManagement isn't installed. Install it for your Windows user (no admin rights "
                     "needed).")
            warn = True
            self.btn_mod.configure(text="Install the module", state="normal")
        lines.append(mline)
        ed = "Windows PowerShell" if st.get("Edition") == "Desktop" else "PowerShell"
        ps = f"{ed} {st.get('PSVersion')}" if st.get("PSVersion") else ""
        if ps:
            lines.append(f"Running on {ps}.")
        if st.get("Pwsh"):
            pv = st.get("PwshVersion") or "7"
            if st.get("PwshLatest") and newer(st["PwshLatest"], pv):
                lines.append(f"PowerShell 7 ({pv}) is installed; {st['PwshLatest']} is available.")
                self._ps7_button(f"Update PowerShell 7\u2026")
            else:
                lines.append(f"PowerShell 7 ({pv}) is installed" + (": up to date." if st.get("PwshLatest") else "."))
                self.btn_ps7.pack_forget()
            if st.get("Edition") == "Desktop":
                lines.append("The Workbench is using 5.1: Settings \u203a PowerShell \u203a Engine chooses, and Console "
                             "\u203a Restart sessions applies a change.")
        else:
            lines.append("PowerShell 7 isn't installed. It's optional: everything works on Windows PowerShell 5.1."
                         + (f" (Latest: {st['PwshLatest']}.)" if st.get("PwshLatest") else ""))
            self._ps7_button("Get PowerShell 7\u2026")
        self.lbl_mod.configure(text="\n".join(lines), text_color=T.LEVEL_COLORS["warning"] if warn else T.TEXT)
        when = st.get("Checked")
        self.lbl_modnote.configure(text=f"Checked at {when}." if when else "")

    def _ps7_button(self, text):
        self.btn_ps7.configure(text=text)
        if not self.btn_ps7.winfo_ismapped():
            self.btn_ps7.pack(side="left")

    def _get_ps7(self):
        """Install or update PowerShell 7 with winget in a visible window (it may ask for admin rights), or open
        Microsoft's install page when winget isn't there. Nothing changes in the Workbench until sessions restart."""
        import shutil
        import webbrowser
        update = self.btn_ps7.cget("text").startswith("Update")
        winget = shutil.which("winget")
        what = "update" if update else "install"
        if not W.confirm(self, f"{what.title()} PowerShell 7?",
                         (f"This opens a window that runs:\n\n  winget {'upgrade' if update else 'install'} --id "
                          "Microsoft.PowerShell --source winget\n\n" if winget else
                          "winget isn't available on this PC, so this opens Microsoft's PowerShell download page.\n\n")
                         + "Windows may ask for admin rights (PowerShell 7 installs for the whole PC). When it's done, "
                         "click Console \u203a Restart sessions: with Settings \u203a PowerShell \u203a Engine on "
                         "Automatic, the Workbench then uses PowerShell 7. The modules install separately for 7, so "
                         "Accounts & Connect will offer to install them there the first time.",
                         "Continue"):
            return
        if not winget:
            from core.updates import PS7_PAGE
            webbrowser.open(PS7_PAGE)
            return
        verb = "upgrade" if update else "install"
        cmd = f"winget {verb} --id Microsoft.PowerShell --source winget --exact & echo. & echo Done. You can close this window. & pause"
        try:
            subprocess.Popen(["cmd.exe", "/c", "start", "PowerShell 7", "cmd.exe", "/c", cmd])
            self.lbl_modnote.configure(text="PowerShell 7 is installing in its own window. When it's done, use "
                                            "Console \u203a Restart sessions, then Check for updates here.")
        except Exception as e:
            W.message(self, "Couldn't start winget", str(e), "error")

    def _check_module(self, quiet=False):
        def done(st):
            self.app.module_info = st
            self._show_module(st)
            self.btn_modcheck.configure(state="normal", text="Check for updates")

        def failed(msg):
            self.btn_modcheck.configure(state="normal", text="Check for updates")
        self.btn_modcheck.configure(state="disabled", text="Checking\u2026")
        self.lbl_modnote.configure(text="Checking the installed versions and the newest available\u2026")
        if not self.app.run_job("Check module", wf.module_check, on_done=done, on_error=failed, need=None):
            failed("")

    def _install_module(self):
        def done(st):
            self.app.module_info = st
            self._show_module(st)
        self.app.run_job("Install module", wf.install_module, on_done=done, need=None)
