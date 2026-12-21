"""1.6.0: Teams Admin Center, the M365 Admin Center's own tools, and the Entra ID Admin Center's Groups list.

Teams works through Microsoft Graph (the Entra ID sign-in, no Teams PowerShell module): list teams with owners,
members and guests, teams with no owner, a team's members (change roles, remove), add or remove people, channels,
the teams a person is in, archive or restore, create a team. Policies and phone numbers need the Teams module and
aren't here.

M365 Admin Center mirrors the admin center's menu: most entries jump to the tool that already does the job
(ui/pages/category.py LINKS); Contacts and Domains are new tools.

Groups (Entra) lists every group with its kind and member/owner counts (Graph $batch). Double-click a group, or a
user in Users, to open its detail window (ui/directory.py).
"""

from .exo import q, qlist
from .tools_catalog import B, F, T, tag

GRAPH = "graph"
EXO = "exo"
US = F("targets", "Users (sign-in names, one per line)", "users", noun="user")
TEAM = F("team", "Team (name or email address)", required=True)


# ---------------------------------------------------------------------------------------------------- Entra: groups

GROUP_KINDS = ["All groups", "Microsoft 365 groups", "Teams", "Security groups", "Mail-enabled security groups",
               "Distribution lists"]


def _groups(v, targets):
    s = tag("e_groups", v) + T(r"""
$__f = __FILTER__; $__q = __SEARCH__
$__g = @(Get-XdGraphAll "v1.0/groups?`$select=id,displayName,mail,groupTypes,mailEnabled,securityEnabled,createdDateTime,visibility,resourceProvisioningOptions,onPremisesSyncEnabled,description&`$top=999")
$__rows = foreach ($g in $__g) {
  if ($__q -and ("$($g.displayName) $($g.mail)" -notlike "*$__q*")) { continue }
  $team = @($g.resourceProvisioningOptions) -contains 'Team'
  if (@($g.groupTypes) -contains 'Unified') { $kind = 'Microsoft 365 group' } elseif ($g.mailEnabled -and $g.securityEnabled) { $kind = 'Mail-enabled security' }
  elseif ($g.mailEnabled) { $kind = 'Distribution list' } else { $kind = 'Security group' }
  $ok = switch ($__f) { 'Microsoft 365 groups' { $kind -eq 'Microsoft 365 group' } 'Teams' { $team } 'Security groups' { $kind -eq 'Security group' }
                        'Mail-enabled security groups' { $kind -eq 'Mail-enabled security' } 'Distribution lists' { $kind -eq 'Distribution list' } default { $true } }
  if (-not $ok) { continue }
  [pscustomobject]@{ Group = "$($g.displayName)"; Email = "$($g.mail)"; Kind = $kind; Team = $team
    Dynamic = (@($g.groupTypes) -contains 'DynamicMembership'); Privacy = "$($g.visibility)"; Members = ''; Owners = ''
    Created = $(try { ([datetime]$g.createdDateTime).ToString('yyyy-MM-dd') } catch { '' }); Synced = [bool]$g.onPremisesSyncEnabled
    Description = "$($g.description)"; Id = "$($g.id)" } }
$__rows = @($__rows)
if ($__rows.Count) {
  $__batchReq = foreach ($r in $__rows) { @{ id = "m$($r.Id)"; method = 'GET'; url = "/groups/$($r.Id)/members?`$select=id&`$top=999" }
                                     @{ id = "o$($r.Id)"; method = 'GET'; url = "/groups/$($r.Id)/owners?`$select=id&`$top=999" } }
  $__b = Invoke-XdBatch @($__batchReq) 'Counting members and owners'
  foreach ($r in $__rows) { $r.Members = Get-XdBatchCount $__b["m$($r.Id)"]; $r.Owners = Get-XdBatchCount $__b["o$($r.Id)"] }
}
$__rows""", FILTER=q(v.get("kind") or "All groups"), SEARCH=q((v.get("search") or "").strip()))
    return s, ("Invoke-MgGraphRequest GET 'v1.0/groups?$select=id,displayName,mail,groupTypes,…'   # all pages, then "
               "$batch: members and owners of each group")


# ---------------------------------------------------------------------------------------------------- Teams

