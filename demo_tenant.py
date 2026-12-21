"""Demo mode: the Contoso tenant's changeable state, and the code that applies changes to it.

Every change the Workbench makes is a PowerShell command (Add-MailboxPermission, Set-Mailbox, Set-SPOSite, a Graph
PATCH...). In demo mode apply() reads those same commands and changes the demo tenant to match, so a change shows up
afterwards in the matching check or report, and so do the row actions ("Remove selected...") and the multi-step tools
(Offboard, Create a shared mailbox...) without each tool needing its own demo code.

The tenant is saved to demo_tenant.json in the Demo data folder, so changes are still there the next time the demo
opens. Settings > Reset the demo deletes it (core/paths.apply_demo_reset).
"""

import datetime
import json
import os
import re

STATE_VERSION = 3

QS = r"'((?:[^']|'')*)'"          # a PowerShell single-quoted string, as core.psworker.q() writes it


def _uq(x):
    return (x or "").replace("''", "'")


def _arg(cmd, name):
    m = re.search(r"-" + name + r"\s+" + QS, cmd, re.I)
    return _uq(m.group(1)) if m else None


def _bool(cmd, name):
    """$true / $false -> True / False; $null -> 'null'; missing -> None."""
    m = re.search(r"-" + name + r"(?::|\s+)\$(true|false|null)", cmd, re.I)
    if not m:
        return None
    w = m.group(1).lower()
    return "null" if w == "null" else w == "true"


def _num(cmd, name):
    m = re.search(r"-" + name + r"\s+'?(\d+(?:\.\d+)?)", cmd, re.I)
    return float(m.group(1)) if m else None


def _word(cmd, name):
    m = re.search(r"-" + name + r"\s+'?([\w-]+)", cmd, re.I)
    return m.group(1) if m else None


def _hash(cmd, name):
    """-Name @{Add = 'a','b'} -> ('Add', ['a', 'b'])."""
    m = re.search(r"-" + name + r"\s+@\{\s*(Add|Remove)\s*=\s*((?:" + QS + r"\s*,?\s*)+)\}", cmd, re.I)
    if not m:
        return None, []
    return m.group(1).title(), [_uq(x) for x in re.findall(QS, m.group(2))]


def _list_after(cmd, name):
    """-Name 'a','b' or -Name @('a', 'b') -> ['a', 'b']."""
    m = re.search(r"-" + name + r"\s+(@\()?((?:" + QS + r"\s*,?\s*)+)", cmd, re.I)
    return [_uq(x) for x in re.findall(QS, m.group(2))] if m else []


def today():
    return datetime.date.today().isoformat()


# ---------------------------------------------------------------------------
# Defaults
# ---------------------------------------------------------------------------

DEPTS = ["Sales", "Finance", "Operations", "IT", "Marketing", "HR"]
TITLES = {"Sales": "Account Manager", "Finance": "Accountant", "Operations": "Coordinator", "IT": "Systems Administrator",
          "Marketing": "Marketing Specialist", "HR": "HR Generalist"}


def mailbox_defaults(m, i=0, rnd=None):
    """Fill in the changeable fields of a demo mailbox (also used for mailboxes created during the demo)."""
    user = m["Type"] == "UserMailbox"
    d = DEPTS[i % len(DEPTS)]
    m.setdefault("Hidden", not user)
    m.setdefault("Perms", [])                     # [kind, who]: kind = Full Access / Send As / Send on Behalf
    m.setdefault("Oof", {"State": "Disabled", "Start": "", "End": "", "Audience": "All", "Message": ""})
    m.setdefault("Cal", [["Default", "AvailabilityOnly", "None"], ["Anonymous", "None", "None"]])
    m.setdefault("Proto", {"OWA": True, "ActiveSync": True, "Outlook": True, "EWS": True,
                           "POP": i % 7 == 2, "IMAP": i % 5 == 1, "SmtpAuth": "Tenant default"})
    m.setdefault("Junk", {"Safe": ["vendor.com", "payroll@adp.com", "news@chamber.org"], "Blocked": ["spammy.biz"]})
    m.setdefault("Quota", [98, 99, 100])
    m.setdefault("Mrm", "Default MRM Policy")
    m.setdefault("Sir", True)
    m.setdefault("Retain", 14)
    m.setdefault("Limits", [35, 36, 500])
    m.setdefault("SentCopy", False)
    m.setdefault("FwdKeep", True)
    m.setdefault("Rules", None)                   # built on first look (demo.default_rules)
    m.setdefault("Devices", None)                 # built on first look (demo.default_devices)
    m.setdefault("Upn", m["Smtp"])
    m.setdefault("Blocked", False)
    m.setdefault("PwdNever", user and i % 9 == 4)
    m.setdefault("PwdChanged", f"2026-{(i * 5) % 11 + 1:02d}-{(i * 7) % 27 + 1:02d}")
    m.setdefault("Dept", d if user else "")
    m.setdefault("Title", (TITLES[d] if i % 7 else "") if user else "")
    m.setdefault("Office", ["Chicago", "Denver", "Remote"][i % 3] if user else "")
    m.setdefault("Phone", f"+1 312 555 01{i:02d}" if user else "")
    m.setdefault("MobilePhone", f"+1 773 555 02{i:02d}" if user and i % 3 else "")
    m.setdefault("Company", "Contoso" if user else "")
    m.setdefault("City", ["Chicago", "Denver", ""][i % 3] if user else "")
    m.setdefault("UsState", ["IL", "CO", ""][i % 3] if user else "")
    m.setdefault("EmployeeId", f"E{1000 + i}" if user else "")
    m.setdefault("Manager", None)                 # None = the first person in their department
    m.setdefault("Created", "2021-04-12")
    m.setdefault("Capacity", None)


