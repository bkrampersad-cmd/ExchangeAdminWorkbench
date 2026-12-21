"""Reports section (1.4.0): read-only reports built to be exported to Excel, CSV, PDF or Word.

The list follows AdminDroid's report groups (Entra users, licenses, groups, security, Exchange mailboxes, email,
SharePoint/OneDrive) and the reports admins most often export (mailbox sizes, an employee directory, license use,
inactive users, forwarding, permissions, MFA status, ...).

Two kinds of report:
  * reused: an existing Check runs with fixed settings (rep(..., base="forwarding", values=...)); the script and the
    demo answer are the Check's own.
  * new: a script written here (graph reports use the m365.GRAPH_PRELUDE helpers, Exchange ones exo.PRELUDE).

Every report has "formats" (what its Export menu offers, first = default) and "group" (its heading in the list).
build(BY_ID) is called by tools_catalog after the other tools exist.
"""

from .exo import q
from .tools_catalog import F, T, tag

GRAPH, SPO = "graph", "spo"
ALL4 = ["xlsx", "pdf", "docx", "csv"]          # small, readable reports people print or hand over
DATA = ["xlsx", "csv", "pdf"]                  # long lists: mostly worked on in Excel
RAW = ["xlsx", "csv"]                          # very long or wide raw data

G_USERS, G_LIC, G_SEC, G_GROUPS = "Users", "Licenses", "Security", "Groups"
G_MBX, G_MAIL, G_SPO, G_TENANT = "Mailboxes", "Email", "SharePoint & OneDrive", "Tenant"


def _date(expr):
    return f"$(try {{ ([datetime]{expr}).ToString('yyyy-MM-dd') }} catch {{ '' }})"


# --------------------------------------------------------------------------- Entra ID (Microsoft Graph)

def _directory(v, targets):
    s = tag("r_directory", v) + T(r"""
$__all = __ALL__; $__lic = __LIC__; $__d = __DEPT__
$__sel = 'id,displayName,givenName,surname,userPrincipalName,mail,jobTitle,department,officeLocation,businessPhones,mobilePhone,companyName,employeeId,accountEnabled,userType,assignedLicenses,city,state'
$__out = foreach ($u in @(Get-XdGraphAll ("v1.0/users?`$select=$__sel&`$expand=manager(`$select=displayName)&`$top=500"))) {
  if (-not $__all -and (-not $u.accountEnabled -or $u.userType -ne 'Member')) { continue }
  if ($__lic -and -not @($u.assignedLicenses).Count) { continue }
  if ($__d -and "$($u.department)" -notlike "*$__d*") { continue }
  [pscustomobject]@{ Name = "$($u.displayName)"; Email = "$(if ($u.mail) { $u.mail } else { $u.userPrincipalName })"
    JobTitle = "$($u.jobTitle)"; Department = "$($u.department)"; Office = "$($u.officeLocation)"
    Phone = (@($u.businessPhones) -join ', '); Mobile = "$($u.mobilePhone)"; Manager = "$($u.manager.displayName)"
    City = "$($u.city)"; State = "$($u.state)"; Company = "$($u.companyName)"; EmployeeId = "$($u.employeeId)" }
}
$__out | Sort-Object Name""", ALL=("$true" if v.get("who") == "Everyone" else "$false"),
                                LIC="$true" if v.get("licensed", True) else "$false", DEPT=q((v.get("dept") or "").strip()))
    return s, "Invoke-MgGraphRequest GET 'v1.0/users?$select=displayName,mail,jobTitle,department,...&$expand=manager'"


def _lic_waste(v, targets):
    s = tag("r_licwaste", v) + r"""Get-XdSkus | Out-Null
foreach ($u in @(Get-XdGraphAll 'v1.0/users?$filter=accountEnabled eq false&$select=id,displayName,userPrincipalName,assignedLicenses,createdDateTime,department&$top=999')) {
  $lic = @($u.assignedLicenses | ForEach-Object { Get-XdSkuName "$($_.skuId)" })
  if (-not $lic.Count) { continue }
  [pscustomobject]@{ User = "$($u.userPrincipalName)"; Name = "$($u.displayName)"; Licenses = ($lic -join ', ')
    LicenseCount = $lic.Count; Department = "$($u.department)"; Created = """ + _date("$u.createdDateTime") + """ } }"""
    return s, "Invoke-MgGraphRequest GET 'v1.0/users?$filter=accountEnabled eq false&$select=...,assignedLicenses'"


