"""Shared widgets: console view, data table, trend chart, dialogs, cards."""

import csv
import os
import sys
import tkinter as tk
from datetime import datetime
from tkinter import ttk, filedialog

import customtkinter as ctk

from . import theme as T


def mode():
    return "dark" if ctk.get_appearance_mode().lower() == "dark" else "light"


# ---------------------------------------------------------------------------
# Small helpers
# ---------------------------------------------------------------------------

class WrapLabel(ctk.CTkLabel):
    """A label that re-wraps its text to its parent's width. Pack it with fill="x".

    Wrapping follows the parent's <Configure>, not the label's own, so a new
    wrap length can never feed back into another resize.
    """

    def __init__(self, parent, inset=40, **kw):
        kw.setdefault("justify", "left")
        kw.setdefault("anchor", "w")
        kw.setdefault("wraplength", 600)
        super().__init__(parent, **kw)
        self._inset = inset
        self._last_w = 0
        parent.bind("<Configure>", self._rewrap, add="+")
        try:                                     # parent already laid out (a panel being refilled): wrap to it now
            w0 = parent.winfo_width()
            if w0 >= 120:
                self._rewrap(type("E", (), {"width": w0})())
        except Exception:
            pass

    def _rewrap(self, e):
        w = e.width
        if abs(w - self._last_w) < 8 or w < 120:
            return
        self._last_w = w
        try:
            scale = self._get_widget_scaling()
        except Exception:
            scale = 1.0
        try:
            self.configure(wraplength=max(100, int((w - self._inset) / scale)))
        except Exception:
            pass


def title(parent, text, sub=None):
    f = ctk.CTkFrame(parent, fg_color="transparent")
    ctk.CTkLabel(f, text=text, font=T.FONT_H1, text_color=T.TEXT, anchor="w").pack(anchor="w")
    if sub:
        WrapLabel(f, text=sub, font=T.FONT_BODY, text_color=T.MUTED).pack(anchor="w", fill="x", pady=(2, 0))
    return f


def section(parent, text):
    return ctk.CTkLabel(parent, text=text, font=T.FONT_H3, text_color=T.TEXT, anchor="w")


def panel(parent, **kw):
    kw.setdefault("fg_color", T.PANEL)
    kw.setdefault("corner_radius", 10)
    kw.setdefault("border_width", 1)
    kw.setdefault("border_color", T.BORDER)
    return ctk.CTkFrame(parent, **kw)


def button(parent, text, command, kind="primary", width=None, **kw):
    if kind == "primary":
        kw.setdefault("fg_color", T.ACCENT)
        kw.setdefault("hover_color", T.ACCENT_HOVER)
    elif kind == "danger":
        kw.setdefault("fg_color", T.DANGER)
        kw.setdefault("hover_color", T.DANGER_HOVER)
    else:
        kw.setdefault("fg_color", T.PANEL_ALT)
        kw.setdefault("hover_color", T.NAV_HOVER)
        kw.setdefault("text_color", T.TEXT)
        kw.setdefault("border_width", 1)
        kw.setdefault("border_color", T.BORDER)
    if width:
        kw["width"] = width
    kw.setdefault("height", 32)
    kw.setdefault("font", T.FONT_LABEL)
    return ctk.CTkButton(parent, text=text, command=command, corner_radius=8, **kw)


class Entry(ctk.CTkEntry):
    """CTkEntry that shows its placeholder even when tied to a StringVar.

    (customtkinter hides placeholder text whenever textvariable is set, so the
    variable is kept in sync by hand instead.)
    """

    def __init__(self, master, textvariable=None, placeholder_text=None, **kw):
        if textvariable is None or not placeholder_text:
            super().__init__(master, textvariable=textvariable, placeholder_text=placeholder_text, **kw)
            self._xvar = None
            return
        super().__init__(master, placeholder_text=placeholder_text, **kw)
        self._xvar = textvariable
        self._sync = False
        if textvariable.get():
            self.insert(0, textvariable.get())
        self.bind("<KeyRelease>", self._to_var, add="+")
        self.bind("<<Paste>>", lambda e: self.after(20, self._to_var), add="+")
        self.bind("<<Cut>>", lambda e: self.after(20, self._to_var), add="+")
        textvariable.trace_add("write", self._from_var)

    def _to_var(self, _e=None):
        if self._sync:
            return
        self._sync = True
        try:
            self._xvar.set(self.get())
        finally:
            self._sync = False

    def _from_var(self, *_):
        if self._sync:
            return
        self._sync = True
        try:
            v = self._xvar.get()
            if self.get() != v:
                self.delete(0, "end")
                if v:
                    self.insert(0, v)
                elif self.focus_get() is not self._entry:
                    self._activate_placeholder()
        except Exception:
            pass
        finally:
            self._sync = False


class Pill(ctk.CTkLabel):
    def __init__(self, parent, text="", color="#8C95A8", **kw):
        super().__init__(parent, text=f"  {text}  ", fg_color=color, text_color="#FFFFFF",
                         corner_radius=10, font=T.FONT_SMALL, height=22, **kw)

    def set(self, text, color):
        self.configure(text=f"  {text}  ", fg_color=color)


