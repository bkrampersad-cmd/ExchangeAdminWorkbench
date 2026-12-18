"""Favorites: your most-used tools as cards, under your own headings. Drag ⠿ to reorder or move between headings."""

import tkinter as tk
from datetime import datetime

import customtkinter as ctk

from core.tools_catalog import BY_ID, CATEGORIES, RISKS

from .. import theme as T
from .. import widgets as W
from .base import Page

PAGE_SUMMARIES = {
    "mailboxes": "Sizes, quotas, sign-in activity, forwarding and email addresses for every mailbox.",
    "health": "Recoverable Items size and DiscoveryHolds for one mailbox or the whole company.",
    "archive": "Fix archives that aren't working: enable, auto-expanding, start the Managed Folder Assistant.",
    "purge": "Step-by-step Recoverable Items purge for mailboxes stuck on a hold.",
}
CAT_COLOR = {"checks": "#30A46C", "changes": "#3D85F7", "advanced": "#F76B15", "tenant": "#E5484D",
             "entra": "#8E4EC6", "sharepoint": "#12A594", "reports": "#0090FF", "m365": "#D6336C", "teams": "#5B5FC7"}


def key_info(key):
    """Title, summary, risk, section and color for a sub-tab key."""
    from .category import ITEMS, LOCATION
    cat = LOCATION.get(key)
    title, risk = key, "read"
    for k, t, r, _ in ITEMS.get(cat, []):
        if k == key:
            title, risk = t, r
    tool = BY_ID.get(key[5:]) if key.startswith("tool:") else None
    summary = (tool or {}).get("summary") or PAGE_SUMMARIES.get(key, "")
    section = next((c["title"] for c in CATEGORIES if c["key"] == cat), "")
    return {"title": title, "summary": summary, "risk": risk, "cat": cat, "section": section,
            "color": CAT_COLOR.get(cat, "#8C95A8"), "tool": tool}


def describe_values(key, values):
    """Short text for saved inputs: 'Mailboxes: bcarter@…; Days back: 7'."""
    tool = BY_ID.get(key[5:]) if key.startswith("tool:") else None
    if not tool or not values:
        return ""
    bits = []
    for f in tool["fields"]:
        v = values.get(f["key"])
        if values.get(f["key"] + "__all"):
            bits.append(f"{f['label']}: everyone")
            continue
        if v in (None, "", False) or f["kind"] == "password":
            continue
        txt = "Yes" if v is True else " ".join(str(v).split())
        short = txt[:40] + ("\u2026" if len(txt) > 40 else "")
        bits.append(f"{f['label'].split(' (')[0]}: {short}")
    return "; ".join(bits)


def when(iso):
    if not iso:
        return "Not run yet"
    try:
        d = datetime.fromisoformat(iso)
    except Exception:
        return ""
    t = d.strftime("%I:%M %p").lstrip("0")
    if d.date() == datetime.now().date():
        return f"Last run today {t}"
    return f"Last run {d.strftime('%b %d').replace(' 0', ' ')}, {t}"


def pick_tool(parent, title_text="Add a favorite"):
    """A searchable list of every section's sub-tabs. Returns the chosen key or None."""
    from .category import ITEMS
    d = W._Dialog(parent, title_text, 560, 600)
    ctk.CTkLabel(d, text=title_text, font=T.FONT_H2, text_color=T.TEXT).pack(anchor="w", padx=20, pady=(16, 4))
    var = tk.StringVar()
    e = W.Entry(d, textvariable=var, placeholder_text="Type to filter…", height=34)
    e.pack(fill="x", padx=20, pady=(0, 8))
    box = ctk.CTkScrollableFrame(d, fg_color="transparent")
    box.pack(fill="both", expand=True, padx=12)
    bar = ctk.CTkFrame(d, fg_color="transparent")
    bar.pack(side="bottom", fill="x", padx=20, pady=12)
    W.button(bar, "Cancel", d.destroy, kind="secondary", width=100).pack(side="right")

    def fill(*_):
        for w in box.winfo_children():
            w.destroy()
        q = var.get().strip().lower()
        for c in CATEGORIES:
            items = [(k, t) for k, t, *_ in ITEMS.get(c["key"], [])
                     if not k.startswith(("link:", "m365:")) and (not q or q in t.lower())]
            if not items:
                continue
            ctk.CTkLabel(box, text=c["title"].upper(), font=T.FONT_SMALL, text_color=T.MUTED).pack(anchor="w", pady=(8, 0))
            for k, t in items:
                row = ctk.CTkFrame(box, fg_color="transparent")
                row.pack(fill="x")
                ctk.CTkFrame(row, width=4, height=18, corner_radius=2, fg_color=CAT_COLOR.get(c["key"], T.MUTED)).pack(side="left", padx=(2, 6))
                ctk.CTkButton(row, text=t, anchor="w", height=28, fg_color="transparent", hover_color=T.NAV_HOVER,
                              text_color=T.TEXT, font=T.FONT_LABEL,
                              command=lambda k=k: (setattr(d, "result", k), d.destroy())).pack(side="left", fill="x", expand=True)
    var.trace_add("write", fill)
    fill()
    d.after(150, e.focus_set)
    return d.wait()


