"""SharePoint & OneDrive section (SharePoint Online Management Shell, Windows PowerShell 5.1).

The most common job is giving a manager access to a leaver's OneDrive: the
Workbench finds the OneDrive address, makes the manager a site collection admin
and shows the link to open.
"""

from .exo import q
from .psworker import PSError
from .tools_catalog import T, B, F, tag

SPO = "spo"

SHARING = ["Only people in the organization", "Existing guests only", "New and existing guests",
           "Anyone (including anonymous links)"]
SHARING_PS = {SHARING[0]: "Disabled", SHARING[1]: "ExistingExternalUserSharingOnly", SHARING[2]: "ExternalUserSharingOnly",
              SHARING[3]: "ExternalUserAndGuestSharing"}

FIND_ONEDRIVE = r"""function Get-XdOneDrive([string]$Upn) {
  $s = @(Get-SPOSite -IncludePersonalSite $true -Limit All -Filter "Owner -eq '$Upn'" -ErrorAction SilentlyContinue | Where-Object { $_.Url -like '*-my.sharepoint.com/personal/*' }) | Select-Object -First 1
  if ($s) { return "$($s.Url)" }
  $t = (Get-SPOTenant).RootSiteUrl
  if (-not $t) { $t = ((Get-SPOSite -Limit 1).Url -replace '^(https://[^/]+).*$', '$1') }
  $my = $t -replace '\.sharepoint\.com.*$', '-my.sharepoint.com'
  $guess = "$my/personal/" + ($Upn.ToLower() -replace '[^a-z0-9]', '_')
  try { Get-SPOSite -Identity $guess -ErrorAction Stop | Out-Null; return $guess } catch { throw "No OneDrive found for $Upn (it's only created the first time they open OneDrive)." }
}
"""


def _gb(expr):
    return f"[math]::Round(([double]({expr})) / 1024, 2)"


def _onedrive_access(ctx, v, targets, emit):
    """Find each person's OneDrive, then: make someone a site collection admin of it (Give access), take that away
    (Remove access), or just look up the link (Get the link only). Blank "person" means you, the signed-in admin."""
    from .workflows import require_spo
    require_spo(ctx)
    action = v.get("action") or "Give access"
    link_only = action.startswith("Get the link")
    give = action == "Give access"
    who = (v.get("grantee") or "").strip()
    if not who and not link_only:
        who = ((ctx.profile or {}).get("admin_upn") or "").strip()
        if not who:
            raise PSError("Enter who gets access (for example the manager's sign-in name), or add your admin "
                          "sign-in name to the account in Accounts & Connect.")
        ctx.log(f"No person entered: using you ({who}).")
    for owner in targets:
        ctx.check()
        change = "" if link_only else T(r"""Set-SPOUser -Site $__url -LoginName __WHO__ -IsSiteCollectionAdmin __ADMIN__ -ErrorAction Stop | Out-Null
""", WHO=q(who), ADMIN=B(give))
        script = tag("s_odaccess", v) + FIND_ONEDRIVE + T(r"""$__url = Get-XdOneDrive __OWNER__
__CHANGE__$__days = $(try { (Get-SPOTenant).OrphanedPersonalSitesRetentionPeriod } catch { '' })
[pscustomobject]@{ OneDrive = $__url; Link = "$__url/_layouts/15/onedrive.aspx"; KeepDays = $__days }""",
                                                          OWNER=q(owner), CHANGE=change)
        disp = (f"Get-SPOSite -IncludePersonalSite $true -Filter \"Owner -eq '{owner}'\""
                + ("" if link_only else f" ; Set-SPOUser -Site <OneDrive of {owner}> -LoginName {who} -IsSiteCollectionAdmin ${str(give).lower()}"))
        res = ctx.run(ctx.spo, (script, disp), json_out=True, strict=True, kb_op="onedrive")
        d = res.first() or {}
        note = ("Only site admins of this OneDrive can open it: use Give access to add yourself or the manager."
                if link_only else
                f"{who} is now a site collection admin and can open the link." if give else
                f"{who} is no longer a site collection admin of this OneDrive.")
        emit({"OneDriveOf": owner, "Person": "" if link_only else who,
              "Action": "Link only" if link_only else ("Access given" if give else "Access removed"),
              "Link": d.get("Link", ""), "Site": d.get("OneDrive", ""), "Note": note if res.ok else "",
              "Result": "Done" if res.ok else "Error: " + (res.errors[0] if res.errors else "?")})
        days = d.get("KeepDays")
        if res.ok and days not in (None, ""):
            ctx.log(f"A deleted user's OneDrive is kept for {days} days before it's deleted (SharePoint & OneDrive "
                    "\u203a Keep deleted users' OneDrive changes this).")
    if not link_only and give:
        ctx.log(f"Right-click a row \u203a Open or Copy link to send it to {who}. They can open it and copy the files "
                "to their own OneDrive or a SharePoint site.", "ok")
    elif link_only:
        ctx.log("Right-click a row \u203a Open or Copy link.", "ok")


