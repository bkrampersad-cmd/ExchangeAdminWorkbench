"""Exchange Admin Workbench - Exchange Online administration.

Run:  python ExchangeAdminWorkbench.py          (the mode chosen at first start / in Settings: Live or Demo)
      python ExchangeAdminWorkbench.py --demo   (force Demo mode: fictional data, no PowerShell)
      python ExchangeAdminWorkbench.py --live   (force Live mode)
      add --no-splash to skip the splash screen (also: Settings › Splash screen)
"""

import os
import sys
import traceback

APP_DIR = os.path.dirname(os.path.abspath(__file__))
if APP_DIR not in sys.path:
    sys.path.insert(0, APP_DIR)

from version import APP_NAME  # noqa: E402

APP_TITLE_PREFIX = APP_NAME + " "
MUTEX_NAME = "Local\\ExchangeAdminWorkbench_SingleInstance"


def _single_instance(bring_forward=True):
    """True if this is the only running copy (Windows named mutex). Brings the other copy forward otherwise."""
    if sys.platform != "win32":
        return True
    import ctypes
    k32 = ctypes.windll.kernel32
    k32.SetLastError(0)
    handle = k32.CreateMutexW(None, False, MUTEX_NAME)
    globals()["_mutex_handle"] = handle   # keep it alive for the life of the process
    if k32.GetLastError() == 183:          # ERROR_ALREADY_EXISTS
        k32.CloseHandle(handle)
        if not bring_forward:
            return False
        u32 = ctypes.windll.user32
        found = []

        @ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)
        def enum(hwnd, _):
            buf = ctypes.create_unicode_buffer(256)
            u32.GetWindowTextW(hwnd, buf, 256)
            if buf.value.startswith(APP_TITLE_PREFIX) and u32.IsWindowVisible(hwnd):
                found.append(hwnd)
            return True
        u32.EnumWindows(enum, None)
        for h in found[:1]:
            u32.ShowWindow(h, 9)            # SW_RESTORE
            u32.SetForegroundWindow(h)
        return False
    return True


def choose_mode_first_run():
    """First start on this PC: Live (your real tenant) or Demo (fictional Contoso data). Returns 'live' or 'demo'."""
    import customtkinter as ctk
    from ui import theme as T
    ctk.set_appearance_mode("Light")
    pick = {"mode": None}
    w = ctk.CTk(fg_color=T.BG)
    w.title(APP_NAME)
    try:
        sc = w._get_window_scaling() or 1.0
    except Exception:
        sc = 1.0
    W_, H_ = 640, 380
    x, y = (w.winfo_screenwidth() - W_) // 2, (w.winfo_screenheight() - H_) // 3
    w.geometry(f"{round(W_ / sc)}x{round(H_ / sc)}+{x}+{y}")
    w.resizable(False, False)
    try:
        from core.paths import asset
        if sys.platform == "win32":
            w.iconbitmap(asset("icon.ico"))
    except Exception:
        pass
    ctk.CTkLabel(w, text=f"Welcome to {APP_NAME}", font=T.FONT_H1, text_color=T.TEXT).pack(anchor="w", padx=28, pady=(24, 2))
    ctk.CTkLabel(w, text="How do you want to start?", font=T.FONT_BODY, text_color=T.MUTED).pack(anchor="w", padx=28)
    row = ctk.CTkFrame(w, fg_color="transparent")
    row.pack(fill="both", expand=True, padx=20, pady=14)

    def card(title, color, lines, mode, button):
        c = ctk.CTkFrame(row, fg_color=T.PANEL, corner_radius=12, border_width=2, border_color=color)
        c.pack(side="left", fill="both", expand=True, padx=8)
        ctk.CTkLabel(c, text=title, font=T.FONT_H2, text_color=color).pack(anchor="w", padx=16, pady=(14, 6))
        ctk.CTkLabel(c, text=lines, font=T.FONT_LABEL, text_color=T.TEXT, justify="left", anchor="w",
                     wraplength=250).pack(anchor="w", fill="x", padx=16)
        ctk.CTkButton(c, text=button, fg_color=color, hover_color=color, height=34, font=T.FONT_LABEL,
                      command=lambda: (pick.update(mode=mode), w.destroy())).pack(side="bottom", fill="x", padx=16, pady=14)
    card("LIVE MODE", "#30A46C", "Work on your real Microsoft 365 tenant. You add your admin account and sign in; "
         "changes are real.", "live", "Start in Live mode")
    card("DEMO MODE", "#F76B15", "Try every screen with a fictional company (Contoso). Nothing connects to Microsoft "
         "and nothing real changes. Kept completely separate from Live.", "demo", "Start in Demo mode")
    ctk.CTkLabel(w, text="You can switch between Live and Demo any time in Settings.", font=T.FONT_SMALL,
                 text_color=T.MUTED).pack(pady=(0, 16))
    w.protocol("WM_DELETE_WINDOW", w.destroy)
    w.mainloop()
    return pick["mode"]


def main():
    from core import security               # tamper / decompilation check first (packaged exe only)
    reason = security.detect_tampering()
    if reason:
        security.show_tamper_warning(reason)
        return
    from core import paths
    if "--restart" in sys.argv:            # switching mode: wait for the previous copy to finish closing
        import time
        for _ in range(120):
            if _single_instance(bring_forward=False):
                break
            time.sleep(0.5)
        else:
            return                         # the old copy never closed: don't start a second one
    elif not _single_instance():
        return
    if "--demo" in sys.argv:
        mode = "demo"
    elif "--live" in sys.argv:
        mode = "live"
    else:
        mode = paths.get_mode()
        if mode is None:
            mode = "live" if paths.has_live_data() else choose_mode_first_run()
            if mode is None:                # closed the welcome window
                return
            paths.save_mode(mode)
    demo = mode == "demo"
    paths.set_demo(demo)
    if demo:
        paths.apply_demo_reset()           # Demo › Reset the demo was clicked: start from a clean demo
    else:
        paths.apply_live_reset()           # Settings › Reset everything was confirmed: start like a fresh install
    splash = None
    try:
        from core import storage
        cfg = storage.load_config()
        if cfg.get("splash_show", True) and "--no-splash" not in sys.argv:
            from ui.splash import Splash
            splash = Splash(cfg.get("splash_style") or "blue", cfg.get("appearance") if cfg.get("appearance_chosen") else "Light",
                            demo=demo, icon_dir=paths.asset())
    except Exception:
        splash = None                       # never let the splash stop the app from starting
    try:
        _step(splash, 0.05, "Loading the interface\u2026")
        import customtkinter  # noqa: F401
        _step(splash, 0.16, "Loading the PowerShell engine\u2026")
        import core.engine  # noqa: F401
        _step(splash, 0.24, "Loading the tool catalog\u2026")
        import core.tools_catalog  # noqa: F401
        _step(splash, 0.32, "Loading the pages\u2026")
        import ui.pages  # noqa: F401
        from ui.app import App
        _step(splash, 0.38, "Opening the main window\u2026")
        app = App(demo=demo, splash=splash)
        if splash:
            app.preload(splash)
            splash.close()
            splash = None
            app.show_after_splash()
    finally:
        if splash:
            try:
                splash.root.destroy()
            except Exception:
                pass
    app.mainloop()


def _step(splash, fraction, text):
    if splash:
        splash.step(fraction, text)


if __name__ == "__main__":
    try:
        main()
    except Exception:
        from core.paths import logs_dir
        with open(os.path.join(logs_dir(), "crash.log"), "a", encoding="utf-8") as f:
            f.write(traceback.format_exc() + "\n")
        raise
