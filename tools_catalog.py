"""Catalog of the Workbench's form-based tools.

Every tool is data: fields for its form, a PowerShell builder, its risk level
and how to undo it. The generic ToolPage (ui/pages/tool.py) draws the form,
asks for the right confirmation, runs it in the background and shows the
results as a sortable, exportable table. Adding a tool = adding one entry here
(plus an optional demo answer in core/demo.py).

Risk levels (shown as a badge on every tool, and they decide the confirmation):
  read     Read-only. Nothing changes.                     no confirmation
  safe     Can be undone (the undo is named).              Proceed
  caution  Hard to undo.                                   "I understand" checkbox + Proceed
  danger   Can't be undone.                                "I am aware" checkbox + type PROCEED
  tenant   Tenant-wide: affects every mailbox.             "I am aware" checkbox + type PROCEED

Builders:
  batch(values, targets) -> (script, display)     one command; returns objects (json)
  each(target, values)   -> (script, display)     run once per target; may return objects
  custom(ctx, values, targets, emit)              Python job for multi-step tools
targets is the list from the tool's "users" field, or None when "All" is ticked.
"""

import json

from .exo import q, qlist
from .psworker import PSError

RISKS = {
    "read": {"label": "Read-only", "color": "#30A46C", "text": "Read-only: nothing is changed."},
    "safe": {"label": "Can be undone", "color": "#3D85F7", "text": "This change can be undone."},
    "caution": {"label": "Hard to undo", "color": "#F76B15", "text": "This change is hard to undo. Read the note before you proceed."},
    "danger": {"label": "Can't be undone", "color": "#E5484D", "text": "This can't be undone."},
    "tenant": {"label": "Tenant-wide", "color": "#E5484D", "text": "This changes a setting for the whole tenant (every mailbox)."},
}

CATEGORIES = [
    {"key": "checks", "title": "Checks", "risk": "read",
     "blurb": "Read-only reports and lookups. Nothing is changed."},
    {"key": "changes", "title": "Everyday Changes", "risk": "safe",
     "blurb": "Common per-mailbox changes that can be undone."},
    {"key": "advanced", "title": "Advanced Fixes", "risk": "caution",
     "blurb": "Fixes that are hard or impossible to undo. Each one says so and asks you to confirm."},
    {"key": "tenant", "title": "Tenant-wide", "risk": "tenant",
     "blurb": "Settings that apply to every mailbox in the tenant. Use with care."},
    {"key": "m365", "title": "M365 Admin Center", "risk": "safe", "color": "#D6336C",
     "blurb": "Laid out like the Microsoft 365 admin center. Entries marked \u2197 open the tool in its own section "
              "(Back returns here)."},
    {"key": "entra", "title": "Entra ID Admin Center", "risk": "safe", "color": "#8E4EC6",
     "blurb": "Users, groups, passwords, licenses and MFA (Microsoft Graph). Double-click a user or group for details. "
              "Each tool shows whether it can be undone."},
    {"key": "teams", "title": "Teams Admin Center", "risk": "safe", "color": "#5B5FC7",
     "blurb": "Teams, their owners, members and channels (Microsoft Graph, the Entra ID sign-in). Each tool shows "
              "whether it can be undone."},
    {"key": "sharepoint", "title": "SharePoint & OneDrive", "risk": "safe", "color": "#12A594",
     "blurb": "OneDrive access for leavers, sites, members and sharing. Each tool shows whether it can be undone."},
    {"key": "reports", "title": "Reports", "risk": "read", "color": "#0090FF",
     "blurb": "Read-only reports to export to Excel, PDF, Word or CSV. Nothing is changed."},
]


def T(template, **kw):
    """Fill __NAME__ placeholders (avoids brace-escaping PowerShell in f-strings)."""
    for k, v in kw.items():
        template = template.replace(f"__{k}__", str(v))
    return template


def B(v):
    return "$true" if v else "$false"


def tag(tool_id, values=None):
    """First line of every tool script: lets demo mode answer it."""
    return f"# tool:{tool_id} {json.dumps(values or {}, separators=(',', ':'))}\n"


def targets_ps(targets):
    return "$null" if targets is None else qlist(targets)


def F(key, label, kind="text", **kw):
    d = {"key": key, "label": label, "kind": kind}
    d.update(kw)
    return d


# ===========================================================================
# CHECKS (read-only)
# ===========================================================================

def _perms(values, targets):
    s = tag("perms", values) + T(r"""
$__t = __TARGETS__
if ($null -eq $__t) { $__t = @(Get-Mailbox -RecipientTypeDetails SharedMailbox -ResultSize Unlimited | ForEach-Object { "$($_.PrimarySmtpAddress)" }) }
$__i = 0; foreach ($__m in $__t) { $__i++; Send-XdProgress $__i @($__t).Count "$__m"; try {
  Get-MailboxPermission -Identity $__m -ErrorAction Stop | Where-Object { -not $_.IsInherited -and "$($_.User)" -notlike 'NT AUTHORITY*' -and "$($_.User)" -notlike 'S-1-5*' } |
    ForEach-Object { [pscustomobject]@{ Mailbox = $__m; Permission = 'Full Access'; Who = "$($_.User)"; Rights = (@($_.AccessRights) -join ', ') } }
  Get-RecipientPermission -Identity $__m -ErrorAction SilentlyContinue | Where-Object { "$($_.Trustee)" -notlike 'NT AUTHORITY*' } |
    ForEach-Object { [pscustomobject]@{ Mailbox = $__m; Permission = 'Send As'; Who = "$($_.Trustee)"; Rights = (@($_.AccessRights) -join ', ') } }
  foreach ($__d in @((Get-Mailbox -Identity $__m).GrantSendOnBehalfTo)) { [pscustomobject]@{ Mailbox = $__m; Permission = 'Send on Behalf'; Who = "$__d"; Rights = 'SendOnBehalf' } }
} catch { [pscustomobject]@{ Mailbox = $__m; Permission = 'Error'; Who = $_.Exception.Message; Rights = '' } } }
""", TARGETS=targets_ps(targets))
    who = "all shared mailboxes" if targets is None else ", ".join(targets[:3]) + ("…" if len(targets) > 3 else "")
    return s, f"Get-MailboxPermission / Get-RecipientPermission / GrantSendOnBehalfTo   # {who}"


def _forwarding(values, targets):
    s = tag("forwarding", values) + T(r"""
$__dom = @(Get-AcceptedDomain | ForEach-Object { "$($_.DomainName)".ToLower() })
function __IsExt($a) { $s = ("$a" -replace '^smtp:', ''); if ($s -notmatch '@') { return $false }; return -not ($__dom -contains $s.Split('@')[1].ToLower()) }
$__t = __TARGETS__
$__mbx = @(if ($null -eq $__t) { Get-Mailbox -ResultSize Unlimited -RecipientTypeDetails UserMailbox,SharedMailbox } else { $__t | ForEach-Object { Get-Mailbox -Identity $_ } }); $__i = 0
foreach ($m in $__mbx) {
  $__i++; Send-XdProgress $__i $__mbx.Count "$($m.DisplayName)"
  $smtp = "$($m.PrimarySmtpAddress)"
  if ($m.ForwardingSmtpAddress -or $m.ForwardingAddress) {
    $t = if ($m.ForwardingSmtpAddress) { "$($m.ForwardingSmtpAddress)" -replace '^smtp:', '' } else { "$($m.ForwardingAddress)" }
    [pscustomobject]@{ Mailbox = $smtp; Source = 'Mailbox forwarding'; Rule = ''; Target = $t; KeepsCopy = [bool]$m.DeliverToMailboxAndForward; Enabled = $true; External = (__IsExt $t) }
  }
  if (__RULES__) {
    foreach ($r in @(Get-InboxRule -Mailbox $smtp -ErrorAction SilentlyContinue | Where-Object { $_.ForwardTo -or $_.ForwardAsAttachmentTo -or $_.RedirectTo })) {
      $tg = @(@($r.ForwardTo) + @($r.ForwardAsAttachmentTo) + @($r.RedirectTo) | Where-Object { $_ } | ForEach-Object { $x = "$_"; if ($x -match '\[SMTP:([^\]]+)\]') { $matches[1] } else { $x } })
      [pscustomobject]@{ Mailbox = $smtp; Source = 'Inbox rule'; Rule = "$($r.Name)"; Target = ($tg -join '; '); KeepsCopy = (-not $r.RedirectTo); Enabled = [bool]$r.Enabled; External = [bool](@($tg | Where-Object { __IsExt $_ }).Count) }
    }
  }
}
""", TARGETS=targets_ps(targets), RULES=B(values.get("rules", True)))
    return s, "Get-Mailbox | ForwardingSmtpAddress, ForwardingAddress" + (" ; Get-InboxRule (ForwardTo, RedirectTo)" if values.get("rules", True) else "")


def _trace(values, targets):
    days = max(1, min(10, int(values.get("days") or 2)))
    s = tag("trace", values) + T(r"""
$__p = @{ StartDate = (Get-Date).AddDays(-__DAYS__); EndDate = (Get-Date) }
if (__SENDER__) { $__p.SenderAddress = __SENDER__ }
if (__RECIP__) { $__p.RecipientAddress = __RECIP__ }
$__cmd = if (Get-Command Get-MessageTraceV2 -ErrorAction SilentlyContinue) { 'Get-MessageTraceV2' } else { 'Get-MessageTrace' }
& $__cmd @__p | Select-Object -First __MAX__ | ForEach-Object {
  [pscustomobject]@{ Received = $(try { ([datetime]$_.Received).ToString('yyyy-MM-dd HH:mm') } catch { "$($_.Received)" }); Sender = "$($_.SenderAddress)"
    Recipient = "$($_.RecipientAddress)"; Subject = "$($_.Subject)"; Status = "$($_.Status)"; SizeKB = [math]::Round([double]$_.Size / 1KB, 1) } }
""", DAYS=days, SENDER=q(values.get("sender", "").strip()), RECIP=q(values.get("recipient", "").strip()),
          MAX=int(values.get("max") or 500))
    parts = [f"-StartDate (Get-Date).AddDays(-{days})"]
    if values.get("sender"):
        parts.append(f"-SenderAddress {values['sender']}")
    if values.get("recipient"):
        parts.append(f"-RecipientAddress {values['recipient']}")
    return s, "Get-MessageTraceV2 " + " ".join(parts)


def _groups(values, targets):
    g = (values.get("group") or "").strip()
    m365 = values.get("gtype") == "Microsoft 365 groups"
    if g and m365:
        s = tag("groups", values) + T(r"""Get-UnifiedGroupLinks -Identity __G__ -LinkType Members -ResultSize Unlimited | ForEach-Object {
  [pscustomobject]@{ Group = __G__; Member = "$($_.DisplayName)"; Email = "$($_.PrimarySmtpAddress)"; Type = "$($_.RecipientTypeDetails)" } }""", G=q(g))
        return s, f"Get-UnifiedGroupLinks -Identity {g} -LinkType Members"
    if g:
        s = tag("groups", values) + T(r"""Get-DistributionGroupMember -Identity __G__ -ResultSize Unlimited | ForEach-Object {
  [pscustomobject]@{ Group = __G__; Member = "$($_.DisplayName)"; Email = "$($_.PrimarySmtpAddress)"; Type = "$($_.RecipientTypeDetails)" } }""", G=q(g))
        return s, f"Get-DistributionGroupMember -Identity {g} -ResultSize Unlimited"
    if m365:
        s = tag("groups", values) + r"""Get-UnifiedGroup -ResultSize Unlimited | ForEach-Object {
  [pscustomobject]@{ Group = "$($_.DisplayName)"; Email = "$($_.PrimarySmtpAddress)"; Members = $_.GroupMemberCount; Owners = (@($_.ManagedBy) -join '; '); Privacy = "$($_.AccessType)"; Hidden = [bool]$_.HiddenFromAddressListsEnabled } }"""
        return s, "Get-UnifiedGroup -ResultSize Unlimited"
    s = tag("groups", values) + T(r"""Get-DistributionGroup -ResultSize Unlimited | ForEach-Object {
  [pscustomobject]@{ Group = "$($_.DisplayName)"; Email = "$($_.PrimarySmtpAddress)"; Type = "$($_.RecipientTypeDetails)"
    Members = $(if (__COUNT__) { @(Get-DistributionGroupMember -Identity "$($_.Guid)" -ResultSize Unlimited).Count } else { '' })
    Owners = (@($_.ManagedBy) -join '; '); ExternalSenders = (-not $_.RequireSenderAuthenticationEnabled) } }""",
                                         COUNT=B(values.get("count")))
    return s, "Get-DistributionGroup -ResultSize Unlimited" + (" ; Get-DistributionGroupMember (counts)" if values.get("count") else "")