def _onedrives(v, targets):
    s = tag("s_onedrives", v) + T(r"""Get-SPOSite -IncludePersonalSite $true -Limit All -Filter "Url -like '-my.sharepoint.com/personal/'" | ForEach-Object {
  [pscustomobject]@{ Owner = "$($_.Owner)"; UsedGB = __USED__; QuotaGB = __QUOTA__
    LastChanged = $(try { ([datetime]$_.LastContentModifiedDate).ToString('yyyy-MM-dd') } catch { '' }); Lock = "$($_.LockState)"; Url = "$($_.Url)" } }""",
                                  USED=_gb("$_.StorageUsageCurrent"), QUOTA=_gb("$_.StorageQuota"))
    return s, "Get-SPOSite -IncludePersonalSite $true -Limit All -Filter \"Url -like '-my.sharepoint.com/personal/'\""


def _sites(v, targets):
    s = tag("s_sites", v) + T(r"""Get-SPOSite -Limit All | Where-Object { __ALL__ -or $_.Template -notlike 'SRCHCEN*' -and $_.Template -notlike 'SPSMSITEHOST*' -and $_.Template -notlike 'APPCATALOG*' -and $_.Template -notlike 'REDIRECTSITE*' } | ForEach-Object {
  [pscustomobject]@{ Title = "$($_.Title)"; Url = "$($_.Url)"; Template = "$($_.Template)"; UsedGB = __USED__
    Owner = "$($_.Owner)"; Sharing = "$($_.SharingCapability)"; LastChanged = $(try { ([datetime]$_.LastContentModifiedDate).ToString('yyyy-MM-dd') } catch { '' })
    Lock = "$($_.LockState)"; Teams = [bool]$_.IsTeamsConnected } }""", ALL=B(v.get("all")), USED=_gb("$_.StorageUsageCurrent"))
    return s, "Get-SPOSite -Limit All"


def _site_users(v, targets):
    url = (v.get("site") or "").strip()
    s = tag("s_siteusers", v) + T(r"""Get-SPOUser -Site __URL__ -Limit All -ErrorAction Stop | Where-Object { $_.LoginName -notlike 'SHAREPOINT\*' -and $_.LoginName -notlike 'c:0(.s|true*' -and $_.LoginName -notlike 'NT Service*' } | ForEach-Object {
  [pscustomobject]@{ Name = "$($_.DisplayName)"; Login = "$($_.LoginName)"; SiteAdmin = [bool]$_.IsSiteAdmin; Groups = (@($_.Groups) -join ', '); Site = __URL__ } }""", URL=q(url))
    return s, f"Get-SPOUser -Site {url} -Limit All"


def _site_admin(t, v):
    add = v.get("action", "Add") == "Add"
    url = (v.get("site") or "").strip()
    return (tag("s_siteadmin", v) + f"Set-SPOUser -Site {q(url)} -LoginName {q(t)} -IsSiteCollectionAdmin {B(add)} -ErrorAction Stop | Out-Null",
            f"Set-SPOUser -Site {url} -LoginName {t} -IsSiteCollectionAdmin ${str(add).lower()}")


def _site_group(t, v):
    url = (v.get("site") or "").strip()
    role = v.get("role") or "Members"
    add = v.get("action", "Add") == "Add"
    s = tag("s_sitegroup", v) + T(r"""$__g = @(Get-SPOSiteGroup -Site __URL__ -ErrorAction Stop | Where-Object { $_.Title -like '* __ROLE__' -or $_.Title -eq '__ROLE__' }) | Select-Object -First 1
if (-not $__g) { throw "This site has no __ROLE__ group. Its groups are: " + ((Get-SPOSiteGroup -Site __URL__).Title -join ', ') }
if (__ADD__) { Add-SPOUser -Site __URL__ -LoginName __USER__ -Group $__g.Title -ErrorAction Stop | Out-Null } else { Remove-SPOUser -Site __URL__ -LoginName __USER__ -Group $__g.Title -ErrorAction Stop | Out-Null }
[pscustomobject]@{ Group = "$($__g.Title)" }""", URL=q(url), ROLE=role, ADD=B(add), USER=q(t))
    return s, (f"{'Add' if add else 'Remove'}-SPOUser -Site {url} -LoginName {t} -Group \"<site> {role}\"")