def _lerp(c1, c2, t):
    a = [int(c1[i:i + 2], 16) for i in (1, 3, 5)]
    b = [int(c2[i:i + 2], 16) for i in (1, 3, 5)]
    return "#" + "".join(f"{round(x + (y - x) * t):02x}" for x, y in zip(a, b))


class FadeDivider(tk.Canvas):
    """A thin horizontal line that fades in from the background at both ends (as in Outlook Tools)."""
    def __init__(self, parent, bg=None, accent=None, fade=0.38, height=2, **kw):
        self._bg = bg or T.SIDEBAR
        self._accent = accent or ("#8AABCC", "#3A5580")
        self._fade, self._h = fade, height
        super().__init__(parent, height=height, bd=0, highlightthickness=0, bg=T.pick(self._bg, mode()), **kw)
        self.bind("<Configure>", lambda _e: self.after(10, self.redraw))

    def redraw(self):
        self.delete("all")
        bg, ac = T.pick(self._bg, mode()), T.pick(self._accent, mode())
        self.configure(bg=bg)
        w = self.winfo_width()
        if w < 4:
            return
        fw = max(1, int(w * self._fade))
        for i in range(fw):
            c = _lerp(bg, ac, i / fw)
            self.create_line(i, 0, i, self._h, fill=c)
            self.create_line(w - 1 - i, 0, w - 1 - i, self._h, fill=c)
        if fw < w - fw:
            self.create_rectangle(fw, 0, w - fw, self._h, fill=ac, outline="")


class Tooltip:
    """Small hover tip (shown after a short delay) for text that had to be shortened."""
    def __init__(self, widget, text=""):
        self.widget, self.text, self.tip, self._job = widget, text, None, None
        widget.bind("<Enter>", self._schedule, add="+")
        widget.bind("<Leave>", self._hide, add="+")
        widget.bind("<ButtonPress>", self._hide, add="+")

    def _schedule(self, _e=None):
        self._hide()
        if self.text:
            self._job = self.widget.after(450, self._show)

    def _show(self):
        x = self.widget.winfo_rootx() + 12
        y = self.widget.winfo_rooty() + self.widget.winfo_height() + 2
        self.tip = tk.Toplevel(self.widget)
        self.tip.wm_overrideredirect(True)
        self.tip.wm_geometry(f"+{x}+{y}")
        dark = mode() == "Dark"
        tk.Label(self.tip, text=self.text, justify="left", padx=8, pady=4, wraplength=420,
                 bg="#2b2f36" if dark else "#fffbe6", fg="#f2f2f2" if dark else "#222222",
                 relief="solid", borderwidth=1, font=T.FONT_SMALL).pack()

    def _hide(self, _e=None):
        if self._job:
            self.widget.after_cancel(self._job)
            self._job = None
        if self.tip:
            self.tip.destroy()
            self.tip = None


_FONTS = {}   # font spec -> (tk Font, {text: width}) for fit_button_text


def fit_button_text(button, text, pad=22):
    """Shorten a CTkButton's text with an ellipsis so it fits the button's current width (CTkButton centers text
    that's too wide, clipping both ends). Returns True when the text had to be shortened."""
    try:
        avail = button.winfo_width() - pad
        if getattr(button, "_fit_key", None) == (text, avail):     # same width as last time: nothing to do
            return button._fit_res
        fspec = str(button._text_label.cget("font"))
        f = _FONTS.get(fspec)
        if f is None:
            import tkinter.font as tkfont
            f = _FONTS[fspec] = (tkfont.Font(font=button._text_label.cget("font")), {})
    except Exception:
        return False
    font, memo = f

    def width(s):
        w = memo.get(s)
        if w is None:
            w = memo[s] = font.measure(s)
        return w
    if avail <= 20 or width(text) <= avail:
        new, res = text, False
    else:
        lo, hi = 0, len(text)
        while lo < hi:                             # longest prefix that fits with the ellipsis
            mid = (lo + hi + 1) // 2
            if width(text[:mid].rstrip() + "\u2026") <= avail:
                lo = mid
            else:
                hi = mid - 1
        new, res = text[:lo].rstrip() + "\u2026", True
    if button.cget("text") != new:
        button.configure(text=new)
    button._fit_key, button._fit_res = (text, avail), res
    return res


class Dot(tk.Canvas):
    def __init__(self, parent, size=10, color="#8C95A8"):
        super().__init__(parent, width=size, height=size, highlightthickness=0, bd=0)
        self.size = size
        self.set(color)

    def set(self, color, bg=None):
        self.delete("all")
        self.configure(bg=bg or T.pick(T.PANEL, mode()))
        self.create_oval(1, 1, self.size - 1, self.size - 1, fill=color, outline=color)


# ---------------------------------------------------------------------------
# Console
# ---------------------------------------------------------------------------