def _inactive_users(v, targets):
    days = max(1, int(v.get("days") or 90))
    s = tag("r_inactiveusers", v) + T(r"""Get-XdSkus | Out-Null
$__cut = (Get-Date).AddDays(-__DAYS__); $__lic = __LIC__
foreach ($u in @(Get-XdGraphAll 'v1.0/users?$select=id,displayName,userPrincipalName,accountEnabled,userType,assignedLicenses,createdDateTime,signInActivity&$top=500')) {
  if ($u.userType -ne 'Member') { continue }
  $lic = @($u.assignedLicenses | ForEach-Object { Get-XdSkuName "$($_.skuId)" })
  if ($__lic -and -not $lic.Count) { continue }
  $t = @($u.signInActivity.lastSignInDateTime, $u.signInActivity.lastNonInteractiveSignInDateTime) | Where-Object { $_ } | ForEach-Object { [datetime]$_ } | Sort-Object -Descending | Select-Object -First 1
  if ($t -and $t -ge $__cut) { continue }
  [pscustomobject]@{ User = "$($u.userPrincipalName)"; Name = "$($u.displayName)"
    LastSignIn = $(if ($t) { $t.ToString('yyyy-MM-dd') } else { 'Never' }); DaysAgo = $(if ($t) { [int]((Get-Date) - $t).TotalDays } else { $null })
    Enabled = [bool]$u.accountEnabled; Licenses = ($lic -join ', '); Created = """ + _date("$u.createdDateTime") + """ } }""",
              DAYS=days, LIC="$true" if v.get("licensed", True) else "$false")
    return s, f"Invoke-MgGraphRequest GET 'v1.0/users?$select=...,signInActivity'   # no sign-in for {days} days"


def _no_manager(v, targets):
    s = tag("r_nomanager", v) + r"""foreach ($u in @(Get-XdGraphAll 'v1.0/users?$select=id,displayName,userPrincipalName,jobTitle,department,accountEnabled,userType,assignedLicenses&$expand=manager($select=id)&$top=500')) {
  if ($u.userType -ne 'Member' -or -not $u.accountEnabled -or -not @($u.assignedLicenses).Count) { continue }
  if ($u.manager.id) { continue }
  [pscustomobject]@{ User = "$($u.userPrincipalName)"; Name = "$($u.displayName)"; JobTitle = "$($u.jobTitle)"; Department = "$($u.department)" } }"""
    return s, "Invoke-MgGraphRequest GET 'v1.0/users?$expand=manager'   # licensed, enabled users with no manager"


def _new_users(v, targets):
    days = max(1, int(v.get("days") or 30))
    s = tag("r_newusers", v) + T(r"""Get-XdSkus | Out-Null
$__since = (Get-Date).ToUniversalTime().AddDays(-__DAYS__).ToString('yyyy-MM-ddTHH:mm:ssZ')
$__out = foreach ($u in @(Get-XdGraphAll ("v1.0/users?`$filter=createdDateTime ge $__since&`$select=id,displayName,userPrincipalName,userType,accountEnabled,assignedLicenses,createdDateTime,department,jobTitle&`$top=999"))) {
  [pscustomobject]@{ Created = """ + _date("$u.createdDateTime") + r"""; User = "$($u.userPrincipalName)"; Name = "$($u.displayName)"
    Type = "$($u.userType)"; Enabled = [bool]$u.accountEnabled; Licenses = (@($u.assignedLicenses | ForEach-Object { Get-XdSkuName "$($_.skuId)" }) -join ', ')
    Department = "$($u.department)"; JobTitle = "$($u.jobTitle)" } }
$__out | Sort-Object Created -Descending""", DAYS=days)
    return s, f"Invoke-MgGraphRequest GET 'v1.0/users?$filter=createdDateTime ge <{days} days ago>'"


def _passwords(v, targets):
    older = max(0, int(v.get("older") or 0))
    s = tag("r_passwords", v) + T(r"""$__older = __OLDER__
foreach ($u in @(Get-XdGraphAll 'v1.0/users?$select=id,displayName,userPrincipalName,accountEnabled,userType,lastPasswordChangeDateTime,passwordPolicies,onPremisesSyncEnabled&$top=999')) {
  if ($u.userType -ne 'Member') { continue }
  $t = $null; try { $t = [datetime]$u.lastPasswordChangeDateTime } catch { }
  $age = $(if ($t) { [int]((Get-Date) - $t).TotalDays } else { $null })
  if ($__older -and ($null -eq $age -or $age -lt $__older)) { continue }
  [pscustomobject]@{ User = "$($u.userPrincipalName)"; Name = "$($u.displayName)"
    PasswordChanged = $(if ($t) { $t.ToString('yyyy-MM-dd') } else { '' }); DaysAgo = $age
    NeverExpires = ("$($u.passwordPolicies)" -match 'DisablePasswordExpiration'); Enabled = [bool]$u.accountEnabled
    SyncedFromAD = [bool]$u.onPremisesSyncEnabled } }""", OLDER=older)
    return s, "Invoke-MgGraphRequest GET 'v1.0/users?$select=...,lastPasswordChangeDateTime,passwordPolicies'"


