"""The Home page's "What are you looking to do?" box.

A small, offline intent matcher (no AI service, nothing leaves the PC):
  1. A pasted error message is matched against the known-errors database.
  2. The question is matched against INTENTS (what the app can do) by keywords
     and phrases, after light normalization (plurals, -ing/-ed, synonyms).
  3. Common admin tasks the app has no button for yet return the PowerShell
     command to run in the Console plus a web search.
  4. Nothing matches: suggest a web search.

Actions are strings the Home page understands:
  page:<key>  help:<topic id>  manual  scan_org  console:<command>  web:<query>
"""

import re

from . import known_errors as kb

SYN = {
    "big": "large", "biggest": "large", "largest": "large", "huge": "large", "bigger": "large", "giant": "large",
    "space": "size", "storage": "size", "usage": "size", "gb": "size", "sizes": "size",
    "full": "quota", "limit": "quota", "capacity": "quota", "over": "quota",
    "oof": "autoreply", "ooo": "autoreply", "vacation": "autoreply", "away": "autoreply", "outofoffice": "autoreply",
    "autoreplies": "autoreply", "auto": "autoreply",
    "forward": "forwarding", "forwards": "forwarding", "forwarded": "forwarding", "redirect": "forwarding",
    "alias": "alias", "aliases": "alias", "proxy": "alias", "proxyaddress": "alias", "addresses": "alias", "smtp": "alias",
    "delegate": "permission", "delegates": "permission", "fullaccess": "permission", "sendas": "permission",
    "access": "permission", "rights": "permission", "permissions": "permission",
    "inactive": "inactive", "unused": "inactive", "dashboard": "dashboard", "glance": "glance", "stale": "inactive", "dormant": "inactive", "logon": "signin",
    "login": "signin", "logged": "signin", "lastlogon": "signin", "connect": "signin", "sign": "signin",
    "csv": "export", "excel": "export", "spreadsheet": "export", "download": "export", "list": "export", "report": "report",
    "calendar": "calendar", "appointment": "calendar", "meeting": "calendar",
    "deleted": "deleted", "recoverable": "recoverable", "dumpster": "recoverable", "discoveryholds": "discovery",
    "discovery": "discovery", "hold": "hold", "holds": "hold", "retention": "retention", "policy": "policy",
    "archive": "archive", "archiving": "archive", "archives": "archive", "expanding": "autoexpand", "autoexpanding": "autoexpand",
    "purge": "purge", "purging": "purge", "clear": "purge", "empty": "purge", "cleanup": "purge", "clean": "purge",
    "mailbox": "mailbox", "mailboxes": "mailbox", "user": "user", "users": "user", "everyone": "all", "company": "all",
    "organization": "all", "org": "all", "tenant": "tenant", "companies": "tenant", "account": "account", "accounts": "account",
    "mfa": "mfa", "assistant": "mfa", "elc": "mfa", "group": "group", "groups": "group", "distribution": "group",
    "dl": "group", "license": "license", "licenses": "license", "licence": "license", "shared": "shared",
    "manual": "manual", "help": "help", "guide": "help", "documentation": "help",
}

STOP = set("a an the to of for in on at and or is are be my me i we our how do can what where which who show see "
           "find get with from it this that there their them all any some want need please".split()) - {"all"}


def _stem(w):
    for suf in ("ing", "ed", "es", "s"):
        if len(w) > 4 and w.endswith(suf):
            return w[: -len(suf)]
    return w


def tokens(text):
    text = re.sub(r"\b(can'?t|cannot|can not|unable to)\b", " cant ", (text or "").lower().replace("\u2019", "'"))
    text = re.sub(r"\b(isn'?t|doesn'?t|don'?t|won'?t|aren'?t|wasn'?t|didn'?t)\b", " not ", text)
    words = re.findall(r"[a-z0-9]+", text.replace("out of office", "outofoffice")
                       .replace("full access", "fullaccess").replace("send as", "sendas")
                       .replace("auto-expanding", "autoexpanding").replace("last logon", "lastlogon"))
    out = set()
    for w in words:
        if w in STOP:
            continue
        out.add(SYN.get(w, _stem(w)))
        out.add(w)
    return out