def _teams(v, targets, ownerless=False):
    tid = "t_ownerless" if ownerless else "t_teams"
    s = tag(tid, v) + T(r"""
Send-XdProgress 0 0 'Finding teams'
$__t = @(Get-XdGraphAll "v1.0/groups?`$filter=resourceProvisioningOptions/Any(x:x eq 'Team')&`$select=id,displayName,mail,visibility,createdDateTime,description&`$top=999")
$__batchReq = foreach ($g in $__t) { @{ id = "m$($g.id)"; method = 'GET'; url = "/groups/$($g.id)/members?`$select=id,userType&`$top=999" }
                                @{ id = "o$($g.id)"; method = 'GET'; url = "/groups/$($g.id)/owners?`$select=id&`$top=999" }
                                @{ id = "t$($g.id)"; method = 'GET'; url = "/teams/$($g.id)?`$select=isArchived" } }
$__b = if (@($__batchReq).Count) { Invoke-XdBatch @($__batchReq) 'Reading owners, members and guests' } else { @{} }
Send-XdProgress 0 0 'Putting the list together'
$__rows = foreach ($g in $__t) {
  $m = $__b["m$($g.id)"]; $o = Get-XdBatchCount $__b["o$($g.id)"]
  if (__OWNERLESS__ -and "$o" -ne '0') { continue }
  $guests = @($m.body.value | Where-Object { "$($_.userType)" -eq 'Guest' }).Count
  [pscustomobject]@{ Team = "$($g.displayName)"; Email = "$($g.mail)"; Privacy = "$($g.visibility)"; Owners = $o
    Members = Get-XdBatchCount $m; Guests = $guests; Archived = [bool]$__b["t$($g.id)"].body.isArchived
    Created = $(try { ([datetime]$g.createdDateTime).ToString('yyyy-MM-dd') } catch { '' }); Description = "$($g.description)"; Id = "$($g.id)" } }
Send-XdProgress 0 0 "Sending $(@($__rows).Count) teams to the Workbench"
$__rows""",
                        OWNERLESS=B(ownerless))
    return s, "Invoke-MgGraphRequest GET \"v1.0/groups?$filter=resourceProvisioningOptions/Any(x:x eq 'Team')\"   # then $batch: owners, members, archived"


def _team_members(v, targets):
    s = tag("t_members", v) + T(r"""$__t = Get-XdTeam __TEAM__
foreach ($m in @(Get-XdGraphAll "v1.0/teams/$($__t.id)/members")) {
  $role = if (@($m.roles) -contains 'owner') { 'Owner' } elseif (@($m.roles) -contains 'guest') { 'Guest' } else { 'Member' }
  [pscustomobject]@{ Name = "$($m.displayName)"; Email = "$($m.email)"; Role = $role; Team = "$($__t.displayName)"
    TeamId = "$($__t.id)"; MembershipId = "$($m.id)"; UserId = "$($m.userId)" } }""", TEAM=q(v.get("team", "")))
    return s, f"Invoke-MgGraphRequest GET v1.0/teams/<{v.get('team')}>/members"


def _ra_team_remove(r):
    if not r.get("MembershipId"):
        return None
    return (f"Invoke-XdGraph DELETE 'v1.0/teams/{r['TeamId']}/members/{r['MembershipId']}' | Out-Null",
            f"Invoke-MgGraphRequest DELETE v1.0/teams/<{r.get('Team')}>/members/<{r.get('Email') or r.get('Name')}>")


def _ra_team_role(owner):
    def b(r):
        if not r.get("MembershipId") or r.get("Role") == "Guest" and owner:
            return "guests can't be made owners" if r.get("MembershipId") else None
        roles = "@('owner')" if owner else "@()"
        return (f"Invoke-XdGraph PATCH 'v1.0/teams/{r['TeamId']}/members/{r['MembershipId']}' "
                f"@{{ '@odata.type' = '#microsoft.graph.aadUserConversationMember'; roles = {roles} }} | Out-Null",
                f"Invoke-MgGraphRequest PATCH v1.0/teams/<{r.get('Team')}>/members/<{r.get('Email')}>  roles = {'owner' if owner else 'member'}")
    return b


