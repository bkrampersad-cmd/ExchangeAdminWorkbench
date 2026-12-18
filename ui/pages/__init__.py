"""Page registry. NAV is the sidebar order (None = divider).

The four Exchange risk sections (Checks, Everyday Changes, Advanced Fixes, Tenant-wide) and the
Entra ID, SharePoint & OneDrive and Reports sections are CategoryPages; each holds its own sub-tabs (see category.py, LOCATION maps a
sub-tab key such as "mailboxes" or "tool:perms" to its section).
"""

from functools import partial

from .home import HomePage
from .dashboard import DashboardPage
from .connect import ConnectPage
from .category import CategoryPage, LOCATION, ITEMS
from .cases import CasesPage
from .tasks import TasksPage
from .favorites import FavoritesPage
from .svchealth import ServiceHealthPage
from .console import ConsolePage
from .settings import SettingsPage
from .help import HelpPage

PAGES = {
    "home": HomePage,
    "dashboard": DashboardPage,
    "connect": ConnectPage,
    "checks": partial(CategoryPage, cat="checks"),
    "changes": partial(CategoryPage, cat="changes"),
    "advanced": partial(CategoryPage, cat="advanced"),
    "tenant": partial(CategoryPage, cat="tenant"),
    "m365": partial(CategoryPage, cat="m365"),
    "entra": partial(CategoryPage, cat="entra"),
    "teams": partial(CategoryPage, cat="teams"),
    "sharepoint": partial(CategoryPage, cat="sharepoint"),
    "reports": partial(CategoryPage, cat="reports"),
    "cases": CasesPage,
    "tasks": TasksPage,
    "favorites": FavoritesPage,
    "svchealth": ServiceHealthPage,
    "console": ConsolePage,
    "settings": SettingsPage,
    "help": HelpPage,
}

# (key, label, icon, risk color or None). NAV is the top of the sidebar; NAV_BOTTOM sits at the bottom,
# under a fading divider (the way Outlook Tools does it).
NAV = [
    ("home", "Home", "\u2302", None),
    ("dashboard", "Dashboard", "\u25a6", None),
    ("favorites", "Favorites", "\u2605", None),
    ("reports", "Reports", "\u25c9", "#0090FF"),
    None,
    ("checks", "Checks", "\u25c9", "#30A46C"),
    ("changes", "Everyday Changes", "\u25c9", "#3D85F7"),
    ("advanced", "Advanced Fixes", "\u25c9", "#F76B15"),
    ("tenant", "Tenant-wide", "\u25c9", "#E5484D"),
    None,
    ("m365", "M365 Admin Center", "\u25c9", "#D6336C"),
    ("entra", "Entra ID Admin Center", "\u25c9", "#8E4EC6"),
    ("teams", "Teams Admin Center", "\u25c9", "#5B5FC7"),
    ("sharepoint", "SharePoint & OneDrive", "\u25c9", "#12A594"),
    None,
    ("cases", "Cases", "\u2630", None),
    ("tasks", "Tasks", "\u23f1", None),
]
NAV_BOTTOM = [
    ("svchealth", "Service health", "\u2665", None),
    ("connect", "Accounts & Connect", "\u21c4", None),
    ("console", "Console", "\u203a", None),
    ("settings", "Settings", "\u2699", None),
    ("help", "Help", "?", None),
]