# Each intent: keys (any of these tokens score 1 each, required ones must all be present),
# phrases (substring of the lowercased question, score 3), answer, actions.
INTENTS = [
    {"keys": ["outage", "down", "health", "status", "service", "incident", "advisory", "microsoft", "everyone", "slow"],
     "need": [["outage", "outages", "down", "health", "status", "incident", "incidents", "advisory", "advisories", "degraded"]],
     "phrases": ["is microsoft down", "is exchange down", "is outlook down", "is teams down", "service health", "outage",
                 "service status", "is it us or microsoft", "is office 365 down", "is m365 down", "everyone can't"],
     "title": "Is Microsoft down? Service health",
     "answer": "Service health (sidebar, bottom group) shows open Microsoft 365 incidents and advisories for your tenant with "
               "Microsoft's latest update, read through the Entra ID sign-in. The Health dot in the status bar turns amber or "
               "red when Exchange, Entra, SharePoint, Teams or the Microsoft 365 suite has an issue. Microsoft public status "
               "shows big outages without signing in.",
     "actions": [("Service health", "page:svchealth")]},
    {"keys": ["favorite", "favorites", "favourite", "star", "pin", "shortcut", "quick", "most", "used"],
     "need": [["favorite", "favorites", "favourite", "favourites", "star", "starred", "pin", "pinned", "shortcut", "shortcuts"]],
     "phrases": ["favorites", "add to favorites", "pin a tool", "my tools", "most used"],
     "title": "Favorites",
     "answer": "Favorites keeps the tools you use most in one place, per account. Click \u2606 Favorite at the top of any "
               "tool's page (or right-click it in a section list); \u201cAdd with these inputs\u201d saves what you typed so "
               "it opens ready to run. Drag cards to reorder and add headings on the Favorites page.",
     "actions": [("Favorites", "page:favorites")]},
    {"keys": ["sign", "signin", "login", "log", "logon", "cant", "cannot", "unable", "locked", "user", "access", "password"],
     "need": [["sign", "signin", "login", "log", "logon", "locked", "access"], ["cant", "cannot", "unable", "locked", "trouble", "problem", "fails", "failing", "stuck", "why"]],
     "phrases": ["can't sign in", "cannot sign in", "can't log in", "cannot log in", "unable to sign in", "can't login", "locked out", "can't get in"],
     "title": "Why can't this person sign in?",
     "answer": "Entra ID Admin Center \u203a Why can't this person sign in? checks it all at once: account exists, sign-in blocked, license, "
               "password age, MFA methods and their recent failed sign-ins with the reason. Each problem points to the fix.",
     "actions": [("Why can't this person sign in?", "page:tool:e_whysignin"), ("Sign-in log", "page:tool:e_signins")]},
    {"keys": ["receiving", "getting", "email", "mail", "emails", "missing", "not", "arrive", "arriving", "bounce", "vendor"],
     "need": [["receiving", "getting", "arrive", "arriving", "missing", "receive", "get"], ["email", "emails", "mail", "message", "messages"]],
     "phrases": ["not receiving", "not getting", "isn't getting", "isn't receiving", "doesn't receive", "not arriving", "never arrived", "missing emails"],
     "title": "Why isn't this person getting email?",
     "answer": "Checks \u203a Why isn't this person getting email? checks everything that stops mail arriving: mailbox full, "
               "forwarding, inbox rules, who may send to it, their blocked senders, quarantine and the message trace. Add the "
               "sender's address to check one sender.",
     "actions": [("Why isn't this person getting email?", "page:tool:mail_why"), ("Message trace", "page:tool:trace")]},
    {"keys": ["microsoft", "365", "m365", "group", "unified", "team", "create", "new", "make", "office"],
     "need": [["group", "groups"], ["365", "m365", "unified", "microsoft", "office", "team"]],
     "phrases": ["microsoft 365 group", "m365 group", "office 365 group", "unified group"],
     "title": "Microsoft 365 groups: create, delete, restore",
     "answer": "Everyday Changes \u203a Create a Microsoft 365 group (owners, members, privacy). Advanced Fixes \u203a Delete a "
               "Microsoft 365 group. Entra ID Admin Center \u203a Deleted groups restores one deleted in the last 30 days.",
     "actions": [("Create a Microsoft 365 group", "page:tool:m365_create"), ("Deleted groups", "page:tool:e_deletedgroups"),
                 ("Delete a Microsoft 365 group", "page:tool:m365_delete")]},
    {"keys": ["restore", "deleted", "group", "groups", "undelete", "recover", "back"],
     "need": [["group", "groups", "team"], ["restore", "deleted", "undelete", "recover"]],
     "title": "Restore a deleted group",
     "answer": "Entra ID Admin Center \u203a Deleted groups lists Microsoft 365 and security groups deleted in the last 30 days; select "
               "them and Restore selected.",
     "actions": [("Deleted groups", "page:tool:e_deletedgroups")]},
    {"keys": ["password", "never", "expire", "expires", "expiration", "expiry", "set"],
     "need": [["password", "passwords"], ["never", "expire", "expires", "expiration", "expiry"]],
     "phrases": ["never expire", "password expiration", "stop password expiring"],
     "title": "Set a password to never expire (or expire again)",
     "answer": "Entra ID Admin Center \u203a Password expiration sets it for the users you list. Reports \u203a Password age shows who already "
               "has a never-expiring password.",
     "actions": [("Password expiration", "page:tool:e_pwdexpire"), ("Password age report", "page:tool:r_passwords")]},
    {"keys": ["size", "mailbox", "large", "report"], "need": [["size", "large", "report"]],
     "title": "See every mailbox's size and quota",
     "answer": "Mailboxes › Run mailbox report. Then use Show: Largest mailboxes, or type a number in "
               "“Size over (GB)” to list only mailboxes over that size. To hand it to someone, Reports › Mailbox "
               "sizes and quota exports to Excel, PDF or Word.",
     "actions": [("Open Mailboxes", "page:mailboxes"), ("Mailbox sizes report", "page:tool:r_mbxsize")]},
    {"keys": ["large", "size", "quota", "mailbox"], "need": [["large", "quota"]],
     "phrases": ["over a size", "bigger than", "larger than", "more than"],
     "title": "Find mailboxes over a certain size (or near their quota)",
     "answer": "Mailboxes › Run mailbox report, then enter the size in “Size over (GB)”, or a percent in "
               "“% of quota over”. Filters apply instantly.",
     "actions": [("Open Mailboxes", "page:mailboxes")]},
    {"keys": ["mailbox", "user", "detail", "one", "single", "person", "info", "look"], "need": [["detail", "one", "single", "person", "info", "look"]],
     "phrases": ["one user", "one person", "one mailbox", "single user", "look up", "lookup"],
     "title": "Look at one person's mailbox",
     "answer": "Mailboxes › type the address in “One mailbox” and click View details: size, quota, archive, "
               "every address, Recoverable Items, permissions and auto-reply.",
     "actions": [("Open Mailboxes", "page:mailboxes")]},
    {"keys": ["alias", "export", "email", "address", "all", "every"], "need": [["alias", "address"], ["export", "csv", "all", "every", "report", "excel"]],
     "title": "Export users with (or without) their aliases",
     "answer": "Reports › Email addresses and aliases lists every address in the tenant, one row each. Or Mailboxes › Run "
               "mailbox report › Export: aliases in one column, one row per address, or no aliases.",
     "actions": [("Addresses report", "page:tool:r_addresses"), ("Open Mailboxes", "page:mailboxes")]},
    {"keys": ["export", "csv", "mailbox", "user", "report", "excel", "pdf", "word", "docx", "xlsx", "print"],
     "need": [["export", "pdf", "word", "docx", "xlsx", "excel", "print", "reports"]],
     "phrases": ["export to", "to pdf", "to excel", "to word", "a report", "reports"],
     "title": "Run a report and export it (Excel, PDF, Word or CSV)",
     "answer": "Reports has ready-made reports (mailbox sizes, employee directory, licenses, inactive users, MFA, groups, "
               "forwarding, permissions, SharePoint ...). Run one, then Export\u2026 and pick the format. Every other "
               "results table exports to Excel or CSV the same way.",
     "actions": [("Open Reports", "page:reports"), ("Mailbox sizes report", "page:tool:r_mbxsize")]},
    {"keys": ["employee", "employees", "staff", "directory", "phone", "list", "everyone", "people", "contact", "org"],
     "need": [["employee", "employees", "staff", "directory", "people", "everyone"], ["list", "directory", "phone", "report", "export", "all"]],
     "phrases": ["phone list", "employee list", "list of employees", "list employees", "staff list", "company directory"],
     "title": "List employees (company directory)",
     "answer": "Reports \u203a Employee directory: name, email, job title, department, office, phones and manager, ready "
               "to export to Excel, PDF or Word.",
     "actions": [("Employee directory", "page:tool:r_directory"), ("All users", "page:tool:r_users")]},
    {"keys": ["license", "licenses", "wasted", "unused", "free", "available", "count", "report", "blocked", "disabled"],
     "need": [["license", "licenses"], ["report", "wasted", "unused", "free", "available", "count", "how", "many", "blocked", "disabled", "summary", "who"]],
     "phrases": ["license report", "how many licenses", "wasted license", "licenses are free"],
     "title": "License report (who has what, what's free, what's wasted)",
     "answer": "Reports \u203a License summary (owned, assigned, free), Licensed users and their licenses, and Blocked users "
               "still holding a license (usually leavers whose license can be freed).",
     "actions": [("License summary", "page:tool:r_licsummary"), ("Licensed users", "page:tool:r_licensed"),
                 ("Blocked users with a license", "page:tool:r_licwaste")]},
    {"keys": ["inactive", "stale", "signin", "users", "accounts", "old", "never"],
     "need": [["inactive", "stale", "never"], ["users", "accounts", "user", "account", "signin"]],
     "phrases": ["inactive users", "stale accounts", "never signed in", "not signed in"],
     "title": "Find inactive users (no sign-in for a while)",
     "answer": "Reports \u203a Inactive users: members who haven't signed in for the days you pick, or ever (needs Entra "
               "ID P1). For mailboxes nobody opens, Reports \u203a Unused mailboxes.",
     "actions": [("Inactive users", "page:tool:r_inactiveusers"), ("Unused mailboxes", "page:tool:r_inactivembx")]},
    {"keys": ["password", "expire", "expires", "never", "age", "old", "changed", "last"],
     "need": [["password", "passwords"], ["expire", "expires", "never", "age", "old", "changed", "last", "report"]],
     "title": "Password age and passwords that never expire",
     "answer": "Reports \u203a Password age: when each user last changed their password, with never-expiring ones flagged.",
     "actions": [("Password age", "page:tool:r_passwords")]},
    {"keys": ["group", "groups", "empty", "owner", "owners", "members", "list", "report", "distribution"],
     "need": [["group", "groups", "distribution"], ["empty", "owner", "owners", "list", "report", "all", "export", "members"]],
     "phrases": ["empty groups", "groups without", "list of groups", "group members", "groups with no members",
                 "clean up groups", "unused distribution lists"],
     "title": "Groups report (empty groups, owners, members)",
     "answer": "Reports \u203a Empty groups (no members, to clean up), All groups (member and owner counts), Group members "
               "(every group), or Distribution list members.",
     "actions": [("Empty groups", "page:tool:r_emptygroups"), ("All groups", "page:tool:r_groups"),
                 ("Group members", "page:tool:r_groupmembers"),
                 ("Distribution list members", "page:tool:r_dlmembers")]},
    {"keys": ["alias", "aliases", "address", "addresses", "check", "see", "show", "list", "what", "has", "current"],
     "need": [["alias", "address", "addresses"], ["check", "see", "show", "list", "what", "current", "has", "view", "mailbox", "user", "someone"]],
     "title": "See a mailbox's email addresses (aliases)",
     "answer": "Everyday Changes \u203a Email aliases with Action: Show current addresses lists them without changing "
               "anything. Every address in the tenant: Reports \u203a Email addresses and aliases.",
     "actions": [("Email aliases", "page:tool:alias"), ("All addresses (report)", "page:tool:r_addresses")]},
    {"keys": ["inactive", "signin", "unused", "license"], "need": [["inactive", "signin"]],
     "title": "Find inactive mailboxes (no sign-in for a while)",
     "answer": "Checks › Unused & inactive mailboxes lists mailboxes nobody has used in the days you pick, and lets you "
               "hide them or convert them to shared. It also lists inactive mailboxes (deleted users kept by a hold). "
               "The Mailboxes report has an Inactive view too.",
     "actions": [("Open Unused & inactive", "page:tool:inactive"), ("Open Mailboxes", "page:mailboxes")]},
    {"keys": ["dashboard", "overview", "glance", "summary", "health", "status", "tenant", "all"],
     "need": [["dashboard", "overview", "glance", "summary"]],
     "phrases": ["at a glance", "birds eye", "bird's eye", "big picture", "how is my tenant", "overall"],
     "title": "See the whole tenant at a glance",
     "answer": "Dashboard shows mailbox counts, forwarding, suspicious rules, quarantine, holds, inactive mailboxes and "
               "key tenant settings. Click any number to open the report behind it, with actions to fix what it finds.",
     "actions": [("Open Dashboard", "page:dashboard")]},
    {"keys": ["forwarding", "external", "audit"], "need": [["forwarding"]],
     "title": "See who forwards mail (forwarding audit)",
     "answer": "Mailboxes › Run mailbox report › Show: Forwarding audit. Forwarding to outside addresses is "
               "worth a look for security.",
     "actions": [("Open Mailboxes", "page:mailboxes")]},
    {"keys": ["permission", "who", "access", "mailbox", "open"], "need": [["permission", "access", "open"], ["who", "mailbox", "fullaccess", "sendas"]],
     "phrases": ["who has access", "who can open", "who can access", "who else has"],
     "title": "See who has access to a mailbox",
     "answer": "Checks \u203a Mailbox permissions lists Full Access, Send As and Send on Behalf for one mailbox (or every "
               "shared mailbox); Mailboxes \u203a One mailbox \u203a View details shows the same for one. Checks \u203a "
               "Calendar permissions covers its calendar.",
     "actions": [("Mailbox permissions", "page:tool:perms"), ("Calendar permissions", "page:tool:calperms")]},
    {"keys": ["autoreply", "status"], "need": [["autoreply"]], "phrases": ["is on", "turned on", "status"],
     "title": "Check someone's out-of-office",
     "answer": "Mailboxes › One mailbox › View details shows the auto-reply state. To turn it on or off, see "
               "the Console command below.",
     "actions": [("Open Mailboxes", "page:mailboxes")]},
    {"keys": ["calendar", "save", "wrong", "error", "drag", "something"], "need": [["calendar"]],
     "phrases": ["something went wrong", "can't save", "cannot save", "won't save"],
     "title": "“Something went wrong” saving calendar items",
     "answer": "That's usually a full Recoverable Items folder. Check the user on Recoverable Items. If it's over quota "
               "and DiscoveryHolds is most of it, use the Purge Wizard.",
     "actions": [("Check on Recoverable Items", "page:health"), ("How it works", "help:ri")]},
    {"keys": ["recoverable", "quota", "deleted", "full", "hidden"], "need": [["recoverable", "deleted"]],
     "title": "Check Recoverable Items (the hidden deleted-items folder)",
     "answer": "Recoverable Items › type the users and click Check users, or Scan whole organization. Each mailbox gets "
               "a color-coded verdict that names the hold.",
     "actions": [("Open Recoverable Items", "page:health")]},
    {"keys": ["all", "scan", "everyone", "recoverable", "quota"], "need": [["all", "scan"]],
     "title": "Scan the whole company for full Recoverable Items",
     "answer": "Recoverable Items › Scan whole organization. Turn on “Only show problems” to see just the "
               "ones that need attention.",
     "actions": [("Scan now", "scan_org"), ("Open Recoverable Items", "page:health")]},
    {"keys": ["discovery", "purge", "hold", "retention"], "need": [["discovery", "purge"]],
     "title": "Clear DiscoveryHolds (purge held items)",
     "answer": "Purge Wizard: exclude the user from the retention policy, wait for Success, Start purge, monitor, then "
               "re-add. The Next step card tells you what to do at each point.",
     "actions": [("Open Purge Wizard", "page:purge"), ("Read first", "help:purge")]},
    {"keys": ["archive", "enable", "autoexpand", "turn"], "need": [["archive", "autoexpand"]],
     "title": "Turn on the archive / auto-expanding archive",
     "answer": "Archive Fix: enables the archive and auto-expanding archive for the users you list, waits for Active, "
               "then starts the Managed Folder Assistant.",
     "actions": [("Open Archive Fix", "page:archive")]},
    {"keys": ["mfa", "start", "run", "managed", "folder"], "need": [["mfa", "managed"]],
     "title": "Start the Managed Folder Assistant",
     "answer": "Archive Fix starts it (with the GUID retry for 0x80040200). For a user already in the Purge Wizard, use "
               "Nudge.",
     "actions": [("Open Archive Fix", "page:archive")]},
    {"keys": ["retention", "policy", "exclude", "exclusion", "hold"], "need": [["retention", "policy", "exclude", "exclusion"]],
     "title": "Exclude a user from a retention policy",
     "answer": "Purge Wizard › add the user › Exclude from policy. Pick the policy on Accounts & Connect "
               "(Detect policies). Remember to re-add them when finished.",
     "actions": [("Open Purge Wizard", "page:purge")]},
    {"keys": ["policy", "status", "deploy", "deployment", "pending", "error", "retry"], "need": [["deploy", "deployment", "pending", "retry"]],
     "title": "Check or retry a retention policy deployment",
     "answer": "Purge Wizard › Retention policy › Check status or Retry deployment (needs Purview connected).",
     "actions": [("Open Purge Wizard", "page:purge")]},
    {"keys": ["case", "history", "progress", "track", "stalled", "chart"], "need": [["case", "history", "progress", "track", "stalled", "chart"]],
     "title": "Track a user's progress",
     "answer": "Cases keeps each user's stage, actions, notes and a size chart. Refresh now records a new point.",
     "actions": [("Open Cases", "page:cases")]},
    {"keys": ["tenant", "account", "add", "another", "switch", "company"], "need": [["tenant", "account", "another", "switch"]],
     "title": "Add or switch companies (accounts)",
     "answer": "Accounts & Connect › + Add account. Switch between companies from the Account menu at the top of the "
               "sidebar.",
     "actions": [("Open Accounts & Connect", "page:connect")]},
    {"keys": ["signin", "password", "certificate", "save", "credential"], "need": [["signin", "password", "certificate", "credential"]],
     "title": "Sign in / save admin credentials",
     "answer": "Accounts & Connect. Interactive (MFA) saves the account; Certificate signs in with no prompts; Saved password "
               "only works for accounts without MFA.",
     "actions": [("Open Accounts & Connect", "page:connect"), ("About sign-in types", "help:accounts")]},
    {"keys": ["purview", "compliance", "ipps"], "need": [["purview", "compliance", "ipps"]],
     "title": "Connect to Purview (Security & Compliance)",
     "answer": "Accounts & Connect › Connect Purview. It's only needed for retention policies (Purge Wizard).",
     "actions": [("Open Accounts & Connect", "page:connect")]},
    {"keys": ["module", "install", "update", "exchangeonlinemanagement"], "need": [["module", "install", "exchangeonlinemanagement"]],
     "title": "Install or update the ExchangeOnlineManagement module",
     "answer": "Accounts & Connect › Install / update. It installs for your Windows user; no admin rights needed.",
     "actions": [("Open Accounts & Connect", "page:connect")]},
    {"keys": ["command", "powershell", "console", "run", "script", "own"], "need": [["command", "powershell", "console", "script"]],
     "title": "Run my own PowerShell command",
     "answer": "Console: pick Exchange or Purview and type the command. Known errors get the same tips and fixes there.",
     "actions": [("Open Console", "page:console")]},
    {"keys": ["stuck", "frozen", "hang", "cancel", "slow", "not", "responding"], "need": [["stuck", "frozen", "hang", "cancel"]],
     "title": "Something seems stuck",
     "answer": "Click Cancel in the status bar. If it's still busy, Console › Restart sessions and sign in again.",
     "actions": [("Open Console", "page:console"), ("Troubleshooting", "help:trouble")]},
    {"keys": ["dark", "light", "theme", "color", "appearance", "threshold", "setting"], "need": [["dark", "light", "theme", "color", "appearance", "threshold", "setting"]],
     "title": "Change settings (appearance, thresholds, automatic fixes)",
     "answer": "Settings has the theme, warning thresholds, purge and archive timings, and how known errors are handled.",
     "actions": [("Open Settings", "page:settings")]},
    {"keys": ["manual", "help", "how"], "need": [["manual", "help"]],
     "title": "Open the User Manual",
     "answer": "The User Manual (PDF) covers every page. Help has the same topics with pictures.",
     "actions": [("Open User Manual", "manual"), ("Open Help", "page:help")]},
    {"keys": ["known", "error", "fix", "automatic"], "need": [["known"]],
     "title": "Which errors does the Workbench fix automatically?",
     "answer": "Help › Known errors and automatic fixes lists every recognized error and what the Workbench does about it.",
     "actions": [("Open the list", "help:known")]},
]

