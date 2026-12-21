"""Config, account profiles and case persistence.

All files are JSON in %LOCALAPPDATA%\\the Workbench, written atomically (write to
.tmp, then rename). The config is always merged over DEFAULT_CONFIG on load,
so an old or partial file never crashes the app and is safe to delete.

Account profiles let one copy of the Workbench manage several companies (tenants).
Each profile has its own sign-in, its own retention-policy setting and its
own cases file (cases-<profile id>.json), so nothing mixes between tenants.
"""

import copy
import json
import os
import threading
import uuid
from datetime import datetime

from .paths import data_dir

CONFIG_FILE = "config.json"

DEFAULT_PROFILE = {
    "id": "",
    "name": "",                     # company name shown in the app
    "admin_upn": "",                # admin account, e.g. admin@contoso.com
    "auth": "interactive",          # interactive | certificate | password
    "sign_in": "browser",           # interactive only: browser (-DisableWAM) | wam
    "app_id": "",                   # certificate only
    "cert_thumbprint": "",          # certificate only
    "organization": "",             # certificate only: contoso.onmicrosoft.com
    "password_blob": "",            # password only: DPAPI-encrypted (Windows user bound)
    # Filled in automatically after the first successful sign-in:
    "tenant_id": "",
    "tenant_name": "",
    "initial_domain": "",           # contoso.onmicrosoft.com (found at sign-in)
    "spo_admin_url": "",            # https://contoso-admin.sharepoint.com (found when connecting SharePoint)
    "last_connected": "",
    # Retention policy the Purge Wizard manages for this tenant:
    "policy_name": "",
    "policy_guid": "",
    "known_policies": [],
}

DEFAULT_CONFIG = {
    "profiles": [],
    "active_profile": "",
    "auto_connect": False,          # sign in to the active profile at startup
    "connect_purview_too": False,   # (1.2 and earlier) also open Purview when signing in; migrated to connect_also
    "connect_also": None,           # {"ipps": bool, "graph": bool, "spo": bool}: also connect these with Sign in / at startup
    "ps_engine": "auto",            # auto | pwsh | powershell
    "show_ps_window": False,        # troubleshooting: show the PowerShell windows
    # Verdict thresholds (percent of Recoverable Items quota)
    "warn_pct": 75,
    "critical_pct": 90,
    # Purge
    "restore_threshold_gb": 1.0,
    "calendar_test_gb": 90.0,
    "stall_days": 2,
    "stall_min_drop_gb": 0.5,
    # Archive fix
    "archive_wait_minutes": 30,
    "mfa_retries": 3,
    "mfa_retry_seconds": 60,
    # Known errors: recommended (auto for safe fixes, ask for changes) | ask | suggest
    "known_fix_mode": "recommended",
    "web_search": "Bing",           # Home › Check the web: Bing | Google | DuckDuckGo
    "throttle_wait_seconds": 30,
    # Automation while the app is open and connected
    "poll_policy_minutes": 15,
    "auto_refresh_cases_hours": 6,
    # Org scan
    "scan_include_shared": True,
    "scan_batch_size": 5,
    # Console
    "show_full_scripts": False,
    "console_visible": True,
    "console_mode": "docked",       # docked (under the pages) | window (its own resizable window) | hidden
    "console_window": None,         # [x, y, w, h] of the console window
    "start_page": "home",
    "favorites_shared": False,      # True: one favorites list for every account (cfg favorites_all); else per account
    "favorites_all": None,
    "favorites_noaccount": None,
    "splash_show": True,            # splash screen while loading (every section is built before the window opens)
    "splash_style": "blue",         # "blue" or "appearance" (light/dark to match Settings › Appearance)
    "health_admin_url": "",         # Service health: blank = core/svchealth.ADMIN_URL
    "health_public_url": "",        # blank = core/svchealth.PUBLIC_URL
    "health_watch_all": False,      # status-bar dot counts every service, not just the watched ones
    "health_check_minutes": 15,
    "tool_last_run": {},            # {account id: {sub-tab key: ISO time}} for the Favorites cards
    "startup_account": None,        # at start: "" stay signed out | "last" sign in to the last-used account | a profile id           # where the Workbench opens: home | last (where I left off) | a page key
    "console_height": 210,
    # Appearance and remembered UI state
    "appearance": "Light",          # Dark | Light | System
    "appearance_chosen": False,     # until the user picks one in Settings, the app starts in Light
    "last_page": "home",
    "last_location": "",            # page or sub-tab open when the Workbench closed (for start_page = last)
    "last_users": "",
    "column_widths": {},
    # Dashboard: last snapshot and last full run of the slow reports, per account
    "dashboard_cache": {},
    "report_cache": {},
    # Window geometry memory
    "window_width": None,
    "window_height": None,
    "window_x": None,
    "window_y": None,
}

_lock = threading.RLock()


def _path(name):
    return os.path.join(data_dir(), name)


def _atomic_write(path, obj):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(obj, f, indent=2, ensure_ascii=False)
    os.replace(tmp, path)