def _groups(v, targets):
    s = tag("r_groups", v) + T(r"""$__count = __COUNT__
$__all = @(Get-XdGraphAll 'v1.0/groups?$select=id,displayName,mail,groupTypes,securityEnabled,mailEnabled,createdDateTime,visibility,onPremisesSyncEnabled,description&$top=999'); $__i = 0
$__out = foreach ($g in $__all) {
  $__i++; if ($__count) { Send-XdProgress $__i $__all.Count "$($g.displayName)" }
  if (@($g.groupTypes) -contains 'Unified') { $kind = 'Microsoft 365 group' } elseif ($g.mailEnabled -and $g.securityEnabled) { $kind = 'Mail-enabled security' }
  elseif ($g.mailEnabled) { $kind = 'Distribution list' } else { $kind = 'Security group' }
  $mem = $null; $own = $null
  if ($__count) {
    $mem = @(Get-XdGraphAll "v1.0/groups/$($g.id)/members?`$select=id&`$top=999").Count
    if ($kind -ne 'Distribution list') { $own = @(Get-XdGraphAll "v1.0/groups/$($g.id)/owners?`$select=id").Count }
  }
  [pscustomobject]@{ Group = "$($g.displayName)"; Email = "$($g.mail)"; Kind = $kind; Members = $mem; Owners = $own
    Visibility = "$($g.visibility)"; Created = """ + _date("$g.createdDateTime") + r"""; SyncedFromAD = [bool]$g.onPremisesSyncEnabled
    Description = "$($g.description)" } }
$__out | Sort-Object Kind, Group""", COUNT="$true" if v.get("count", True) else "$false")
    return s, "Invoke-MgGraphRequest GET v1.0/groups   # + members/owners of each"


def _group_members(v, targets):
    s = tag("r_groupmembers", v) + T(r"""$__n = __NAME__
$__all = @(Get-XdGraphAll 'v1.0/groups?$select=id,displayName,mail,groupTypes,securityEnabled,mailEnabled&$top=999' | Sort-Object displayName); $__i = 0
foreach ($g in $__all) {
  $__i++; Send-XdProgress $__i $__all.Count "$($g.displayName)"
  if ($__n -and "$($g.displayName) $($g.mail)" -notlike "*$__n*") { continue }
  if (@($g.groupTypes) -contains 'Unified') { $kind = 'Microsoft 365 group' } elseif ($g.mailEnabled -and $g.securityEnabled) { $kind = 'Mail-enabled security' }
  elseif ($g.mailEnabled) { $kind = 'Distribution list' } else { $kind = 'Security group' }
  foreach ($m in @(Get-XdGraphAll "v1.0/groups/$($g.id)/members?`$select=id,displayName,mail,userPrincipalName&`$top=999")) {
    [pscustomobject]@{ Group = "$($g.displayName)"; GroupEmail = "$($g.mail)"; Kind = $kind; Member = "$($m.displayName)"
      MemberEmail = "$(if ($m.mail) { $m.mail } else { $m.userPrincipalName })"; MemberType = ("$($m.'@odata.type')" -replace '#microsoft.graph.', '') } } }""",
              NAME=q((v.get("name") or "").strip()))
    return s, "Invoke-MgGraphRequest GET v1.0/groups/<each>/members"


# --------------------------------------------------------------------------- Exchange Online

_TYPES = {"All mailboxes": "UserMailbox,SharedMailbox,RoomMailbox,EquipmentMailbox", "User mailboxes": "UserMailbox",
          "Shared mailboxes": "SharedMailbox", "Room and equipment mailboxes": "RoomMailbox,EquipmentMailbox"}


