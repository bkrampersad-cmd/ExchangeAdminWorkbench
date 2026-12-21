"""Demo session: simulates Exchange Online / Purview responses.

Start the Workbench with --demo to try every page without a tenant (also used for
testing on machines without PowerShell). Recognizes the scripts exo.py builds
by their content and answers with fictional Contoso data.
"""

import datetime
import random
import re
import threading
import time
import uuid

from . import demo_tenant as DT
from .psworker import PSResult

GB = 1024 ** 3
MB = 1024 ** 2


def _fmt(b):
    """Size the way the folder-sizes script prints it: TB, GB (one decimal), MB or KB."""
    b = b or 0
    if b >= 1024 * GB:
        return f"{b / (1024 * GB):.2f} TB"
    if b >= GB:
        return f"{b / GB:.1f}".removesuffix(".0") + " GB"
    if b >= MB:
        return f"{b / MB:,.0f} MB"
    return f"{b / 1024:,.0f} KB"

POLICY_GUID = "1a2b3c4d-5e6f-4a1b-9c2d-3e4f5a6b7c8d"
_HOLD = POLICY_GUID.replace("-", "")

_state = None
_lock = threading.Lock()


def _build_state():
    rnd = random.Random(7)
    first = ["Ava", "Ben", "Chloe", "Dan", "Elena", "Frank", "Grace", "Hugo", "Iris", "Jack", "Kara", "Leo",
             "Maya", "Nina", "Omar", "Priya", "Quinn", "Rosa", "Sam", "Tara", "Uma", "Victor", "Wes", "Zoe"]
    last = ["Adams", "Carter", "Diaz", "Evans", "Fischer", "Garcia", "Hall", "Ito", "Jones", "Khan", "Lopez", "Moore"]
    mbx = []
    for i, f in enumerate(first):
        l = last[i % len(last)]
        alias = (f[0] + l).lower()
        total = rnd.uniform(0.3, 48) * GB
        ri = rnd.uniform(0.2, 12) * GB
        mbx.append({
            "Smtp": f"{alias}@contoso.com", "Name": f"{f} {l}", "Alias": alias, "Guid": str(uuid.UUID(int=rnd.getrandbits(128))),
            "Type": "UserMailbox", "Total": total, "Deleted": total * rnd.uniform(0.01, 0.2), "Items": int(total / 90000),
            "LastLogon": f"2026-{rnd.randint(6, 12):02d}-{rnd.randint(1, 28):02d}T{rnd.randint(7, 18):02d}:12:00",
            "Ri": ri, "Dh": ri * rnd.uniform(0.3, 0.9), "Archive": "Active" if rnd.random() < 0.5 else "None",
            "AutoExp": False, "ArchTotal": rnd.uniform(0.1, 20) * GB, "ArchDeleted": 0.2 * GB,
            "Aliases": [f"{f.lower()}.{l.lower()}@contoso.com"] + ([f"{alias}@contoso.onmicrosoft.com"]),
            "Fwd": "", "Holds": [], "Delay": False, "Purging": False, "Excluded": False, "Lit": False,
        })
    # Two mailboxes in the same trouble the real ones were in.
    mbx[1].update(Name="Ben Carter", Ri=131.6 * GB, Dh=130.4 * GB, Archive="None", Total=42 * GB)
    mbx[12].update(Name="Maya Lopez", Alias="mlopez", Smtp="mlopez@contoso.com", Aliases=["maya.lopez@contoso.com"], Ri=113.7 * GB, Dh=113.7 * GB, Archive="None", Total=38 * GB)
    mbx[5].update(Ri=82 * GB, Dh=60 * GB)
    mbx[7].update(Fwd="hugo.personal@gmail.com")
    mbx[20].update(LastLogon="2026-03-02T09:00:00")
    for name, alias in (("Front Desk", "frontdesk"), ("Accounts Payable", "ap")):
        mbx.append({"Smtp": f"{alias}@contoso.com", "Name": name, "Alias": alias, "Guid": str(uuid.uuid4()),
                    "Type": "SharedMailbox", "Total": rnd.uniform(1, 12) * GB, "Deleted": 0.3 * GB, "Items": 22000,
                    "LastLogon": "", "Ri": 2 * GB, "Dh": 1 * GB, "Archive": "None", "AutoExp": False,
                    "ArchTotal": 0, "ArchDeleted": 0, "Aliases": [], "Fwd": "", "Holds": [], "Delay": False,
                    "Purging": False, "Excluded": False, "Lit": False})
    st = {"mbx": mbx, "policy": {"status": "Success", "exceptions": [], "checks_left": 0}, "mfa_fail": {mbx[12]["Smtp"]},
          # Simulated known errors, so the known-error fixes can be tried in demo mode:
          "org_autoexpand": False, "autoexpand_needs_org": {mbx[5]["Smtp"]}, "throttle_once": True}
    DT.tenant_defaults(st)
    return st


def _load_or_build():
    """The demo tenant as it was left last time (changes made in the demo stay), or a fresh one."""
    return DT.load() or _build_state()


def _new_mailbox(name, smtp, kind):
    """A mailbox created during the demo (shared mailbox, new user...)."""
    alias = "".join(c for c in smtp.split("@")[0] if c.isalnum() or c in "._-").lower()
    m = {"Smtp": smtp, "Name": name, "Alias": alias, "Guid": str(uuid.uuid4()), "Type": kind, "Total": 0.02 * GB,
         "Deleted": 0, "Items": 12, "LastLogon": "", "Ri": 0.01 * GB, "Dh": 0, "Archive": "None", "AutoExp": False,
         "ArchTotal": 0, "ArchDeleted": 0, "Aliases": [f"{alias}@contoso.onmicrosoft.com"], "Fwd": "", "Holds": [],
         "Delay": False, "Purging": False, "Excluded": False, "Lit": False}
    DT.mailbox_defaults(m, len(_state["mbx"]))
    m["Created"] = DT.today()
    m["Perms"], m["Rules"], m["Devices"] = [], [], []
    _state["mbx"].append(m)
    if kind == "UserMailbox":
        _state.setdefault("lic", {})[smtp] = ["SPB"]
    return m


def _find(ident):
    return DT.find(_state, ident)


def _health(m, light=False):
    if m["Purging"]:
        m["Dh"] = max(0.15 * GB if m["Dh"] > 0.2 * GB else 0, m["Dh"] * 0.3)   # demo: done in about 4 refreshes
        m["Ri"] = m["Dh"] + 1.1 * GB
    if m["Archive"] == "Active" and not m["Purging"]:
        moved = min(m["Ri"] - m["Dh"], 0.3 * GB) if m["Ri"] > m["Dh"] else 0
        m["Ri"] -= moved
        m["ArchDeleted"] += moved
    holds = list(m["Holds"])
    if m["Excluded"]:
        holds.append(f"-mbx{_HOLD}:3")
    other = max(m["Ri"] - m["Dh"], 0)
    folders = [
        {"Name": "Recoverable Items", "FolderType": "RecoverableItemsRoot", "Bytes": int(m["Ri"]), "Items": int(m["Ri"] / 520000)},
        {"Name": "Deletions", "FolderType": "RecoverableItemsDeletions", "Bytes": int(other * 0.8), "Items": 1200},
        {"Name": "DiscoveryHolds", "FolderType": "RecoverableItemsDiscoveryHolds", "Bytes": int(m["Dh"]), "Items": int(m["Dh"] / 540000)},
        {"Name": "SearchDiscoveryHoldsUnindexedItemFolder", "FolderType": "User Created", "Bytes": int(m["Dh"] * 0.16), "Items": 800},
        {"Name": "Purges", "FolderType": "RecoverableItemsPurges", "Bytes": int(other * 0.15), "Items": 300},
        {"Name": "Versions", "FolderType": "RecoverableItemsVersions", "Bytes": int(other * 0.05), "Items": 90},
    ]
    return {
        "Identity": m["Smtp"], "DisplayName": m["Name"], "PrimarySmtpAddress": m["Smtp"], "Alias": m["Alias"],
        "ExchangeGuid": m["Guid"], "RecipientTypeDetails": m["Type"], "QuotaBytes": 100 * GB,
        "RiBytes": int(m["Ri"]), "RiItems": int(m["Ri"] / 520000), "DhBytes": int(m["Dh"]),
        "Folders": [] if light else folders, "LitigationHoldEnabled": m["Lit"], "InPlaceHolds": holds,
        "ComplianceTagHoldApplied": False, "DelayHoldApplied": m["Delay"], "DelayReleaseHoldApplied": False,
        "ArchiveStatus": m["Archive"], "AutoExpandingArchiveEnabled": m["AutoExp"],
        "RetentionPolicy": m["Mrm"], "SingleItemRecoveryEnabled": m["Sir"], "RetainDeletedItemsFor": f"{m['Retain']}.00:00:00",
        "CalendarVersionStoreDisabled": False, "ProhibitSendQuota": f"{m['Quota'][1]:g} GB ({int(m['Quota'][1] * GB):,} bytes)",
        "Archive": None if (light or m["Archive"] != "Active") else
        {"TotalBytes": int(m["ArchTotal"]), "DeletedBytes": int(m["ArchDeleted"]), "Items": 5400},
    }


def _days_ago(day):
    try:
        return (datetime.date.today() - datetime.date.fromisoformat((day or "")[:10])).days
    except Exception:
        return 9999


def _managers(users):
    """Each user's manager: the one set with Edit user details, else the first person in their department."""
    first = {}
    for m in users:
        first.setdefault(m["Dept"], m)
    out = {}
    for m in users:
        if m.get("Manager"):
            out[m["Smtp"]] = m["Manager"]
        elif m["Dept"] and first[m["Dept"]] is not m:
            out[m["Smtp"]] = first[m["Dept"]]["Name"]
    return out


def _rules(m):
    """A mailbox's inbox rules (made the first time they're looked at, then kept so removing them sticks)."""
    if m.get("Rules") is None:
        i, out = m["Smtp"], []
        if m["Name"].startswith("Wes"):
            out.append({"Rule": ".", "Enabled": True, "Priority": 1, "Conditions": "Subject has: invoice, payment",
                        "Actions": "Forward, Delete", "Target": "pay-update@outlook-secure.co", "StopProcessing": True,
                        "Suspicious": "Name is only dots or symbols; Sends mail outside the company; Deletes messages; "
                                      "Filters payment or security keywords", "RuleIdentity": "1834567890123456"})
        if m["Alias"] == "jkhan":
            out.append({"Rule": "..", "Enabled": True, "Priority": 1, "Conditions": "From: ceo@contoso.com",
                        "Actions": "Move to RSS Feeds, Mark as read", "Target": "", "StopProcessing": True,
                        "Suspicious": "Name is only dots or symbols; Hides mail in RSS Feeds; Marks as read and hides it",
                        "RuleIdentity": "1834567890987654"})
        if m["Alias"] == "rgarcia":
            out.append({"Rule": "Invoices", "Enabled": True, "Priority": 1, "Conditions": "Subject has: invoice",
                        "Actions": "Forward", "Target": "ap@contoso.com", "StopProcessing": False, "Suspicious": "",
                        "RuleIdentity": "1834567890555555"})
        for n, (name, act) in enumerate([("Newsletters", "Move to Newsletters"), ("From my manager", "Importance High")][: (len(i) % 3)]):
            out.append({"Rule": name, "Enabled": n == 0, "Priority": n + 2, "Conditions": "Sender has: news",
                        "Actions": act, "Target": "", "StopProcessing": False, "Suspicious": "",
                        "RuleIdentity": str(1834500000000000 + len(i) * 10 + n)})
        m["Rules"] = out
    return m["Rules"]


def _devices(m):
    """A mailbox's phones and tablets (made the first time they're looked at, then kept)."""
    if m.get("Devices") is None:
        users = [x for x in _state["mbx"] if x["Type"] == "UserMailbox"]
        if m in users[:6]:
            r2 = random.Random(len(m["Smtp"]))
            m["Devices"] = [{"Device": "iPhone", "Model": "iPhone15,2", "OS": "iOS 18.1", "LastSync": "2026-12-02",
                             "Identity": f"{m['Alias']}\\ExchangeActiveSyncDevices\\iPhone{r2.randint(100, 999)}"},
                            {"Device": "Old phone", "Model": "SM-G991U", "OS": "Android 12", "LastSync": f"2025-0{r2.randint(1, 9)}-14",
                             "Identity": f"{m['Alias']}\\ExchangeActiveSyncDevices\\Hx§Outlook§old1"},
                            {"Device": "iPad", "Model": "iPad13,1", "OS": "iOS 16.2", "LastSync": "Never",
                             "Identity": f"{m['Alias']}\\ExchangeActiveSyncDevices\\ipad2"}][: 1 + r2.randint(0, 2)]
        else:
            m["Devices"] = []
    return m["Devices"]