class ConsoleView(ctk.CTkTextbox):
    """Colored, append-only log of commands and results."""

    MAX_LINES = 6000

    def __init__(self, parent, **kw):
        kw.setdefault("font", T.FONT_MONO)
        kw.setdefault("fg_color", T.CONSOLE_BG)
        kw.setdefault("wrap", "none")
        super().__init__(parent, **kw)
        self.configure(state="disabled")
        self.recolor()

    def recolor(self):
        c = T.CONSOLE_COLORS[mode()]
        for k, v in c.items():
            self.tag_config(k, foreground=v)

    def append(self, rec):
        self.configure(state="normal")
        kind = rec["kind"]
        lines = rec["text"].splitlines() or [""]
        self.insert("end", rec["ts"] + " ", "ts")
        self.insert("end", f"[{rec['session']}] ", "sess")
        if kind == "cmd":
            self.insert("end", "PS> ", "cmd")
            self.insert("end", lines[0] + "\n", "cmd")
            for ln in lines[1:]:
                self.insert("end", " " * 20 + ln + "\n", "cmd")
        elif kind == "tip":
            self.insert("end", "TIP  ", "tip")
            self.insert("end", lines[0] + "\n", "tip")
            for ln in lines[1:]:
                self.insert("end", "    " + ln + "\n", "tip")
        else:
            self.insert("end", lines[0] + "\n", kind if kind in T.CONSOLE_COLORS["dark"] else "out")
            for ln in lines[1:]:
                self.insert("end", "    " + ln + "\n", kind if kind in T.CONSOLE_COLORS["dark"] else "out")
        n = int(self.index("end-1c").split(".")[0])
        if n > self.MAX_LINES:
            self.delete("1.0", f"{n - self.MAX_LINES}.0")
        self.configure(state="disabled")
        self.see("end")

    def clear(self):
        self.configure(state="normal")
        self.delete("1.0", "end")
        self.configure(state="disabled")


# ---------------------------------------------------------------------------
# Data table (ttk.Treeview, themed, sortable, multi-select)
# ---------------------------------------------------------------------------

def apply_tree_style(root):
    c = T.TREE[mode()]
    st = ttk.Style(root)
    try:
        st.theme_use("clam")
    except Exception:
        pass
    try:
        import tkinter.font as tkfont
        rowh = tkfont.Font(root=root, font=T.FONT_TABLE).metrics("linespace") + 10   # follows Windows DPI scaling
    except Exception:
        rowh = 25
    st.configure("Xd.Treeview", background=c["bg"], foreground=c["fg"], fieldbackground=c["field"],
                 rowheight=max(24, rowh), borderwidth=0, font=T.FONT_TABLE)
    st.map("Xd.Treeview", background=[("selected", c["sel"])], foreground=[("selected", c["fg"])])
    st.configure("Xd.Treeview.Heading", background=c["head_bg"], foreground=c["head_fg"], relief="flat",
                 font=T.FONT_TABLE_HEAD, padding=(8, 5))
    st.map("Xd.Treeview.Heading", background=[("active", c["sel"])])
    st.layout("Xd.Treeview", [("Xd.Treeview.treearea", {"sticky": "nswe"})])


