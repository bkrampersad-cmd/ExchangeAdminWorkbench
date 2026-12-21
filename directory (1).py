"""1.6.0: user and group detail windows (Entra ID Admin Center › Users / Groups, M365 Admin Center, Teams).

UserDetail shows a person like the Entra admin center's Overview and offers every tool that works on one person; each
button opens that tool with the person filled in (read-only ones run straight away), and Back returns to the list.
GroupDetail lists owners and members, adds and removes people (Graph for Microsoft 365 and security groups, Exchange
for distribution lists and mail-enabled security groups) and links to the Teams tools for a team.
"""

import tkinter as tk
from datetime import datetime

import customtkinter as ctk

from core import directory as D

from . import theme as T
from . import widgets as W


def _date(iso):
    if not iso:
        return ""
    try:
        d = datetime.fromisoformat(str(iso).replace("Z", "+00:00"))
        return f"{d:%b %d, %Y %I:%M %p}".replace(" 0", " ")
    except Exception:
        return str(iso)


def _place(win, parent, w, h):
    top = parent.winfo_toplevel()
    try:
        sc = win._get_window_scaling() or 1.0
    except Exception:
        sc = 1.0
    x = top.winfo_rootx() + max(0, (top.winfo_width() - int(w * sc)) // 2)
    y = top.winfo_rooty() + max(0, (top.winfo_height() - int(h * sc)) // 5)
    win.geometry(f"{w}x{h}+{x}+{y}")
    win.transient(top)


def open_detail(app, parent, kind, row):
    """Open the window for a row of Users (kind "user") or Groups / All teams (kind "group")."""
    if kind == "user":
        ident = row.get("Id") or row.get("User") or row.get("UserId")
        if not ident:
            return
        app.run_job(f"User details: {row.get('Name') or row.get('User')}", _load, D.user_detail(ident),
                    on_done=lambda d: UserDetail(parent, app, d), need="graph")
    else:
        gid = row.get("Id") or row.get("GroupId") or row.get("TeamId")
        if not gid:
            return
        app.run_job(f"Group details: {row.get('Group') or row.get('Team')}", _load, D.group_detail(gid),
                    on_done=lambda d: GroupDetail(parent, app, d), need="graph")


def _load(ctx, built):
    from core.workflows import require_graph
    require_graph(ctx)
    res = ctx.run(ctx.graph, built, json_out=True, strict=True, kb_op="directory")
    return res.first() or {}


def _badge(parent, text, color):
    return ctk.CTkLabel(parent, text=f"  {text}  ", font=T.FONT_SMALL, text_color="#FFFFFF", fg_color=color,
                        corner_radius=9, height=20)


def _kv(grid, r, label, value, copy=False):
    ctk.CTkLabel(grid, text=label, font=T.FONT_LABEL, text_color=T.MUTED, anchor="w").grid(row=r, column=0, sticky="nw", padx=(0, 14), pady=2)
    v = W.WrapLabel(grid, text=str(value) if value not in (None, "") else "–", font=T.FONT_LABEL, text_color=T.TEXT,
                    anchor="w", justify="left", inset=190)
    v.grid(row=r, column=1, sticky="ew", pady=2)
    if copy and value:
        b = ctk.CTkButton(grid, text="⧉", width=26, height=22, fg_color="transparent", hover_color=T.NAV_HOVER,
                          text_color=T.MUTED, font=T.FONT_LABEL,
                          command=lambda: (grid.clipboard_clear(), grid.clipboard_append(str(value))))
        b.grid(row=r, column=2, sticky="n")
        W.Tooltip(b, "Copy")


class UserDetail(W.Window):
    def __init__(self, parent, app, d):
        super().__init__(parent, show_delay=60)
        self.app, self.d = app, d
        self.upn = d.get("Upn") or d.get("Mail")
        self.title(f"{d.get('Name')} – user details")
        self.configure(fg_color=T.BG)
        _place(self, parent, 900, 720)
        self.minsize(720, 520)
        body = W.ScrollPage(self)
        body.pack(fill="both", expand=True, padx=14, pady=10)

        head = ctk.CTkFrame(body, fg_color="transparent")
        head.pack(fill="x", pady=(0, 8))
        initials = "".join(w[0] for w in (d.get("Name") or "?").split()[:2]).upper()
        ctk.CTkLabel(head, text=initials, width=64, height=64, corner_radius=32, fg_color="#8E4EC6", text_color="#FFFFFF",
                     font=T.FONT_H1).pack(side="left", padx=(0, 14))
        info = ctk.CTkFrame(head, fg_color="transparent")
        info.pack(side="left", fill="x", expand=True)
        ctk.CTkLabel(info, text=d.get("Name") or "", font=T.FONT_H1, text_color=T.TEXT, anchor="w").pack(anchor="w")
        ctk.CTkLabel(info, text=self.upn or "", font=T.FONT_BODY, text_color=T.MUTED, anchor="w").pack(anchor="w")
        badges = ctk.CTkFrame(info, fg_color="transparent")
        badges.pack(anchor="w", pady=(4, 0))
        _badge(badges, d.get("Type") or "Member", "#5B6478").pack(side="left", padx=(0, 6))
        _badge(badges, "Sign-in allowed" if d.get("Enabled") else "Sign-in blocked",
               T.LEVEL_COLORS["ok"] if d.get("Enabled") else T.LEVEL_COLORS["over"]).pack(side="left", padx=(0, 6))
        if d.get("Synced"):
            _badge(badges, "Synced from on-premises AD", "#3D85F7").pack(side="left", padx=(0, 6))
        if not (d.get("Licenses") or []):
            _badge(badges, "Unlicensed", "#E2A400").pack(side="left")

        cols = ctk.CTkFrame(body, fg_color="transparent")
        cols.pack(fill="x")
        cols.grid_columnconfigure((0, 1), weight=1, uniform="c")
        left = W.panel(cols)
        left.grid(row=0, column=0, sticky="nsew", padx=(0, 6))
        right = W.panel(cols)
        right.grid(row=0, column=1, sticky="nsew", padx=(6, 0))

        W.section(left, "Basic info").pack(anchor="w", padx=12, pady=(10, 4))
        g = ctk.CTkFrame(left, fg_color="transparent")
        g.pack(fill="x", padx=12, pady=(0, 10))
        g.grid_columnconfigure(1, weight=1)
        rows = [("User principal name", self.upn, True), ("Email", d.get("Mail"), True), ("Object ID", d.get("Id"), True),
                ("Created", _date(d.get("Created")), False), ("Job title", d.get("Title"), False),
                ("Department", d.get("Department"), False), ("Manager", d.get("Manager"), False),
                ("Office", d.get("Office"), False), ("Phone", d.get("Phone"), False), ("Mobile", d.get("Mobile"), False),
                ("Usage location", d.get("Location"), False), ("Password changed", _date(d.get("PasswordChanged")), False)]
        for i, (k, v, c) in enumerate(rows):
            _kv(g, i, k, v, c)

        W.section(right, "Sign-ins").pack(anchor="w", padx=12, pady=(10, 4))
        g2 = ctk.CTkFrame(right, fg_color="transparent")
        g2.pack(fill="x", padx=12)
        g2.grid_columnconfigure(1, weight=1)
        if d.get("SignInKnown"):
            _kv(g2, 0, "Last interactive", _date(d.get("LastSignIn")) or "Never")
            _kv(g2, 1, "Last non-interactive", _date(d.get("LastNonInteractive")) or "Never")
        else:
            _kv(g2, 0, "Last sign-in", "Needs Entra ID P1 (or the sign-in log)")
        W.section(right, "Access").pack(anchor="w", padx=12, pady=(10, 4))
        g3 = ctk.CTkFrame(right, fg_color="transparent")
        g3.pack(fill="x", padx=12, pady=(0, 10))
        g3.grid_columnconfigure(1, weight=1)
        lic, grp, roles, meth = d.get("Licenses") or [], d.get("Groups") or [], d.get("Roles") or [], d.get("Methods") or []
        _kv(g3, 0, f"Licenses ({len(lic)})", "; ".join(lic))
        _kv(g3, 1, f"Groups ({len(grp)})", "; ".join(grp[:12]) + (f"; +{len(grp) - 12} more" if len(grp) > 12 else ""))
        _kv(g3, 2, f"Admin roles ({len(roles)})", "; ".join(roles) or "None")
        _kv(g3, 3, "Sign-in methods", "; ".join(meth) or "Password only (no MFA method registered)")
        al = [a for a in (d.get("Aliases") or []) if a.lower() != (d.get("Mail") or "").lower()]
        if al:
            _kv(g3, 4, f"Email aliases ({len(al)})", "\n".join(al))

        # Everything you can do for this person: each opens its tool with them filled in.
        acts = W.panel(body)
        acts.pack(fill="x", pady=(10, 4))
        W.section(acts, "Do something for this person").pack(anchor="w", padx=12, pady=(10, 0))
        W.WrapLabel(acts, text="Each button opens the tool with this person filled in (checks run straight away; changes "
                    "wait for you to confirm). Back returns to the list.", font=T.FONT_SMALL, text_color=T.MUTED,
                    inset=30).pack(anchor="w", fill="x", padx=12)
        groups = [
            ("Sign-in & security", [("Authentication methods", "e_methods", True), ("Require MFA re-register", "e_reregister", False),
                                    ("Reset password", "e_password", False), ("Temporary Access Pass", "e_tap", False),
                                    ("Block or allow sign-in", "e_signin", False), ("Sign-in log", "e_signins", True),
                                    ("Why can't they sign in?", "e_whysignin", True), ("Compromised account", "e_compromised", False)]),
            ("Account", [("Edit details", "e_edit", False), ("Change sign-in name", "e_upn", False),
                         ("Licenses", "e_license", False), ("Groups they're in", "e_usergroups", True),
                         ("Teams they're in", "t_userteams", True), ("Password expiration", "e_pwdexpire", False)]),
            ("Mail & files", [("Mailbox details", "@mailbox", False), ("What can they access?", "access_by_user", True),
                              ("Why isn't mail arriving?", "mail_why", True), ("Open their OneDrive", "s_odaccess", False)]),
            ("Leaving", [("Offboard a leaver", "offboard", False), ("Delete user", "e_delete", False)]),
        ]
        from core.tools_catalog import BY_ID
        for heading, items in groups:
            row = ctk.CTkFrame(acts, fg_color="transparent")
            row.pack(fill="x", padx=12, pady=(6, 0))
            ctk.CTkLabel(row, text=heading.upper(), font=T.FONT_SMALL, text_color=T.MUTED, anchor="w").pack(anchor="w")
            flow = ctk.CTkFrame(row, fg_color="transparent")         # 4 per line, so nothing runs off the edge
            flow.pack(fill="x")
            flow.grid_columnconfigure((0, 1, 2, 3), weight=1, uniform="a")
            items = [it for it in items if it[1] == "@mailbox" or it[1] in BY_ID]
            for i, (label, tid, run) in enumerate(items):
                danger = tid in ("e_delete", "offboard", "e_compromised")
                b = W.button(flow, label, lambda tid=tid, run=run: self.go(tid, run),
                             kind="danger" if danger else "secondary", height=28)
                b.grid(row=i // 4, column=i % 4, sticky="ew", padx=(0, 6), pady=3)
        ctk.CTkFrame(acts, fg_color="transparent", height=8).pack()
        bar = ctk.CTkFrame(self, fg_color="transparent")
        bar.pack(fill="x", padx=14, pady=(0, 10))
        W.button(bar, "Close", self.destroy, kind="secondary", width=90).pack(side="right")
        W.button(bar, "Refresh", self.refresh, kind="secondary", width=90).pack(side="right", padx=6)

    def go(self, tid, run):
        if tid == "@mailbox":
            self.destroy()
            self.app.show("mailboxes")
            self.app.page("mailboxes").view_one(self.d.get("Mail") or self.upn)
            return
        key = "tool:" + tid
        self.destroy()
        self.app.show(key)
        page = self.app.page(key)
        field = next((f["key"] for f in page.tool["fields"] if f["kind"] == "users"), "targets")
        page.preset({field: self.upn}, autorun=run)

    def refresh(self):
        parent = self.master
        self.destroy()
        open_detail(self.app, parent, "user", {"Id": self.d.get("Id"), "Name": self.d.get("Name")})


class GroupDetail(W.Window):
    def __init__(self, parent, app, d):
        super().__init__(parent, show_delay=60)
        self.app, self.d, self.parent_page = app, d, parent
        self.title(f"{d.get('Name')} – group details")
        self.configure(fg_color=T.BG)
        _place(self, parent, 900, 680)
        self.minsize(720, 480)
        head = ctk.CTkFrame(self, fg_color="transparent")
        head.pack(fill="x", padx=16, pady=(12, 4))
        ctk.CTkLabel(head, text=d.get("Name") or "", font=T.FONT_H1, text_color=T.TEXT, anchor="w").pack(anchor="w")
        sub = " · ".join(x for x in (d.get("Email"), d.get("Kind") + (" (team)" if d.get("Team") else ""),
                                          d.get("Privacy"), ("created " + _date(d.get("Created"))[:12]) if d.get("Created") else "") if x)
        ctk.CTkLabel(head, text=sub, font=T.FONT_BODY, text_color=T.MUTED, anchor="w").pack(anchor="w")
        if d.get("Description"):
            W.WrapLabel(head, text=d["Description"], font=T.FONT_SMALL, text_color=T.MUTED).pack(anchor="w", fill="x")
        self.readonly = ""
        if d.get("Dynamic"):
            self.readonly = "Dynamic group: Entra adds and removes members by its rule" + (f" ({d['Rule']})" if d.get("Rule") else "") + "."
        elif d.get("Synced"):
            self.readonly = "Synced from on-premises Active Directory: change its members there."
        if self.readonly:
            W.WrapLabel(head, text="ℹ " + self.readonly, font=T.FONT_LABEL, text_color="#B7791F").pack(anchor="w", fill="x", pady=(4, 0))

        people = d.get("People") or []
        owners = [p for p in people if p["Role"] == "Owner"]
        members = [p for p in people if p["Role"] == "Member"]
        bar = ctk.CTkFrame(self, fg_color="transparent")
        bar.pack(fill="x", padx=16, pady=(6, 4))
        self.v_show = tk.StringVar(value=f"Members ({len(members)})")
        self.opts = {f"Members ({len(members)})": members, f"Owners ({len(owners)})": owners, f"Everyone ({len(people)})": people}
        ctk.CTkSegmentedButton(bar, values=list(self.opts), variable=self.v_show, command=lambda _v: self._fill()).pack(side="left")
        if d.get("Team"):
            W.button(bar, "Team channels ↗", lambda: self._tool("t_channels", {"team": d.get("Email") or d.get("Name")}, True),
                     kind="secondary", height=28).pack(side="right")
            W.button(bar, "Team roles ↗", lambda: self._tool("t_members", {"team": d.get("Email") or d.get("Name")}, True),
                     kind="secondary", height=28).pack(side="right", padx=6)
        cols = [{"key": "Name", "title": "Name", "width": 220}, {"key": "Email", "title": "Email / sign-in name", "width": 280},
                {"key": "Role", "title": "Role", "width": 80}, {"key": "Type", "title": "Type", "width": 90}]
        self.table = W.DataTable(self, cols, "group_detail", app, height=12)
        self.table.pack(fill="both", expand=True, padx=16, pady=4)

        foot = ctk.CTkFrame(self, fg_color="transparent")
        foot.pack(fill="x", padx=16, pady=(4, 12))
        self.v_add = tk.StringVar()
        e = W.Entry(foot, textvariable=self.v_add, width=280, height=30, placeholder_text="Add people (sign-in names, comma-separated)")
        e.pack(side="left")
        self.v_role = tk.StringVar(value="Member")
        ctk.CTkSegmentedButton(foot, values=["Member", "Owner"], variable=self.v_role).pack(side="left", padx=6)
        self.b_add = W.button(foot, "Add", self.add, width=70, height=30)
        self.b_add.pack(side="left")
        self.b_rm = W.button(foot, "Remove selected", self.remove, kind="danger", width=140, height=30)
        self.b_rm.pack(side="left", padx=6)
        W.button(foot, "Close", self.destroy, kind="secondary", width=80, height=30).pack(side="right")
        if self.readonly:
            for b in (self.b_add, self.b_rm):
                b.configure(state="disabled")
        self._fill()

    def _fill(self):
        self.table.clear()
        for i, p in enumerate(self.opts.get(self.v_show.get()) or []):
            self.table.upsert(str(i), p)
        self.table.autosize()

    def _tool(self, tid, values, run):
        self.destroy()
        key = "tool:" + tid
        self.app.show(key)
        self.app.page(key).preset(values, autorun=run)

    def _change(self, pairs, add, labels=None):
        """pairs: [(person, role)]; labels: {person id: email} for the confirmation text"""
        if not pairs:
            return
        steps = [D.group_change(self.d, p, r, add, label=(labels or {}).get(p)) for p, r in pairs]
        verb = "Add" if add else "Remove"
        text = (f"{verb} {len(pairs)} {'person' if len(pairs) == 1 else 'people'} {'to' if add else 'from'} {self.d.get('Name')}?\n\n"
                "Commands:\n  " + "\n  ".join(s[2] for s in steps[:6]) + ("\n  …" if len(steps) > 6 else ""))
        if not W.confirm(self, f"{verb} people", text, verb):
            return
        need = "exo" if steps[0][0] == "exo" else "graph"

        def job(ctx):
            from core.workflows import require_exo, require_graph
            (require_exo if need == "exo" else require_graph)(ctx)
            out = []
            for (sess, s, disp), (p, r) in zip(steps, pairs):
                ctx.check()
                res = ctx.run(ctx.exo if sess == "exo" else ctx.graph, (s, disp), strict=True, kb_op="groups")
                out.append((p, r, res.ok, res.errors[0] if res.errors else ""))
            return out

        def done(out):
            bad = [f"{(labels or {}).get(p, p)}: {e}" for p, r, ok, e in out if not ok]
            good = len(out) - len(bad)
            self.app.engine.log("ok" if not bad else "warn", "Workbench",
                                f"{self.d.get('Name')}: {verb.lower()}d {good} of {len(out)}" + ("" if not bad else " – " + "; ".join(bad)))
            if bad:
                W.message(self, "Some changes didn't work", "\n".join(bad[:8]), "warn")
            parent = self.parent_page
            self.destroy()
            open_detail(self.app, parent, "group", {"Id": self.d.get("Id"), "Group": self.d.get("Name")})
        self.app.run_job(f"{verb} people: {self.d.get('Name')}", job, on_done=done, need=need)

    def add(self):
        people = [x.strip() for x in self.v_add.get().replace(";", ",").replace("\n", ",").split(",") if x.strip()]
        if not people:
            W.message(self, "Add people", "Type one or more sign-in names (comma-separated) first.")
            return
        self._change([(p, self.v_role.get()) for p in people], True)

    def remove(self):
        sel = self.table.selected()
        if not sel:
            W.message(self, "Remove people", "Select one or more people in the list first.")
            return
        exch = self.d.get("Kind") in ("Distribution list", "Mail-enabled security")
        pairs = [((r.get("Email") if exch else r.get("Id")) or r.get("Email"), r.get("Role")) for r in sel]
        self._change(pairs, False, labels={(r.get("Id") or ""): (r.get("Email") or r.get("Name")) for r in sel})