def _tabl(st):
    """The demo tenant allow/block list (kept for the session)."""
    if "tabl" not in st:
        st["tabl"] = [
            {"Value": "newsletter@vendor.com", "Action": "Allow", "Expires": "2027-01-17", "LastUsed": "2026-11-30", "Notes": "",
             "ListType": "Sender", "Id": "RgAAAA0"},
            {"Value": "bad-invoices.co", "Action": "Block", "Expires": "Never", "LastUsed": "2026-11-30", "Notes": "",
             "ListType": "Sender", "Id": "RgAAAA1"},
            {"Value": "*.bad-invoices.co/*", "Action": "Block", "Expires": "Never", "LastUsed": "2026-11-30", "Notes": "",
             "ListType": "Url", "Id": "RgAAAA2"}]
    return st["tabl"]


def _report_row(m):
    return {"Guid": m["Guid"], "Name": m["Name"], "Smtp": m["Smtp"], "Upn": m["Smtp"], "Alias": m["Alias"],
            "Type": m["Type"], "Aliases": m["Aliases"], "IssueWarningQuota": m["Quota"][0] * GB, "ProhibitSendQuota": m["Quota"][1] * GB,
            "ProhibitSendReceiveQuota": m["Quota"][2] * GB, "ArchiveStatus": m["Archive"], "AutoExpanding": m["AutoExp"],
            "Litigation": m["Lit"], "RetentionPolicy": m["Mrm"], "ForwardingSmtpAddress": m["Fwd"] and "smtp:" + m["Fwd"],
            "ForwardingAddress": "", "DeliverAndForward": bool(m["Fwd"]) and m["FwdKeep"], "Hidden": m["Hidden"],
            "WhenCreated": m["Created"] + "T10:00:00"}


def _stats(m, arch):
    return {"Guid": m["Guid"], "TotalBytes": int(m["Total"]), "DeletedBytes": int(m["Deleted"]), "Items": m["Items"],
            "LastLogon": m["LastLogon"], "ArchiveBytes": int(m["ArchTotal"]) if arch and m["Archive"] == "Active" else None,
            "ArchiveDeletedBytes": None}


DEMO_ITEM_SECONDS = 0.15   # demo: how long each item of a long report "takes"


def adopt_cases(cases):
    """The demo tenant lives in memory and starts fresh each run, but Purge Wizard cases are saved. Put the demo
    mailboxes back in the state their saved cases say they're in, so a purge started in an earlier run carries on and
    finishes instead of staying "Purging" forever."""
    global _state
    with _lock:
        if _state is None:
            _state = _load_or_build()
    st = _state
    for c in cases or []:
        m = _find(c.get("user") or "")
        if not m:
            continue
        stage = c.get("stage")
        if stage in ("excluded", "purging", "ready"):
            m["Excluded"] = True
            if m["Smtp"] not in st["policy"]["exceptions"]:
                st["policy"]["exceptions"].append(m["Smtp"])
        if stage in ("purging", "ready"):
            m["Delay"] = False
            m["Purging"] = True
        if stage == "ready":
            m["Dh"] = min(m["Dh"], 0.15 * GB)