def _site_sharing(t, v):
    cap = SHARING_PS[v.get("sharing") or SHARING[0]]
    return (tag("s_sharing", v) + f"Set-SPOSite -Identity {q(t)} -SharingCapability {cap} -ErrorAction Stop",
            f"Set-SPOSite -Identity {t} -SharingCapability {cap}")


def _site_lock(t, v):
    st = {"Unlock": "Unlock", "Read-only": "ReadOnly", "No access": "NoAccess"}[v.get("state") or "Unlock"]
    return (tag("s_lock", v) + f"Set-SPOSite -Identity {q(t)} -LockState {st} -ErrorAction Stop",
            f"Set-SPOSite -Identity {t} -LockState {st}")


def _site_quota(t, v):
    gb = max(1, int(float(v.get("gb") or 25)))
    return (tag("s_quota", v) + f"Set-SPOSite -Identity {q(t)} -StorageQuota {gb * 1024} -ErrorAction Stop",
            f"Set-SPOSite -Identity {t} -StorageQuota {gb * 1024}   # {gb} GB")


def _deleted_sites(v, targets):
    s = tag("s_deleted", v) + r"""@(Get-SPODeletedSite -Limit All -ErrorAction SilentlyContinue) + @(Get-SPODeletedSite -IncludeOnlyPersonalSite -Limit All -ErrorAction SilentlyContinue) | Where-Object { $_ } | ForEach-Object {
  [pscustomobject]@{ Url = "$($_.Url)"; Deleted = $(try { ([datetime]$_.DeletionTime).ToString('yyyy-MM-dd') } catch { '' }); DaysLeft = $_.DaysRemaining
    OneDrive = ("$($_.Url)" -like '*-my.sharepoint.com/*') } }"""
    return s, "Get-SPODeletedSite -Limit All ; Get-SPODeletedSite -IncludeOnlyPersonalSite -Limit All"


def _ra_restore_site(r):
    return r.get("Url") and (f"Restore-SPODeletedSite -Identity {q(r['Url'])} -ErrorAction Stop", f"Restore-SPODeletedSite -Identity {r['Url']}")


def _ra_remove_site_user(r):
    if not r.get("Login") or not r.get("Site"):
        return None
    return (f"Remove-SPOUser -Site {q(r['Site'])} -LoginName {q(r['Login'])} -ErrorAction Stop",
            f"Remove-SPOUser -Site {r['Site']} -LoginName {r['Login']}")


def _od_retention(v, targets):
    if v.get("action", "").startswith("Show"):
        return (tag("s_odret", v) + "[pscustomobject]@{ KeepDeletedUsersOneDriveDays = (Get-SPOTenant).OrphanedPersonalSitesRetentionPeriod }",
                "(Get-SPOTenant).OrphanedPersonalSitesRetentionPeriod")
    d = max(30, min(3650, int(v.get("days") or 365)))
    return (tag("s_odret", v) + f"Set-SPOTenant -OrphanedPersonalSitesRetentionPeriod {d} -ErrorAction Stop",
            f"Set-SPOTenant -OrphanedPersonalSitesRetentionPeriod {d}")


def _tenant_sharing(v, targets):
    if v.get("action", "").startswith("Show"):
        return (tag("s_tsharing", v) + "$t = Get-SPOTenant\n[pscustomobject]@{ SharePoint = \"$($t.SharingCapability)\"; OneDrive = \"$($t.OneDriveSharingCapability)\"; "
                "DefaultLink = \"$($t.DefaultSharingLinkType)\"; AnyoneLinkExpiresDays = $t.RequireAnonymousLinksExpireInDays }",
                "Get-SPOTenant | SharingCapability, OneDriveSharingCapability, DefaultSharingLinkType")
    cap = SHARING_PS[v.get("sharing") or SHARING[2]]
    return (tag("s_tsharing", v) + f"Set-SPOTenant -SharingCapability {cap} -ErrorAction Stop",
            f"Set-SPOTenant -SharingCapability {cap}")