def _mbx_sizes(v, targets):
    kinds = _TYPES.get(v.get("types") or "All mailboxes", _TYPES["All mailboxes"])
    s = tag("r_mbxsize", v) + T(r"""$__arch = __ARCH__
$__all = @(Get-EXOMailbox -ResultSize Unlimited -RecipientTypeDetails __KINDS__ -Properties ProhibitSendQuota,ArchiveStatus -ErrorAction Stop); $__i = 0
$__out = foreach ($m in $__all) {
  $__i++; Send-XdProgress $__i $__all.Count "$($m.DisplayName)"
  $s = Get-EXOMailboxStatistics -Identity $m.ExchangeGuid -Properties LastLogonTime -ErrorAction SilentlyContinue
  $b = ConvertTo-XdBytes $s.TotalItemSize.Value; $d = ConvertTo-XdBytes $s.TotalDeletedItemSize.Value; $qb = ConvertTo-XdBytes $m.ProhibitSendQuota
  $pct = $(if ($qb -gt 0) { [math]::Round(100 * $b / $qb, 1) } else { $null })   # Recoverable Items has its own quota
  $row = [ordered]@{ Name = "$($m.DisplayName)"; Email = "$($m.PrimarySmtpAddress)"; Type = ("$($m.RecipientTypeDetails)" -replace 'Mailbox', '')
    SizeGB = [math]::Round($b / 1GB, 2); Items = [int64]$s.ItemCount; DeletedItemsGB = [math]::Round($d / 1GB, 2)
    QuotaGB = $(if ($qb -gt 0) { [math]::Round($qb / 1GB, 0) } else { 'Unlimited' }); PercentUsed = $pct
    LastLogon = $(if ($s.LastLogonTime) { ([datetime]$s.LastLogonTime).ToString('yyyy-MM-dd') } else { '' }) }
  if ($__arch) {
    $a = $null; if ("$($m.ArchiveStatus)" -eq 'Active') { $a = Get-EXOMailboxStatistics -Identity $m.ExchangeGuid -Archive -ErrorAction SilentlyContinue }
    $row.ArchiveGB = $(if ($a) { [math]::Round((ConvertTo-XdBytes $a.TotalItemSize.Value) / 1GB, 2) } else { $null }) }
  $row.Warning = $(if ($pct -ge 90) { 'Over 90% full' } elseif ($pct -ge 75) { 'Over 75% full' } else { '' })
  [pscustomobject]$row
}
$__out | Sort-Object SizeGB -Descending""", KINDS=kinds, ARCH="$true" if v.get("archive") else "$false")
    return s, f"Get-EXOMailbox -RecipientTypeDetails {kinds} | Get-EXOMailboxStatistics   # sizes vs. quota"


def _mbx_info(v, targets):
    kinds = _TYPES.get(v.get("types") or "All mailboxes", _TYPES["All mailboxes"])
    s = tag("r_mbxinfo", v) + T(r"""Get-EXOMailbox -ResultSize Unlimited -RecipientTypeDetails __KINDS__ -Properties WhenCreated,HiddenFromAddressListsEnabled,ArchiveStatus,LitigationHoldEnabled,RetentionPolicy,ForwardingSmtpAddress,ForwardingAddress,AuditEnabled,UsageLocation,AccountDisabled -ErrorAction Stop |
  Sort-Object DisplayName | ForEach-Object { [pscustomobject]@{ Name = "$($_.DisplayName)"; Email = "$($_.PrimarySmtpAddress)"
    Type = ("$($_.RecipientTypeDetails)" -replace 'Mailbox', ''); Created = $(try { ([datetime]$_.WhenCreated).ToString('yyyy-MM-dd') } catch { '' })
    HiddenFromGAL = [bool]$_.HiddenFromAddressListsEnabled; Archive = "$($_.ArchiveStatus)"; LitigationHold = [bool]$_.LitigationHoldEnabled
    RetentionPolicy = "$($_.RetentionPolicy)"; Forwarding = ("$($_.ForwardingSmtpAddress) $($_.ForwardingAddress)".Trim() -replace '^smtp:', '')
    Auditing = [bool]$_.AuditEnabled; SignInBlocked = [bool]$_.AccountDisabled } }""", KINDS=kinds)
    return s, f"Get-EXOMailbox -RecipientTypeDetails {kinds} -Properties WhenCreated,HiddenFromAddressListsEnabled,..."


