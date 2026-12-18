"""Microsoft 365 service health, read from Microsoft Graph (the same data as the admin center's Service health page).

Needs the Entra ID sign-in and the ServiceHealth.Read.All permission (in GRAPH_SCOPES; the first sign-in after
upgrading asks to accept it). The admin needs a role that can read service health: Global Reader, Service Support
Administrator, Helpdesk/Exchange/SharePoint/Teams Administrator or Global Administrator.

fetch(ctx) returns {"services": [...], "issues": [...]}; summarize() turns that into the level the status-bar dot
and the Dashboard tile show.
"""

import re

ADMIN_URL = "https://admin.microsoft.com/#/servicehealth"
PUBLIC_URL = "https://status.cloud.microsoft"

# Services that decide the status-bar dot (matched loosely against Graph's service names, which Microsoft
# renames now and then: "Azure Active Directory" became "Microsoft Entra", for example).
WATCH = [
    ("Exchange Online", ("exchange",)),
    ("Microsoft Entra", ("entra", "azure active directory", "identity service")),
    ("SharePoint Online", ("sharepoint",)),
    ("OneDrive", ("onedrive",)),
    ("Microsoft Teams", ("teams",)),
    ("Microsoft 365 suite", ("microsoft 365 suite", "office 365 portal", "microsoft 365 apps")),
    ("Microsoft Purview", ("purview", "compliance", "information protection")),
    ("Defender for Office 365", ("defender for office",)),
]

STATUS_TEXT = {
    "serviceOperational": "Healthy",
    "investigating": "Investigating",
    "restoringService": "Restoring service",
    "verifyingService": "Verifying the fix",
    "serviceRestored": "Service restored",
    "postIncidentReviewPublished": "Post-incident report published",
    "serviceDegradation": "Degraded",
    "serviceInterruption": "Interrupted",
    "extendedRecovery": "Extended recovery",
    "falsePositive": "False positive",
    "investigationSuspended": "Investigation suspended",
    "resolved": "Resolved",
    "mitigatedExternal": "Mitigated (outside Microsoft)",
    "mitigated": "Mitigated",
    "resolvedExternal": "Resolved (outside Microsoft)",
    "confirmed": "Confirmed",
    "reported": "Reported",
}
RED = {"serviceInterruption"}
AMBER = {"investigating", "restoringService", "verifyingService", "serviceDegradation", "extendedRecovery",
         "confirmed", "reported"}

_SCRIPT = r"""# tool:svc_health {}
$out = New-Object System.Collections.Generic.List[object]
foreach ($s in @(Get-XdGraphAll 'v1.0/admin/serviceAnnouncement/healthOverviews?$select=id,service,status')) {
  $out.Add([pscustomobject]@{ Kind = 'service'; Id = "$($s.id)"; Service = "$($s.service)"; Status = "$($s.status)" })
}
foreach ($i in @(Get-XdGraphAll 'v1.0/admin/serviceAnnouncement/issues?$filter=isResolved%20eq%20false')) {
  $post = @($i.posts) | Sort-Object { [datetime]$_.createdDateTime } | Select-Object -Last 1
  $text = ''
  if ($post -and $post.description) {
    $text = [string]$post.description.content
    $text = $text -replace '<br\s*/?>', "`n" -replace '</p>', "`n" -replace '<[^>]+>', '' -replace '&nbsp;', ' ' -replace '&amp;', '&' -replace '&lt;', '<' -replace '&gt;', '>' -replace '&#39;', "'" -replace '&quot;', '"'
    $text = ($text -replace "(`r?`n\s*){3,}", "`n`n").Trim()
    if ($text.Length -gt 1500) { $text = $text.Substring(0, 1500) + '...' }
  }
  $out.Add([pscustomobject]@{ Kind = 'issue'; Id = "$($i.id)"; Title = "$($i.title)"; Service = "$($i.service)";
    Classification = "$($i.classification)"; Status = "$($i.status)"; Feature = "$($i.featureGroup)";
    Start = "$($i.startDateTime)"; Updated = "$($i.lastModifiedDateTime)"; Impact = "$($i.impactDescription)";
    Latest = $text; LatestWhen = $(if ($post) { "$($post.createdDateTime)" } else { '' }) })
}
$out"""


