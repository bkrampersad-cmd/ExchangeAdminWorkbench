"""Colors and fonts for the Workbench. Tuples are (light, dark) for customtkinter."""

import sys

_UI = "Segoe UI" if sys.platform == "win32" else "DejaVu Sans"
_UI_SEMI = "Segoe UI Semibold" if sys.platform == "win32" else "DejaVu Sans"
_MONO = "Cascadia Mono" if sys.platform == "win32" else "DejaVu Sans Mono"

FONT_H1 = (_UI_SEMI, 24)
FONT_H2 = (_UI_SEMI, 17)
FONT_H3 = (_UI_SEMI, 14)
FONT_BODY = (_UI, 13)
FONT_LABEL = (_UI, 12)
FONT_SMALL = (_UI, 11)
FONT_NAV = (_UI, 13)
FONT_MONO = (_MONO, 11)
FONT_TABLE = (_UI, 10)
FONT_TABLE_HEAD = (_UI_SEMI, 10)
FONT_BIG_NUM = (_UI_SEMI, 28)

BG = ("#F2F4F8", "#0E1320")
PANEL = ("#FFFFFF", "#161D2D")
PANEL_ALT = ("#F7F9FC", "#1B2336")
SIDEBAR = ("#E6EAF2", "#0A0F1A")
BORDER = ("#D8DEE9", "#26304A")
TEXT = ("#182033", "#E7EBF3")
MUTED = ("#5B6478", "#8C95A8")
ACCENT = ("#2F6FE4", "#3D85F7")
ACCENT_HOVER = ("#2259BF", "#2D6CD6")
NAV_ACTIVE = ("#D5DEF0", "#1C2843")
NAV_HOVER = ("#DCE3F0", "#151E32")
DANGER = ("#D93A3F", "#E5484D")
DANGER_HOVER = ("#B52E33", "#C93C41")
CONSOLE_BG = ("#F9FAFC", "#090D16")

LEVEL_COLORS = {
    "over": "#E5484D",
    "critical": "#F76B15",
    "warning": "#E2A400",
    "ok": "#30A46C",
    "error": "#8E4EC6",
}

STAGE_COLORS = {
    "open": "#8C95A8",
    "archive": "#3D85F7",
    "excluded": "#E2A400",
    "purging": "#F76B15",
    "ready": "#30A46C",
    "done": "#5B6478",
}

CONSOLE_COLORS = {
    "dark": {"cmd": "#5AB0FF", "out": "#D5DAE3", "err": "#FF6B6B", "warn": "#F5B700",
             "ok": "#4CC38A", "info": "#8C95A8", "ts": "#5B6478", "sess": "#B38CFF", "tip": "#22C3B2"},
    "light": {"cmd": "#1A5FD0", "out": "#1D2433", "err": "#C62828", "warn": "#9A6B00",
              "ok": "#1E7F4F", "info": "#5B6478", "ts": "#8C95A8", "sess": "#7A3FD1", "tip": "#0B7F74"},
}

TREE = {
    "dark": {"bg": "#161D2D", "fg": "#E7EBF3", "field": "#161D2D", "head_bg": "#1F2840", "head_fg": "#C9D1E0",
             "sel": "#2D4A86", "alt": "#1A2236"},
    "light": {"bg": "#FFFFFF", "fg": "#182033", "field": "#FFFFFF", "head_bg": "#E9EDF5", "head_fg": "#2B3447",
              "sel": "#C8D8F7", "alt": "#F6F8FC"},
}


def pick(pair, mode):
    """Pick the light or dark value of a (light, dark) tuple."""
    if isinstance(pair, (tuple, list)):
        return pair[1] if mode == "dark" else pair[0]
    return pair
