"""Settings."""

import os
import subprocess
import sys
import tkinter as tk

import customtkinter as ctk

from core import storage
from core.paths import data_dir
from core.psworker import find_powershell

from .. import theme as T
from .. import widgets as W
from .base import Page

NUM_FIELDS = [
    ("Health check", [
        ("warn_pct", "Warning at % of Recoverable Items quota", int),
        ("critical_pct", "Critical at % of quota", int),
        ("scan_batch_size", "Organization scan: mailboxes per command", int),
    ]),
    ("Purge and monitoring", [
        ("restore_threshold_gb", "Ready to re-add when DiscoveryHolds is at or below (GB)", float),
        ("calendar_test_gb", "Suggest the calendar test below (GB)", float),
        ("stall_days", "Flag a case as stalled after (days without a drop)", float),
        ("stall_min_drop_gb", "A drop smaller than this (GB) counts as no drop", float),
    ]),
    ("Archive Fix", [
        ("archive_wait_minutes", "Wait up to (minutes) for the archive to become Active", int),
        ("mfa_retries", "Managed Folder Assistant attempts", int),
        ("mfa_retry_seconds", "Seconds between attempts", int),
    ]),
    ("While the Workbench is open and signed in", [
        ("poll_policy_minutes", "Check policy deployment every (minutes, 0 = off)", int),
        ("auto_refresh_cases_hours", "Refresh open cases every (hours, 0 = off)", float),
    ]),
]