def _oof(values, targets):
    s = tag("oof", values) + T(r"""
$__t = __TARGETS__
if ($null -eq $__t) { $__t = @(Get-Mailbox -ResultSize Unlimited -RecipientTypeDetails UserMailbox,SharedMailbox | ForEach-Object { "$($_.PrimarySmtpAddress)" }) }
$__i = 0; foreach ($__m in $__t) { $__i++; Send-XdProgress $__i @($__t).Count "$__m"; try {
  $a = Get-MailboxAutoReplyConfiguration -Identity $__m -ErrorAction Stop
  if (__ONLYON__ -and "$($a.AutoReplyState)" -eq 'Disabled') { continue }
  $sch = "$($a.AutoReplyState)" -eq 'Scheduled'
  [pscustomobject]@{ Mailbox = $__m; State = "$($a.AutoReplyState)"; Start = $(if ($sch) { "$($a.StartTime)" } else { '' }); End = $(if ($sch) { "$($a.EndTime)" } else { '' })
    ExternalAudience = "$($a.ExternalAudience)"; Message = (("$($a.InternalMessage)" -replace '<[^>]+>', ' ' -replace '&nbsp;', ' ' -replace '\s+', ' ').Trim()) }
} catch { [pscustomobject]@{ Mailbox = $__m; State = 'Error'; Message = $_.Exception.Message } } }
""", TARGETS=targets_ps(targets), ONLYON=B(values.get("only_on", True)))
    return s, "Get-MailboxAutoReplyConfiguration" + ("   # everyone" if targets is None else "")


def _mobile(values, targets):
    if targets is None:
        s = tag("mobile", values) + r"""Get-MobileDevice -ResultSize Unlimited | ForEach-Object {
  [pscustomobject]@{ Mailbox = "$($_.UserDisplayName)"; Device = "$($_.FriendlyName)"; Model = "$($_.DeviceModel)"; OS = "$($_.DeviceOS)"
    FirstSync = $(try { ([datetime]$_.FirstSyncTime).ToString('yyyy-MM-dd') } catch { '' }); Access = "$($_.DeviceAccessState)"; Identity = "$($_.Identity)" } }"""
        return s, "Get-MobileDevice -ResultSize Unlimited"
    s = tag("mobile", values) + T(r"""foreach ($__m in __TARGETS__) { try {
  Get-MobileDeviceStatistics -Mailbox $__m -ErrorAction Stop | ForEach-Object {
    [pscustomobject]@{ Mailbox = $__m; Device = "$($_.DeviceFriendlyName)"; Model = "$($_.DeviceModel)"; OS = "$($_.DeviceOS)"
      LastSync = $(try { ([datetime]$_.LastSuccessSync).ToString('yyyy-MM-dd HH:mm') } catch { "$($_.LastSuccessSync)" }); Status = "$($_.Status)"
      Access = "$($_.DeviceAccessState)"; Identity = "$($_.Identity)" } }
} catch { [pscustomobject]@{ Mailbox = $__m; Device = 'Error'; Model = $_.Exception.Message } } }""", TARGETS=targets_ps(targets))
    return s, "Get-MobileDeviceStatistics -Mailbox " + ", ".join(targets[:3])


CAL_LOOKUP = r"""$__cal = (Get-MailboxFolderStatistics -Identity $__m -FolderScope Calendar -ErrorAction Stop | Where-Object { $_.FolderType -eq 'Calendar' } | Select-Object -First 1).Name
$__fid = '{0}:\{1}' -f $__m, $__cal"""


def _calperms(values, targets):
    s = tag("calperms", values) + T(r"""foreach ($__m in __TARGETS__) { try {
__CAL__
  Get-MailboxFolderPermission -Identity $__fid -ErrorAction Stop | ForEach-Object {
    [pscustomobject]@{ Mailbox = $__m; Folder = $__cal; User = "$($_.User)"; AccessRights = (@($_.AccessRights) -join ', '); Flags = "$($_.SharingPermissionFlags)" } }
} catch { [pscustomobject]@{ Mailbox = $__m; Folder = 'Error'; User = $_.Exception.Message } } }""",
                                     TARGETS=targets_ps(targets), CAL=CAL_LOOKUP)
    return s, "Get-MailboxFolderPermission <mailbox>:\\Calendar   # " + ", ".join(targets[:3])


def _holds(values, targets):
    s = tag("holds", values) + T(r"""$__org = @((Get-OrganizationConfig).InPlaceHolds | ForEach-Object { "$_" })
Get-Mailbox -ResultSize Unlimited -RecipientTypeDetails UserMailbox,SharedMailbox | ForEach-Object {
  $any = $_.LitigationHoldEnabled -or @($_.InPlaceHolds).Count -or $_.ComplianceTagHoldApplied -or $_.DelayHoldApplied -or $_.RetentionHoldEnabled
  if (__ONLY__ -and -not $any) { return }
  [pscustomobject]@{ Mailbox = "$($_.PrimarySmtpAddress)"; Name = "$($_.DisplayName)"; LitigationHold = [bool]$_.LitigationHoldEnabled
    LitigationDays = "$($_.LitigationHoldDuration)"; MailboxHolds = (@($_.InPlaceHolds) -join '; '); LabelHold = [bool]$_.ComplianceTagHoldApplied
    DelayHold = [bool]$_.DelayHoldApplied; RetentionHold = [bool]$_.RetentionHoldEnabled; RetentionPolicy = "$($_.RetentionPolicy)"; OrgWideHolds = ($__org -join '; ') } }""",
                               ONLY=B(values.get("only", False)))
    return s, "Get-OrganizationConfig | fl InPlaceHolds ; Get-Mailbox -ResultSize Unlimited | fl *Hold*, InPlaceHolds, RetentionPolicy"


QUAR_TYPES = ["All", "Spam", "HighConfPhish", "Phish", "Malware", "Bulk", "TransportRule"]


def _quarantine(values, targets):
    days = max(1, min(30, int(values.get("days") or 3)))
    typ = values.get("qtype") or "All"
    s = tag("quarantine", values) + T(r"""$__p = @{ StartReceivedDate = (Get-Date).AddDays(-__DAYS__); EndReceivedDate = (Get-Date); PageSize = 1000 }
if (__TYPE__ -ne 'All') { $__p.QuarantineTypes = __TYPE__ }
if (__RECIP__) { $__p.RecipientAddress = __RECIP__ }
if (__SENDER__) { $__p.SenderAddress = __SENDER__ }
Get-QuarantineMessage @__p | ForEach-Object {
  [pscustomobject]@{ Received = $(try { ([datetime]$_.ReceivedTime).ToString('yyyy-MM-dd HH:mm') } catch { "$($_.ReceivedTime)" }); Sender = "$($_.SenderAddress)"
    Recipient = (@($_.RecipientAddress) -join '; '); Subject = "$($_.Subject)"; Reason = "$($_.QuarantineTypes)"; Released = "$($_.ReleaseStatus)"
    Expires = $(try { ([datetime]$_.Expires).ToString('yyyy-MM-dd') } catch { '' }); Identity = "$($_.Identity)" } }""",
                                    DAYS=days, TYPE=q(typ), RECIP=q((values.get("recipient") or "").strip()),
                                    SENDER=q((values.get("sender") or "").strip()))
    return s, f"Get-QuarantineMessage -StartReceivedDate (Get-Date).AddDays(-{days})" + ("" if typ == "All" else f" -QuarantineTypes {typ}")


def _shared(values, targets):
    s = tag("shared", values) + r"""$__all = @(Get-Mailbox -RecipientTypeDetails SharedMailbox -ResultSize Unlimited); $__i = 0
$__all | ForEach-Object {
  $__i++; Send-XdProgress $__i $__all.Count "$($_.DisplayName)"
  $st = Get-MailboxStatistics -Identity "$($_.ExchangeGuid)" -ErrorAction SilentlyContinue
  $b = ConvertTo-XdBytes $st.TotalItemSize
  $n = @()
  if ($b -gt 50GB) { $n += 'Over 50 GB: needs a license' }
  if ("$($_.ArchiveStatus)" -eq 'Active') { $n += 'Has an archive: needs a license' }
  if ($_.LitigationHoldEnabled) { $n += 'Litigation hold: needs a license' }
  [pscustomobject]@{ Mailbox = "$($_.PrimarySmtpAddress)"; Name = "$($_.DisplayName)"; SizeGB = [math]::Round($b / 1GB, 2); Items = $st.ItemCount
    Archive = "$($_.ArchiveStatus)"; LitigationHold = [bool]$_.LitigationHoldEnabled; Hidden = [bool]$_.HiddenFromAddressListsEnabled
    LastSignIn = $(if ($st.LastLogonTime) { try { ([datetime]$st.LastLogonTime).ToString('yyyy-MM-dd') } catch { '' } } else { 'Never' }); LicenseNotes = ($n -join '; ') } }"""
    return s, "Get-Mailbox -RecipientTypeDetails SharedMailbox | Get-MailboxStatistics"


def _tenant_overview(values, targets):
    s = tag("tenant_overview", values) + r"""$o = Get-OrganizationConfig
$f = Get-HostedOutboundSpamFilterPolicy -Identity Default -ErrorAction SilentlyContinue
[pscustomobject]@{ Setting = 'Organization'; Value = "$($o.DisplayName) ($($o.Name))" }
[pscustomobject]@{ Setting = 'Accepted domains'; Value = (@(Get-AcceptedDomain | ForEach-Object { "$($_.DomainName)" }) -join ', ') }
[pscustomobject]@{ Setting = 'Auto-expanding archiving (whole tenant)'; Value = "$($o.AutoExpandingArchiveEnabled)" }
[pscustomobject]@{ Setting = 'Auto-enable archive at 90% full'; Value = "$($o.AutoEnableArchiveMailbox)" }
[pscustomobject]@{ Setting = 'Mailbox auditing'; Value = $(if ($o.AuditDisabled) { 'Off' } else { 'On' }) }
[pscustomobject]@{ Setting = 'External auto-forwarding (Default outbound policy)'; Value = "$($f.AutoForwardingMode)" }
[pscustomobject]@{ Setting = 'Org-wide retention holds'; Value = (@($o.InPlaceHolds) -join '; ') }
[pscustomobject]@{ Setting = 'Modern authentication'; Value = "$($o.OAuth2ClientProfileEnabled)" }
[pscustomobject]@{ Setting = 'Customer Lockbox'; Value = "$($o.CustomerLockBoxEnabled)" }"""
    return s, "Get-OrganizationConfig ; Get-HostedOutboundSpamFilterPolicy Default ; Get-AcceptedDomain"