def _archives(v, targets):
    s = tag("r_archives", v) + r"""$__all = @(Get-EXOMailbox -ResultSize Unlimited -Properties ArchiveStatus,AutoExpandingArchiveEnabled,ArchiveName -ErrorAction Stop | Where-Object { "$($_.ArchiveStatus)" -eq 'Active' }); $__i = 0
$__out = foreach ($m in $__all) {
  $__i++; Send-XdProgress $__i $__all.Count "$($m.DisplayName)"
  $a = Get-EXOMailboxStatistics -Identity $m.ExchangeGuid -Archive -ErrorAction SilentlyContinue
  $s = Get-EXOMailboxStatistics -Identity $m.ExchangeGuid -ErrorAction SilentlyContinue
  [pscustomobject]@{ Name = "$($m.DisplayName)"; Email = "$($m.PrimarySmtpAddress)"; Type = ("$($m.RecipientTypeDetails)" -replace 'Mailbox', '')
    ArchiveGB = [math]::Round((ConvertTo-XdBytes $a.TotalItemSize.Value) / 1GB, 2); ArchiveItems = [int64]$a.ItemCount
    MailboxGB = [math]::Round((ConvertTo-XdBytes $s.TotalItemSize.Value) / 1GB, 2); AutoExpanding = [bool]$m.AutoExpandingArchiveEnabled } }
$__out | Sort-Object ArchiveGB -Descending"""
    return s, "Get-EXOMailbox | Where ArchiveStatus -eq Active | Get-EXOMailboxStatistics -Archive"


def _addresses(v, targets):
    s = tag("r_addresses", v) + T(r"""$__ms = __MS__
$__all = @(Get-EXORecipient -ResultSize Unlimited -Properties EmailAddresses -ErrorAction Stop | Sort-Object DisplayName); $__i = 0
foreach ($r in $__all) {
  $__i++; if ($__i % 25 -eq 0 -or $__i -eq $__all.Count) { Send-XdProgress $__i $__all.Count "$($r.DisplayName)" }
  foreach ($a in @($r.EmailAddresses)) {
    $p, $addr = "$a" -split ':', 2
    if ($p -ne 'smtp') { continue }
    if (-not $__ms -and $addr -like '*.onmicrosoft.com') { continue }
    [pscustomobject]@{ Name = "$($r.DisplayName)"; RecipientType = "$($r.RecipientTypeDetails)"; Address = $addr
      Kind = $(if ($p -ceq 'SMTP') { 'Primary' } else { 'Alias' }); Domain = ($addr -split '@')[-1] } } }""",
              MS="$true" if v.get("onms") else "$false")
    return s, "Get-EXORecipient -ResultSize Unlimited -Properties EmailAddresses   # every SMTP address"


def _dl_members(v, targets):
    s = tag("r_dlmembers", v) + T(r"""$__n = __NAME__
$__all = @(Get-DistributionGroup -ResultSize Unlimited -ErrorAction Stop | Sort-Object DisplayName); $__i = 0
foreach ($g in $__all) {
  $__i++; Send-XdProgress $__i $__all.Count "$($g.DisplayName)"
  if ($__n -and "$($g.DisplayName) $($g.PrimarySmtpAddress)" -notlike "*$__n*") { continue }
  $mem = @(Get-DistributionGroupMember -Identity $g.ExchangeObjectId -ResultSize Unlimited -ErrorAction SilentlyContinue)
  if (-not $mem.Count) { [pscustomobject]@{ Group = "$($g.DisplayName)"; GroupEmail = "$($g.PrimarySmtpAddress)"; Member = '(no members)'; MemberEmail = ''; MemberType = '' }; continue }
  foreach ($m in $mem) { [pscustomobject]@{ Group = "$($g.DisplayName)"; GroupEmail = "$($g.PrimarySmtpAddress)"; Member = "$($m.DisplayName)"
    MemberEmail = "$($m.PrimarySmtpAddress)"; MemberType = "$($m.RecipientTypeDetails)" } } }""", NAME=q((v.get("name") or "").strip()))
    return s, "Get-DistributionGroup | Get-DistributionGroupMember"