class FavoritesPage(Page):
    def build(self):
        self.body = W.ScrollPage(self)
        self.body.pack(fill="both", expand=True, padx=18, pady=12)
        top = ctk.CTkFrame(self.body, fg_color="transparent")
        top.pack(fill="x", pady=(4, 4))
        self.head = W.title(top, "★ Favorites", " ")
        self.head.pack(side="left", anchor="w", fill="x", expand=True)
        bar = ctk.CTkFrame(self.body, fg_color="transparent")
        bar.pack(fill="x", pady=(2, 4))
        W.button(bar, "+ Add a favorite…", self.add, width=150).pack(side="left")
        W.button(bar, "+ Heading…", self.add_heading, kind="secondary", width=110).pack(side="left", padx=6)
        self.b_copy = W.button(bar, "Copy from another account…", self.copy_from, kind="secondary", width=210)
        W.button(bar, "Reset to suggested", self.reset, kind="secondary", width=140).pack(side="right")
        W.WrapLabel(self.body, text="Drag ⠿ to change the order or move a tool under another heading. To add one, "
                    "click ☆ on any tool's page (“Add with these inputs” saves what you typed, so it opens "
                    "ready to run), or right-click it in a section's list.", font=T.FONT_SMALL,
                    text_color=T.MUTED).pack(anchor="w", fill="x", pady=(0, 6))
        self.list = ctk.CTkFrame(self.body, fg_color="transparent")
        self.list.pack(fill="both", expand=True)
        self._slots = []
        self._drag = None

    # ------------------------------------------------------------- refresh
    def on_show(self):
        self.refresh()

    on_profile = on_show
    on_favorites = on_show

    def refresh(self):
        fav = self.app.favorites
        prof = self.app.profile
        who = "every account" if fav.shared else (self.app.profile_label(prof) if prof else "this computer")
        try:
            self.head.winfo_children()[1].configure(
                text=f"Your most-used tools for {who}. "
                     + ("Every account shares this list (Settings › Favorites)." if fav.shared
                        else "Each account has its own list (Settings › Favorites can share one)."))
        except Exception:
            pass
        if not fav.shared and len(self.app.profiles()) > 1:
            self.b_copy.pack(side="left")
        else:
            self.b_copy.pack_forget()
        for w in self.list.winfo_children():
            w.destroy()
        self._slots = []
        d = fav.get()
        if not d["items"] and not d["groups"]:
            p = W.panel(self.list)
            p.pack(fill="x", pady=8)
            ctk.CTkLabel(p, text="No favorites yet.", font=T.FONT_H3, text_color=T.TEXT).pack(anchor="w", padx=16, pady=(14, 2))
            ctk.CTkLabel(p, text="Add the tools you use most, or Reset to suggested for a starter set.",
                         font=T.FONT_LABEL, text_color=T.MUTED).pack(anchor="w", padx=16, pady=(0, 14))
            return
        for g in [""] + d["groups"]:
            items = [i for i in d["items"] if i.get("group", "") == g]
            if g:
                self._heading(g, len(items))
            elif not items:
                continue
            for it in items:
                self._card(it, g)
            if g and not items:
                ctk.CTkLabel(self.list, text="Drag tools here.", font=T.FONT_SMALL, text_color=T.MUTED).pack(anchor="w", padx=24, pady=(0, 6))

    def _heading(self, g, n):
        row = ctk.CTkFrame(self.list, fg_color="transparent")
        row.pack(fill="x", pady=(14, 2))
        ctk.CTkLabel(row, text=g, font=T.FONT_H2, text_color=T.TEXT).pack(side="left")
        ctk.CTkLabel(row, text=f"  {n} tool{'s' if n != 1 else ''}", font=T.FONT_SMALL, text_color=T.MUTED).pack(side="left", pady=(4, 0))
        for txt, cmd in (("✕", lambda: self.del_heading(g)), ("▼", lambda: self.app.favorites.move_group(g, 1)),
                         ("▲", lambda: self.app.favorites.move_group(g, -1)), ("Rename", lambda: self.rename_heading(g))):
            W.button(row, txt, cmd, kind="secondary", width=34 if len(txt) == 1 else 70, height=24).pack(side="right", padx=2)
        ctk.CTkFrame(self.list, height=1, fg_color=T.BORDER).pack(fill="x", pady=(0, 4))
        self._slots.append((row, "heading", g, None))

    def _card(self, it, g):
        info = key_info(it["key"])
        vals = it.get("values") or None
        risk = info["risk"]
        if vals and info["tool"] and info["tool"].get("risk_for"):
            try:
                risk = info["tool"]["risk_for"](vals) or risk
            except Exception:
                pass
        card = ctk.CTkFrame(self.list, fg_color=T.PANEL, corner_radius=10, border_width=1, border_color=T.BORDER)
        card.pack(fill="x", pady=3)
        handle = ctk.CTkLabel(card, text="⠿", font=(T.FONT_H2[0], 20), text_color=T.MUTED, width=24, cursor="fleur")
        handle.pack(side="left", padx=(8, 2))
        ctk.CTkFrame(card, width=5, height=10, corner_radius=3, fg_color=info["color"]).pack(side="left", fill="y", pady=10, padx=(2, 10))
        mid = ctk.CTkFrame(card, fg_color="transparent")
        mid.pack(side="left", fill="both", expand=True, pady=8)
        trow = ctk.CTkFrame(mid, fg_color="transparent")
        trow.pack(fill="x")
        ctk.CTkLabel(trow, text=it.get("label") or info["title"], font=T.FONT_H3, text_color=T.TEXT).pack(side="left")
        r = RISKS.get(risk, RISKS["read"])
        W.Pill(trow, r["label"], r["color"]).pack(side="left", padx=10)
        ctk.CTkLabel(trow, text=info["section"], font=T.FONT_SMALL, text_color=T.MUTED).pack(side="left")
        if vals:
            W.WrapLabel(mid, text="Saved inputs: " + (describe_values(it["key"], vals) or "(defaults)"), font=T.FONT_SMALL,
                        text_color=T.ACCENT, inset=330).pack(anchor="w", fill="x")
        if info["summary"]:
            W.WrapLabel(mid, text=info["summary"], font=T.FONT_SMALL, text_color=T.MUTED, inset=330).pack(anchor="w", fill="x")
        right = ctk.CTkFrame(card, fg_color="transparent")
        right.pack(side="right", padx=12, pady=8)
        brow = ctk.CTkFrame(right, fg_color="transparent")
        brow.pack(anchor="e")
        more = W.button(brow, "⋯", None, kind="secondary", width=34, height=28)
        more.configure(command=lambda b=more: self._menu(it, b))
        more.pack(side="right")
        W.button(brow, "Open", lambda: self.app.open_favorite(it, run=False), kind="secondary", width=70,
                 height=28).pack(side="right", padx=4)
        if vals and risk == "read":
            W.button(brow, "▶ Run", lambda: self.app.open_favorite(it, run=True), width=70, height=28).pack(side="right")
        ctk.CTkLabel(right, text=when(self.app.favorites.last_run(it["key"])), font=T.FONT_SMALL,
                     text_color=T.MUTED).pack(anchor="e", pady=(4, 0))
        for w in (handle,):
            w.bind("<ButtonPress-1>", lambda e, iid=it["id"]: self._drag_start(iid))
            w.bind("<B1-Motion>", self._drag_move)
            w.bind("<ButtonRelease-1>", self._drag_end)
        self._slots.append((card, "item", g, it["id"]))

    def _menu(self, it, btn):
        m = tk.Menu(self, tearoff=False, font=T.FONT_LABEL)
        m.add_command(label="Rename…", command=lambda: self.rename(it))
        d = self.app.favorites.get()
        if d["groups"]:
            sub = tk.Menu(m, tearoff=False, font=T.FONT_LABEL)
            for g in [""] + d["groups"]:
                sub.add_command(label=g or "(no heading)", command=lambda g=g: self.app.favorites.move(it["id"], None, group=g))
            m.add_cascade(label="Move under heading", menu=sub)
        if it.get("values"):
            m.add_command(label="Forget saved inputs", command=lambda: self.app.favorites.update(it["id"], values=None))
        m.add_separator()
        m.add_command(label="Remove from Favorites", command=lambda: self.app.favorites.remove(it["id"]))
        try:
            m.tk_popup(btn.winfo_rootx(), btn.winfo_rooty() + btn.winfo_height())
        finally:
            m.grab_release()

    # ------------------------------------------------------------- drag to reorder
    def _target(self, y):
        """(slot index the dragged card goes in front of, or None for the end)."""
        for n, (w, kind, g, iid) in enumerate(self._slots):
            try:
                top, h = w.winfo_rooty(), w.winfo_height()
            except Exception:
                continue
            if y < top + h / 2:
                return n
        return None

    def _drag_start(self, iid):
        self._drag = iid

    def _drag_move(self, e):
        if not self._drag:
            return
        n = self._target(e.y_root)
        for k, (w, kind, g, iid) in enumerate(self._slots):
            if kind == "item":
                try:
                    w.configure(border_color=T.ACCENT if k == n else T.BORDER, border_width=2 if k == n else 1)
                except Exception:
                    pass

    def _drag_end(self, e):
        iid, self._drag = self._drag, None
        if not iid:
            return
        n = self._target(e.y_root)
        fav = self.app.favorites
        if n is None:                          # below everything: end of the last heading shown
            last_g = self._slots[-1][2] if self._slots else ""
            fav.move(iid, None, group=last_g)
            return
        w, kind, g, tiid = self._slots[n]
        if tiid == iid:
            self.refresh()
            return
        if kind == "item":
            fav.move(iid, before_iid=tiid, group=g)
        else:                                  # dropped just above a heading: end of the section above it
            prev_g = self._slots[n - 1][2] if n > 0 else ""
            fav.move(iid, None, group=prev_g)

    # ------------------------------------------------------------- actions
    def add(self):
        key = pick_tool(self)
        if key:
            self.app.favorites.add(key)

    def add_heading(self):
        name = W.ask_text(self, "New heading", "Heading name (for example Daily, Leavers, Security):")
        if name and name.strip():
            self.app.favorites.add_group(name)

    def rename_heading(self, g):
        name = W.ask_text(self, "Rename heading", "New name:", g)
        if name:
            self.app.favorites.rename_group(g, name)

    def del_heading(self, g):
        if W.confirm(self, "Remove heading", f"Remove the heading “{g}”? Its tools stay in Favorites, "
                     "without a heading.", "Remove heading"):
            self.app.favorites.delete_group(g)

    def rename(self, it):
        name = W.ask_text(self, "Rename favorite", "Name shown on the card (blank = the tool's name):",
                          it.get("label") or key_info(it["key"])["title"])
        if name is not None:
            self.app.favorites.update(it["id"], label=name.strip() or None)

    def reset(self):
        from core.favorites import suggested
        if W.confirm(self, "Reset to suggested", "Replace this list with the suggested starter set (the two “Why…” "
                     "diagnoses, Reset password, Mailbox folder sizes, Message trace and Email quarantine)?", "Reset"):
            self.app.favorites.replace(suggested(self.app.favorites.valid))

    def copy_from(self):
        cur = (self.app.profile or {}).get("id")
        others = [p for p in self.app.profiles() if p["id"] != cur]
        if not others:
            return
        labels = [self.app.profile_label(p) for p in others]
        pick = W.choose(self, "Copy favorites", "Copy the favorites (and headings) from which account? This "
                        "account's list is replaced.", labels, "Copy")
        if pick:
            p = others[labels.index(pick)]
            self.app.favorites.replace(self.app.favorites.for_profile(p["id"]))