INTENTS += [
    {"keys": ["rule", "rules", "inbox", "suspicious", "hidden", "hacked", "compromised", "dot", "dots"],
     "need": [["rule", "hacked", "compromised", "suspicious", "hidden"]],
     "title": "Find (and delete) suspicious inbox rules",
     "answer": "Checks \u203a All mailbox rules lists every rule in every mailbox, including hidden ones, and flags rules "
               "named with dots or symbols, external forwarding, deleting or hiding mail. Select rules to disable or delete them.",
     "actions": [("Open All mailbox rules", "page:tool:rules")]},
    {"keys": ["grant", "give", "add", "permission"], "need": [["permission"], ["grant", "give", "add"]],
     "title": "Give someone access to a mailbox",
     "answer": "Everyday Changes \u203a Give Full Access (open the mailbox), Send As, or Send on Behalf. Each can be undone.",
     "actions": [("Give Full Access", "page:tool:grant_fa"), ("Send As", "page:tool:send_as")]},
    {"keys": ["remove", "revoke", "take", "permission"], "need": [["permission"], ["remove", "revoke", "take"]],
     "title": "Remove someone's access to a mailbox",
     "answer": "Everyday Changes \u203a Remove Full Access (or Send As / Send on Behalf with Action: Remove).",
     "actions": [("Remove Full Access", "page:tool:remove_fa")]},
    {"keys": ["autoreply", "set", "turn", "enable", "disable", "off", "schedule"], "need": [["autoreply"], ["set", "turn", "enable", "disable", "off", "schedule"]],
     "title": "Turn someone's out-of-office on or off",
     "answer": "Everyday Changes \u203a Out-of-office: Enabled, Scheduled or Disabled, with the inside and outside messages.",
     "actions": [("Open Out-of-office", "page:tool:oof_set")]},
    {"keys": ["autoreply", "who", "status", "list"], "need": [["autoreply"]],
     "title": "See who has out-of-office on",
     "answer": "Checks \u203a Out-of-office status (one person or everyone).",
     "actions": [("Open Out-of-office status", "page:tool:oof")]},
    {"keys": ["convert", "shared", "leaver", "left", "former", "employee", "offboard", "quit", "terminated"],
     "need": [["convert", "leaver", "left", "former", "offboard", "quit", "terminated"]],
     "title": "Offboard a leaver / convert to shared",
     "answer": "Advanced Fixes \u203a Offboard a leaver does out-of-office, forwarding, delegate access, group removal, hiding, "
               "convert to shared (removing the license when it's safe), block sign-in and OneDrive access for the manager "
               "in one pass. Everyday Changes \u203a Convert mailbox type does just the conversion and license.",
     "actions": [("Offboard a leaver", "page:tool:offboard"), ("Convert mailbox type", "page:tool:convert"),
                 ("Give OneDrive access", "page:tool:s_odaccess")]},
    {"keys": ["group", "member", "export", "list", "add", "remove"], "need": [["group"]],
     "title": "Groups and members",
     "answer": "Checks \u203a Groups & members lists groups or one group's members. Everyday Changes \u203a Group membership adds "
               "or removes people.",
     "actions": [("Groups & members", "page:tool:groups"), ("Group membership", "page:tool:group_member")]},
    {"keys": ["calendar", "permission", "share", "sharing", "access"], "need": [["calendar"], ["permission", "share", "sharing"]],
     "title": "Calendar sharing",
     "answer": "Checks \u203a Calendar permissions shows who has access; Everyday Changes \u203a Calendar sharing gives, changes "
               "or removes it.",
     "actions": [("Calendar sharing", "page:tool:cal_set"), ("Calendar permissions", "page:tool:calperms")]},
    {"keys": ["litigation", "hold", "legal", "preserve"], "need": [["litigation", "legal", "preserve"]],
     "title": "Litigation hold",
     "answer": "Advanced Fixes \u203a Litigation hold turns it on or off. Checks \u203a Holds report shows every hold.",
     "actions": [("Litigation hold", "page:tool:lit_hold"), ("Holds report", "page:tool:holds")]},
    {"keys": ["message", "trace", "track", "delivered", "email", "sent", "received", "bounce"],
     "need": [["trace", "delivered", "received", "bounce"]],
     "title": "Trace a message (was it delivered?)",
     "answer": "Checks \u203a Message trace searches the last 1\u201310 days by sender and/or recipient.",
     "actions": [("Open Message trace", "page:tool:trace")]},
    {"keys": ["mobile", "phone", "device", "wipe", "lost", "stolen"], "need": [["mobile", "phone", "device", "lost", "stolen"]],
     "phrases": ["wipe", "stolen", "lost phone"],
     "title": "Mobile devices (and wiping a lost phone)",
     "answer": "Checks \u203a Mobile devices lists them; select old ones to remove them (no wipe), or remove company data "
               "from a lost phone. Advanced Fixes \u203a Wipe a mobile device wipes one by its Identity.",
     "actions": [("Mobile devices", "page:tool:mobile"), ("Wipe a device", "page:tool:wipe")]},
    {"keys": ["hide", "gal", "address", "book", "show"], "need": [["hide", "gal"]],
     "title": "Hide a mailbox from the address list",
     "answer": "Everyday Changes \u203a Address list visibility.", "actions": [("Open it", "page:tool:gal")]},
    {"keys": ["alias", "add", "remove", "address", "extra"], "need": [["alias"], ["add", "remove", "extra"]],
     "title": "Add or remove an email alias",
     "answer": "Everyday Changes \u203a Email aliases.", "actions": [("Open Email aliases", "page:tool:alias")]},
    {"keys": ["quarantine", "spam", "phish", "junk", "blocked"], "need": [["quarantine", "spam", "phish", "junk"]],
     "title": "Quarantined messages",
     "answer": "Checks \u203a Email quarantine lists spam, phishing and malware held in the last few days. Select messages to "
               "release them, release them and allow the sender from now on, block the sender, or delete them.",
     "actions": [("Open Email quarantine", "page:tool:quarantine")]},
    {"keys": ["recover", "restore", "deleted", "undelete", "back", "lost", "email"], "need": [["recover", "restore", "undelete"]],
     "title": "Recover deleted email",
     "answer": "Advanced Fixes \u203a Recover deleted email: Preview what's in Recoverable Items, then Restore.",
     "actions": [("Recover deleted email", "page:tool:restore")]},
    {"keys": ["shared", "license", "50"], "need": [["shared"], ["license", "size", "report", "list"]],
     "title": "Shared mailboxes that need a license",
     "answer": "Checks \u203a Shared mailboxes & licenses flags any over 50 GB, with an archive, or on litigation hold.",
     "actions": [("Open it", "page:tool:shared")]},
    {"keys": ["external", "forwarding", "block", "policy", "tenant", "all"], "need": [["block", "policy"], ["forwarding"]],
     "title": "Block external auto-forwarding for everyone",
     "answer": "Tenant-wide \u203a External auto-forwarding (Default outbound policy).",
     "actions": [("Open it", "page:tool:forwarding_policy")]},
    {"keys": ["audit", "auditing", "setting", "turn", "on", "off"], "need": [["auditing"]],
     "title": "Mailbox auditing", "answer": "Tenant-wide \u203a Mailbox auditing; Checks \u203a Tenant settings overview shows it.",
     "actions": [("Open it", "page:tool:auditing")]},
    {"keys": ["tenant", "setting", "overview", "organization", "config"], "need": [["tenant", "organization", "config", "overview"]],
     "title": "Tenant settings overview", "answer": "Checks \u203a Tenant settings overview.",
     "actions": [("Open it", "page:tool:tenant_overview")]},
    {"keys": ["quota", "limit", "raise", "increase", "change", "set"], "need": [["quota"], ["raise", "increase", "change", "set"]],
     "title": "Change a mailbox's quota", "answer": "Advanced Fixes \u203a Mailbox quota (within what the license allows).",
     "actions": [("Open Mailbox quota", "page:tool:quota")]},
    {"keys": ["permission", "report", "shared", "who"], "need": [["permission"], ["report", "who", "shared", "list"]],
     "title": "Mailbox permissions report", "answer": "Checks \u203a Mailbox permissions (one mailbox or every shared mailbox).",
     "actions": [("Open it", "page:tool:perms")]},
    # ---------------- 1.3.0
    {"keys": ["password", "reset", "change", "forgot", "forgotten", "new", "random", "expired"], "need": [["password"]],
     "phrases": ["reset password", "forgot password", "change password", "password reset"],
     "title": "Reset a password",
     "answer": "Entra ID Admin Center \u203a Reset password: a random password (shown once), one you choose, or just require a change at "
               "next sign-in. It can sign them out everywhere too.",
     "actions": [("Reset password", "page:tool:e_password")]},
    {"keys": ["user", "employee", "starter", "hire", "onboard", "add", "create", "new", "account"],
     "need": [["user", "employee", "starter", "hire", "account", "person"], ["add", "create", "new", "onboard", "setup"]],
     "phrases": ["new user", "new employee", "new hire", "new starter", "add a user", "create a user", "onboard"],
     "title": "Add a new user",
     "answer": "Entra ID Admin Center \u203a Add a user: name, sign-in, password, license and groups in one form. The mailbox appears a few "
               "minutes after the license.",
     "actions": [("Add a user", "page:tool:e_create")]},
    {"keys": ["license", "assign", "remove", "free", "available", "count", "seat", "seats", "how", "many"], "need": [["license"]],
     "phrases": ["remove license", "assign license", "licenses free"],
     "title": "Licenses (assign, remove, how many are free)",
     "answer": "Entra ID Admin Center \u203a Licenses shows owned, assigned and free. Entra ID Admin Center \u203a Assign or remove licenses picks from the "
               "ones with free seats.",
     "actions": [("Licenses", "page:tool:e_licenses"), ("Assign or remove", "page:tool:e_license")]},
    {"keys": ["block", "disable", "stop", "lock", "signin", "user", "account", "allow", "enable"],
     "need": [["block", "disable", "stop", "lock", "allow", "enable"], ["signin", "account"]],
     "phrases": ["block sign", "disable account", "disable user", "lock out", "lock the account"],
     "title": "Block (or allow) someone's sign-in",
     "answer": "Entra ID Admin Center \u203a Block or allow sign-in. Blocking also signs them out of every session.",
     "actions": [("Block or allow sign-in", "page:tool:e_signin")]},
    {"keys": ["blocked", "restricted", "unblock", "sender", "sending", "send", "spam", "outbound", "entity", "entities"],
     "need": [["restricted", "unblock", "blocked", "entity", "entities"]],
     "phrases": ["restricted entities", "blocked from sending", "can't send", "cannot send", "unblock"],
     "title": "Unblock a user blocked from sending (Restricted entities)",
     "answer": "Checks \u203a Restricted entities lists users Microsoft blocked for sending spam. Secure the account first "
               "(Compromised account response), then select it and Unblock.",
     "actions": [("Restricted entities", "page:tool:restricted"), ("Compromised account response", "page:tool:e_compromised")]},
    {"keys": ["release", "allow", "whitelist", "safe", "quarantine", "sender", "future", "again"],
     "need": [["release", "allow", "whitelist", "safelist"]],
     "phrases": ["release and allow", "stop quarantining", "keeps getting quarantined", "whitelist"],
     "title": "Release mail and allow the sender from now on",
     "answer": "Checks \u203a Email quarantine \u203a select the messages \u203a Release + allow sender. To allow a sender "
               "or domain without a message, use Tenant-wide \u203a Allow a sender.",
     "actions": [("Email quarantine", "page:tool:quarantine"), ("Allow a sender", "page:tool:allow_org"),
                 ("Tenant allow/block list", "page:tool:allowblock")]},
    {"keys": ["block", "domain", "sender", "everyone", "spam", "stop"], "need": [["block"], ["domain", "sender", "address", "spammer"]],
     "title": "Block a sender or domain for everyone",
     "answer": "Tenant-wide \u203a Block senders. For one person only, use Everyday Changes \u203a Safe & blocked senders.",
     "actions": [("Block senders", "page:tool:block_org"), ("Safe & blocked senders", "page:tool:junk_set")]},
    {"keys": ["onedrive", "files", "sharepoint", "leaver", "manager", "boss", "access", "documents"],
     "need": [["onedrive", "files", "documents"]],
     "phrases": ["onedrive", "their files", "his files", "her files", "link to files", "create link", "onedrive link"],
     "title": "Open a user's or leaver's OneDrive (link to files)",
     "answer": "SharePoint & OneDrive \u203a Give access to a user's OneDrive: enter the user (or leaver), and the manager "
               "who gets access, or leave that blank for yourself (like the admin center's Create link to files). When it "
               "finishes, a window shows the link with Copy and Open buttons. Get the link only looks it up without "
               "changing access. SharePoint \u203a Keep deleted users' OneDrive sets how long it's kept after deletion.",
     "actions": [("OneDrive access", "page:tool:s_odaccess"), ("Keep deleted users' OneDrive", "page:tool:s_odret")]},
    {"keys": ["device", "phone", "mobile", "activesync", "old", "remove", "too", "many", "limit", "partnership"],
     "need": [["device", "phone", "mobile", "activesync", "partnership"], ["old", "remove", "many", "limit", "maximum", "purge", "stale"]],
     "phrases": ["too many devices", "old devices", "device limit", "remove old"],
     "title": "Remove old mobile devices (without wiping)",
     "answer": "Everyday Changes \u203a Clean up old mobile devices removes partnerships that haven't synced in a while (Preview "
               "first). Or select devices in Checks \u203a Mobile devices \u203a Remove selected devices.",
     "actions": [("Clean up old devices", "page:tool:mobile_cleanup"), ("Mobile devices", "page:tool:mobile")]},
    {"keys": ["phish", "phishing", "email", "message", "delete", "remove", "purge", "everyone", "all", "mailbox", "recall"],
     "need": [["phish", "phishing", "email", "message", "recall"], ["delete", "remove", "purge", "recall", "pull"]],
     "phrases": ["phishing email", "remove an email", "delete an email from", "from everyone", "recall"],
     "title": "Remove an email from everyone's mailbox",
     "answer": "Advanced Fixes \u203a Remove an email from mailboxes: search by subject and sender, preview the count, then delete. "
               "Needs Purview connected.",
     "actions": [("Remove an email", "page:tool:search_purge")]},
    {"keys": ["alias", "aliases", "address", "addres", "use", "used", "taken", "exist", "exists", "conflict", "already",
              "who", "has", "find", "proxy", "owns"],
     "need": [["alias", "aliases", "address", "addres", "proxy", "proxyaddress", "smtp", "com"]],
     "phrases": ["already in use", "already exists", "who has this address", "who uses", "does this alias exist",
                 "who has this alias", "who has the alias", "which user has this alias", "who owns this address",
                 "find an alias", "is this address taken", "proxy address is already being used", "which mailbox has this address"],
     "title": "Who uses this email address?",
     "answer": "Checks \u203a Who uses this email address? finds which mailbox, shared mailbox, room, group, contact or guest "
               "holds an address or alias, including deleted and inactive mailboxes. Type full addresses, just the name "
               "before the @ (every domain), or choose Contains to search for part of one. No export needed.",
     "actions": [("Who uses this address", "page:tool:who_uses"), ("Deleted mailboxes", "page:tool:softdeleted")]},
    {"keys": ["audit", "log", "deleted", "changed", "history", "activity", "track"],
     "need": [["audit", "log", "deleted", "changed", "activity", "history"]],
     "phrases": ["who deleted", "who changed", "audit log", "who sent"],
     "title": "Find who deleted or changed something (audit log)",
     "answer": "Checks \u203a Audit log search: deleted email, inbox rule changes, mailbox sign-ins, permission changes, "
               "Send As. Entra ID Admin Center \u203a Sign-in log shows sign-ins with IP and location.",
     "actions": [("Audit log search", "page:tool:audit"), ("Sign-in log", "page:tool:e_signins")]},
    {"keys": ["hacked", "compromised", "breach", "breached", "attacker", "hijacked", "phished", "takeover", "suspicious"],
     "need": [["hacked", "compromised", "breach", "breached", "attacker", "hijacked", "phished", "takeover"]],
     "phrases": ["hacked", "compromised", "breached", "hijacked"],
     "title": "Respond to a hacked account",
     "answer": "Entra ID Admin Center \u203a Compromised account response locks it down in one pass (block sign-in, sign out, new password, "
               "forwarding off, risky rules disabled). Then check the Sign-in log, MFA methods and Restricted entities.",
     "actions": [("Compromised account response", "page:tool:e_compromised"), ("All mailbox rules", "page:tool:rules"),
                 ("Sign-in log", "page:tool:e_signins")]},
    {"keys": ["mfa", "phone", "authenticator", "factor", "2fa", "lost", "new", "reset", "register", "verification", "tap"],
     "need": [["mfa", "authenticator", "factor", "2fa", "verification", "tap", "phone"], ["phone", "lost", "new", "reset", "register", "reregister", "method", "methods", "pass", "replaced", "broke", "broken"]],
     "phrases": ["lost phone", "new phone", "reset mfa", "temporary access pass", "re-register", "reregister"],
     "title": "Reset MFA (lost or new phone)",
     "answer": "Entra ID Admin Center \u203a Require MFA re-register removes their phones and Authenticator apps (like the portal button), "
               "so they set MFA up again at next sign-in. MFA methods removes just one method. A Temporary Access Pass "
               "lets them sign in once to set up the new phone.",
     "actions": [("Require MFA re-register", "page:tool:e_reregister"), ("MFA methods", "page:tool:e_methods"),
                 ("Temporary Access Pass", "page:tool:e_tap")]},
    {"keys": ["signin", "failed", "log", "logs", "history", "where", "location", "ip", "attempt", "attempts"],
     "need": [["signin"], ["failed", "log", "logs", "history", "location", "ip", "attempt", "attempts", "recent"]],
     "title": "See someone's sign-ins (and failed attempts)",
     "answer": "Entra ID Admin Center \u203a Sign-in log: app, IP, location and why a sign-in failed (needs Entra ID P1).",
     "actions": [("Sign-in log", "page:tool:e_signins")]},
    {"keys": ["team", "teams", "security", "m365", "group", "member", "add", "remove", "which", "in"],
     "need": [["team", "teams", "security", "m365"], ["group", "member", "add", "remove"]],
     "title": "Microsoft 365 and security group members",
     "answer": "Entra ID Admin Center \u203a Group members adds or removes people in Microsoft 365 (Teams) and security groups. Entra ID Admin Center \u203a "
               "Groups a user is in lists everything someone belongs to.",
     "actions": [("Group members", "page:tool:e_members"), ("Groups a user is in", "page:tool:e_usergroups")]},
    {"keys": ["team", "teams", "owner", "owners", "ownerless", "archive", "channel", "channels", "create", "new"],
     "need": [["team", "teams"], ["owner", "owners", "ownerless", "archive", "unarchive", "channel", "channels", "create", "new", "make", "role", "roles", "list", "all"]],
     "title": "Teams: owners, members, channels, archive, new team",
     "answer": "Teams Admin Center: All teams (double-click one for its members and owners), Teams with no owner, Team "
               "members and owners (make someone an owner or remove them), Add or remove from a team, Channels, Teams a "
               "person is in, Archive or unarchive, and Create a team.",
     "actions": [("All teams", "page:tool:t_teams"), ("Teams with no owner", "page:tool:t_ownerless"),
                 ("Team members and owners", "page:tool:t_members"), ("Create a team", "page:tool:t_create")]},
    {"keys": ["user", "details", "detail", "profile", "everything", "about", "person", "open"],
     "need": [["details", "detail", "profile", "everything", "overview"], ["user", "person", "account", "group"]],
     "title": "Everything about one user (or group)",
     "answer": "M365 Admin Center or Entra ID Admin Center › Active users: double-click a user (or select and click Open). "
               "The window shows their account, sign-ins, licenses, groups, roles and MFA methods, with buttons that open "
               "the right tool with them filled in (Authentication methods, Require MFA re-register, Reset password, "
               "Offboard ...). Back returns to the list. Groups work the same way from Active teams & groups: see and change "
               "members and owners in place.",
     "actions": [("Active users", "page:tool:e_users"), ("Active teams & groups", "page:tool:e_groups")]},
    {"keys": ["contact", "contacts", "external", "domain", "domains", "dns", "verified"],
     "need": [["contact", "contacts", "domain", "domains"]],
     "title": "Mail contacts and domains",
     "answer": "M365 Admin Center › Contacts lists mail contacts (hide from or show in the address book, or delete). "
               "M365 Admin Center › Domains lists your domains, which is the default and which are verified.",
     "actions": [("Contacts", "page:tool:m_contacts"), ("Domains", "page:tool:m_domains")]},
    {"keys": ["guest", "guests", "external", "invited"], "need": [["guest", "guests", "invited"]],
     "title": "Guest users", "answer": "Entra ID Admin Center \u203a Guest users: review and remove outside people.",
     "actions": [("Guest users", "page:tool:e_guests")]},
    {"keys": ["admin", "administrator", "global", "role", "roles"], "need": [["administrator", "global", "role", "roles"]],
     "title": "Who has admin roles", "answer": "Entra ID Admin Center \u203a Admin roles lists every role holder.",
     "actions": [("Admin roles", "page:tool:e_roles")]},
    {"keys": ["deleted", "restore", "undelete", "recover", "user", "account"], "need": [["deleted", "restore", "undelete", "recover"], ["user", "account"]],
     "title": "Restore a deleted user", "answer": "Entra ID Admin Center \u203a Deleted users: restore within 30 days (mailbox and OneDrive come back).",
     "actions": [("Deleted users", "page:tool:e_deleted")]},
    {"keys": ["create", "new", "make", "shared", "mailbox"], "need": [["create", "new", "make", "setup"], ["shared"]],
     "title": "Create a shared mailbox",
     "answer": "Everyday Changes \u203a Create a shared mailbox: name, address and the people who use it.",
     "actions": [("Create a shared mailbox", "page:tool:shared_create")]},
    {"keys": ["group", "list", "distribution", "outside", "external", "create", "new", "bounce", "owner", "owners"],
     "need": [["group"], ["outside", "external", "create", "new", "bounce", "owner", "owners", "setting", "settings"]],
     "title": "Distribution lists: create, settings, outside senders",
     "answer": "Everyday Changes \u203a Create a distribution list or Distribution list settings (outside senders, hide, owners). "
               "Checks \u203a Group settings & owners shows them all.",
     "actions": [("Create a list", "page:tool:dl_create"), ("List settings", "page:tool:dl_settings"),
                 ("Group settings & owners", "page:tool:group_settings")]},
    {"keys": ["transport", "flow", "rule", "rules", "disclaimer"], "need": [["transport", "flow", "disclaimer"]],
     "title": "Mail flow (transport) rules", "answer": "Checks \u203a Mail flow rules: see, disable, enable or delete them.",
     "actions": [("Mail flow rules", "page:tool:transport_rules")]},
    {"keys": ["room", "resource", "booking", "equipment", "book"], "need": [["room", "resource", "booking", "equipment"]],
     "title": "Rooms and booking settings",
     "answer": "Checks \u203a Rooms & equipment shows them; Everyday Changes \u203a Room booking settings changes auto-accept, "
               "conflicts, capacity and who can book. Convert mailbox type can make a mailbox a room.",
     "actions": [("Rooms & equipment", "page:tool:rooms"), ("Room booking settings", "page:tool:room_set")]},
    {"keys": ["pop", "imap", "smtp", "protocol", "protocols", "ews", "activesync", "scanner", "printer", "copier", "owa"],
     "need": [["pop", "imap", "smtp", "protocol", "protocols", "ews", "scanner", "printer", "copier", "owa"]],
     "title": "POP, IMAP, SMTP AUTH (scanners) and other protocols",
     "answer": "Checks \u203a Mailbox protocols shows them; Everyday Changes \u203a Mailbox protocols turns them on or off per "
               "mailbox. Tenant-wide \u203a SMTP AUTH and POP & IMAP for new mailboxes change the defaults.",
     "actions": [("Mailbox protocols", "page:tool:protocols_set"), ("Protocols report", "page:tool:protocols"),
                 ("SMTP AUTH (tenant)", "page:tool:smtp_auth_org")]},
    {"keys": ["junk", "safe", "sender", "senders", "blocked", "list"], "need": [["junk", "safe"], ["sender", "senders", "list", "domain"]],
     "title": "A user's safe and blocked senders",
     "answer": "Everyday Changes \u203a Safe & blocked senders adds or removes them; Checks \u203a Safe & blocked senders shows them.",
     "actions": [("Change them", "page:tool:junk_set"), ("See them", "page:tool:junk_config")]},
    {"keys": ["external", "tag", "warning", "banner", "outside"], "need": [["tag", "banner", "warning"]],
     "title": "Tag external email in Outlook", "answer": "Tenant-wide \u203a External sender tag in Outlook.",
     "actions": [("External sender tag", "page:tool:ext_tag")]},
    {"keys": ["dkim", "spf", "dmarc", "signing", "spoof", "spoofed", "mx", "dns", "domain", "spam", "junk"],
     "need": [["dkim", "spf", "dmarc", "signing", "mx", "dns", "spoof", "spoofed", "spoofing"]],
     "phrases": ["check spf", "check dmarc", "domain health", "is our spf right", "mx record", "our mail goes to spam",
                 "emails going to junk at other companies"],
     "title": "Email domain health (SPF, DKIM, DMARC, MX)",
     "answer": "Checks \u203a Email domain health checks every domain's MX, SPF, DMARC and DKIM and says what to add or "
               "change. Tenant-wide \u203a DKIM signing turns DKIM on (SPF and DMARC are DNS records at your DNS host).",
     "actions": [("Email domain health", "page:tool:domain_health"), ("DKIM signing", "page:tool:dkim")]},
    {"keys": ["subscription", "subscriptions", "renewal", "renew", "renews", "expire", "expires", "expiring", "trial", "license"],
     "need": [["subscription", "subscriptions", "renewal", "renew", "renews", "expire", "expires", "expiring", "trial", "trials"],
              ["license", "licenses", "subscription", "subscriptions", "trial", "trials", "renewal", "renew"]],
     "phrases": ["when do our licenses renew", "license renewal date", "subscription expiring", "trial ending"],
     "title": "Subscriptions and renewal dates",
     "answer": "Reports \u203a Subscriptions and renewal dates lists each subscription, whether it's a trial, how many "
               "licenses you own and use, and the next renewal or end date with the days left.",
     "actions": [("Subscriptions and renewal dates", "page:tool:r_subscriptions"), ("License summary", "page:tool:r_licsummary")]},
    {"keys": ["attachment", "attachments", "big", "large", "size", "send", "receive", "limit", "recipients"],
     "need": [["attachment", "attachments", "recipients"]],
     "phrases": ["too large", "too big to send", "attachment size"],
     "title": "Attachment size and recipient limits", "answer": "Everyday Changes \u203a Message size & recipient limits (up to 150 MB).",
     "actions": [("Message limits", "page:tool:msg_limits")]},
    {"keys": ["primary", "rename", "name", "change", "email", "address", "upn", "married", "signin"],
     "need": [["primary", "rename", "name", "upn", "married"], ["email", "address", "change", "signin"]],
     "title": "Change someone's email address or sign-in name",
     "answer": "Everyday Changes \u203a Primary email address (the old one stays as an alias). Entra ID Admin Center \u203a Change sign-in name "
               "changes the UPN.",
     "actions": [("Primary email address", "page:tool:primary_addr"), ("Change sign-in name", "page:tool:e_upn")]},
    {"keys": ["meeting", "meetings", "calendar", "cancel", "leaver", "orphan", "orphaned", "remove"],
     "need": [["meeting", "meetings", "calendar"], ["cancel", "leaver", "orphan", "orphaned", "left"]],
     "title": "Cancel a leaver's meetings", "answer": "Advanced Fixes \u203a Cancel a leaver's meetings (Preview first).",
     "actions": [("Cancel meetings", "page:tool:cancel_meetings")]},
    {"keys": ["deleted", "inactive", "old", "copy", "restore", "recover", "mailbox", "content"],
     "need": [["deleted", "inactive", "former"], ["copy", "restore", "recover", "get", "access"], ["mailbox", "mail", "email"]],
     "title": "Get mail back from a deleted mailbox",
     "answer": "Advanced Fixes \u203a Copy a deleted mailbox into another (deleted within 30 days, or inactive mailboxes kept by a "
               "hold). Or restore the whole user from Entra ID Admin Center \u203a Deleted users.",
     "actions": [("Copy a deleted mailbox", "page:tool:restore_into"), ("Deleted users", "page:tool:e_deleted")]},
    {"keys": ["permission", "everything", "everywhere", "person", "has", "can", "have", "does", "delegate", "delegated"],
     "need": [["permission", "access", "delegate", "delegated", "behalf"],
              ["everything", "everywhere", "person", "has", "can", "remove", "have", "does", "they", "user", "delegate", "delegated",
               "behalf", "access"]],
     "phrases": ["have access to", "can access", "what can", "delegate access", "delegated access", "send on behalf",
                 "mailboxes does", "mailboxes they", "access does", "can this person"],
     "title": "Everything a person can access (and removing it)",
     "answer": "Checks \u203a What can this person access? lists every mailbox they can open (Full Access) or send as "
               "(Send As, Send on Behalf), with the mailbox type so shared mailboxes stand out, including access through "
               "security groups. Options add calendar delegate and folder permissions, groups they own and mailboxes "
               "forwarding to them. Advanced Fixes \u203a Remove a person's access everywhere removes it all.",
     "actions": [("What can this person access?", "page:tool:access_by_user"), ("Remove access everywhere", "page:tool:remove_access")]},
    {"keys": ["folder", "folders", "why", "full", "biggest"], "need": [["folder", "folders"]],
     "title": "Which folders fill a mailbox", "answer": "Checks \u203a Mailbox folder sizes.",
     "actions": [("Folder sizes", "page:tool:folder_sizes")]},
    {"keys": ["sharepoint", "site", "sites", "member", "members", "owner", "sharing", "lock"],
     "need": [["sharepoint", "site", "sites"]],
     "title": "SharePoint sites (access, members, sharing)",
     "answer": "SharePoint & OneDrive: sites, who has access, site admins, site members, sharing, locks, storage and deleted sites.",
     "actions": [("SharePoint sites", "page:tool:s_sites"), ("Who has access", "page:tool:s_siteusers"), ("Site members", "page:tool:s_sitegroup")]},
    {"keys": ["export", "save", "command", "commands", "powershell", "script", "session", "history"],
     "need": [["command", "commands", "powershell", "script", "session"], ["export", "save", "history", "copy"]],
     "title": "Export the PowerShell commands from this session",
     "answer": "Console \u203a Export session commands saves everything that ran as a .ps1 (short commands or full scripts; "
               "passwords are never included).",
     "actions": [("Open Console", "page:console")]},
    {"keys": ["recent", "recently", "created", "new"], "need": [["recent", "recently"]],
     "phrases": ["recently created", "new mailboxes"],
     "title": "Recently created mailboxes and groups", "answer": "Checks \u203a Recently created.",
     "actions": [("Recently created", "page:tool:recent")]},
    {"keys": ["splash", "screen", "startup", "loading", "start", "faster", "opens"],
     "need": [["splash", "loading", "startup"]],
     "phrases": ["splash screen", "turn off the splash", "start faster", "loading screen"],
     "title": "Splash screen at startup",
     "answer": "While the Workbench starts, a splash screen shows progress while every section is prepared. Settings "
               "\u203a Splash screen turns it off (the window opens sooner and sections are prepared in the background) "
               "or changes its style; Preview shows it.",
     "actions": [("Settings", "page:settings")]},
    {"keys": ["log", "logs", "errors", "folder", "where", "file", "shutdown"],
     "need": [["log", "logs", "errors.log", "logfile"]],
     "phrases": ["where are the logs", "log folder", "error log", "errors.log", "shutdown.log"],
     "title": "Log files",
     "answer": "Console \u203a Open log folder. errors.log records errors from buttons and timers, shutdown.log records "
               "Windows restarts while the Workbench was open, and each day's console is saved there.",
     "actions": [("Console", "page:console"), ("Troubleshooting", "help:trouble")]},
    {"keys": ["session", "expired", "signed", "out", "reconnect", "timeout", "token", "stay"],
     "need": [["expired", "expire", "expires", "reconnect", "timeout", "token", "timed"]],
     "phrases": ["session expired", "signed out", "token expired", "stay signed in", "reconnect"],
     "title": "Session expired or signed out",
     "answer": "Sign-ins renew themselves while the Workbench is open. If one ends anyway (a Conditional Access sign-in "
               "frequency policy, a password change, the PC sleeping), the Workbench recognizes the error and offers "
               "Reconnect, then runs the command again. Accounts & Connect shows each connection.",
     "actions": [("Accounts & Connect", "page:connect")]},
    {"keys": ["close", "closing", "exit", "quit", "won't", "stuck", "shut"],
     "need": [["close", "closing", "exit", "quit"], ["app", "workbench", "window", "program", "application"]],
     "phrases": ["app won't close", "closing the workbench", "exit the app", "close the app"],
     "title": "Closing the Workbench",
     "answer": "Closing signs every PowerShell session out properly; a window shows each one closing, and the app exits "
               "by itself (Exit now is there if it takes long). If something is still running it asks first. If "
               "closing ever fails, it closes anyway, and errors.log in the log folder says why.",
     "actions": [("Tasks", "page:tasks"), ("Troubleshooting", "help:trouble")]},
    {"keys": ["compare", "changed", "changes", "difference", "previous", "last", "saved", "report", "week", "ago"],
     "need": [["compare", "changed", "changes", "difference", "saved", "previous", "older", "old", "ago"]],
     "phrases": ["what changed", "compare reports", "since last time", "last week", "previous report", "saved report",
                 "old report"],
     "title": "Saved reports and comparing two runs",
     "answer": "Reports run on the whole tenant are saved with their date and show again when you open them, even after "
               "closing or updating the Workbench. Compare with previous (next to Export) shows what was added, removed "
               "or changed since the run before, and exports the changes to Excel or CSV.",
     "actions": [("Reports", "page:reports"), ("Mailboxes report", "page:mailboxes")]},
    {"keys": ["reset", "demo", "start", "over", "defaults", "clean", "undo"],
     "need": [["demo"], ["reset", "over", "defaults", "clean", "fresh"]],
     "phrases": ["reset the demo", "reset demo", "start the demo over", "demo back to defaults"],
     "title": "Reset the demo",
     "answer": "Changes you make in Demo mode are kept between runs. \u21ba Reset demo (under the DEMO MODE badge, or "
               "Settings \u203a Live or Demo mode) puts the Contoso tenant, cases, tasks and favorites back to how they were "
               "the first time and restarts the Workbench. Live mode is never touched.",
     "actions": [("Settings", "page:settings")]},
    {"keys": ["export", "import", "backup", "back", "restore", "move", "transfer", "migrate", "new", "pc", "computer", "settings", "accounts", "favorites"],
     "need": [["export", "import", "backup", "restore", "move", "transfer", "migrate", "copy"], ["settings", "accounts", "favorites", "passwords", "pc", "computer", "laptop", "up"]],
     "phrases": ["export settings", "import settings", "back up settings", "move to a new pc", "new computer"],
     "title": "Export or import your settings (move to another PC)",
     "answer": "Settings \u203a Back up and restore. Export settings saves your accounts, Favorites and settings (and, "
               "if you tick them, saved passwords and saved reports, in a file protected with a password you choose). "
               "Import settings brings them in on the other PC; the Workbench restarts afterward.",
     "actions": [("Settings", "page:settings")]},
    {"keys": ["reset", "everything", "factory", "defaults", "fresh", "wipe", "clear", "settings", "accounts", "uninstall", "remove"],
     "need": [["reset", "factory", "fresh", "wipe", "clear", "uninstall"], ["everything", "settings", "defaults", "accounts", "data", "install", "all", "factory"]],
     "phrases": ["reset everything", "factory reset", "fresh install", "remove all settings", "clear all settings"],
     "title": "Reset everything, or remove settings when uninstalling",
     "answer": "Settings \u203a Reset everything (red box at the bottom, Live mode) deletes saved accounts and sign-ins, "
               "Favorites, settings, cases, tasks, saved reports and logs, and restarts like a fresh install (type RESET to "
               "confirm). When uninstalling, answer No to keep your settings (default, for reinstalling) or Yes to remove them all. "
               "Installing over the current version only updates the app.",
     "actions": [("Settings", "page:settings")]},
]