def _subscriptions(v, targets):
    s = tag("r_subscriptions", v) + r"""$__skus = @(Get-XdSkus)
$__now = Get-Date
$__out = foreach ($c in @(Get-XdGraphAll 'v1.0/directory/subscriptions')) {
  $sku = $__skus | Where-Object { "$($_.skuId)" -eq "$($c.skuId)" } | Select-Object -First 1
  $used = if ($sku) { [int]$sku.consumedUnits } else { $null }
  $next = $null; try { if ($c.nextLifecycleDateTime) { $next = [datetime]$c.nextLifecycleDateTime } } catch { }
  $what = switch ("$($c.status)") { 'Enabled' { 'Renews or ends' } 'Warning' { 'Grace period ends' } 'Suspended' { 'Deleted on' } 'LockedOut' { 'Deleted on' } default { 'Next change' } }
  [pscustomobject]@{ License = "$($c.skuPartNumber)"; Status = "$($c.status)"; Trial = [bool]$c.isTrial
    Owned = [int]$c.totalLicenses; Assigned = $used; Free = $(if ($used -ne $null) { [int]$c.totalLicenses - $used } else { $null })
    Started = """ + _date("$c.createdDateTime") + r"""; 'Next date' = $(if ($next) { $next.ToString('yyyy-MM-dd') } else { '' })
    'What happens then' = $(if ($next) { $what } else { '' }); 'Days left' = $(if ($next) { [int][math]::Floor(($next - $__now).TotalDays) } else { $null }) }
}
$__out | Sort-Object @{ Expression = { if ($_.'Next date') { $_.'Next date' } else { '9999' } } }, License"""
    return s, "Invoke-MgGraphRequest GET v1.0/directory/subscriptions   # + v1.0/subscribedSkus for assigned counts"


def _empty_groups(v, targets):
    s = tag("r_emptygroups", v) + r"""$__all = @(Get-XdGraphAll 'v1.0/groups?$select=id,displayName,mail,groupTypes,securityEnabled,mailEnabled,createdDateTime,onPremisesSyncEnabled&$top=999'); $__i = 0
$__out = foreach ($g in $__all) {
  $__i++; Send-XdProgress $__i $__all.Count "$($g.displayName)"
  if (@($g.groupTypes) -contains 'DynamicMembership') { continue }
  $first = @((Invoke-XdGraph -Uri "v1.0/groups/$($g.id)/members?`$select=id&`$top=1").value)
  if ($first.Count) { continue }
  if (@($g.groupTypes) -contains 'Unified') { $kind = 'Microsoft 365 group' } elseif ($g.mailEnabled -and $g.securityEnabled) { $kind = 'Mail-enabled security' }
  elseif ($g.mailEnabled) { $kind = 'Distribution list' } else { $kind = 'Security group' }
  $own = if ($kind -ne 'Distribution list') { @(Get-XdGraphAll "v1.0/groups/$($g.id)/owners?`$select=id").Count } else { $null }
  [pscustomobject]@{ Group = "$($g.displayName)"; Email = "$($g.mail)"; Kind = $kind; Owners = $own
    Created = """ + _date("$g.createdDateTime") + r"""; SyncedFromAD = [bool]$g.onPremisesSyncEnabled }
}
$__out | Sort-Object Kind, Group"""
    return s, "Invoke-MgGraphRequest GET v1.0/groups   # + the first member of each (empty = none)"


# --------------------------------------------------------------------------- the list

def _new(id_, group, title, summary, builder, formats, fields=(), session="exo", **kw):
    d = {"id": id_, "cat": "reports", "group": group, "title": title, "risk": "read", "summary": summary,
         "fields": list(fields), "batch": builder, "formats": formats}
    if session != "exo":
        d["session"] = session
    d.update(kw)
    return d


def _reuse(by_id, id_, base, group, title, summary, formats, values=None, fields=None, everyone=True, **kw):
    """A report that runs an existing Check with fixed settings (its script and demo answer are reused)."""
    b = by_id[base]
    fixed = dict(values or {})
    d = {"id": id_, "cat": "reports", "group": group, "title": title, "risk": "read", "summary": summary,
         "fields": list(fields or []), "formats": formats, "base": base}
    for k in ("session", "hide_cols", "highlight", "note"):
        if b.get(k) is not None:
            d[k] = b[k]
    if b.get("batch"):
        d["batch"] = lambda v, t, b=b: b["batch"]({**v, **fixed}, None if everyone else t)
    else:
        d["custom"] = lambda ctx, v, t, emit, b=b: b["custom"](ctx, {**v, **fixed}, None if everyone else t, emit)
    d.update(kw)
    return d


WHO = ["Active employees (enabled, not guests)", "Everyone"]
MBX_TYPES = list(_TYPES)


