"""Where Exchange Admin Workbench finds its bundled resources and keeps its data."""

import os
import sys


def resource_dir():
    """Folder holding bundled files (assets/). Works in dev and when frozen."""
    if getattr(sys, "frozen", False):
        return getattr(sys, "_MEIPASS", os.path.dirname(sys.executable))
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def app_dir():
    """Folder holding the exe (frozen) or the source (dev)."""
    if getattr(sys, "frozen", False):
        return os.path.dirname(sys.executable)
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def asset(*parts):
    return os.path.join(resource_dir(), "assets", *parts)


_DEMO = False


def set_demo(on):
    """Demo mode keeps its own data folder so it never touches real accounts or cases."""
    global _DEMO
    _DEMO = bool(on)


def _migrate_old_data(base, root):
    """The app was called ExoDeck in 1.0.x: carry its settings, accounts and cases over once."""
    old = os.path.join(base, "ExoDeck")
    if os.path.isdir(old) and not os.path.exists(root):
        try:
            import shutil
            shutil.copytree(old, root)
        except Exception:
            pass


def root_dir():
    """The Workbench's per-user folder (live data lives here, demo data in its Demo subfolder)."""
    base = os.environ.get("LOCALAPPDATA") or os.path.join(os.path.expanduser("~"), ".local", "share")
    root = os.path.join(base, "Exchange Admin Workbench")
    _migrate_old_data(base, root)
    os.makedirs(root, exist_ok=True)
    return root


def get_mode():
    """'live', 'demo', or None before the first-run choice. Kept outside both data folders so either can read it."""
    import json
    try:
        with open(os.path.join(root_dir(), "mode.json"), encoding="utf-8") as f:
            m = json.load(f).get("mode")
        return m if m in ("live", "demo") else None
    except Exception:
        return None


def save_mode(mode):
    import json
    with open(os.path.join(root_dir(), "mode.json"), "w", encoding="utf-8") as f:
        json.dump({"mode": mode}, f)


def has_live_data():
    """True if this PC already has live accounts (someone who used the Workbench before modes existed)."""
    import json
    try:
        with open(os.path.join(root_dir(), "config.json"), encoding="utf-8") as f:
            return bool(json.load(f).get("profiles"))
    except Exception:
        return False


def data_dir():
    """Per-user data folder: config, cases, logs. Survives reinstalls."""
    root = root_dir()
    d = os.path.join(root, "Demo") if _DEMO else root
    os.makedirs(d, exist_ok=True)
    return d


# Demo › Reset the demo: what a reset keeps (how the app looks and where its window is). Everything else in the
# Demo folder (accounts, cases, tasks, favorites, snapshots, caches, logs) goes, and the Contoso tenant itself
# lives in memory and starts fresh with every run anyway.
DEMO_RESET_KEEP = ("appearance", "appearance_chosen", "splash_show", "splash_style", "console_visible", "console_mode",
                   "console_height", "column_widths", "window_width", "window_height", "window_x", "window_y")
_RESET_FLAG = "demo_reset.flag"


def request_demo_reset():
    """Ask the next start to reset the demo (the app restarts right after this, so nothing re-saves the old data)."""
    with open(os.path.join(root_dir(), _RESET_FLAG), "w", encoding="utf-8") as f:
        f.write("reset")


def apply_demo_reset():
    """At start-up, before anything loads: if a reset was asked for, empty the Demo folder but keep the look settings.
    Only ever touches the Demo subfolder; Live data is never involved. Returns True if it reset."""
    import json
    import shutil
    flag = os.path.join(root_dir(), _RESET_FLAG)
    if not os.path.exists(flag):
        return False
    try:
        os.remove(flag)
    except Exception:
        pass
    demo = os.path.join(root_dir(), "Demo")
    keep = {}
    try:
        with open(os.path.join(demo, "config.json"), encoding="utf-8") as f:
            cfg = json.load(f)
        keep = {k: cfg[k] for k in DEMO_RESET_KEEP if k in cfg}
    except Exception:
        pass
    if os.path.isdir(demo):
        shutil.rmtree(demo, ignore_errors=True)
    os.makedirs(demo, exist_ok=True)
    if keep:
        with open(os.path.join(demo, "config.json"), "w", encoding="utf-8") as f:
            json.dump(keep, f, indent=2)
    return True


# Settings › Reset everything (Live): back to a fresh install. Same look-and-window keys as the demo reset are kept;
# the Demo folder and the Live/Demo choice (mode.json) are left alone.
_LIVE_RESET_FLAG = "live_reset.flag"
LIVE_RESET_SPARE = ("Demo", "mode.json", _RESET_FLAG, _LIVE_RESET_FLAG)


def request_live_reset():
    """Ask the next start to wipe the Live data (the app restarts right after this, so nothing re-saves it)."""
    with open(os.path.join(root_dir(), _LIVE_RESET_FLAG), "w", encoding="utf-8") as f:
        f.write("reset")


def cancel_live_reset():
    try:
        os.remove(os.path.join(root_dir(), _LIVE_RESET_FLAG))
    except Exception:
        pass


def apply_live_reset():
    """At start-up, before anything loads: if Reset everything was confirmed, delete every Live file and folder
    (accounts and saved sign-ins, favorites, settings, cases, tasks, saved reports, logs) except the Demo folder and
    mode.json, and keep only the look and window settings. Returns True if it reset."""
    import json
    import shutil
    root = root_dir()
    flag = os.path.join(root, _LIVE_RESET_FLAG)
    if not os.path.exists(flag):
        return False
    keep = {}
    try:
        with open(os.path.join(root, "config.json"), encoding="utf-8") as f:
            cfg = json.load(f)
        keep = {k: cfg[k] for k in DEMO_RESET_KEEP if k in cfg}
    except Exception:
        pass
    for name in os.listdir(root):
        if name in LIVE_RESET_SPARE:
            continue
        p = os.path.join(root, name)
        try:
            if os.path.isdir(p) and not os.path.islink(p):
                shutil.rmtree(p, ignore_errors=True)
            else:
                os.remove(p)
        except Exception:
            pass
    if keep:
        with open(os.path.join(root, "config.json"), "w", encoding="utf-8") as f:
            json.dump(keep, f, indent=2)
    try:
        os.remove(flag)
    except Exception:
        pass
    return True


def logs_dir():
    d = os.path.join(data_dir(), "logs")
    os.makedirs(d, exist_ok=True)
    return d


def manual_path():
    """User Manual.pdf sits next to the exe when installed, or in the project in dev."""
    for d in (app_dir(), resource_dir()):
        p = os.path.join(d, "User Manual.pdf")
        if os.path.exists(p):
            return p
    return None