class DataTable(ctk.CTkFrame):
    """columns: list of dicts {key, title, width, anchor, fmt(value,row)->str, sort(row)->any}."""

    def __init__(self, parent, columns, table_id, app, height=12, on_select=None, on_double=None,
                 selectmode="extended"):
        super().__init__(parent, fg_color=T.PANEL, corner_radius=8, border_width=1, border_color=T.BORDER)
        self.columns = columns
        self.table_id = table_id
        self.app = app
        self.rows = {}
        self.order = []
        self._sort = (None, False)
        self.on_select = on_select
        widths = (app.cfg.get("column_widths") or {}).get(table_id, {})
        self._user_widths = dict(widths)          # widths the user dragged; autosize() leaves these alone
        self._auto = {}
        keys = [c["key"] for c in columns]
        self.tree = ttk.Treeview(self, columns=keys, show="headings", height=height, style="Xd.Treeview",
                                 selectmode=selectmode)
        for c in columns:
            self.tree.heading(c["key"], text=c["title"], anchor=c.get("anchor", "w"),
                              command=lambda k=c["key"]: self.sort_by(k))
            self.tree.column(c["key"], width=int(widths.get(c["key"], c.get("width", 120))),
                             anchor=c.get("anchor", "w"), stretch=c.get("stretch", False), minwidth=40)
        ys = ctk.CTkScrollbar(self, command=self.tree.yview)
        xs = ctk.CTkScrollbar(self, command=self.tree.xview, orientation="horizontal")
        self.tree.configure(yscrollcommand=ys.set, xscrollcommand=xs.set)
        self.tree.grid(row=0, column=0, sticky="nsew", padx=(6, 0), pady=(6, 0))
        ys.grid(row=0, column=1, sticky="ns", pady=6)
        xs.grid(row=1, column=0, sticky="ew", padx=6)
        self.grid_rowconfigure(0, weight=1)
        self.grid_columnconfigure(0, weight=1)
        self.recolor()
        if not hasattr(app, "_tables"):
            app._tables = []
        app._tables.append(self)
        if on_select:
            self.tree.bind("<<TreeviewSelect>>", lambda e: on_select(self.selected()))
        if on_double:
            self.tree.bind("<Double-1>", lambda e: on_double(self.selected()))
        self.tree.bind("<ButtonRelease-1>", self._save_widths, add="+")
        self.tree.bind("<Control-a>", lambda e: self.tree.selection_set(self.tree.get_children()))
        self.tree.bind("<Control-c>", lambda e: self.copy_rows())
        self.tree.bind("<Button-3>", self._context_menu)            # right-click: copy cell / rows, open a link
        if sys.platform == "darwin":
            self.tree.bind("<Button-2>", self._context_menu)

    # -- copy and links ------------------------------------------------------
    def _cell_text(self, iid, col_index):
        vals = self.tree.item(iid, "values")
        return str(vals[col_index]) if 0 <= col_index < len(vals) else ""

    def _to_clipboard(self, text):
        try:
            self.clipboard_clear()
            self.clipboard_append(text)
            self.update_idletasks()
        except Exception:
            pass

    def copy_rows(self, iids=None):
        """Selected rows (or the given ones) as tab-separated text with a header line, ready to paste into Excel."""
        iids = list(iids or self.tree.selection())
        if not iids:
            return
        lines = ["\t".join(str(c["title"]) for c in self.columns)]
        lines += ["\t".join(str(v) for v in self.tree.item(i, "values")) for i in iids]
        self._to_clipboard("\n".join(lines))
        if hasattr(self.app, "set_status"):
            try:
                self.app.set_status(f"Copied {len(iids)} row(s).")
            except Exception:
                pass

    def _context_menu(self, e):
        iid = self.tree.identify_row(e.y)
        if not iid:
            return
        if iid not in self.tree.selection():
            self.tree.selection_set(iid)
        col = self.tree.identify_column(e.x)
        n = int(col[1:]) - 1 if col.startswith("#") and col[1:].isdigit() else -1
        cell = self._cell_text(iid, n)
        links, seen = [], set()
        for c, val in zip(self.columns, self.tree.item(iid, "values")):
            val = str(val)
            if val.startswith(("https://", "http://")) and val not in seen:
                seen.add(val)
                links.append((str(c["title"]), val))
        m = tk.Menu(self, tearoff=0)
        if cell:
            m.add_command(label="Copy \u201c" + (cell if len(cell) <= 40 else cell[:38] + "\u2026") + "\u201d",
                          command=lambda: self._to_clipboard(cell))
        sel = self.tree.selection()
        m.add_command(label="Copy row" if len(sel) <= 1 else f"Copy {len(sel)} rows (for Excel)", command=self.copy_rows)
        if links:
            import webbrowser
            m.add_separator()
            for title, u in links[:3]:
                m.add_command(label=f"Open {title} in the browser", command=lambda u=u: webbrowser.open(u))
                m.add_command(label=f"Copy {title}", command=lambda u=u: self._to_clipboard(u))
        try:
            m.tk_popup(e.x_root, e.y_root)
        finally:
            m.grab_release()

    def recolor(self):
        c = T.TREE[mode()]
        self.tree.tag_configure("alt", background=c["alt"])
        for lvl, col in T.LEVEL_COLORS.items():
            self.tree.tag_configure(lvl, foreground=col)
        for st, col in T.STAGE_COLORS.items():
            self.tree.tag_configure("stage_" + st, foreground=col)
        self.tree.tag_configure("muted", foreground=T.pick(T.MUTED, mode()))

    def autosize(self, max_rows=300, cap=420):
        """Fit each column to its title and the first rows' text (columns the user resized keep their width)."""
        try:
            import tkinter.font as tkfont
            body = tkfont.Font(root=self, font=T.FONT_TABLE)
            head = tkfont.Font(root=self, font=T.FONT_TABLE_HEAD)
        except Exception:
            return
        sample = [self.tree.item(i, "values") for i in self.tree.get_children()[:max_rows]]
        for n, c in enumerate(self.columns):
            k = c["key"]
            if k in self._user_widths:
                continue
            need = head.measure(str(c["title"])) + 30
            for vals in sample:
                if n < len(vals):
                    need = max(need, body.measure(str(vals[n])) + 22)
                    if need >= cap:
                        break
            w = max(60, min(cap, need))
            self._auto[k] = w
            self.tree.column(k, width=w)

    def _save_widths(self, _e=None):
        w = {}
        for c in self.columns:                      # keep only widths the user actually changed
            k = c["key"]
            cur = self.tree.column(k, "width")
            if k in self._user_widths or cur != self._auto.get(k, c.get("width", 120)):
                w[k] = cur
        self._user_widths = dict(w)
        cw = dict(self.app.cfg.get("column_widths") or {})
        if cw.get(self.table_id, {}) != w:
            cw[self.table_id] = w
            self.app.cfg["column_widths"] = cw
            self.app.save_config_soon()

    def _values(self, row):
        out = []
        for c in self.columns:
            v = row.get(c["key"])
            out.append(c["fmt"](v, row) if c.get("fmt") else ("" if v is None else v))
        return out

    def clear(self):
        self.tree.delete(*self.tree.get_children())
        self.rows.clear()
        self.order.clear()

    def upsert(self, iid, row, tags=()):
        iid = str(iid)
        if iid in self.rows:
            self.tree.item(iid, values=self._values(row), tags=tags)
        else:
            t = tuple(tags) + (("alt",) if len(self.order) % 2 else ())
            self.tree.insert("", "end", iid=iid, values=self._values(row), tags=t)
            self.order.append(iid)
        self.rows[iid] = row

    def remove(self, iid):
        iid = str(iid)
        if iid in self.rows:
            self.tree.delete(iid)
            self.rows.pop(iid, None)
            if iid in self.order:
                self.order.remove(iid)

    def selected(self):
        return [self.rows[i] for i in self.tree.selection() if i in self.rows]

    def visible_rows(self):
        return [self.rows[i] for i in self.tree.get_children() if i in self.rows]

    def select_ids(self, ids):
        ids = [str(i) for i in ids if str(i) in self.rows]
        self.tree.selection_set(ids)

    def sort_by(self, key, toggle=True):
        col = next(c for c in self.columns if c["key"] == key)
        if toggle:
            rev = not self._sort[1] if self._sort[0] == key else bool(col.get("desc_first"))
        else:
            rev = self._sort[1]
        self._sort = (key, rev)

        def k(iid):
            r = self.rows.get(iid, {})
            v = col["sort"](r) if col.get("sort") else r.get(key)
            if v is None:
                return (1, "")
            return (0, v if isinstance(v, (int, float)) else str(v).lower())
        items = sorted(self.tree.get_children(), key=k, reverse=rev)
        for i, iid in enumerate(items):
            self.tree.move(iid, "", i)
            tags = [t for t in self.tree.item(iid, "tags") if t != "alt"]
            if i % 2:
                tags.append("alt")
            self.tree.item(iid, tags=tags)
        for c in self.columns:
            arrow = (" ▼" if rev else " ▲") if c["key"] == key else ""
            self.tree.heading(c["key"], text=c["title"] + arrow)

    def detach_all_except(self, keep_ids):
        keep = set(str(i) for i in keep_ids)
        for i, iid in enumerate(self.order):
            if iid in keep:
                self.tree.reattach(iid, "", "end")
            else:
                self.tree.detach(iid)
        if self._sort[0]:
            self.sort_by(self._sort[0], toggle=False)