RULES_BATCH = r"""
$__dom = __DOMS__
function __IsExt($a) { $x = ("$a" -replace '^smtp:', ''); if ($x -match '\[SMTP:([^\]]+)\]') { $x = $matches[1] }; if ($x -notmatch '@') { return $false }; return -not ($__dom -contains $x.Split('@')[1].ToLower()) }
function __Addr($list) { @($list | Where-Object { $_ } | ForEach-Object { $x = "$_"; if ($x -match '\[SMTP:([^\]]+)\]') { $matches[1] } elseif ($x -match '\[EX:') { ($x -split ' \[')[0].Trim('"') } else { $x } }) }
$__hid = @{}
if (__HIDDEN__ -and (Get-Command Get-InboxRule).Parameters.ContainsKey('IncludeHidden')) { $__hid.IncludeHidden = $true }
foreach ($__m in __BATCH__) { try {
  foreach ($r in @(Get-InboxRule -Mailbox $__m @__hid -ErrorAction Stop)) {
    $act = @()
    if ($r.DeleteMessage) { $act += 'Delete' }
    if ($r.SoftDeleteMessage) { $act += 'Soft delete' }
    if ($r.MoveToFolder) { $act += "Move to $($r.MoveToFolder)" }
    if ($r.CopyToFolder) { $act += "Copy to $($r.CopyToFolder)" }
    if ($r.MarkAsRead) { $act += 'Mark as read' }
    if ($r.ForwardTo) { $act += 'Forward' }
    if ($r.ForwardAsAttachmentTo) { $act += 'Forward as attachment' }
    if ($r.RedirectTo) { $act += 'Redirect' }
    if ($r.MarkImportance) { $act += "Importance $($r.MarkImportance)" }
    $tg = __Addr (@($r.ForwardTo) + @($r.ForwardAsAttachmentTo) + @($r.RedirectTo))
    $cond = @()
    if ($r.From) { $cond += 'From: ' + ((__Addr $r.From) -join ', ') }
    if ($r.SubjectContainsWords) { $cond += 'Subject has: ' + (@($r.SubjectContainsWords) -join ', ') }
    if ($r.SubjectOrBodyContainsWords) { $cond += 'Subject/body has: ' + (@($r.SubjectOrBodyContainsWords) -join ', ') }
    if ($r.BodyContainsWords) { $cond += 'Body has: ' + (@($r.BodyContainsWords) -join ', ') }
    if ($r.FromAddressContainsWords) { $cond += 'Sender has: ' + (@($r.FromAddressContainsWords) -join ', ') }
    if ($r.SentTo) { $cond += 'Sent to: ' + ((__Addr $r.SentTo) -join ', ') }
    $nm = "$($r.Name)"
    $why = @()
    if ($nm -match '^[\W_\s]*$' -or $nm.Trim().Length -le 1) { $why += 'Name is only dots or symbols' }
    if (@($tg | Where-Object { __IsExt $_ }).Count) { $why += 'Sends mail outside the company' }
    if ($r.DeleteMessage -or $r.SoftDeleteMessage) { $why += 'Deletes messages' }
    if ("$($r.MoveToFolder)" -match 'RSS|Conversation History|Junk|Deleted Items|Sync Issues|Notes|Outbox') { $why += "Hides mail in $($r.MoveToFolder)" }
    if ($r.MarkAsRead -and ($r.MoveToFolder -or $r.DeleteMessage)) { $why += 'Marks as read and hides it' }
    $kw = (@($r.SubjectContainsWords) + @($r.SubjectOrBodyContainsWords) + @($r.BodyContainsWords)) -join ' '
    if ($kw -match 'invoice|payment|wire|bank|\bach\b|password|verify|payroll|w-?2|remit|security|phish|hack|compromis|fraud|suspicious') { $why += 'Filters payment or security keywords' }
    [pscustomobject]@{ Mailbox = $__m; Rule = $nm; Enabled = [bool]$r.Enabled; Priority = $r.Priority; Conditions = ($cond -join ' | ')
      Actions = ($act -join ', '); Target = ($tg -join '; '); StopProcessing = [bool]$r.StopProcessingRules
      Suspicious = ($why -join '; '); RuleIdentity = "$($r.RuleIdentity)" }
  }
} catch { [pscustomobject]@{ Mailbox = $__m; Rule = '(couldn''t read rules)'; Enabled = $false; Actions = $_.Exception.Message; Suspicious = ''; RuleIdentity = '' } } }
"""


def _rules(ctx, v, targets, emit):
    """All mailbox rules: every mailbox, in batches so progress shows and big tenants don't time out."""
    from .workflows import require_exo
    require_exo(ctx)
    if targets is None:
        res = ctx.run(ctx.exo, (tag("rules_list", v) + "Get-Mailbox -ResultSize Unlimited -RecipientTypeDetails UserMailbox,SharedMailbox | "
                                "ForEach-Object { [pscustomobject]@{ Smtp = \"$($_.PrimarySmtpAddress)\" } }",
                                "Get-Mailbox -ResultSize Unlimited -RecipientTypeDetails UserMailbox,SharedMailbox"),
                      json_out=True, timeout=1800, quiet=True)
        targets = [r.get("Smtp") for r in res.items() if r.get("Smtp")]
        ctx.log(f"Reading inbox rules for {len(targets)} mailboxes.")
    doms = ctx.run(ctx.exo, (tag("rules_domains", v) + "Get-AcceptedDomain | ForEach-Object { [pscustomobject]@{ D = \"$($_.DomainName)\".ToLower() } }",
                             "Get-AcceptedDomain"), json_out=True, quiet=True)
    doms = [d.get("D") for d in doms.items() if d.get("D")]
    size = 10
    found = sus = 0
    for i in range(0, len(targets), size):
        ctx.check()
        batch = targets[i:i + size]
        ctx.progress(i, len(targets), f"Inbox rules: mailboxes {i + 1}\u2013{min(i + size, len(targets))} of {len(targets)}")
        script = tag("rules", v) + T(RULES_BATCH, DOMS=qlist(doms) if doms else "@()", BATCH=qlist(batch),
                                     HIDDEN=B(v.get("hidden", True)))
        res = ctx.run(ctx.exo, (script, f"Get-InboxRule -Mailbox <{len(batch)} mailboxes>" + (" -IncludeHidden" if v.get("hidden", True) else "")),
                      json_out=True, timeout=1800, quiet=i > 0, kb_op="rules")
        for row in res.items():
            if v.get("only_sus") and not row.get("Suspicious"):
                continue
            if v.get("only_enabled") and not row.get("Enabled"):
                continue
            found += 1
            sus += 1 if row.get("Suspicious") else 0
            emit(row)
    ctx.log(f"Inbox rules: {found} rule(s), {sus} flagged as suspicious.", "warn" if sus else "ok")


INACTIVE_LIST = r"""
$__types = if (__SHARED__) { 'UserMailbox','SharedMailbox' } else { 'UserMailbox' }
Get-Mailbox -ResultSize Unlimited -RecipientTypeDetails $__types | ForEach-Object {
  [pscustomobject]@{ Guid = "$($_.ExchangeGuid)"; Smtp = "$($_.PrimarySmtpAddress)"; Name = "$($_.DisplayName)"
    Type = "$($_.RecipientTypeDetails)"; Hidden = [bool]$_.HiddenFromAddressListsEnabled
    Created = $(try { ([datetime]$_.WhenCreated).ToString('yyyy-MM-dd') } catch { '' }) } }
"""

INACTIVE_STATS = r"""
foreach ($__id in __BATCH__) { try {
  $s = Get-MailboxStatistics -Identity $__id -ErrorAction Stop
  $t = @($s.LastUserActionTime, $s.LastLogonTime) | Where-Object { $_ } | ForEach-Object { [datetime]$_ } | Sort-Object -Descending | Select-Object -First 1
  [pscustomobject]@{ Guid = $__id; LastUsed = $(if ($t) { $t.ToString('yyyy-MM-dd') } else { '' })
    SizeGB = [math]::Round((ConvertTo-XdBytes $s.TotalItemSize) / 1GB, 2) }
} catch { [pscustomobject]@{ Guid = $__id; LastUsed = ''; SizeGB = $null; Error = $_.Exception.Message } } }
"""

INACTIVE_DELETED = r"""
Get-Mailbox -InactiveMailboxOnly -ResultSize Unlimited | ForEach-Object {
  [pscustomobject]@{ Mailbox = "$($_.PrimarySmtpAddress)"; Name = "$($_.DisplayName)"; Type = 'Inactive (deleted user)'
    LastUsed = ''; DaysIdle = $null; SizeGB = $null
    Deleted = $(try { ([datetime]$_.WhenSoftDeleted).ToString('yyyy-MM-dd') } catch { "$($_.WhenSoftDeleted)" })
    LitigationHold = [bool]$_.LitigationHoldEnabled; Holds = (@($_.InPlaceHolds) -join '; '); Hidden = $true } }
"""


def _inactive(ctx, v, targets, emit):
    """Unused mailboxes (no sign-in or activity in N days) or inactive mailboxes (deleted users kept by a hold)."""
    from datetime import datetime
    from .workflows import require_exo
    require_exo(ctx)
    if v.get("mode", "").startswith("Inactive"):
        res = ctx.run(ctx.exo, (tag("inactive_deleted", v) + INACTIVE_DELETED, "Get-Mailbox -InactiveMailboxOnly -ResultSize Unlimited"),
                      json_out=True, timeout=1800, kb_op="inactive")
        rows = res.items()
        for r in rows:
            emit(r)
        ctx.log(f"Inactive mailboxes: {len(rows)}. They stay until every hold on them is removed.", "ok")
        return
    try:
        days = max(1, int(v.get("days") or 90))
    except ValueError:
        days = 90
    res = ctx.run(ctx.exo, (tag("inactive_list", v) + T(INACTIVE_LIST, SHARED=B(v.get("shared"))),
                            "Get-Mailbox -ResultSize Unlimited -RecipientTypeDetails UserMailbox" + (",SharedMailbox" if v.get("shared") else "")),
                  json_out=True, timeout=1800)
    mbxs = {m["Guid"]: m for m in res.items() if m.get("Guid")}
    guids = list(mbxs)
    ctx.log(f"Checking when {len(guids)} mailboxes were last used (about 1 second per mailbox).")
    today = datetime.now()
    size = 20
    found = 0
    for i in range(0, len(guids), size):
        ctx.check()
        batch = guids[i:i + size]
        ctx.progress(i, len(guids), f"Last used: mailboxes {i + 1}–{min(i + size, len(guids))} of {len(guids)}")
        st = ctx.run(ctx.exo, (tag("inactive_stats", v) + T(INACTIVE_STATS, BATCH=qlist(batch)),
                               f"Get-MailboxStatistics <{len(batch)} mailboxes> | LastUserActionTime, LastLogonTime"),
                     json_out=True, timeout=1800, quiet=i > 0, kb_op="inactive")
        for s in st.items():
            m = mbxs.get(s.get("Guid"))
            if not m:
                continue
            last = s.get("LastUsed") or ""
            idle = None
            if last:
                try:
                    idle = (today - datetime.strptime(last[:10], "%Y-%m-%d")).days
                except ValueError:
                    idle = None
            if idle is not None and idle < days:
                continue
            found += 1
            emit({"Mailbox": m["Smtp"], "Name": m["Name"], "Type": m["Type"], "LastUsed": last or "Never",
                  "DaysIdle": idle, "SizeGB": s.get("SizeGB"), "Created": m.get("Created"), "Hidden": m.get("Hidden")})
    ctx.log(f"{found} mailbox(es) not used in {days} days.", "warn" if found else "ok")


# ===========================================================================
# EVERYDAY CHANGES (can be undone) - "each" builders run once per target
# ===========================================================================

def _grant_fa(t, v):
    return (tag("grant_fa", v) + f"Add-MailboxPermission -Identity {q(t)} -User {q(v['user'])} -AccessRights FullAccess -InheritanceType All "
            f"-AutoMapping {B(v.get('automap', True))} -Confirm:$false -ErrorAction Stop | Out-Null",
            f"Add-MailboxPermission -Identity {t} -User {v['user']} -AccessRights FullAccess -AutoMapping {B(v.get('automap', True))}")