# Common admin tasks without a button yet: give the Console command and a web search.
NOT_YET = [
    {"keys": ["dynamic", "distribution", "group", "ddg", "refresh", "membership", "members"], "need": [["dynamic", "ddg"]],
     "phrases": ["dynamic distribution", "dynamic group", "dynamic list"],
     "title": "Dynamic distribution groups (create, refresh membership)",
     "command": "New-DynamicDistributionGroup -Name \"All Chicago staff\" -IncludedRecipients MailboxUsers -ConditionalCustomAttribute1 Chicago\n"
                "Set-DynamicDistributionGroup \"All Chicago staff\" -ForceMembershipRefresh\n"
                "Get-DynamicDistributionGroupMember \"All Chicago staff\" | Format-Table DisplayName, PrimarySmtpAddress",
     "web": "Exchange Online dynamic distribution group ForceMembershipRefresh"},
    {"keys": ["teams", "team", "channel", "meeting", "policy", "phone", "calling"], "need": [["channel", "calling", "voicemail"]],
     "title": "Teams channels, calling and policies",
     "command": "# Needs the MicrosoftTeams module:  Install-Module MicrosoftTeams ; Connect-MicrosoftTeams\nGet-Team | Format-Table DisplayName, Visibility",
     "web": "MicrosoftTeams PowerShell manage channels policies"},
    {"keys": ["intune", "compliance", "enroll", "enrolled", "laptop", "autopilot", "managed"], "need": [["intune", "compliance", "enroll", "enrolled", "autopilot"]],
     "title": "Intune devices and compliance",
     "command": "# Intune uses Microsoft Graph:  Invoke-MgGraphRequest GET v1.0/deviceManagement/managedDevices",
     "web": "Intune managed devices PowerShell Microsoft Graph"},
    {"keys": ["conditional", "access", "location", "country", "policy", "geo"], "need": [["conditional"]],
     "title": "Conditional Access policies",
     "command": "Invoke-MgGraphRequest GET v1.0/identity/conditionalAccess/policies   # in the Console's Entra ID session",
     "web": "Conditional Access policy block countries Entra"},
    {"keys": ["pst", "import", "export", "backup"], "need": [["pst", "backup"]],
     "title": "Import or export PST files",
     "command": "# PST import/export runs from the Purview portal (Content search > Export, or Data lifecycle > Import).",
     "web": "Microsoft 365 export mailbox to PST Purview"},
    {"keys": ["create", "new", "transport", "rule", "disclaimer", "signature"], "need": [["create", "new", "add"], ["transport", "disclaimer", "signature"]],
     "title": "Create a mail flow rule (disclaimer, signature)",
     "command": "New-TransportRule -Name \"External disclaimer\" -SentToScope NotInOrganization -ApplyHtmlDisclaimerText \"<p>...</p>\" -ApplyHtmlDisclaimerFallbackAction Wrap",
     "web": "New-TransportRule disclaimer Exchange Online"},
]