def tenant_defaults(st):
    mb = st["mbx"]
    users = [m for m in mb if m["Type"] == "UserMailbox"]
    for i, m in enumerate(mb):
        mailbox_defaults(m, i)
    by = {m["Alias"]: m for m in mb}
    S = lambda k: users[k]["Smtp"]
    # Who can open or send as what (the shared mailboxes, and a few delegates).
    if "frontdesk" in by:
        by["frontdesk"]["Perms"] = [["Full Access", S(0)], ["Full Access", S(2)], ["Send As", S(2)]]
    if "ap" in by:
        by["ap"]["Perms"] = [["Full Access", S(4)], ["Full Access", S(1)], ["Full Access", "apaccess@contoso.com"],
                             ["Send As", S(4)], ["Send As", "apaccess@contoso.com"], ["Send on Behalf", S(8)]]
    users[0]["Perms"] = [["Full Access", S(2)], ["Send on Behalf", S(2)]]
    for u in users:
        if u["Name"].startswith("Wes"):            # the hacked account in the demo story: sign-in blocked
            u["Blocked"] = True       # an assistant for Ava Adams
    users[0]["Cal"].append([users[2]["Name"], "Editor", "Delegate"])
    users[1]["Cal"].append([users[3]["Name"], "Reviewer", "None"])
    users[3]["Oof"] = {"State": "Scheduled", "Start": "12/20/2026 8:00 AM", "End": "1/2/2027 8:00 AM", "Audience": "All",
                       "Message": "I'm away for the holidays and back January 2."}
    users[9]["Oof"] = {"State": "Enabled", "Start": "", "End": "", "Audience": "Known", "Message": "I'm out of the office today."}
    if "frontdesk" in by:
        by["frontdesk"]["Proto"]["SmtpAuth"] = "On"
    for k, u in enumerate(users[-3:]):          # three recent starters (Recently created users)
        u["Created"] = (datetime.date.today() - datetime.timedelta(days=17 - 3 * k)).isoformat()
    G = lambda name, email, kind, members, owners=(), aliases=(), **kw: dict(
        {"Name": name, "Email": email, "Kind": kind, "Members": list(members), "Owners": list(owners), "Aliases": list(aliases),
         "Privacy": "Private" if kind == "Microsoft 365 group" else "", "Outside": False, "Hidden": False, "Join": "Closed",
         "Moderated": False, "Created": "2022-03-01", "Description": ""}, **kw)
    sm = lambda lst: [m["Smtp"] for m in lst]
    st.setdefault("grp", [
        G("All Staff", "allstaff@contoso.com", "Microsoft 365 group", sm(users), ["admin@contoso.com", S(8)]),
        G("Sales Team", "sales@contoso.com", "Microsoft 365 group", sm(users[2:8]), [S(2)], ["sales.team@contoso.com", "orders@contoso.com"]),
        G("Finance", "finance@contoso.com", "Microsoft 365 group", sm(users[8:12]), []),
        G("Marketing", "marketing@contoso.com", "Microsoft 365 group", sm(users[12:16]), [S(12)], ["marketing@contoso.onmicrosoft.com"],
          Privacy="Public"),
        G("All Company", "all@contoso.com", "Distribution list", sm(users), ["admin@contoso.com"]),
        G("Everyone - Chicago", "chicago@contoso.com", "Distribution list", sm(users[:9]), [S(8)]),
        G("Sales Quotes", "quotes@contoso.com", "Distribution list", sm(users[2:5]), [S(8)], Outside=True),
        G("Old Project 2023", "oldproject@contoso.com", "Distribution list", [], [S(8)]),
        G("Holiday Party 2023", "party2023@contoso.com", "Distribution list", [], [], Created="2023-10-02"),
        G("AP Access", "apaccess@contoso.com", "Mail-enabled security group", sm(users[9:12]), [S(8)]),
        G("VPN Users", "", "Security group", sm(users[5:17]), [S(8)]),
        G("Printer Admins", "", "Security group", [], []),
    ])
    _teams_defaults(st)
    st.setdefault("delgrp", [
        {"Group": "Project Falcon", "Email": "falcon@contoso.com", "Kind": "Microsoft 365 group", "Deleted": "2026-11-21", "Id": "dg-1"},
        {"Group": "Old Marketing", "Email": "oldmarketing@contoso.com", "Kind": "Microsoft 365 group", "Deleted": "2026-11-08", "Id": "dg-2"}])
    st.setdefault("delusers", [{"User": "tparker@contoso.com", "Name": "Tom Parker", "Email": "tparker@contoso.com",
                                "Deleted": "2026-11-20", "Id": "d-1"}])
    st.setdefault("contacts", [{"Name": "Vendor Billing", "Email": "billing@vendor.com", "Hidden": False}])
    st.setdefault("rooms", [
        {"Room": "Board Room", "Email": "boardroom@contoso.com", "Type": "Room", "Capacity": 12, "Booking": "AutoAccept",
         "AllowConflicts": False, "WindowDays": 180, "MaxMinutes": 1440, "WhoCanBook": "Everyone", "ShowSubject": False},
        {"Room": "Projector", "Email": "projector@contoso.com", "Type": "Equipment", "Capacity": None, "Booking": "AutoUpdate",
         "AllowConflicts": False, "WindowDays": 30, "MaxMinutes": 480, "WhoCanBook": "ijones@contoso.com", "ShowSubject": True}])
    st.setdefault("ten", {"ext_tag": False, "ext_tag_exceptions": "", "smtp_auth_off": True, "plan_pop": True, "plan_imap": True,
                          "focused": True, "out_ext": 0, "out_int": 0, "out_day": 0, "out_when": "BlockUserForToday",
                          "fwd_mode": "Automatic", "cal_sharing": True, "ip_allow": ["203.0.113.25"],
                          "dkim": {"contoso.com": True, "contoso.net": False}, "autoarchive": False, "auditing": True})
    st.setdefault("spo", {"sharing": "ExternalUserSharingOnly", "od_sharing": "ExistingExternalUserSharingOnly", "odret": 30})
    st.setdefault("sites", [
        {"Title": t, "Url": "https://contoso.sharepoint.com/sites/" + t.replace(" ", ""), "Template": tp, "UsedGB": gb,
         "QuotaGB": 1024, "Sharing": sh, "Lock": "Unlock",
         "Users": [["Iris Jones", "ijones@contoso.com", True, t + " Owners"], ["Maya Lopez", "mlopez@contoso.com", False, t + " Members"],
                   ["Pat (Partner)", "pat_partner.com#ext#@contoso.onmicrosoft.com", False, t + " Visitors"]]}
        for t, tp, gb, sh in (("Finance", "GROUP#0", 41.2, "Disabled"), ("Sales Team", "GROUP#0", 12.9, "ExternalUserSharingOnly"),
                              ("Intranet", "SITEPAGEPUBLISHING#0", 3.1, "Disabled"),
                              ("Projects", "STS#3", 88.4, "ExistingExternalUserSharingOnly"))])
    st.setdefault("delsites", [
        {"Url": "https://contoso.sharepoint.com/sites/OldProject", "Deleted": "2026-10-02", "DaysLeft": 31, "OneDrive": False},
        {"Url": "https://contoso-my.sharepoint.com/personal/tparker_contoso_com", "Deleted": "2026-11-20", "DaysLeft": 80, "OneDrive": True}])
    st.setdefault("trules", [
        {"Rule": "Disclaimer - external", "State": "Enabled", "Priority": 0, "Mode": "Enforce",
         "Description": "If the message is sent to 'Outside the organization', append disclaimer", "Changed": "2024-05-02", "Identity": "tr-1"},
        {"Rule": "Block .exe attachments", "State": "Enabled", "Priority": 1, "Mode": "Enforce",
         "Description": "If any attachment file extension matches 'exe', reject the message", "Changed": "2023-11-20", "Identity": "tr-2"},
        {"Rule": "Old CEO redirect", "State": "Disabled", "Priority": 2, "Mode": "Enforce",
         "Description": "If the message is sent to 'ceo@contoso.com', redirect to 'exec@contoso.com'", "Changed": "2022-01-04", "Identity": "tr-3"}])
    st.setdefault("softdel", [{"Mailbox": "tparker@contoso.com", "Name": "Tom Parker", "Type": "UserMailbox", "Deleted": "2026-11-20",
                               "Inactive": False, "LitigationHold": False, "Guid": "5e1f0000-0000-4000-8000-000000000001"}])
    st["version"] = STATE_VERSION