def _remove_fa(t, v):
    return (tag("remove_fa", v) + f"Remove-MailboxPermission -Identity {q(t)} -User {q(v['user'])} -AccessRights FullAccess "
            "-InheritanceType All -Confirm:$false -ErrorAction Stop",
            f"Remove-MailboxPermission -Identity {t} -User {v['user']} -AccessRights FullAccess -Confirm:$false")


def _send_as(t, v):
    verb = "Add" if v.get("action", "Grant") == "Grant" else "Remove"
    return (tag("send_as", v) + f"{verb}-RecipientPermission -Identity {q(t)} -Trustee {q(v['user'])} -AccessRights SendAs -Confirm:$false -ErrorAction Stop | Out-Null",
            f"{verb}-RecipientPermission -Identity {t} -Trustee {v['user']} -AccessRights SendAs")


def _send_behalf(t, v):
    op = "Add" if v.get("action", "Grant") == "Grant" else "Remove"
    return (tag("send_behalf", v) + f"Set-Mailbox -Identity {q(t)} -GrantSendOnBehalfTo @{{{op} = {q(v['user'])}}} -ErrorAction Stop",
            f"Set-Mailbox -Identity {t} -GrantSendOnBehalfTo @{{{op}='{v['user']}'}}")


def _oof_set(t, v):
    state = v.get("state", "Enabled")
    if state == "Disabled":
        return (tag("oof_set", v) + f"Set-MailboxAutoReplyConfiguration -Identity {q(t)} -AutoReplyState Disabled -ErrorAction Stop",
                f"Set-MailboxAutoReplyConfiguration -Identity {t} -AutoReplyState Disabled")
    parts = [f"-AutoReplyState {state}"]
    if state == "Scheduled":
        parts += [f"-StartTime (Get-Date {q(v.get('start'))})", f"-EndTime (Get-Date {q(v.get('end'))})"]
    internal = v.get("internal") or "I'm out of the office."
    external = v.get("external") or internal
    parts += [f"-InternalMessage {q(internal)}", f"-ExternalMessage {q(external)}",
              f"-ExternalAudience {v.get('audience', 'All')}"]
    return (tag("oof_set", v) + f"Set-MailboxAutoReplyConfiguration -Identity {q(t)} " + " ".join(parts) + " -ErrorAction Stop",
            f"Set-MailboxAutoReplyConfiguration -Identity {t} -AutoReplyState {state} -ExternalAudience {v.get('audience', 'All')} ...")


CAL_LEVELS = ["Reviewer", "Editor", "Author", "PublishingEditor", "Owner", "NonEditingAuthor", "Contributor",
              "LimitedDetails", "AvailabilityOnly", "None"]


def _cal_set(t, v):
    action = v.get("action", "Add or change")
    if action == "Remove":
        body = f"Remove-MailboxFolderPermission -Identity $__fid -User {q(v['user'])} -Confirm:$false -ErrorAction Stop"
        disp = f"Remove-MailboxFolderPermission -Identity {t}:\\Calendar -User {v['user']}"
    else:
        lvl = v.get("level", "Reviewer")
        body = (f"try {{ Add-MailboxFolderPermission -Identity $__fid -User {q(v['user'])} -AccessRights {lvl} -ErrorAction Stop | Out-Null }}\n"
                "catch { if (\"$_\" -match 'existing permission entry|already') {\n"
                f"  Write-Warning 'Workbench: an entry already exists; changing it instead (known fix).'\n"
                f"  Set-MailboxFolderPermission -Identity $__fid -User {q(v['user'])} -AccessRights {lvl} -ErrorAction Stop | Out-Null }} else {{ throw }} }}")
        disp = f"Add-MailboxFolderPermission -Identity {t}:\\Calendar -User {v['user']} -AccessRights {lvl}   # Set- if it exists"
    return tag("cal_set", v) + f"$__m = {q(t)}\n" + CAL_LOOKUP + "\n" + body, disp


ALIAS_LIST = r"""$__mb = Get-Mailbox -Identity __ID__ -ErrorAction Stop
foreach ($a in @($__mb.EmailAddresses)) {
  $p, $addr = "$a" -split ':', 2
  [pscustomobject]@{ Address = $addr
    Kind = $(if ($p -ceq 'SMTP') { 'Primary (reply-to)' } elseif ($p -eq 'smtp') { 'Alias' } else { $p.ToUpper() + ' (system)' })
    Domain = $(if ($addr -like '*@*') { ($addr -split '@')[-1] } else { '' }) } }"""


def _alias(t, v):
    action = v.get("action") or "Show current addresses"
    listing = ALIAS_LIST.replace("__ID__", q(t))
    if action.startswith("Show"):
        return tag("alias", v) + listing, f"(Get-Mailbox -Identity {t}).EmailAddresses"
    op = "Add" if action == "Add" else "Remove"
    addrs = [a.strip() for a in (v.get("addresses") or "").replace(",", "\n").splitlines() if a.strip()]
    lst = ",".join(q("smtp:" + a) for a in addrs)
    return (tag("alias", v) + f"Set-Mailbox -Identity {q(t)} -EmailAddresses @{{{op} = {lst}}} -ErrorAction Stop\n" + listing,
            f"Set-Mailbox -Identity {t} -EmailAddresses @{{{op}={', '.join('smtp:' + a for a in addrs)}}}")


def _group_member(t, v):
    g = v.get("group", "")
    m365 = v.get("gtype") == "Microsoft 365 group"
    add = v.get("action", "Add") == "Add"
    if m365:
        verb = "Add" if add else "Remove"
        extra = "" if add else " -Confirm:$false"
        return (tag("group_member", v) + f"{verb}-UnifiedGroupLinks -Identity {q(g)} -LinkType Members -Links {q(t)}{extra} -ErrorAction Stop",
                f"{verb}-UnifiedGroupLinks -Identity {g} -LinkType Members -Links {t}")
    if add:
        return (tag("group_member", v) + f"Add-DistributionGroupMember -Identity {q(g)} -Member {q(t)} -BypassSecurityGroupManagerCheck -ErrorAction Stop",
                f"Add-DistributionGroupMember -Identity {g} -Member {t}")
    return (tag("group_member", v) + f"Remove-DistributionGroupMember -Identity {q(g)} -Member {q(t)} -BypassSecurityGroupManagerCheck -Confirm:$false -ErrorAction Stop",
            f"Remove-DistributionGroupMember -Identity {g} -Member {t}")


def _gal(t, v):
    hide = v.get("action", "Hide") == "Hide"
    return (tag("gal", v) + f"Set-Mailbox -Identity {q(t)} -HiddenFromAddressListsEnabled {B(hide)} -ErrorAction Stop",
            f"Set-Mailbox -Identity {t} -HiddenFromAddressListsEnabled {B(hide)}")


def _fwd_set(t, v):
    to = (v.get("to") or "").strip()
    if not to:
        return (tag("fwd_set", v) + f"Set-Mailbox -Identity {q(t)} -ForwardingSmtpAddress $null -ForwardingAddress $null -DeliverToMailboxAndForward $false -ErrorAction Stop",
                f"Set-Mailbox -Identity {t} -ForwardingSmtpAddress $null -ForwardingAddress $null   # forwarding off")
    keep = B(v.get("keep", True))
    return (tag("fwd_set", v) + f"Set-Mailbox -Identity {q(t)} -ForwardingSmtpAddress {q('smtp:' + to)} -DeliverToMailboxAndForward {keep} -ErrorAction Stop",
            f"Set-Mailbox -Identity {t} -ForwardingSmtpAddress smtp:{to} -DeliverToMailboxAndForward {keep}")


CONVERT_TO = {"Shared mailbox": "Shared", "User mailbox": "Regular", "Room mailbox": "Room", "Equipment mailbox": "Equipment"}


def _convert(ctx, v, targets, emit):
    """Convert mailboxes; to shared/room/equipment removes the license when it's safe, to user assigns one first."""
    from .workflows import require_exo
    from . import catalog_entra as E
    require_exo(ctx)
    to = v.get("to") or "Shared mailbox"
    typ = CONVERT_TO[to]
    graph = ctx.graph.connected
    if not graph:
        if typ == "Regular":
            raise PSError("A user mailbox needs a license, and the Workbench assigns it through Entra ID. Connect Entra ID "
                          "(Accounts & Connect) and run it again.")
        if v.get("unlicense", True):
            ctx.log("Entra ID isn't connected, so licenses won't be removed. Connect Entra ID to remove them automatically.", "warn")
    chosen = None
    for u in targets:
        ctx.check()
        info = ctx.run(ctx.exo, (tag("convert_info", v) + f"""$__m = Get-Mailbox -Identity {q(u)} -ErrorAction Stop
$__s = Get-MailboxStatistics -Identity $__m.ExchangeGuid.ToString() -ErrorAction SilentlyContinue
[pscustomobject]@{{ Upn = "$($__m.UserPrincipalName)"; Type = "$($__m.RecipientTypeDetails)"; Bytes = $(if ($__s) {{ ConvertTo-XdBytes $__s.TotalItemSize }} else {{ 0 }})
  Archive = ("$($__m.ArchiveStatus)" -eq 'Active'); Hold = [bool]$__m.LitigationHoldEnabled }}""",
                                 f"Get-Mailbox {u} ; Get-MailboxStatistics {u}   # size, archive, hold"),
                       json_out=True, strict=True, kb_op="convert")
        d = info.first() or {}
        if not d.get("Upn"):
            emit({"Mailbox": u, "Result": "Error: " + (info.errors[0] if info.errors else "not found")})
            continue
        gb = round((d.get("Bytes") or 0) / 1024 ** 3, 1)
        row = {"Mailbox": u, "From": d.get("Type"), "To": to, "SizeGB": gb, "License": "", "Result": ""}
        if typ == "Regular":
            uid, parts, _loc, ids = E.user_licenses(ctx, d["Upn"])
            if parts:
                row["License"] = "Already licensed: " + ", ".join(E.sku_label(p) for p in parts)
            else:
                if chosen is None:
                    chosen = E.pick_license(ctx, "Choose a license",
                                            "A user mailbox needs a license with Exchange. Pick one to assign (only "
                                            "licenses with free seats are listed).", mailbox_only=True)
                    if chosen is None:
                        free = [x for x in E.list_skus(ctx) if x["mailbox"] and x["free"] > 0]
                        msg = ("No license with a mailbox is free, so it can't be converted. Free one up (for example "
                               "convert a leaver to shared) or buy one." if not free else "Canceled: no license chosen.")
                        emit(dict(row, Result="Not converted: " + msg))
                        ctx.log(msg, "warn")
                        return
                ok, err = E.assign_license(ctx, d["Upn"], chosen["id"], v.get("location") or "US")
                if not ok:
                    emit(dict(row, Result="Not converted: couldn't assign the license: " + err))
                    continue
                row["License"] = "Assigned " + E.sku_label(chosen["part"])
        r = ctx.run(ctx.exo, (tag("convert", v) + f"Set-Mailbox -Identity {q(u)} -Type {typ} -ErrorAction Stop",
                              f"Set-Mailbox -Identity {u} -Type {typ}"), strict=True, kb_op="convert")
        if not r.ok:
            emit(dict(row, Result="Error: " + (r.errors[0] if r.errors else "?")))
            continue
        row["Result"] = "Converted"
        if typ != "Regular":
            reasons = []
            if gb >= 50:
                reasons.append(f"it's {gb} GB (over the 50 GB a shared mailbox gets without a license)")
            if d.get("Archive"):
                reasons.append("it has an archive")
            if d.get("Hold"):
                reasons.append("it's on litigation hold")
            if not v.get("unlicense", True):
                row["License"] = "Kept (you chose not to remove it)"
            elif reasons:
                row["License"] = "KEPT: " + " and ".join(reasons) + " \u2014 it still needs a license"
                ctx.log(f"{u}: license kept because " + " and ".join(reasons) + ".", "warn")
            elif not graph:
                row["License"] = "Not removed: connect Entra ID to remove it"
            else:
                ok, what = E.remove_all_licenses(ctx, d["Upn"])
                row["License"] = ("Removed: " + what) if ok and what != "had no license" else ("No license to remove" if ok else "Error removing: " + what)
        emit(row)