def _score(item, toks, text):
    for group in item.get("need", []):
        if not any(k in toks for k in group):
            return 0
    s = 2 * len(item.get("need", []))           # every required idea present counts double
    s += sum(1 for k in item["keys"] if k in toks)
    s += sum(3 for ph in item.get("phrases", []) if ph in text)
    return s


PRODUCT_WORDS = ("exchange", "entra", "azure", "graph", "sharepoint", "onedrive", "microsoft", "office 365", "m365",
                 "outlook", "teams", "purview", "aadsts", "powershell", "intune", "defender")
ERROR_WORDS = re.compile(r"(error|exception|failed|failure|denied|not recognized|couldn't|could not|cannot|can't|"
                         r"invalid|unable|forbidden|not found|aadsts\d+|0x[0-9a-f]{6,}|\b[45]\d\d\b|:\s)", re.I)


def looks_like_error(text):
    """A pasted error message rather than a question."""
    t = (text or "").strip()
    return bool(ERROR_WORDS.search(t)) and (len(t) > 25 or bool(re.search(r"aadsts\d+|0x[0-9a-f]{6,}", t, re.I)))


def web_query(text):
    """Turn a pasted error into a search: first meaningful lines, without anything that identifies you or your
    tenant (emails, GUIDs, URLs, server names, long IDs, timestamps), max ~200 characters."""
    t = (text or "").strip()
    lines = [l.strip() for l in t.splitlines() if l.strip() and not re.match(r"^(at |\+ |~|CategoryInfo|FullyQualifiedErrorId|"
                                                                          r"Status: |Date: |Headers|Trace ?Id|Correlation ?Id|Timestamp)", l.strip(), re.I)]
    t = " ".join(lines[:3]) or t
    t = re.sub(r"[\w.+'-]+@[\w-]+(\.[\w-]+)+", " ", t)                                   # email addresses
    t = re.sub(r"\b[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\b", " ", t, flags=re.I)   # GUIDs
    t = re.sub(r"https?://\S+", " ", t)                                                     # URLs
    t = re.split(r"\s(?:CategoryInfo|FullyQualifiedErrorId|At line:\d|\+ CategoryInfo)", t)[0]          # PowerShell trailer
    t = re.sub(r"\b[\w.-]+\.(prod\.)?outlook\.com\b", " ", t, flags=re.I)                      # Exchange server names
    t = re.sub(r"\b[\w-]+(-my|-admin)?\.(sharepoint|onmicrosoft)\.com\S*", " ", t, flags=re.I)     # tenant names
    t = re.sub(r"\b\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}(:\d{2})?(\.\d+)?Z?\b", " ", t)       # timestamps
    t = re.sub(r"\b[0-9a-f]{20,}\b", " ", t, flags=re.I)                                     # long hex IDs
    t = re.sub(r"\s+", " ", t).strip(" .:-")
    t = re.sub(r"(\s+(for|on|at|to|from|by|in|server|user|correlation|request id))+\s*$", "", t, flags=re.I).strip(" .:-")
    if len(t) > 200:
        t = t[:200].rsplit(" ", 1)[0]
    if not any(w in t.lower() for w in PRODUCT_WORDS):
        m = re.search(r"\b[A-Z][a-z]+-(SPO|Mg|PnP)?\w+", t)
        prefix = ("SharePoint Online" if m and m.group(1) == "SPO" else "Microsoft Graph PowerShell" if m and m.group(1) == "Mg"
                  else "PnP PowerShell" if m and m.group(1) == "PnP" else "Exchange Online PowerShell" if m else "Microsoft 365")
        t = prefix + " " + t
    return t


