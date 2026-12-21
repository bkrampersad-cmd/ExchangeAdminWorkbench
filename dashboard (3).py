"""Dashboard: the tenant at a glance. Every tile opens the report behind it.

Numbers come from core/dashboard.py (quick read-only queries) plus the last full
run of the slower per-mailbox reports (suspicious inbox rules, unused mailboxes),
which ToolPage records in cfg["report_cache"]. The last snapshot is kept per
account in cfg["dashboard_cache"] so the page opens instantly.
"""

from datetime import datetime

import customtkinter as ctk

from core import dashboard as dash

from .. import theme as T
from .. import widgets as W
from .base import Page

DASH = "—"
UNUSED_MODE = "Not used recently"
INACTIVE_MODE = "Inactive mailboxes (deleted, kept by a hold)"


def _ago(iso):
    if not iso:
        return ""
    try:
        t = datetime.fromisoformat(str(iso)[:19])
    except ValueError:
        return str(iso)
    mins = int((datetime.now() - t).total_seconds() // 60)
    if mins < 1:
        return "just now"
    if mins < 60:
        return f"{mins} min ago"
    if mins < 60 * 24:
        return f"{mins // 60} h ago"
    return t.strftime("%b %d, %H:%M").replace(" 0", " ")


def _n(d, k):
    v = (d or {}).get(k)
    return None if v is None else int(v)


# Tiles: (key, label, value function, action)
# value function(snap, cache, app) -> (value text, level, note)
# action: "page:<key>" or ("tool", tool id, values, everyone, autorun)

def _mbx(k, note=""):
    def f(s, c, app):
        if s.get("mailboxes_error"):
            return DASH, "none", "Couldn't read: " + s["mailboxes_error"][:90]
        v = _n(s.get("mailboxes"), k)
        return (DASH if v is None else f"{v:,}"), "none", note
    return f


def _rooms(s, c, app):
    m = s.get("mailboxes")
    if not m:
        return DASH, "none", ""
    return f"{(_n(m, 'Room') or 0) + (_n(m, 'Equipment') or 0):,}", "none", f"{_n(m, 'Room') or 0} rooms, {_n(m, 'Equipment') or 0} equipment"


def _fwd_ext(s, c, app):
    m = s.get("mailboxes")
    if not m:
        return DASH, "none", s.get("mailboxes_error", "")[:90]
    v = _n(m, "ForwardingExternal") or 0
    return str(v), "bad" if v else "ok", "Mailbox forwarding to outside addresses" if v else "No mailbox forwards outside"


def _fwd_all(s, c, app):
    m = s.get("mailboxes")
    if not m:
        return DASH, "none", ""
    v = _n(m, "Forwarding") or 0
    return str(v), "warn" if v else "ok", "Mailboxes with forwarding set (inside or outside)"


def _rules(s, c, app):
    r = c.get("rules")
    if not r or not r.get("all"):
        return DASH, "none", "Not scanned yet. Click to scan every mailbox (takes a few minutes)."
    v = r.get("flagged", 0)
    return str(v), "bad" if v else "ok", f"Flagged rules  ·  last full scan {_ago(r.get('when'))}"


def _quar(s, c, app):
    if s.get("quarantine_error"):
        return DASH, "none", "Couldn't read: " + s["quarantine_error"][:90]
    qd = s.get("quarantine")
    if not qd:
        return DASH, "none", ""
    tot = _n(qd, "Total") or 0
    bad = (_n(qd, "Phish") or 0) + (_n(qd, "Malware") or 0)
    more = "+" if qd.get("More") else ""
    return f"{tot:,}{more}", "warn" if bad else "ok", f"Last 7 days  ·  {bad} phishing or malware"


def _restricted(s, c, app):
    if s.get("restricted_error"):
        return DASH, "none", "Couldn't read: " + s["restricted_error"][:90]
    v = _n(s.get("restricted"), "Blocked")
    if v is None:
        return DASH, "none", ""
    return str(v), "bad" if v else "ok", ("Users Microsoft blocked from sending (likely hacked)" if v else "Nobody is blocked from sending")


def _hold(k, note, warn=False):
    def f(s, c, app):
        m = s.get("mailboxes")
        if not m:
            return DASH, "none", ""
        v = _n(m, k) or 0
        return str(v), ("warn" if (warn and v) else "none"), note
    return f


def _inactive(s, c, app):
    if s.get("inactive_error"):
        return DASH, "none", "Couldn't read: " + s["inactive_error"][:90]
    v = _n(s.get("inactive"), "Inactive")
    return (DASH if v is None else str(v)), "none", "Deleted users kept by a hold"


def _unused(s, c, app):
    r = c.get("inactive")
    if not r or not str((r.get("values") or {}).get("mode", "")).startswith("Not used"):
        return DASH, "none", "Not checked yet. Click to check (about 1 second per mailbox)."
    days = (r.get("values") or {}).get("days") or 90
    v = r.get("rows", 0)
    return str(v), "warn" if v else "ok", f"Not used in {days} days  ·  checked {_ago(r.get('when'))}"


def _cases(s, c, app):
    cases = [x for x in (app.engine.cases.all() if app.engine.cases else []) if x.get("stage") != "done"]
    ready = sum(1 for x in cases if x.get("stage") == "ready")
    note = "Recoverable Items cleanups in progress" + (f"  ·  {ready} ready to re-add" if ready else "")
    return str(len(cases)), "warn" if ready else "none", note


def _tenant(k, fmt):
    def f(s, c, app):
        if s.get("tenant_error"):
            return DASH, "none", "Couldn't read: " + s["tenant_error"][:90]
        t = s.get("tenant")
        if not t or k not in t:
            return DASH, "none", ""
        return fmt(t[k])
    return f


def _health(s, c, app):
    if not app.engine.graph.connected and app.svc_health["data"] is None:
        return DASH, "none", "Sign in to Entra ID to see Microsoft 365 service health"
    h = app.svc_health
    if h["data"] is None:
        return DASH, "none", ("Couldn't check: " + h["error"][:80]) if h["error"] else "Checking…"
    level, short, long = app.health_summary()
    issues = [i for i in h["data"].get("issues", []) if app.cfg.get("health_watch_all") or __import__(
        "core.svchealth", fromlist=["x"]).watched_name(i.get("service"))]
    return (str(len(issues)) if issues else "Healthy"), level, (long if issues else "No open incidents or advisories")


GROUPS = [
    ("Mailboxes", [
        ("total", "All mailboxes", _mbx("Total", "Users, shared, rooms and equipment"), "page:mailboxes"),
        ("user", "User mailboxes", _mbx("User"), "page:mailboxes"),
        ("shared", "Shared mailboxes", _mbx("Shared", "Click for sizes and license needs"), ("tool", "shared", {}, False, True)),
        ("rooms", "Rooms & equipment", _rooms, "page:mailboxes"),
    ]),
    ("Security", [
        ("rules", "Suspicious inbox rules", _rules,
         ("tool", "rules", {"only_sus": True, "hidden": True}, True, True)),
        ("fwd_ext", "Forwarding outside", _fwd_ext, ("tool", "forwarding", {"rules": False}, True, True)),
        ("fwd", "Forwarding set", _fwd_all, ("tool", "forwarding", {"rules": False}, True, True)),
        ("quar", "Quarantined messages", _quar, ("tool", "quarantine", {"days": "7", "qtype": "All"}, False, True)),
        ("restricted", "Blocked senders", _restricted, ("tool", "restricted", {}, False, True)),
    ]),
    ("Retention & storage", [
        ("lit", "Litigation hold", _hold("LitHold", "Mailboxes on litigation hold"), ("tool", "holds", {"only": True}, False, True)),
        ("delay", "Delay hold", _hold("DelayHold", "Held 30 days after a hold was removed", warn=True),
         ("tool", "holds", {"only": True}, False, True)),
        ("noarch", "Users without an archive", _hold("NoArchiveUsers", "Archive not enabled"), "page:mailboxes"),
        ("cases", "Cleanups in progress", _cases, "page:cases"),
        ("unused", "Unused mailboxes", _unused, ("tool", "inactive", {"mode": UNUSED_MODE, "days": "90"}, False, True)),
        ("inactive", "Inactive mailboxes", _inactive, ("tool", "inactive", {"mode": INACTIVE_MODE}, False, True)),
    ]),
    ("Microsoft 365", [
        ("svchealth", "Service health issues", _health, "page:svchealth"),
    ]),
    ("Tenant settings", [
        ("audit", "Mailbox auditing", _tenant("Auditing", lambda v: ("On", "ok", "Recommended: on") if v
                                              else ("Off", "bad", "Turn it on: Tenant-wide › Mailbox auditing")),
         ("tool", "tenant_overview", {}, False, True)),
        ("extfwd", "External auto-forwarding", _tenant("ExternalForwarding", lambda v: (
            {"Automatic": "Blocked", "Off": "Blocked", "On": "Allowed"}.get(str(v), str(v)),
            "bad" if str(v) == "On" else "ok", f"Outbound spam policy: {v}")), "page:tool:forwarding_policy"),
        ("autoexp", "Auto-expanding archiving", _tenant("AutoExpanding", lambda v: (
            "On" if v else "Off", "none", "Whole tenant")), "page:tool:org_autoexpand"),
        ("autoarch", "Auto-enable archive at 90%", _tenant("AutoArchive", lambda v: (
            "On" if v else "Off", "none", "Whole tenant")), "page:tool:org_autoarchive"),
    ]),
]


class Tile(ctk.CTkFrame):
    def __init__(self, parent, label, command):
        super().__init__(parent, fg_color=T.PANEL, corner_radius=12, border_width=1, border_color=T.BORDER)
        self.command = command
        top = ctk.CTkFrame(self, fg_color="transparent")
        top.pack(fill="x", padx=14, pady=(12, 0))
        self.dot = W.Dot(top, 10, "#8C95A8")
        self.dot.pack(side="left", padx=(0, 8))
        ctk.CTkLabel(top, text=label, font=T.FONT_LABEL, text_color=T.MUTED, anchor="w").pack(side="left")
        ctk.CTkLabel(top, text="›", font=T.FONT_H2, text_color=T.MUTED).pack(side="right")
        self.value = ctk.CTkLabel(self, text=DASH, font=T.FONT_BIG_NUM, text_color=T.TEXT, anchor="w")
        self.value.pack(anchor="w", padx=14)
        self.note = W.WrapLabel(self, text="", font=T.FONT_SMALL, text_color=T.MUTED)
        self.note.pack(anchor="w", fill="x", padx=14, pady=(0, 12))
        self._bind_all(self)

    def _bind_all(self, w):
        w.bind("<Button-1>", lambda e: self.command(), add="+")
        w.bind("<Enter>", lambda e: self.configure(border_color=T.ACCENT), add="+")
        w.bind("<Leave>", lambda e: self.configure(border_color=T.BORDER), add="+")
        try:
            w.configure(cursor="hand2")
        except Exception:
            pass
        for c in w.winfo_children():
            self._bind_all(c)

    def show(self, value, level, note):
        self.value.configure(text=value)
        color = {"bad": "#E5484D", "warn": "#F5A524", "ok": "#30A46C"}.get(level)
        self.dot.set(color or "#8C95A8")
        self.value.configure(text_color=color if level in ("bad", "warn") else T.TEXT)
        self.note.configure(text=note or "")


class DashboardPage(Page):
    def build(self):
        self.snap = {}
        self.tiles = {}
        body = W.ScrollPage(self)
        body.pack(fill="both", expand=True, padx=18, pady=10)
        hdr = ctk.CTkFrame(body, fg_color="transparent")
        hdr.pack(fill="x", pady=(4, 0))
        ctk.CTkLabel(hdr, text="Dashboard", font=T.FONT_H1, text_color=T.TEXT).pack(side="left")
        self.refresh_btn = W.button(hdr, "↻  Refresh", self.refresh_now, width=120, height=32)
        self.refresh_btn.pack(side="right")
        self.when = ctk.CTkLabel(hdr, text="", font=T.FONT_LABEL, text_color=T.MUTED)
        self.when.pack(side="right", padx=12)
        W.WrapLabel(body, text="Your tenant at a glance. Click any tile to open the report behind it, where you can select "
                    "rows and fix what it finds. Everything here is read-only.",
                    font=T.FONT_BODY, text_color=T.MUTED).pack(anchor="w", fill="x", pady=(2, 8))

        # Things to look at (built from the red and amber tiles)
        self.look = W.panel(body)
        self.look.pack(fill="x", pady=(0, 10))
        W.section(self.look, "Things to look at").pack(anchor="w", padx=14, pady=(10, 2))
        self.look_list = ctk.CTkFrame(self.look, fg_color="transparent")
        self.look_list.pack(fill="x", padx=14, pady=(0, 10))

        for gtitle, tiles in GROUPS:
            W.section(body, gtitle).pack(anchor="w", pady=(6, 4))
            grid = ctk.CTkFrame(body, fg_color="transparent")
            grid.pack(fill="x", pady=(0, 6))
            cols = 4
            for i in range(cols):
                grid.grid_columnconfigure(i, weight=1, uniform="tiles")
            for i, (key, label, fn, action) in enumerate(tiles):
                t = Tile(grid, label, lambda a=action: self.open(a))
                t.grid(row=i // cols, column=i % cols, sticky="nsew", padx=(0 if i % cols == 0 else 8, 0), pady=(0, 8))
                self.tiles[key] = (t, fn, label, action)
        W.WrapLabel(body, text="Suspicious inbox rules and Unused mailboxes check every mailbox one by one, so they aren't "
                    "part of Refresh: they show the result of the last time you ran those reports for everyone. Click the "
                    "tile to run it now.", font=T.FONT_SMALL, text_color=T.MUTED).pack(anchor="w", fill="x", pady=(4, 10))

    # ---------------------------------------------------------------- data
    def _cache(self):
        p = self.app.profile
        return ((self.app.cfg.get("report_cache") or {}).get(p["id"]) or {}) if p else {}

    def on_show(self):
        p = self.app.profile
        self.snap = dict(((self.app.cfg.get("dashboard_cache") or {}).get(p["id"]) or {})) if p else {}
        self.render()
        e = self.app.engine
        stale = True
        if self.snap.get("when"):
            try:
                stale = (datetime.now() - datetime.fromisoformat(self.snap["when"][:19])).total_seconds() > 3600
            except ValueError:
                pass
        if p and e.exo.connected and not e.busy and stale:
            self.refresh_now()

    on_profile = on_show

    def on_connection(self):
        if self.winfo_ismapped():
            self.on_show()

    def on_report_cached(self, tool_id=None):
        self.render()

    on_cases_changed = on_report_cached
    on_service_health = on_report_cached

    def refresh_now(self):
        if not self.app.profile:
            self.app.show("connect")
            return
        self.when.configure(text="Refreshing…")
        self.snap = {"when": self.snap.get("when")}
        self.render(loading=True)
        ok = self.app.run_job("Refresh dashboard", dash.collect, self._section, on_done=self._done,
                              on_error=lambda m: self.render())
        if not ok:
            self.on_show_cached()

    def on_show_cached(self):
        p = self.app.profile
        self.snap = dict(((self.app.cfg.get("dashboard_cache") or {}).get(p["id"]) or {})) if p else {}
        self.render()

    def _section(self, key, data, err):
        if data is not None:
            self.snap[key] = data
            self.snap.pop(key + "_error", None)
        else:
            self.snap[key + "_error"] = err or "Couldn't read."
        self.render()

    def _done(self, snap):
        if not snap:
            return
        self.snap = snap
        p = self.app.profile
        if p:
            cache = dict(self.app.cfg.get("dashboard_cache") or {})
            cache[p["id"]] = snap
            self.app.cfg["dashboard_cache"] = cache
            self.app.save_config_soon()
        self.render()

    def render(self, loading=False):
        cache = self._cache()
        looks = []
        for key, (tile, fn, label, action) in self.tiles.items():
            try:
                value, level, note = fn(self.snap, cache, self.app)
            except Exception as ex:   # never let one tile break the page
                value, level, note = DASH, "none", str(ex)
            if loading and value == DASH and key not in ("rules", "unused", "cases"):
                note = "Loading…"
            tile.show(value, level, note)
            if level in ("bad", "warn"):
                looks.append((level, f"{label}: {value}", note, action))
        w = self.snap.get("when")
        if not loading:
            self.when.configure(text=f"Updated {_ago(w)}" if w else "Not refreshed yet")
        for c in self.look_list.winfo_children():
            c.destroy()
        if not looks:
            msg = ("Nothing stands out." if w else
                   "Sign in and click Refresh to fill in the numbers." if not self.app.engine.exo.connected else
                   "Click Refresh to fill in the numbers.")
            ctk.CTkLabel(self.look_list, text=msg, font=T.FONT_BODY, text_color=T.MUTED).pack(anchor="w")
        looks.sort(key=lambda x: 0 if x[0] == "bad" else 1)
        for level, head, note, action in looks:
            row = ctk.CTkFrame(self.look_list, fg_color="transparent")
            row.pack(fill="x", pady=2)
            W.Dot(row, 10, "#E5484D" if level == "bad" else "#F5A524").pack(side="left", padx=(0, 8))
            ctk.CTkLabel(row, text=head, font=T.FONT_BODY, text_color=T.TEXT).pack(side="left")
            ctk.CTkLabel(row, text="  ·  " + note if note else "", font=T.FONT_LABEL, text_color=T.MUTED).pack(side="left")
            W.button(row, "Open", lambda a=action: self.open(a), kind="secondary", width=60, height=24).pack(side="right")

    # ---------------------------------------------------------------- actions
    def open(self, action):
        if isinstance(action, str):
            self.app.show(action.split(":", 1)[1])
            return
        _, tid, values, everyone, autorun = action
        key = "tool:" + tid
        self.app.show(key)
        page = self.app.page(key)
        if hasattr(page, "preset"):
            if autorun and not self.app.engine.exo.connected:
                autorun = False
            page.preset(values, everyone=everyone, autorun=autorun)