# ===========================================================================
# ADVANCED FIXES (hard or impossible to undo)
# ===========================================================================

def _lit_hold(t, v):
    on = v.get("action", "Turn on") == "Turn on"
    parts = [f"-LitigationHoldEnabled {B(on)}"]
    if on and str(v.get("days") or "").strip():
        parts.append(f"-LitigationHoldDuration {int(v['days'])}")
    if on and v.get("note"):
        parts.append(f"-RetentionComment {q(v['note'])}")
    return (tag("lit_hold", v) + f"$__prev = [bool](Get-Mailbox -Identity {q(t)}).LitigationHoldEnabled\n"
            f"Set-Mailbox -Identity {q(t)} " + " ".join(parts) + " -ErrorAction Stop\n"
            f"[pscustomobject]@{{ Before = $(if ($__prev) {{ 'On' }} else {{ 'Off' }}); After = '{'On' if on else 'Off'}' }}",
            f"Set-Mailbox -Identity {t} " + " ".join(p if not p.startswith("-RetentionComment") else "-RetentionComment '...'" for p in parts))


def _mrm(t, v):
    pol = v.get("policy") or "Default MRM Policy"
    return (tag("mrm", v) + f"$__prev = \"$((Get-Mailbox -Identity {q(t)}).RetentionPolicy)\"\n"
            f"Set-Mailbox -Identity {q(t)} -RetentionPolicy {q(pol)} -ErrorAction Stop\n"
            f"[pscustomobject]@{{ Before = $__prev; After = {q(pol)} }}",
            f"Set-Mailbox -Identity {t} -RetentionPolicy \"{pol}\"")


def _sir(t, v):
    on = v.get("action", "Turn on") == "Turn on"
    days = max(1, min(30, int(v.get("days") or 14)))
    extra = f" -RetainDeletedItemsFor {days}" if on else ""
    return (tag("sir", v) + f"$__m = Get-Mailbox -Identity {q(t)}\n"
            f"$__b = \"SIR=$($__m.SingleItemRecoveryEnabled), keep=$($__m.RetainDeletedItemsFor)\"\n"
            f"Set-Mailbox -Identity {q(t)} -SingleItemRecoveryEnabled {B(on)}{extra} -ErrorAction Stop\n"
            f"[pscustomobject]@{{ Before = $__b; After = 'SIR={on}{(', keep=' + str(days) + ' days') if on else ''}' }}",
            f"Set-Mailbox -Identity {t} -SingleItemRecoveryEnabled {B(on)}{extra}")


def _delay(t, v):
    flags = "-RemoveDelayHoldApplied" + (" -RemoveDelayReleaseHoldApplied" if v.get("release") else "")
    return (tag("delay", v) + f"Set-Mailbox -Identity {q(t)} {flags} -ErrorAction Stop", f"Set-Mailbox -Identity {t} {flags}")


def _restore(t, v):
    preview = v.get("mode", "Preview") == "Preview"
    parts = []
    if v.get("subject"):
        parts.append(f"-SubjectContains {q(v['subject'])}")
    if v.get("from_date"):
        parts.append(f"-FilterStartTime {q(v['from_date'])}")
    if v.get("to_date"):
        parts.append(f"-FilterEndTime {q(v['to_date'])}")
    if v.get("type") and v["type"] != "Any":
        parts.append(f"-FilterItemType {v['type']}")
    p = " ".join(parts)
    if preview:
        s = (tag("restore", v) + f"Get-RecoverableItems -Identity {q(t)} {p} -ResultSize 500 -ErrorAction Stop | ForEach-Object {{\n"
             "  [pscustomobject]@{ Subject = \"$($_.Subject)\"; Folder = \"$($_.LastParentPath)\"; Deleted = \"$($_.LastModifiedTime)\"; Type = \"$($_.ItemClass)\" } }")
        return s, f"Get-RecoverableItems -Identity {t} {p}"
    s = (tag("restore", v) + f"Restore-RecoverableItems -Identity {q(t)} {p} -ResultSize 500 -ErrorAction Stop | ForEach-Object {{\n"
         "  [pscustomobject]@{ Subject = \"$($_.Subject)\"; RestoredTo = \"$($_.LastParentPath)\"; Result = \"$($_.RestoreStatus)\" } }")
    return s, f"Restore-RecoverableItems -Identity {t} {p}"


def _quota(t, v):
    w, s_, sr = (float(v.get(k) or 0) for k in ("warn", "send", "sendrecv"))
    return (tag("quota", v) + f"$__m = Get-Mailbox -Identity {q(t)}\n"
            "$__b = \"$($__m.IssueWarningQuota) / $($__m.ProhibitSendQuota) / $($__m.ProhibitSendReceiveQuota)\"\n"
            f"Set-Mailbox -Identity {q(t)} -UseDatabaseQuotaDefaults $false -IssueWarningQuota '{w:g}GB' "
            f"-ProhibitSendQuota '{s_:g}GB' -ProhibitSendReceiveQuota '{sr:g}GB' -ErrorAction Stop\n"
            f"[pscustomobject]@{{ Before = $__b; After = '{w:g} GB / {s_:g} GB / {sr:g} GB' }}",
            f"Set-Mailbox -Identity {t} -IssueWarningQuota {w:g}GB -ProhibitSendQuota {s_:g}GB -ProhibitSendReceiveQuota {sr:g}GB")


def _wipe(t, v):
    acct = v.get("mode", "Remove company data only") == "Remove company data only"
    dev = v.get("device", "")
    return (tag("wipe", v) + f"Clear-MobileDevice -Identity {q(dev)}" + (" -AccountOnly" if acct else "") + " -Confirm:$false -ErrorAction Stop",
            f"Clear-MobileDevice -Identity {dev}" + (" -AccountOnly" if acct else "   # FULL DEVICE WIPE"))


def _offboard(ctx, v, targets, emit):
    """Multi-step leaver offboarding for each target; every step is reported (and undoable from the report)."""
    from .workflows import require_exo
    require_exo(ctx)
    for u in targets:
        def step(name, built, undo):
            r = ctx.run(ctx.exo, built, strict=True, kb_op="offboard")
            emit({"Mailbox": u, "Step": name, "Result": "Done" if r.ok else "Error: " + (r.errors[0] if r.errors else "?"),
                  "Undo": undo})
            return r
        if v.get("oof"):
            step("Out-of-office on", (f"Set-MailboxAutoReplyConfiguration -Identity {q(u)} -AutoReplyState Enabled "
                                      f"-InternalMessage {q(v['oof'])} -ExternalMessage {q(v['oof'])} -ErrorAction Stop",
                                      f"Set-MailboxAutoReplyConfiguration -Identity {u} -AutoReplyState Enabled ..."),
                 "Everyday Changes › Out-of-office: Off")
        if v.get("forward"):
            step(f"Forward to {v['forward']}", (f"Set-Mailbox -Identity {q(u)} -ForwardingSmtpAddress {q('smtp:' + v['forward'])} "
                                                "-DeliverToMailboxAndForward $true -ErrorAction Stop",
                                                f"Set-Mailbox -Identity {u} -ForwardingSmtpAddress smtp:{v['forward']} -DeliverToMailboxAndForward $true"),
                 "Everyday Changes › Mail forwarding (leave blank)")
        if v.get("delegate"):
            step(f"Full Access for {v['delegate']}", (f"Add-MailboxPermission -Identity {q(u)} -User {q(v['delegate'])} -AccessRights FullAccess "
                                                      "-InheritanceType All -AutoMapping $true -Confirm:$false -ErrorAction Stop | Out-Null",
                                                      f"Add-MailboxPermission -Identity {u} -User {v['delegate']} -AccessRights FullAccess"),
                 "Everyday Changes › Remove Full Access")
        if v.get("groups"):
            r = ctx.run(ctx.exo, (f"$__dn = (Get-Recipient -Identity {q(u)}).DistinguishedName\n"
                                  "Get-DistributionGroup -ResultSize Unlimited -Filter \"Members -eq '$__dn'\" | ForEach-Object { [pscustomobject]@{ Group = \"$($_.PrimarySmtpAddress)\"; Name = \"$($_.DisplayName)\" } }",
                                  f"Get-DistributionGroup -Filter \"Members -eq '<DN of {u}>'\""), json_out=True)
            for g in r.items():
                step(f"Removed from group {g.get('Name')}", (f"Remove-DistributionGroupMember -Identity {q(g.get('Group'))} -Member {q(u)} "
                                                              "-BypassSecurityGroupManagerCheck -Confirm:$false -ErrorAction Stop",
                                                              f"Remove-DistributionGroupMember -Identity {g.get('Group')} -Member {u}"),
                     f"Add-DistributionGroupMember -Identity {g.get('Group')} -Member {u}")
        if v.get("hide"):
            step("Hidden from address list", (f"Set-Mailbox -Identity {q(u)} -HiddenFromAddressListsEnabled $true -ErrorAction Stop",
                                              f"Set-Mailbox -Identity {u} -HiddenFromAddressListsEnabled $true"),
                 "Everyday Changes › Address list: Show")
        if v.get("shared"):
            rows = []
            _convert(ctx, {"to": "Shared mailbox", "unlicense": v.get("unlicense", True)}, [u], rows.append)
            for r in rows:
                emit({"Mailbox": u, "Step": "Converted to shared mailbox" + (f" \u2014 {r.get('License')}" if r.get("License") else ""),
                      "Result": "Done" if r.get("Result") == "Converted" else r.get("Result"),
                      "Undo": "Everyday Changes \u203a Convert mailbox type: User mailbox (assigns a license)"})
        if v.get("block") and ctx.graph.connected:
            from . import catalog_entra as E
            r = ctx.run(ctx.graph, E._sign_in(u, {"action": "Block sign-in", "revoke": True}), json_out=True, strict=True, kb_op="offboard")
            emit({"Mailbox": u, "Step": "Blocked sign-in and signed out everywhere", "Result": "Done" if r.ok else "Error: " + (r.errors[0] if r.errors else "?"),
                  "Undo": "Entra ID \u203a Block or allow sign-in: Allow"})
        elif v.get("block"):
            emit({"Mailbox": u, "Step": "Block sign-in", "Result": "Skipped: connect Entra ID to include it", "Undo": ""})
        od = (v.get("onedrive") or "").strip()
        if od and ctx.spo.connected:
            from . import catalog_spo as S
            rows = []
            S._onedrive_access(ctx, {"grantee": od, "action": "Give access"}, [u], rows.append)
            for r in rows:
                emit({"Mailbox": u, "Step": f"OneDrive access for {od}", "Result": r.get("Result"), "Link": r.get("Link", ""),
                      "Person": od, "Undo": "SharePoint \u203a Give access to a user's OneDrive: Remove access"})
        elif od:
            emit({"Mailbox": u, "Step": f"OneDrive access for {od}", "Result": "Skipped: connect SharePoint to include it", "Undo": ""})
    ctx.log("Offboarding finished. When nothing else is needed, delete the user (Entra ID \u203a Delete a user); the "
            "shared mailbox stays.", "ok")


def _mfa_tool(ctx, v, targets, emit):
    from .workflows import require_exo, start_mfa
    require_exo(ctx)
    for u in targets:
        ok = start_mfa(ctx, u)
        emit({"Mailbox": u, "Result": "Started" if ok else "Didn't start (see console)"})


# ===========================================================================
# TENANT-WIDE
# ===========================================================================

def _org_autoexpand(v, targets):
    return (tag("org_autoexpand", v) + "Set-OrganizationConfig -AutoExpandingArchive -ErrorAction Stop\n"
            "[pscustomobject]@{ Setting = 'AutoExpandingArchiveEnabled'; Value = \"$((Get-OrganizationConfig).AutoExpandingArchiveEnabled)\" }",
            "Set-OrganizationConfig -AutoExpandingArchive")


