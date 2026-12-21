"""Help: topics with illustrations, version history and About."""

import os
import sys
import subprocess

import customtkinter as ctk
from PIL import Image

from core.paths import asset, manual_path
from help_content import TOPICS
from version import APP_NAME, APP_TAGLINE, APP_VERSION, VERSION_NAME, RELEASE_DATE, COPYRIGHT, CHANGELOG

from .. import theme as T
from .. import widgets as W
from .base import Page

ABOUT = {"id": "about", "title": "About & version history", "image": "about", "blocks": []}


class HelpPage(Page):
    def build(self):
        self.images = {}
        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(0, weight=1)
        nav = ctk.CTkFrame(self, fg_color=T.PANEL, corner_radius=0, width=230)
        nav.grid(row=0, column=0, sticky="nsw")
        nav.grid_propagate(False)
        nav.pack_propagate(False)
        ctk.CTkLabel(nav, text="Help", font=T.FONT_H2, text_color=T.TEXT).pack(anchor="w", padx=16, pady=(16, 8))
        self.btns = {}
        for t in TOPICS + [ABOUT]:
            b = ctk.CTkButton(nav, text=t.get("nav", t["title"]), anchor="w", height=32, fg_color="transparent", text_color=T.TEXT,
                              hover_color=T.NAV_HOVER, font=T.FONT_LABEL, command=lambda tt=t: self.show_topic(tt))
            b.pack(fill="x", padx=8, pady=1)
            self.btns[t["id"]] = b
        W.button(nav, "Open User Manual (PDF)", self.open_manual, kind="secondary", width=200).pack(side="bottom", pady=14)
        self.body = W.ScrollPage(self)
        self.body.grid(row=0, column=1, sticky="nsew", padx=18, pady=12)
        self.show_topic(TOPICS[0])

    def show_topic_id(self, tid):
        for t in TOPICS + [ABOUT]:
            if t["id"] == tid:
                self.show_topic(t)
                return

    def _img(self, name, width=780):
        if not name:
            return None
        key = (name, width)
        if key not in self.images:
            p = asset("help", f"{name}.png")
            if not os.path.exists(p):
                return None
            im = Image.open(p)
            h = int(im.height * width / im.width)
            self.images[key] = ctk.CTkImage(im, size=(width, h))
        return self.images[key]

    def show_topic(self, t):
        for k, b in self.btns.items():
            b.configure(fg_color=T.NAV_ACTIVE if k == t["id"] else "transparent")
        for w in self.body.winfo_children():
            w.destroy()
        def top():
            try:
                self.body._parent_canvas.yview_moveto(0)   # a new topic starts at the top
            except Exception:
                pass
        top()
        self.after(50, top)                                # again once the new topic's height is known
        b = self.body
        ctk.CTkLabel(b, text=t["title"], font=T.FONT_H1, text_color=T.TEXT).pack(anchor="w", pady=(4, 10))
        self.update_idletasks()
        avail = max(500, self.body.winfo_width() - 60)
        img = self._img(t.get("image"), min(780, avail))
        if img:
            ctk.CTkLabel(b, image=img, text="").pack(anchor="w", pady=(0, 12))
        for kind, val in t.get("blocks", []):
            if kind == "p":
                W.WrapLabel(b, text=val, font=T.FONT_BODY, text_color=T.TEXT, inset=30).pack(anchor="w", fill="x", pady=4)
            elif kind == "h":
                ctk.CTkLabel(b, text=val, font=T.FONT_H3, text_color=T.TEXT).pack(anchor="w", pady=(10, 2))
            elif kind in ("bullets", "steps"):
                for i, item in enumerate(val):
                    row = ctk.CTkFrame(b, fg_color="transparent")
                    row.pack(anchor="w", fill="x", pady=2)
                    mark = f"{i + 1}." if kind == "steps" else "•"
                    ctk.CTkLabel(row, text=mark, font=T.FONT_BODY, text_color=T.ACCENT, width=26, anchor="ne").pack(side="left", anchor="n")
                    W.WrapLabel(row, text=item, font=T.FONT_BODY, text_color=T.TEXT, inset=50).pack(side="left", fill="x", expand=True)
        if t["id"] == "about":
            self._about(b)

    def _about(self, b):
        ctk.CTkLabel(b, text=f"{APP_NAME} {APP_VERSION} “{VERSION_NAME}”", font=T.FONT_H2,
                     text_color=T.TEXT).pack(anchor="w")
        ctk.CTkLabel(b, text=f"{APP_TAGLINE}  ·  released {RELEASE_DATE}", font=T.FONT_BODY,
                     text_color=T.MUTED).pack(anchor="w")
        ctk.CTkLabel(b, text=COPYRIGHT, font=T.FONT_LABEL, text_color=T.MUTED).pack(anchor="w", pady=(2, 12))
        ctk.CTkLabel(b, text="Version history", font=T.FONT_H3, text_color=T.TEXT).pack(anchor="w", pady=(6, 4))
        for entry in CHANGELOG:
            p = W.panel(b)
            p.pack(fill="x", pady=4)
            ctk.CTkLabel(p, text=f"{entry['version']}  “{entry['name']}”  ·  {entry['date']}", font=T.FONT_H3,
                         text_color=T.TEXT).pack(anchor="w", padx=14, pady=(10, 4))
            for it in entry["items"]:
                W.WrapLabel(p, text="\u2022 " + it, font=T.FONT_LABEL, text_color=T.TEXT).pack(anchor="w", fill="x", padx=14)
            ctk.CTkLabel(p, text="", height=6).pack()
        lic = ctk.CTkFrame(b, fg_color="transparent")
        lic.pack(anchor="w", fill="x", pady=10)
        W.WrapLabel(lic, text="Free to use and share unmodified. The source code is published for viewing; it "
                    "isn't open source and may not be modified, copied or decompiled (including with AI tools).",
                    font=T.FONT_SMALL, text_color=T.MUTED, inset=40).pack(anchor="w", fill="x")
        W.button(lic, "License information", self._license, kind="secondary", width=150, height=26).pack(anchor="w", pady=(6, 0))

    def _license(self):
        from core.security import LICENSE_TEXT
        W.message(self, "License information", LICENSE_TEXT.strip() + "\n\nThe full terms are in LICENSE.md in the "
                  "install folder.", "info")

    def open_manual(self):
        p = manual_path()
        if not p:
            W.message(self, "Manual not found", "User Manual.pdf isn't next to the Workbench. Reinstall, or build it with "
                      "generate_manual.py.", "warn")
            return
        if sys.platform == "win32":
            os.startfile(p)
        else:
            subprocess.Popen(["xdg-open", p])