def ask(question):
    """Return a list of result dicts: {kind, title, text, actions, command?}."""
    q = (question or "").strip()
    if not q:
        return []
    text = q.lower()
    results = []
    e = kb.match(q)
    if e and (len(q) > 25 or any(ch in q for ch in ":'\"0123456789")):
        how = {"auto": "The Workbench fixes this automatically when it happens.",
               "ask": "The Workbench offers to fix this when it happens.",
               "info": "The Workbench can't fix this for you, but here's what to do."}
        tools = [(label, "page:" + page) for label, page in (e.get("tools") or [])]
        if e.get("audience") == "user":
            tail = "Use the buttons below to check or fix it." if tools else \
                "The Workbench has no tool for this one; Check the web searches for it."
            title = f"Known user error: {e['title']}"
        else:
            tail = how.get(e["mode"] if e.get("action") else "info")
            title = f"Known error: {e['title']}"
        user = e.get("audience") == "user"
        web = user and not tools
        acts = tools[:3] if tools else ([("Check the web", "web:" + web_query(q))] if web else [])
        results.append({"kind": "error", "title": title, "text": f"{e['cause']}\n\nFix: {e['fix']}\n\n{tail}",
                        "search": web_query(q) if web else None,
                        "actions": acts + [("All known errors", "help:known")]})
    toks = tokens(q)
    scored = sorted(((_score(i, toks, text), n, i) for n, i in enumerate(INTENTS)), key=lambda x: (-x[0], x[1]))
    nyet = sorted(((_score(i, toks, text), n, i) for n, i in enumerate(NOT_YET)), key=lambda x: (-x[0], x[1]))
    best = scored[0][0] if scored else 0
    best_ny = nyet[0][0] if nyet else 0
    if best_ny >= 3 and best_ny >= best:
        it = nyet[0][2]
        results.append({"kind": "notyet", "title": it["title"],
                        "text": "The Workbench doesn't have a button for this yet. You can run it in the Console "
                                "(change the addresses first):",
                        "command": it["command"],
                        "actions": [("Open in Console", "console:" + it["command"]), ("Search the web", "web:" + it["web"])]})
    for sc, _, it in scored:
        if sc >= 3 and sc >= best * 0.6 and len([r for r in results if r["kind"] == "feature"]) < 3:
            results.append({"kind": "feature", "title": it["title"], "text": it["answer"], "actions": it["actions"]})
    if not results:
        if looks_like_error(q):
            wq = web_query(q)
            results.append({"kind": "none", "title": "No match for this error",
                            "text": "This error isn't in the Workbench's list of known errors. Check the web opens your "
                                    "default browser and searches for it. Email addresses, GUIDs, links and server names are "
                                    "removed from the search first.",
                            "search": wq,
                            "actions": [("Check the web", "web:" + wq), ("All known errors", "help:known")]})
        else:
            results.append({"kind": "none", "title": "The Workbench may not have that feature",
                            "text": "Nothing here matches that. Check the web opens your default browser with a search for "
                                    "it; most Microsoft 365 tasks can then be run from the Console.",
                            "search": web_query(q),
                            "actions": [("Check the web", "web:" + web_query(q)), ("Open Console", "page:console")]})
    return results


EXAMPLES = ["Reset a password", "Suspicious inbox rules", "Unblock a sender", "Offboard a leaver", "0x80040200"]