def export_csv(parent, rows, columns, default_name):
    """columns: list of (header, fn(row)->value)."""
    path = filedialog.asksaveasfilename(parent=parent, defaultextension=".csv", initialfile=default_name,
                                        filetypes=[("CSV file", "*.csv"), ("All files", "*.*")])
    if not path:
        return None
    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow([h for h, _ in columns])
        for r in rows:
            w.writerow([fn(r) for _, fn in columns])
    return path


# ---------------------------------------------------------------------------
# Trend chart (hand-drawn on a Canvas)
# ---------------------------------------------------------------------------

class TrendChart(tk.Canvas):
    def __init__(self, parent, height=220):
        super().__init__(parent, height=height, highlightthickness=0, bd=0)
        self.series = []
        self.bind("<Configure>", lambda e: self.redraw())

    def set_series(self, series):
        """series: list of (label, color, [(datetime, value_gb), ...])."""
        self.series = series
        self.redraw()

    def redraw(self):
        m = mode()
        self.delete("all")
        bg = T.pick(T.PANEL, m)
        fg = T.pick(T.MUTED, m)
        grid = T.pick(T.BORDER, m)
        self.configure(bg=bg)
        w, h = max(self.winfo_width(), 200), max(self.winfo_height(), 120)
        pts = [p for _, _, s in self.series for p in s if p[1] is not None]
        if len(pts) < 1:
            self.create_text(w / 2, h / 2, text="No size history yet. Refresh this case to record a snapshot.",
                             fill=fg, font=T.FONT_LABEL, width=max(120, w - 40), justify="center")
            return
        L, R, Tp, B = 78, 18, 14, 48
        t0 = min(p[0] for p in pts).timestamp()
        t1 = max(p[0] for p in pts).timestamp()
        if t1 - t0 < 60:
            t1 = t0 + 60
        tfmt = "%H:%M" if t1 - t0 < 86400 else "%b %d"
        vmax = max(p[1] for p in pts) * 1.1 or 1

        def X(t):
            return L + (t.timestamp() - t0) / (t1 - t0) * (w - L - R)

        def Y(v):
            return Tp + (1 - v / vmax) * (h - Tp - B)
        for i in range(5):
            v = vmax * i / 4
            y = Y(v)
            self.create_line(L, y, w - R, y, fill=grid)
            self.create_text(L - 8, y, text=f"{v:.0f} GB" if vmax >= 10 else f"{v:.1f} GB", anchor="e", fill=fg,
                             font=T.FONT_SMALL)
        for i in range(4):
            t = datetime.fromtimestamp(t0 + (t1 - t0) * i / 3)
            self.create_text(X(t), h - B + 14, text=t.strftime(tfmt), fill=fg, font=T.FONT_SMALL,
                             anchor="w" if i == 0 else ("e" if i == 3 else "center"))
        lx = L
        for label, color, s in self.series:
            s = [p for p in s if p[1] is not None]
            if len(s) >= 2:
                self.create_line(*[c for p in s for c in (X(p[0]), Y(p[1]))], fill=color, width=2.5, smooth=False)
            for p in s:
                self.create_oval(X(p[0]) - 3, Y(p[1]) - 3, X(p[0]) + 3, Y(p[1]) + 3, fill=color, outline=color)
            self.create_rectangle(lx, h - 14, lx + 10, h - 4, fill=color, outline=color)
            tid = self.create_text(lx + 15, h - 9, text=label, anchor="w", fill=fg, font=T.FONT_SMALL)
            bb = self.bbox(tid)
            lx = (bb[2] if bb else lx + 15 + len(label) * 7) + 22