TEAM_CHANNELS = [["General", "standard", "Everyone in the team"], ["Announcements", "standard", "News from the team owners"],
                 ["Leadership", "private", "Owners only"]]


def _teams_defaults(st):
    """1.6.0: which Microsoft 365 groups are teams (Teams Admin Center), with channels; also upgrades a saved tenant."""
    for g in st.get("grp", []):
        if g.get("Kind") == "Microsoft 365 group":
            g.setdefault("Team", g["Name"] in ("Sales Team", "Marketing", "All Staff", "Finance"))
            g.setdefault("Archived", False)
            g.setdefault("Channels", [list(c) for c in TEAM_CHANNELS[:2 if g["Name"] != "Sales Team" else 3]])
        g.setdefault("Guests", [])
    for g in st.get("grp", []):                       # a team nobody owns (Teams with no owner)
        if g["Name"] == "Finance":
            g["Owners"] = []
    st.setdefault("domains", [["contoso.com", True, False, True], ["contoso.net", False, False, True],
                              ["contoso.onmicrosoft.com", False, True, True], ["contoso-old.com", False, False, False]])


def group_id(g):
    return "g-" + re.sub(r"\W", "", g["Name"])


# ---------------------------------------------------------------------------
# Saving and loading
# ---------------------------------------------------------------------------

def _file():
    from .paths import data_dir
    return os.path.join(data_dir(), "demo_tenant.json")


def _enc(o):
    if isinstance(o, set):
        return {"__set__": sorted(o)}
    raise TypeError(type(o).__name__)


def _dec(d):
    return set(d["__set__"]) if len(d) == 1 and "__set__" in d else d


_saved = {"text": None}


def load():
    """The saved demo tenant, or None (first run, after Reset the demo, or saved by an older version)."""
    try:
        with open(_file(), encoding="utf-8") as f:
            st = json.load(f, object_hook=_dec)
        if st.get("version") == 2 and st.get("mbx"):         # 1.5 demo tenant: keep its changes, add the 1.6 parts
            _teams_defaults(st)
            st["version"] = STATE_VERSION
        if st.get("version") == STATE_VERSION and st.get("mbx"):
            return st
    except Exception:
        pass
    return None


def save(st):
    if not st:
        return
    try:
        text = json.dumps(st, default=_enc, separators=(",", ":"))
        if text == _saved["text"]:
            return
        path = _file()
        with open(path + ".tmp", "w", encoding="utf-8") as f:
            f.write(text)
        os.replace(path + ".tmp", path)
        _saved["text"] = text
    except Exception:
        pass


# ---------------------------------------------------------------------------
# Lookups
# ---------------------------------------------------------------------------

def find(st, ident):
    ident = (ident or "").strip().lower()
    if ident.startswith("u-"):
        ident = ident[2:]
    for m in st["mbx"]:
        if ident in (m["Smtp"].lower(), m["Alias"].lower(), m["Guid"].lower(), m["Name"].lower(), m.get("Upn", "").lower()):
            return m
    if "@" in ident:                       # an old address that's now an alias still finds the mailbox
        for m in st["mbx"]:
            if ident in [a.lower() for a in m["Aliases"]]:
                return m
    return None