def _spo_overview(v, targets):
    s = tag("s_overview", v) + r"""$t = Get-SPOTenant
$sites = @(Get-SPOSite -Limit All); $ods = @(Get-SPOSite -IncludePersonalSite $true -Limit All -Filter "Url -like '-my.sharepoint.com/personal/'")
@(
 [pscustomobject]@{ Setting = 'Storage used (all sites)'; Value = "$([math]::Round(($sites | Measure-Object StorageUsageCurrent -Sum).Sum / 1024, 1)) GB" }
 [pscustomobject]@{ Setting = 'Storage available (tenant)'; Value = "$([math]::Round($t.StorageQuota / 1024, 1)) GB" }
 [pscustomobject]@{ Setting = 'SharePoint sites'; Value = $sites.Count }
 [pscustomobject]@{ Setting = 'OneDrives'; Value = $ods.Count }
 [pscustomobject]@{ Setting = 'External sharing (SharePoint)'; Value = "$($t.SharingCapability)" }
 [pscustomobject]@{ Setting = 'External sharing (OneDrive)'; Value = "$($t.OneDriveSharingCapability)" }
 [pscustomobject]@{ Setting = 'Default sharing link'; Value = "$($t.DefaultSharingLinkType)" }
 [pscustomobject]@{ Setting = 'Keep a deleted user''s OneDrive (days)'; Value = $t.OrphanedPersonalSitesRetentionPeriod }
 [pscustomobject]@{ Setting = 'Default OneDrive size'; Value = "$([math]::Round($t.OneDriveStorageQuota / 1024)) GB" }
)"""
    return s, "Get-SPOTenant ; Get-SPOSite -Limit All ; Get-SPOSite -IncludePersonalSite $true"


SITES = F("targets", "Site addresses (one per line)", "users", noun="site", placeholder="https://contoso.sharepoint.com/sites/Finance")
PEOPLE = F("targets", "People (sign-in names, one per line)", "users", noun="person")