# ---------------------------------------------------------------------------
# Dialogs
# ---------------------------------------------------------------------------

def bring_to_front(win):
    """customtkinter Toplevels can open behind the main window on Windows; lift them once they're drawn."""
    def go():
        try:
            win.lift()
            win.attributes("-topmost", True)
            win.after(400, lambda: win.attributes("-topmost", False))
            win.focus_force()
        except Exception:
            pass
    win.after(120, go)


def set_titlebar_mode(win, dark=None):
    """Light or dark Windows title bar for a window (what customtkinter does, without hiding and re-showing it)."""
    if sys.platform != "win32":
        return
    try:
        import ctypes
        if dark is None:
            dark = mode() == "Dark"
        win.update_idletasks()
        hwnd = ctypes.windll.user32.GetParent(win.winfo_id())
        val = ctypes.c_int(1 if dark else 0)
        if ctypes.windll.dwmapi.DwmSetWindowAttribute(hwnd, 20, ctypes.byref(val), ctypes.sizeof(val)) != 0:
            ctypes.windll.dwmapi.DwmSetWindowAttribute(hwnd, 19, ctypes.byref(val), ctypes.sizeof(val))
    except Exception:
        pass


def hide_until_ready(win, delay=60, after_show=None):
    """Show a new window once, cleanly, after it has been built and placed.

    Used by Window (below). It hides the window straight away, sets the Workbench icon and the title-bar color while
    it's hidden, then shows it after `delay` ms. A check a little later shows it again if anything hid it."""
    try:
        win.withdraw()
    except Exception:
        pass
    try:
        from core.paths import asset
        ico = asset("icon.ico")
        if sys.platform == "win32" and os.path.exists(ico):
            win.iconbitmap(ico)                        # also stops customtkinter's own icon replacing it
    except Exception:
        pass

    def show():
        try:
            if win.winfo_exists():
                set_titlebar_mode(win)
                win.deiconify()
                if after_show:
                    after_show()
                win.after(250, recheck)
        except Exception:
            pass

    def recheck():
        try:
            if win.winfo_exists() and win.state() == "withdrawn" and not getattr(win, "_keep_hidden", False):
                win.deiconify()
        except Exception:
            pass
    win.after(delay, show)


class Window(ctk.CTkToplevel):
    """A customtkinter Toplevel that appears once, without flashing, with the Workbench icon.

    customtkinter (Windows) hides and re-shows a new Toplevel to color its title bar, and does it again 10 ms after
    resizable() is called; if that lands after the window was shown, it hides it for good (a dialog that never
    appears, so closing the app looked like it did nothing). Its title-bar handling is turned off here and
    set_titlebar_mode() does the coloring while the window is still hidden."""

    _deactivate_windows_window_header_manipulation = True

    def __init__(self, *args, show_delay=40, after_show=None, **kw):
        super().__init__(*args, **kw)
        hide_until_ready(self, show_delay, after_show)

    def _set_appearance_mode(self, mode_string):
        super()._set_appearance_mode(mode_string)
        set_titlebar_mode(self, mode_string.lower() == "dark")


class _Dialog(Window):
    def __init__(self, parent, title_text, width=520, height=300):
        super().__init__(parent, show_delay=40, after_show=self._grab)
        self.title(title_text)
        self.result = None
        self.configure(fg_color=T.BG)
        top = parent.winfo_toplevel()
        self.transient(top)
        self.resizable(False, True)
        self.update_idletasks()
        try:
            scale = self._get_window_scaling() or 1.0
        except Exception:
            scale = 1.0
        sw, sh = self.winfo_screenwidth(), self.winfo_screenheight()
        # width/height are logical units (CTk multiplies them by the DPI scale); keep the dialog on screen.
        height = min(height, int(sh * 0.86 / scale))
        width = min(width, int(sw * 0.95 / scale))
        pw, ph = width * scale, height * scale
        x = top.winfo_rootx() + (top.winfo_width() - pw) // 2
        y = top.winfo_rooty() + (top.winfo_height() - ph) // 3
        x = int(max(0, min(x, sw - pw)))
        y = int(max(0, min(y, sh - ph - 48)))
        self.geometry(f"{width}x{height}+{x}+{y}")
        self.minsize(min(width, 360), min(height, 220))

    def _grab(self):
        try:
            self.lift()
            self.attributes("-topmost", True)
            self.after(400, lambda: self.attributes("-topmost", False))
            self.grab_set()
            self.focus_force()
        except Exception:
            pass

    def wait(self):
        self.wait_window()
        return self.result


