"""A main section (Checks, Everyday Changes, Advanced Fixes, Tenant-wide, Entra ID, SharePoint & OneDrive)
with its own list of sub-tabs.

The sub-tab list on the left scrolls and filters, so a section can hold 25+ tools.
Sub-tabs are either full pages (Mailboxes, Recoverable Items, Archive Fix, Purge
Wizard) or catalog tools (ui/pages/tool.py). Pages are created the first time
they're opened.
"""

import tkinter as tk
from datetime import datetime

import customtkinter as ctk

from core.tools_catalog import BY_ID, CATEGORIES, RISKS, TOOLS

from .. import theme as T
from .. import widgets as W
from .base import Page
from .tool import ToolPage

HOOKS = ("on_connection", "on_profile", "on_cases_changed", "on_policy_status", "on_theme", "on_busy", "on_report_cached",
         "on_favorites")


# M365 Admin Center: laid out like the admin center's menu. Most entries jump to the tool that already does the job
# in its own section ("link:<section>:<target key>"; Back returns here); Contacts and Domains live here.
M365_MENU = [
    ("Users", [("embed:tool:e_users", "Active users"), ("tool:m_contacts", None), ("tool:e_guests", "Guest users"),
               ("tool:e_deleted", "Deleted users"), ("tool:e_create", "Add a user"), ("tool:e_password", "Reset password"),
               ("tool:e_license", "Assign or remove licenses"), ("tool:e_delete", "Delete a user"),
               ("tool:offboard", "Offboard a leaver")]),
    ("Teams & groups", [("embed:tool:e_groups", "Active teams & groups"), ("tool:e_deletedgroups", "Deleted groups"),
                        ("tool:shared", "Shared mailboxes"), ("tool:shared_create", "Create a shared mailbox"),
                        ("tool:m365_create", "Create a Microsoft 365 group"), ("tool:dl_create", "Create a distribution list"),
                        ("tool:e_members", "Group members (M365 & security)"), ("tool:group_member", "Distribution list members"),
                        ("tool:t_teams", "Teams")]),
    ("Billing", [("tool:e_licenses", "Licenses"), ("tool:r_subscriptions", "Subscriptions and renewal dates")]),
    ("Settings", [("tool:m_domains", None), ("tool:domain_health", "Email domain health")]),
    ("Health", [("svchealth", "Service health")]),
]
LINK_TARGET = {}      # link key -> the key it opens (and "_embed": {m365 copy key -> tool key})
ITEM_GROUP = {}       # sub key -> heading in its section's list (M365 Admin Center)


def build_items():
    """{category key: [(sub key, title, risk, factory)]} including the full pages."""
    from .mailboxes import MailboxesPage
    from .health import HealthPage
    from .archive import ArchivePage
    from .purge import PurgePage
    items = {c["key"]: [] for c in CATEGORIES}
    items["checks"] += [("mailboxes", "Mailboxes report", "read", MailboxesPage),
                        ("health", "Recoverable Items", "read", HealthPage)]
    items["advanced"] += [("archive", "Archive Fix", "caution", ArchivePage),
                          ("purge", "Purge Wizard", "danger", PurgePage)]
    for t in TOOLS:
        items[t["cat"]].append(("tool:" + t["id"], t["title"], t["risk"],
                                (lambda parent, app, tid=t["id"]: ToolPage(parent, app, tid))))
    # Sub-tabs in alphabetical order (Reports: alphabetical within each heading, headings in their set order).
    group_order = {}
    for t in TOOLS:
        if t.get("group"):
            group_order.setdefault(t["group"], len(group_order))

    def key(item):
        t = BY_ID.get(item[0][5:]) if item[0].startswith("tool:") else None
        g = group_order.get((t or {}).get("group"), -1)
        return ((t or {}).get("pin") or 99, g, item[1].casefold().lstrip("\"'\u201c(").replace("&", "and"))
    for cat in items:
        items[cat].sort(key=key)
    # M365 Admin Center: its menu order, with headings; entries from other sections are links
    own = {k: it for it in items.get("m365", []) for k in [it[0]]}
    m365 = []
    for heading, entries in M365_MENU:
        for target, title in entries:
            if target.startswith("embed:tool:"):           # the same tool, shown here too (shares its saved runs)
                tid = target[11:]
                if tid in BY_ID:
                    k = "m365:" + target[6:]
                    m365.append((k, title, BY_ID[tid]["risk"], (lambda parent, app, tid=tid: ToolPage(parent, app, tid))))
                    ITEM_GROUP[k] = heading
                    LINK_TARGET.setdefault("_embed", {})[k] = target[6:]
                continue
            if target in own:
                k, t0, risk, f = own[target]
                m365.append((k, title or t0, risk, f))
                ITEM_GROUP[k] = heading
                continue
            t = BY_ID.get(target[5:]) if target.startswith("tool:") else None
            if target.startswith("tool:") and not t:
                continue
            lk = f"link:m365:{target}"
            LINK_TARGET[lk] = target
            ITEM_GROUP[lk] = heading
            m365.append((lk, (title or (t or {}).get("title") or target) + "  \u2197", (t or {}).get("risk", "read"), None))
    items["m365"] = m365
    return items