def who(st, x):
    """A person as they're stored in permissions: their address if they have a mailbox, else what was typed."""
    m = find(st, x)
    return m["Smtp"] if m else (x or "").strip()


def same(st, a, b):
    return who(st, a).lower() == who(st, b).lower()


def find_group(st, ident):
    ident = (ident or "").strip().lower()
    if ident.startswith("g-"):
        ident = ident[2:]
    for g in st["grp"]:
        keys = [g["Name"].lower(), g["Email"].lower(), re.sub(r"\W", "", g["Name"]).lower()] + [a.lower() for a in g["Aliases"]]
        if ident in keys:
            return g
    return None


def find_site(st, url):
    url = (url or "").rstrip("/").lower()
    return next((s for s in st["sites"] if s["Url"].lower() == url), None)


def find_room(st, ident):
    ident = (ident or "").lower()
    return next((r for r in st["rooms"] if ident in (r["Email"].lower(), r["Room"].lower())), None)


# ---------------------------------------------------------------------------
# Applying changes
# ---------------------------------------------------------------------------

def _perm(m, kind, person, add, st):
    p = who(st, person)
    m["Perms"] = [x for x in m["Perms"] if not (x[0] == kind and x[1].lower() == p.lower())]
    if add:
        m["Perms"].append([kind, p])


def _target(st, cmd, name="Identity"):
    return find(st, _arg(cmd, name))


def apply(st, script, new_mailbox):
    """Change the demo tenant the way script would change a real one. new_mailbox(name, smtp, type) makes a mailbox."""
    if not st:
        return
    s = script
    body = s.split("\n", 1)[1] if s.startswith("# tool:") else s
    ctx_mbx = re.search(r"\$__m = " + QS, body)        # calendar scripts: $__m = 'mailbox' then -Identity $__fid
    for line in body.splitlines():
        c = line.strip()
        if not c or c.startswith("#"):
            continue
        ie = re.match(r"if \(\$(true|false)\) \{(.*?)\} else \{(.*)\}\s*$", c)
        if ie:                                   # if ($true) { this } else { that }: only the branch that runs
            c = (ie.group(2) if ie.group(1) == "true" else ie.group(3)).strip()
        try:
            _apply_line(st, c, body, ctx_mbx and _uq(ctx_mbx.group(1)), new_mailbox)
        except Exception:
            pass