class FavStar(ctk.CTkButton):
    """☆ Favorite button for a full page (Mailboxes, Archive Fix, Users…), the same as on every tool page.
    The page calls paint() from its on_favorites()."""

    def __init__(self, parent, app, key):
        super().__init__(parent, text="", width=112, height=28, corner_radius=8, font=T.FONT_LABEL,
                         fg_color="transparent", border_width=1, border_color=T.BORDER, hover_color=T.NAV_HOVER,
                         text_color=T.TEXT, command=self._menu)
        self.app, self.key = app, key
        self.paint()

    def paint(self):
        try:
            on = self.app.favorites.is_fav(self.key)
        except Exception:
            on = False
        self.configure(text="\u2605 Favorite" if on else "\u2606 Favorite", text_color="#B07D00" if on else T.TEXT)

    def _menu(self):
        fav = self.app.favorites
        m = tk.Menu(self, tearoff=False, font=T.FONT_LABEL)
        if fav.is_fav(self.key):
            m.add_command(label="\u2605 Remove from Favorites", command=lambda: fav.toggle(self.key))
        else:
            m.add_command(label="\u2606 Add to Favorites", command=lambda: fav.toggle(self.key))
        m.add_separator()
        m.add_command(label="Open Favorites", command=lambda: self.app.show("favorites"))
        try:
            m.tk_popup(self.winfo_rootx(), self.winfo_rooty() + self.winfo_height())
        finally:
            m.grab_release()


def show_links(parent, title_text, intro, items):
    """A window with one or more links, each with Copy and Open buttons. items: [(label, url)]."""
    import webbrowser
    d = _Dialog(parent, title_text, 640, min(640, 250 + 112 * len(items)))
    ctk.CTkLabel(d, text=title_text, font=T.FONT_H2, text_color=T.ACCENT).pack(anchor="w", padx=22, pady=(18, 4))
    ctk.CTkLabel(d, text=intro, font=T.FONT_BODY, text_color=T.TEXT, justify="left", wraplength=590,
                 anchor="w").pack(anchor="w", padx=22, fill="x")
    button(d, "Close", d.destroy, kind="secondary", width=100).pack(side="bottom", anchor="e", padx=22, pady=14)
    status = ctk.CTkLabel(d, text="", font=T.FONT_SMALL, text_color=T.MUTED)
    status.pack(side="bottom", anchor="w", padx=22)
    box = ctk.CTkScrollableFrame(d, fg_color="transparent")
    box.pack(fill="both", expand=True, padx=12, pady=(8, 0))
    for label, url in items:
        row = ctk.CTkFrame(box, fg_color=T.PANEL, corner_radius=8)
        row.pack(fill="x", pady=4, padx=4)
        ctk.CTkLabel(row, text=label, font=T.FONT_LABEL, text_color=T.TEXT, anchor="w").pack(anchor="w", padx=12, pady=(8, 2))
        e = ctk.CTkEntry(row, font=T.FONT_SMALL, height=28)
        e.insert(0, url)
        e.configure(state="readonly")
        e.pack(fill="x", padx=12)
        bar = ctk.CTkFrame(row, fg_color="transparent")
        bar.pack(fill="x", padx=12, pady=(6, 10))

        def copy(u=url, lbl=label):
            try:
                d.clipboard_clear()
                d.clipboard_append(u)
                d.update_idletasks()
                status.configure(text=f"Copied the link for {lbl}. Paste it into an email or Teams message.")
            except Exception:
                pass
        button(bar, "Copy link", copy, width=110).pack(side="left")
        button(bar, "Open in browser", lambda u=url: webbrowser.open(u), kind="secondary", width=140).pack(side="left", padx=8)
    return d


def message(parent, title_text, text, kind="info"):
    d = _Dialog(parent, title_text, 520, 250)
    color = {"info": T.ACCENT, "warn": "#E2A400", "error": T.DANGER}.get(kind, T.ACCENT)
    ctk.CTkLabel(d, text=title_text, font=T.FONT_H2, text_color=color).pack(anchor="w", padx=22, pady=(18, 6))
    ctk.CTkLabel(d, text=text, font=T.FONT_BODY, text_color=T.TEXT, justify="left", wraplength=470,
                 anchor="w").pack(anchor="w", padx=22, fill="x")
    button(d, "OK", d.destroy, width=100).pack(side="bottom", anchor="e", padx=22, pady=18)
    return d.wait()