def _team_add(u, v):
    add = (v.get("action") or "Add") == "Add"
    owner = (v.get("role") or "Member") == "Owner"
    if add:
        roles = "@('owner')" if owner else "@()"
        body = T(r"""$__t = Get-XdTeam __TEAM__; $__u = Get-XdUser __U__
Invoke-XdGraph POST "v1.0/teams/$($__t.id)/members" @{ '@odata.type' = '#microsoft.graph.aadUserConversationMember'; roles = __ROLES__
  'user@odata.bind' = "https://graph.microsoft.com/v1.0/users('$($__u.id)')" } | Out-Null
[pscustomobject]@{ User = __U__; Team = "$($__t.displayName)"; Result = 'Added as __AS__' }""",
                 TEAM=q(v.get("team", "")), U=q(u), ROLES=roles, AS="owner" if owner else "member")
        disp = f"Invoke-MgGraphRequest POST v1.0/teams/<{v.get('team')}>/members  user {u}, {'owner' if owner else 'member'}"
    else:
        body = T(r"""$__t = Get-XdTeam __TEAM__; $__u = Get-XdUser __U__
$__m = @(Get-XdGraphAll "v1.0/teams/$($__t.id)/members") | Where-Object { "$($_.userId)" -eq "$($__u.id)" } | Select-Object -First 1
if (-not $__m) { [pscustomobject]@{ User = __U__; Team = "$($__t.displayName)"; Result = 'Not a member: nothing to remove' } }
else { Invoke-XdGraph DELETE "v1.0/teams/$($__t.id)/members/$($__m.id)" | Out-Null
       [pscustomobject]@{ User = __U__; Team = "$($__t.displayName)"; Result = 'Removed' } }""", TEAM=q(v.get("team", "")), U=q(u))
        disp = f"Invoke-MgGraphRequest DELETE v1.0/teams/<{v.get('team')}>/members/<{u}>"
    return tag("t_addmember", v) + body, disp


def _team_archive(v, targets):
    arch = (v.get("action") or "Archive") == "Archive"
    names = [x.strip() for x in (v.get("teams") or "").replace(";", "\n").splitlines() if x.strip()]
    ro = B(bool(v.get("readonly")))
    s = tag("t_archive", v) + T(r"""foreach ($__n in __NAMES__) { try {
  $__t = Get-XdTeam $__n
  if (__ARCH__) { Invoke-XdGraph POST "v1.0/teams/$($__t.id)/archive" @{ shouldSetSpoSiteReadOnlyForMembers = __RO__ } | Out-Null; $res = 'Archiving (takes a minute)' }
  else { Invoke-XdGraph POST "v1.0/teams/$($__t.id)/unarchive" | Out-Null; $res = 'Restoring (takes a minute)' }
  [pscustomobject]@{ Team = "$($__t.displayName)"; Result = $res }
} catch { [pscustomobject]@{ Team = $__n; Result = "Error: $($_.Exception.Message)" } } }""",
                                            NAMES=qlist(names), ARCH=B(arch), RO=ro)
    return s, f"Invoke-MgGraphRequest POST v1.0/teams/<team>/{'archive' if arch else 'unarchive'}   # {', '.join(names)}"


def _channels(v, targets):
    s = tag("t_channels", v) + T(r"""$__t = Get-XdTeam __TEAM__
foreach ($c in @(Get-XdGraphAll "v1.0/teams/$($__t.id)/channels?`$select=id,displayName,membershipType,description,createdDateTime,email")) {
  [pscustomobject]@{ Channel = "$($c.displayName)"; Type = "$($c.membershipType)"; Description = "$($c.description)"
    Created = $(try { ([datetime]$c.createdDateTime).ToString('yyyy-MM-dd') } catch { '' }); Email = "$($c.email)"; Team = "$($__t.displayName)" } }""",
                                             TEAM=q(v.get("team", "")))
    return s, f"Invoke-MgGraphRequest GET v1.0/teams/<{v.get('team')}>/channels"


def _user_teams(u, v):
    s = tag("t_userteams", v) + T(r"""$__u = Get-XdUser __U__
$__j = @(Get-XdGraphAll "v1.0/users/$($__u.id)/joinedTeams?`$select=id,displayName,description,isArchived")
if (-not $__j.Count) { [pscustomobject]@{ Person = __U__; Team = '(not in any team)'; Description = ''; Archived = $false; TeamId = '' } }
foreach ($t in $__j) { [pscustomobject]@{ Person = __U__; Team = "$($t.displayName)"; Description = "$($t.description)"; Archived = [bool]$t.isArchived; TeamId = "$($t.id)" } }""",
                                              U=q(u))
    return s, f"Invoke-MgGraphRequest GET v1.0/users/{u}/joinedTeams"