def _apply_line(st, c, body, cal_mbx, new_mailbox):
    low = c.lower()
    # ---------------- mailbox permissions
    if "add-mailboxpermission" in low and "fullaccess" in low and "-identity '" in low:
        m = _target(st, c)
        if m:
            _perm(m, "Full Access", _arg(c, "User"), True, st)
    if "remove-mailboxpermission" in low and "-identity '" in low:
        m = _target(st, c)
        if m:
            _perm(m, "Full Access", _arg(c, "User"), False, st)
    for verb in ("add", "remove"):
        if f"{verb}-recipientpermission" in low and "-identity '" in low:
            m = _target(st, c)
            if m:
                _perm(m, "Send As", _arg(c, "Trustee"), verb == "add", st)
    # ---------------- Set-Mailbox
    if low.startswith("set-mailbox ") and "-identity '" in low:
        m = _target(st, c)
        room = find_room(st, _arg(c, "Identity"))
        if room and not m:
            n = _num(c, "ResourceCapacity")
            if n is not None:
                room["Capacity"] = int(n)
            return
        if not m:
            return
        op, lst = _hash(c, "GrantSendOnBehalfTo")
        for p in lst:
            _perm(m, "Send on Behalf", p, op == "Add", st)
        b = _bool(c, "HiddenFromAddressListsEnabled")
        if isinstance(b, bool):
            m["Hidden"] = b
        if "-forwardingsmtpaddress $null" in low:
            m["Fwd"] = ""
        else:
            f = _arg(c, "ForwardingSmtpAddress")
            if f:
                m["Fwd"] = f.split(":", 1)[-1]
                k = _bool(c, "DeliverToMailboxAndForward")
                m["FwdKeep"] = k is not False
        w = _arg(c, "WindowsEmailAddress")
        if w and w.lower() != m["Smtp"].lower():
            old = m["Smtp"]
            m["Aliases"] = [a for a in m["Aliases"] if a.lower() != w.lower()]
            if old not in m["Aliases"]:
                m["Aliases"].insert(0, old)
            m["Smtp"] = w
        b = _bool(c, "LitigationHoldEnabled")
        if isinstance(b, bool):
            m["Lit"] = b
        p = _arg(c, "RetentionPolicy")
        if p:
            m["Mrm"] = p
        b = _bool(c, "SingleItemRecoveryEnabled")
        if isinstance(b, bool):
            m["Sir"] = b
        n = _num(c, "RetainDeletedItemsFor")
        if n is not None:
            m["Retain"] = int(n)
        q3 = [_num(c, k) for k in ("IssueWarningQuota", "ProhibitSendQuota", "ProhibitSendReceiveQuota")]
        if all(x is not None for x in q3):
            m["Quota"] = q3
        b = _bool(c, "MessageCopyForSentAsEnabled")
        if isinstance(b, bool):
            m["SentCopy"] = b
        for i, k in enumerate(("MaxSendSize", "MaxReceiveSize", "RecipientLimits")):
            n = _num(c, k)
            if n is not None:
                m["Limits"][i] = int(n)
        t = _word(c, "Type")
        if t in ("Shared", "Regular", "Room", "Equipment"):
            m["Type"] = {"Shared": "SharedMailbox", "Regular": "UserMailbox", "Room": "RoomMailbox", "Equipment": "EquipmentMailbox"}[t]
        if "-removedelayholdapplied" in low:
            m["Delay"] = False
        return
    # ---------------- out of office
    if low.startswith("set-mailboxautoreplyconfiguration") and "-identity '" in low:
        m = _target(st, c)
        if m:
            state = _word(c, "AutoReplyState") or "Enabled"
            o = dict(m["Oof"], State=state)
            if state == "Scheduled":
                o["Start"], o["End"] = _arg(c, "StartTime") or "", _arg(c, "EndTime") or ""
                for k in ("Start", "End"):
                    mm = re.search(r"-" + k + r"Time \(Get-Date " + QS, c)
                    if mm:
                        o[k] = _uq(mm.group(1))
            if state != "Disabled":
                o["Message"] = _arg(c, "InternalMessage") or o["Message"]
                o["Audience"] = _word(c, "ExternalAudience") or o["Audience"]
            m["Oof"] = o
        return
    # ---------------- calendar (folder) permissions
    if "mailboxfolderpermission" in low and not low.startswith("get-"):
        ident = _arg(c, "Identity")
        mbx = find(st, ident.split(":\\")[0]) if ident else find(st, cal_mbx)
        user = _arg(c, "User")
        if mbx and user:
            mu = find(st, user)
            name = mu["Name"] if mu else user
            keep = [x for x in mbx["Cal"] if x[0].lower() not in (name.lower(), user.lower())]
            if low.startswith(("add-", "set-")):
                keep.append([name, _word(c, "AccessRights") or "Reviewer", "None"])
                mbx["Cal"] = keep
            elif low.startswith("remove-"):
                mbx["Cal"] = keep
        return
    # ---------------- groups
    if re.match(r"(add|remove)-distributiongroupmember", low):
        g = find_group(st, _arg(c, "Identity"))
        u = who(st, _arg(c, "Member"))
        if g and u:
            g["Members"] = [x for x in g["Members"] if x.lower() != u.lower()]
            if low.startswith("add-"):
                g["Members"].append(u)
        return
    if re.match(r"(add|remove)-unifiedgrouplinks", low):
        g = find_group(st, _arg(c, "Identity"))
        u = who(st, _arg(c, "Links"))
        key = "Owners" if (_word(c, "LinkType") or "").lower() == "owners" else "Members"
        if g and u:
            g[key] = [x for x in g[key] if x.lower() != u.lower()]
            if low.startswith("add-"):
                g[key].append(u)
        return
    if low.startswith("new-distributiongroup") or ("new-distributiongroup @__p" in low):
        pm = re.search(r"\$__p = @\{(.*?)\}\s*$", body, re.M)
        src = pm.group(1) if pm else c
        name = re.search(r"Name = " + QS, src)
        addr = re.search(r"PrimarySmtpAddress = " + QS, src)
        typ = re.search(r"Type = '(\w+)'", src)
        mem = re.search(r"\$__p\.Members = @\(([^)]*)\)", body)
        own = re.search(r"\$__p\.ManagedBy = @\(([^)]*)\)", body)
        if name and addr and not find_group(st, _uq(addr.group(1))):
            st["grp"].append({"Name": _uq(name.group(1)), "Email": _uq(addr.group(1)),
                              "Kind": "Mail-enabled security group" if typ and typ.group(1) == "Security" else "Distribution list",
                              "Members": [who(st, _uq(x)) for x in re.findall(QS, mem.group(1))] if mem else [],
                              "Owners": [who(st, _uq(x)) for x in re.findall(QS, own.group(1))] if own else ["admin@contoso.com"],
                              "Aliases": [], "Privacy": "", "Outside": False, "Hidden": False, "Join": "Closed", "Moderated": False,
                              "Created": today(), "Description": ""})
        return
    if low.startswith("set-distributiongroup") and "-identity '" in low:
        g = find_group(st, _arg(c, "Identity"))
        if g:
            b = _bool(c, "RequireSenderAuthenticationEnabled")
            if isinstance(b, bool):
                g["Outside"] = not b
            b = _bool(c, "HiddenFromAddressListsEnabled")
            if isinstance(b, bool):
                g["Hidden"] = b
            j = _word(c, "MemberJoinRestriction")
            if j:
                g["Join"] = j
            op, lst = _hash(c, "ManagedBy")
            for p in lst:
                p = who(st, p)
                g["Owners"] = [x for x in g["Owners"] if x.lower() != p.lower()] + ([p] if op == "Add" else [])
        return
    if low.startswith("new-unifiedgroup"):
        name, alias = _arg(c, "DisplayName") or "New group", _arg(c, "Alias") or "group"
        email = _arg(c, "PrimarySmtpAddress") or f"{alias}@contoso.com"
        if not find_group(st, email):
            own = _arg(c, "Owner")
            st["grp"].append({"Name": name, "Email": email, "Kind": "Microsoft 365 group", "Members": [],
                              "Owners": [who(st, own)] if own else [], "Aliases": [], "Privacy": _word(c, "AccessType") or "Private",
                              "Outside": False, "Hidden": False, "Join": "Closed", "Moderated": False, "Created": today(),
                              "Description": _arg(c, "Notes") or ""})
        return
    if low.startswith("set-unifiedgroup"):
        g = find_group(st, _arg(c, "Identity"))
        if g and "hiddenfromexchangeclientsenabled" in low:
            g["Hidden"] = True
        return
    if low.startswith("remove-unifiedgroup"):
        g = find_group(st, _arg(c, "Identity"))
        if g:
            st["grp"].remove(g)
            st["delgrp"].insert(0, {"Group": g["Name"], "Email": g["Email"], "Kind": g["Kind"], "Deleted": today(),
                                    "Id": "dg-" + re.sub(r"\W", "", g["Name"]), "Saved": g})
        return
    # ---------------- new recipients
    if low.startswith("new-mailbox") and "-shared" in low:
        addr, name = _arg(c, "PrimarySmtpAddress"), _arg(c, "DisplayName") or _arg(c, "Name")
        if addr and not find(st, addr):
            new_mailbox(name or addr, addr, "SharedMailbox")
        return
    if low.startswith("new-mailcontact"):
        addr = _arg(c, "ExternalEmailAddress")
        if addr and not any(x["Email"].lower() == addr.lower() for x in st["contacts"]):
            st["contacts"].append({"Name": _arg(c, "DisplayName") or addr, "Email": addr, "Hidden": False})
        return
    if low.startswith("set-mailcontact"):
        addr = _arg(c, "Identity")
        b = _bool(c, "HiddenFromAddressListsEnabled")
        for x in st["contacts"]:
            if x["Email"].lower() == (addr or "").lower():
                x["Hidden"] = b if isinstance(b, bool) else True
        return
    if low.startswith("remove-mailcontact"):
        addr = (_arg(c, "Identity") or "").lower()
        st["contacts"] = [x for x in st["contacts"] if x["Email"].lower() != addr]
        return
    # ---------------- protocols, junk, rooms, archive, rules, devices
    if low.startswith("set-casmailbox ") and "-identity '" in low:
        m = _target(st, c)
        if m:
            for k, p in (("POP", "PopEnabled"), ("IMAP", "ImapEnabled"), ("ActiveSync", "ActiveSyncEnabled"), ("OWA", "OWAEnabled"),
                         ("EWS", "EwsEnabled"), ("Outlook", "MAPIEnabled")):
                b = _bool(c, p)
                if isinstance(b, bool):
                    m["Proto"][k] = b
            b = _bool(c, "SmtpClientAuthenticationDisabled")
            if b is not None:
                m["Proto"]["SmtpAuth"] = "Tenant default" if b == "null" else ("Off" if b else "On")
        return
    if "get-casmailbox -resultsize unlimited | set-casmailbox" in low:
        for m in st["mbx"]:
            for k, p in (("POP", "PopEnabled"), ("IMAP", "ImapEnabled")):
                b = _bool(c, p)
                if isinstance(b, bool):
                    m["Proto"][k] = b
        return
    if "set-casmailboxplan" in low:
        for k, p in (("plan_pop", "PopEnabled"), ("plan_imap", "ImapEnabled")):
            b = _bool(c, p)
            if isinstance(b, bool):
                st["ten"][k] = b
        return
    if low.startswith("set-mailboxjunkemailconfiguration"):
        m = _target(st, c)
        if m:
            for key, p in (("Safe", "TrustedSendersAndDomains"), ("Blocked", "BlockedSendersAndDomains")):
                op, lst = _hash(c, p)
                for x in lst:
                    m["Junk"][key] = [y for y in m["Junk"][key] if y.lower() != x.lower()] + ([x] if op == "Add" else [])
        return
    if low.startswith("set-calendarprocessing"):
        r = find_room(st, _arg(c, "Identity"))
        if r:
            a = _word(c, "AutomateProcessing")
            if a:
                r["Booking"] = a
            b = _bool(c, "AllowConflicts")
            if isinstance(b, bool):
                r["AllowConflicts"] = b
            n = _num(c, "BookingWindowInDays")
            if n is not None:
                r["WindowDays"] = int(n)
            n = _num(c, "MaximumDurationInMinutes")
            if n is not None:
                r["MaxMinutes"] = int(n)
            if _bool(c, "AllBookInPolicy") is True:
                r["WhoCanBook"] = "Everyone"
            elif _bool(c, "AllBookInPolicy") is False:
                r["WhoCanBook"] = ", ".join(_list_after(c, "BookInPolicy"))
        return
    if low.startswith(("enable-mailbox", "disable-mailbox")) and "-archive" in low:
        m = _target(st, c)
        if m:
            m["Archive"] = "Active" if low.startswith("enable") else "None"
        return
    if re.match(r"(remove|disable|enable)-inboxrule", low):
        m = find(st, _arg(c, "Mailbox"))
        rid = _arg(c, "Identity")
        if m and m.get("Rules") is not None:
            if low.startswith("remove"):
                m["Rules"] = [r for r in m["Rules"] if r["RuleIdentity"] != rid and r["Rule"] != rid]
            else:
                for r in m["Rules"]:
                    if rid in (r["RuleIdentity"], r["Rule"]):
                        r["Enabled"] = low.startswith("enable")
        return
    if low.startswith("remove-mobiledevice") or low.startswith("clear-mobiledevice"):
        dev = _arg(c, "Identity") or ""
        for m in st["mbx"]:
            for d in list(m.get("Devices") or []):
                if d["Identity"] == dev or (d["Device"] == dev):
                    if low.startswith("remove"):
                        m["Devices"].remove(d)
                    else:
                        d["Status"] = "DeviceWipePending" if "-accountonly" not in low else "AccountOnlyDeviceWipePending"
        return
    if low.startswith("remove-mailbox") and "-permanentlydelete" in low:
        g = _arg(c, "Identity")
        st["softdel"] = [x for x in st["softdel"] if x["Guid"] != g]
        return
    if low.startswith("remove-blockedsenderaddress"):
        a = (_arg(c, "SenderAddress") or "").lower()
        st["blocked"] = [x for x in st.get("blocked", ["wturner@contoso.com"]) if x.lower() != a]
        return
    if re.match(r"(enable|disable|remove)-transportrule", low):
        rid = _arg(c, "Identity")
        if low.startswith("remove"):
            st["trules"] = [r for r in st["trules"] if r["Identity"] != rid]
        else:
            for r in st["trules"]:
                if r["Identity"] == rid:
                    r["State"] = "Enabled" if low.startswith("enable") else "Disabled"
                    r["Changed"] = today()
        return
    if low.startswith(("release-quarantinemessage", "delete-quarantinemessage")):
        qid = _arg(c, "Identity")
        st["quar"] = [x for x in st.get("quar", []) if x["Identity"] != qid] if low.startswith("delete") else st.get("quar", [])
        for x in st.get("quar", []):
            if x["Identity"] == qid:
                x["Released"] = "Released"
        return
    # ---------------- tenant-wide settings
    t = st["ten"]
    if low.startswith("set-externalinoutlook"):
        b = _bool(c, "Enabled")
        if isinstance(b, bool):
            t["ext_tag"] = b
        return
    if low.startswith("set-transportconfig"):
        b = _bool(c, "SmtpClientAuthenticationDisabled")
        if isinstance(b, bool):
            t["smtp_auth_off"] = b
        return
    if low.startswith("set-organizationconfig"):
        for key, p, inv in (("focused", "FocusedInboxOn", False), ("autoarchive", "AutoEnableArchiveMailbox", False),
                            ("auditing", "AuditDisabled", True)):
            b = _bool(c, p)
            if isinstance(b, bool):
                t[key] = (not b) if inv else b
        if _bool(c, "AutoExpandingArchive") is not None or "-autoexpandingarchive" in low:
            st["org_autoexpand"] = True
        return
    if low.startswith("set-hostedoutboundspamfilterpolicy"):
        for key, p in (("out_ext", "RecipientLimitExternalPerHour"), ("out_int", "RecipientLimitInternalPerHour"),
                       ("out_day", "RecipientLimitPerDay")):
            n = _num(c, p)
            if n is not None:
                t[key] = int(n)
        w = _word(c, "ActionWhenThresholdReached")
        if w:
            t["out_when"] = w
        w = _word(c, "AutoForwardingMode")
        if w:
            t["fwd_mode"] = w
        return
    if "set-sharingpolicy" in low:
        b = _bool(c, "Enabled")
        if isinstance(b, bool):
            t["cal_sharing"] = b
        return
    if low.startswith("set-hostedconnectionfilterpolicy"):
        op, lst = _hash(c, "IPAllowList")
        for ip in lst:
            t["ip_allow"] = [x for x in t["ip_allow"] if x != ip] + ([ip] if op == "Add" else [])
        return
    if low.startswith("set-dkimsigningconfig"):
        d = _arg(c, "Identity")
        b = _bool(c, "Enabled")
        if d and isinstance(b, bool):
            t["dkim"][d.lower()] = b
        return
    # ---------------- SharePoint
    if low.startswith("set-sposite "):
        s_ = find_site(st, _arg(c, "Identity"))
        if s_:
            w = _word(c, "SharingCapability")
            if w:
                s_["Sharing"] = w
            w = _word(c, "LockState")
            if w:
                s_["Lock"] = w
            n = _num(c, "StorageQuota")
            if n is not None:
                s_["QuotaGB"] = round(n / 1024, 1)
        return
    if low.startswith("set-spouser"):
        s_ = find_site(st, _arg(c, "Site"))
        login = _arg(c, "LoginName") or ""
        b = _bool(c, "IsSiteCollectionAdmin")
        if s_ and login and isinstance(b, bool):
            row = next((u for u in s_["Users"] if u[1].lower() == login.lower()), None)
            if not row:
                mu = find(st, login)
                row = [mu["Name"] if mu else login, login, False, ""]
                s_["Users"].append(row)
            row[2] = b
        return
    if low.startswith("add-spouser"):
        s_ = find_site(st, _arg(c, "Site"))
        login = _arg(c, "LoginName") or ""
        grp = _arg(c, "Group") or ""
        if s_ and not grp:
            mm = re.search(r"-like '\\* (\w+)'", body)
            grp = f"{s_['Title']} {mm.group(1)}" if mm else ""
        if s_ and login:
            mu = find(st, login)
            row = next((u for u in s_["Users"] if u[1].lower() == login.lower()), None)
            if row:
                row[3] = ", ".join(x for x in (row[3], grp) if x)
            else:
                s_["Users"].append([mu["Name"] if mu else login, login, False, grp])
        return
    if low.startswith("remove-spouser"):
        s_ = find_site(st, _arg(c, "Site"))
        login = (_arg(c, "LoginName") or "").lower()
        if s_:
            s_["Users"] = [u for u in s_["Users"] if u[1].lower() != login]
        return
    if low.startswith("set-spotenant"):
        w = _word(c, "SharingCapability")
        if w:
            st["spo"]["sharing"] = w
        n = _num(c, "OrphanedPersonalSitesRetentionPeriod")
        if n is not None:
            st["spo"]["odret"] = int(n)
        return
    if low.startswith("restore-spodeletedsite"):
        u = (_arg(c, "Identity") or "").lower()
        st["delsites"] = [x for x in st["delsites"] if x["Url"].lower() != u]
        return
    # ---------------- Entra ID (Microsoft Graph)
    if "invoke-xdgraph" in low:
        _apply_graph(st, c, body, new_mailbox)