def _org_autoarchive(v, targets):
    on = v.get("action", "Turn on") == "Turn on"
    return (tag("org_autoarchive", v) + f"Set-OrganizationConfig -AutoEnableArchiveMailbox {B(on)} -ErrorAction Stop\n"
            "[pscustomobject]@{ Setting = 'AutoEnableArchiveMailbox'; Value = \"$((Get-OrganizationConfig).AutoEnableArchiveMailbox)\" }",
            f"Set-OrganizationConfig -AutoEnableArchiveMailbox {B(on)}")


def _archive_all(v, targets):
    preview = v.get("mode", "Preview") == "Preview"
    s = tag("archive_all", v) + T(r"""$__list = @(Get-Mailbox -ResultSize Unlimited -RecipientTypeDetails UserMailbox -Filter "ArchiveGuid -eq '00000000-0000-0000-0000-000000000000'")
foreach ($m in $__list) {
  if (__PREVIEW__) { [pscustomobject]@{ Mailbox = "$($m.PrimarySmtpAddress)"; Name = "$($m.DisplayName)"; Result = 'Would enable archive' }; continue }
  try { Enable-Mailbox -Identity "$($m.ExchangeGuid)" -Archive -ErrorAction Stop | Out-Null; [pscustomobject]@{ Mailbox = "$($m.PrimarySmtpAddress)"; Name = "$($m.DisplayName)"; Result = 'Archive enabled' } }
  catch { [pscustomobject]@{ Mailbox = "$($m.PrimarySmtpAddress)"; Name = "$($m.DisplayName)"; Result = 'Error: ' + $_.Exception.Message } } }""",
                                     PREVIEW=B(preview))
    return s, "Get-Mailbox -Filter \"ArchiveGuid -eq '0000...'\" -RecipientTypeDetails UserMailbox" + ("" if preview else " | Enable-Mailbox -Archive")


def _retain_all(v, targets):
    days = max(1, min(30, int(v.get("days") or 30)))
    preview = v.get("mode", "Preview") == "Preview"
    s = tag("retain_all", v) + T(r"""foreach ($m in @(Get-Mailbox -ResultSize Unlimited -RecipientTypeDetails UserMailbox,SharedMailbox)) {
  $b = "$($m.RetainDeletedItemsFor)"
  if (__PREVIEW__) { [pscustomobject]@{ Mailbox = "$($m.PrimarySmtpAddress)"; Before = $b; After = '__DAYS__ days (preview)' }; continue }
  try { Set-Mailbox -Identity "$($m.ExchangeGuid)" -RetainDeletedItemsFor __DAYS__ -ErrorAction Stop; [pscustomobject]@{ Mailbox = "$($m.PrimarySmtpAddress)"; Before = $b; After = '__DAYS__ days' } }
  catch { [pscustomobject]@{ Mailbox = "$($m.PrimarySmtpAddress)"; Before = $b; After = 'Error: ' + $_.Exception.Message } } }""",
                                    PREVIEW=B(preview), DAYS=days)
    return s, f"Get-Mailbox -ResultSize Unlimited" + ("" if preview else f" | Set-Mailbox -RetainDeletedItemsFor {days}")


def _forwarding_policy(v, targets):
    mode = {"Block (Off)": "Off", "Allow (On)": "On", "Microsoft default (Automatic)": "Automatic"}[v.get("mode", "Block (Off)")]
    return (tag("forwarding_policy", v) + f"Set-HostedOutboundSpamFilterPolicy -Identity Default -AutoForwardingMode {mode} -ErrorAction Stop\n"
            "[pscustomobject]@{ Setting = 'AutoForwardingMode (Default policy)'; Value = \"$((Get-HostedOutboundSpamFilterPolicy -Identity Default).AutoForwardingMode)\" }",
            f"Set-HostedOutboundSpamFilterPolicy -Identity Default -AutoForwardingMode {mode}")


def _auditing(v, targets):
    on = v.get("action", "Turn on") == "Turn on"
    return (tag("auditing", v) + f"Set-OrganizationConfig -AuditDisabled {B(not on)} -ErrorAction Stop\n"
            "[pscustomobject]@{ Setting = 'Mailbox auditing'; Value = $(if ((Get-OrganizationConfig).AuditDisabled) { 'Off' } else { 'On' }) }",
            f"Set-OrganizationConfig -AuditDisabled {B(not on)}")


# ===========================================================================
# Row actions: act on selected rows of a report (risk + undo like any change)
# ===========================================================================

def _ra_rule(verb):
    def build(r):
        if not r.get("RuleIdentity"):
            return None
        extra = " -Confirm:$false" if verb in ("Remove", "Disable") else ""
        return (f"{verb}-InboxRule -Mailbox {q(r['Mailbox'])} -Identity {q(r['RuleIdentity'])}{extra} -ErrorAction Stop",
                f"{verb}-InboxRule -Mailbox {r['Mailbox']} -Identity {r['RuleIdentity']}   # \u201c{r.get('Rule')}\u201d")
    return build


RULE_ACTIONS = [
    {"label": "Disable selected rules", "risk": "safe", "build": _ra_rule("Disable"), "update": {"Enabled": False},
     "undo": "Select them and click Enable selected rules."},
    {"label": "Enable selected rules", "risk": "safe", "build": _ra_rule("Enable"), "update": {"Enabled": True},
     "undo": "Select them and click Disable selected rules."},
    {"label": "Delete selected rules\u2026", "risk": "danger", "build": _ra_rule("Remove"), "remove": True, "typed": "DELETE",
     "undo": "Can't be undone: a deleted rule can't be restored. Export the report first if you want a record, "
             "or Disable instead to keep it for investigation."},
]


def _ra_perm(r):
    p, m, who = r.get("Permission"), r.get("Mailbox"), r.get("Who")
    if p == "Full Access":
        return (f"Remove-MailboxPermission -Identity {q(m)} -User {q(who)} -AccessRights FullAccess -InheritanceType All -Confirm:$false -ErrorAction Stop",
                f"Remove-MailboxPermission -Identity {m} -User {who} -AccessRights FullAccess")
    if p == "Send As":
        return (f"Remove-RecipientPermission -Identity {q(m)} -Trustee {q(who)} -AccessRights SendAs -Confirm:$false -ErrorAction Stop",
                f"Remove-RecipientPermission -Identity {m} -Trustee {who} -AccessRights SendAs")
    if p == "Send on Behalf":
        return (f"Set-Mailbox -Identity {q(m)} -GrantSendOnBehalfTo @{{Remove = {q(who)}}} -ErrorAction Stop",
                f"Set-Mailbox -Identity {m} -GrantSendOnBehalfTo @{{Remove='{who}'}}")
    return None


def _ra_fwd(r):
    if r.get("Source") == "Mailbox forwarding":
        return (f"Set-Mailbox -Identity {q(r['Mailbox'])} -ForwardingSmtpAddress $null -ForwardingAddress $null -DeliverToMailboxAndForward $false -ErrorAction Stop",
                f"Set-Mailbox -Identity {r['Mailbox']} -ForwardingSmtpAddress $null -ForwardingAddress $null")
    return (f"Disable-InboxRule -Mailbox {q(r['Mailbox'])} -Identity {q(r['Rule'])} -Confirm:$false -ErrorAction Stop",
            f"Disable-InboxRule -Mailbox {r['Mailbox']} -Identity \"{r['Rule']}\"")


def _ra_cal(r):
    if r.get("User") in ("Default", "Anonymous") or not r.get("Folder") or r.get("Folder") == "Error":
        return None
    fid = f"{r['Mailbox']}:\\{r['Folder']}"
    return (f"Remove-MailboxFolderPermission -Identity {q(fid)} -User {q(r['User'])} -Confirm:$false -ErrorAction Stop",
            f"Remove-MailboxFolderPermission -Identity {fid} -User {r['User']}")


def _ra_oof(r):
    return (f"Set-MailboxAutoReplyConfiguration -Identity {q(r['Mailbox'])} -AutoReplyState Disabled -ErrorAction Stop",
            f"Set-MailboxAutoReplyConfiguration -Identity {r['Mailbox']} -AutoReplyState Disabled")


def _ra_member(r):
    if not r.get("Member") or not r.get("Email"):
        return None
    return (f"Remove-DistributionGroupMember -Identity {q(r['Group'])} -Member {q(r['Email'])} -BypassSecurityGroupManagerCheck -Confirm:$false -ErrorAction Stop",
            f"Remove-DistributionGroupMember -Identity {r['Group']} -Member {r['Email']}")


def _ra_wipe(r):
    if not r.get("Identity"):
        return None
    return (f"Clear-MobileDevice -Identity {q(r['Identity'])} -AccountOnly -Confirm:$false -ErrorAction Stop",
            f"Clear-MobileDevice -Identity {r['Identity']} -AccountOnly")


def _ra_mobile_remove(r):
    if not r.get("Identity"):
        return None
    return (f"Remove-MobileDevice -Identity {q(r['Identity'])} -Confirm:$false -ErrorAction Stop",
            f"Remove-MobileDevice -Identity {r['Identity']}")


def _ra_q(verb):
    def build(r):
        if not r.get("Identity"):
            return None
        if verb == "Release":
            return (f"Release-QuarantineMessage -Identity {q(r['Identity'])} -ReleaseToAll -ErrorAction Stop",
                    f"Release-QuarantineMessage -Identity {r['Identity']} -ReleaseToAll   # \u201c{r.get('Subject')}\u201d")
        if verb == "ReleaseAllow":
            return (f"Release-QuarantineMessage -Identity {q(r['Identity'])} -ReleaseToAll -AllowSender -ErrorAction Stop",
                    f"Release-QuarantineMessage -Identity {r['Identity']} -ReleaseToAll -AllowSender   # {r.get('Sender')}")
        if verb == "Block":
            return (f"New-TenantAllowBlockListItems -ListType Sender -Block -Entries {q(r.get('Sender'))} -NoExpiration "
                    "-Notes 'Blocked from Email quarantine (Exchange Admin Workbench)' -ErrorAction Stop | Out-Null",
                    f"New-TenantAllowBlockListItems -ListType Sender -Block -Entries {r.get('Sender')} -NoExpiration")
        return (f"Delete-QuarantineMessage -Identity {q(r['Identity'])} -Confirm:$false -ErrorAction Stop",
                f"Delete-QuarantineMessage -Identity {r['Identity']}   # \u201c{r.get('Subject')}\u201d")
    return build


def _ra_hide(r):
    if not str(r.get("Type", "")).endswith("Mailbox") or r.get("Hidden") is True:
        return None
    return (f"Set-Mailbox -Identity {q(r['Mailbox'])} -HiddenFromAddressListsEnabled $true -ErrorAction Stop",
            f"Set-Mailbox -Identity {r['Mailbox']} -HiddenFromAddressListsEnabled $true")


def _ra_to_shared(r):
    if r.get("Type") != "UserMailbox":
        return None
    return (f"Set-Mailbox -Identity {q(r['Mailbox'])} -Type Shared -ErrorAction Stop",
            f"Set-Mailbox -Identity {r['Mailbox']} -Type Shared")


INACTIVE_ACTIONS = [
    {"label": "Hide from address list", "risk": "safe", "build": _ra_hide, "update": {"Hidden": True},
     "undo": "Everyday Changes › Address list visibility › Show."},
    {"label": "Convert to shared…", "risk": "caution", "build": _ra_to_shared, "update": {"Type": "SharedMailbox"},
     "undo": "Hard to undo cleanly: you can convert back (Everyday Changes › Convert mailbox type), but remove the "
             "license only after checking the mailbox is under 50 GB with no archive or litigation hold, or it stops "
             "working. Rows for deleted (inactive) mailboxes are skipped."},
]