def _team_create(ctx, v, targets, emit):
    from .workflows import require_graph
    require_graph(ctx)
    owner = (v.get("owner") or "").strip() or ((ctx.profile or {}).get("admin_upn") or "").strip()
    if not owner:
        from .psworker import PSError
        raise PSError("Enter the team's owner (a sign-in name).")
    name = (v.get("name") or "").strip()
    priv = "public" if (v.get("privacy") or "Private") == "Public" else "private"
    s = tag("t_create", v) + T(r"""$__u = Get-XdUser __OWNER__
Invoke-XdGraph POST 'v1.0/teams' @{ 'template@odata.bind' = "https://graph.microsoft.com/v1.0/teamsTemplates('standard')"
  displayName = __NAME__; description = __DESC__; visibility = '__PRIV__'
  members = @(@{ '@odata.type' = '#microsoft.graph.aadUserConversationMember'; roles = @('owner')
                 'user@odata.bind' = "https://graph.microsoft.com/v1.0/users('$($__u.id)')" }) } | Out-Null
[pscustomobject]@{ Team = __NAME__; Owner = __OWNER__; Privacy = '__PRIV__'; Result = 'Requested: the team appears within a minute or two' }""",
                                       OWNER=q(owner), NAME=q(name), DESC=q((v.get("description") or "").strip()), PRIV=priv)
    res = ctx.run(ctx.graph, (s, f"Invoke-MgGraphRequest POST v1.0/teams  {{displayName: '{name}', visibility: {priv}, owner: {owner}}}"),
                  json_out=True, strict=True, kb_op="teams")
    for r in res.items():
        emit(r)
    ctx.log(f"Microsoft builds the team in the background; Teams Admin Center › All teams shows it when it's ready.", "ok")


# ---------------------------------------------------------------------------------------------------- M365: contacts, domains

def _contacts(v, targets):
    s = tag("m_contacts", v) + T(r"""$__q = __SEARCH__
Get-MailContact -ResultSize Unlimited | Where-Object { -not $__q -or "$($_.DisplayName) $($_.ExternalEmailAddress)" -like "*$__q*" } | ForEach-Object {
  [pscustomobject]@{ Name = "$($_.DisplayName)"; Email = "$("$($_.ExternalEmailAddress)" -replace '^smtp:', '')"
    Hidden = [bool]$_.HiddenFromAddressListsEnabled; Created = $(try { ([datetime]$_.WhenCreated).ToString('yyyy-MM-dd') } catch { '' })
    Identity = "$($_.Identity)" } }""", SEARCH=q((v.get("search") or "").strip()))
    return s, "Get-MailContact -ResultSize Unlimited"


def _ra_contact_hide(hide):
    def b(r):
        return r.get("Email") and (f"Set-MailContact -Identity {q(r['Email'])} -HiddenFromAddressListsEnabled {B(hide)} -ErrorAction Stop",
                                   f"Set-MailContact -Identity {r['Email']} -HiddenFromAddressListsEnabled ${str(hide).lower()}")
    return b


def _ra_contact_remove(r):
    return r.get("Email") and (f"Remove-MailContact -Identity {q(r['Email'])} -Confirm:$false -ErrorAction Stop",
                               f"Remove-MailContact -Identity {r['Email']} -Confirm:$false")


def _domains(v, targets):
    s = tag("m_domains", v) + r"""foreach ($d in @(Get-XdGraphAll 'v1.0/domains')) {
  [pscustomobject]@{ Domain = "$($d.id)"; Default = [bool]$d.isDefault; Initial = [bool]$d.isInitial; Verified = [bool]$d.isVerified
    Type = "$($d.authenticationType)"; Services = (@($d.supportedServices) -join ', '); Admin = [bool]$d.isAdminManaged } }"""
    return s, "Invoke-MgGraphRequest GET v1.0/domains"