def watched_name(service):
    """The WATCH display name for a Graph service name, or None if it isn't one we watch."""
    s = (service or "").lower()
    for name, keys in WATCH:
        if any(k in s for k in keys):
            return name
    return None


def fetch(ctx):
    r = ctx.run(ctx.graph, (_SCRIPT, "Invoke-MgGraphRequest GET v1.0/admin/serviceAnnouncement/healthOverviews, /issues"
                                      " (unresolved)"), json_out=True, quiet=True)
    if not r.ok:
        err = r.errors[0] if r.errors else "Couldn't read service health."
        if re.search(r"403|Forbidden|Authorization_RequestDenied|UnknownError|insufficient privileges", err, re.I):
            err = ("Microsoft said no (access denied). Reading service health needs the ServiceHealth.Read.All "
                   "permission (sign out of Entra ID and sign in again to accept it) and an admin role that can see "
                   "service health, such as Global Reader or Service Support Administrator. (" + err[:160] + ")")
        raise RuntimeError(err)
    services, issues = [], []
    for row in r.items():
        if row.get("Kind") == "service":
            services.append({"id": row.get("Id", ""), "service": row.get("Service", ""), "status": row.get("Status", "")})
        elif row.get("Kind") == "issue":
            issues.append({k.lower(): row.get(k, "") for k in ("Id", "Title", "Service", "Classification", "Status",
                                                                 "Feature", "Start", "Updated", "Impact", "Latest",
                                                                 "LatestWhen")})
    services.sort(key=lambda s: s["service"].lower())
    issues.sort(key=lambda i: i.get("updated") or "", reverse=True)           # newest update first,
    issues.sort(key=lambda i: 0 if i["classification"] == "incident" else 1)   # incidents above advisories
    return {"services": services, "issues": issues}


def issue_level(i):
    """'bad' for an incident (users can't use something), 'warn' for an advisory or anything else open."""
    return "bad" if (i.get("classification") or "").lower() == "incident" else "warn"


def summarize(data, watch_all=False):
    """(level, short text, long text) for the status bar, the Dashboard tile and the page's banner.
    level: 'ok' | 'warn' | 'bad'."""
    if not data:
        return "none", "Not checked", "Not checked yet."
    rel = lambda svc: watch_all or watched_name(svc)
    issues = [i for i in data.get("issues", []) if rel(i.get("service"))]
    inc = [i for i in issues if issue_level(i) == "bad"]
    adv = [i for i in issues if issue_level(i) != "bad"]
    level = "bad" if inc else "warn" if adv else "ok"
    for s in data.get("services", []):
        if not rel(s["service"]):
            continue
        if s["status"] in RED:
            level = "bad"
        elif s["status"] in AMBER and level == "ok":
            level = "warn"
    if not issues:
        if level == "ok":
            return "ok", "Healthy", "No open incidents or advisories for the services you watch."
        return level, "Degraded", "A service shows a problem but Microsoft hasn't posted details yet."
    bits = []
    if inc:
        bits.append(f"{len(inc)} incident" + ("s" if len(inc) != 1 else ""))
    if adv:
        bits.append(f"{len(adv)} advisor" + ("ies" if len(adv) != 1 else "y"))
    svcs = sorted({watched_name(i["service"]) or i["service"] for i in issues})
    return level, " and ".join(bits), " and ".join(bits) + " open for " + ", ".join(svcs) + "."


def status_text(code):
    if not code:
        return ""
    return STATUS_TEXT.get(code) or re.sub(r"(?<!^)([A-Z])", r" \1", code).capitalize()