class SettingsPage(Page):
    def build(self):
        body = W.ScrollPage(self)
        body.pack(fill="both", expand=True, padx=18, pady=12)
        W.title(body, "Settings", "Saved for your Windows user. Account-specific settings (sign-in, retention policy) "
                "are on Accounts & Connect.").pack(anchor="w", fill="x", pady=(4, 10))
        self.vars = {}

        p = W.panel(body)
        p.pack(fill="x", pady=6)
        W.section(p, "Appearance").pack(anchor="w", padx=16, pady=(12, 4))
        self.v_app = tk.StringVar(value=self.app.cfg.get("appearance", "Dark"))
        ctk.CTkSegmentedButton(p, values=["Dark", "Light", "System"], variable=self.v_app,
                               command=self.app.set_appearance).pack(anchor="w", padx=16, pady=(0, 12))

        p = W.panel(body)
        p.pack(fill="x", pady=6)
        W.section(p, "Updates").pack(anchor="w", padx=16, pady=(12, 2))
        row = ctk.CTkFrame(p, fg_color="transparent")
        row.pack(anchor="w", fill="x", padx=16, pady=(2, 12))
        from version import APP_VERSION
        ctk.CTkLabel(row, text=f"You have version {APP_VERSION}.", font=T.FONT_LABEL, text_color=T.TEXT).pack(side="left")
        self.upd_btn = W.button(row, "Check for updates", self.check_updates, kind="secondary", width=150)
        self.upd_btn.pack(side="left", padx=12)
        self.upd_msg = ctk.CTkLabel(row, text="", font=T.FONT_SMALL, text_color=T.MUTED)
        self.upd_msg.pack(side="left")

        p = W.panel(body)
        p.pack(fill="x", pady=6)
        W.section(p, "Back up and restore").pack(anchor="w", padx=16, pady=(12, 2))
        if self.app.demo:
            W.WrapLabel(p, text="Export and import are for Live mode: switch to Live to back up your real accounts and "
                        "settings. The demo has its own \u21ba Reset demo.", font=T.FONT_SMALL, text_color=T.MUTED).pack(
                anchor="w", fill="x", padx=16, pady=(0, 12))
        else:
            W.WrapLabel(p, text="Move your accounts, saved passwords, Favorites and settings to another PC or Windows "
                        "user, or keep a backup before reinstalling. You choose what goes in; saved passwords and "
                        "reports are only exported in a file protected with a password you choose.", font=T.FONT_SMALL,
                        text_color=T.MUTED).pack(anchor="w", fill="x", padx=16)
            row = ctk.CTkFrame(p, fg_color="transparent")
            row.pack(anchor="w", padx=16, pady=(8, 12))
            W.button(row, "Export settings\u2026", self._export_settings, kind="secondary", width=150).pack(side="left")
            W.button(row, "Import settings\u2026", self._import_settings, kind="secondary", width=150).pack(side="left", padx=8)

        p = W.panel(body)
        p.pack(fill="x", pady=6)
        W.section(p, "Live or Demo mode").pack(anchor="w", padx=16, pady=(12, 2))
        W.WrapLabel(p, text="Live works on your real tenant. Demo uses a fictional company (Contoso): nothing connects "
                    "to Microsoft and nothing real changes, so it's safe for trying things out or showing someone. Each "
                    "keeps its own accounts, cases, tasks and settings. Switching restarts the Workbench.",
                    font=T.FONT_SMALL, text_color=T.MUTED).pack(anchor="w", fill="x", padx=16)
        self.v_mode = tk.StringVar(value="Demo" if self.app.demo else "Live")
        ctk.CTkSegmentedButton(p, values=["Live", "Demo"], variable=self.v_mode,
                               command=self._mode_picked).pack(anchor="w", padx=16, pady=(6, 12))
        if self.app.demo:
            W.WrapLabel(p, text="Changes you make in the demo are kept between runs. Reset the demo puts everything back to how "
                        "it was the first time: the Contoso tenant, cases, tasks and favorites. Your look settings are kept, "
                        "and Live mode isn't touched.", font=T.FONT_SMALL, text_color=T.MUTED).pack(anchor="w", fill="x", padx=16)
            ctk.CTkButton(p, text="\u21ba Reset the demo\u2026", width=160, height=30, font=T.FONT_LABEL,
                          fg_color="#F76B15", hover_color="#D85A0B", command=self.app.reset_demo).pack(anchor="w", padx=16, pady=(6, 12))

        p = W.panel(body)
        p.pack(fill="x", pady=6)
        W.section(p, "Sign-in at startup").pack(anchor="w", padx=16, pady=(12, 2))
        W.WrapLabel(p, text="Start signed out, or sign in automatically as one of your accounts. Signing in also connects "
                    "the services ticked under \u201cWhen I sign in, also connect\u201d (Accounts & Connect).",
                    font=T.FONT_SMALL, text_color=T.MUTED).pack(anchor="w", fill="x", padx=16)
        self.v_startacct = tk.StringVar()
        self.startacct_menu = ctk.CTkOptionMenu(p, variable=self.v_startacct, values=["-"], width=320,
                                                command=lambda _v: self._save_startacct())
        self.startacct_menu.pack(anchor="w", padx=16, pady=(6, 12))
        self._fill_startacct()

        p = W.panel(body)
        p.pack(fill="x", pady=6)
        W.section(p, "When the Workbench opens").pack(anchor="w", padx=16, pady=(12, 2))
        W.WrapLabel(p, text="Which page to show first. Where I left off reopens the exact tool you had open.",
                    font=T.FONT_SMALL, text_color=T.MUTED).pack(anchor="w", fill="x", padx=16)
        from . import NAV, NAV_BOTTOM
        self._start_opts = {"Home (default)": "home", "Where I left off": "last"}
        for item in NAV + NAV_BOTTOM:
            if item and item[0] != "home":
                self._start_opts[item[1]] = item[0]
        cur = self.app.cfg.get("start_page") or "home"
        self.v_start = tk.StringVar(value=next((k for k, v in self._start_opts.items() if v == cur), "Home (default)"))
        ctk.CTkOptionMenu(p, variable=self.v_start, values=list(self._start_opts), width=260,
                          command=lambda _v: self._save_start()).pack(anchor="w", padx=16, pady=(6, 12))

        p = W.panel(body)
        p.pack(fill="x", pady=6)
        W.section(p, "Splash screen").pack(anchor="w", padx=16, pady=(12, 2))
        W.WrapLabel(p, text="While the Workbench starts, a splash screen shows its progress and gets every section "
                    "ready, so nothing hesitates when you start clicking. Turned off, the window opens sooner and the "
                    "sections are prepared in the background instead (a section you open straight away may pause "
                    "briefly). Changes apply the next time the Workbench starts.", font=T.FONT_SMALL,
                    text_color=T.MUTED).pack(anchor="w", fill="x", padx=16)
        r = ctk.CTkFrame(p, fg_color="transparent")
        r.pack(fill="x", padx=16, pady=(6, 12))
        self.v_splash = tk.BooleanVar(value=bool(self.app.cfg.get("splash_show", True)))
        ctk.CTkSwitch(r, text="Show the splash screen", variable=self.v_splash, font=T.FONT_LABEL,
                      command=self._save_splash).pack(side="left")
        self._splash_opts = {"Blue": "blue", "Match Appearance (light or dark)": "appearance"}
        cur = self.app.cfg.get("splash_style") or "blue"
        self.v_splash_style = tk.StringVar(value=next((k for k, v in self._splash_opts.items() if v == cur), "Blue"))
        ctk.CTkLabel(r, text="Style", font=T.FONT_LABEL, text_color=T.TEXT).pack(side="left", padx=(28, 8))
        ctk.CTkSegmentedButton(r, values=list(self._splash_opts), variable=self.v_splash_style,
                               command=lambda v: self._save_splash()).pack(side="left")
        W.button(r, "Preview", self._preview_splash, kind="secondary", width=90, height=28).pack(side="left", padx=10)

        p = W.panel(body)
        p.pack(fill="x", pady=6)
        W.section(p, "Favorites").pack(anchor="w", padx=16, pady=(12, 2))
        W.WrapLabel(p, text="Each account has its own favorites (switching accounts switches the list). Turn this on to "
                    "use one list for every account instead; it starts as a copy of the current account's list.",
                    font=T.FONT_SMALL, text_color=T.MUTED).pack(anchor="w", fill="x", padx=16)
        self.v_favshared = tk.BooleanVar(value=bool(self.app.cfg.get("favorites_shared")))
        ctk.CTkSwitch(p, text="Same favorites for every account", variable=self.v_favshared, font=T.FONT_LABEL,
                      command=self._fav_shared).pack(anchor="w", padx=16, pady=(6, 12))

        p = W.panel(body)
        p.pack(fill="x", pady=6)
        W.section(p, "Service health").pack(anchor="w", padx=16, pady=(12, 2))
        W.WrapLabel(p, text="The Service health page reads Microsoft 365 service status through the Entra ID sign-in. "
                    "Its two buttons open these web addresses; if Microsoft moves a page, paste the new address here "
                    "(leave a box empty to use the default).", font=T.FONT_SMALL,
                    text_color=T.MUTED).pack(anchor="w", fill="x", padx=16)
        from core import svchealth as _sh
        self.health_vars = {}
        for key, label, default in (("health_admin_url", "Open in admin center", _sh.ADMIN_URL),
                                    ("health_public_url", "Microsoft public status", _sh.PUBLIC_URL)):
            r = ctk.CTkFrame(p, fg_color="transparent")
            r.pack(fill="x", padx=16, pady=2)
            ctk.CTkLabel(r, text=label, font=T.FONT_LABEL, text_color=T.TEXT, width=170, anchor="w").pack(side="left")
            v = tk.StringVar(value=self.app.cfg.get(key) or "")
            W.Entry(r, textvariable=v, placeholder_text=default).pack(side="left", fill="x", expand=True)
            W.button(r, "Default", lambda v=v: v.set(""), kind="secondary", width=70, height=28).pack(side="left", padx=(6, 0))
            self.health_vars[key] = v
        r = ctk.CTkFrame(p, fg_color="transparent")
        r.pack(fill="x", padx=16, pady=(2, 12))
        ctk.CTkLabel(r, text="Check every (minutes)", font=T.FONT_LABEL, text_color=T.TEXT, width=170,
                     anchor="w").pack(side="left")
        self.v_hmin = tk.StringVar(value=str(self.app.cfg.get("health_check_minutes") or 15))
        W.Entry(r, textvariable=self.v_hmin, width=80).pack(side="left")
        ctk.CTkLabel(r, text="  while signed in to Entra ID (5 or more). Click Save settings to keep changes.",
                     font=T.FONT_SMALL, text_color=T.MUTED).pack(side="left")

        p = W.panel(body)
        p.pack(fill="x", pady=6)
        W.section(p, "Console").pack(anchor="w", padx=16, pady=(12, 2))
        W.WrapLabel(p, text="The console shows every command and its result (read-only). Show it under the pages "
                    "(drag the divider to resize), in its own window you can move and size anywhere, for example "
                    "on a second screen, or hide it. The Show/Hide console button in the status bar switches it too.",
                    font=T.FONT_SMALL, text_color=T.MUTED).pack(anchor="w", fill="x", padx=16)
        self._con_opts = {"Under the pages": "docked", "In its own window": "window", "Hidden": "hidden"}
        curc = self.app.cfg.get("console_mode") or "docked"
        self.v_con = tk.StringVar(value=next((k for k, v in self._con_opts.items() if v == curc), "Under the pages"))
        ctk.CTkSegmentedButton(p, values=list(self._con_opts), variable=self.v_con,
                               command=lambda v: self.app.set_console_mode(self._con_opts[v])).pack(anchor="w", padx=16, pady=(6, 12))

        p = W.panel(body)
        p.pack(fill="x", pady=6)
        W.section(p, "Web search").pack(anchor="w", padx=16, pady=(12, 2))
        W.WrapLabel(p, text="Used by Check the web on Home (opens in your default browser).", font=T.FONT_SMALL,
                    text_color=T.MUTED).pack(anchor="w", fill="x", padx=16)
        self.v_web = tk.StringVar(value=self.app.cfg.get("web_search", "Bing"))
        ctk.CTkSegmentedButton(p, values=["Bing", "Google", "DuckDuckGo"], variable=self.v_web).pack(anchor="w", padx=16, pady=(6, 12))

        p = W.panel(body)
        p.pack(fill="x", pady=6)
        W.section(p, "Known errors").pack(anchor="w", padx=16, pady=(12, 2))
        W.WrapLabel(p, text="When a command fails with an error the Workbench recognizes, it can fix it for you. "
                    "Recommended: safe fixes (retry with the GUID, wait and retry, fresh session) run automatically; "
                    "fixes that change a setting or sign in ask first.", font=T.FONT_SMALL,
                    text_color=T.MUTED).pack(anchor="w", fill="x", padx=16)
        self.v_fix = tk.StringVar(value={"recommended": "Recommended", "ask": "Always ask first",
                                         "suggest": "Only suggest"}[self.app.cfg.get("known_fix_mode", "recommended")])
        ctk.CTkSegmentedButton(p, values=["Recommended", "Always ask first", "Only suggest"],
                               variable=self.v_fix).pack(anchor="w", padx=16, pady=(6, 12))

        for title, fields in NUM_FIELDS:
            p = W.panel(body)
            p.pack(fill="x", pady=6)
            W.section(p, title).pack(anchor="w", padx=16, pady=(12, 4))
            for key, label, typ in fields:
                r = ctk.CTkFrame(p, fg_color="transparent")
                r.pack(fill="x", padx=16, pady=2)
                ctk.CTkLabel(r, text=label, font=T.FONT_LABEL, text_color=T.TEXT, anchor="w").pack(side="left")
                v = tk.StringVar(value=str(self.app.cfg.get(key)))
                W.Entry(r, textvariable=v, width=80).pack(side="right")
                self.vars[key] = (v, typ)
            if title == "Health check":
                self.v_shared = tk.BooleanVar(value=self.app.cfg.get("scan_include_shared", True))
                ctk.CTkCheckBox(p, text="Organization scan includes shared mailboxes", variable=self.v_shared,
                                font=T.FONT_LABEL).pack(anchor="w", padx=16, pady=4)
            ctk.CTkLabel(p, text="", height=4).pack()

        p = W.panel(body)
        p.pack(fill="x", pady=6)
        W.section(p, "PowerShell").pack(anchor="w", padx=16, pady=(12, 4))
        r = ctk.CTkFrame(p, fg_color="transparent")
        r.pack(fill="x", padx=16, pady=2)
        ctk.CTkLabel(r, text="Engine", font=T.FONT_LABEL, text_color=T.TEXT).pack(side="left")
        self.v_eng = tk.StringVar(value={"auto": "Automatic (PowerShell 7 if installed)", "pwsh": "PowerShell 7 (pwsh)",
                                         "powershell": "Windows PowerShell 5.1"}[self.app.cfg.get("ps_engine", "auto")])
        ctk.CTkOptionMenu(r, variable=self.v_eng, width=280, values=["Automatic (PowerShell 7 if installed)",
                                                                     "PowerShell 7 (pwsh)", "Windows PowerShell 5.1"]).pack(side="right")
        self.lbl_ps = W.WrapLabel(p, text="Using: checking\u2026", font=T.FONT_SMALL, text_color=T.MUTED)
        self.lbl_ps.pack(anchor="w", fill="x", padx=16)
        self._show_ps_info()
        self.v_win = tk.BooleanVar(value=self.app.cfg.get("show_ps_window", False))
        ctk.CTkCheckBox(p, text="Show the PowerShell windows (troubleshooting sign-in only)", variable=self.v_win,
                        font=T.FONT_LABEL).pack(anchor="w", padx=16, pady=(6, 2))
        ctk.CTkLabel(p, text="Engine and window changes apply the next time a session starts (Console › Restart sessions).",
                     font=T.FONT_SMALL, text_color=T.MUTED).pack(anchor="w", padx=16, pady=(0, 12))

        bar = ctk.CTkFrame(body, fg_color="transparent")
        bar.pack(fill="x", pady=10)
        W.button(bar, "Save settings", self.save, width=130).pack(side="left")
        W.button(bar, "Reset these settings", self.reset, kind="secondary", width=150).pack(side="left", padx=8)
        W.button(bar, "Open data folder", self._open_data, kind="secondary", width=130).pack(side="right")
        self.msg = ctk.CTkLabel(body, text="", font=T.FONT_LABEL, text_color=T.LEVEL_COLORS["ok"])
        self.msg.pack(anchor="w")

        # Danger zone: Live only (Demo has ↺ Reset demo under the version in the sidebar)
        p = ctk.CTkFrame(body, fg_color=T.PANEL, corner_radius=10, border_width=2, border_color=T.DANGER)
        p.pack(fill="x", pady=(14, 6))
        ctk.CTkLabel(p, text="\u26a0  Reset everything (start like a fresh install)", font=T.FONT_H3,
                     text_color=T.DANGER).pack(anchor="w", padx=16, pady=(12, 2))
        if self.app.demo:
            W.WrapLabel(p, text="You're in Demo mode. To start the demo over, use \u21ba Reset demo under the version in the "
                        "sidebar. Reset everything is for Live mode and doesn't touch the demo.", font=T.FONT_SMALL,
                        text_color=T.MUTED).pack(anchor="w", fill="x", padx=16, pady=(0, 12))
        else:
            W.WrapLabel(p, text="Removes every saved account and sign-in (including saved passwords), Favorites, all your "
                        "settings, Purge Wizard cases, Tasks, saved reports and logs. Kept: appearance, splash screen, "
                        "console and window settings, and Demo mode's own data. Nothing in your tenant changes. "
                        "The Workbench closes and opens again.", font=T.FONT_SMALL,
                        text_color=T.MUTED).pack(anchor="w", fill="x", padx=16)
            W.button(p, "Reset everything\u2026", self.app.reset_live, kind="danger", width=170).pack(anchor="w", padx=16, pady=(8, 14))

    def _show_ps_info(self):
        """Which PowerShell the Workbench uses (the one installed on this PC), read in the background."""
        import threading
        from core.psworker import powershell_info
        pref = self.app.cfg.get("ps_engine", "auto")

        def work():
            info = powershell_info(pref)
            if not info["path"]:
                text = "Using: no PowerShell found on this PC."
            else:
                text = f"Using: {info['name']} {info['version']}  ({info['path']})"
                if not info["pwsh_installed"]:
                    text += ("\nPowerShell 7 isn't installed on this PC, so the Workbench uses Windows PowerShell 5.1, "
                             "which comes with Windows. Both work. To add 7: winget install Microsoft.PowerShell "
                             "(then Console \u203a Restart sessions).")
                text += "\nSharePoint always uses Windows PowerShell 5.1 (Microsoft's SharePoint module only works there)."
            self._ui(lambda: self.lbl_ps.configure(text=text))
        threading.Thread(target=work, daemon=True).start()

    def _export_settings(self):
        from ui.backup import export_settings
        export_settings(self.app, self)

    def _import_settings(self):
        from ui.backup import import_settings
        import_settings(self.app, self)

    # -- updates (GitHub Releases) ------------------------------------------------------------------------------
    def _ui(self, fn, *a):
        self.app.engine.events.put(("call", (fn, a, {})))

    def _upd_status(self, text, color=None):
        try:
            self.upd_msg.configure(text=text, text_color=color or T.MUTED)
        except Exception:
            pass

    def check_updates(self):
        import threading
        from core import updates
        self.upd_btn.configure(state="disabled")
        self._upd_status("Checking GitHub\u2026")

        def work():
            try:
                info = updates.check()
                self._ui(self._update_result, info, None)
            except Exception as e:
                self._ui(self._update_result, None, str(e))
        threading.Thread(target=work, daemon=True).start()

    def _update_result(self, info, err):
        from core import updates
        self.upd_btn.configure(state="normal")
        if err:
            self._upd_status("Couldn't reach GitHub. Check your internet connection and try again.", T.DANGER)
            self.app.engine.log("err", "Workbench", f"Check for updates: {err}")
            return
        if not info.get("latest"):
            self._upd_status("No release found on GitHub.")
            return
        if not info["newer"]:
            self._upd_status(f"\u2713 You're up to date ({info['current']} is the latest).", T.LEVEL_COLORS["ok"])
            return
        self._upd_status(f"Version {info['latest']} is available.", T.LEVEL_COLORS["warning"])
        if not info.get("asset_url"):
            if W.confirm(self, "Update available", f"Version {info['latest']} is available (you have {info['current']}). "
                         "Open the release page to download it?", "Open release page"):
                self._open_url(info["page"])
            return
        size = f" ({info['size'] / 1048576:.0f} MB)" if info.get("size") else ""
        if W.confirm(self, f"Update to {info['latest']}?",
                     f"Version {info['latest']} is available (you have {info['current']}).\n\n"
                     f"Download and install now{size}? The Workbench closes while the installer runs. Your accounts, "
                     "favorites, settings, cases and saved reports are kept.\n\n"
                     f"What's new is in Help \u203a About after the update, or on the release page:\n{info['page']}",
                     "Download and install"):
            self._download_update(info)

    def _open_url(self, url):
        import webbrowser
        webbrowser.open(url)

    def _download_update(self, info):
        import threading
        from core import updates
        self.upd_btn.configure(state="disabled")
        self._upd_status("Downloading\u2026")

        def prog(done, total):
            pct = f"{done * 100 // total}%" if total else f"{done // 1048576} MB"
            self._ui(self._upd_status, f"Downloading\u2026 {pct}")

        def work():
            try:
                path = updates.download(info["asset_url"], info["asset_name"], progress=prog)
                self._ui(self._run_installer, path, None)
            except Exception as e:
                self._ui(self._run_installer, None, str(e))
        threading.Thread(target=work, daemon=True).start()

    def _run_installer(self, path, err):
        self.upd_btn.configure(state="normal")
        if err:
            self._upd_status("The download failed. Try again, or use the release page.", T.DANGER)
            self.app.engine.log("err", "Workbench", f"Update download: {err}")
            if W.confirm(self, "Download failed", f"The installer couldn't be downloaded:\n{err}\n\nOpen the release page "
                         "to download it yourself?", "Open release page"):
                from core import updates
                self._open_url(updates.PAGE)
            return
        self._upd_status("Starting the installer\u2026")
        self.app.engine.log("info", "Workbench", f"Starting the installer: {path}")
        try:
            if sys.platform == "win32":
                os.startfile(path)
            else:
                subprocess.Popen([path])
        except Exception as e:
            W.message(self, "Couldn't start the installer", f"{e}\n\nIt was saved to:\n{path}", "error")
            return
        self.app._on_close()   # the installer replaces the program files; close (and save) now

    def _save_splash(self):
        self.app.cfg["splash_show"] = bool(self.v_splash.get())
        self.app.cfg["splash_style"] = self._splash_opts.get(self.v_splash_style.get(), "blue")
        self.app.save_config_soon()

    def _preview_splash(self):
        """Show the splash for a few seconds with a pretend load."""
        import tkinter as _tk
        from core.paths import asset
        from .. import splash as S
        keep = _tk._default_root
        try:
            sp = S.Splash(self.app.cfg.get("splash_style") or "blue", self.app.cfg.get("appearance", "Light"),
                          demo=self.app.demo, icon_dir=asset())
        finally:
            _tk._default_root = keep
        names = [n[1] for n in __import__("ui.pages", fromlist=["NAV"]).NAV if n]
        for i, nm in enumerate(names):
            sp.step((i + 1) / (len(names) + 1), f"Preparing {nm}\u2026")
            sp.update()
            __import__("time").sleep(0.12)
        sp.close(minimum=0)

    def _fav_shared(self):
        on = bool(self.v_favshared.get())
        if on and self.app.cfg.get("favorites_all") is None:
            self.app.cfg["favorites_all"] = self.app.favorites.get()      # start from this account's list
        self.app.cfg["favorites_shared"] = on
        self.app.save_config_soon()
        self.app.favorites_changed()

    def _mode_picked(self, v):
        self.v_mode.set("Demo" if self.app.demo else "Live")   # stays as-is unless the switch goes ahead
        self.app.switch_mode("demo" if v == "Demo" else "live")

    def _fill_startacct(self):
        opts = {"Stay signed out": "", "Sign in to the account I used last": "last"}
        for pr in self.app.profiles():
            opts[f"Sign in as {self.app.profile_label(pr)}"] = pr["id"]
        self._startacct_opts = opts
        self.startacct_menu.configure(values=list(opts))
        cur = self.app.startup_account()
        self.v_startacct.set(next((k for k, v in opts.items() if v == cur), "Stay signed out"))

    def _save_startacct(self):
        val = self._startacct_opts.get(self.v_startacct.get(), "")
        self.app.cfg["startup_account"] = val
        self.app.cfg["auto_connect"] = bool(val)
        self.app.save_config_soon()
        con = self.app.existing("connect")
        if con is not None and hasattr(con, "v_auto"):
            con.v_auto.set(bool(val))

    def _save_start(self):
        self.app.cfg["start_page"] = self._start_opts.get(self.v_start.get(), "home")
        self.app.save_config_soon()

    def on_show(self):
        if hasattr(self, "startacct_menu"):
            self._fill_startacct()
        if hasattr(self, "v_con"):
            curc = self.app.cfg.get("console_mode") or "docked"
            self.v_con.set(next((k for k, v in self._con_opts.items() if v == curc), "Under the pages"))

    def save(self):
        cfg = self.app.cfg
        for key, (v, typ) in self.vars.items():
            try:
                cfg[key] = typ(v.get().strip())
            except Exception:
                self.msg.configure(text=f"“{v.get()}” isn't a valid number.", text_color=T.DANGER)
                return
        try:
            hmin = int(self.v_hmin.get().strip())
        except ValueError:
            self.msg.configure(text=f"“{self.v_hmin.get()}” isn't a valid number of minutes.", text_color=T.DANGER)
            return
        cfg["health_check_minutes"] = max(5, hmin)
        self.v_hmin.set(str(cfg["health_check_minutes"]))
        for key, v in self.health_vars.items():
            url = v.get().strip()
            if url and not url.lower().startswith(("https://", "http://")):
                self.msg.configure(text=f"“{url}” isn't a web address (it should start with https://).", text_color=T.DANGER)
                return
            cfg[key] = url
        cfg["scan_include_shared"] = bool(self.v_shared.get())
        cfg["start_page"] = self._start_opts.get(self.v_start.get(), "home")
        eng = self.v_eng.get()
        cfg["ps_engine"] = "pwsh" if eng.startswith("PowerShell 7") else ("powershell" if eng.startswith("Windows") else "auto")
        cfg["show_ps_window"] = bool(self.v_win.get())
        cfg["web_search"] = self.v_web.get()
        cfg["known_fix_mode"] = {"Recommended": "recommended", "Always ask first": "ask",
                                 "Only suggest": "suggest"}[self.v_fix.get()]
        self.app.save_config_now()
        self.msg.configure(text="Settings saved.", text_color=T.LEVEL_COLORS["ok"])

    def reset(self):
        if not W.confirm(self, "Reset settings", "Reset these settings to their defaults? Accounts, cases and the "
                         "window position are kept.", "Reset"):
            return
        keep = ("profiles", "active_profile", "window_width", "window_height", "window_x", "window_y",
                "column_widths", "last_page", "last_users", "console_height", "console_visible", "console_mode",
                "console_last_mode", "console_window", "last_location", "startup_account", "auto_connect",
                "favorites_shared", "favorites_all", "favorites_noaccount", "tool_last_run")
        for k, v in storage.DEFAULT_CONFIG.items():
            if k not in keep:
                self.app.cfg[k] = v
        self.app.save_config_now()
        for key, (v, typ) in self.vars.items():
            v.set(str(self.app.cfg.get(key)))
        self.v_shared.set(self.app.cfg["scan_include_shared"])
        self.v_splash.set(True)
        self.v_splash_style.set("Blue")
        for key, v in self.health_vars.items():
            v.set("")
        self.v_hmin.set("15")
        self.v_fix.set("Recommended")
        self.v_start.set("Home (default)")
        self.v_web.set("Bing")
        self.v_win.set(False)
        self.v_eng.set("Automatic (PowerShell 7 if installed)")
        self.app.set_appearance(self.app.cfg["appearance"])
        self.v_app.set(self.app.cfg["appearance"])
        self.msg.configure(text="Defaults restored.", text_color=T.LEVEL_COLORS["ok"])

    def _open_data(self):
        d = data_dir()
        if sys.platform == "win32":
            os.startfile(d)
        else:
            subprocess.Popen(["xdg-open", d])