# ===========================================================================
# The catalog
# ===========================================================================

U = F("targets", "Mailboxes (one per line)", "users")
ONE = F("targets", "Mailbox", "users", single=True)

TOOLS = [
    # ---------------- Checks
    {"id": "rules", "cat": "checks", "title": "All mailbox rules", "risk": "read",
     "summary": "Every inbox rule in every mailbox, including hidden ones Outlook doesn't show. Rules named only with dots or "
                "symbols, external forwarding, deleting or hiding mail, and payment/security keyword filters are flagged "
                "as Suspicious. Select rules to disable, enable or delete them.",
     "fields": [dict(U, all_label="All mailboxes"), F("hidden", "Include hidden rules", "bool", default=True),
                F("only_sus", "Only show suspicious rules", "bool", default=False),
                F("only_enabled", "Only show enabled rules", "bool", default=False)],
     "custom": _rules, "highlight": ("Suspicious", "*"), "row_actions": RULE_ACTIONS,
     "hide_cols": ["RuleIdentity"]},
    {"id": "perms", "cat": "checks", "title": "Mailbox permissions", "risk": "read",
     "summary": "Who has Full Access, Send As and Send on Behalf on a mailbox, or on every shared mailbox.",
     "fields": [dict(U, all_label="All shared mailboxes")], "batch": _perms,
     "row_actions": [{"label": "Remove selected permissions", "risk": "safe", "build": _ra_perm, "remove": True,
                      "undo": "Everyday Changes \u203a Give Full Access / Send As / Send on Behalf."}]},
    {"id": "forwarding", "cat": "checks", "title": "Forwarding & inbox rules", "risk": "read",
     "summary": "Mailbox forwarding plus inbox rules that forward or redirect mail, with outside addresses flagged. "
                "A common sign of a compromised account.",
     "fields": [dict(U, all_label="All mailboxes"), F("rules", "Include inbox rules (slower)", "bool", default=True)],
     "batch": _forwarding, "highlight": ("External", True),
     "row_actions": [{"label": "Turn off selected forwarding", "risk": "safe", "build": _ra_fwd, "update": {"Enabled": False},
                      "undo": "Mailbox forwarding: Everyday Changes \u203a Mail forwarding. Rules: Checks \u203a All mailbox rules \u203a Enable."}]},
    {"id": "trace", "cat": "checks", "title": "Message trace", "risk": "read",
     "summary": "Was an email delivered? Search the last 1–10 days by sender and/or recipient.",
     "fields": [F("sender", "Sender (optional)"), F("recipient", "Recipient (optional)"),
                F("days", "Days back (1–10)", "number", default=2), F("max", "Maximum results", "number", default=500)],
     "batch": _trace, "highlight": ("Status", "Failed")},
    {"id": "groups", "cat": "checks", "title": "Groups & members", "risk": "read",
     "summary": "List distribution or Microsoft 365 groups, or the members of one group.",
     "fields": [F("gtype", "Group type", "choice", options=["Distribution & mail-enabled security", "Microsoft 365 groups"]),
                F("group", "Group (blank = list all groups)"), F("count", "Count members (slower)", "bool", default=False)],
     "batch": _groups,
     "row_actions": [{"label": "Remove selected members", "risk": "safe", "build": _ra_member, "remove": True,
                      "undo": "Everyday Changes \u203a Group membership \u203a Add."}]},
    {"id": "oof", "cat": "checks", "title": "Out-of-office status", "risk": "read",
     "summary": "Who has an automatic reply on, its schedule and message.",
     "fields": [dict(U, all_label="Everyone"), F("only_on", "Only show replies that are on", "bool", default=True)],
     "batch": _oof,
     "row_actions": [{"label": "Turn off selected replies", "risk": "safe", "build": _ra_oof, "update": {"State": "Disabled"},
                      "undo": "Everyday Changes \u203a Out-of-office (the message is shown in this report; copy it first)."}]},
    {"id": "mobile", "cat": "checks", "title": "Mobile devices", "risk": "read",
     "summary": "Phones and tablets syncing a mailbox, with last sync time. Select old devices to remove them (no wipe; fixes "
                "\u201ctoo many devices\u201d), or remove company data from a lost phone.",
     "fields": [dict(U, all_label="All devices in the tenant")], "batch": _mobile,
     "row_actions": [{"label": "Remove selected devices (no wipe)", "risk": "safe", "build": _ra_mobile_remove, "remove": True,
                      "undo": "Nothing is wiped. If the device is still in use it re-creates the partnership next time it syncs."},
                     {"label": "Remove company data from selected\u2026", "risk": "danger", "build": _ra_wipe, "typed": "WIPE",
                      "undo": "Can't be undone: company mail, calendar and contacts are removed from the device."}]},
    {"id": "calperms", "cat": "checks", "title": "Calendar permissions", "risk": "read",
     "summary": "Who can see or edit a mailbox's calendar (works with any calendar language).",
     "fields": [U], "batch": _calperms,
     "row_actions": [{"label": "Remove selected access", "risk": "safe", "build": _ra_cal, "remove": True,
                      "undo": "Everyday Changes \u203a Calendar sharing (the access level is shown in this report)."}]},
    {"id": "holds", "cat": "checks", "title": "Holds report", "risk": "read",
     "summary": "Litigation hold, retention and delay holds on every mailbox, plus org-wide holds.",
     "fields": [F("only", "Only mailboxes with a mailbox-level hold", "bool", default=False)], "batch": _holds},
    {"id": "inactive", "cat": "checks", "title": "Unused & inactive mailboxes", "risk": "read",
     "summary": "Mailboxes nobody has used in a while (last sign-in or activity older than the days you pick), or "
                "inactive mailboxes: deleted users whose mailbox is kept by a hold. Select unused mailboxes to hide them "
                "from the address list or convert them to shared.",
     "fields": [F("mode", "Show", "choice", options=["Not used recently", "Inactive mailboxes (deleted, kept by a hold)"]),
                F("days", "Not used in (days)", "number", default=90),
                F("shared", "Include shared mailboxes", "bool", default=False)],
     "custom": _inactive, "row_actions": INACTIVE_ACTIONS,
     "note": "Last used is the newer of LastUserActionTime and LastLogonTime. Background syncs can count as activity, "
             "so treat this as a list to review, not proof nobody needs the mailbox."},
    {"id": "quarantine", "cat": "checks", "title": "Email quarantine", "risk": "read",
     "summary": "Messages held in quarantine (spam, phishing, malware). Select messages to release them, release them and "
                "allow the sender from now on, block the sender, or delete them.",
     "fields": [F("days", "Days back (1–30)", "number", default=3), F("qtype", "Type", "choice", options=QUAR_TYPES),
                F("recipient", "Recipient (optional)"), F("sender", "Sender (optional)")], "batch": _quarantine,
     "row_actions": [{"label": "Release selected\u2026", "risk": "caution", "build": _ra_q("Release"), "update": {"Released": "Released"},
                      "undo": "Hard to undo: released messages are delivered to the recipients' inboxes."},
                     {"label": "Release + allow sender\u2026", "risk": "caution", "build": _ra_q("ReleaseAllow"),
                      "update": {"Released": "Released + sender allowed"},
                      "undo": "Hard to undo: the messages are delivered, and the sender is added to the Tenant allow/block "
                              "list so it isn't quarantined as spam again (removed after 45 days unused; remove it sooner "
                              "from Checks \u203a Tenant allow/block list). Not allowed for malware or high-confidence phishing."},
                     {"label": "Block sender\u2026", "risk": "caution", "build": _ra_q("Block"),
                      "undo": "Checks \u203a Tenant allow/block list \u203a Remove the entry. Blocked mail goes to quarantine for everyone."},
                     {"label": "Delete selected\u2026", "risk": "danger", "build": _ra_q("Delete"), "remove": True, "typed": "DELETE",
                      "undo": "Can't be undone: the messages are permanently deleted from quarantine."}]},
    {"id": "shared", "cat": "checks", "title": "Shared mailboxes & licenses", "risk": "read",
     "summary": "Every shared mailbox with its size, and which ones need a license (over 50 GB, archive, or litigation hold).",
     "fields": [], "batch": _shared, "highlight": ("LicenseNotes", "*")},
    {"id": "tenant_overview", "cat": "checks", "title": "Tenant settings overview", "risk": "read",
     "summary": "The tenant-wide Exchange settings at a glance: archiving, auditing, external forwarding, holds, domains.",
     "fields": [], "batch": _tenant_overview},

    # ---------------- Everyday Changes
    {"id": "grant_fa", "cat": "changes", "title": "Give Full Access", "risk": "safe",
     "summary": "Let someone open a mailbox (for example a shared mailbox or a leaver's mailbox).",
     "fields": [dict(U, label="Mailboxes to open (one per line)"), F("user", "Person who gets access", required=True),
                F("automap", "Add it to their Outlook automatically", "bool", default=True)],
     "each": _grant_fa, "undo": "Everyday Changes › Remove Full Access."},
    {"id": "remove_fa", "cat": "changes", "title": "Remove Full Access", "risk": "safe",
     "summary": "Take away someone's access to a mailbox.",
     "fields": [U, F("user", "Person to remove", required=True)], "each": _remove_fa,
     "undo": "Everyday Changes › Give Full Access."},
    {"id": "send_as", "cat": "changes", "title": "Send As", "risk": "safe",
     "summary": "Let someone send email that appears to come from the mailbox itself.",
     "fields": [U, F("user", "Person", required=True), F("action", "Action", "choice", options=["Grant", "Remove"])],
     "each": _send_as, "undo": "Run it again with the other action."},
    {"id": "send_behalf", "cat": "changes", "title": "Send on Behalf", "risk": "safe",
     "summary": "Let someone send “on behalf of” the mailbox (recipients see both names).",
     "fields": [U, F("user", "Person", required=True), F("action", "Action", "choice", options=["Grant", "Remove"])],
     "each": _send_behalf, "undo": "Run it again with the other action."},
    {"id": "oof_set", "cat": "changes", "title": "Out-of-office", "risk": "safe",
     "summary": "Turn automatic replies on, schedule them, or turn them off for one or more people.",
     "fields": [U, F("state", "Reply", "choice", options=["Enabled", "Scheduled", "Disabled"]),
                F("start", "Start (for Scheduled)", placeholder="2026-12-24 08:00"),
                F("end", "End (for Scheduled)", placeholder="2027-01-02 08:00"),
                F("internal", "Message to people inside the company", "multiline"),
                F("external", "Message to outside senders (blank = same)", "multiline"),
                F("audience", "Reply to outside senders", "choice", options=["All", "Known", "None"])],
     "each": _oof_set, "undo": "Run it again with Reply: Disabled."},
    {"id": "cal_set", "cat": "changes", "title": "Calendar sharing", "risk": "safe",
     "summary": "Give, change or remove someone's access to a calendar. If they already have access, it's changed.",
     "fields": [U, F("user", "Person (or Default for everyone)", required=True),
                F("level", "Access", "choice", options=CAL_LEVELS),
                F("action", "Action", "choice", options=["Add or change", "Remove"])],
     "each": _cal_set, "undo": "Run it again with the previous access level, or Remove."},
    {"id": "alias", "cat": "changes", "title": "Email aliases", "risk": "safe",
     "summary": "See a mailbox's email addresses, or add or remove extra ones (aliases). Show current addresses changes "
                "nothing; after an Add or Remove, the addresses it has now are listed. To find who already has an "
                "address, use Checks \u203a Who uses this email address?",
     "fields": [ONE, F("action", "Action", "choice", options=["Show current addresses", "Add", "Remove"]),
                F("addresses", "Addresses to add or remove (one per line)", "multiline", required=True, change_only=True)],
     "each": _alias, "risk_for": lambda v: "read" if (v.get("action") or "Show").startswith("Show") else "safe",
     "undo": "Run it again with the other action."},
    {"id": "group_member", "cat": "changes", "title": "Group membership", "risk": "safe",
     "summary": "Add people to, or remove them from, a distribution or Microsoft 365 group.",
     "fields": [dict(U, label="People (one per line)"), F("group", "Group", required=True),
                F("gtype", "Group type", "choice", options=["Distribution group", "Microsoft 365 group"]),
                F("action", "Action", "choice", options=["Add", "Remove"])],
     "each": _group_member, "undo": "Run it again with the other action."},
    {"id": "gal", "cat": "changes", "title": "Address list visibility", "risk": "safe",
     "summary": "Hide a mailbox from the address book (GAL), or show it again.",
     "fields": [U, F("action", "Action", "choice", options=["Hide", "Show"])], "each": _gal,
     "undo": "Run it again with the other action."},
    {"id": "fwd_set", "cat": "changes", "title": "Mail forwarding", "risk": "safe",
     "summary": "Forward a mailbox's mail to another address, or turn forwarding off (leave the address blank).",
     "fields": [U, F("to", "Forward to (blank = turn off)"), F("keep", "Keep a copy in the mailbox", "bool", default=True)],
     "each": _fwd_set, "undo": "Run it again with the address blank.",
     "note": "Forwarding to an outside address can be blocked by the tenant's outbound policy (see Tenant settings overview)."},
    {"id": "convert", "cat": "changes", "title": "Convert mailbox type", "risk": "safe",
     "summary": "Convert a user mailbox to shared (common for leavers), room or equipment, and remove the license when "
                "it's safe (under 50 GB, no archive, no litigation hold). Converting to a user mailbox asks which free "
                "license to assign first, and stops if none is free.",
     "fields": [U, F("to", "Convert to", "choice", options=list(CONVERT_TO)),
                F("unlicense", "Remove the license when it's safe (needs Entra ID connected)", "bool", default=True),
                F("location", "Usage location for a new license", default="US")],
     "custom": _convert,
     "undo": "Convert it back. Converting back to a user mailbox needs a free license; the Workbench asks which one."},

    # ---------------- Advanced Fixes (Archive Fix and Purge Wizard are full pages in this section)
    {"id": "lit_hold", "cat": "advanced", "title": "Litigation hold", "risk": "caution",
     "summary": "Keep everything in a mailbox (nothing can be permanently deleted), or release it.",
     "fields": [U, F("action", "Action", "choice", options=["Turn on", "Turn off"]),
                F("days", "Keep for (days, blank = forever)", "number"), F("note", "Note shown to the user (optional)")],
     "each": _lit_hold, "undo": "Turning it on can be undone. Turning it off lets held items be deleted after the 30-day "
                                "delay hold, and that can't be undone once they're gone."},
    {"id": "mrm", "cat": "advanced", "title": "Mailbox retention policy (MRM)", "risk": "caution",
     "summary": "Change which MRM retention policy (archive and delete tags) a mailbox uses.",
     "fields": [U, F("policy", "Retention policy name", default="Default MRM Policy")], "each": _mrm,
     "undo": "Set the previous policy again (it's shown in the results). Items already moved or deleted stay that way."},
    {"id": "sir", "cat": "advanced", "title": "Single item recovery", "risk": "caution",
     "summary": "Turn single item recovery on or off and set how long deleted items are kept (1–30 days).",
     "fields": [U, F("action", "Action", "choice", options=["Turn on", "Turn off"]),
                F("days", "Keep deleted items (days)", "number", default=14)], "each": _sir,
     "undo": "Set the previous values again (shown in the results). Items purged while it was off can't be recovered."},
    {"id": "mfa", "cat": "advanced", "title": "Start Managed Folder Assistant", "risk": "caution",
     "summary": "Apply retention now instead of waiting up to 7 days. Uses the known fixes for 0x80040200.",
     "fields": [U], "custom": _mfa_tool,
     "undo": "Can't be undone: items already past their retention are moved or deleted, as they would be at the next "
             "automatic run."},
    {"id": "delay", "cat": "advanced", "title": "Remove delay hold", "risk": "danger",
     "summary": "Remove the 30-day delay hold that's added after a hold is released, so items can be purged now.",
     "fields": [U, F("release", "Also remove the delay release hold", "bool", default=False)], "each": _delay,
     "undo": "Can't be undone: items the delay hold was protecting can be permanently deleted."},
    {"id": "restore", "cat": "advanced", "title": "Recover deleted email", "risk": "caution",
     "summary": "Find and restore deleted items from Recoverable Items. Preview first, then Restore.",
     "fields": [ONE, F("mode", "Mode", "choice", options=["Preview", "Restore"]), F("subject", "Subject contains (optional)"),
                F("from_date", "Deleted after (optional)", placeholder="2026-11-01"),
                F("to_date", "Deleted before (optional)", placeholder="2026-12-03"),
                F("type", "Item type", "choice", options=["Any", "IPM.Note", "IPM.Appointment", "IPM.Contact", "IPM.Task"])],
     "each": _restore, "undo": "Restored items go back to their original folders; delete them again if needed.",
     "risk_for": lambda v: "read" if v.get("mode", "Preview") == "Preview" else "caution"},
    {"id": "quota", "cat": "advanced", "title": "Mailbox quota", "risk": "caution",
     "summary": "Set a mailbox's warning, send and send/receive limits. Can't exceed what the license allows.",
     "fields": [U, F("warn", "Warning at (GB)", "number", default=98), F("send", "Stop sending at (GB)", "number", default=99),
                F("sendrecv", "Stop sending and receiving at (GB)", "number", default=100)], "each": _quota,
     "undo": "Set the previous limits again (shown in the results). Too-low limits block mail immediately."},
    {"id": "offboard", "cat": "advanced", "title": "Offboard a leaver", "risk": "caution",
     "summary": "One pass for a departing employee: out-of-office, forwarding, delegate access, remove from groups, hide "
                "from the address list, convert to shared and remove the license, block sign-in, and give the manager "
                "their OneDrive. Every step is listed with its undo. Entra ID and SharePoint steps run when those are connected.",
     "fields": [U, F("oof", "Out-of-office message (optional)", "multiline"), F("forward", "Forward mail to (optional)"),
                F("delegate", "Give Full Access to (optional)"), F("groups", "Remove from distribution groups", "bool", default=True),
                F("hide", "Hide from the address list", "bool", default=True), F("shared", "Convert to shared mailbox", "bool", default=True),
                F("unlicense", "Remove the license when it's safe (Entra ID)", "bool", default=True),
                F("block", "Block sign-in and sign out everywhere (Entra ID)", "bool", default=True),
                F("onedrive", "Give OneDrive access to (SharePoint, optional)")],
     "custom": _offboard, "undo": "Each step's undo is listed in the results. Group removals list the groups so you can add them back.",
     "links": {"title": "OneDrive link", "label": lambda r: f"OneDrive of {r.get('Mailbox')}  (opened by {r.get('Person')})",
               "intro": "Send this link to the person who was given access to the leaver's OneDrive; it opens their files "
                        "in the browser. It's also in the results (right-click the row to copy or open it)."}},
    {"id": "wipe", "cat": "advanced", "title": "Wipe a mobile device", "risk": "danger",
     "summary": "Remove company mail from a lost phone, or wipe the whole device. Get the device Identity from Checks › "
                "Mobile devices.",
     "fields": [ONE, F("device", "Device Identity", required=True),
                F("mode", "Wipe", "choice", options=["Remove company data only", "Entire device (factory reset)"])],
     "each": _wipe, "undo": "Can't be undone. A full wipe erases everything on the device.", "typed": "WIPE"},

    # ---------------- Tenant-wide
    {"id": "org_autoexpand", "cat": "tenant", "title": "Auto-expanding archiving (whole tenant)", "risk": "tenant",
     "summary": "Turn on auto-expanding archiving for every mailbox (needed in hybrid tenants).",
     "fields": [], "batch": _org_autoexpand, "irreversible": True,
     "undo": "Can't be undone: Microsoft doesn't allow turning auto-expanding archiving off."},
    {"id": "org_autoarchive", "cat": "tenant", "title": "Auto-enable archives at 90%", "risk": "tenant",
     "summary": "Automatically create an archive when any mailbox reaches 90% of its quota.",
     "fields": [F("action", "Action", "choice", options=["Turn on", "Turn off"])], "batch": _org_autoarchive,
     "undo": "Run it again with Turn off. Archives already created stay."},
    {"id": "archive_all", "cat": "tenant", "title": "Enable archives for everyone", "risk": "tenant",
     "summary": "Turn on the archive for every user mailbox that doesn't have one. Preview first.",
     "fields": [F("mode", "Mode", "choice", options=["Preview", "Apply"])], "batch": _archive_all,
     "undo": "Hard to undo: disabling an archive deletes its contents after 30 days.",
     "risk_for": lambda v: "read" if v.get("mode", "Preview") == "Preview" else "tenant"},
    {"id": "retain_all", "cat": "tenant", "title": "Deleted-item retention for everyone", "risk": "tenant",
     "summary": "Keep deleted items for up to 30 days (the default is 14) on every mailbox. Preview first.",
     "fields": [F("days", "Days (1–30)", "number", default=30), F("mode", "Mode", "choice", options=["Preview", "Apply"])],
     "batch": _retain_all, "undo": "Run it again with the previous value (shown in the results).",
     "risk_for": lambda v: "read" if v.get("mode", "Preview") == "Preview" else "tenant"},
    {"id": "forwarding_policy", "cat": "tenant", "title": "External auto-forwarding", "risk": "tenant",
     "summary": "Block or allow automatic forwarding to outside addresses for everyone (Default outbound spam policy). "
                "Blocking is Microsoft's security recommendation.",
     "fields": [F("mode", "Setting", "choice", options=["Block (Off)", "Allow (On)", "Microsoft default (Automatic)"])],
     "batch": _forwarding_policy, "undo": "Run it again with the previous setting (see Tenant settings overview)."},
    {"id": "auditing", "cat": "tenant", "title": "Mailbox auditing", "risk": "tenant",
     "summary": "Turn mailbox audit logging on or off for the tenant. Microsoft recommends On.",
     "fields": [F("action", "Action", "choice", options=["Turn on", "Turn off"])], "batch": _auditing,
     "undo": "Run it again with the other action. Activity while it was off isn't recorded."},
]