def build(by_id):
    R = [
        # Users
        _new("r_directory", G_USERS, "Employee directory",
             "Everyone's name, email, job title, department, office, phone and manager: the company phone list. "
             "Fill in missing details in Entra ID Admin Center › Edit a user's details.",
             _directory, ALL4, [F("who", "Include", "choice", options=WHO),
                                F("licensed", "Only people with a license (leaves out service accounts)", "bool", default=True),
                                F("dept", "Department contains (optional)")], session=GRAPH),
        _reuse(by_id, "r_users", "e_users", G_USERS, "All users",
               "Every account with sign-in status, type, licenses, department and when it was created.", DATA,
               fields=[F("signin", "Include last sign-in (needs Entra ID P1, slower)", "bool", default=False)],
               values={"filter": "All users", "search": ""}),
        _new("r_inactiveusers", G_USERS, "Inactive users",
             "Members who haven't signed in for a number of days, or ever. Usually leavers whose accounts and licenses "
             "were never removed. Needs Entra ID P1 (sign-in activity).",
             _inactive_users, ALL4, [F("days", "No sign-in for at least (days)", "number", default=90),
                                     F("licensed", "Only users with a license", "bool", default=True)],
             session=GRAPH, highlight=("LastSignIn", "Never")),
        _new("r_newusers", G_USERS, "Recently created users",
             "Accounts created in the last number of days: check new starters were set up, or spot accounts nobody expected.",
             _new_users, ALL4, [F("days", "Created in the last (days)", "number", default=30)], session=GRAPH),
        _new("r_nomanager", G_USERS, "Users without a manager",
             "Licensed, enabled users with no manager set (the org chart and approval flows need one).",
             _no_manager, ALL4, session=GRAPH),
        _reuse(by_id, "r_guests", "e_guests", G_USERS, "Guest users",
               "Outside people invited into the tenant, who invited them and when they last signed in.", ALL4),
        _reuse(by_id, "r_deletedusers", "e_deleted", G_USERS, "Deleted users (can be restored)",
               "Users deleted in the last 30 days. They can still be restored (Entra ID Admin Center › Deleted users).", ALL4),
        # Licenses
        _reuse(by_id, "r_licsummary", "e_licenses", G_LIC, "License summary",
               "Every subscription: how many you own, how many are assigned and how many are free.", ALL4),
        _reuse(by_id, "r_licensed", "e_users", G_LIC, "Licensed users and their licenses",
               "Every licensed user and which licenses they have: for billing and true-ups.", DATA,
               values={"filter": "Licensed", "search": "", "signin": False}),
        _new("r_subscriptions", G_LIC, "Subscriptions and renewal dates",
             "Each license subscription with its status, whether it's a trial, how many you own and use, and the next "
             "date it renews or ends (and how many days are left). Plan renewals and spot trials about to run out.",
             _subscriptions, ALL4, session=GRAPH, highlight=("Status", "Warning")),
        _new("r_licwaste", G_LIC, "Blocked users still holding a license",
             "Accounts that can't sign in but still use a license: usually leavers. Remove the license in "
             "Entra ID Admin Center › Assign or remove licenses (or Offboard a leaver) to free it.",
             _lic_waste, ALL4, session=GRAPH, highlight=("Licenses", "*")),
        _reuse(by_id, "r_unlicensed", "e_users", G_LIC, "Unlicensed users",
               "Accounts with no license (shared mailboxes, rooms and service accounts are normal here).", DATA,
               values={"filter": "Unlicensed", "search": "", "signin": False}),
        # Security
        _reuse(by_id, "r_mfa", "e_mfareport", G_SEC, "MFA registration status",
               "Who has registered for multifactor authentication and with which methods.", ALL4,
               fields=[F("only", "Only users who haven't registered", "bool", default=False)], everyone=True),
        _reuse(by_id, "r_admins", "e_roles", G_SEC, "Admin role members",
               "Everyone who holds an admin role. Auditors ask for this one; keep Global Administrators to a few.", ALL4),
        _new("r_passwords", G_SEC, "Password age",
             "When each user last changed their password, and accounts whose password never expires.",
             _passwords, DATA, [F("older", "Only passwords older than (days, 0 = everyone)", "number", default=0)],
             session=GRAPH, highlight=("NeverExpires", True)),
        _reuse(by_id, "r_forwarding", "forwarding", G_SEC, "Email forwarding",
               "Every mailbox that forwards mail, by mailbox setting or inbox rule, with outside addresses flagged.", ALL4,
               values={"rules": True}),
        _reuse(by_id, "r_rules", "rules", G_SEC, "Inbox rules (all mailboxes)",
               "Every inbox rule in every mailbox, suspicious ones flagged. Long in big tenants.", RAW,
               values={"hidden": True, "only_sus": False, "only_enabled": False}),
        # Groups
        _new("r_groups", G_GROUPS, "All groups",
             "Every Microsoft 365 group, distribution list and security group with member and owner counts. "
             "Empty groups and groups without an owner stand out.",
             _groups, ALL4, [F("count", "Count members and owners (slower)", "bool", default=True)],
             session=GRAPH, highlight=("Members", 0)),
        _new("r_emptygroups", G_GROUPS, "Empty groups",
             "Distribution lists, Microsoft 365 groups and security groups with no members (dynamic groups are left "
             "out): usually safe to clean up. Microsoft 365 groups with no owner either are listed with Owners = 0.",
             _empty_groups, ALL4, session=GRAPH),
        _new("r_groupmembers", G_GROUPS, "Group members (every group)",
             "Each group with each of its members, one row per member.", _group_members, RAW,
             [F("name", "Only groups whose name contains (optional)")], session=GRAPH),
        _new("r_dlmembers", G_GROUPS, "Distribution list members",
             "Each distribution list (Exchange) with each member.", _dl_members, DATA,
             [F("name", "Only lists whose name contains (optional)")]),
        # Mailboxes
        _new("r_mbxsize", G_MBX, "Mailbox sizes and quota",
             "Every mailbox by size, item count, how full it is against its quota, and last sign-in. "
             "The most-asked-for Exchange report.", _mbx_sizes, ALL4,
             [F("types", "Mailboxes", "choice", options=MBX_TYPES),
              F("archive", "Include archive size (slower)", "bool", default=False)], highlight=("Warning", "*")),
        _new("r_mbxinfo", G_MBX, "Mailbox details",
             "Every mailbox's settings in one list: type, created, hidden from the address book, archive, litigation hold, "
             "retention policy, forwarding, auditing.", _mbx_info, DATA, [F("types", "Mailboxes", "choice", options=MBX_TYPES)]),
        _new("r_archives", G_MBX, "Archive mailboxes",
             "Every mailbox with an archive, its size and whether it's auto-expanding.", _archives, ALL4),
        _reuse(by_id, "r_shared", "shared", G_MBX, "Shared mailboxes",
               "Every shared mailbox with size, and which need a license (over 50 GB, archive, or hold).", ALL4),
        _reuse(by_id, "r_inactivembx", "inactive", G_MBX, "Unused mailboxes",
               "Mailboxes nobody has signed in to for a number of days.", ALL4,
               fields=[F("days", "Not used for (days)", "number", default=90),
                       F("shared", "Include shared mailboxes", "bool", default=False)],
               values={"mode": "Not used recently"}),
        _reuse(by_id, "r_recentmbx", "recent", G_MBX, "Recently created mailboxes",
               "Mailboxes, groups and contacts created in the last number of days.", ALL4,
               fields=[F("days", "Created in the last (days)", "number", default=30)]),
        _reuse(by_id, "r_perms", "perms", G_MBX, "Shared mailbox permissions",
               "Who has Full Access, Send As and Send on Behalf on every shared mailbox.", DATA),
        _reuse(by_id, "r_holds", "holds", G_MBX, "Holds",
               "Litigation holds, retention holds and delay holds on every mailbox.", DATA, values={"only": False}),
        # Email
        _new("r_addresses", G_MAIL, "Email addresses and aliases",
             "Every email address in the tenant (primary and aliases) and who it belongs to.", _addresses, RAW,
             [F("onms", "Include the @….onmicrosoft.com addresses", "bool", default=False)]),
        _reuse(by_id, "r_mobile", "mobile", G_MAIL, "Mobile devices",
               "Every phone and tablet syncing mail, with model, OS and last sync.", DATA),
        _reuse(by_id, "r_protocols", "protocols", G_MAIL, "Mail protocols (POP, IMAP, SMTP AUTH)",
               "Which mailboxes still allow older protocols. Turning them off closes common attack paths.", DATA),
        # SharePoint & OneDrive
        _reuse(by_id, "r_sites", "s_sites", G_SPO, "SharePoint sites",
               "Every site with storage used, sharing level and last change.", ALL4, values={"all": False}),
        _reuse(by_id, "r_onedrives", "s_onedrives", G_SPO, "OneDrive storage",
               "Every user's OneDrive with storage used and last change.", ALL4),
        _reuse(by_id, "r_spooverview", "s_overview", G_SPO, "SharePoint overview",
               "Tenant storage, number of sites and OneDrives, and sharing defaults on one page.", ALL4),
        # Tenant
        _reuse(by_id, "r_tenant", "tenant_overview", G_TENANT, "Exchange settings overview",
               "The tenant-wide Exchange settings on one page: archiving, auditing, forwarding, holds, domains.", ALL4),
    ]
    for r in R:
        assert callable(r.get("batch") or r.get("custom")) and isinstance(r["formats"], list), r["id"]
    return R