def confirm(parent, title_text, text, ok_text="Continue", kind="primary", typed_word=None, height=None,
            aware_text=None, undo_text=None):
    """Confirmation dialog.

    undo_text:  shown in its own box so it's always clear whether the action can be undone.
    aware_text: a checkbox ("I am aware this can't be undone") that must be ticked.
    typed_word: a word the user must type (for the most dangerous actions).
    """
    extra = (90 if aware_text else 0) + (70 if typed_word else 0) + (80 if undo_text else 0)
    d = _Dialog(parent, title_text, 600, height or (250 + extra))
    bar = ctk.CTkFrame(d, fg_color="transparent")
    bar.pack(side="bottom", fill="x", padx=22, pady=18)
    body = ctk.CTkScrollableFrame(d, fg_color="transparent")
    body.pack(fill="both", expand=True, padx=8, pady=(10, 0))
    ctk.CTkLabel(body, text=title_text, font=T.FONT_H2,
                 text_color=T.DANGER if kind == "danger" else T.TEXT).pack(anchor="w", padx=12, pady=(6, 6))
    WrapLabel(body, text=text, font=T.FONT_BODY, text_color=T.TEXT, inset=30).pack(anchor="w", fill="x", padx=12)
    if undo_text:
        hard = kind == "danger" or "can't be undone" in undo_text.lower() or "hard to undo" in undo_text.lower()
        box = ctk.CTkFrame(body, fg_color=(("#FDECEC", "#3A1618") if hard else ("#E8F0FE", "#14264A")), corner_radius=8)
        box.pack(fill="x", padx=12, pady=(10, 0))
        WrapLabel(box, text=("\u26a0  " if hard else "\u21b6  ") + undo_text, font=T.FONT_LABEL,
                  text_color=(("#9A1C20", "#FF9B9E") if hard else ("#1A4FB0", "#9CC1FF")), inset=30).pack(
            anchor="w", fill="x", padx=12, pady=8)
    okb = button(bar, ok_text, lambda: (setattr(d, "result", True), d.destroy()), kind=kind, width=140)
    okb.pack(side="right")
    button(bar, "Cancel", d.destroy, kind="secondary", width=100).pack(side="right", padx=8)
    v_aware = tk.BooleanVar(value=False)
    var = tk.StringVar()

    def update(*_):
        ok = (not aware_text or v_aware.get()) and (not typed_word or var.get().strip().upper() == typed_word.upper())
        okb.configure(state="normal" if ok else "disabled")
    if aware_text:
        ctk.CTkCheckBox(body, text=aware_text, variable=v_aware, command=update, font=T.FONT_LABEL,
                        text_color=T.TEXT).pack(anchor="w", padx=12, pady=(12, 0))
    if typed_word:
        ctk.CTkLabel(body, text=f"Type {typed_word} to confirm:", font=T.FONT_LABEL, text_color=T.MUTED).pack(
            anchor="w", padx=12, pady=(12, 2))
        e = ctk.CTkEntry(body, textvariable=var, width=200)
        e.pack(anchor="w", padx=12)
        var.trace_add("write", update)
        d.after(150, e.focus_set)
    update()
    return bool(d.wait())


def choose(parent, title_text, text, options, ok_text="Use this"):
    """Pick one of options (radio list). Returns the chosen text, or None if canceled."""
    d = _Dialog(parent, title_text, 600, min(640, 230 + 34 * len(options)))
    bar = ctk.CTkFrame(d, fg_color="transparent")
    bar.pack(side="bottom", fill="x", padx=22, pady=16)
    body = ctk.CTkScrollableFrame(d, fg_color="transparent")
    body.pack(fill="both", expand=True, padx=8, pady=(10, 0))
    ctk.CTkLabel(body, text=title_text, font=T.FONT_H2, text_color=T.TEXT).pack(anchor="w", padx=12, pady=(6, 6))
    WrapLabel(body, text=text, font=T.FONT_BODY, text_color=T.TEXT, inset=30).pack(anchor="w", fill="x", padx=12)
    var = tk.StringVar(value=options[0] if options else "")
    for o in options:
        ctk.CTkRadioButton(body, text=o, variable=var, value=o, font=T.FONT_BODY).pack(anchor="w", padx=18, pady=4)
    button(bar, ok_text, lambda: (setattr(d, "result", var.get()), d.destroy()), width=140).pack(side="right")
    button(bar, "Cancel", d.destroy, kind="secondary", width=100).pack(side="right", padx=8)
    return d.wait()


def two_choice(parent, title_text, text, first, second, kind_second="danger", height=None):
    """Two clear choices (no Cancel). Returns 1 for first, 2 for second, None if the dialog was closed."""
    lines = sum(1 + len(ln) // 80 for ln in text.splitlines())
    d = _Dialog(parent, title_text, 620, height or max(320, min(620, 190 + 21 * lines)))
    bar = ctk.CTkFrame(d, fg_color="transparent")
    bar.pack(side="bottom", fill="x", padx=22, pady=18)
    ctk.CTkLabel(d, text=title_text, font=T.FONT_H2, text_color=T.TEXT).pack(anchor="w", padx=22, pady=(18, 6))
    WrapLabel(d, text=text, font=T.FONT_BODY, text_color=T.TEXT, inset=44).pack(anchor="w", fill="x", padx=22)
    button(bar, second, lambda: (setattr(d, "result", 2), d.destroy()), kind=kind_second, width=150).pack(side="right")
    button(bar, first, lambda: (setattr(d, "result", 1), d.destroy()), width=190).pack(side="right", padx=8)
    return d.wait()


def ask_text(parent, title_text, prompt, initial=""):
    d = _Dialog(parent, title_text, 480, 200)
    ctk.CTkLabel(d, text=prompt, font=T.FONT_BODY, text_color=T.TEXT).pack(anchor="w", padx=22, pady=(20, 6))
    var = tk.StringVar(value=initial)
    e = ctk.CTkEntry(d, textvariable=var, width=430)
    e.pack(padx=22)
    bar = ctk.CTkFrame(d, fg_color="transparent")
    bar.pack(side="bottom", fill="x", padx=22, pady=16)
    button(bar, "OK", lambda: (setattr(d, "result", var.get()), d.destroy()), width=100).pack(side="right")
    button(bar, "Cancel", d.destroy, kind="secondary", width=100).pack(side="right", padx=8)
    e.bind("<Return>", lambda ev: (setattr(d, "result", var.get()), d.destroy()))
    d.after(150, e.focus_set)
    return d.wait()


class ScrollPage(ctk.CTkScrollableFrame):
    """A page body that scrolls when the window is short."""

    def __init__(self, parent, **kw):
        kw.setdefault("fg_color", "transparent")
        super().__init__(parent, **kw)