class DemoSession:
    def __init__(self, name, log):
        global _state
        self.name = name
        self.log = log
        self.connected = False
        self.identity = ""
        self.recorder = None
        self._alive = False
        with _lock:
            if _state is None:
                _state = _load_or_build()

    @property
    def alive(self):
        return self._alive

    def start(self):
        if not self._alive:
            self._alive = True
            self.log("info", self.name, "Started demo session (no real PowerShell).")

    def stop(self):
        self._alive = False
        self.connected = False

    def run(self, script, *, display=None, json_out=False, strict=False, timeout=None, quiet=False, cancel=None,
            op=None, args=None, secret=False, progress=None):
        self.start()
        if not quiet:
            self.log("cmd", self.name, display or script.strip())
        time.sleep(0.05)
        if progress and "Send-XdProgress" in script and _state:
            # Long scripts report progress per item; pretend each mailbox/user takes a moment.
            names = [m["Name"] for m in _state["mbx"]]
            for i, n in enumerate(names):
                if cancel is not None and cancel.is_set():
                    return PSResult(False, "", ["Canceled by the user."], None)
                progress(i + 1, len(names), n)
                time.sleep(DEMO_ITEM_SECONDS)
        with _lock:
            res = self._answer(script)
            if res.ok:                       # make the change in the demo tenant, so the checks show it afterwards
                DT.apply(_state, script, _new_mailbox)
            DT.save(_state)
        if getattr(self, "recorder", None):
            self.recorder(self.name, display or script.strip(), script, res, secret)
        if not quiet:
            if res.text:
                self.log("out", self.name, res.text)
            for e in res.errors:
                self.log("err", self.name, e)
            if not res.text and not res.errors:
                self.log("ok", self.name, "(completed, no output)")
        return res

    # -- simulated responses -------------------------------------------------
    def _answer(self, s):
        st = _state
        if s.startswith("# tool:"):
            return self._tool(s)
        ids = re.findall(r"'([^']+)'", s)

        def ok(data=None, text=None):
            if data is not None and text is None:
                rows = data if isinstance(data, list) else [data]
                text = "\n\n".join("\n".join(f"{k:<28}: {v if not isinstance(v, (dict, list)) else '...'}"
                                             for k, v in r.items()) for r in rows[:6])
                if len(rows) > 6:
                    text += f"\n\n... {len(rows) - 6} more"
            return PSResult(True, text or "", [], data)

        def fail(msg):
            return PSResult(False, "", [msg], None)

        if ("Get-Module -ListAvailable Microsoft.Graph.Authentication" in s or
                "Get-Module -ListAvailable Microsoft.Online.SharePoint.PowerShell" in s) and "Install-" not in s:
            return ok({"Installed": True, "Version": "2.32.0" if "Graph" in s else "16.0.26712.12000"})
        if "Connect-MgGraph" in s:
            time.sleep(0.6)
            self.log("info", self.name, "(demo) Graph sign-in approved.")
            return ok({"Account": "admin@contoso.com", "TenantId": "8f2c1e4a-0000-4000-8000-c0n7050demo0",
                       "Scopes": "User.ReadWrite.All Group.ReadWrite.All", "Org": "Contoso (demo)", "InitialDomain": "contoso.onmicrosoft.com"})
        if "Connect-SPOService" in s:
            time.sleep(0.6)
            return ok({"Connected": True, "Url": "https://contoso-admin.sharepoint.com", "Module": "16.0.26712.12000"})
        if "Disconnect-MgGraph" in s or "Disconnect-SPOService" in s:
            return ok(None, "")
        if "InitialDomain" in s and "Get-AcceptedDomain" in s:
            return ok(None, "contoso.onmicrosoft.com")
        if "Remove-TenantAllowBlockListItems" in s:
            gone = set(re.findall(r"-Ids\s+'([^']+)'", s))
            _tabl(st)[:] = [x for x in _tabl(st) if x["Id"] not in gone]
            return ok(None, "")
        if "Get-ComplianceSearchAction" in s:
            return ok({"Status": "Completed"})
        if "Get-ComplianceSearch -Identity" in s:
            return ok({"Status": "Completed", "Items": 4, "Size": 81234,
                       "Results": "{Location: mlopez@contoso.com, Item count: 1, Total size: 20345,\nLocation: bcarter@contoso.com, Item count: 2, Total size: 40690,\nLocation: ap@contoso.com, Item count: 1, Total size: 20199,\nLocation: aadams@contoso.com, Item count: 0, Total size: 0}"})
        if "New-ComplianceSearchAction" in s:
            return ok(None, "")
        if "Get-Module -ListAvailable ExchangeOnlineManagement" in s and "Install-Module" not in s:
            return ok({"Installed": True, "Version": "3.11.1", "PSVersion": "7.4.6", "Edition": "Core"})
        if "Install-Module" in s:
            return ok(None, "3.11.1")
        if "Connect-ExchangeOnline" in s:
            time.sleep(1.0)
            self.log("info", self.name, "(demo) Sign-in approved.")
            return ok({"UserPrincipalName": "admin@contoso.com", "TenantID": "8f2c1e4a-0000-4000-8000-c0n7050demo0",
                       "Organization": "Contoso (demo)", "OrgName": "contoso.onmicrosoft.com", "ModuleVersion": "3.11.1"})
        if "Connect-IPPSSession" in s:
            time.sleep(0.6)
            return ok({"Connected": True, "Module": "3.11.1"})
        if "Disconnect-ExchangeOnline" in s:
            return ok(None, "")
        if "function Get-XdMailboxHealth" in s:
            return ok(None, "")
        if "(Get-OrganizationConfig).InPlaceHolds" in s:
            return ok({"Holds": [f"grp{_HOLD}:3", f"mbx{_HOLD}:3"]})
        if "foreach ($__id in" in s and "Get-XdMailboxHealth" in s and st.get("throttle_once"):
            st["throttle_once"] = False
            return fail("The server is busy (Server Busy). Too many requests; try again later.")
        if "foreach ($__id in" in s and "Get-XdMailboxHealth" in s:
            out = []
            for i in re.findall(r"'([^']+)'", s.split("{", 1)[0]):
                m = _find(i)
                out.append(_health(m, light=True) if m else {"Identity": i, "Error": "Mailbox not found."})
            return ok(out)
        if "Get-XdMailboxHealth -Identity" in s:
            m = _find(ids[0] if ids else "")
            if not m:
                return fail(f"The operation couldn't be performed because object '{ids[0] if ids else ''}' couldn't be found.")
            return ok(_health(m))
        if "Get-MailboxStatistics -Identity $__id" in s:
            arch = "$__arch = $true" in s
            return ok([_stats(m, arch) for m in (_find(i) for i in re.findall(r"'([^']+)'", s.split("{", 1)[0])) if m])
        if "Aliases = @($_.EmailAddresses" in s:
            if "Get-Mailbox -Identity" in s:
                m = _find(ids[0])
                return ok(_report_row(m)) if m else fail(f"Couldn't find '{ids[0]}'.")
            types = set(re.findall(r"'(\w+Mailbox)'", s))
            return ok([_report_row(m) for m in st["mbx"] if m["Type"] in types])
        if "Get-Mailbox -ResultSize Unlimited" in s:
            types = set(re.findall(r"'(\w+Mailbox)'", s))
            return ok([{"Smtp": m["Smtp"], "Name": m["Name"], "Guid": m["Guid"], "Type": m["Type"]}
                       for m in st["mbx"] if m["Type"] in types])
        if "ArchiveStatus = " in s and "Get-Mailbox -Identity" in s:
            m = _find(ids[0])
            if not m:
                return fail("Mailbox not found.")
            return ok({"ArchiveStatus": m["Archive"], "AutoExpandingArchiveEnabled": m["AutoExp"], "ExchangeGuid": m["Guid"]})
        if "Set-OrganizationConfig -AutoExpandingArchive" in s:
            st["org_autoexpand"] = True
            return ok(None, "")
        if "Get-MailboxLocation" in s:
            m = _find(ids[0])
            return ok({"MailboxGuid": m["Guid"]}) if m else fail("Mailbox not found.")
        if "-AutoExpandingArchive" in s and "Enable-Mailbox" in s and not st["org_autoexpand"]:
            m = _find(ids[0])
            if m and m["Smtp"] in st["autoexpand_needs_org"]:
                return fail("Auto-expanding archiving isn't enabled for this organization. "
                            "Run Set-OrganizationConfig -AutoExpandingArchive first.")
        if "Enable-Mailbox" in s:
            m = _find(ids[0])
            if "-AutoExpandingArchive" in s:
                m["AutoExp"] = True
            else:
                m["Archive"] = "Active"
            return ok(None, "")
        if "Start-ManagedFolderAssistant" in s:
            m = _find(ids[0])
            if m and ids[0].lower() == m["Smtp"].lower() and m["Smtp"] in st["mfa_fail"]:
                return fail("Error executing request. The call to 'net.tcp://...' failed. Error code 0x80040200 (ElcHighPriorityAssistant gRPC).")
            if m and m["Delay"] is False and m["Excluded"] and st["policy"]["status"] == "Success":
                m["Purging"] = True
            return ok(None, "")
        if "RetentionCompliance" in s and self.name == "Exchange":
            return fail("The term 'Get-RetentionCompliancePolicy' is not recognized as a name of a cmdlet, function, "
                        "script file, or executable program.")
        if "Get-RetentionCompliancePolicy | ForEach-Object" in s:
            return ok([{"Name": "Business Retention", "Guid": POLICY_GUID, "Enabled": True, "Mode": "Enforce"},
                       {"Name": "Teams 1 year", "Guid": "9f8e7d6c-5b4a-4c3d-8e2f-1a0b9c8d7e6f", "Enabled": True, "Mode": "Enforce"}])
        if "-DistributionDetail" in s:
            p = st["policy"]
            if p["checks_left"] > 0:
                p["checks_left"] -= 1
                if p["checks_left"] == 0:
                    p["status"] = "Success"
                    for m in st["mbx"]:
                        if m["Smtp"] in p["exceptions"]:
                            m["Excluded"] = True
                            m["Delay"] = True
                        else:
                            m["Excluded"] = False
            return ok({"Name": "Business Retention", "Guid": POLICY_GUID, "Enabled": True, "Mode": "Enforce",
                       "DistributionStatus": p["status"], "ExchangeLocation": ["All"],
                       "Exceptions": [f"{e}|{e.split('@')[0]}||" for e in p["exceptions"]], "DistributionResults": [],
                       "RetentionDuration": "3650", "RetentionAction": "KeepAndDelete"})
        if "-AddExchangeLocationException" in s or "-RemoveExchangeLocationException" in s:
            p = st["policy"]
            users = re.findall(r"'([\w.\-+]+@[\w.\-]+)'", s)
            if "-Add" in s:
                p["exceptions"] = sorted(set(p["exceptions"]) | set(users))
            else:
                p["exceptions"] = [e for e in p["exceptions"] if e not in users]
                for u in users:
                    m = _find(u)
                    if m:
                        m["Purging"] = False
            p["status"], p["checks_left"] = "Pending", 2
            return ok(None, "")
        if "-RetryDistribution" in s:
            st["policy"]["status"], st["policy"]["checks_left"] = "Pending", 1
            return ok(None, "")
        if "-RemoveDelayHoldApplied" in s or "-RemoveDelayReleaseHoldApplied" in s:
            m = _find(ids[0])
            if m:
                m["Delay"] = False
            return ok(None, "")
        if "Get-MailboxPermission" in s:
            m = _find(ids[0] if ids else "")
            rights = {"Full Access": "FullAccess", "Send As": "SendAs", "Send on Behalf": "SendOnBehalf"}
            return ok([{"Type": k, "Who": w, "Rights": rights[k]} for k, w in (m["Perms"] if m else [])])
        if "Get-MailboxAutoReplyConfiguration" in s:
            m = _find(ids[0] if ids else "")
            o = m["Oof"] if m else {"State": "Disabled", "Start": "", "End": ""}
            return ok({"AutoReplyState": o["State"], "StartTime": o["Start"], "EndTime": o["End"]})
        if "Set-Mailbox" in s:
            return ok(None, "")
        return ok(None, "(demo) Command accepted. Demo mode doesn't run real PowerShell.")

    @staticmethod
    def _report(tid, v, mb, users, shared, lic, rnd):
        st = _state
        enabled = lambda m: not m["Blocked"]
        mgr = _managers(users)
        if tid == "r_subscriptions":
            from datetime import date as _d, timedelta as _td
            t = _d.today()
            def row(lic, st, trial, owned, used, start, days, what):
                nd = (t + _td(days=days)) if days is not None else None
                return {"License": lic, "Status": st, "Trial": trial, "Owned": owned, "Assigned": used,
                        "Free": owned - used, "Started": start, "Next date": nd.isoformat() if nd else "",
                        "What happens then": what if nd else "", "Days left": days}
            return ([row("POWER_BI_PRO", "Enabled", True, 25, 3, "2026-11-20", 13, "Renews or ends"),
                       row("EMS_E3", "Warning", False, 10, 9, "2025-01-15", 22, "Grace period ends"),
                       row("O365_BUSINESS_PREMIUM", "Enabled", False, 40, 34, "2024-03-01", 84, "Renews or ends"),
                       row("EXCHANGESTANDARD", "Enabled", False, 15, 12, "2023-07-10", 215, "Renews or ends"),
                       row("FLOW_FREE", "Enabled", False, 10000, 4, "2024-03-01", None, "")])
        if tid == "r_emptygroups":
            return [{"Group": g["Name"], "Email": g["Email"], "Kind": g["Kind"],
                     "Owners": (len(g["Owners"]) if g["Kind"] != "Distribution list" else None), "Created": g["Created"],
                     "SyncedFromAD": False} for g in st["grp"] if not g["Members"]]
        if tid == "r_directory":
            rows = []
            for m in users:
                if v.get("who") != "Everyone" and not enabled(m):
                    continue
                if (v.get("dept") or "").lower() not in (m["Dept"] or "").lower():
                    continue
                rows.append({"Name": m["Name"], "Email": m["Smtp"], "JobTitle": m["Title"], "Department": m["Dept"],
                             "Office": m["Office"], "Phone": m["Phone"], "Mobile": m["MobilePhone"], "Manager": mgr.get(m["Smtp"], ""),
                             "City": m["City"], "State": m["UsState"], "Company": m["Company"], "EmployeeId": m["EmployeeId"]})
            return sorted(rows, key=lambda r: r["Name"])
        if tid == "r_licwaste":
            return [{"User": m["Smtp"], "Name": m["Name"], "Licenses": ", ".join(lic.get(m["Smtp"], [])),
                     "LicenseCount": len(lic.get(m["Smtp"], [])), "Department": m["Dept"], "Created": m["Created"]}
                    for m in users if m["Blocked"] and lic.get(m["Smtp"])]
        if tid == "r_inactiveusers":
            out = []
            for m in users:
                last = (m["LastLogon"] or "")[:10]
                if last and last >= "2026-09-04":
                    continue
                out.append({"User": m["Smtp"], "Name": m["Name"], "LastSignIn": last or "Never", "DaysAgo": _days_ago(last) if last else None,
                            "Enabled": enabled(m), "Licenses": ", ".join(lic.get(m["Smtp"], [])), "Created": m["Created"]})
            out.append({"User": "scanner@contoso.com", "Name": "Office Scanner", "LastSignIn": "Never", "DaysAgo": None, "Enabled": True,
                        "Licenses": "O365_BUSINESS_ESSENTIALS", "Created": "2023-01-09"})
            return out
        if tid == "r_nomanager":
            return [{"User": m["Smtp"], "Name": m["Name"], "JobTitle": m["Title"], "Department": m["Dept"]} for m in users
                    if not mgr.get(m["Smtp"])]
        if tid == "r_newusers":
            days = int(v.get("days") or 30)
            return [{"Created": m["Created"], "User": m["Smtp"], "Name": m["Name"], "Type": "Member", "Enabled": enabled(m),
                     "Licenses": ", ".join(lic.get(m["Smtp"], [])), "Department": m["Dept"], "JobTitle": m["Title"]}
                    for m in sorted(users, key=lambda m: m["Created"], reverse=True) if _days_ago(m["Created"]) <= days]
        if tid == "r_passwords":
            rows = [{"User": m["Smtp"], "Name": m["Name"], "PasswordChanged": m["PwdChanged"], "DaysAgo": _days_ago(m["PwdChanged"]),
                     "NeverExpires": m["PwdNever"], "Enabled": enabled(m), "SyncedFromAD": False} for m in users]
            older = int(v.get("older") or 0)
            return [r for r in rows if not older or r["DaysAgo"] >= older]
        if tid == "r_groups":
            return [{"Group": g["Name"], "Email": g["Email"], "Kind": g["Kind"] if g["Kind"] != "Mail-enabled security group" else "Security group",
                     "Members": len(g["Members"]) if v.get("count", True) else None,
                     "Owners": (len(g["Owners"]) if g["Kind"] != "Distribution list" else None) if v.get("count", True) else None,
                     "Visibility": g["Privacy"], "Created": g["Created"], "SyncedFromAD": False, "Description": g["Description"]}
                    for g in sorted(st["grp"], key=lambda g: (g["Kind"], g["Name"]))]
        if tid in ("r_groupmembers", "r_dlmembers"):
            name = (v.get("name") or "").lower()
            out = []
            for g in st["grp"]:
                if tid == "r_dlmembers" and g["Kind"] not in ("Distribution list", "Mail-enabled security group"):
                    continue
                if name and name not in (g["Name"] + g["Email"]).lower():
                    continue
                if not g["Members"] and tid == "r_dlmembers":
                    out.append({"Group": g["Name"], "GroupEmail": g["Email"], "Member": "(no members)", "MemberEmail": "", "MemberType": ""})
                for addr in g["Members"]:
                    m = _find(addr)
                    row = {"Group": g["Name"], "GroupEmail": g["Email"]}
                    if tid == "r_groupmembers":
                        row["Kind"] = g["Kind"]
                    row.update({"Member": m["Name"] if m else addr, "MemberEmail": addr,
                                "MemberType": "user" if tid == "r_groupmembers" else (m["Type"] if m else "MailContact")})
                    out.append(row)
            return out
        types = {"User mailboxes": ("UserMailbox",), "Shared mailboxes": ("SharedMailbox",),
                 "Room and equipment mailboxes": ("RoomMailbox", "EquipmentMailbox")}.get(v.get("types"), ("UserMailbox", "SharedMailbox"))
        sel = [m for m in mb if m["Type"] in types]
        if tid == "r_mbxsize":
            rows = []
            for m in sel:
                pct = round(100 * (m["Total"] + m["Deleted"]) / (m["Quota"][1] * GB), 1)
                r = {"Name": m["Name"], "Email": m["Smtp"], "Type": m["Type"].replace("Mailbox", ""), "SizeGB": round(m["Total"] / GB, 2),
                     "Items": m["Items"], "DeletedItemsGB": round(m["Deleted"] / GB, 2), "QuotaGB": m["Quota"][1], "PercentUsed": pct,
                     "LastLogon": (m["LastLogon"] or "")[:10]}
                if v.get("archive"):
                    r["ArchiveGB"] = round(m["ArchTotal"] / GB, 2) if m["Archive"] == "Active" else None
                r["Warning"] = "Over 90% full" if pct >= 90 else "Over 75% full" if pct >= 75 else ""
                rows.append(r)
            return sorted(rows, key=lambda r: -r["SizeGB"])
        if tid == "r_mbxinfo":
            return [{"Name": m["Name"], "Email": m["Smtp"], "Type": m["Type"].replace("Mailbox", ""), "Created": m["Created"],
                     "HiddenFromGAL": m["Hidden"], "Archive": m["Archive"], "LitigationHold": m["Lit"],
                     "RetentionPolicy": m["Mrm"], "Forwarding": m["Fwd"], "Auditing": st["ten"]["auditing"],
                     "SignInBlocked": m["Type"] != "UserMailbox" or m["Blocked"]} for m in sorted(sel, key=lambda m: m["Name"])]
        if tid == "r_archives":
            return sorted([{"Name": m["Name"], "Email": m["Smtp"], "Type": m["Type"].replace("Mailbox", ""),
                            "ArchiveGB": round(m["ArchTotal"] / GB, 2), "ArchiveItems": int(m["ArchTotal"] / 90000),
                            "MailboxGB": round(m["Total"] / GB, 2), "AutoExpanding": m["AutoExp"]}
                           for m in mb if m["Archive"] == "Active"], key=lambda r: -r["ArchiveGB"])
        if tid == "r_addresses":
            out = []
            for m in sorted(mb, key=lambda m: m["Name"]):
                for a, kind in [(m["Smtp"], "Primary")] + [(x, "Alias") for x in m["Aliases"]]:
                    if a.endswith(".onmicrosoft.com") and not v.get("onms"):
                        continue
                    out.append({"Name": m["Name"], "RecipientType": m["Type"], "Address": a, "Kind": kind, "Domain": a.split("@")[1]})
            return out
        return []

    def _tool(self, s):
        """Demo answers for the catalog tools (core/tools_catalog.py)."""
        import json as _json
        head = s.split("\n", 1)[0][len("# tool:"):]
        tid, _, js = head.partition(" ")
        try:
            v = _json.loads(js or "{}")
        except Exception:
            v = {}
        st = _state
        mb = _state["mbx"]
        users = [m for m in mb if m["Type"] == "UserMailbox"]
        shared = [m for m in mb if m["Type"] == "SharedMailbox"]
        ids = re.findall(r"'([^']+@[^']+)'", s)
        rnd = random.Random(len(s))

        def ok(rows=None):
            rows = rows or []
            text = "\n".join("  ".join(f"{k}={val}" for k, val in r.items()) for r in rows[:8])
            return PSResult(True, text + (f"\n... {len(rows) - 8} more" if len(rows) > 8 else ""), [], rows or None)
        if tid == "rules_list":
            return ok([{"Smtp": m["Smtp"]} for m in mb])
        if tid == "rules_domains":
            return ok([{"D": "contoso.com"}, {"D": "contoso.onmicrosoft.com"}])
        if tid == "rules":
            out = []
            for i in re.findall(r"'([\w.\-]+@[\w.\-]+)'", s):
                m = _find(i)
                if m:
                    out += [dict(r, Mailbox=i) for r in _rules(m)]
            return ok(out)
        if tid == "dash_mailboxes":
            return ok([{"Total": len(mb), "User": len(users), "Shared": len(shared), "Room": 0, "Equipment": 0,
                        "Forwarding": sum(1 for m in mb if m["Fwd"]), "ForwardingExternal": sum(1 for m in mb if m["Fwd"]),
                        "LitHold": sum(1 for m in mb if m["Lit"]), "DelayHold": sum(1 for m in mb if m["Delay"]),
                        "ArchiveOn": sum(1 for m in mb if m["Archive"] == "Active"),
                        "NoArchiveUsers": sum(1 for m in users if m["Archive"] != "Active"),
                        "AutoExpanding": sum(1 for m in mb if m["AutoExp"]), "Hidden": sum(1 for m in mb if m["Hidden"])}])
        if tid == "dash_inactive":
            return ok([{"Inactive": 2}])
        if tid == "dash_quarantine":
            return ok([{"Total": 37, "Phish": 6, "Malware": 1, "Spam": 30, "Other": 0, "More": False}])
        if tid == "dash_tenant":
            ten = _state["ten"]
            return ok([{"Auditing": ten["auditing"], "AutoExpanding": _state["org_autoexpand"], "AutoArchive": ten["autoarchive"],
                        "ExternalForwarding": ten["fwd_mode"], "Name": "Contoso (demo)"}])
        if tid == "inactive_deleted":
            return ok([{"Mailbox": "former.cfo@contoso.com", "Name": "Former CFO", "Type": "Inactive (deleted user)", "LastUsed": "",
                        "DaysIdle": None, "SizeGB": None, "Deleted": "2025-06-30", "LitigationHold": True, "Holds": "", "Hidden": True},
                       {"Mailbox": "tparker@contoso.com", "Name": "Tom Parker", "Type": "Inactive (deleted user)", "LastUsed": "",
                        "DaysIdle": None, "SizeGB": None, "Deleted": "2026-02-14", "LitigationHold": False,
                        "Holds": f"mbx{POLICY_GUID.replace('-', '')}:3", "Hidden": True}])
        if tid == "inactive_list":
            pool = users + (shared if v.get("shared") else [])
            return ok([{"Guid": m["Guid"], "Smtp": m["Smtp"], "Name": m["Name"], "Type": m["Type"],
                        "Hidden": m["Hidden"], "Created": m["Created"]} for m in pool])
        if tid == "inactive_stats":
            out = []
            for g in re.findall(r"'([0-9a-f\-]{36})'", s):
                m = next((x for x in mb if x["Guid"] == g), None)
                if m:
                    out.append({"Guid": g, "LastUsed": (m["LastLogon"] or "")[:10], "SizeGB": round(m["Total"] / GB, 2)})
            return ok(out)
        if tid == "perms":
            out = []
            rights = {"Full Access": "FullAccess", "Send As": "SendAs", "Send on Behalf": "SendOnBehalf"}
            for m in (shared if "$__t = $null" in s else [_find(i) for i in ids if _find(i)]):
                for kind, who in m["Perms"]:
                    p = _find(who)
                    out.append({"Mailbox": m["Smtp"], "Permission": kind, "Who": p["Name"] if (p and kind == "Send on Behalf") else who,
                                "Rights": rights[kind]})
            return ok(out)
        if tid == "forwarding":
            pool = [m for m in (_find(i) for i in ids) if m] or mb
            out = []
            for m in pool:
                if m["Fwd"]:
                    out.append({"Mailbox": m["Smtp"], "Source": "Mailbox forwarding", "Rule": "", "Target": m["Fwd"],
                                "KeepsCopy": m["FwdKeep"], "Enabled": True, "External": not m["Fwd"].lower().endswith("@contoso.com")})
                if v.get("rules", True):
                    for r in _rules(m):
                        if r["Target"]:
                            out.append({"Mailbox": m["Smtp"], "Source": "Inbox rule", "Rule": r["Rule"], "Target": r["Target"],
                                        "KeepsCopy": "Delete" not in r["Actions"], "Enabled": r["Enabled"],
                                        "External": not r["Target"].lower().endswith("@contoso.com")})
            return ok(out)
        if tid == "trace":
            st_ = ["Delivered"] * 6 + ["Failed", "FilteredAsSpam", "Quarantined"]
            return ok([{"Received": f"2026-12-0{rnd.randint(1, 3)} {rnd.randint(7, 17):02d}:{rnd.randint(0, 59):02d}",
                        "Sender": v.get("sender") or rnd.choice(users)["Smtp"], "Recipient": v.get("recipient") or rnd.choice(users)["Smtp"],
                        "Subject": rnd.choice(["Q4 forecast", "Invoice 4471", "Lunch?", "RE: Contract", "Your password expires"]),
                        "Status": rnd.choice(st_), "SizeKB": round(rnd.uniform(8, 900), 1)} for _ in range(14)])
        if tid == "groups":
            m365 = v.get("gtype") == "Microsoft 365 groups"
            if v.get("group"):
                g = DT.find_group(st, v["group"])
                if not g:
                    return PSResult(False, "", [f"The operation couldn't be performed because object '{v['group']}' couldn't be found."], None)
                return ok([{"Group": v["group"], "Member": (_find(a) or {}).get("Name", a), "Email": a,
                            "Type": (_find(a) or {}).get("Type", "MailContact")} for a in g["Members"]])
            if m365:
                return ok([{"Group": g["Name"], "Email": g["Email"], "Members": len(g["Members"]), "Owners": "; ".join(g["Owners"]),
                            "Privacy": g["Privacy"], "Hidden": g["Hidden"]} for g in st["grp"] if g["Kind"] == "Microsoft 365 group"])
            return ok([{"Group": g["Name"], "Email": g["Email"],
                        "Type": "MailUniversalSecurityGroup" if g["Kind"] == "Mail-enabled security group" else "MailUniversalDistributionGroup",
                        "Members": len(g["Members"]) if v.get("count") else "", "Owners": "; ".join(g["Owners"]),
                        "ExternalSenders": g["Outside"]} for g in st["grp"] if g["Kind"] in ("Distribution list", "Mail-enabled security group")])
        if tid == "oof":
            pool = [m for m in (_find(i) for i in ids) if m] if "$__t = $null" not in s else [m for m in mb if m["Type"] in ("UserMailbox", "SharedMailbox")]
            only_on = "if ($true -and" in s
            out = []
            for m in pool:
                o = m["Oof"]
                if only_on and o["State"] == "Disabled":
                    continue
                sch = o["State"] == "Scheduled"
                out.append({"Mailbox": m["Smtp"], "State": o["State"], "Start": o["Start"] if sch else "", "End": o["End"] if sch else "",
                            "ExternalAudience": o["Audience"], "Message": o["Message"] if o["State"] != "Disabled" else ""})
            return ok(out)
        if tid == "mobile":
            pool = [m for m in (_find(i) for i in ids) if m] or [m for m in users if _devices(m)]
            return ok([{"Mailbox": m["Smtp"], "Device": d["Device"], "Model": d["Model"], "OS": d["OS"], "LastSync": d["LastSync"],
                        "Status": d.get("Status", "DeviceOk"), "Access": "Allowed", "Identity": d["Identity"]}
                       for m in pool for d in _devices(m)])
        if tid == "calperms":
            out = []
            for m in [_find(i) for i in ids if _find(i)]:
                out += [{"Mailbox": m["Smtp"], "Folder": "Calendar", "User": u, "AccessRights": r, "Flags": f} for u, r, f in m["Cal"]]
            return ok(out)
        if tid == "holds":
            return ok([{"Mailbox": m["Smtp"], "Name": m["Name"], "LitigationHold": m["Lit"], "LitigationDays": "Unlimited" if m["Lit"] else "",
                        "MailboxHolds": "; ".join(m["Holds"]), "LabelHold": False, "DelayHold": m["Delay"], "RetentionHold": False,
                        "RetentionPolicy": "Default MRM Policy", "OrgWideHolds": f"mbx{POLICY_GUID.replace('-', '')}:3"} for m in mb
                       if not v.get("only") or m["Lit"] or m["Holds"] or m["Delay"]])
        if tid == "quarantine":
            if "quar" not in st:
                r0 = random.Random(11)
                st["quar"] = [{"Received": f"2026-12-0{r0.randint(1, 3)} {r0.randint(0, 23):02d}:{r0.randint(0, 59):02d}",
                               "Sender": r0.choice(["billing@paypa1-secure.com", "news@deals.example", "it-helpdesk@contoso-support.co"]),
                               "Recipient": r0.choice(users)["Smtp"], "Subject": r0.choice(["Action required", "You won!", "Mailbox full - verify now"]),
                               "Reason": r0.choice(["Phish", "Spam", "HighConfPhish"]), "Released": "NotReleased", "Expires": "2026-12-31",
                               "Identity": f"{r0.getrandbits(32):08x}\\{r0.getrandbits(32):08x}"} for _ in range(9)]
            return ok([dict(x) for x in st["quar"]])
        if tid == "shared":
            return ok([{"Mailbox": m["Smtp"], "Name": m["Name"], "SizeGB": round(m["Total"] / GB, 2), "Items": m["Items"],
                        "Archive": m["Archive"], "LitigationHold": m["Lit"], "Hidden": m["Hidden"], "LastSignIn": "Never",
                        "LicenseNotes": "Over 50 GB: needs a license" if m["Total"] > 50 * GB else ""} for m in shared])
        if tid == "tenant_overview":
            return ok([{"Setting": k, "Value": val} for k, val in [
                ("Organization", "Contoso (demo) (contoso.onmicrosoft.com)"), ("Accepted domains", "contoso.com, contoso.onmicrosoft.com"),
                ("Auto-expanding archiving (whole tenant)", str(_state["org_autoexpand"])),
                ("Auto-enable archive at 90% full", str(_state["ten"]["autoarchive"])),
                ("Mailbox auditing", "On" if _state["ten"]["auditing"] else "Off"),
                ("External auto-forwarding (Default outbound policy)", _state["ten"]["fwd_mode"]),
                ("Org-wide retention holds", f"mbx{POLICY_GUID.replace('-', '')}:3"), ("Modern authentication", "True"),
                ("Customer Lockbox", "False")]])
        if tid in ("lit_hold", "mrm", "sir", "quota"):
            m = _find(ids[0] if ids else "")
            if not m:
                return PSResult(False, "", [f"The operation couldn't be performed because object '{ids[0] if ids else ''}' couldn't be found."], None)
            after = {"lit_hold": "On" if v.get("action", "Turn on") == "Turn on" else "Off", "mrm": v.get("policy", "Default MRM Policy"),
                     "sir": "SIR=" + str(v.get("action", "Turn on") == "Turn on") + (f", keep={v.get('days') or 14} days" if v.get("action", "Turn on") == "Turn on" else ""),
                     "quota": f"{v.get('warn')} GB / {v.get('send')} GB / {v.get('sendrecv')} GB"}[tid]
            before = {"lit_hold": "On" if m["Lit"] else "Off", "mrm": m["Mrm"], "sir": f"SIR={m['Sir']}, keep={m['Retain']}.00:00:00",
                      "quota": " / ".join(f"{x:g} GB" for x in m["Quota"])}[tid]
            return ok([{"Before": before, "After": after}])
        if tid == "restore":
            if v.get("mode", "Preview") == "Preview":
                return ok([{"Subject": sj, "Folder": "Inbox", "Deleted": "11/28/2026 3:12 PM", "Type": "IPM.Note"}
                           for sj in ("Signed contract", "Q4 numbers", "RE: Signed contract")])
            return ok([{"Subject": sj, "RestoredTo": "Inbox", "Result": "Restored"} for sj in ("Signed contract", "Q4 numbers")])
        if tid == "archive_all":
            pv = v.get("mode", "Preview") == "Preview"
            rows = []
            for m in users:
                if m["Archive"] != "Active":
                    if not pv:
                        m["Archive"] = "Active"
                    rows.append({"Mailbox": m["Smtp"], "Name": m["Name"], "Result": "Would enable archive" if pv else "Archive enabled"})
            return ok(rows)
        if tid == "retain_all":
            pv = v.get("mode", "Preview") == "Preview"
            days = max(1, min(30, int(v.get("days") or 30)))
            rows = []
            for m in mb:
                rows.append({"Mailbox": m["Smtp"], "Before": f"{m['Retain']}.00:00:00", "After": f"{days} days" + (" (preview)" if pv else "")})
                if not pv:
                    m["Retain"] = days
            return ok(rows)
        if tid == "org_autoexpand":
            _state["org_autoexpand"] = True
            return ok([{"Setting": "AutoExpandingArchiveEnabled", "Value": "True"}])
        if tid in ("org_autoarchive", "forwarding_policy", "auditing"):
            val = {"org_autoarchive": str(v.get("action", "Turn on") == "Turn on"),
                   "forwarding_policy": {"Block (Off)": "Off", "Allow (On)": "On"}.get(v.get("mode"), "Automatic"),
                   "auditing": "On" if v.get("action", "Turn on") == "Turn on" else "Off"}[tid]
            return ok([{"Setting": tid, "Value": val}])
        # ---------------- 1.3.0: Entra ID, SharePoint and more Exchange tools
        st = _state
        lic = st.setdefault("lic", {m["Smtp"]: (["SPB"] if m["Type"] == "UserMailbox" else []) for m in mb})
        SKUS = {"SPB": ("sku-spb", 30, True), "O365_BUSINESS_ESSENTIALS": ("sku-basic", 10, True),
                "EXCHANGEARCHIVE_ADDON": ("sku-eoa", 5, False), "POWER_BI_STANDARD": ("sku-pbi", 1000000, False)}

        def used(part):
            return sum(1 for v_ in lic.values() if part in v_) + (4 if part == "POWER_BI_STANDARD" else 0) + (10 if part == "O365_BUSINESS_ESSENTIALS" else 0)

        if tid == "e_skus":
            return ok([{"Part": k, "Id": i, "Total": t, "Used": used(k), "Status": "Enabled", "Mailbox": mbx_}
                       for k, (i, t, mbx_) in SKUS.items()])
        if tid == "e_licenses":
            return ok([{"License": k, "Total": t, "Assigned": used(k), "Available": max(0, t - used(k)), "Suspended": 0,
                        "Warning": 0, "Status": "Enabled", "SkuId": i} for k, (i, t, _m) in SKUS.items()])
        if tid == "e_userlic":
            m = _find(ids[0] if ids else "")
            if not m:
                return PSResult(False, "", [f"Resource '{ids[0] if ids else ''}' does not exist or one of its queried reference-property objects are not present."], None)
            parts = lic.get(m["Smtp"], [])
            return ok([{"Id": "u-" + m["Alias"], "Loc": "US", "Licenses": parts, "SkuIds": [SKUS[p][0] for p in parts if p in SKUS]}])
        if tid == "e_unlic":
            mm = re.search(r"users/u-([\w.\-]+)/assignLicense", s)
            m = _find(mm.group(1)) if mm else None
            if m:
                lic[m["Smtp"]] = []
            return ok()
        if tid == "e_lic":
            m = _find(ids[0] if ids else "")
            sk = re.search(r"skuId = '([^']+)'", s)
            part = next((k for k, (i, *_x) in SKUS.items() if sk and i == sk.group(1)), None)
            if m and part:
                if part not in ("POWER_BI_STANDARD",) and used(part) >= SKUS[part][1]:
                    return PSResult(False, "", ["License assignment failed because the subscription does not have any available licenses (CountViolation)."], None)
                lic.setdefault(m["Smtp"], []).append(part)
            return ok()
        if tid == "e_users":
            rows = []
            for m in mb:
                rows.append({"User": m["Upn"], "Name": m["Name"], "Enabled": not m["Blocked"], "Type": "Member",
                             "Licenses": ", ".join(lic.get(m["Smtp"], [])), "LastSignIn": (m["LastLogon"] or "")[:10] if v.get("signin") else "",
                             "Created": m["Created"], "Synced": False, "Department": m["Dept"],
                             "JobTitle": m["Title"], "Location": "US", "Id": "u-" + m["Alias"]})
            rows.append({"User": "pat_partner.com#EXT#@contoso.onmicrosoft.com", "Name": "Pat (Partner)", "Enabled": True, "Type": "Guest",
                         "Licenses": "", "LastSignIn": "", "Created": "2025-08-01", "Synced": False, "Department": "", "JobTitle": "",
                         "Location": "", "Id": "u-guest1"})
            f = v.get("filter") or "All users"
            q_ = (v.get("search") or "").lower()
            rows = [r for r in rows if (not q_ or q_ in (r["User"] + r["Name"]).lower()) and (
                f == "All users" or (f == "Members only" and r["Type"] == "Member") or (f == "Guests only" and r["Type"] == "Guest")
                or (f == "Sign-in blocked" and not r["Enabled"]) or (f == "Unlicensed" and not r["Licenses"])
                or (f == "Licensed" and r["Licenses"]))]
            return ok(rows)
        if tid == "e_usergroups":
            out = []
            kinds = {"Mail-enabled security group": "Mail-enabled security"}
            for u in re.findall(r"'([\w.\-]+@[\w.\-]+)'", s):
                m = _find(u)
                key = (m["Smtp"] if m else u).lower()
                for g in st["grp"]:
                    if key in [x.lower() for x in g["Members"]]:
                        out.append({"User": u, "Group": g["Name"], "Email": g["Email"], "Kind": kinds.get(g["Kind"], g["Kind"]),
                                    "GroupId": "g-" + re.sub(r"\W", "", g["Name"]), "UserId": "u-" + (m["Alias"] if m else u.split("@")[0])})
            return ok(out)
        if tid == "e_roles":
            return ok([{"Role": "Global Administrator", "Member": "Admin", "SignIn": "admin@contoso.com", "Kind": "user", "Enabled": True},
                       {"Role": "Global Administrator", "Member": "Break Glass", "SignIn": "breakglass@contoso.onmicrosoft.com", "Kind": "user", "Enabled": True},
                       {"Role": "Exchange Administrator", "Member": "Iris Jones", "SignIn": "ijones@contoso.com", "Kind": "user", "Enabled": True},
                       {"Role": "User Administrator", "Member": "Helpdesk", "SignIn": "helpdesk@contoso.com", "Kind": "user", "Enabled": True}])
        if tid == "e_methods":
            out = []
            for u in re.findall(r"'([\w.\-]+@[\w.\-]+)'", s):
                out += [{"User": u, "Method": "passwordAuthenticationMethod", "Detail": "", "Added": "", "MethodId": "28c10230", "UserId": "u-x"},
                        {"User": u, "Method": "microsoftAuthenticatorAuthenticationMethod", "Detail": "iPhone 15", "Added": "2025-03-04", "MethodId": "m-1", "UserId": "u-x"},
                        {"User": u, "Method": "phoneAuthenticationMethod", "Detail": "+1 555-0100", "Added": "2023-01-10", "MethodId": "m-2", "UserId": "u-x"}]
            if "Get-XdUser" in s and "Detail = " in s and not out:      # compromised-account version
                return ok([{"Method": "microsoftAuthenticatorAuthenticationMethod", "Detail": "iPhone 15", "Id": "m-1", "UserId": "u-x"},
                           {"Method": "phoneAuthenticationMethod", "Detail": "+44 7700 900123", "Id": "m-3", "UserId": "u-x"}])
            return ok(out)
        if tid == "e_mfareport":
            rows = [{"User": m["Smtp"], "Name": m["Name"], "MfaRegistered": i % 6 != 0, "MfaCapable": i % 6 != 0, "Admin": False,
                     "Methods": "microsoftAuthenticatorPush" if i % 6 else "", "Default": "push" if i % 6 else "", "Type": "member"}
                    for i, m in enumerate(users)]
            return ok([r for r in rows if not (v.get("only") and r["MfaRegistered"])])
        if tid == "e_signins":
            out = []
            for u in re.findall(r"'([\w.\-]+@[\w.\-]+)'", s.split("foreach", 1)[1]):
                for j, (res_, why, ip, loc) in enumerate([("Success", "", "73.12.44.10", "Tampa, Florida, US"),
                                                          ("Failed", "Invalid username or password.", "185.220.101.7", "Frankfurt, Hesse, DE"),
                                                          ("Failed", "Invalid username or password.", "185.220.101.7", "Frankfurt, Hesse, DE"),
                                                          ("Success", "", "73.12.44.10", "Tampa, Florida, US")]):
                    if v.get("failed") and res_ == "Success":
                        continue
                    out.append({"User": u, "Time": f"2026-12-0{3 - j % 3} 0{8 + j}:1{j}", "Result": res_, "Reason": why,
                                "App": "Office 365 Exchange Online" if j % 2 == 0 else "Microsoft Authentication Broker", "IP": ip,
                                "Location": loc, "Client": "Browser", "Device": "Windows Edge", "MFA": "multiFactorAuthentication" if res_ == "Success" else "singleFactorAuthentication"})
            return ok(out)
        if tid == "e_guests":
            return ok([{"User": "pat_partner.com#EXT#@contoso.onmicrosoft.com", "Name": "Pat (Partner)", "Email": "pat@partner.com",
                        "Invitation": "Accepted", "Enabled": True, "Created": "2025-08-01", "Id": "u-guest1"},
                       {"User": "old_vendor.com#EXT#@contoso.onmicrosoft.com", "Name": "Old Vendor", "Email": "sales@oldvendor.com",
                        "Invitation": "PendingAcceptance", "Enabled": True, "Created": "2023-02-14", "Id": "u-guest2"}])
        if tid == "e_deleted":
            return ok([{"User": d["User"], "Name": d["Name"], "Email": d["Email"], "Deleted": d["Deleted"],
                        "DaysLeft": max(0, 30 - _days_ago(d["Deleted"])), "Id": d["Id"]} for d in st["delusers"]])
        if tid == "e_reregister":
            return ok([{"Removed": "Authenticator app iPhone 15; Phone +1 555-0100", "StillRegistered": "", "SignedOut": bool(v.get("revoke", True)),
                        "Problems": ""}])
        if tid == "e_tap":
            return ok([{"Pass": "Hq7#Lm2Pz9", "Starts": "2026-12-03T14:00:00Z"}])
        if tid == "e_group":
            gq = re.search(r"Get-XdGroupId '((?:[^']|'')*)'", s)
            g = DT.find_group(st, v.get("group") or (gq.group(1).replace("''", "'") if gq else ""))
            if not g:
                return PSResult(False, "", ["Group not found."], None)
            return ok([{"Id": "g-" + re.sub(r"\W", "", g["Name"]), "Name": g["Name"], "Unified": g["Kind"] == "Microsoft 365 group",
                        "Mail": bool(g["Email"]), "Sec": "Security" in g["Kind"] or "security" in g["Kind"]}])
        if tid == "e_create":
            upn = re.search(r"userPrincipalName = '([^']+)'", s)
            return ok([{"Id": "u-" + (upn.group(1).split("@")[0].lower() if upn else "new")}])
        if tid == "e_upn":
            return ok([{"NewSignIn": v.get("new_upn", "")}])
        if tid == "e_signin":
            return ok([{"SignIn": "Blocked" if v.get("action", "Block sign-in") == "Block sign-in" else "Allowed"}])
        if tid == "convert_info":
            m = _find(ids[0] if ids else "")
            if not m:
                return PSResult(False, "", [f"The operation couldn't be performed because object '{ids[0] if ids else ''}' couldn't be found."], None)
            return ok([{"Upn": m["Smtp"], "Type": m["Type"], "Bytes": int(m["Total"]), "Archive": m["Archive"] == "Active", "Hold": m["Lit"]}])
        if tid == "convert":
            m = _find(ids[0] if ids else "")
            if m:
                m["Type"] = {"Shared": "SharedMailbox", "Regular": "UserMailbox", "Room": "RoomMailbox", "Equipment": "EquipmentMailbox"}[
                    re.search(r"-Type (\w+)", s).group(1)]
            return ok()
        # Exchange checks
        if tid == "restricted":
            return ok([{"Sender": b, "Reason": "Outbound spam limit exceeded (OutboundSpamLast24Hours)", "Blocked": "2026-12-02 22:14", "Expires": ""}
                       for b in st.setdefault("blocked", ["wturner@contoso.com"])])
        if tid == "dash_restricted":
            return ok([{"Blocked": len(st.setdefault("blocked", ["wturner@contoso.com"]))}])
        if tid == "allowblock":
            lt = v.get("ltype") or "Sender"
            return ok([dict(e) for e in _tabl(st) if e["ListType"] == lt])
        if tid in ("block_org", "allow_org"):
            # Remember the entries so Checks › Tenant allow/block list shows them.
            entries = [x for x in (v.get("entries") or "").replace(",", "\n").split() if x.strip()]
            block = tid == "block_org"
            days = str(v.get("days") or "").strip()
            if block:
                exp = (datetime.date.today() + datetime.timedelta(days=int(days))).isoformat() if days.isdigit() else "Never"
            else:
                exp = (datetime.date.today() + datetime.timedelta(days=45)).isoformat()
            lst = _tabl(st)
            for e in entries:
                lst[:] = [x for x in lst if not (x["ListType"] == "Sender" and x["Value"].lower() == e.lower())]
                st["tabl_n"] = st.get("tabl_n", 10) + 1
                lst.append({"Value": e, "Action": "Block" if block else "Allow", "Expires": exp, "LastUsed": "",
                            "Notes": ("Blocked" if block else "Allowed") + " with Exchange Admin Workbench",
                            "ListType": "Sender", "Id": f"RgAAAA{st['tabl_n']}"})
            return ok()
        if tid == "protocols":
            pool = mb if "ResultSize Unlimited" in s else [m for m in (_find(i) for i in ids) if m]
            return ok([dict({"Mailbox": m["Smtp"]}, **m["Proto"]) for m in pool])
        if tid == "recent":
            days = int(v.get("days") or 30)
            return ok([{"Name": m["Name"], "Address": m["Smtp"], "Type": m["Type"], "Created": m["Created"] + " 09:00", "Hidden": m["Hidden"]}
                       for m in sorted(mb, key=lambda m: m["Created"], reverse=True) if _days_ago(m["Created"]) <= days])
        if tid == "audit":
            act = v.get("activity") or "Deleted email"
            op = {"Deleted email": "HardDelete", "Inbox rule changes": "New-InboxRule", "Mailbox sign-ins": "MailboxLogin"}.get(act, "Set-Mailbox")
            det = {"HardDelete": "Signed contract | Q4 numbers", "New-InboxRule": "Name=.; ForwardTo=pay-update@outlook-secure.co; DeleteMessage=True"}.get(op, "")
            return ok([{"Time": f"2026-12-0{d} 1{d}:2{d}", "User": "wturner@contoso.com" if op == "New-InboxRule" else "mlopez@contoso.com",
                        "Activity": op, "Mailbox": "", "IP": "185.220.101.7" if op == "New-InboxRule" else "73.12.44.10",
                        "App": "Client=OWA", "Details": det} for d in (1, 2)])
        if tid == "transport_rules":
            return ok([dict(r) for r in st["trules"]])
        if tid == "rooms":
            return ok([dict(r) for r in st["rooms"]])
        if tid == "folder_sizes":
            out = []
            for u in re.findall(r"'([\w.\-]+@[\w.\-]+)'", s):
                m = _find(u) or {"Total": 46 * GB, "Deleted": 3 * GB, "Items": 52000}
                tot, dl = m["Total"], m["Deleted"]
                out.append({"Mailbox": u, "Folder": "(Entire mailbox)", "Summary": f"{_fmt(tot)} of 100 GB ({100 * tot / (100 * GB):.0f}% full)",
                            "Items": m["Items"], "SizeMB": round(tot / MB, 1), "SizeGB": round(tot / GB, 2), "QuotaGB": 100,
                            "PercentOfQuota": round(100 * tot / (100 * GB), 1), "PercentOfMailbox": None, "Type": "Total"})
                out.append({"Mailbox": u, "Folder": "(Recoverable Items)", "Summary": f"{_fmt(dl)} of 100 GB ({100 * dl / (100 * GB):.0f}% full), its own quota",
                            "Items": int(dl / 80000), "SizeMB": round(dl / MB, 1), "SizeGB": round(dl / GB, 2), "QuotaGB": 100,
                            "PercentOfQuota": round(100 * dl / (100 * GB), 1), "PercentOfMailbox": None, "Type": "Total"})
                if m.get("Archive") == "Active":
                    ab, ax = m.get("ArchTotal", 0), m.get("AutoExp")
                    aq = 1536 * GB if ax else 100 * GB
                    out.append({"Mailbox": u, "Folder": "(Archive)",
                                "Summary": (f"{_fmt(ab)} used, its own quota: auto-expanding up to 1.5 TB ({100 * ab / aq:.0f}% of 1.5 TB)" if ax
                                            else f"{_fmt(ab)} of {_fmt(aq)} ({100 * ab / aq:.0f}% full), its own quota; can grow to "
                                                 "1.5 TB once auto-expanding archiving is on"),
                                "Items": int(ab / 90000), "SizeMB": round(ab / MB, 1), "SizeGB": round(ab / GB, 2),
                                "QuotaGB": round(aq / GB), "PercentOfQuota": round(100 * ab / aq, 1), "PercentOfMailbox": None, "Type": "Total"})
                else:
                    out.append({"Mailbox": u, "Folder": "(Archive)", "Summary": "No archive (Advanced Fixes \u203a Turn the archive on or off)",
                                "Items": None, "SizeMB": None, "SizeGB": None, "QuotaGB": "", "PercentOfQuota": None,
                                "PercentOfMailbox": None, "Type": "Total"})
                for f_, n, mbv in (("/Inbox", 14200, 9800.4), ("/Sent Items", 8100, 5200.1), ("/Deleted Items", 3100, 2950.0),
                                   ("/Inbox/Invoices", 2200, 1800.7), ("/Archive", 900, 610.2), ("/Calendar", 1400, 220.9)):
                    p_ = round(100 * mbv * MB / tot, 1)
                    out.append({"Mailbox": u, "Folder": f_, "Summary": f"{_fmt(mbv * MB)} ({p_}% of the mailbox)", "Items": n, "SizeMB": mbv,
                                "SizeGB": round(mbv / 1024, 2), "QuotaGB": "", "PercentOfQuota": None, "PercentOfMailbox": p_,
                                "WithSubfoldersMB": mbv, "Type": "User Created"})
                if v.get("archfolders") and m.get("Archive") == "Active":
                    ab = m.get("ArchTotal", 0)
                    for f_, share in (("/Inbox", 0.46), ("/Sent Items", 0.27), ("/Deleted Items", 0.11), ("/Inbox/2019", 0.09)):
                        fb = ab * share
                        out.append({"Mailbox": u, "Folder": f"Archive: {f_}", "Summary": f"{_fmt(fb)} ({share * 100:.1f}% of the archive)",
                                    "Items": int(fb / 90000), "SizeMB": round(fb / MB, 1), "SizeGB": round(fb / GB, 2), "QuotaGB": "",
                                    "PercentOfQuota": None, "PercentOfMailbox": None, "WithSubfoldersMB": round(fb / MB, 1),
                                    "Type": "Archive User Created"})
            return ok(out)
        if tid == "junk_config":
            out = []
            for u in re.findall(r"'([\w.\-]+@[\w.\-]+)'", s):
                m = _find(u)
                if not m:
                    continue
                j = m["Junk"]
                out.append({"Mailbox": u, "JunkFilter": True, "SafeSenders": len(j["Safe"]), "Blocked": len(j["Blocked"]),
                            "SafeList": "; ".join(j["Safe"][:15]), "BlockedList": "; ".join(j["Blocked"][:15]), "ContactsTrusted": True})
            return ok(out)
        if tid == "access_who":
            m = _find(ids[0] if ids else "")
            if not m:
                return PSResult(False, "", ["Couldn't find object."], None)
            return ok([{"Dn": "CN=" + m["Smtp"], "Smtp": m["Smtp"], "Name": m["Name"]}])
        if tid == "access_groups":
            dn = re.search(r"Members -eq 'CN=([^']+)'", s)
            me = (dn.group(1) if dn else "").lower()
            return ok([{"Name": g["Name"], "Smtp": g["Email"], "Dn": "CN=" + g["Email"]} for g in st["grp"]
                       if g["Kind"] == "Mail-enabled security group" and g["Email"] and me in [x.lower() for x in g["Members"]]])
        if tid == "access_list":
            return ok([{"Smtp": m["Smtp"], "Name": m["Name"], "Type": m["Type"]} for m in mb])
        if tid == "access_sendas":
            tr = re.search(r"-Trustee '([^']+)'", s)
            p = (tr.group(1) if tr else "").lower()
            return ok([{"Mailbox": m["Smtp"]} for m in mb if any(k == "Send As" and w.lower() == p for k, w in m["Perms"])])
        if tid == "access_sob":
            dn = re.search(r"GrantSendOnBehalfTo -eq 'CN=([^']+)'", s)
            p = (dn.group(1) if dn else "").lower()
            return ok([{"Mailbox": m["Smtp"]} for m in mb if any(k == "Send on Behalf" and w.lower() == p for k, w in m["Perms"])])
        if tid == "access_fa":
            loops = re.findall(r"foreach \(\$__\w in @\(([^)]*)\)\)", s)
            batch = re.findall(r"'([^']+)'", loops[0]) if loops else []
            who_ = [x.lower() for x in re.findall(r"'([^']+)'", loops[1])] if len(loops) > 1 else []
            out = []
            for x in batch:
                m = _find(x)
                for k, w in (m["Perms"] if m else []):
                    if k == "Full Access" and w.lower() in who_:
                        out.append({"Mailbox": x, "User": w})
            return ok(out)
        if tid == "access_folders":
            loops = re.findall(r"foreach \(\$__\w in @\(([^)]*)\)\)", s)
            batch = re.findall(r"'([^']+)'", loops[0]) if loops else []
            who_ = re.findall(r"'([^']+)'", loops[-1]) if len(loops) > 2 else []
            out = []
            for x in batch:
                m = _find(x)
                for u in who_:
                    pm = _find(u)
                    for user, rights, flags in (m["Cal"] if m else []):
                        if user.lower() in (u.lower(), (pm["Name"] if pm else "").lower()) and rights != "None":
                            out.append({"Mailbox": x, "Folder": "Calendar", "User": u, "Rights": rights, "Flags": flags})
            return ok(out)
        if tid == "access_owned":
            dn = re.search(r"ManagedBy -eq 'CN=([^']+)'", s)
            me = (dn.group(1) if dn else "").lower()
            kinds = {"Distribution list": "MailUniversalDistributionGroup", "Mail-enabled security group": "MailUniversalSecurityGroup",
                     "Microsoft 365 group": "GroupMailbox"}
            return ok([{"Group": g["Email"], "Name": g["Name"], "Type": kinds[g["Kind"]]} for g in st["grp"]
                       if g["Email"] and g["Kind"] in kinds and me in [x.lower() for x in g["Owners"]]])
        if tid == "access_fwdto":
            dn = re.search(r"ForwardingAddress -eq 'CN=([^']+)'", s)
            me = (dn.group(1) if dn else "").lower()
            return ok([{"Mailbox": m["Smtp"], "KeepsCopy": m["FwdKeep"]} for m in mb if m["Fwd"] and m["Fwd"].lower() == me])
        if tid == "group_settings":
            if (v.get("gtype") or "").startswith("Microsoft 365"):
                return ok([{"Group": g["Name"], "Email": g["Email"], "Privacy": g["Privacy"], "OutsideMail": g["Outside"], "Hidden": g["Hidden"],
                            "Owners": "; ".join(g["Owners"]), "Members": len(g["Members"]), "Guests": 0}
                           for g in st["grp"] if g["Kind"] == "Microsoft 365 group"])
            return ok([{"Group": g["Name"], "Email": g["Email"],
                        "Type": "MailUniversalSecurityGroup" if "security" in g["Kind"] else "MailUniversalDistributionGroup",
                        "OutsideMail": g["Outside"], "Hidden": g["Hidden"], "Owners": "; ".join(g["Owners"]), "Join": g["Join"],
                        "Moderated": g["Moderated"]} for g in st["grp"] if g["Kind"] in ("Distribution list", "Mail-enabled security group")])
        if tid == "mobile_users":
            return PSResult(True, "", [], [m["Smtp"] for m in mb if _devices(m)])
        if tid == "mobile_stats":
            m = _find(ids[0] if ids else "")
            days = int(v.get("days") or 60)
            return ok([{"Device": d["Device"], "Model": d["Model"], "OS": d["OS"], "LastSync": d["LastSync"],
                        "Stale": d["LastSync"] == "Never" or _days_ago(d["LastSync"]) > days, "Identity": d["Identity"]}
                       for d in (_devices(m) if m else [])])
        if tid == "softdeleted":
            return ok([dict(x) for x in st["softdel"]])
        if tid == "remove_all_rules":
            m = _find(ids[0] if ids else "")
            if not m:
                return PSResult(False, "", ["Mailbox not found."], None)
            gone = _rules(m)
            m["Rules"] = []
            return ok([{"RulesRemoved": len(gone), "Names": ", ".join(r["Rule"] for r in gone)}])
        if tid == "restore_status":
            return ok([{"Request": "MailboxRestore", "Target": "ijones@contoso.com", "Status": "InProgress", "Percent": 42, "Items": 18230,
                        "Copied": "1.2 GB", "Failure": ""}])
        if tid == "restore_into":
            return ok([{"Source": v.get("source"), "Kind": "Soft-deleted"}])
        if tid == "cancel_meetings":
            if (v.get("mode") or "").startswith("Preview"):
                return ok([{"Meeting": f"VERBOSE: Would cancel “{t_}”" } for t_ in ("Weekly sales sync", "Q1 planning", "1:1 with Maya")])
            return ok()
        if tid == "primary_addr":
            return ok([{"Primary": v.get("new", "")}])
        if tid == "msg_limits":
            return ok([{"MaxSend": f"{v.get('send') or 35} MB", "MaxReceive": f"{v.get('receive') or 36} MB", "Recipients": v.get("recipients") or 500}])
        if tid in ("ext_tag", "smtp_auth_org", "popimap_default", "focused", "dkim", "outbound", "cal_sharing", "ip_allow") and \
                (v.get("action") or "").startswith("Show"):
            t = st["ten"]
            if tid == "dkim":
                return ok([{"Domain": d, "Enabled": on, "Status": "Valid" if on else "Disabled",
                            "Selector1": f"selector1-{d.replace('.', '-')}._domainkey.contoso.onmicrosoft.com",
                            "Selector2": f"selector2-{d.replace('.', '-')}._domainkey.contoso.onmicrosoft.com"} for d, on in t["dkim"].items()])
            return ok([{
                "ext_tag": {"Enabled": t["ext_tag"], "Exceptions": t["ext_tag_exceptions"]}, "smtp_auth_org": {"SmtpAuthTurnedOff": t["smtp_auth_off"]},
                "popimap_default": {"Plan": "ExchangeOnlineEnterprise", "POP": t["plan_pop"], "IMAP": t["plan_imap"]}, "focused": {"FocusedInbox": t["focused"]},
                "outbound": {"ExternalPerHour": t["out_ext"], "InternalPerHour": t["out_int"], "PerDay": t["out_day"], "WhenReached": t["out_when"],
                             "AutoForwarding": t["fwd_mode"]},
                "cal_sharing": {"Policy": "Default Sharing Policy", "Default": True, "Enabled": t["cal_sharing"],
                                "Domains": "Anonymous:CalendarSharingFreeBusyReviewer; *:CalendarSharingFreeBusySimple"},
                "ip_allow": {"AllowedIPs": ", ".join(t["ip_allow"]), "BlockedIPs": "", "SafeList": False}}[tid]])
        if tid == "dkim":
            return ok([{"Domain": v.get("domain"), "AddThisCNAME1": "selector1._domainkey -> selector1-x._domainkey.contoso.onmicrosoft.com",
                        "AddThisCNAME2": "selector2._domainkey -> selector2-x._domainkey.contoso.onmicrosoft.com"}])
        # SharePoint
        if tid == "s_odaccess":
            owner = ids[0] if ids else "user@contoso.com"
            url = "https://contoso-my.sharepoint.com/personal/" + re.sub(r"[^a-z0-9]", "_", owner.lower())
            return ok([{"OneDrive": url, "Link": url + "/_layouts/15/onedrive.aspx", "KeepDays": st["spo"]["odret"]}])
        if tid == "s_onedrives":
            return ok([{"Owner": m["Smtp"], "UsedGB": round(rnd.uniform(0.1, 60), 2), "QuotaGB": 1024.0, "LastChanged": "2026-11-2" + str(i % 9),
                        "Lock": "Unlock", "Url": "https://contoso-my.sharepoint.com/personal/" + m["Alias"] + "_contoso_com"} for i, m in enumerate(users)])
        if tid == "s_sites":
            return ok([{"Title": x["Title"], "Url": x["Url"], "Template": x["Template"], "UsedGB": x["UsedGB"], "Owner": "",
                        "Sharing": x["Sharing"], "LastChanged": "2026-11-30", "Lock": x["Lock"], "Teams": x["Template"].startswith("GROUP")}
                       for x in st["sites"]])
        if tid == "s_siteusers":
            site = DT.find_site(st, v.get("site"))
            if not site:
                return PSResult(False, "", ["Cannot get site " + str(v.get("site")) + "."], None)
            return ok([{"Name": n, "Login": l, "SiteAdmin": a, "Groups": g, "Site": v.get("site")} for n, l, a, g in site["Users"]])
        if tid == "s_deleted":
            return ok([dict(x) for x in st["delsites"]])
        if tid == "s_overview":
            sp = st["spo"]
            return ok([{"Setting": k, "Value": val} for k, val in (("Storage used (all sites)", f"{sum(x['UsedGB'] for x in st['sites']):.1f} GB"),
                                                                   ("Storage available (tenant)", "1,310 GB"),
                                                                   ("SharePoint sites", len(st["sites"])), ("OneDrives", len(users)),
                                                                   ("External sharing (SharePoint)", sp["sharing"]),
                                                                   ("External sharing (OneDrive)", sp["od_sharing"]),
                                                                   ("Default sharing link", "Internal"), ("Keep a deleted user's OneDrive (days)", sp["odret"]),
                                                                   ("Default OneDrive size", "1024 GB"))])
        if tid == "s_odret" and (v.get("action") or "").startswith("Show"):
            return ok([{"KeepDeletedUsersOneDriveDays": st["spo"]["odret"]}])
        if tid == "s_tsharing" and (v.get("action") or "").startswith("Show"):
            return ok([{"SharePoint": st["spo"]["sharing"], "OneDrive": st["spo"]["od_sharing"], "DefaultLink": "Internal",
                        "AnyoneLinkExpiresDays": 30}])
        # ---------------- 1.4.0: diagnoses, Microsoft 365 groups, password expiration
        if tid == "e_whysignin":
            out = []
            tm = re.search(r"foreach \(\$__x in @\(([^)]*)\)", s)
            for u in re.findall(r"'([^']+)'", tm.group(1) if tm else "") or ["?"]:
                m = _find(u)
                R = lambda c, st, d, f="": out.append({"User": u, "Check": c, "Status": st, "Details": d, "Fix": f})
                if not m:
                    R("Account exists", "Problem", "No user with that sign-in name", "Check the spelling, or Entra ID \u203a Deleted users")
                    continue
                blocked = m["Blocked"]
                R("Account exists", "OK", f"{m['Name']} (Member)")
                R("Sign-in allowed", "Problem" if blocked else "OK", "Sign-in is BLOCKED for this account" if blocked else "Sign-in is not blocked",
                  "Entra ID \u203a Block or allow sign-in \u203a Allow sign-in" if blocked else "")
                R("License", "OK", "SPB")
                R("Password", "Info", "Changed 2026-10-02 (63 days ago)", "Entra ID \u203a Reset password (if they forgot it)")
                R("MFA methods", "OK", "microsoftAuthenticator, phone")
                if m["Alias"] == "bcarter" or m["Name"].startswith("Wes"):
                    R("Recent sign-ins (3 days)", "Problem", "6 of 9 failed. Last failure 2026-12-04 08:12 from 203.0.113.40, Outlook: "
                      "50126: Invalid username or password. Wrong password or locked out (smart lockout clears by itself after a few minutes).",
                      "Entra ID \u203a Sign-in log (paste the error code into Home to look it up)")
                else:
                    R("Recent sign-ins (3 days)", "OK", "14 sign-in(s), all succeeded")
            return ok(out)
        if tid == "mail_why":
            out = []
            tm = re.search(r"foreach \(\$__x in @\(([^)]*)\)", s)
            for u in re.findall(r"'([^']+@[^']+)'", tm.group(1) if tm else "")[:1]:
                m = _find(u)
                R = lambda c, st, d, f="": out.append({"User": u, "Check": c, "Status": st, "Details": d, "Fix": f})
                if not m:
                    R("Mailbox exists", "Problem", "No mailbox found", "Check the address (Checks \u203a Who uses this email address?)")
                    continue
                R("Mailbox exists", "OK", f"{m['Name']} ({m['Type']})")
                pct = 100 * m["Total"] / (100 * GB)
                R("Mailbox space", "Problem" if pct >= 90 else "OK", f"{m['Total'] / GB:.1f} GB of 100 GB ({pct:.0f}%)" if pct < 100 else
                  f"FULL: {m['Total'] / GB:.1f} GB of 100 GB. It can't receive email until space is freed",
                  "Checks \u203a Mailbox folder sizes; Advanced Fixes \u203a Archive Fix" if pct >= 90 else "")
                R("Forwarding", "Problem" if m["Fwd"] and not m["FwdKeep"] else "Info" if m["Fwd"] else "OK",
                  (f"All mail is forwarded to {m['Fwd']} and NOT kept in this mailbox" if not m["FwdKeep"] else
                   f"Mail is forwarded to {m['Fwd']} (a copy is kept here)") if m["Fwd"] else "No forwarding",
                  "Everyday Changes \u203a Mail forwarding" if m["Fwd"] else "")
                R("Who may send to it", "OK", "Accepts mail from anyone")
                bad = [r for r in _rules(m) if r["Enabled"] and (r["Target"] or "Delete" in r["Actions"] or "Move" in r["Actions"])]
                if bad:
                    R("Inbox rules", "Problem", f"{len(bad)} rule(s) move, delete or forward mail: " + ", ".join(f"'{r['Rule']}' ({r['Actions']})" for r in bad),
                      "Checks \u203a Forwarding & inbox rules (or Advanced Fixes \u203a Remove all inbox rules)")
                else:
                    R("Inbox rules", "OK", "No rules that move, delete or forward mail")
                snd = v.get("sender") or ""
                blk = [x.lower() for x in m["Junk"]["Blocked"]]
                hit = snd and (snd.lower() in blk or snd.lower().split("@")[-1] in blk)
                R("Their blocked senders", "Problem" if hit else "OK",
                  f"{snd} is on their blocked senders list" if hit else f"{len(blk)} blocked sender(s)" + (f"; {snd} isn't one of them" if snd else ""),
                  "Everyday Changes \u203a Safe & blocked senders \u203a Remove" if hit else "")
                if snd:
                    R("Quarantine", "Problem", f"1 message(s) quarantined in the last {v.get('days') or 2} day(s), e.g. 'Invoice 4471' from {snd}",
                      "Checks \u203a Email quarantine (release, and allow the sender)")
                    R("Message trace", "Problem", "3 message(s) in the last 2 day(s): 2 Delivered, 1 Quarantined",
                      "Checks \u203a Message trace (open the failed ones for the reason)")
                else:
                    R("Quarantine", "OK", "Nothing quarantined in the last 2 day(s)")
                    R("Message trace", "OK", "48 message(s) in the last 2 day(s): 48 Delivered")
            return ok(out)
        if tid == "m365_create":
            nm = v.get("name") or "New group"
            addr = v.get("address") or ("".join(c for c in nm if c.isalnum()).lower() + "@contoso.com")
            return ok([{"Group": nm, "Email": addr}])
        if tid == "m365_delete":
            return ok(None)
        if tid == "svc_health":
            from datetime import datetime as _dt, timedelta as _td
            now = _dt.now().astimezone()
            iso = lambda h: (now - _td(hours=h)).isoformat(timespec="seconds")
            svc = [("Exchange Online", "serviceDegradation"), ("Microsoft Entra", "serviceOperational"),
                   ("SharePoint Online", "serviceOperational"), ("OneDrive for Business", "serviceOperational"),
                   ("Microsoft Teams", "serviceInterruption"), ("Microsoft 365 suite", "serviceOperational"),
                   ("Microsoft Purview", "serviceOperational"), ("Microsoft Defender for Office 365", "serviceOperational"),
                   ("Microsoft Intune", "serviceOperational"), ("Power BI", "serviceOperational"),
                   ("Microsoft Forms", "serviceOperational"), ("Planner", "investigating")]
            rows = [{"Kind": "service", "Id": n.replace(" ", ""), "Service": n, "Status": st} for n, st in svc]
            rows += [
                {"Kind": "issue", "Id": "EX951204", "Title": "Some users may see delays receiving email from external senders",
                 "Service": "Exchange Online", "Classification": "advisory", "Status": "serviceDegradation",
                 "Feature": "E-Mail and calendar access", "Start": iso(5), "Updated": iso(1),
                 "Impact": "Users may see delays of up to 30 minutes for email sent from outside the organization.",
                 "Latest": "Current status: We've identified a recent change to a mail routing component that is causing "
                           "messages to queue. We're reverting the change and monitoring the queues as they drain.\n\n"
                           "Scope of impact: Some users served by the affected infrastructure.\n\n"
                           "Next update by: " + (now + _td(hours=2)).strftime("%A, %B %d, %Y at %I:%M %p"),
                 "LatestWhen": iso(1)},
                {"Kind": "issue", "Id": "TM951377", "Title": "Users may be unable to join Teams meetings from the desktop client",
                 "Service": "Microsoft Teams", "Classification": "incident", "Status": "serviceInterruption",
                 "Feature": "Teams Components", "Start": iso(2), "Updated": iso(0.3),
                 "Impact": "Users may be unable to join meetings from the Teams desktop client.",
                 "Latest": "Current status: We're investigating reports that users can't join meetings. As a workaround, "
                           "users can join from Teams on the web or the mobile app.",
                 "LatestWhen": iso(0.3)},
                {"Kind": "issue", "Id": "PL950881", "Title": "Some users may see an error when opening plans",
                 "Service": "Planner", "Classification": "advisory", "Status": "investigating",
                 "Feature": "Planner", "Start": iso(30), "Updated": iso(6),
                 "Impact": "Users may see an error when opening some plans.", "Latest": "", "LatestWhen": ""},
            ]
            return PSResult(True, f"{len(svc)} services, 3 open issues", [], rows)
        # ---------------- 1.6.0: Groups, Teams, M365 Admin Center, detail windows
        gkind = {"Mail-enabled security group": "Mail-enabled security"}
        if tid == "e_groups":
            want, q_ = v.get("kind") or "All groups", (v.get("search") or "").lower()
            out = []
            for g in st["grp"]:
                kind = gkind.get(g["Kind"], g["Kind"])
                ok_ = {"Microsoft 365 groups": kind == "Microsoft 365 group", "Teams": bool(g.get("Team")),
                       "Security groups": kind == "Security group", "Mail-enabled security groups": kind == "Mail-enabled security",
                       "Distribution lists": kind == "Distribution list"}.get(want, True)
                if not ok_ or (q_ and q_ not in (g["Name"] + g["Email"]).lower()):
                    continue
                out.append({"Group": g["Name"], "Email": g["Email"], "Kind": kind, "Team": bool(g.get("Team")), "Dynamic": False,
                            "Privacy": g["Privacy"], "Members": len(g["Members"]), "Owners": len(g["Owners"]), "Created": g["Created"],
                            "Synced": False, "Description": g["Description"], "Id": DT.group_id(g)})
            return ok(out)
        if tid in ("t_teams", "t_ownerless"):
            return ok([{"Team": g["Name"], "Email": g["Email"], "Privacy": g["Privacy"], "Owners": len(g["Owners"]),
                        "Members": len(g["Members"]), "Guests": len(g.get("Guests") or []), "Archived": bool(g.get("Archived")),
                        "Created": g["Created"], "Description": g["Description"], "Id": DT.group_id(g)}
                       for g in st["grp"] if g.get("Team") and (tid == "t_teams" or not g["Owners"])])

        def _team(name):
            g = DT.find_group(st, name)
            if not g or not g.get("Team"):
                return None, PSResult(False, "", [f"No team called '{name}'. Teams Admin Center > All teams lists them."], None)
            return g, None
        if tid == "t_members":
            g, err = _team(v.get("team"))
            if err:
                return err
            out = []
            for a in dict.fromkeys(g["Owners"] + g["Members"]):
                m = _find(a)
                out.append({"Name": m["Name"] if m else a, "Email": a, "Role": "Owner" if a in g["Owners"] else "Member",
                            "Team": g["Name"], "TeamId": DT.group_id(g), "MembershipId": "m-" + (m["Alias"] if m else a.split("@")[0]),
                            "UserId": "u-" + (m["Alias"] if m else "")})
            return ok(out)
        if tid == "t_addmember":
            g, err = _team(v.get("team"))
            if err:
                return err
            u = _find(ids[0] if ids else "")
            if not u:
                return PSResult(False, "", ["User not found."], None)
            if (v.get("action") or "Add") == "Add":
                if u["Smtp"] not in g["Members"]:
                    g["Members"].append(u["Smtp"])
                if (v.get("role") or "Member") == "Owner" and u["Smtp"] not in g["Owners"]:
                    g["Owners"].append(u["Smtp"])
                res = "Added as " + (v.get("role") or "Member").lower()
            else:
                was = u["Smtp"] in g["Members"] + g["Owners"]
                g["Members"] = [x for x in g["Members"] if x != u["Smtp"]]
                g["Owners"] = [x for x in g["Owners"] if x != u["Smtp"]]
                res = "Removed" if was else "Not a member: nothing to remove"
            return ok([{"User": u["Smtp"], "Team": g["Name"], "Result": res}])
        if tid == "t_channels":
            g, err = _team(v.get("team"))
            if err:
                return err
            return ok([{"Channel": c[0], "Type": c[1], "Description": c[2], "Created": g["Created"],
                        "Email": f"{c[0].lower()}.{g['Email']}" if c[1] == "standard" else "", "Team": g["Name"]} for c in g.get("Channels") or []])
        if tid == "t_userteams":
            u = _find(ids[0] if ids else "")
            mine = [g for g in st["grp"] if g.get("Team") and u and u["Smtp"] in g["Members"] + g["Owners"]]
            if not mine:
                return ok([{"Person": ids[0] if ids else "", "Team": "(not in any team)", "Description": "", "Archived": False, "TeamId": ""}])
            return ok([{"Person": u["Smtp"], "Team": g["Name"], "Description": g["Description"], "Archived": bool(g.get("Archived")),
                        "TeamId": DT.group_id(g)} for g in mine])
        if tid == "t_archive":
            arch = (v.get("action") or "Archive") == "Archive"
            out = []
            for n in [x.strip() for x in (v.get("teams") or "").splitlines() if x.strip()]:
                g, err = _team(n)
                if err:
                    out.append({"Team": n, "Result": "Error: " + err.errors[0]})
                    continue
                g["Archived"] = arch
                out.append({"Team": g["Name"], "Result": "Archiving (takes a minute)" if arch else "Restoring (takes a minute)"})
            return ok(out)
        if tid == "t_create":
            name = (v.get("name") or "").strip()
            own = re.search(r"Get-XdUser '([^']+)'", s)
            u = _find(own.group(1)) if own else None
            if DT.find_group(st, name):
                return PSResult(False, "", [f"A group called '{name}' already exists."], None)
            st["grp"].append({"Name": name, "Email": re.sub(r"\W", "", name).lower() + "@contoso.com", "Kind": "Microsoft 365 group",
                              "Members": [u["Smtp"]] if u else [], "Owners": [u["Smtp"]] if u else [], "Aliases": [],
                              "Privacy": v.get("privacy") or "Private", "Outside": False, "Hidden": False, "Join": "Closed",
                              "Moderated": False, "Created": DT.today(), "Description": v.get("description") or "", "Team": True,
                              "Archived": False, "Channels": [list(DT.TEAM_CHANNELS[0])], "Guests": []})
            return ok([{"Team": name, "Owner": u["Smtp"] if u else "", "Privacy": (v.get("privacy") or "Private").lower(),
                        "Result": "Requested: the team appears within a minute or two"}])
        if tid == "m_contacts":
            q_ = (v.get("search") or "").lower()
            return ok([{"Name": c_["Name"], "Email": c_["Email"], "Hidden": c_["Hidden"], "Created": "2025-02-11", "Identity": c_["Name"]}
                       for c_ in st["contacts"] if not q_ or q_ in (c_["Name"] + c_["Email"]).lower()])
        if tid == "m_domains":
            return ok([{"Domain": d[0], "Default": d[1], "Initial": d[2], "Verified": d[3], "Type": "Managed",
                        "Services": "Email, OfficeCommunicationsOnline" if d[3] else "", "Admin": True} for d in st["domains"]])
        if tid == "dir_user":
            m = _find(v.get("user") or "")
            if not m:
                return PSResult(False, "", ["Resource '" + str(v.get("user")) + "' does not exist."], None)
            mgr = _managers([x for x in mb if x["Type"] == "UserMailbox"]).get(m["Smtp"], "")
            groups = [g["Name"] for g in st["grp"] if m["Smtp"] in g["Members"]]
            roles = ["Global Administrator"] if m["Alias"] == "ijones" else []
            meths = ["Password"] + (["Authenticator app", "Phone"] if m["Smtp"] not in st["mfa_fail"] else [])
            return ok([{"Id": "u-" + m["Alias"], "Name": m["Name"], "Upn": m["Upn"], "Mail": m["Smtp"],
                        "Type": "Member", "Enabled": not m["Blocked"], "Synced": False, "Created": m["Created"] + "T10:00:00Z",
                        "Title": m["Title"], "Department": m["Dept"], "Office": m["Office"], "Mobile": m["MobilePhone"],
                        "Phone": m["Phone"], "Company": m["Company"], "Location": "US", "EmployeeId": m["EmployeeId"],
                        "Manager": mgr, "PasswordChanged": m["PwdChanged"] + "T09:00:00Z",
                        "LastSignIn": (m["LastLogon"] or "") and m["LastLogon"] + "Z", "LastNonInteractive": (m["LastLogon"] or "") and m["LastLogon"] + "Z",
                        "SignInKnown": True, "Licenses": [{"SPB": "Microsoft 365 Business Premium"}.get(x, x) for x in lic.get(m["Smtp"], [])],
                        "Groups": groups, "Roles": roles, "Methods": meths, "Aliases": m["Aliases"]}])
        if tid == "dir_group":
            g = DT.find_group(st, v.get("group") or "")
            if not g:
                return PSResult(False, "", ["Resource '" + str(v.get("group")) + "' does not exist."], None)

            def person(a, role):
                m = _find(a)
                return {"Name": m["Name"] if m else a, "Email": a, "Role": role, "Type": "User", "Id": "u-" + (m["Alias"] if m else a.split("@")[0])}
            return ok([{"Id": DT.group_id(g), "Name": g["Name"], "Email": g["Email"], "Kind": gkind.get(g["Kind"], g["Kind"]),
                        "Team": bool(g.get("Team")), "Dynamic": False, "Rule": "", "Synced": False, "Privacy": g["Privacy"],
                        "Created": g["Created"] + "T10:00:00Z", "Description": g["Description"],
                        "People": [person(a, "Owner") for a in g["Owners"]] + [person(a, "Member") for a in g["Members"]]}])
        if tid == "e_deletedgroups":
            return ok([{"Group": g["Group"], "Email": g["Email"], "Kind": g["Kind"], "Deleted": g["Deleted"],
                        "DaysLeft": max(0, 30 - _days_ago(g["Deleted"])), "Id": g["Id"]} for g in st["delgrp"]])
        if tid == "e_pwdexpire":
            return ok([{"PasswordExpires": "Never" if (v.get("action") or "").startswith("Never") else "Yes (tenant policy)"}])
        if tid == "cloud_check":
            return ok([{"Status": "Completed", "Detail": "Finished in Microsoft 365"}])
        # ---------------- 1.4.0: Reports
        if tid.startswith("r_"):
            return ok(self._report(tid, v, mb, users, shared, lic, rnd))
        if tid == "domain_health":
            rows = [
                {"Domain": "contoso.com", "Default": True, "MX": "contoso-com.mail.protection.outlook.com",
                 "SPF": "v=spf1 include:spf.protection.outlook.com -all", "DMARC": "v=DMARC1; p=quarantine; rua=mailto:dmarc@contoso.com",
                 "DKIM": "On" if st["ten"]["dkim"].get("contoso.com") else "Off", "Result": "OK", "To fix": ""},
                {"Domain": "contoso.net", "Default": False, "MX": "contoso-net.mail.protection.outlook.com",
                 "SPF": "v=spf1 include:spf.protection.outlook.com include:sendgrid.net ~all", "DMARC": "v=DMARC1; p=none",
                 "DKIM": "On" if st["ten"]["dkim"].get("contoso.net") else "Off", "Result": "Problem",
                 "To fix": "DMARC is p=none (monitoring only); move to quarantine or reject when reports look clean; "
                           "DKIM signing is off (Tenant-wide > DKIM signing)"},
                {"Domain": "fabrikam-shop.com", "Default": False, "MX": "mx1.mailfilter.example.net",
                 "SPF": "", "DMARC": "", "DKIM": "Not set up", "Result": "Problem",
                 "To fix": "MX does not point to Exchange Online (fine only if mail goes through a filtering service first); "
                           "No SPF record (add: v=spf1 include:spf.protection.outlook.com -all); No DMARC record (start with: "
                           "v=DMARC1; p=none; rua=mailto:you@fabrikam-shop.com); DKIM signing is not set up (Tenant-wide > DKIM signing)"},
                {"Domain": "contoso.onmicrosoft.com", "Default": False, "MX": "Managed by Microsoft",
                 "SPF": "Managed by Microsoft", "DMARC": "", "DKIM": "", "Result": "OK", "To fix": ""},
            ]
            order = ["Domain", "Result", "To fix", "DKIM", "MX", "SPF", "DMARC", "Default"]
            rows = [{k: r[k] for k in order} for r in rows]
            only = (v.get("domain") or "").strip().lower()
            return ok([r for r in rows if only in r["Domain"]])
        if tid == "who_uses":
            kinds = {"UserMailbox": "User mailbox", "SharedMailbox": "Shared mailbox"}
            recips = [(m["Name"], kinds.get(m["Type"], m["Type"]), m["Smtp"], [m["Smtp"]] + list(m["Aliases"]), "Active", "")
                      for m in _state["mbx"]]
            gk = {"Distribution list": "Distribution group"}
            recips += [(g["Name"], gk.get(g["Kind"], g["Kind"]), g["Email"], [g["Email"]] + g["Aliases"], "Active", "")
                       for g in st["grp"] if g["Email"]]
            recips += [(r["Room"], r["Type"] + " mailbox", r["Email"], [r["Email"]], "Active", "") for r in st["rooms"]]
            recips += [(c_["Name"], "Contact", c_["Email"], [c_["Email"]], "Active", "") for c_ in st["contacts"]]
            recips += [(d["Name"], "User mailbox", d["Mailbox"], [d["Mailbox"], d["Mailbox"].replace("tparker", "tom.parker"), "info@contoso.com"],
                        "Deleted mailbox", "Soft-deleted: it still holds its addresses until it is purged (about 30 days) or restored.")
                       for d in st["softdel"]]
            terms = [t.strip().replace("SMTP:", "").replace("smtp:", "") for t in
                     (v.get("addresses") or v.get("address") or "").replace(",", "\n").replace(";", "\n").splitlines() if t.strip()]
            contains = (v.get("match") or "").startswith("Contains")
            rows = []
            for t in terms:
                tl = t.lower()
                hits = 0
                for name, kind, primary, addrs, status, note in recips:
                    if status != "Active" and not v.get("deleted", True):
                        continue
                    match = [a for a in addrs if (tl in a.lower() if contains else
                                                  a.lower() == tl if "@" in tl else a.lower().startswith(tl + "@"))]
                    if match:
                        hits += 1
                        rows.append({"Searched": t, "In use": "Yes", "Name": name, "Type": kind,
                                     "Matching address": ", ".join(match),
                                     "Used as": "Primary address" if primary.lower() in [x.lower() for x in match] else "Alias",
                                     "Primary address": primary, "Status": status, "Notes": note})
                if not hits:
                    rows.append({"Searched": t, "In use": "No", "Name": "", "Type": "", "Matching address": "", "Used as": "",
                                 "Primary address": "", "Status": "",
                                 "Notes": "No address contains this text." if contains else
                                 "Not used by anything in Exchange Online." if "@" in t else
                                 "No address starts with this name, on any domain."})
            return ok(rows)
        if tid == "alias":
            m = _find(ids[0] if ids else "")
            if not m:
                return PSResult(False, "", [f"The operation couldn't be performed because object '{ids[0] if ids else ''}' couldn't be found."], None)
            act = v.get("action") or "Show"
            new = [a.strip() for a in (v.get("addresses") or "").replace(",", "\n").splitlines() if a.strip()]
            if act == "Add":
                m["Aliases"] += [a for a in new if a not in m["Aliases"]]
            elif act == "Remove":
                m["Aliases"] = [a for a in m["Aliases"] if a not in new]
            rows = [{"Address": m["Smtp"], "Kind": "Primary (reply-to)", "Domain": m["Smtp"].split("@")[1]}]
            rows += [{"Address": a, "Kind": "Alias", "Domain": a.split("@")[1]} for a in m["Aliases"]]
            rows.append({"Address": f"/o=ExchangeLabs/ou=Exchange Administrative Group/cn=Recipients/cn={m['Alias']}", "Kind": "X500 (system)", "Domain": ""})
            return ok(rows)
        if tid == "s_sitegroup":
            return ok([{"Group": f"Site {v.get('role', 'Members')}"}])
        if tid == "cal_set" and "existing permission" in s and rnd.random() < 0:
            pass
        return ok()