TOOLS = [
    # ---- Entra ID Admin Center: Groups
    {"id": "e_groups", "cat": "entra", "session": GRAPH, "title": "Groups", "risk": "read", "pin": 2, "open": "group",
     "summary": "Every group: Microsoft 365 groups and teams, security groups, mail-enabled security groups and "
                "distribution lists, with member and owner counts. Double-click a group (or select it and click Open) to "
                "see its members and owners and add or remove people.",
     "fields": [F("kind", "Show", "choice", options=GROUP_KINDS), F("search", "Name or email contains (optional)")],
     "batch": _groups, "hide_cols": ["Id"], "highlight": ("Owners", 0)},

    # ---- Teams Admin Center
    {"id": "t_teams", "cat": "teams", "session": GRAPH, "title": "All teams", "risk": "read", "pin": 1, "open": "group",
     "summary": "Every team with its privacy, owners, members, guests and whether it's archived. Double-click a team to "
                "see its members and owners.",
     "fields": [], "batch": _teams, "hide_cols": ["Id"], "highlight": ("Owners", 0)},
    {"id": "t_ownerless", "cat": "teams", "session": GRAPH, "title": "Teams with no owner", "risk": "read", "open": "group",
     "summary": "Teams nobody owns: nobody can add people, change settings or approve requests. Double-click one to add "
                "an owner.",
     "fields": [], "batch": lambda v, t: _teams(v, t, ownerless=True), "hide_cols": ["Id"]},
    {"id": "t_members", "cat": "teams", "session": GRAPH, "title": "Team members & owners", "risk": "read",
     "summary": "Everyone in a team and their role. Select people to make them owners or members, or to remove them.",
     "fields": [TEAM], "batch": _team_members, "hide_cols": ["TeamId", "MembershipId", "UserId"],
     "row_actions": [
         {"label": "Make owner", "risk": "safe", "build": _ra_team_role(True), "update": {"Role": "Owner"},
          "undo": "Select them and click Make member."},
         {"label": "Make member", "risk": "safe", "build": _ra_team_role(False), "update": {"Role": "Member"},
          "undo": "Select them and click Make owner."},
         {"label": "Remove from team", "risk": "safe", "build": _ra_team_remove, "remove": True,
          "undo": "Teams Admin Center › Add or remove team members."}]},
    {"id": "t_addmember", "cat": "teams", "session": GRAPH, "title": "Add or remove team members", "risk": "safe",
     "summary": "Add people to a team as members or owners, or take them out.",
     "fields": [US, TEAM, F("action", "Action", "choice", options=["Add", "Remove"]),
                F("role", "Add as", "choice", options=["Member", "Owner"])],
     "each": _team_add, "undo": "Run it again with the other action."},
    {"id": "t_channels", "cat": "teams", "session": GRAPH, "title": "Channels of a team", "risk": "read",
     "summary": "A team's channels: standard, private and shared, with their descriptions and email addresses.",
     "fields": [TEAM], "batch": _channels},
    {"id": "t_userteams", "cat": "teams", "session": GRAPH, "title": "Teams a person is in", "risk": "read",
     "summary": "Every team a person belongs to (for a leaver: which teams need a new owner).",
     "fields": [US], "each": _user_teams, "hide_cols": ["TeamId"]},
    {"id": "t_archive", "cat": "teams", "session": GRAPH, "title": "Archive or restore a team", "risk": "safe",
     "summary": "Archiving makes a team read-only: conversations and files stay, nobody can post. Restore makes it "
                "active again.",
     "fields": [F("teams", "Teams (names or email addresses, one per line)", "multiline", required=True),
                F("action", "Action", "choice", options=["Archive", "Restore"]),
                F("readonly", "Also make its SharePoint site read-only for members", "bool", default=False, change_only=True)],
     "batch": _team_archive, "undo": "Run it again with the other action."},
    {"id": "t_create", "cat": "teams", "session": GRAPH, "title": "Create a team", "risk": "safe",
     "summary": "A new team (with its Microsoft 365 group, mailbox and SharePoint site) and its first owner.",
     "fields": [F("name", "Team name", required=True), F("description", "Description (optional)"),
                F("privacy", "Privacy", "choice", options=["Private", "Public"]),
                F("owner", "Owner (blank = you)")],
     "custom": _team_create, "undo": "Microsoft 365 groups: delete the group (Everyday Changes › Delete a Microsoft 365 group)."},

    # ---- M365 Admin Center
    {"id": "m_contacts", "cat": "m365", "session": EXO, "title": "Contacts", "risk": "read", "pin": 2,
     "summary": "Mail contacts: people outside the company in the address book. Select contacts to hide or show them in "
                "the address book, or to delete them.",
     "fields": [F("search", "Name or email contains (optional)")], "batch": _contacts, "hide_cols": ["Identity"],
     "row_actions": [
         {"label": "Hide from address book", "risk": "safe", "build": _ra_contact_hide(True), "update": {"Hidden": True},
          "undo": "Select them and click Show in address book."},
         {"label": "Show in address book", "risk": "safe", "build": _ra_contact_hide(False), "update": {"Hidden": False},
          "undo": "Hide from address book."},
         {"label": "Delete contacts", "risk": "danger", "build": _ra_contact_remove, "remove": True,
          "undo": "No undo: add them again with Everyday Changes › Create a mail contact."}]},
    {"id": "m_domains", "cat": "m365", "session": GRAPH, "title": "Domains", "risk": "read",
     "summary": "Every domain in the tenant: default, verified, managed or federated, and what it's used for. "
                "Email domain health checks each one's MX, SPF, DKIM and DMARC.",
     "fields": [], "batch": _domains, "highlight": ("Verified", False)},
]