# 1.3.0: more Exchange tools, plus the Entra ID and SharePoint sections. Imported here (after the
# helpers above exist) so those modules can reuse T, B, F, tag and the shared field definitions.
from . import catalog_more as _more, catalog_entra as _entra, catalog_spo as _spo, catalog_extra as _extra   # noqa: E402


def _merge(base, extra):
    out = list(base)
    for t in extra:
        after = t.get("after")
        idx = next((i for i, x in enumerate(out) if x["id"] == after), None) if after else None
        if idx is None:
            last = max((i for i, x in enumerate(out) if x["cat"] == t["cat"]), default=len(out) - 1)
            out.insert(last + 1, t)
        else:
            out.insert(idx + 1, t)
    return out


TOOLS = _merge(_merge(_merge(_merge(TOOLS, _more.TOOLS), _entra.TOOLS), _spo.TOOLS), _extra.TOOLS)
BY_ID = {t["id"]: t for t in TOOLS}

# 1.4.0: the Reports section (most reuse a Check's script with fixed settings, so it's built from BY_ID).
from . import catalog_reports as _rep   # noqa: E402
TOOLS = TOOLS + _rep.build(BY_ID)
BY_ID = {t["id"]: t for t in TOOLS}

# 1.6.0: Teams Admin Center, the M365 Admin Center's own tools (Contacts, Domains) and Entra ID's Groups list.
from . import catalog_teams as _teams   # noqa: E402
TOOLS = _merge(TOOLS, _teams.TOOLS)
BY_ID = {t["id"]: t for t in TOOLS}


def risk_of(tool, values):
    fn = tool.get("risk_for")
    return fn(values) if fn else tool["risk"]