def _read(path, default):
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return copy.deepcopy(default)


def load_config():
    with _lock:
        cfg = copy.deepcopy(DEFAULT_CONFIG)
        saved = _read(_path(CONFIG_FILE), {})
        if isinstance(saved, dict):
            for k, v in saved.items():
                if k in cfg:
                    cfg[k] = v
        cfg["profiles"] = [normalize_profile(p) for p in cfg.get("profiles") or [] if isinstance(p, dict)]
        return cfg


def save_config(cfg):
    with _lock:
        _atomic_write(_path(CONFIG_FILE), cfg)


def normalize_profile(p):
    out = copy.deepcopy(DEFAULT_PROFILE)
    for k, v in (p or {}).items():
        if k in out:
            out[k] = v
    if not out["id"]:
        out["id"] = uuid.uuid4().hex[:12]
    return out


def new_profile(**kw):
    return normalize_profile(kw)


def now_iso():
    return datetime.now().isoformat(timespec="seconds")


# ---------------------------------------------------------------------------
# Cases: one record per user, so each person's history stays separate.
# ---------------------------------------------------------------------------

STAGES = [
    ("open", "Open"),
    ("archive", "Archive fix applied"),
    ("excluded", "Excluded – waiting for policy"),
    ("purging", "Purging"),
    ("ready", "Ready to re-add"),
    ("done", "Done"),
]
STAGE_LABELS = dict(STAGES)


class CaseStore:
    """Cases for one tenant profile."""

    def __init__(self, profile_id="none"):
        self.profile_id = profile_id or "none"
        self.path = _path(f"cases-{self.profile_id}.json")
        data = _read(self.path, {"cases": {}})
        self.cases = data.get("cases", {}) if isinstance(data, dict) else {}

    def save(self):
        with _lock:
            _atomic_write(self.path, {"cases": self.cases})

    @staticmethod
    def key(user):
        return (user or "").strip().lower()

    def get(self, user):
        return self.cases.get(self.key(user))

    def ensure(self, user, display_name="", guid=""):
        k = self.key(user)
        with _lock:
            c = self.cases.get(k)
            if not c:
                c = {
                    "user": k, "display_name": display_name, "guid": guid,
                    "stage": "open", "created": now_iso(), "updated": now_iso(),
                    "originals": {}, "events": [], "snapshots": [], "notes": "",
                }
                self.cases[k] = c
                c["events"].append({"ts": now_iso(), "kind": "info", "text": "Case opened."})
            if display_name:
                c["display_name"] = display_name
            if guid:
                c["guid"] = guid
            self.save()
            return c

    def event(self, user, text, kind="info"):
        with _lock:
            c = self.ensure(user)
            c["events"].append({"ts": now_iso(), "kind": kind, "text": text})
            c["events"] = c["events"][-1000:]
            c["updated"] = now_iso()
            self.save()

    def set_stage(self, user, stage, note=None):
        with _lock:
            c = self.ensure(user)
            if c.get("stage") != stage:
                c["stage"] = stage
                c["events"].append({"ts": now_iso(), "kind": "stage",
                                    "text": f"Stage → {STAGE_LABELS.get(stage, stage)}" + (f". {note}" if note else "")})
            c["updated"] = now_iso()
            self.save()

    def snapshot(self, user, health):
        """Record sizes from a health result (dict from exo.parse_health)."""
        with _lock:
            c = self.ensure(user, health.get("display_name", ""), health.get("guid", ""))
            arch = health.get("archive") or {}
            c["snapshots"].append({
                "ts": now_iso(),
                "ri": health.get("ri_bytes", 0),
                "dh": health.get("dh_bytes", 0),
                "quota": health.get("quota_bytes", 0),
                "arch_deleted": arch.get("deleted_bytes"),
                "arch_total": arch.get("total_bytes"),
            })
            c["snapshots"] = c["snapshots"][-400:]
            c["last_health"] = {k: health.get(k) for k in (
                "level", "verdict", "pct", "ri_bytes", "dh_bytes", "quota_bytes",
                "archive_status", "delay_hold", "excluded_policies", "held_by")}
            c["updated"] = now_iso()
            self.save()

    def set_originals(self, user, originals):
        with _lock:
            c = self.ensure(user)
            if not c.get("originals"):
                c["originals"] = originals
                c["events"].append({"ts": now_iso(), "kind": "info",
                                    "text": "Original settings recorded: " + ", ".join(f"{k}={v}" for k, v in originals.items())})
            self.save()

    def set_notes(self, user, notes):
        with _lock:
            c = self.ensure(user)
            c["notes"] = notes
            self.save()

    def delete(self, user):
        with _lock:
            self.cases.pop(self.key(user), None)
            self.save()

    def open_cases(self):
        return [c for c in self.cases.values() if c.get("stage") != "done"]

    def all(self):
        return sorted(self.cases.values(), key=lambda c: c.get("updated", ""), reverse=True)
