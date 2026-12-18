"""Service health: Microsoft 365 service status for the signed-in tenant, read from Microsoft Graph
(core/svchealth.py). The app checks it in the background every 15 minutes while Entra ID is signed in and shows a
dot in the status bar; this page shows the details, with links to the admin center and Microsoft's public status page
(both addresses can be changed in Settings, in case Microsoft moves them)."""

import tkinter as tk
import webbrowser
from datetime import datetime

import customtkinter as ctk

from core import svchealth as sh

from .. import theme as T
from .. import widgets as W
from .base import Page

LEVEL_COLOR = {"ok": "#30A46C", "warn": "#F5A524", "bad": "#E5484D", "none": "#8C95A8"}


def _when(iso):
    try:
        d = datetime.fromisoformat(str(iso).replace("Z", "+00:00"))
        d = d.astimezone() if d.tzinfo else d
    except Exception:
        return str(iso or "")
    now = datetime.now(d.tzinfo) if d.tzinfo else datetime.now()
    mins = int((now - d).total_seconds() // 60)
    if 0 <= mins < 1:
        return "just now"
    if 0 <= mins < 60:
        return f"{mins} min ago"
    if 0 <= mins < 60 * 24:
        return f"{mins // 60} h {mins % 60} min ago"
    return d.strftime("%b %d, %I:%M %p").replace(" 0", " ")


def service_level(code):
    return "bad" if code in sh.RED else "warn" if code in sh.AMBER else "ok" if code in (
        "serviceOperational", "serviceRestored", "postIncidentReviewPublished", "falsePositive", "resolved") else "warn"


class ServiceHealthPage(Page):
    def build(self):
        body = W.ScrollPage(self)
        body.pack(fill="both", expand=True, padx=18, pady=12)
        self.body = body
        hdr = ctk.CTkFrame(body, fg_color="transparent")
        hdr.pack(fill="x", pady=(4, 0))
        ctk.CTkLabel(hdr, text="Service health", font=T.FONT_H1, text_color=T.TEXT).pack(side="left")
        self.b_refresh = W.button(hdr, "↻  Refresh", lambda: self.app.check_service_health(manual=True),
                                  width=110, height=32)
        self.b_refresh.pack(side="right")
        W.button(hdr, "Microsoft public status", lambda: self._open("health_public_url", sh.PUBLIC_URL),
                 kind="secondary", width=170, height=32).pack(side="right", padx=6)
        W.button(hdr, "Open in admin center", lambda: self._open("health_admin_url", sh.ADMIN_URL),
                 kind="secondary", width=160, height=32).pack(side="right")
        self.when = ctk.CTkLabel(hdr, text="", font=T.FONT_LABEL, text_color=T.MUTED)
        self.when.pack(side="right", padx=12)
        W.WrapLabel(body, text="Is it us or is it Microsoft? This is the same information as Service health in the "
                    "Microsoft 365 admin center, for the account you're signed in to. The Workbench checks it every "
                    "15 minutes while you're signed in to Entra ID, and the dot in the status bar turns amber for an "
                    "advisory or red for an incident on the services you watch. Read-only.",
                    font=T.FONT_BODY, text_color=T.MUTED).pack(anchor="w", fill="x", pady=(2, 8))

        # Banner
        self.banner = ctk.CTkFrame(body, fg_color=T.PANEL, corner_radius=12, border_width=1, border_color=T.BORDER)
        self.banner.pack(fill="x", pady=(0, 10))
        brow = ctk.CTkFrame(self.banner, fg_color="transparent")
        brow.pack(fill="x", padx=16, pady=14)
        self.b_dot = W.Dot(brow, 16)
        self.b_dot.pack(side="left", padx=(0, 12))
        self.b_text = W.WrapLabel(brow, text="", font=T.FONT_H3, text_color=T.TEXT, inset=360)
        self.b_text.pack(side="left", fill="x", expand=True)
        self.b_action = ctk.CTkFrame(brow, fg_color="transparent", width=1, height=1)
        self.b_action.pack(side="right")

        # Issues
        p = W.panel(body)
        p.pack(fill="x", pady=6)
        hdr = ctk.CTkFrame(p, fg_color="transparent")
        hdr.pack(fill="x", padx=16, pady=(12, 0))
        W.section(hdr, "Open incidents and advisories").pack(side="left")
        ctk.CTkLabel(p, text="Incidents (red) mean users can't use something. Advisories (amber) are limited or partial "
                     "problems, often with a workaround.", font=T.FONT_SMALL, text_color=T.MUTED).pack(anchor="w", padx=16)
        self.issue_box = ctk.CTkFrame(p, fg_color="transparent")
        self.issue_box.pack(fill="x", padx=16, pady=(6, 12))

        # Services
        p = W.panel(body)
        p.pack(fill="x", pady=6)
        hdr = ctk.CTkFrame(p, fg_color="transparent")
        hdr.pack(fill="x", padx=16, pady=(12, 4))
        W.section(hdr, "Services").pack(side="left")
        self.v_all = tk.BooleanVar(value=bool(self.app.cfg.get("health_watch_all")))
        ctk.CTkCheckBox(hdr, text="Watch every service (not just Exchange, Entra ID, SharePoint, OneDrive, Teams, "
                        "Purview, Defender and the Microsoft 365 suite)", variable=self.v_all, font=T.FONT_LABEL,
                        command=self._watch_all).pack(side="left", padx=16)
        self.svc_box = ctk.CTkFrame(p, fg_color="transparent")
        self.svc_box.pack(fill="x", padx=16, pady=(0, 12))
        self._expanded = set()

    # ------------------------------------------------------------------ data
    def on_show(self):
        h = self.app.svc_health
        if self.app.engine.graph.connected and not h["running"] and (
                not h["checked"] or (datetime.now() - h["checked"]).total_seconds() > 300):
            self.app.check_service_health()
        self.render()

    def on_service_health(self):
        if self.winfo_ismapped():         # a hidden page renders when it's shown (on_show)
            self.render()

    on_connection = on_service_health
    on_profile = on_service_health

    def _open(self, key, default):
        webbrowser.open((self.app.cfg.get(key) or "").strip() or default)

    def _watch_all(self):
        self.app.cfg["health_watch_all"] = bool(self.v_all.get())
        self.app.save_config_soon()
        self.app._paint_health()
        self.render()

    def render(self):
        app, h = self.app, self.app.svc_health
        data = h["data"]
        watch_all = bool(app.cfg.get("health_watch_all"))
        connected = app.engine.graph.connected
        if h["running"]:
            self.when.configure(text="Checking…")
        elif h["checked"]:
            self.when.configure(text="Checked " + _when(h["checked"].isoformat()))
        else:
            self.when.configure(text="")
        # banner
        for w in self.b_action.winfo_children():
            w.destroy()
        level, short, long = app.health_summary()
        if data is None and not connected:
            level, long = "none", ("Sign in to Entra ID to see service health for your tenant. It needs an admin role "
                                   "that can read service health (Global Reader, Service Support Administrator or any "
                                   "service admin). Microsoft public status shows big outages without signing in.")
            W.button(self.b_action, "Sign in to Entra ID", lambda: app.connect_all(["graph"], title="Sign in to Entra ID"),
                     width=150, height=30).pack()
        elif data is None and h["error"]:
            level, long = "none", "Couldn't read service health. " + h["error"]
        elif data is None:
            level, long = "none", "Checking service health…"
        elif level == "ok":
            long = "All good. " + long
        self.b_dot.set(LEVEL_COLOR.get(level, LEVEL_COLOR["none"]), T.pick(T.PANEL, W.mode()))
        self.banner.configure(border_color=LEVEL_COLOR[level] if level in ("warn", "bad") else T.BORDER)
        self.b_text.configure(text=long)
        if data is not None and h["error"]:
            self.b_text.configure(text=long + "  (The last check failed, so this may be out of date: " + h["error"][:120] + ")")

        # issues
        for w in self.issue_box.winfo_children():
            w.destroy()
        rel = lambda svc: watch_all or sh.watched_name(svc)
        issues = [i for i in (data or {}).get("issues", []) if rel(i.get("service"))]
        other = [i for i in (data or {}).get("issues", []) if not rel(i.get("service"))]
        if data is None:
            ctk.CTkLabel(self.issue_box, text="—", font=T.FONT_LABEL, text_color=T.MUTED).pack(anchor="w")
        elif not issues:
            ctk.CTkLabel(self.issue_box, text="None for the services you watch.", font=T.FONT_LABEL,
                         text_color=T.MUTED).pack(anchor="w")
        for i in issues:
            self._issue(i)
        if other:
            ctk.CTkLabel(self.issue_box, text=f"+ {len(other)} more for services you don't watch: " +
                         ", ".join(sorted({o['service'] for o in other})) + ". Tick Watch every service to see them.",
                         font=T.FONT_SMALL, text_color=T.MUTED).pack(anchor="w", pady=(4, 0))

        # services
        for w in self.svc_box.winfo_children():
            w.destroy()
        svcs = [s for s in (data or {}).get("services", []) if rel(s["service"])]
        if not svcs:
            ctk.CTkLabel(self.svc_box, text="—", font=T.FONT_LABEL, text_color=T.MUTED).pack(anchor="w")
            return
        open_for = {}
        for i in (data or {}).get("issues", []):
            open_for[i["service"]] = open_for.get(i["service"], 0) + 1
        grid = ctk.CTkFrame(self.svc_box, fg_color="transparent")
        grid.pack(fill="x")
        cols = 3
        for c in range(cols):
            grid.grid_columnconfigure(c, weight=1, uniform="svc")
        svcs.sort(key=lambda s: ({"bad": 0, "warn": 1, "ok": 2}[service_level(s["status"])], s["service"].lower()))
        for n, s in enumerate(svcs):
            lv = service_level(s["status"])
            cell = ctk.CTkFrame(grid, fg_color=T.PANEL_ALT, corner_radius=8)
            cell.grid(row=n // cols, column=n % cols, sticky="ew", padx=(0 if n % cols == 0 else 6, 0), pady=3)
            W.Dot(cell, 10, LEVEL_COLOR[lv]).pack(side="left", padx=(10, 8), pady=10)
            box = ctk.CTkFrame(cell, fg_color="transparent")
            box.pack(side="left", fill="x", expand=True, pady=4)
            ctk.CTkLabel(box, text=s["service"], font=T.FONT_LABEL, text_color=T.TEXT, anchor="w", height=18).pack(anchor="w")
            note = sh.status_text(s["status"])
            if open_for.get(s["service"]):
                k = open_for[s["service"]]
                note += f" · {k} open issue" + ("s" if k != 1 else "")
            ctk.CTkLabel(box, text=note, font=T.FONT_SMALL, text_color=LEVEL_COLOR[lv] if lv != "ok" else T.MUTED,
                         anchor="w", height=16).pack(anchor="w")

    def _issue(self, i):
        lv = sh.issue_level(i)
        f = ctk.CTkFrame(self.issue_box, fg_color=T.PANEL_ALT, corner_radius=8)
        f.pack(fill="x", pady=3)
        ctk.CTkFrame(f, width=5, height=10, corner_radius=3, fg_color=LEVEL_COLOR[lv]).pack(side="left", fill="y",
                                                                                          padx=(6, 10), pady=8)
        mid = ctk.CTkFrame(f, fg_color="transparent")
        mid.pack(side="left", fill="both", expand=True, pady=8)
        top = ctk.CTkFrame(mid, fg_color="transparent")
        top.pack(fill="x")
        W.Pill(top, "Incident" if lv == "bad" else "Advisory", LEVEL_COLOR[lv]).pack(side="left")
        ctk.CTkLabel(top, text=f"  {i['id']}  ·  {sh.watched_name(i['service']) or i['service']}  ·  "
                     f"{sh.status_text(i['status'])}", font=T.FONT_SMALL, text_color=T.MUTED).pack(side="left")
        ctk.CTkLabel(top, text=f"Started {_when(i['start'])}  ·  updated {_when(i['updated'])}", font=T.FONT_SMALL,
                     text_color=T.MUTED).pack(side="right", padx=10)
        W.WrapLabel(mid, text=i["title"], font=T.FONT_H3, text_color=T.TEXT, inset=420).pack(anchor="w", fill="x", pady=(4, 0))
        if i.get("impact") and i["impact"] != i["title"]:
            W.WrapLabel(mid, text=i["impact"], font=T.FONT_SMALL, text_color=T.TEXT, inset=420).pack(anchor="w", fill="x")
        latest = (i.get("latest") or "").strip()
        if latest:
            exp = i["id"] in self._expanded
            short = latest if exp or len(latest) <= 420 else latest[:420].rsplit(" ", 1)[0] + "…"
            W.WrapLabel(mid, text=("Latest update" + (f" ({_when(i['latestwhen'])})" if i.get("latestwhen") else "")
                                   + ": " + short), font=T.FONT_SMALL, text_color=T.MUTED, inset=420).pack(anchor="w", fill="x",
                                                                                                         pady=(4, 0))
        right = ctk.CTkFrame(f, fg_color="transparent")
        right.pack(side="right", padx=10, pady=8, anchor="n")
        if latest and len(latest) > 420:
            W.button(right, "Less" if i["id"] in self._expanded else "More", lambda iid=i["id"]: self._toggle(iid),
                     kind="secondary", width=70, height=26).pack(pady=(0, 4))
        W.button(right, "Copy ID", lambda iid=i["id"]: self._copy(iid), kind="secondary", width=70, height=26).pack()

    def _toggle(self, iid):
        self._expanded ^= {iid}
        self.render()

    def _copy(self, iid):
        self.clipboard_clear()
        self.clipboard_append(iid)
        self.app.notify(f"Copied {iid}. Search for it in the admin center's Service health page.", seconds=6)
