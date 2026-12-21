"""The Workbench main window."""

import os
import queue
import sys
import tkinter as tk
from datetime import datetime, timedelta

import customtkinter as ctk
from PIL import Image

from core import storage, workflows as wf
from core.engine import Engine
from core.paths import asset
from version import APP_NAME, APP_VERSION

from . import theme as T
from . import widgets as W
from .pages import PAGES, NAV, NAV_BOTTOM, LOCATION


class ConsoleWindow(W.Window):
    """The console in its own window: read-only, resizable, remembers its size and place."""

    def __init__(self, app):
        super().__init__(fg_color=T.CONSOLE_BG, show_delay=60)
        self.app = app
        self.title(f"Console \u2013 {APP_NAME}")
        try:
            sc = self._get_window_scaling() or 1.0
        except Exception:
            sc = 1.0
        g = app.cfg.get("console_window")
        sw, sh = self.winfo_screenwidth(), self.winfo_screenheight()
        if isinstance(g, list) and len(g) == 4 and g[2] >= 400 and g[3] >= 200:
            x, y, w, h = g
            x, y = max(0, min(x, sw - 200)), max(0, min(y, sh - 120))
        else:
            w, h = 980, 380
            x, y = max(0, (sw - w) // 2), max(0, sh - h - 120)
        self.geometry(f"{round(w / sc)}x{round(h / sc)}+{x}+{y}")
        self.minsize(round(420 / sc), round(180 / sc))
        bar = ctk.CTkFrame(self, fg_color="transparent")
        bar.pack(fill="x", padx=10, pady=(6, 0))
        ctk.CTkLabel(bar, text="Console \u2013 commands and results (read-only)", font=T.FONT_SMALL,
                     text_color=T.MUTED).pack(side="left")
        W.button(bar, "Clear", app.clear_console, kind="secondary", width=60, height=22).pack(side="right")
        W.button(bar, "Put back in the main window", lambda: app.set_console_mode("docked"), kind="secondary",
                 width=190, height=22).pack(side="right", padx=6)
        self.view = W.ConsoleView(self, border_width=0, corner_radius=0)
        self.view.pack(fill="both", expand=True, padx=4, pady=4)
        for rec in app.log_history[-1500:]:
            self.view.append(rec)
        app.log_views.append(self.view)
        self.protocol("WM_DELETE_WINDOW", self.close)
        self.after(200, lambda: W.bring_to_front(self))

    def save_geometry(self):
        try:
            if self.state() not in ("withdrawn", "iconic"):
                self.app.cfg["console_window"] = [self.winfo_x(), self.winfo_y(), self.winfo_width(), self.winfo_height()]
        except Exception:
            pass

    def close(self, keep_mode=False):
        self.save_geometry()
        try:
            self.app.log_views.remove(self.view)
        except ValueError:
            pass
        self.destroy()
        if not keep_mode:                 # closed with its X: hide the console (Show console brings it back here)
            self.app.console_win = None
            self.app.set_console_mode("hidden")


class NavItem(ctk.CTkFrame):
    """One sidebar entry: a fixed-width icon column (a symbol, or a section's colored bar, centered) and the label, so
    every label starts at the same place whatever the symbol's width. Takes configure(text=, height=, fg_color=)
    like the CTkButton it replaces."""

    ICON_W = 26

    def __init__(self, master, icon, text, color, command, height=31):
        super().__init__(master, fg_color="transparent", corner_radius=8, height=height)
        self.pack_propagate(False)
        self._command, self._active_color, self._hover = command, "transparent", False
        col = ctk.CTkFrame(self, fg_color="transparent", width=self.ICON_W)
        col.pack(side="left", fill="y", padx=(8, 0))
        col.pack_propagate(False)
        self.marker, self.icon = None, None
        if color:
            self.marker = ctk.CTkFrame(col, width=5, height=22, corner_radius=3, fg_color=color)
            self.marker.place(relx=0.5, rely=0.5, anchor="center")
        else:
            self.icon = ctk.CTkLabel(col, text=icon, font=T.FONT_NAV, text_color=T.TEXT, width=self.ICON_W)
            self.icon.place(relx=0.5, rely=0.5, anchor="center")
        self.lbl = ctk.CTkLabel(self, text=text, font=T.FONT_NAV, text_color=T.TEXT, anchor="w")
        self.lbl.pack(side="left", fill="x", expand=True, padx=(8, 6))
        for w in (self, col, self.lbl) + tuple(x for x in (self.marker, self.icon) if x is not None):
            w.bind("<Button-1>", lambda e: self._command(), add="+")
            w.bind("<Enter>", self._enter, add="+")
            w.bind("<Leave>", self._leave, add="+")
            try:
                w.configure(cursor="hand2")
            except Exception:
                pass

    def _enter(self, _e=None):
        if not self._hover:
            self._hover = True
            if self._active_color == "transparent":
                super().configure(fg_color=T.NAV_HOVER)

    def _leave(self, _e=None):
        def check():                       # moving onto a child also fires Leave on the parent
            try:
                x, y = self.winfo_pointerxy()
                w = self.winfo_containing(x, y)
            except Exception:
                w = None
            inside = False
            while w is not None:
                if w is self:
                    inside = True
                    break
                w = getattr(w, "master", None)
            if not inside:
                self._hover = False
                super(NavItem, self).configure(fg_color=self._active_color)
        self.after(15, check)

    def configure(self, require_redraw=False, **kw):
        if "text" in kw:
            self.lbl.configure(text=kw.pop("text"))
        if "fg_color" in kw:
            self._active_color = kw["fg_color"]
            if self._hover and self._active_color == "transparent":
                kw["fg_color"] = T.NAV_HOVER
        if kw:
            super().configure(require_redraw=require_redraw, **kw)

    def cget(self, attr):
        if attr == "text":
            return self.lbl.cget("text")
        return super().cget(attr)


class App(ctk.CTk):
    MIN_W, MIN_H = 1180, 720

    def __init__(self, demo=False, splash=None):
        self.cfg = storage.load_config()
        if demo and not self.cfg.get("profiles"):
            from core.demo import POLICY_GUID
            p = storage.new_profile(name="Contoso (demo)", admin_upn="admin@contoso.com",
                                    policy_name="Business Retention", policy_guid=POLICY_GUID,
                                    known_policies=[{"name": "Business Retention", "guid": POLICY_GUID}])
            self.cfg["profiles"] = [p]
            self.cfg["active_profile"] = p["id"]
            storage.save_config(self.cfg)
        if not self.cfg.get("appearance_chosen"):      # light until the user picks something else in Settings
            self.cfg["appearance"] = "Light"
        ctk.set_appearance_mode(self.cfg.get("appearance", "Light"))
        ctk.set_default_color_theme("blue")
        super().__init__(fg_color=T.BG)
        self.splash = splash
        if splash:                       # built hidden behind the splash screen; preload() shows it when ready
            self.withdraw()
        self.demo = demo
        self.title(f"{APP_NAME} {APP_VERSION}  \u2013  " + ("DEMO MODE" if demo else "LIVE MODE"))
        self._set_icon()
        self.engine = Engine(self.cfg, demo=demo)
        self.log_history = []
        self.log_views = []
        self.shared_users = []
        self.pages = {}
        self.current_page = None
        self._save_after = None
        self._last_policy_poll = None
        self._last_case_refresh = datetime.now()
        self.module_info = None

        W.apply_tree_style(self)
        self.engine.asker = lambda title, text, ok_text: W.confirm(self, title, text, ok_text, height=380)
        self.engine.chooser = lambda title, text, options, ok_text: W.choose(self, title, text, options, ok_text)
        self._history = []          # Back button: earlier locations (page or sub-tab keys)
        self.connecting = set()     # services being signed in to right now ("exo", "ipps", "graph", "spo")
        # Microsoft 365 service health (core/svchealth.py): last result for the active account
        self.svc_health = {"data": None, "checked": None, "error": None, "running": False, "level": "none"}
        self._build()
        self._restore_geometry()
        self.set_active_profile(self.cfg.get("active_profile") or "", initial=True)
        from core.favorites import Favorites
        self.favorites = Favorites(self, LOCATION.keys())
        from core.tasks import TaskStore
        self.tasks = TaskStore()
        self.engine.tasks = self.tasks
        self._tracked = set()
        self.show(self._start_location())
        self.after(80, self._pump)
        self.after(60_000, self._automation)
        self.after(5_000, self._health_loop)
        self.protocol("WM_DELETE_WINDOW", self._on_close)
        # Windows is signing out, restarting or shutting down (an update reboot in the night): Tk turns Windows'
        # "may I end?" message into WM_SAVE_YOURSELF. Sign out of Microsoft 365 quickly before Windows ends us.
        self.protocol("WM_SAVE_YOURSELF", self._on_windows_shutdown)
        if demo:
            self.engine.log("warn", "Workbench", "Demo mode: fictional Contoso data, no real PowerShell commands run.")
        if splash:                       # the splash screen's updates also run this window's timers: start-up work
            self._startup_waiting = True   # (sign-in, notices) waits until the window is actually on screen
        else:
            self.after(600, self._startup)

    # ------------------------------------------------------------------ setup
    def _set_icon(self):
        try:
            if sys.platform == "win32" and os.path.exists(asset("icon.ico")):
                self.iconbitmap(asset("icon.ico"))
            else:
                self._icon_img = tk.PhotoImage(file=asset("icon-64.png"))
                self.iconphoto(True, self._icon_img)
        except Exception:
            pass

    def _build(self):
        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(0, weight=1)

        # Sidebar
        sb = ctk.CTkFrame(self, fg_color=T.SIDEBAR, corner_radius=0, width=232)
        sb.grid(row=0, column=0, rowspan=2, sticky="nsw")
        sb.grid_propagate(False)
        sb.pack_propagate(False)
        head = ctk.CTkFrame(sb, fg_color="transparent")
        head.pack(fill="x", padx=16, pady=(18, 6))
        self._sb, self._sb_head, self._sb_compact = sb, head, None
        self._sb_spacers = []
        try:
            logo = ctk.CTkImage(Image.open(asset("icon-64.png")), size=(38, 38))
            ctk.CTkLabel(head, image=logo, text="").pack(side="left")
        except Exception:
            pass
        tbox = ctk.CTkFrame(head, fg_color="transparent")
        tbox.pack(side="left", padx=10)
        ctk.CTkLabel(tbox, text="Exchange Admin\nWorkbench", font=T.FONT_H3, text_color=T.TEXT,
                     justify="left").pack(anchor="w")
        ctk.CTkLabel(tbox, text=f"Version {APP_VERSION}", font=T.FONT_SMALL, text_color=T.MUTED).pack(anchor="w")
        badge = ctk.CTkLabel(tbox, text="DEMO MODE" if self.demo else "LIVE MODE", font=T.FONT_SMALL, height=18,
                             width=86, corner_radius=9, text_color="#FFFFFF",
                             fg_color="#F76B15" if self.demo else "#30A46C", cursor="hand2")
        badge.pack(anchor="w", pady=(2, 0))
        badge.bind("<Button-1>", lambda e: self.show("settings"))
        W.Tooltip(badge, "Demo mode: fictional Contoso data, nothing real changes. Switch in Settings." if self.demo
                  else "Live mode: your real tenant. Switch to Demo mode in Settings.")
        if self.demo:
            self._reset_link = ctk.CTkLabel(tbox, text="\u21ba Reset demo", font=T.FONT_SMALL, text_color="#F76B15",
                                            cursor="hand2", height=16)
            self._reset_link.pack(anchor="w", pady=(2, 0))
            self._reset_link.bind("<Button-1>", lambda e: self.reset_demo())
            W.Tooltip(self._reset_link, "Put the demo back to how it was the first time you opened it, so you can "
                      "try things again from a clean start.")

        self._sb_acct = ctk.CTkLabel(sb, text="ACCOUNT", font=T.FONT_SMALL, text_color=T.MUTED)
        self._sb_acct.pack(anchor="w", padx=18, pady=(12, 2))
        self.profile_menu = ctk.CTkOptionMenu(sb, values=["(no accounts)"], command=self._on_profile_pick,
                                              width=196, height=30, font=T.FONT_LABEL, fg_color=T.PANEL,
                                              button_color=T.PANEL_ALT, text_color=T.TEXT,
                                              button_hover_color=T.NAV_HOVER, dropdown_font=T.FONT_LABEL)
        self.profile_menu.pack(padx=18, pady=(0, 10))

        self.nav_buttons = {}
        self.nav_labels = {}
        self._sb_markers = []

        def nav_item(item, side="top"):
            key, label, icon, color = item
            b = NavItem(sb, icon, label, color, lambda k=key: self.show(k))
            b.pack(side=side, fill="x", padx=10, pady=1)
            if b.marker is not None:
                self._sb_markers.append(b.marker)
            self.nav_buttons[key] = b
            self.nav_labels[key] = label

        # Bottom group first (packed from the bottom up), with a fading divider above it.
        ctk.CTkFrame(sb, fg_color="transparent", height=8).pack(side="bottom")
        for item in reversed(NAV_BOTTOM):
            nav_item(item, side="bottom")
        self.nav_divider = W.FadeDivider(sb)
        self.nav_divider.pack(side="bottom", fill="x", padx=12, pady=(6, 6))
        for item in NAV:
            if item is None:
                sp = ctk.CTkFrame(sb, height=1, fg_color=T.BORDER)
                sp.pack(fill="x", padx=18, pady=4)
                self._sb_spacers.append(sp)
                continue
            nav_item(item)
        sb.bind("<Configure>", self._fit_sidebar, add="+")

        # Main area: page host + console in a draggable split
        self.split = tk.PanedWindow(self, orient="vertical", sashwidth=6, bd=0, sashrelief="flat",
                                    bg=T.pick(T.BORDER, W.mode()))
        self.split.grid(row=0, column=1, sticky="nsew")
        self.outer = ctk.CTkFrame(self.split, fg_color=T.BG, corner_radius=0)
        self.split.add(self.outer, stretch="always", minsize=320)
        self.backbar = ctk.CTkFrame(self.outer, fg_color="transparent", height=34)
        self.back_btn = W.button(self.backbar, "\u2039  Back", self.go_back, kind="secondary", height=26)
        self.back_btn.pack(side="left", padx=(14, 6), pady=(6, 0))
        self.host = ctk.CTkFrame(self.outer, fg_color=T.BG, corner_radius=0)
        self.host.pack(side="bottom", fill="both", expand=True)
        self.console_frame = ctk.CTkFrame(self.split, fg_color=T.CONSOLE_BG, corner_radius=0)
        bar = ctk.CTkFrame(self.console_frame, fg_color="transparent", height=26)
        bar.pack(fill="x", padx=10, pady=(4, 0))
        ctk.CTkLabel(bar, text="Console – commands and results", font=T.FONT_SMALL, text_color=T.MUTED).pack(side="left")
        W.button(bar, "Clear", self.clear_console, kind="secondary", width=60, height=22).pack(side="right")
        W.button(bar, "Open full console", lambda: self.show("console"), kind="secondary", width=120,
                 height=22).pack(side="right", padx=6)
        W.button(bar, "\u2197 Own window", lambda: self.set_console_mode("window"), kind="secondary", width=110,
                 height=22).pack(side="right")
        self.mini_console = W.ConsoleView(self.console_frame, height=160, border_width=0, corner_radius=0)
        self.mini_console.pack(fill="both", expand=True, padx=4, pady=4)
        self.log_views.append(self.mini_console)
        self._console_shown = False
        self.console_win = None
        mode = self.cfg.get("console_mode") or ("docked" if self.cfg.get("console_visible", True) else "hidden")
        self.after(300 if mode == "window" else 0, lambda m=mode: self.set_console_mode(m))

        # Status bar
        st = ctk.CTkFrame(self, fg_color=T.PANEL, corner_radius=0, height=34, border_width=0)
        st.grid(row=1, column=1, sticky="ew")
        st.grid_propagate(False)
        st.pack_propagate(False)
        self.dot_exo = W.Dot(st, 10)
        self.dot_exo.pack(side="left", padx=(14, 5))
        self.lbl_exo = ctk.CTkLabel(st, text="Exchange: not connected", font=T.FONT_SMALL, text_color=T.MUTED)
        self.lbl_exo.pack(side="left")
        self.dot_ipps = W.Dot(st, 10)
        self.dot_ipps.pack(side="left", padx=(18, 5))
        self.lbl_ipps = ctk.CTkLabel(st, text="Purview: not connected", font=T.FONT_SMALL, text_color=T.MUTED)
        self.lbl_ipps.pack(side="left")
        self.dot_graph = W.Dot(st, 10)
        self.dot_graph.pack(side="left", padx=(18, 5))
        self.lbl_graph = ctk.CTkLabel(st, text="Entra: off", font=T.FONT_SMALL, text_color=T.MUTED)
        self.lbl_graph.pack(side="left")
        self.dot_spo = W.Dot(st, 10)
        self.dot_spo.pack(side="left", padx=(18, 5))
        self.lbl_spo = ctk.CTkLabel(st, text="SharePoint: off", font=T.FONT_SMALL, text_color=T.MUTED)
        self.lbl_spo.pack(side="left")
        self.dot_health = W.Dot(st, 10)
        self.dot_health.pack(side="left", padx=(18, 5))
        self.lbl_health = ctk.CTkLabel(st, text="Service health", font=T.FONT_SMALL, text_color=T.MUTED, cursor="hand2")
        self.lbl_health.pack(side="left")
        for w in (self.dot_health, self.lbl_health):
            w.bind("<Button-1>", lambda e: self.show("svchealth"))
        self.btn_console = W.button(st, "Hide console", self.toggle_console, kind="secondary", width=100, height=24)
        self.btn_console.pack(side="right", padx=10)
        self.btn_cancel = W.button(st, "Cancel", self._cancel_clicked, kind="danger", width=70, height=24)
        self._watch = {}             # job id -> fn(done, total, text) for pages showing their own job's progress
        self._origin = {}            # job id -> the page/sub-tab it was started from (for "Open" when it finishes)
        self._job_progress = {}      # job id -> (done, total, text)
        self._toast = None
        self.progress = ctk.CTkProgressBar(st, width=110, height=8, progress_color=T.ACCENT)
        self.lbl_job = ctk.CTkLabel(st, text="Ready", font=T.FONT_SMALL, text_color=T.MUTED)
        self.lbl_job.pack(side="right", padx=8)
        self._update_console_button()
        self.refresh_connection()

    def _fit_sidebar(self, e=None):
        """On a short window (or a laptop at 125–150% scaling) the sidebar can't fit every item at full size, so the
        last ones (Tasks) were hidden behind the bottom group. Below about 880 points high, use tighter spacing."""
        try:
            scale = self._get_window_scaling() or 1.0
        except Exception:
            scale = 1.0
        h = (e.height if e else self._sb.winfo_height()) / scale
        compact = h < 880
        if compact == self._sb_compact or h < 100:
            return
        self._sb_compact = compact
        bh, pad = (25, 0) if compact else (31, 1)
        for b in self.nav_buttons.values():
            b.configure(height=bh)
            b.pack_configure(pady=pad)
        for mk in self._sb_markers:
            mk.configure(height=18 if compact else 22)
        for sp in self._sb_spacers:
            sp.pack_configure(pady=2 if compact else 4)
        self._sb_head.pack_configure(pady=(10, 2) if compact else (18, 6))
        self._sb_acct.pack_configure(pady=(4, 1) if compact else (12, 2))
        self.profile_menu.pack_configure(pady=(0, 6) if compact else (0, 10))
        self.nav_divider.pack_configure(pady=(3, 3) if compact else (6, 6))

    # --------------------------------------------------------------- geometry
    def _restore_geometry(self):
        self.update_idletasks()
        sw, sh = self.winfo_screenwidth(), self.winfo_screenheight()
        try:
            dpi = self._get_window_scaling() or 1.0
        except Exception:
            dpi = 1.0
        dw = max(self.MIN_W, min(int(sw * 0.78), 1560))
        dh = max(self.MIN_H, min(int(sh * 0.80), 920))
        w, h = self.cfg.get("window_width"), self.cfg.get("window_height")
        if not (w and h and w >= self.MIN_W and h >= self.MIN_H):
            w, h = dw, dh
        w, h = min(w, max(self.MIN_W, sw)), min(h, max(self.MIN_H, sh))
        x, y = self.cfg.get("window_x"), self.cfg.get("window_y")
        if x is not None and y is not None:
            x = max(0, min(int(x), max(0, sw - w)))
            y = max(0, min(int(y), max(0, sh - h)))
        else:
            x, y = (sw - w) // 2, max(0, (sh - h) // 2 - 20)
        # CTk multiplies width/height (not x/y) by the DPI ratio again, so divide first.
        self.geometry(f"{max(1, round(w / dpi))}x{max(1, round(h / dpi))}+{x}+{y}")
        self.minsize(max(1, round(self.MIN_W / dpi)), max(1, round(self.MIN_H / dpi)))

    def _capture_geometry(self):
        try:
            if self.state() not in ("withdrawn", "iconic"):
                self.cfg.update(window_width=self.winfo_width(), window_height=self.winfo_height(),
                                window_x=self.winfo_x(), window_y=self.winfo_y())
        except Exception:
            pass
        try:
            if self._console_shown:
                total = self.split.winfo_height()
                sash = self.split.sash_coord(0)[1]
                if total > 100:
                    self.cfg["console_height"] = max(90, total - sash)
        except Exception:
            pass

    def report_callback_exception(self, exc, val, tb):
        """Errors in button clicks and timers: keep a record in the logs folder (an exe has no console to show
        them), and still print them when there is one."""
        import traceback
        text = "".join(traceback.format_exception(exc, val, tb))
        try:
            from core.paths import logs_dir
            with open(os.path.join(logs_dir(), "errors.log"), "a", encoding="utf-8") as f:
                f.write(f"--- {datetime.now():%Y-%m-%d %H:%M:%S}\n{text}\n")
        except Exception:
            pass
        try:
            sys.stderr.write(text)
        except Exception:
            pass

    def _on_close(self):
        """The window's X. If anything in the normal close fails, close anyway rather than leave the X dead."""
        try:
            self._on_close_inner()
        except Exception:
            self.report_callback_exception(*sys.exc_info())
            for sess in self.engine.all_sessions():   # end the PowerShell processes so none are left behind
                try:
                    sess.stop()
                except Exception:
                    pass
            self.destroy()

    def _on_windows_shutdown(self):
        """Windows is restarting, shutting down or signing out. There's no time for the closing window: save
        settings, mark anything running here as interrupted, and sign every session out at the same time, waiting
        at most about 4 seconds in all (Windows gives apps only a few seconds before ending them). Anything that
        doesn't finish is ended with its PowerShell process, which is harmless: Microsoft's sign-in tokens simply
        expire. Work already handed to Microsoft (a purge, a compliance search) carries on there and Tasks checks it
        next time."""
        if getattr(self, "_shutdown_done", False):
            return
        self._shutdown_done = self._closing = True
        import threading
        import time as _time
        reason = self._block_shutdown("Signing out of Microsoft 365\u2026")
        try:
            self._capture_geometry()
            if self.current_page:
                self.cfg["last_page"] = self.current_page
                self.cfg["last_location"] = self.location()
            self.tasks.closing("when Windows restarted or shut down")
            storage.save_config(self.cfg)
        except Exception:
            pass
        try:
            self.engine.cancel()
        except Exception:
            pass

        def close(s):
            try:
                lock = getattr(s, "_run_lock", None)
                if s.connected and s.alive and (lock is None or lock.acquire(timeout=0.5)):
                    if lock is not None:
                        lock.release()
                    s.run(self.SIGN_OUT.get(s.name, "exit"), quiet=True, timeout=3)
            except Exception:
                pass
            try:
                s.stop()
            except Exception:
                pass
        threads = [threading.Thread(target=close, args=(s,), daemon=True)
                   for s in self.engine.all_sessions() if s.alive]
        for t in threads:
            t.start()
        end = _time.time() + 4.0
        for t in threads:
            t.join(max(0.0, end - _time.time()))
        try:
            from core.paths import logs_dir
            with open(os.path.join(logs_dir(), "shutdown.log"), "a", encoding="utf-8") as f:
                f.write(f"{datetime.now():%Y-%m-%d %H:%M:%S}  Windows restart/shutdown: signed out "
                        f"{sum(1 for t in threads if not t.is_alive())} of {len(threads)} session(s) in time.\n")
        except Exception:
            pass
        if reason:
            self._unblock_shutdown()

    def _block_shutdown(self, text):
        """Show `text` next to the Workbench on Windows' "closing apps" screen while we sign out."""
        if sys.platform != "win32":
            return False
        try:
            import ctypes
            hwnd = ctypes.windll.user32.GetParent(self.winfo_id()) or self.winfo_id()
            return bool(ctypes.windll.user32.ShutdownBlockReasonCreate(hwnd, ctypes.c_wchar_p(text)))
        except Exception:
            return False

    def _unblock_shutdown(self):
        try:
            import ctypes
            hwnd = ctypes.windll.user32.GetParent(self.winfo_id()) or self.winfo_id()
            ctypes.windll.user32.ShutdownBlockReasonDestroy(hwnd)
        except Exception:
            pass

    def _on_close_inner(self):
        if getattr(self, "_closing", False):      # already closing: the closing window says what's happening
            if hasattr(self, "_closing_win") and self._closing_win.winfo_exists():
                self._closing_win.deiconify()
                self._closing_win.lift()
            return
        if not self._confirm_exit():
            return
        self._closing = True
        self._capture_geometry()
        if self.current_page:
            self.cfg["last_page"] = self.current_page
            self.cfg["last_location"] = self.location()
        self.tasks.closing()
        if self.console_win is not None:
            self.console_win.save_geometry()
        try:
            storage.save_config(self.cfg)
        except Exception:
            pass
        self.engine.cancel()
        self._sign_out_sessions(on_finished=self._finish_close)

    def _finish_close(self):
        cmd = getattr(self, "_restart_cmd", None)
        if cmd:                                   # switching Live/Demo: start the new copy (it waits for this one)
            import subprocess
            try:
                flags = 0x00000008 | 0x00000200 if sys.platform == "win32" else 0   # DETACHED_PROCESS | NEW_PROCESS_GROUP
                subprocess.Popen(cmd, creationflags=flags, close_fds=True, cwd=os.path.dirname(cmd[-2]) if len(cmd) > 2 else None)
            except Exception as e:
                self.engine.log("err", "Workbench", f"Couldn't restart: {e}")
        self.destroy()

    def reset_demo(self):
        """Demo only: start over with a clean Contoso tenant. Restarts the Workbench; the Demo folder is emptied at
        the next start (core/paths.apply_demo_reset) so nothing being saved on the way out can bring old data back."""
        from core import paths
        if not self.demo:
            return
        if not W.confirm(self, "Reset the demo?",
                         "This puts the demo back to how it was the first time you opened it:\n\n"
                         "\u2022 the Contoso tenant (mailboxes, users, groups, sites and settings you changed)\n"
                         "\u2022 Purge Wizard cases, Tasks, Favorites, snapshots, saved reports and the demo's logs\n"
                         "\u2022 the demo account and its settings\n\n"
                         "Kept: appearance, splash screen, console and window settings. Live mode isn't touched.\n\n"
                         "The Workbench closes and opens again.", "Reset and restart", height=380):
            return
        paths.request_demo_reset()
        if getattr(sys, "frozen", False):
            self._restart_cmd = [sys.executable, "--restart"]
        else:
            self._restart_cmd = [sys.executable, os.path.abspath(sys.argv[0]), "--restart"]
        self._on_close()
        if not getattr(self, "_closing", False):  # exit was canceled: no reset
            self._restart_cmd = None
            try:
                os.remove(os.path.join(paths.root_dir(), paths._RESET_FLAG))
            except Exception:
                pass

    def reset_live(self):
        """Live only: Settings › Reset everything. Restarts; the Live files are deleted at the next start
        (core/paths.apply_live_reset) so nothing being saved on the way out can bring them back."""
        from core import paths
        if self.demo:
            return
        n = len(self.profiles())
        if not W.confirm(self, "Reset everything?",
                         "This puts the Workbench back to how it was when first installed. It deletes:\n\n"
                         f"\u2022 every saved account and sign-in ({n} account{'s' if n != 1 else ''}), including saved passwords\n"
                         "\u2022 Favorites and all your settings\n"
                         "\u2022 Purge Wizard cases, Tasks, saved reports and logs\n\n"
                         "Kept: appearance, splash screen, console and window settings, and the demo. Nothing in any "
                         "tenant is changed. Export anything you want to keep first.\n\n"
                         "The Workbench closes and opens again.", "Reset everything", kind="danger",
                         typed_word="RESET", aware_text="I understand this can't be undone.", height=470):
            return
        paths.request_live_reset()
        if not self.restart_app():               # exit was canceled (a purge being monitored, say): no reset
            paths.cancel_live_reset()

    def restart_app(self):
        """Close (saving everything, as usual) and start again. False if closing was canceled."""
        if getattr(sys, "frozen", False):
            self._restart_cmd = [sys.executable, "--restart"]
        else:
            self._restart_cmd = [sys.executable, os.path.abspath(sys.argv[0]), "--restart"]
        self._on_close()
        if not getattr(self, "_closing", False):
            self._restart_cmd = None
            return False
        return True

    def switch_mode(self, mode):
        """Live <-> Demo. They keep separate accounts, cases and settings, so it restarts the Workbench."""
        from core import paths
        if (mode == "demo") == self.demo:
            return
        text = ("Demo mode uses a fictional company (Contoso). Nothing connects to Microsoft and nothing real changes. "
                if mode == "demo" else "Live mode works on your real tenant with your saved accounts. ")
        if not W.confirm(self, f"Switch to {'Demo' if mode == 'demo' else 'Live'} mode?",
                         text + "\n\nThe Workbench closes and opens again in that mode (it remembers the choice). "
                         "Live and Demo keep separate accounts, cases, tasks and settings.", "Switch and restart"):
            return
        paths.save_mode(mode)
        if getattr(sys, "frozen", False):
            self._restart_cmd = [sys.executable, "--restart"]
        else:
            main = os.path.abspath(sys.argv[0])
            self._restart_cmd = [sys.executable, main, "--restart"]
        self._on_close()
        if not getattr(self, "_closing", False):  # exit was canceled: stay as we are
            self._restart_cmd = None
            paths.save_mode("demo" if self.demo else "live")

    SIGN_OUT = {"Exchange": "Disconnect-ExchangeOnline -Confirm:$false -ErrorAction SilentlyContinue",
                "Purview": "Disconnect-ExchangeOnline -Confirm:$false -ErrorAction SilentlyContinue",
                "Entra": "Disconnect-MgGraph -ErrorAction SilentlyContinue | Out-Null",
                "SharePoint": "Disconnect-SPOService -ErrorAction SilentlyContinue"}
    SESSION_LABELS = {"Exchange": "Exchange Online", "Purview": "Purview", "Entra": "Entra ID", "SharePoint": "SharePoint"}

    def _sign_out_sessions(self, on_finished, wait=10):
        """Close every PowerShell session properly, then call on_finished. Each session signs out first
        (Disconnect-ExchangeOnline also removes the temporary module it created) and then ends; one still busy
        with a command is ended. A window says what's happening, and the app exits by itself when it's done."""
        import threading
        sessions = [s for s in self.engine.all_sessions() if s.alive]
        if not sessions:
            on_finished()
            return
        state = {s.name: "Signing out\u2026" if s.connected else "Closing\u2026" for s in sessions}

        def close(s):
            signed_out = False
            try:
                lock = getattr(s, "_run_lock", None)
                if s.connected and s.alive and (lock is None or lock.acquire(timeout=1)):
                    if lock is not None:
                        lock.release()
                    s.run(self.SIGN_OUT.get(s.name, "exit"), quiet=True, timeout=wait)
                    signed_out = True
                elif s.connected:
                    state[s.name] = "Busy: ending it\u2026"
            except Exception:
                pass
            if signed_out:
                state[s.name] = "Signed out, closing\u2026"
            try:
                s.stop()
            except Exception:
                pass
            state[s.name] = "\u2713 Signed out and closed" if signed_out else "\u2713 Closed"

        # The "please wait" window
        d = W.Window(self, fg_color=T.PANEL, show_delay=40, after_show=lambda: _grab_closing())
        self._closing_win = d
        d.title("Closing the Workbench")
        d.resizable(False, False)
        d.transient(self)
        d.protocol("WM_DELETE_WINDOW", lambda: None)
        try:
            sc = d._get_window_scaling() or 1.0
        except Exception:
            sc = 1.0
        w, h = 520, 300 + 30 * len(sessions)
        x = self.winfo_rootx() + max(0, (self.winfo_width() - w) // 2)
        y = self.winfo_rooty() + max(0, (self.winfo_height() - h) // 3)
        d.geometry(f"{round(w / sc)}x{round(h / sc)}+{x}+{y}")
        ctk.CTkLabel(d, text="Closing the Workbench\u2026", font=T.FONT_H2, text_color=T.TEXT).pack(anchor="w", padx=22, pady=(18, 4))
        ctk.CTkLabel(d, text="Please wait while the Workbench signs out of Microsoft 365 and closes its PowerShell "
                     "sessions properly. It will exit by itself as soon as they're closed (usually a few seconds).",
                     font=T.FONT_LABEL, text_color=T.TEXT, wraplength=460, justify="left",
                     anchor="w").pack(anchor="w", fill="x", padx=22)
        bar = ctk.CTkProgressBar(d, mode="indeterminate", height=8, progress_color=T.ACCENT)
        bar.pack(fill="x", padx=22, pady=(12, 8))
        bar.start()
        lines = {}
        for s in sessions:
            row = ctk.CTkFrame(d, fg_color="transparent")
            row.pack(fill="x", padx=22, pady=1)
            ctk.CTkLabel(row, text=self.SESSION_LABELS.get(s.name, s.name), font=T.FONT_LABEL, text_color=T.TEXT,
                         width=130, anchor="w").pack(side="left")
            lines[s.name] = ctk.CTkLabel(row, text=state[s.name], font=T.FONT_LABEL, text_color=T.MUTED, anchor="w")
            lines[s.name].pack(side="left")
        foot = ctk.CTkFrame(d, fg_color="transparent")
        foot.pack(fill="x", padx=22, pady=(10, 14))
        slow_note = ctk.CTkLabel(foot, text="", font=T.FONT_SMALL, text_color=T.MUTED, wraplength=350,
                                 justify="left", anchor="w")
        force = W.button(foot, "Exit now", lambda: finish(), kind="secondary", width=90, height=26)
        def _grab_closing():
            try:
                d.lift()
                d.grab_set()
            except Exception:
                pass
        W.bring_to_front(d)

        threads = [threading.Thread(target=close, args=(s,), daemon=True) for s in sessions]
        for t in threads:
            t.start()
        import time as _t
        t0 = _t.time()
        done = {"v": False}

        def finish():
            if done["v"]:
                return
            done["v"] = True
            for s in sessions:                   # anything still open (Exit now / took too long): end it
                p = getattr(s, "proc", None)
                if p is not None and p.poll() is None:
                    try:
                        p.kill()
                    except Exception:
                        pass
            try:
                bar.stop()
                d.destroy()
            except Exception:
                pass
            on_finished()

        def poll():
            if done["v"]:
                return
            for name, lbl in lines.items():
                try:
                    lbl.configure(text=state[name], text_color=T.LEVEL_COLORS["ok"] if state[name].startswith("\u2713") else T.MUTED)
                except Exception:
                    pass
            took = _t.time() - t0
            if took > 6:
                if not force.winfo_ismapped():
                    force.pack(side="right", anchor="n")
                    slow_note.pack(side="left", fill="x", expand=True)
                left = max(1, int(wait + 10 - took + 0.99))
                slow_note.configure(text="This is taking longer than usual. You can keep waiting so everything closes "
                                    "properly, or click Exit now to close right away. Otherwise the Workbench exits on "
                                    f"its own in {left} second{'s' if left != 1 else ''}.")
            if not any(t.is_alive() for t in threads):
                self.after(500, finish)          # let the last \u2713 show for a moment
            elif took > wait + 10:
                finish()
            else:
                self.after(150, poll)
        poll()

    def _confirm_exit(self):
        """Warn before closing while something runs here, or Microsoft is still working on something we track."""
        try:
            cases = self.engine.cases.open_cases() if self.engine.cases else []
        except Exception:
            cases = []
        purging = [c for c in cases if c.get("stage") == "purging"]
        waiting = [c for c in cases if c.get("stage") == "excluded"]
        cloud = self.tasks.open_cloud((self.profile or {}).get("id"))
        jobs = self.engine.jobs_running()
        queued = list(self.engine.queued)
        if not (purging or waiting or jobs or queued or cloud):
            return True
        parts = []
        if jobs or queued:
            lines = []
            for j in jobs:
                d, t, x = self._job_progress.get(j.id, (0, 0, ""))
                lines.append(f"   \u2013 {j.name}" + (f" ({d} of {t})" if t else ""))
            lines += [f"   \u2013 {j.name} (waiting)" for j in queued]
            parts.append("\u2022 Running on this PC, stops if you exit:\n" + "\n".join(lines) +
                         "\n   These run in the Workbench's own PowerShell, so closing ends them. Anything already "
                         "changed stays changed; Tasks shows where each one stopped so you can run it again.")
        cloud_lines = [f"   \u2013 {c['name']}" for c in cloud]
        if purging:
            cloud_lines.append(f"   \u2013 Purging {len(purging)} user(s) in the Purge Wizard ("
                               + ", ".join(c["user"] for c in purging[:3]) + ("\u2026" if len(purging) > 3 else "") + ")")
        if waiting:
            cloud_lines.append(f"   \u2013 Retention policy deploying for {len(waiting)} user(s)")
        if cloud_lines:
            parts.append("\u2022 Microsoft keeps doing these after you exit:\n" + "\n".join(cloud_lines) +
                         "\n   Next time you open the Workbench, Tasks and the Purge Wizard check them and show the result.")
        r = W.two_choice(self, "Exit the Workbench?", "\n\n".join(parts), "Keep the app open", "Exit anyway")
        return r == 2

    def save_config_soon(self):
        if self._save_after:
            self.after_cancel(self._save_after)
        self._save_after = self.after(600, self.save_config_now)

    def save_config_now(self):
        self._save_after = None
        try:
            storage.save_config(self.cfg)
        except Exception as e:
            self.engine.log("err", "Workbench", f"Couldn't save settings: {e}")

    # ------------------------------------------------------------------ pages
    def location(self):
        """Where the user is now: a page key, or the sub-tab key inside a section."""
        cur = self.current_page
        p = self.pages.get(cur) if cur else None
        if p is not None and getattr(p, "current", None) and cur in ("checks", "changes", "advanced", "tenant",
                                                                     "m365", "entra", "teams", "sharepoint", "reports"):
            return p.current
        return cur

    def location_title(self, key):
        from .pages.category import ITEMS
        for k, label, *_ in [n for n in NAV + NAV_BOTTOM if n]:
            if k == key:
                return label
        for lst in ITEMS.values():
            for k, title, *_ in lst:
                if k == key:
                    return title
        return "previous page"

    def show(self, key, _back=False):
        before = self.location()
        self._show(key)
        after = self.location()
        if not _back and before and before != after:
            self._history = [h for h in self._history if h != before][-29:] + [before]
        self._update_back()

    def go_back(self):
        while self._history:
            key = self._history.pop()
            if key != self.location():
                self.show(key, _back=True)
                return
        self._update_back()

    def _update_back(self):
        if self._history:
            self.back_btn.configure(text="\u2039  Back to " + self.location_title(self._history[-1]))
            if not self.backbar.winfo_ismapped():
                self.backbar.pack(side="top", fill="x", before=self.host)
        elif self.backbar.winfo_ismapped():
            self.backbar.pack_forget()

    def _show(self, key):
        if key in LOCATION:                       # a sub-tab: open its section, then the sub-tab
            cat = LOCATION[key]
            self._show(cat)
            self.pages[cat].select(key)
            return
        if key not in PAGES:
            key = "home"
        if self.current_page and self.current_page in self.pages:
            self.pages[self.current_page].pack_forget()
        if key not in self.pages:
            self.pages[key] = PAGES[key](self.host, self)
        page = self.pages[key]
        page.pack(fill="both", expand=True)
        self.current_page = key
        self.cfg["last_page"] = key
        for k, b in self.nav_buttons.items():
            b.configure(fg_color=T.NAV_ACTIVE if k == key else "transparent")
        if hasattr(page, "on_show"):
            page.on_show()

    def page(self, key):
        if key in LOCATION:
            return self.page(LOCATION[key]).sub(key)
        if key not in self.pages:
            self.pages[key] = PAGES[key](self.host, self)
        return self.pages[key]

    def existing(self, key):
        """The page if it has been created already, else None (doesn't create it)."""
        if key in LOCATION:
            cat = self.pages.get(LOCATION[key])
            return cat.subs.get(key) if cat else None
        return self.pages.get(key)

    def send_users(self, key, users):
        """Hand a list of users to another page (Archive Fix, Purge Wizard, ...)."""
        self.shared_users = list(users)
        p = self.page(key)
        if hasattr(p, "receive_users"):
            p.receive_users(list(users))
        self.show(key)

    # ---------------------------------------------------------------- console
    def set_console_visible(self, vis):
        if vis and not self._console_shown:
            self.split.add(self.console_frame, minsize=90)
            self._console_shown = True
            self.after(50, self._place_sash)
        elif not vis and self._console_shown:
            self._capture_geometry()
            self.split.forget(self.console_frame)
            self._console_shown = False
        self.cfg["console_visible"] = vis
        self._update_console_button()

    def _place_sash(self):
        try:
            self.update_idletasks()
            total = self.split.winfo_height()
            hgt = int(self.cfg.get("console_height") or 210)
            if total > 200:
                self.split.sash_place(0, 0, max(200, total - hgt))
        except Exception:
            pass

    def toggle_console(self):
        mode = self.cfg.get("console_mode") or "docked"
        if mode == "hidden":
            self.set_console_mode(self.cfg.get("console_last_mode") or "docked")
        else:
            self.set_console_mode("hidden")

    def set_console_mode(self, mode):
        """docked: under the pages (drag the divider to resize) | window: its own resizable window | hidden."""
        if mode not in ("docked", "window", "hidden"):
            mode = "docked"
        self.set_console_visible(mode == "docked")
        if mode == "window":
            if self.console_win is None or not self.console_win.winfo_exists():
                self.console_win = ConsoleWindow(self)
            else:
                W.bring_to_front(self.console_win)
        elif self.console_win is not None:
            try:
                self.console_win.close(keep_mode=True)
            except Exception:
                pass
            self.console_win = None
        self.cfg["console_mode"] = mode
        if mode != "hidden":
            self.cfg["console_last_mode"] = mode
        self._update_console_button()
        self.save_config_soon()

    def _update_console_button(self):
        if hasattr(self, "btn_console"):
            self.btn_console.configure(text="Show console" if (self.cfg.get("console_mode") == "hidden"
                                                               or not (self._console_shown or self.console_win))
                                       else "Hide console")

    def clear_console(self):
        self.log_history.clear()
        for v in self.log_views:
            v.clear()

    # -------------------------------------------------------- event pump (UI)
    def _pump(self):
        try:
            for _ in range(400):
                kind, data = self.engine.events.get_nowait()
                if kind == "log":
                    self.log_history.append(data)
                    if len(self.log_history) > 5000:
                        del self.log_history[:1000]
                    for v in list(self.log_views):
                        try:
                            v.append(data)
                        except Exception:
                            pass
                elif kind == "call":
                    fn, args, kw = data
                    try:
                        fn(*args, **kw)
                    except Exception as e:
                        self.engine.log("err", "Workbench", f"UI update failed: {e}")
                elif kind == "progress":
                    self._progress(*data)
                elif kind == "status":
                    self.lbl_job.configure(text=data)
                elif kind == "job":
                    self._job(*data)
                elif kind in ("conn", "queue"):
                    self.refresh_connection()
        except queue.Empty:
            pass
        self.after(80, self._pump)

    def _job(self, phase, name, jid=None, err=None, took=None):
        if phase == "start":
            self._job_progress[jid] = (0, 0, "")
            if jid in self._tracked:
                job = self.engine.running.get(jid)
                self.tasks.started(jid, name, (self.profile or {}).get("id"), self._origin.get(jid),
                                   job.lane if job else "exo")
            if not self.btn_cancel.winfo_ismapped():
                self.btn_cancel.pack(side="right", padx=4, before=self.lbl_job)
                self.progress.pack(side="right", padx=6, before=self.lbl_job)
                self.progress.configure(mode="indeterminate")
                self.progress.start()
            if not getattr(self, "_ticking", False):
                self._ticking = True
                self.after(1000, self._tick_jobs)
        else:
            self._job_progress.pop(jid, None)
            self._watch.pop(jid, None)
            if jid in self._tracked:
                self._tracked.discard(jid)
                self.tasks.ended(jid, err, f"Finished in {self.elapsed(took or 0)}." if err is None else "")
            if not self.engine.running and not self.engine.queued:
                self.progress.stop()
                self.progress.pack_forget()
                self.btn_cancel.pack_forget()
                self.lbl_job.configure(text="Ready", text_color=T.MUTED)
            # A long job that finished: say so, wherever the user is now (they may have gone elsewhere).
            origin = self._origin.pop(jid, None)
            if took and took >= 20 and err != "Canceled." and origin and self.location() != origin:
                self.notify(f"\u2713 {name} finished" if not err else f"\u2715 {name} didn't finish", origin)
        self._status_text()
        for p in self.pages.values():
            if hasattr(p, "on_busy"):
                p.on_busy(self.engine.busy)

    @staticmethod
    def elapsed(seconds):
        s = int(seconds)
        return f"{s // 3600}:{s % 3600 // 60:02d}:{s % 60:02d}" if s >= 3600 else f"{s // 60}:{s % 60:02d}"

    def _status_text(self):
        """Status bar: what's running, how far along and for how long."""
        jobs = self.engine.jobs_running()
        try:
            n = len(jobs) + len(self.engine.queued) + len(self.tasks.open_cloud((self.profile or {}).get("id")))
            b = self.nav_buttons.get("tasks")
            if b:
                b.configure(text=self.nav_labels["tasks"] + (f"  ({n})" if n else ""))
        except Exception:
            pass
        if not jobs:
            if self.engine.queued:
                self.lbl_job.configure(text=f"{len(self.engine.queued)} waiting", text_color=T.TEXT)
            return
        j = jobs[0]
        done, total, text = self._job_progress.get(j.id, (0, 0, ""))
        import time as _t
        took = self.elapsed(_t.time() - (j.started or _t.time()))
        bits = [j.name if len(jobs) == 1 else f"{len(jobs)} tasks running"]
        if total:
            bits.append(f"{done} of {total}")
        elif done:
            bits.append(f"{done} loaded")
        elif text:
            bits.append(text)
        bits.append(took)
        if self.engine.queued:
            bits.append(f"{len(self.engine.queued)} waiting")
        t = " \u00b7 ".join(bits)
        if len(t) > 40:                      # the status bar is shared with the connection lights: shorten the name
            name = bits[0]
            rest = " \u00b7 ".join(bits[1:])
            name = name[:max(8, 38 - len(rest))].rstrip() + "\u2026"
            t = name + " \u00b7 " + rest
        self.lbl_job.configure(text=t, text_color=T.TEXT)
        if total and len(jobs) == 1:
            if self.progress.cget("mode") != "determinate":
                self.progress.stop()
                self.progress.configure(mode="determinate")
            self.progress.set(min(1, done / total))
        elif self.progress.cget("mode") != "indeterminate":
            self.progress.configure(mode="indeterminate")
            self.progress.start()

    def _tick_jobs(self):
        if not self.engine.running:
            self._ticking = False
            return
        self._status_text()
        for jid, fn in list(self._watch.items()):
            try:
                fn(*self._job_progress.get(jid, (0, 0, "")))
            except Exception:
                pass
        self.after(1000, self._tick_jobs)

    def _progress(self, done, total, text, jid=None):
        if jid is None:
            jobs = self.engine.jobs_running()
            jid = jobs[0].id if jobs else None
        if jid is None:
            return
        if not (done or total or text):
            return
        self._job_progress[jid] = (done, total, text)
        if jid in self._tracked:
            self.tasks.progress(jid, (f"{done} of {total}" if total else f"{done} loaded") + (f" ({text})" if text else ""))
        self._status_text()
        fn = self._watch.get(jid)
        if fn:
            try:
                fn(done, total, text)
            except Exception:
                pass

    def _cancel_clicked(self):
        jobs = self.engine.jobs_running()
        if len(jobs) > 1:
            pick = W.choose(self, "Cancel", "More than one task is running. Which one should stop?",
                            [j.name for j in jobs] + ["All of them"], "Cancel it")
            if not pick:
                return
            if pick != "All of them":
                self.engine.cancel(next(j.id for j in jobs if j.name == pick))
                return
        self.engine.cancel()

    def notify(self, text, open_key=None, seconds=12, open_text="Open"):
        """A small note at the bottom right (e.g. a long report finished while you were elsewhere)."""
        if self._toast is not None:
            try:
                self._toast.destroy()
            except Exception:
                pass
        if open_key and self.location() == open_key:
            open_key = None          # already looking at it
        f = ctk.CTkFrame(self, fg_color=T.PANEL_ALT, corner_radius=10, border_width=1, border_color=T.ACCENT)
        ctk.CTkLabel(f, text=text, font=T.FONT_LABEL, text_color=T.TEXT).pack(side="left", padx=(14, 8), pady=10)
        if open_key:
            W.button(f, open_text, lambda: (self.show(open_key), f.destroy()), width=70, height=26).pack(side="left", padx=4)
        W.button(f, "\u2715", f.destroy, kind="secondary", width=30, height=26).pack(side="left", padx=(2, 10))
        f.place(relx=1.0, rely=1.0, x=-16, y=-46, anchor="se")
        f.lift()
        self._toast = f
        self.after(seconds * 1000, lambda: f.winfo_exists() and f.destroy())

    def refresh_connection(self):
        e = self.engine
        bg = T.pick(T.PANEL, W.mode())
        if e.exo.connected:
            self.dot_exo.set(T.LEVEL_COLORS["ok"], bg)
            self.lbl_exo.configure(text=f"Exchange: {e.exo.identity}", text_color=T.TEXT)
        else:
            self.dot_exo.set("#8C95A8", bg)
            self.lbl_exo.configure(text="Exchange: not connected", text_color=T.MUTED)
        if e.ipps.connected:
            self.dot_ipps.set(T.LEVEL_COLORS["ok"], bg)
            self.lbl_ipps.configure(text="Purview: connected", text_color=T.TEXT)
        else:
            self.dot_ipps.set("#8C95A8", bg)
            self.lbl_ipps.configure(text="Purview: not connected", text_color=T.MUTED)
        for dot, lbl, sess, name in ((self.dot_graph, self.lbl_graph, e.graph, "Entra"),
                                     (self.dot_spo, self.lbl_spo, e.spo, "SharePoint")):
            if sess.connected:
                dot.set(T.LEVEL_COLORS["ok"], bg)
                lbl.configure(text=f"{name}: connected", text_color=T.TEXT)
            else:
                dot.set("#8C95A8", bg)
                lbl.configure(text=f"{name}: off", text_color=T.MUTED)
        self._paint_health()
        if e.graph.connected and not self.svc_health["checked"] and not self.svc_health["running"]:
            self.after(1500, self._health_loop_once)
        for p in self.pages.values():
            if hasattr(p, "on_connection"):
                p.on_connection()

    # ----------------------------------------------------------------- profiles
    @property
    def profile(self):
        return self.engine.profile

    def profiles(self):
        return self.cfg.get("profiles") or []

    def profile_label(self, p):
        return p.get("name") or p.get("tenant_name") or p.get("admin_upn") or "Unnamed account"

    def refresh_profile_menu(self):
        ps = self.profiles()
        labels = [self.profile_label(p) for p in ps] or ["(no accounts)"]
        self.profile_menu.configure(values=labels + ["Manage accounts…"])
        cur = self.profile
        self.profile_menu.set(self.profile_label(cur) if cur else labels[0])

    def _on_profile_pick(self, label):
        if label == "Manage accounts…":
            self.refresh_profile_menu()
            self.show("connect")
            return
        for p in self.profiles():
            if self.profile_label(p) == label:
                if self.profile and p["id"] == self.profile["id"]:
                    return
                if any(s.connected for s in self.engine.all_sessions()):
                    if not W.confirm(self, "Switch account",
                                     f"Switching to {label} signs out of the current tenant. Continue?"):
                        self.refresh_profile_menu()
                        return
                self.set_active_profile(p["id"])
                return

    def set_active_profile(self, pid, initial=False):
        prof = next((p for p in self.profiles() if p["id"] == pid), None)
        if prof is None and self.profiles():
            prof = self.profiles()[0]
        if not initial:
            self.engine.reset_sessions()
        self.engine.profile = prof
        self.svc_health.update(data=None, checked=None, error=None, level="none")
        self.engine.cases = storage.CaseStore(prof["id"] if prof else "none")
        if self.demo:                        # saved demo cases carry on in this run's demo tenant
            try:
                from core import demo as _demo
                _demo.adopt_cases(self.engine.cases.open_cases())
            except Exception:
                pass
        self.cfg["active_profile"] = prof["id"] if prof else ""
        self.save_config_soon()
        self.refresh_profile_menu()
        self.refresh_connection()
        for p in self.pages.values():
            if hasattr(p, "on_profile"):
                p.on_profile()
        if hasattr(self, "favorites"):
            self.favorites_changed()

    def update_profile(self, prof):
        ps = self.profiles()
        for i, p in enumerate(ps):
            if p["id"] == prof["id"]:
                ps[i] = prof
                break
        else:
            ps.append(prof)
        self.cfg["profiles"] = ps
        if self.engine.profile and self.engine.profile["id"] == prof["id"]:
            self.engine.profile = prof
        self.save_config_now()
        self.refresh_profile_menu()

    # --------------------------------------------------------------- actions
    def run_job(self, name, fn, *args, on_done=None, on_error=None, need="exo", on_progress=None, **kw):
        """Submit a job; need='exo'|'ipps'|'both'|'graph'|'spo'|None says which sign-in it needs. If that isn't
        connected yet, offer to sign in, and run the job by itself once signed in."""
        e = self.engine
        required = {"exo": ["exo"], "both": ["exo", "ipps"], "ipps": ["exo", "ipps"],
                    "graph": ["graph"], "spo": ["spo"]}.get(need, [])
        missing = [s for s in required if not e.session(s).connected]
        if missing:
            if not self.profile:
                W.message(self, "No account", "Add your admin account first (Accounts & Connect).", "warn")
                self.show("connect")
                return False
            why = {"exo": "Exchange Online", "ipps": "Purview (Security & Compliance): email searches, retention, the Purge Wizard",
                   "graph": "Entra ID (Microsoft Graph): users, passwords, licenses, groups",
                   "spo": "SharePoint Online admin: sites and OneDrive (needs SharePoint or Global Administrator)"}
            names = " and ".join(wf.SERVICE_NAMES[s] for s in missing)
            text = (f"{name} needs a sign-in you haven't done yet:\n\n" + "\n".join(f"\u2022 {why[s]}" for s in missing)
                    + "\n\nSign in now? A Microsoft sign-in opens (the first Entra ID sign-in also asks you to accept "
                      "the permissions). When it's done, this runs by itself.")
            if W.confirm(self, f"Sign in to {names}?", text, "Sign in and continue"):
                retry = lambda: self.run_job(name, fn, *args, on_done=on_done, on_error=on_error, need=need,
                                             on_progress=on_progress, **kw)
                self.connect_all(missing, title=f"Sign in to {names}", then=retry)
            return False

        def err(msg):
            self.refresh_connection()   # a stuck command closes its session (psworker._abandon): show it signed out
            if msg == "Timed out waiting for PowerShell.":
                msg += ("\n\nThe command never came back, so that PowerShell session was closed to free it up. "
                        "Sign in again before running more there. If it keeps happening, the Console shows the last "
                        "command sent.")
            if msg != "Canceled.":
                W.message(self, f"{name} didn't finish", msg, "error")
            if on_error:
                on_error(msg)
        job = e.submit(name, fn, *args, on_done=on_done, on_error=err, lane=need, **kw)
        if on_progress:
            self._watch[job.id] = on_progress
        self._origin[job.id] = self.location()
        self._tracked.add(job.id)
        return job

    def connect_also(self):
        """Which extra services Sign in (and sign-in at startup) also connects."""
        also = self.cfg.get("connect_also")
        if not isinstance(also, dict):
            also = {"ipps": bool(self.cfg.get("connect_purview_too")), "graph": False, "spo": False}
            self.cfg["connect_also"] = also
        return also

    def _set_connecting(self, services, on):
        """Mark services as signing in (or done), so Home and Accounts & Connect can say "Connecting…"."""
        svc = set(services)
        if on:
            self.connecting |= {s for s in svc if not self.engine.session(s).connected}
        else:
            self.connecting -= svc
        self._watch_sign_in()
        self._notify_pages("on_connection")

    def _watch_sign_in(self):
        """While anything is signing in, bring Microsoft's sign-in window in front of the Workbench (it opens from a
        hidden PowerShell, which Windows doesn't let come to the front by itself). core/winfocus.py."""
        from core import winfocus
        w = getattr(self, "_signin_watch", None)
        if self.connecting and not self.demo:
            if w is None:
                def pids():
                    out = []
                    for k in list(self.connecting):
                        p = getattr(self.engine.session(k), "proc", None)
                        out.append(getattr(p, "pid", None))
                    return out
                self._signin_watch = winfocus.SignInWatcher(pids, log=self.engine.log)
                self._signin_watch.start()
        elif w is not None:
            w.stop()
            self._signin_watch = None

    def connecting_text(self):
        names = [wf.SERVICE_NAMES[k] for k in ("exo", "ipps", "graph", "spo") if k in self.connecting]
        if not names:
            return ""
        return ("Connecting to " + ", ".join(names) + "\u2026  Finish signing in in the Microsoft window (the Workbench "
                "brings it to the front; if you can't see it, press Alt+Tab or check the taskbar).")

    def connect(self, purview=None):
        """Sign in: Exchange Online plus the services ticked under 'When I sign in, also connect'."""
        if purview is None:
            extra = [k for k, on in self.connect_also().items() if on]
        else:
            extra = ["ipps"] if purview else []
        self.connect_all(["exo"] + extra, title="Sign in")

    def connect_all(self, services=("exo", "ipps", "graph", "spo"), title="Sign in to all", then=None):
        prof = self.profile
        if not prof:
            W.message(self, "No account", "Add an account first.", "warn")
            self.show("connect")
            return

        def done(res):
            info = (res or {}).get("info") or {}
            prof2 = dict(self.profile)
            if info:
                prof2["tenant_id"] = info.get("TenantID") or prof2.get("tenant_id")
                prof2["tenant_name"] = info.get("Organization") or prof2.get("tenant_name")
                if not prof2.get("name"):
                    prof2["name"] = prof2["tenant_name"]
            prof2["last_connected"] = storage.now_iso()
            self._merge_policies(prof2)
            self.update_profile(prof2)
            self.refresh_connection()
            failed = {k: v for k, v in ((res or {}).get("results") or {}).items() if v.startswith("failed")}
            if failed and len(services) > 1:
                W.message(self, "Some services didn't connect",
                          "\n".join(f"{wf.SERVICE_NAMES[k]}: {v[8:]}" for k, v in failed.items())
                          + "\n\nThe others are connected. Try the failed ones again with their own Connect buttons.", "warn")
            elif failed:
                W.message(self, "Sign-in didn't finish", next(iter(failed.values()))[8:], "error")
            if then and not failed and all(self.engine.session(s).connected for s in services):
                self.after(150, then)              # signed in because a tool needed it: now run that tool
        self._set_connecting(services, True)
        self.run_job(title, wf.connect_all, prof, tuple(services), on_done=lambda r: (self._set_connecting(services, False), done(r)),
                     on_error=lambda *a: self._set_connecting(services, False), need=None)

    def connect_purview(self):
        if not self.profile:
            return
        if not self.engine.exo.connected:
            W.message(self, "Sign in first", "Connect to Exchange Online first, then Purview.", "warn")
            return

        def done(pols):
            prof2 = dict(self.profile)
            self._merge_policies(prof2)
            self.update_profile(prof2)
            self.refresh_connection()
        self._set_connecting(["ipps"], True)
        self.run_job("Connect Purview", wf.connect_ipps, self.profile, on_done=lambda r: (self._set_connecting(["ipps"], False), done(r)),
                     on_error=lambda *a: self._set_connecting(["ipps"], False), need=None)

    def connect_graph(self):
        if not self.profile:
            W.message(self, "No account", "Add an account first.", "warn")
            return

        def done(info):
            self.update_profile(dict(self.profile))   # keeps tenant ID and initial domain found at sign-in
            self.refresh_connection()
        self._set_connecting(["graph"], True)
        self.run_job("Connect Entra ID", wf.connect_graph, self.profile, on_done=lambda r: (self._set_connecting(["graph"], False), done(r)),
                     on_error=lambda *a: self._set_connecting(["graph"], False), need=None)

    def connect_spo(self):
        if not self.profile:
            W.message(self, "No account", "Add an account first.", "warn")
            return

        def done(info):
            self.update_profile(dict(self.profile))   # keeps the SharePoint admin URL
            self.refresh_connection()
        self._set_connecting(["spo"], True)
        self.run_job("Connect SharePoint", wf.connect_spo, self.profile, on_done=lambda r: (self._set_connecting(["spo"], False), done(r)),
                     on_error=lambda *a: self._set_connecting(["spo"], False), need=None)

    def _merge_policies(self, prof):
        pols = self.engine.policy_cache
        if not pols:
            return
        prof["known_policies"] = [{"name": p["name"], "guid": p["guid"]} for p in pols]
        if not prof.get("policy_guid") and len(pols) == 1:
            prof["policy_guid"], prof["policy_name"] = pols[0]["guid"], pols[0]["name"]
            self.engine.log("info", "Workbench", f"Using retention policy '{pols[0]['name']}' for the Purge Wizard.")

    def disconnect(self):
        self.run_job("Sign out", wf.disconnect, "all", need=None)

    # ------------------------------------------------------------ automation
    def _warm_up(self):
        """Build the other pages in the background after startup, one at a time while you're not clicking or
        typing, so opening a tab for the first time is instant instead of a pause."""
        import time as _t
        if not hasattr(self, "_warm_queue"):
            self._last_input = 0.0
            self.bind_all("<Button>", lambda e: setattr(self, "_last_input", _t.time()), add="+")
            self.bind_all("<Key>", lambda e: setattr(self, "_last_input", _t.time()), add="+")
            keys = [n[0] for n in NAV + NAV_BOTTOM if n]
            self._warm_queue = [k for k in keys if k != self.current_page]
        if getattr(self, "_closing", False) or not self._warm_queue:
            return
        if _t.time() - self._last_input < 1.0:          # you're using it: wait for a quiet moment
            self.after(700, self._warm_up)
            return
        key = self._warm_queue.pop(0)
        try:
            pg = self.page(key)
            if hasattr(pg, "sub") and hasattr(pg, "items") and not pg.subs:     # a section: its first sub-tab too
                last = (self.cfg.get("last_sub") or {}).get(pg.cat["key"])
                pg.sub(last if last in LOCATION else pg.items[0][0])
        except Exception:
            pass
        self.after(150, self._warm_up)

    def preload(self, splash=None, start=0.45):
        """Build every page (and each section's last-used or first sub-tab) before the window appears, moving the
        splash screen's bar from `start` to the end. Then show the main window. Without a splash, _warm_up does the
        same in the background."""
        keys = [n for n in NAV + NAV_BOTTOM if n]
        labels = {k: lbl for k, lbl, *_ in keys}
        todo = [k for k, *_ in keys]
        for i, key in enumerate(todo):
            if splash:
                splash.step(start + (1 - start) * i / len(todo), f"Preparing {labels[key]}\u2026")
            try:
                pg = self.page(key)
                if hasattr(pg, "sub") and hasattr(pg, "items") and not pg.subs:
                    last = (self.cfg.get("last_sub") or {}).get(pg.cat["key"])
                    pg.sub(last if last in LOCATION else pg.items[0][0])
            except Exception:
                pass
        self._warm_queue = []
        if splash:
            splash.step(1.0, "Ready")
        self.update_idletasks()

    def show_after_splash(self):
        # customtkinter (Windows) remembers that withdraw() was called before the window was first shown, and then
        # mainloop() hides the window again and never brings it back. Clear that flag and show it through CTk's own
        # update(), which marks the window as shown, so mainloop() leaves it alone.
        self._withdraw_called_before_window_exists = False
        self._iconify_called_before_window_exists = False
        self.deiconify()
        self.update()
        if getattr(self, "_startup_waiting", False):
            self._startup_waiting = False
            self.after(600, self._startup)
        self.lift()
        try:
            self.focus_force()
        except Exception:
            pass

    def favorites_changed(self):
        self._notify_pages("on_favorites")

    def open_favorite(self, item, run=False):
        """Open a favorite's tool; fill in its saved inputs, and run it if asked (read-only tools only)."""
        key = item["key"]
        self.show(key)
        vals = dict(item.get("values") or {})
        if vals and key.startswith("tool:"):
            pg = self.page(key)
            everyone = any(v for k, v in vals.items() if k.endswith("__all") and v)
            pg.preset(vals, everyone=everyone)
            if run:
                from core.tools_catalog import risk_of
                if risk_of(pg.tool, pg.values()) == "read":
                    self.after(100, pg.run)

    def _start_location(self):
        """Settings › Startup: Home (default), where you left off, or a page you chose."""
        start = self.cfg.get("start_page") or "home"
        if start == "last":
            loc = self.cfg.get("last_location") or self.cfg.get("last_page") or "home"
            return loc if (loc in PAGES or loc in LOCATION) else "home"
        return start if start in PAGES else "home"

    def _startup(self):
        self.after(1500, self._warm_up)
        if self.tasks.interrupted_now:
            n = len(self.tasks.interrupted_now)
            self.after(1500, lambda: self.notify(
                f"{n} task(s) stopped when the Workbench closed last time.", "tasks", seconds=20, open_text="See Tasks"))
        if not self.profiles():
            self.show("connect")
            self.after(300, lambda: self.page("connect").add_profile(first_run=True))
        else:
            sa = self.startup_account()
            if sa == "last" and self.profile:
                self.connect()
            elif sa and sa != "last" and any(p["id"] == sa for p in self.profiles()):
                if not self.profile or self.profile["id"] != sa:
                    self.set_active_profile(sa)
                self.connect()

    # ------------------------------------------------------------ service health
    def health_summary(self):
        from core import svchealth
        h = self.svc_health
        if h["data"] is None:
            return "none", ("Couldn't check" if h["error"] else "Not checked"), (h["error"] or "Not checked yet.")
        return svchealth.summarize(h["data"], bool(self.cfg.get("health_watch_all")))

    def _paint_health(self):
        if not hasattr(self, "dot_health"):
            return
        bg = T.pick(T.PANEL, W.mode())
        h = self.svc_health
        if not self.engine.graph.connected and h["data"] is None:
            self.dot_health.set("#8C95A8", bg)
            self.lbl_health.configure(text="Health: sign in to Entra", text_color=T.MUTED)
            return
        level, short, _ = self.health_summary()
        color = {"ok": T.LEVEL_COLORS["ok"], "warn": "#F5A524", "bad": "#E5484D"}.get(level, "#8C95A8")
        self.dot_health.set(color, bg)
        if h["running"] and h["data"] is None:
            text = "Health: checking…"
        elif h["data"] is None:
            text = "Health: " + short
        else:
            from core import svchealth
            watch_all = bool(self.cfg.get("health_watch_all"))
            n = sum(1 for i in h["data"].get("issues", []) if watch_all or svchealth.watched_name(i.get("service")))
            text = ("Health: OK" if level == "ok" else
                    (f"Health: {n} issue" + ("s" if n != 1 else "")) if n else "Health: degraded")
        self.lbl_health.configure(text=text if len(text) <= 34 else text[:33] + "…",
                                  text_color=T.TEXT if level in ("ok", "warn", "bad") else T.MUTED)

    def check_service_health(self, manual=False):
        """Read service health from Graph. manual=True (the page's Refresh) offers the Entra sign-in if needed and
        shows errors; the background check every N minutes stays quiet."""
        from core import svchealth
        h = self.svc_health
        if h["running"]:
            return
        if not self.engine.graph.connected:
            if manual:
                self.run_job("Check service health", svchealth.fetch, on_done=self._health_done,
                             on_error=self._health_failed, need="graph")
            return
        h["running"] = True
        self._paint_health()
        self._notify_pages("on_service_health")
        if manual:
            job = self.run_job("Check service health", svchealth.fetch, on_done=self._health_done,
                               on_error=self._health_failed, need="graph")
            if not job:
                h["running"] = False
        else:
            self.engine.submit("Check service health", svchealth.fetch, on_done=self._health_done,
                               on_error=self._health_failed, lane="graph")

    def _health_done(self, data):
        from core import svchealth
        h = self.svc_health
        before = h.get("level", "none")
        h.update(data=data, checked=datetime.now(), error=None, running=False)
        level, short, long = svchealth.summarize(data, bool(self.cfg.get("health_watch_all")))
        h["level"] = level
        self._paint_health()
        self._notify_pages("on_service_health")
        rank = {"none": 0, "ok": 0, "warn": 1, "bad": 2}
        if rank[level] > rank.get(before, 0) and before != "none":
            self.notify("Microsoft 365 service health: " + long, "svchealth", open_text="View")

    def _health_failed(self, msg):
        h = self.svc_health
        if msg == "Canceled.":   # stopped along with something else: not an error, check again soon
            h.update(running=False, checked=None)
            self._paint_health()
            self._notify_pages("on_service_health")
            return
        h.update(error=msg, running=False, checked=datetime.now())
        self._paint_health()
        self._notify_pages("on_service_health")

    def _health_loop_once(self):
        h = self.svc_health
        if self.engine.graph.connected and not h["running"] and not h["checked"]:
            self.check_service_health()

    def _health_loop(self):
        try:
            mins = max(5, int(self.cfg.get("health_check_minutes") or 15))
            h = self.svc_health
            if (self.engine.graph.connected and not h["running"] and
                    (not h["checked"] or datetime.now() - h["checked"] >= timedelta(minutes=mins))):
                self.check_service_health()
        except Exception:
            pass
        finally:
            self.after(60_000, self._health_loop)

    def startup_account(self):
        """Settings › Sign-in at startup: '' (stay signed out), 'last', or an account id."""
        sa = self.cfg.get("startup_account")
        if sa is None:                            # older settings: the Connect page's "sign in automatically" box
            sa = "last" if self.cfg.get("auto_connect") else ""
            self.cfg["startup_account"] = sa
        return sa

    def _automation(self):
        try:
            e = self.engine
            if e.exo.connected and not e.busy and self.profile:
                cases = e.cases.open_cases()
                now = datetime.now()
                waiting = [c for c in cases if c.get("stage") == "excluded"]
                pm = int(self.cfg.get("poll_policy_minutes") or 0)
                if (waiting and pm > 0 and e.ipps.connected and self.profile.get("policy_guid") and
                        (not self._last_policy_poll or now - self._last_policy_poll >= timedelta(minutes=pm))):
                    self._last_policy_poll = now
                    e.submit("Check policy deployment", wf.policy_status,
                             on_done=lambda st: self._policy_polled(st))
                hrs = float(self.cfg.get("auto_refresh_cases_hours") or 0)
                if self.demo and hrs > 0:            # demo: a purge finishes in minutes, not days
                    hrs = 1 / 60
                if hrs > 0 and cases and now - self._last_case_refresh >= timedelta(hours=hrs):
                    self._last_case_refresh = now
                    e.submit("Refresh open cases", wf.refresh_open_cases,
                             on_done=lambda r: self._notify_pages("on_cases_changed"))
        finally:
            self.after(60_000, self._automation)

    def _policy_polled(self, st):
        self._notify_pages("on_policy_status", st)
        if st and st.get("status") == "Success":
            self.engine.log("ok", "Workbench", f"Policy '{st.get('name')}' shows Success. Purge Wizard: Start purge is ready.")

    def _notify_pages(self, method, *args):
        for p in self.pages.values():
            if hasattr(p, method):
                try:
                    getattr(p, method)(*args)
                except Exception:
                    pass

    def set_appearance(self, value):
        self.cfg["appearance"] = value
        self.cfg["appearance_chosen"] = True
        ctk.set_appearance_mode(value)
        self.after(100, self._recolor)
        self.save_config_soon()

    def _recolor(self):
        W.apply_tree_style(self)
        self.split.configure(bg=T.pick(T.BORDER, W.mode()))
        try:
            self.nav_divider.redraw()
        except Exception:
            pass
        for v in self.log_views:
            v.recolor()
        for t in getattr(self, "_tables", []):
            try:
                t.recolor()
            except Exception:
                pass
        self.refresh_connection()
        self._notify_pages("on_theme")