TOOLS = [
    {"id": "s_odaccess", "cat": "sharepoint", "session": SPO, "title": "Give access to a user's OneDrive", "risk": "safe",
     "summary": "Open a user's or leaver's OneDrive, like the admin center's OneDrive \u203a Create link to files. Give access "
                "makes someone (the manager, or you if the box is left blank) a site collection admin of it, then a window "
                "shows the link with Copy and Open buttons. Get the link only looks it up; Remove access takes it away. "
                "Works after the user is deleted, while their OneDrive is still kept.",
     "fields": [F("targets", "OneDrive of (sign-in names, one per line)", "users", noun="user"),
                F("action", "Action", "choice", options=["Give access", "Get the link only", "Remove access"]),
                F("grantee", "Person who gets access (blank = you)", change_only=True)],
     "risk_for": lambda v: "read" if (v.get("action") or "").startswith("Get the link") else "safe",
     "links": {"title": "OneDrive links", "label": lambda r: f"OneDrive of {r.get('OneDriveOf')}" + (f"  (opened by {r['Person']})" if r.get("Person") else ""),
               "intro": "Send the link to the person who was given access; it opens the OneDrive's files in their browser. "
                        "Only site collection admins of that OneDrive can open it. The links are also in the results "
                        "(right-click a row to copy or open)."},
     "custom": _onedrive_access,
     "undo": "Run it again with Remove access. The OneDrive is kept for the tenant's retention period (SharePoint "
             "› Keep deleted users' OneDrive) after the user is deleted."},
    {"id": "s_onedrives", "cat": "sharepoint", "session": SPO, "title": "OneDrive sizes", "risk": "read",
     "summary": "Every OneDrive with its owner, size, last change and lock state.", "fields": [], "batch": _onedrives},
    {"id": "s_sites", "cat": "sharepoint", "session": SPO, "title": "SharePoint sites", "risk": "read",
     "summary": "Every SharePoint site (including Teams sites) with size, owner, sharing setting and last change.",
     "fields": [F("all", "Include system sites", "bool", default=False)], "batch": _sites},
    {"id": "s_siteusers", "cat": "sharepoint", "session": SPO, "title": "Who has access to a site", "risk": "read",
     "summary": "People and groups with access to a site or OneDrive, and who's a site admin. Select people to remove "
                "them from the site.",
     "fields": [F("site", "Site address", required=True, placeholder="https://contoso.sharepoint.com/sites/Finance")],
     "batch": _site_users, "hide_cols": ["Site"],
     "row_actions": [{"label": "Remove selected from the site…", "risk": "caution", "build": _ra_remove_site_user, "remove": True,
                      "undo": "Hard to undo: add them back to the right group (SharePoint › Site members) or re-share "
                              "the items; links they had shared stop working for them."}]},
    {"id": "s_siteadmin", "cat": "sharepoint", "session": SPO, "title": "Site admins", "risk": "safe",
     "summary": "Make people site collection admins of a site or OneDrive (full control), or remove them.",
     "fields": [PEOPLE, F("site", "Site or OneDrive address", required=True), F("action", "Action", "choice", options=["Add", "Remove"])],
     "each": _site_admin, "undo": "Run it again with the other action."},
    {"id": "s_sitegroup", "cat": "sharepoint", "session": SPO, "title": "Site members", "risk": "safe",
     "summary": "Add people to a site's Owners, Members or Visitors group, or remove them. For Teams sites, change the "
                "team's Microsoft 365 group instead (Entra ID Admin Center › Group members).",
     "fields": [PEOPLE, F("site", "Site address", required=True), F("role", "Group", "choice", options=["Members", "Owners", "Visitors"]),
                F("action", "Action", "choice", options=["Add", "Remove"])],
     "each": _site_group, "undo": "Run it again with the other action."},
    {"id": "s_sharing", "cat": "sharepoint", "session": SPO, "title": "Site sharing", "risk": "safe",
     "summary": "Who a site can be shared with: only your organization, existing guests, new guests, or anyone with the "
                "link. It can't be looser than the tenant setting.",
     "fields": [SITES, F("sharing", "Allow sharing with", "choice", options=SHARING)], "each": _site_sharing,
     "undo": "Run it again with the previous level (SharePoint sites shows it). Tightening it stops existing outside links."},
    {"id": "s_lock", "cat": "sharepoint", "session": SPO, "title": "Lock or unlock a site", "risk": "caution",
     "summary": "Make a site or OneDrive read-only (for example during a legal review or after a leaver), block all "
                "access, or unlock it.",
     "fields": [SITES, F("state", "Set to", "choice", options=["Read-only", "No access", "Unlock"])], "each": _site_lock,
     "undo": "Run it again with Unlock. While locked, nobody (owners included) can change files; with No access, nobody can open the site."},
    {"id": "s_quota", "cat": "sharepoint", "session": SPO, "title": "Site storage limit", "risk": "safe",
     "summary": "Set how much storage a site or OneDrive may use (when the tenant uses manual storage limits).",
     "fields": [SITES, F("gb", "Limit (GB)", "number", default=25)], "each": _site_quota,
     "undo": "Run it again with the previous limit (SharePoint sites / OneDrive sizes show it)."},
    {"id": "s_deleted", "cat": "sharepoint", "session": SPO, "title": "Deleted sites & OneDrives", "risk": "read",
     "summary": "Sites and OneDrives in the recycle bin (93 days). Select them to restore.",
     "fields": [], "batch": _deleted_sites,
     "row_actions": [{"label": "Restore selected", "risk": "safe", "build": _ra_restore_site, "remove": True,
                      "undo": "Delete the site again from the SharePoint admin center."}]},
    {"id": "s_overview", "cat": "sharepoint", "session": SPO, "title": "SharePoint tenant overview", "risk": "read",
     "summary": "Storage used and available, number of sites and OneDrives, and the tenant's sharing defaults.",
     "fields": [], "batch": _spo_overview},
    {"id": "s_odret", "cat": "sharepoint", "session": SPO, "title": "Keep deleted users' OneDrive", "risk": "tenant",
     "summary": "How long a deleted user's OneDrive is kept (30–3650 days) so a manager can still get the files.",
     "fields": [F("action", "Action", "choice", options=["Show current setting", "Change"]), F("days", "Keep for (days)", "number", default=365, change_only=True)],
     "batch": _od_retention, "risk_for": lambda v: "read" if v.get("action", "").startswith("Show") else "tenant",
     "undo": "Run it again with the previous number of days (Show current setting first)."},
    {"id": "s_tsharing", "cat": "sharepoint", "session": SPO, "title": "External sharing (whole tenant)", "risk": "tenant",
     "summary": "The most open sharing level any site may use. Sites can be stricter, never looser.",
     "fields": [F("action", "Action", "choice", options=["Show current setting", "Change"]),
                F("sharing", "Allow sharing with", "choice", options=SHARING, change_only=True)],
     "batch": _tenant_sharing, "risk_for": lambda v: "read" if v.get("action", "").startswith("Show") else "tenant",
     "undo": "Run it again with the previous level (Show current setting first). Tightening it can stop existing links for outside people."},
]