ITEMS = build_items()
LOCATION = {key: cat for cat, lst in ITEMS.items() for key, *_ in lst}


def real_key(key):
    """The key a list entry stands for: a link's target, or the tool an M365 copy shows (for stars, dates, Favorites)."""
    return LINK_TARGET.get(key) or (LINK_TARGET.get("_embed") or {}).get(key) or key


class CategoryPage(Page):
    def __init__(self, parent, app, cat):
        self.cat = next(c for c in CATEGORIES if c["key"] == cat)
        self.items = ITEMS[cat]
        self.subs = {}
        self.current = None
        self.btns = {}
        super().__init__(parent, app)

    def build(self):
        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(0, weight=1)
        nav = ctk.CTkFrame(self, fg_color=T.PANEL, corner_radius=0, width=270)
        nav.grid(row=0, column=0, sticky="nsw")
        nav.grid_propagate(False)
        nav.pack_propagate(False)
        r = RISKS[self.cat["risk"]]
        head = ctk.CTkFrame(nav, fg_color="transparent")
        head.pack(fill="x", padx=14, pady=(14, 2))
        W.Dot(head, 12, self.cat.get("color") or r["color"]).pack(side="left", padx=(0, 8))
        ctk.CTkLabel(head, text=self.cat["title"], font=T.FONT_H2, text_color=T.TEXT).pack(side="left")
        W.WrapLabel(nav, text=self.cat["blurb"], font=T.FONT_SMALL, text_color=T.MUTED, inset=28).pack(
            anchor="w", fill="x", padx=14)
        self.v_filter = tk.StringVar()
        e = W.Entry(nav, textvariable=self.v_filter, placeholder_text=f"Filter {len(self.items)} {'reports' if self.cat['key'] == 'reports' else 'tools'}…", height=30)
        e.pack(fill="x", padx=12, pady=(10, 6))
        self.v_filter.trace_add("write", lambda *a: self._filter())
        self.list = ctk.CTkScrollableFrame(nav, fg_color="transparent")
        self.list.pack(fill="both", expand=True, padx=4, pady=(0, 8))
        self.heads = {}
        self.stars = {}
        self.whens = {}
        last_group = None
        for key, title, risk, _ in self.items:
            group = ITEM_GROUP.get(key) or (BY_ID[key[5:]].get("group") if key.startswith("tool:") and key[5:] in BY_ID else None)
            if group and group != last_group:
                h = ctk.CTkLabel(self.list, text=group.upper(), font=T.FONT_SMALL, text_color=T.MUTED, anchor="w")
                h.pack(fill="x", padx=10, pady=(8, 0))
                self.heads[group] = h
                last_group = group
            row = ctk.CTkFrame(self.list, fg_color="transparent")
            W.Dot(row, 8, RISKS[risk]["color"]).pack(side="left", padx=(6, 2))
            b = ctk.CTkButton(row, text=title, anchor="w", height=32, corner_radius=8, font=T.FONT_LABEL,
                              fg_color="transparent", hover_color=T.NAV_HOVER, text_color=T.TEXT,
                              command=lambda k=LINK_TARGET.get(key, key): self.app.show(k))
            star = ctk.CTkLabel(row, text="\u2605", font=T.FONT_LABEL, text_color="#E2A400", width=16)
            when = ctk.CTkLabel(row, text="", font=T.FONT_SMALL, text_color=T.MUTED, width=40)
            self.whens[key] = when
            b.pack(side="left", fill="x", expand=True)
            row.pack(fill="x", pady=1)
            real = real_key(key)                  # a link stars and dates the tool it opens
            for w in (b, star):
                w.bind("<Button-3>", lambda e, k=real: self._fav_menu(e, k), add="+")
            b.bind("<Button-2>", lambda e, k=real: self._fav_menu(e, k), add="+")
            self.stars[key] = (star, b)
            tip = W.Tooltip(b)
            # long names: shorten with "…" to the space available, full name on hover
            b.bind("<Configure>", lambda e, b=b, t=title, tip=tip:
                   setattr(tip, "text", t if W.fit_button_text(b, t) else ""), add="+")
            self.btns[key] = (row, b, title)
        self.host = ctk.CTkFrame(self, fg_color="transparent", corner_radius=0)
        self.host.grid(row=0, column=1, sticky="nsew")
        self._paint_stars()
        self._paint_whens()

    # saved reports: the date of the last whole-tenant run, at the right of the list entry
    def _paint_whens(self):
        try:
            from core import saved_reports as SR
            latest = SR.all_latest((self.app.profile or {}).get("id"))
        except Exception:
            latest = {}
        now = datetime.now()
        for key, lbl in self.whens.items():
            d = latest.get(real_key(key))
            row, b, title = self.btns[key]
            if d:
                txt = f"{d:%I:%M %p}".lstrip("0").replace(" ", "").lower() if d.date() == now.date() else f"{d:%b} {d.day}"
                lbl.configure(text=txt)
                if not lbl.winfo_ismapped():
                    lbl.pack(side="right", padx=(0, 4), before=b)
                tip = getattr(lbl, "_tip", None) or W.Tooltip(lbl)
                lbl._tip = tip
                tip.text = f"Saved run: {d:%a %b %d, %Y %I:%M %p}".replace(" 0", " ")
            elif lbl.winfo_ismapped():
                lbl.pack_forget()

    def on_report_cached(self, *a):
        self._paint_whens()
        self._forward("on_report_cached", *a)

    def on_profile(self, *a):
        self._paint_whens()
        self._forward("on_profile", *a)

    # favorites: a gold star on favorite tools; right-click to add or remove
    def _paint_stars(self):
        fav = self.app.favorites
        for key, (star, b) in self.stars.items():
            if fav.is_fav(real_key(key)):
                if not star.winfo_ismapped():
                    star.pack(side="right", padx=(0, 6), before=b)
            elif star.winfo_ismapped():
                star.pack_forget()

    def _fav_menu(self, e, key):
        fav = self.app.favorites
        m = tk.Menu(self, tearoff=False, font=T.FONT_LABEL)
        if fav.is_fav(key):
            m.add_command(label="\u2605 Remove from Favorites", command=lambda: fav.toggle(key))
        else:
            m.add_command(label="\u2606 Add to Favorites", command=lambda: fav.toggle(key))
        m.add_command(label="Open", command=lambda: self.app.show(key))
        try:
            m.tk_popup(e.x_root, e.y_root)
        finally:
            m.grab_release()

    def on_favorites(self):
        self._paint_stars()
        self._forward("on_favorites")

    def _filter(self):
        q = self.v_filter.get().strip().lower()
        for key, (row, b, title) in self.btns.items():
            row.pack_forget()
        for h in self.heads.values():
            h.pack_forget()
        shown = set()
        for key, title, *_ in self.items:
            if not q or q in title.lower():
                group = ITEM_GROUP.get(key) or (BY_ID[key[5:]].get("group") if key.startswith("tool:") and key[5:] in BY_ID else None)
                if group in self.heads and group not in shown:
                    self.heads[group].pack(fill="x", padx=10, pady=(8, 0))
                    shown.add(group)
                self.btns[key][0].pack(fill="x", pady=1)

    def sub(self, key):
        if key not in self.subs:
            factory = next(f for k, _, _, f in self.items if k == key)
            self.subs[key] = factory(self.host, self.app)
        return self.subs[key]

    def select(self, key):
        if key in LINK_TARGET:                     # a link: open the tool in its own section
            self.app.show(LINK_TARGET[key])
            return
        if key not in LOCATION or LOCATION[key] != self.cat["key"]:
            return
        if self.current and self.current in self.subs:
            self.subs[self.current].pack_forget()
        page = self.sub(key)
        page.pack(fill="both", expand=True)
        self.current = key
        for k, (row, b, _) in self.btns.items():
            b.configure(fg_color=T.NAV_ACTIVE if k == key else "transparent")
        last = dict(self.app.cfg.get("last_sub") or {})
        last[self.cat["key"]] = key
        self.app.cfg["last_sub"] = last
        if hasattr(page, "on_show"):
            page.on_show()

    def on_show(self):
        if not self.current:
            last = (self.app.cfg.get("last_sub") or {}).get(self.cat["key"])
            first = next(k for k, _t, _r, f in self.items if f is not None)
            self.select(last if last in LOCATION and last not in LINK_TARGET else first)
        elif hasattr(self.subs[self.current], "on_show"):
            self.subs[self.current].on_show()

    def _forward(self, method, *args):
        for p in self.subs.values():
            if hasattr(p, method):
                try:
                    getattr(p, method)(*args)
                except Exception:
                    pass


for _h in HOOKS:
    if _h in ("on_favorites", "on_report_cached", "on_profile"):
        continue
    setattr(CategoryPage, _h, (lambda name: lambda self, *a: self._forward(name, *a))(_h))