def _graph_user(st, c, body):
    mm = re.search(r"(?:users|members)/(u-[\w.\-]+)", c)
    if mm:
        return find(st, mm.group(1))
    mm = re.search(r"\$__u = Get-XdUser " + QS, body)
    return find(st, _uq(mm.group(1))) if mm else None


def _apply_graph(st, c, body, new_mailbox):
    low = c.lower()
    verb = (re.search(r"invoke-xdgraph\s+(\w+)", low) or [None, ""])[1]
    if verb == "post" and re.search(r"'v1\.0/users'", c):
        def f(k):
            mm = re.search(k + r" = " + QS, c)
            return _uq(mm.group(1)) if mm else ""
        upn = f("userPrincipalName")
        if upn and not find(st, upn):
            m = new_mailbox(f("displayName") or upn, upn, "UserMailbox")
            m["Title"], m["Dept"] = f("jobTitle"), f("department")
            m["Created"] = today()
            m["PwdChanged"] = today()
            st.setdefault("lic", {})[m["Smtp"]] = []
        return
    lk = re.search(r"/(members|owners)/(\$ref|`\$ref|[^/'\"]+/`?\$ref)", c)
    if lk and "groups/" in c:
        gm = re.search(r"groups/(g-[\w]+)", c)
        g = find_group(st, gm.group(1)) if gm else None
        u = _graph_user(st, c, body)
        key = "Owners" if lk.group(1) == "owners" else "Members"
        if g and u:
            g[key] = [x for x in g[key] if x.lower() != u["Smtp"].lower()]
            if verb == "post":
                g[key].append(u["Smtp"])
        return
    tm = re.search(r"teams/(g-[\w]+)/(members|archive|unarchive)(?:/m-([\w.\-]+))?", c)
    if tm:
        g = find_group(st, tm.group(1))
        if not g:
            return
        if tm.group(2) == "archive":
            g["Archived"] = True
        elif tm.group(2) == "unarchive":
            g["Archived"] = False
        elif tm.group(3):
            u = find(st, tm.group(3))
            if u:
                smtp = u["Smtp"].lower()
                if verb == "delete":
                    g["Members"] = [x for x in g["Members"] if x.lower() != smtp]
                    g["Owners"] = [x for x in g["Owners"] if x.lower() != smtp]
                elif verb == "patch":
                    owner = "'owner'" in c
                    g["Owners"] = [x for x in g["Owners"] if x.lower() != smtp] + ([u["Smtp"]] if owner else [])
                    if u["Smtp"] not in g["Members"]:
                        g["Members"].append(u["Smtp"])
        elif verb == "post":
            u = _graph_user(st, c, body)
            if u:
                if u["Smtp"] not in g["Members"]:
                    g["Members"].append(u["Smtp"])
                if "'owner'" in c and u["Smtp"] not in g["Owners"]:
                    g["Owners"].append(u["Smtp"])
        return
    if verb == "post" and re.search(r"'v1\.0/teams'", c):
        nm = re.search(r"displayName = " + QS, c)
        vis = re.search(r"visibility = '(\w+)'", c)
        u = _graph_user(st, c, body)
        if nm and not find_group(st, _uq(nm.group(1))):
            name = _uq(nm.group(1))
            st["grp"].append({"Name": name, "Email": re.sub(r"\W", "", name).lower() + "@contoso.com", "Kind": "Microsoft 365 group",
                              "Members": [u["Smtp"]] if u else [], "Owners": [u["Smtp"]] if u else [], "Aliases": [],
                              "Privacy": (vis.group(1).title() if vis else "Private"), "Outside": False, "Hidden": False,
                              "Join": "Closed", "Moderated": False, "Created": today(), "Description": "", "Team": True,
                              "Archived": False, "Channels": [list(TEAM_CHANNELS[0])], "Guests": []})
        return
    if "directory/deleteditems/" in low:
        did = (re.search(r"deletedItems/([\w\-]+)", c) or [None, ""])[1]
        if "/restore" in low:
            d = next((x for x in st["delusers"] if x["Id"] == did), None)
            if d:
                st["delusers"].remove(d)
                if d.get("Saved"):
                    st["mbx"].append(d["Saved"])
                else:
                    new_mailbox(d["Name"], d["User"], "UserMailbox")
            g = next((x for x in st["delgrp"] if x["Id"] == did), None)
            if g:
                st["delgrp"].remove(g)
                st["grp"].append(g.get("Saved") or {"Name": g["Group"], "Email": g["Email"], "Kind": g["Kind"], "Members": [],
                                                     "Owners": [], "Aliases": [], "Privacy": "Private", "Outside": False,
                                                     "Hidden": False, "Join": "Closed", "Moderated": False, "Created": today(),
                                                     "Description": ""})
        elif verb == "delete":
            st["delusers"] = [x for x in st["delusers"] if x["Id"] != did]
            st["delgrp"] = [x for x in st["delgrp"] if x["Id"] != did]
        return
    if "/revokesigninsessions" in low or "/authentication/" in low:
        return
    if "/manager/" in low and verb == "put":
        u = _graph_user(st, c, body)
        mm = re.search(r"\$__m = Get-XdUser " + QS, body)
        mgr = find(st, _uq(mm.group(1))) if mm else None
        if u and mgr:
            u["Manager"] = mgr["Name"]
        return
    u = _graph_user(st, c, body)
    if not u:
        return
    if verb == "delete" and re.search(r"users/(\$\(\$__u\.id\)|u-[\w.\-]+)['\"]", c):
        st["mbx"].remove(u)
        st["delusers"].insert(0, {"User": u.get("Upn") or u["Smtp"], "Name": u["Name"], "Email": u["Smtp"], "Deleted": today(),
                                  "Id": "d-" + u["Alias"], "Saved": u})
        for g in st["grp"]:
            g["Members"] = [x for x in g["Members"] if x.lower() != u["Smtp"].lower()]
        return
    if verb == "patch":
        def f(k):
            mm = re.search(k + r" = " + QS, c)
            return _uq(mm.group(1)) if mm else None
        b = re.search(r"accountEnabled = \$(true|false)", c, re.I)
        if b:
            u["Blocked"] = b.group(1).lower() == "false"
        for k, key in (("displayName", "Name"), ("jobTitle", "Title"), ("department", "Dept"), ("officeLocation", "Office"),
                       ("mobilePhone", "MobilePhone"), ("companyName", "Company"), ("userPrincipalName", "Upn")):
            x = f(k)
            if x is not None:
                u[key] = x
        if "passwordprofile" in low and "password =" in low:
            u["PwdChanged"] = today()
        pp = re.search(r"passwordPolicies = '([^']*)'", c)
        if pp:
            u["PwdNever"] = "DisablePasswordExpiration" in pp.group(1)
