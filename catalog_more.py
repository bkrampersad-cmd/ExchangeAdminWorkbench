"""More Exchange tools (1.3.0): checks, everyday changes, advanced fixes and tenant settings.

Same conventions as tools_catalog.py. Tools carry "after": <tool id> to sit next
to a related tool in the section list.
"""

from datetime import datetime, timedelta

from .exo import q, qlist
from .psworker import PSError
from .tools_catalog import T, B, F, tag, U, ONE, _ra_perm

ONOFF = ["No change", "On", "Off"]


def _onoff(v, key):
    x = v.get(key) or "No change"
    return None if x == "No change" else (x == "On")


def _date(expr):
    return f"$(try {{ ([datetime]{expr}).ToString('yyyy-MM-dd HH:mm') }} catch {{ '' }})"


# ===========================================================================
# CHECKS
# ===========================================================================

def _restricted(v, targets):
    s = tag("restricted", v) + r"""@(Get-BlockedSenderAddress -ErrorAction Stop) | ForEach-Object {
  [pscustomobject]@{ Sender = "$($_.SenderAddress)"; Reason = "$($_.Reason)"; Blocked = $(try { ([datetime]$_.CreatedDatetime).ToString('yyyy-MM-dd HH:mm') } catch { "$($_.CreatedDatetime)" })
    Expires = $(try { ([datetime]$_.ExpiresOn).ToString('yyyy-MM-dd') } catch { '' }) } }"""
    return s, "Get-BlockedSenderAddress"


def _ra_unblock(r):
    return r.get("Sender") and (
        f"Remove-BlockedSenderAddress -SenderAddress {q(r['Sender'])} -Reason 'Unblocked after securing the account (Exchange Admin Workbench)' -ErrorAction Stop",
        f"Remove-BlockedSenderAddress -SenderAddress {r['Sender']} -Reason \"Unblocked after securing the account\"")


LIST_TYPES = ["Sender", "Url", "FileHash"]


def _allowblock(v, targets):
    lt = v.get("ltype") or "Sender"
    s = tag("allowblock", v) + T(r"""foreach ($__a in @('Allow', 'Block')) {
  $__p = @{ ListType = __LT__; ErrorAction = 'Stop' }; $__p[$__a] = $true
  @(Get-TenantAllowBlockListItems @__p) | ForEach-Object {
    [pscustomobject]@{ Value = "$($_.Value)"; Action = "$($_.Action)"; Expires = $(if ($_.ExpirationDate) { ([datetime]$_.ExpirationDate).ToString('yyyy-MM-dd') } else { 'Never' })
      LastUsed = $(try { ([datetime]$_.LastUsedDate).ToString('yyyy-MM-dd') } catch { '' }); Notes = "$($_.Notes)"; ListType = __LT__; Id = "$($_.Identity)" } } }""", LT=q(lt))
    return s, f"Get-TenantAllowBlockListItems -ListType {lt} -Allow ; -Block"


def _ra_tabl_remove(r):
    return r.get("Id") and (f"Remove-TenantAllowBlockListItems -ListType {q(r['ListType'])} -Ids {q(r['Id'])} -ErrorAction Stop",
                            f"Remove-TenantAllowBlockListItems -ListType {r['ListType']} -Ids {r['Id']}   # {r.get('Value')}")


def _protocols(v, targets):
    if targets is None:
        src, disp = "Get-CASMailbox -ResultSize Unlimited", "Get-CASMailbox -ResultSize Unlimited"
    else:
        src = f"{qlist(targets)} | ForEach-Object {{ Get-CASMailbox -Identity $_ }}"
        disp = "Get-CASMailbox " + ", ".join(targets[:3])
    s = tag("protocols", v) + src + r""" | ForEach-Object {
  [pscustomobject]@{ Mailbox = "$($_.PrimarySmtpAddress)"; OWA = [bool]$_.OWAEnabled; ActiveSync = [bool]$_.ActiveSyncEnabled; Outlook = [bool]$_.MAPIEnabled
    EWS = [bool]$_.EwsEnabled; POP = [bool]$_.PopEnabled; IMAP = [bool]$_.ImapEnabled
    SmtpAuth = $(if ($null -eq $_.SmtpClientAuthenticationDisabled) { 'Tenant default' } elseif ($_.SmtpClientAuthenticationDisabled) { 'Off' } else { 'On' }) } }"""
    return s, disp


def _ra_popimap_off(r):
    return (f"Set-CASMailbox -Identity {q(r['Mailbox'])} -PopEnabled $false -ImapEnabled $false -ErrorAction Stop",
            f"Set-CASMailbox -Identity {r['Mailbox']} -PopEnabled $false -ImapEnabled $false")


def _recent(v, targets):
    days = max(1, min(365, int(v.get("days") or 30)))
    s = tag("recent", v) + T(r"""$__since = (Get-Date).AddDays(-__DAYS__)
Get-Recipient -ResultSize Unlimited | Where-Object { $_.WhenCreated -gt $__since } | Sort-Object WhenCreated -Descending | ForEach-Object {
  [pscustomobject]@{ Name = "$($_.DisplayName)"; Address = "$($_.PrimarySmtpAddress)"; Type = "$($_.RecipientTypeDetails)"
    Created = $(try { ([datetime]$_.WhenCreated).ToString('yyyy-MM-dd HH:mm') } catch { '' }); Hidden = [bool]$_.HiddenFromAddressListsEnabled } }""", DAYS=days)
    return s, f"Get-Recipient -ResultSize Unlimited | Where-Object WhenCreated -gt (Get-Date).AddDays(-{days})"


AUDIT_OPS = {
    "Deleted email": "SoftDelete,HardDelete,MoveToDeletedItems",
    "Inbox rule changes": "New-InboxRule,Set-InboxRule,Remove-InboxRule,Enable-InboxRule,Disable-InboxRule,UpdateInboxRules",
    "Mailbox sign-ins": "MailboxLogin,UserLoggedIn,UserLoginFailed",
    "Mailbox permission and forwarding changes": "Add-MailboxPermission,Remove-MailboxPermission,Add-RecipientPermission,Remove-RecipientPermission,Set-Mailbox,Add-MailboxFolderPermission,Set-MailboxFolderPermission",
    "Email sent (Send As / on behalf)": "Send,SendAs,SendOnBehalf",
    "Any activity": "",
}


def _audit(v, targets):
    days = max(1, min(180, int(v.get("days") or 7)))
    ops = AUDIT_OPS.get(v.get("activity") or "Deleted email", "")
    mx = max(1, min(5000, int(v.get("max") or 1000)))
    user = (v.get("user") or "").strip()
    s = tag("audit", v) + T(r"""$__p = @{ StartDate = (Get-Date).AddDays(-__DAYS__); EndDate = (Get-Date).AddMinutes(5); ResultSize = __MAX__; ErrorAction = 'Stop' }
if (__USER__) { $__p.UserIds = __USER__ }
if (__OPS__) { $__p.Operations = (__OPS__ -split ',') }
@(Search-UnifiedAuditLog @__p) | Sort-Object CreationDate -Descending | ForEach-Object {
  $d = try { $_.AuditData | ConvertFrom-Json } catch { $null }
  $subj = @(@($d.AffectedItems | ForEach-Object { $_.Subject }) + @($d.Item.Subject)) | Where-Object { $_ } | Select-Object -First 3
  $par = @($d.Parameters | ForEach-Object { "$($_.Name)=$($_.Value)" }) -join '; '
  [pscustomobject]@{ Time = $(try { ([datetime]$_.CreationDate).ToString('yyyy-MM-dd HH:mm') } catch { '' }); User = "$($_.UserIds)"; Activity = "$($_.Operations)"
    Mailbox = "$($d.MailboxOwnerUPN)"; IP = "$($d.ClientIP)$($d.ClientIPAddress)"; App = "$($d.ClientInfoString)"
    Details = (@(($subj -join ' | '), $par, "$($d.ObjectId)") | Where-Object { $_ } | Select-Object -First 1) } }""",
                            DAYS=days, MAX=mx, USER=q(user), OPS=q(ops))
    return s, (f"Search-UnifiedAuditLog -StartDate (Get-Date).AddDays(-{days}) -EndDate (Get-Date)" + (f" -UserIds {user}" if user else "")
               + (f" -Operations {ops}" if ops else "") + f" -ResultSize {mx}")


def _transport_rules(v, targets):
    s = tag("transport_rules", v) + r"""Get-TransportRule | ForEach-Object {
  [pscustomobject]@{ Rule = "$($_.Name)"; State = "$($_.State)"; Priority = $_.Priority; Mode = "$($_.Mode)"
    Description = ("$($_.Description)" -replace '\s+', ' ').Trim(); Changed = $(try { ([datetime]$_.WhenChanged).ToString('yyyy-MM-dd') } catch { '' }); Identity = "$($_.Guid)" } }"""
    return s, "Get-TransportRule"


def _ra_trule(verb):
    def b(r):
        if not r.get("Identity"):
            return None
        if verb == "Delete":
            return (f"Remove-TransportRule -Identity {q(r['Identity'])} -Confirm:$false -ErrorAction Stop", f"Remove-TransportRule -Identity \"{r['Rule']}\"")
        return (f"{verb}-TransportRule -Identity {q(r['Identity'])} -Confirm:$false -ErrorAction Stop", f"{verb}-TransportRule -Identity \"{r['Rule']}\"")
    return b


def _rooms(v, targets):
    s = tag("rooms", v) + r"""Get-Mailbox -ResultSize Unlimited -RecipientTypeDetails RoomMailbox,EquipmentMailbox | ForEach-Object {
  $c = Get-CalendarProcessing -Identity "$($_.PrimarySmtpAddress)"
  [pscustomobject]@{ Room = "$($_.DisplayName)"; Email = "$($_.PrimarySmtpAddress)"; Type = $(if ("$($_.RecipientTypeDetails)" -eq 'RoomMailbox') { 'Room' } else { 'Equipment' })
    Capacity = $_.ResourceCapacity; Booking = "$($c.AutomateProcessing)"; AllowConflicts = [bool]$c.AllowConflicts; WindowDays = $c.BookingWindowInDays
    MaxMinutes = $c.MaximumDurationInMinutes; WhoCanBook = $(if ($c.AllBookInPolicy) { 'Everyone' } else { (@($c.BookInPolicy) -join ', ') })
    ShowSubject = (-not $c.DeleteSubject) } }"""
    return s, "Get-Mailbox -RecipientTypeDetails RoomMailbox,EquipmentMailbox | Get-CalendarProcessing"


def _folder_sizes(v, targets):
    s = tag("folder_sizes", v) + T(r"""$__fmt = { param($b) if ($b -ge 1TB) { '{0:N2} TB' -f ($b / 1TB) } elseif ($b -ge 1GB) { ('{0:N1}' -f ($b / 1GB)) -replace '\.0$', '' -replace '$', ' GB' } elseif ($b -ge 1MB) { '{0:N0} MB' -f ($b / 1MB) } else { '{0:N0} KB' -f ($b / 1KB) } }
$__orgAx = $false; try { $__orgAx = [bool](Get-OrganizationConfig -ErrorAction Stop).AutoExpandingArchiveEnabled } catch { }
foreach ($__m in __TARGETS__) {
  # The whole mailbox first: size against its quota (Recoverable Items has its own quota, shown separately)
  $__mb = Get-EXOMailbox -Identity $__m -Properties ProhibitSendQuota,RecoverableItemsQuota,ArchiveStatus,ArchiveQuota,AutoExpandingArchiveEnabled -ErrorAction Stop
  $__st = Get-EXOMailboxStatistics -Identity $__mb.ExchangeGuid -ErrorAction Stop
  $__tot = ConvertTo-XdBytes $__st.TotalItemSize.Value; $__del = ConvertTo-XdBytes $__st.TotalDeletedItemSize.Value
  $__q = ConvertTo-XdBytes $__mb.ProhibitSendQuota; $__rq = ConvertTo-XdBytes $__mb.RecoverableItemsQuota
  [pscustomobject]@{ Mailbox = $__m; Folder = '(Entire mailbox)'
    Summary = $(if ($__q -gt 0) { '{0} of {1} ({2:N0}% full)' -f (& $__fmt $__tot), (& $__fmt $__q), (100 * $__tot / $__q) } else { '{0} (no quota)' -f (& $__fmt $__tot) })
    Items = [int64]$__st.ItemCount; SizeMB = [math]::Round($__tot / 1MB, 1); SizeGB = [math]::Round($__tot / 1GB, 2)
    QuotaGB = $(if ($__q -gt 0) { [math]::Round($__q / 1GB, 0) } else { 'Unlimited' })
    PercentOfQuota = $(if ($__q -gt 0) { [math]::Round(100 * $__tot / $__q, 1) } else { $null }); PercentOfMailbox = $null; Type = 'Total' }
  [pscustomobject]@{ Mailbox = $__m; Folder = '(Recoverable Items)'
    Summary = $(if ($__rq -gt 0) { '{0} of {1} ({2:N0}% full), its own quota' -f (& $__fmt $__del), (& $__fmt $__rq), (100 * $__del / $__rq) } else { & $__fmt $__del })
    Items = [int64]$__st.DeletedItemCount; SizeMB = [math]::Round($__del / 1MB, 1); SizeGB = [math]::Round($__del / 1GB, 2)
    QuotaGB = $(if ($__rq -gt 0) { [math]::Round($__rq / 1GB, 0) } else { '' })
    PercentOfQuota = $(if ($__rq -gt 0) { [math]::Round(100 * $__del / $__rq, 1) } else { $null }); PercentOfMailbox = $null; Type = 'Total' }
  # The archive mailbox: its own size and quota (auto-expanding archives grow past the quota up to 1.5 TB)
  if ("$($__mb.ArchiveStatus)" -eq 'Active') {
    $__as = Get-EXOMailboxStatistics -Identity $__mb.ExchangeGuid -Archive -ErrorAction SilentlyContinue
    $__ab = ConvertTo-XdBytes $__as.TotalItemSize.Value; $__aq = ConvertTo-XdBytes $__mb.ArchiveQuota
    $__ax = $__orgAx -or [bool]$__mb.AutoExpandingArchiveEnabled
    [pscustomobject]@{ Mailbox = $__m; Folder = '(Archive)'
      Summary = $(if ($__ax) { '{0} used, its own quota: auto-expanding up to 1.5 TB ({1:N0}% of 1.5 TB)' -f (& $__fmt $__ab), (100 * $__ab / 1.5TB) }
                  elseif ($__aq -gt 0) { '{0} of {1} ({2:N0}% full), its own quota; can grow to 1.5 TB once auto-expanding archiving is on' -f (& $__fmt $__ab), (& $__fmt $__aq), (100 * $__ab / $__aq) } else { & $__fmt $__ab })
      Items = [int64]$__as.ItemCount; SizeMB = [math]::Round($__ab / 1MB, 1); SizeGB = [math]::Round($__ab / 1GB, 2)
      QuotaGB = $(if ($__ax) { 1536 } elseif ($__aq -gt 0) { [math]::Round($__aq / 1GB, 0) } else { '' })
      PercentOfQuota = $(if ($__ax) { [math]::Round(100 * $__ab / 1.5TB, 1) } elseif ($__aq -gt 0) { [math]::Round(100 * $__ab / $__aq, 1) } else { $null })
      PercentOfMailbox = $null; Type = 'Total' }
  } else {
    [pscustomobject]@{ Mailbox = $__m; Folder = '(Archive)'; Summary = 'No archive (Advanced Fixes › Turn the archive on or off)'
      Items = $null; SizeMB = $null; SizeGB = $null; QuotaGB = ''; PercentOfQuota = $null; PercentOfMailbox = $null; Type = 'Total' }
  }
  Get-MailboxFolderStatistics -Identity $__m __SCOPE__ -ErrorAction Stop | ForEach-Object {
    $__fb = ConvertTo-XdBytes $_.FolderSize
    $__p = $(if ($__tot -gt 0) { [math]::Round(100 * $__fb / $__tot, 1) } else { $null })
    [pscustomobject]@{ Mailbox = $__m; Folder = "$($_.FolderPath)"; Summary = $(if ($null -ne $__p) { '{0} ({1}% of the mailbox)' -f (& $__fmt $__fb), $__p } else { & $__fmt $__fb })
      Items = $_.ItemsInFolder; SizeMB = [math]::Round($__fb / 1MB, 1); SizeGB = [math]::Round($__fb / 1GB, 2); QuotaGB = ''; PercentOfQuota = $null
      PercentOfMailbox = $__p; WithSubfoldersMB = [math]::Round((ConvertTo-XdBytes $_.FolderAndSubfolderSize) / 1MB, 1); Type = "$($_.FolderType)" } } | Sort-Object SizeMB -Descending | Select-Object -First __TOP__
  # The archive's own biggest folders (optional)
  if (__ARCHFOLDERS__ -and "$($__mb.ArchiveStatus)" -eq 'Active') {
    Get-MailboxFolderStatistics -Identity $__m -Archive -ErrorAction SilentlyContinue | Where-Object { $_.FolderType -ne 'Root' -and "$($_.FolderPath)" -notlike '/Recoverable Items*' -and "$($_.FolderPath)" -notlike '/Audits*' -and "$($_.FolderPath)" -notlike '/Calendar Logging*' } | ForEach-Object {
      $__fb = ConvertTo-XdBytes $_.FolderSize
      $__p = $(if ($__ab -gt 0) { [math]::Round(100 * $__fb / $__ab, 1) } else { $null })
      [pscustomobject]@{ Mailbox = $__m; Folder = "Archive: $($_.FolderPath)"; Summary = $(if ($null -ne $__p) { '{0} ({1}% of the archive)' -f (& $__fmt $__fb), $__p } else { & $__fmt $__fb })
        Items = $_.ItemsInFolder; SizeMB = [math]::Round($__fb / 1MB, 1); SizeGB = [math]::Round($__fb / 1GB, 2); QuotaGB = ''; PercentOfQuota = $null
        PercentOfMailbox = $null; WithSubfoldersMB = [math]::Round((ConvertTo-XdBytes $_.FolderAndSubfolderSize) / 1MB, 1); Type = "Archive $($_.FolderType)" } } | Sort-Object SizeMB -Descending | Select-Object -First __TOP__
  } }""",
                                   TARGETS=qlist(targets or []), SCOPE="", ARCHFOLDERS="$true" if v.get("archfolders") else "$false",
                                   TOP=max(5, min(500, int(v.get("top") or 50))))
    if not v.get("ri"):
        s = s.replace("-ErrorAction Stop | ForEach-Object", "-ErrorAction Stop | Where-Object { \"$($_.FolderPath)\" -notlike '/Recoverable Items*' -and \"$($_.FolderPath)\" -notlike '/Audits*' -and \"$($_.FolderPath)\" -notlike '/Calendar Logging*' } | ForEach-Object", 1)
    return s, "Get-MailboxFolderStatistics -Identity " + ", ".join((targets or [])[:3]) + " | Sort-Object FolderSize -Descending"


def _junk_config(v, targets):
    s = tag("junk_config", v) + T(r"""foreach ($__m in __TARGETS__) { try {
  $j = Get-MailboxJunkEmailConfiguration -Identity $__m -ErrorAction Stop
  [pscustomobject]@{ Mailbox = $__m; JunkFilter = [bool]$j.Enabled; SafeSenders = @($j.TrustedSendersAndDomains).Count; Blocked = @($j.BlockedSendersAndDomains).Count
    SafeList = (@($j.TrustedSendersAndDomains) | Select-Object -First 15) -join '; '; BlockedList = (@($j.BlockedSendersAndDomains) | Select-Object -First 15) -join '; '
    ContactsTrusted = [bool]$j.ContactsTrusted }
} catch { [pscustomobject]@{ Mailbox = $__m; JunkFilter = 'Error'; SafeList = $_.Exception.Message } } }""", TARGETS=qlist(targets or []))
    return s, "Get-MailboxJunkEmailConfiguration " + ", ".join((targets or [])[:3])


ACCESS_KINDS = {"UserMailbox": "User mailbox", "SharedMailbox": "Shared mailbox", "RoomMailbox": "Room mailbox",
                "EquipmentMailbox": "Equipment mailbox", "SchedulingMailbox": "Scheduling mailbox", "GroupMailbox": "Microsoft 365 group",
                "MailUniversalDistributionGroup": "Distribution list", "MailUniversalSecurityGroup": "Mail-enabled security group",
                "MailContact": "Contact", "MailUser": "Mail user"}
ACCESS_FOLDERS = (("Calendar", "Calendar"), ("Inbox", "Inbox"), ("", "Top of mailbox"))


def _access_by_user(ctx, v, targets, emit):
    """Everything a person can open, send as or manage: Full Access, Send As, Send on Behalf (each also through the
    security groups they're in), and optionally calendar/Inbox folder permissions, groups they own, and mailboxes that
    forward mail to them. Every row says how the access is given (Via) so it can be removed in the right place."""
    from .workflows import require_exo
    require_exo(ctx)
    person = targets[0]
    res = ctx.run(ctx.exo, (tag("access_who", v) + f"$__r = Get-Recipient -Identity {q(person)} -ErrorAction Stop\n"
                            "[pscustomobject]@{ Dn = \"$($__r.DistinguishedName)\"; Smtp = \"$($__r.PrimarySmtpAddress)\"; Name = \"$($__r.DisplayName)\" }",
                            f"Get-Recipient -Identity {person}"), json_out=True, strict=True, kb_op="access")
    who = res.first() or {}
    if not who.get("Smtp"):
        raise PSError(res.errors[0] if res.errors else f"{person} not found.")
    dn = who["Dn"].replace("'", "''")
    me = who["Smtp"].lower()
    # Who to look for: the person, plus the mail-enabled security groups they're in (Full Access and Send As can be
    # given to a group, and everyone in it gets the access).
    principals = [{"Smtp": who["Smtp"], "Dn": who["Dn"], "Via": "Direct"}]
    if v.get("groups", True):
        gr = ctx.run(ctx.exo, (tag("access_groups", v) + T(r"""Get-Recipient -ResultSize Unlimited -RecipientTypeDetails MailUniversalSecurityGroup -Filter "Members -eq '__DN__'" | ForEach-Object {
  [pscustomobject]@{ Name = "$($_.DisplayName)"; Smtp = "$($_.PrimarySmtpAddress)"; Dn = "$($_.DistinguishedName)" } }""", DN=dn),
                               f"Get-Recipient -RecipientTypeDetails MailUniversalSecurityGroup -Filter \"Members -eq '<{person}>'\""),
                     json_out=True, kb_op="access")
        for g in gr.items():
            if g.get("Smtp"):
                principals.append({"Smtp": g["Smtp"], "Dn": g.get("Dn") or "", "Via": "Group: " + (g.get("Name") or g["Smtp"])})
        if len(principals) > 1:
            ctx.log(f"{who.get('Name') or person} is in {len(principals) - 1} mail-enabled security group(s); checking their access too.")
    lst = ctx.run(ctx.exo, (tag("access_list", v) + "Get-Recipient -ResultSize Unlimited -RecipientTypeDetails UserMailbox,SharedMailbox,RoomMailbox,EquipmentMailbox | ForEach-Object { [pscustomobject]@{ Smtp = \"$($_.PrimarySmtpAddress)\"; Name = \"$($_.DisplayName)\"; Type = \"$($_.RecipientTypeDetails)\" } }",
                            "Get-Recipient -ResultSize Unlimited -RecipientTypeDetails UserMailbox,SharedMailbox,RoomMailbox,EquipmentMailbox"),
                  json_out=True, kb_op="access")
    info = {}
    for x in lst.items():
        if isinstance(x, dict) and x.get("Smtp"):
            info[x["Smtp"].lower()] = (x.get("Name") or "", ACCESS_KINDS.get(x.get("Type"), x.get("Type") or ""))
    mbxs = [k for k in info if k != me]
    by_name = {}
    for k, (n, _k) in info.items():
        by_name.setdefault(n.lower(), k)

    def out(mailbox, perm, p, detail=""):
        key = (mailbox or "").lower()
        if key not in info and key in by_name:          # Get-RecipientPermission can give the display name
            key = by_name[key]
            mailbox = key
        name, kind = info.get(key, ("", ""))
        emit({"Mailbox": mailbox, "Name": name, "Type": kind, "Permission": perm, "Via": p["Via"], "Who": p["Smtp"], "Detail": detail})

    for p in principals:
        ctx.check()
        sa = ctx.run(ctx.exo, (tag("access_sendas", v) + f"Get-RecipientPermission -Trustee {q(p['Smtp'])} -ResultSize Unlimited -ErrorAction Stop | "
                               "Where-Object { $_.AccessRights -contains 'SendAs' } | ForEach-Object { [pscustomobject]@{ Mailbox = \"$($_.Identity)\" } }",
                               f"Get-RecipientPermission -Trustee {p['Smtp']} -ResultSize Unlimited"), json_out=True, kb_op="access")
        for r in sa.items():
            out(r.get("Mailbox"), "Send As", p)
        sob = ctx.run(ctx.exo, (tag("access_sob", v) + T(r"""Get-Mailbox -ResultSize Unlimited -Filter "GrantSendOnBehalfTo -eq '__DN__'" | ForEach-Object { [pscustomobject]@{ Mailbox = "$($_.PrimarySmtpAddress)" } }""",
                                                         DN=p["Dn"].replace("'", "''")),
                                f"Get-Mailbox -Filter \"GrantSendOnBehalfTo -eq '<{p['Smtp']}>'\""), json_out=True, kb_op="access")
        for r in sob.items():
            out(r.get("Mailbox"), "Send on Behalf", p)
    plist = qlist([p["Smtp"] for p in principals])
    by_smtp = {p["Smtp"].lower(): p for p in principals}
    ctx.log(f"Checking Full Access on {len(mbxs)} mailboxes (about 1 second each).")
    for i in range(0, len(mbxs), 25):
        ctx.check()
        batch = mbxs[i:i + 25]
        ctx.progress(i, len(mbxs), f"Full Access: mailboxes {i + 1}–{i + len(batch)} of {len(mbxs)}")
        fa = ctx.run(ctx.exo, (tag("access_fa", v) + T(r"""foreach ($__m in __B__) { foreach ($__u in __P__) { Get-MailboxPermission -Identity $__m -User $__u -ErrorAction SilentlyContinue |
  Where-Object { -not $_.IsInherited -and $_.AccessRights -match 'FullAccess' } | ForEach-Object { [pscustomobject]@{ Mailbox = $__m; User = $__u } } } }""",
                                                       B=qlist(batch), P=plist),
                               f"Get-MailboxPermission -User {who['Smtp']}  # mailboxes {i + 1}–{i + len(batch)}"),
                     json_out=True, quiet=i > 0, kb_op="access")
        for r in fa.items():
            out(r.get("Mailbox"), "Full Access", by_smtp.get((r.get("User") or "").lower(), principals[0]))
    if v.get("folders"):
        ctx.log(f"Checking calendar, Inbox and top-of-mailbox permissions on {len(mbxs)} mailboxes (this is the slow part).")
        for i in range(0, len(mbxs), 10):
            ctx.check()
            batch = mbxs[i:i + 10]
            ctx.progress(i, len(mbxs), f"Folder permissions: mailboxes {i + 1}–{i + len(batch)} of {len(mbxs)}")
            fp = ctx.run(ctx.exo, (tag("access_folders", v) + T(r"""foreach ($__m in __B__) { foreach ($__f in @('Calendar', 'Inbox', '')) { foreach ($__u in __P__) {
  $__p = Get-MailboxFolderPermission -Identity ('{0}:\{1}' -f $__m, $__f) -User $__u -ErrorAction SilentlyContinue
  if ($__p -and "$($__p.AccessRights)" -ne 'None') { [pscustomobject]@{ Mailbox = $__m; Folder = $__f; User = $__u; Rights = (@($__p.AccessRights) -join ', '); Flags = "$($__p.SharingPermissionFlags)" } } } } }""",
                                                                B=qlist(batch), P=plist),
                                   f"Get-MailboxFolderPermission <mailbox>:\\Calendar, \\Inbox, \\ -User {who['Smtp']}  # mailboxes {i + 1}–{i + len(batch)}"),
                         json_out=True, quiet=i > 0, kb_op="access")
            for r in fp.items():
                label = dict(ACCESS_FOLDERS).get(r.get("Folder") or "", r.get("Folder") or "Top of mailbox")
                flags = r.get("Flags") or ""
                perm = "Calendar delegate" if (label == "Calendar" and "Delegate" in flags) else f"{label} folder"
                out(r.get("Mailbox"), perm, by_smtp.get((r.get("User") or "").lower(), principals[0]),
                    (r.get("Rights") or "") + (f" ({flags})" if flags and flags != "None" else ""))
    if v.get("other", True):
        own = ctx.run(ctx.exo, (tag("access_owned", v) + T(r"""try { $__g = @(Get-Recipient -ResultSize Unlimited -RecipientTypeDetails MailUniversalDistributionGroup,MailUniversalSecurityGroup,GroupMailbox -Filter "ManagedBy -eq '__DN__'" -ErrorAction Stop) }
catch { $__g = @(Get-DistributionGroup -ResultSize Unlimited -Filter "ManagedBy -eq '__DN__'" -ErrorAction SilentlyContinue) + @(Get-UnifiedGroup -ResultSize Unlimited -Filter "ManagedBy -eq '__DN__'" -ErrorAction SilentlyContinue) }
$__g | Where-Object { $_ } | ForEach-Object { [pscustomobject]@{ Group = "$($_.PrimarySmtpAddress)"; Name = "$($_.DisplayName)"; Type = "$($_.RecipientTypeDetails)" } }""", DN=dn),
                                f"Get-Recipient -RecipientTypeDetails MailUniversalDistributionGroup,MailUniversalSecurityGroup,GroupMailbox -Filter \"ManagedBy -eq '<{person}>'\""),
                      json_out=True, kb_op="access")
        for r in own.items():
            info.setdefault((r.get("Group") or "").lower(), (r.get("Name") or "", ACCESS_KINDS.get(r.get("Type"), r.get("Type") or "")))
            out(r.get("Group"), "Group owner", principals[0], "Can change the members and settings")
        fw = ctx.run(ctx.exo, (tag("access_fwdto", v) + T(r"""$__seen = @{}
foreach ($__f in @("ForwardingAddress -eq '__DN__'", "ForwardingSmtpAddress -eq 'smtp:__SMTP__'")) {
  @(Get-Mailbox -ResultSize Unlimited -Filter $__f -ErrorAction SilentlyContinue) | ForEach-Object {
    if (-not $__seen["$($_.PrimarySmtpAddress)"]) { $__seen["$($_.PrimarySmtpAddress)"] = 1
      [pscustomobject]@{ Mailbox = "$($_.PrimarySmtpAddress)"; KeepsCopy = [bool]$_.DeliverToMailboxAndForward } } } }""", DN=dn, SMTP=who["Smtp"].replace("'", "''")),
                               f"Get-Mailbox -Filter \"ForwardingAddress -eq '<{person}>' -or ForwardingSmtpAddress -eq 'smtp:{who['Smtp']}'\""),
                     json_out=True, kb_op="access")
        for r in fw.items():
            out(r.get("Mailbox"), "Mail forwarded to them", principals[0],
                "A copy stays in the mailbox" if r.get("KeepsCopy") else "Not kept in the mailbox: they get all of it")
    ctx.log(f"Finished: everything {who.get('Name') or person} can open, send as or manage is listed.", "ok")


def _ra_access(r):
    """Remove one row of What can this person access?. Access through a group is removed from the group instead."""
    via = r.get("Via") or "Direct"
    if via != "Direct":
        return (f"granted through {via[len('Group: '):] if via.startswith('Group: ') else via}: remove them from that group "
                "(Everyday Changes › Group membership), or remove the group's access")
    p, m, who = r.get("Permission") or "", r.get("Mailbox"), r.get("Who")
    if p in ("Full Access", "Send As", "Send on Behalf"):
        return _ra_perm(r)
    if p == "Calendar delegate" or p.endswith(" folder"):
        folder = {"Calendar delegate": "Calendar", "Calendar folder": "Calendar", "Inbox folder": "Inbox"}.get(p, "")
        fid = f"{m}:\\{folder}"
        return (f"Remove-MailboxFolderPermission -Identity {q(fid)} -User {q(who)} -Confirm:$false -ErrorAction Stop",
                f"Remove-MailboxFolderPermission -Identity {fid} -User {who}")
    if p == "Group owner":
        if r.get("Type") == "Microsoft 365 group":
            return (f"Remove-UnifiedGroupLinks -Identity {q(m)} -LinkType Owners -Links {q(who)} -Confirm:$false -ErrorAction Stop",
                    f"Remove-UnifiedGroupLinks -Identity {m} -LinkType Owners -Links {who}")
        return (f"Set-DistributionGroup -Identity {q(m)} -ManagedBy @{{Remove = {q(who)}}} -BypassSecurityGroupManagerCheck -ErrorAction Stop",
                f"Set-DistributionGroup -Identity {m} -ManagedBy @{{Remove='{who}'}}")
    if p == "Mail forwarded to them":
        return (f"Set-Mailbox -Identity {q(m)} -ForwardingAddress $null -ForwardingSmtpAddress $null -DeliverToMailboxAndForward $false -ErrorAction Stop",
                f"Set-Mailbox -Identity {m} -ForwardingAddress $null -ForwardingSmtpAddress $null   # forwarding off")
    return None


def _group_settings(v, targets):
    if (v.get("gtype") or "").startswith("Microsoft 365"):
        s = tag("group_settings", v) + r"""Get-UnifiedGroup -ResultSize Unlimited | ForEach-Object {
  [pscustomobject]@{ Group = "$($_.DisplayName)"; Email = "$($_.PrimarySmtpAddress)"; Privacy = "$($_.AccessType)"
    OutsideMail = (-not $_.RequireSenderAuthenticationEnabled); Hidden = [bool]$_.HiddenFromAddressListsEnabled
    Owners = (@($_.ManagedBy) -join '; '); Members = $_.GroupMemberCount; Guests = $_.GroupExternalMemberCount } }"""
        return s, "Get-UnifiedGroup -ResultSize Unlimited"
    s = tag("group_settings", v) + r"""Get-DistributionGroup -ResultSize Unlimited | ForEach-Object {
  [pscustomobject]@{ Group = "$($_.DisplayName)"; Email = "$($_.PrimarySmtpAddress)"; Type = "$($_.RecipientTypeDetails)"
    OutsideMail = (-not $_.RequireSenderAuthenticationEnabled); Hidden = [bool]$_.HiddenFromAddressListsEnabled
    Owners = (@($_.ManagedBy) -join '; '); Join = "$($_.MemberJoinRestriction)"; Moderated = [bool]$_.ModerationEnabled } }"""
    return s, "Get-DistributionGroup -ResultSize Unlimited"


# ===========================================================================
# EVERYDAY CHANGES
# ===========================================================================

def _shared_create(ctx, v, targets, emit):
    from .workflows import require_exo
    require_exo(ctx)
    name, addr = (v.get("name") or "").strip(), (v.get("address") or "").strip()
    alias = "".join(c for c in addr.split("@")[0] if c.isalnum() or c in "._-")
    r = ctx.run(ctx.exo, (tag("shared_create", v) + f"New-Mailbox -Shared -Name {q(name)} -DisplayName {q(name)} -Alias {q(alias)} "
                          f"-PrimarySmtpAddress {q(addr)} -ErrorAction Stop | Out-Null",
                          f"New-Mailbox -Shared -Name \"{name}\" -PrimarySmtpAddress {addr}"), strict=True, kb_op="shared_create")
    emit({"Step": "Create shared mailbox", "Who": addr, "Result": "Done" if r.ok else "Error: " + (r.errors[0] if r.errors else "?")})
    if not r.ok:
        return
    members = [m for m in (v.get("members") or "").replace(",", "\n").split() if "@" in m]
    if members:
        ctx.sleep(1 if ctx.engine.demo else 15, "Waiting for the new mailbox to be ready")
    for m in members:
        for label, built in (("Full Access", (f"Add-MailboxPermission -Identity {q(addr)} -User {q(m)} -AccessRights FullAccess -InheritanceType All "
                                               f"-AutoMapping {B(v.get('automap', True))} -Confirm:$false -ErrorAction Stop | Out-Null",
                                               f"Add-MailboxPermission -Identity {addr} -User {m} -AccessRights FullAccess")),
                             ("Send As", (f"Add-RecipientPermission -Identity {q(addr)} -Trustee {q(m)} -AccessRights SendAs -Confirm:$false -ErrorAction Stop | Out-Null",
                                          f"Add-RecipientPermission -Identity {addr} -Trustee {m} -AccessRights SendAs"))):
            if label == "Send As" and not v.get("sendas", True):
                continue
            rr = ctx.run(ctx.exo, built, strict=True, kb_op="shared_create")
            if not rr.ok and "couldn't be found" in (rr.error_text or "").lower():
                ctx.sleep(30, "Exchange is still creating the mailbox; retrying")
                rr = ctx.run(ctx.exo, built, strict=True, kb_op="shared_create")
            emit({"Step": label, "Who": m, "Result": "Done" if rr.ok else "Error: " + (rr.errors[0] if rr.errors else "?")})
    ctx.log("Shared mailboxes don't need a license (under 50 GB, without an archive or litigation hold).", "ok")


def _contact_create(v, targets):
    s = tag("contact_create", v) + T(r"""New-MailContact -Name __NAME__ -DisplayName __NAME__ -ExternalEmailAddress __ADDR__ -ErrorAction Stop | Out-Null
if (__HIDE__) { Set-MailContact -Identity __ADDR__ -HiddenFromAddressListsEnabled $true -ErrorAction Stop }""",
                                     NAME=q((v.get("name") or "").strip()), ADDR=q((v.get("address") or "").strip()), HIDE=B(v.get("hide")))
    return s, f"New-MailContact -Name \"{v.get('name')}\" -ExternalEmailAddress {v.get('address')}"


def _dl_create(v, targets):
    members = [m for m in (v.get("members") or "").replace(",", "\n").split() if m.strip()]
    owners = [m for m in (v.get("owners") or "").replace(",", "\n").split() if m.strip()]
    typ = "Security" if (v.get("type") or "").startswith("Mail-enabled") else "Distribution"
    s = tag("dl_create", v) + T(r"""$__p = @{ Name = __NAME__; DisplayName = __NAME__; PrimarySmtpAddress = __ADDR__; Type = '__TYPE__'; ErrorAction = 'Stop' }
if (__MEMBERS__.Count) { $__p.Members = __MEMBERS__ }
if (__OWNERS__.Count) { $__p.ManagedBy = __OWNERS__; $__p.CopyOwnerToMember = $false }
New-DistributionGroup @__p | Out-Null
Set-DistributionGroup -Identity __ADDR__ -RequireSenderAuthenticationEnabled __INTERNAL__ -ErrorAction Stop""",
                                NAME=q((v.get("name") or "").strip()), ADDR=q((v.get("address") or "").strip()), TYPE=typ,
                                MEMBERS="@(" + ", ".join(q(m) for m in members) + ")", OWNERS="@(" + ", ".join(q(m) for m in owners) + ")",
                                INTERNAL=B(not v.get("outside")))
    return s, (f"New-DistributionGroup -Name \"{v.get('name')}\" -PrimarySmtpAddress {v.get('address')} -Type {typ}"
               + (f" -Members {', '.join(members[:5])}" if members else "") + f" ; Set-DistributionGroup -RequireSenderAuthenticationEnabled ${str(not v.get('outside')).lower()}")


def _dl_settings(t, v):
    parts = []
    o = v.get("outside") or "No change"
    if o != "No change":
        parts.append(f"-RequireSenderAuthenticationEnabled {B(o == 'Block')}")
    h = v.get("hide") or "No change"
    if h != "No change":
        parts.append(f"-HiddenFromAddressListsEnabled {B(h == 'Hide')}")
    j = v.get("join") or "No change"
    if j != "No change":
        parts.append(f"-MemberJoinRestriction {j}")
    own = [m for m in (v.get("owners") or "").replace(",", "\n").split() if m.strip()]
    if own:
        parts.append("-ManagedBy @{Add=" + ",".join(q(m) for m in own) + "} -BypassSecurityGroupManagerCheck")
    if not parts:
        return tag("dl_settings", v) + "throw 'Nothing to change: pick at least one setting.'", "(nothing to change)"
    cmd = f"Set-DistributionGroup -Identity {q(t)} " + " ".join(parts) + " -ErrorAction Stop"
    return tag("dl_settings", v) + cmd, cmd.replace(q(t), t).replace(" -ErrorAction Stop", "")


def _protocols_set(t, v):
    m = {"pop": "PopEnabled", "imap": "ImapEnabled", "eas": "ActiveSyncEnabled", "owa": "OWAEnabled", "ews": "EwsEnabled", "mapi": "MAPIEnabled"}
    parts = []
    for k, p in m.items():
        x = _onoff(v, k)
        if x is not None:
            parts.append(f"-{p} {B(x)}")
    sa = v.get("smtp") or "No change"
    if sa == "On":
        parts.append("-SmtpClientAuthenticationDisabled $false")
    elif sa == "Off":
        parts.append("-SmtpClientAuthenticationDisabled $true")
    elif sa == "Use tenant setting":
        parts.append("-SmtpClientAuthenticationDisabled $null")
    if not parts:
        return tag("protocols_set", v) + "throw 'Nothing to change: set at least one protocol to On or Off.'", "(nothing to change)"
    cmd = f"Set-CASMailbox -Identity {q(t)} " + " ".join(parts) + " -ErrorAction Stop"
    return tag("protocols_set", v) + cmd, cmd.replace(q(t), t).replace(" -ErrorAction Stop", "")


def _mobile_cleanup(ctx, v, targets, emit):
    from .workflows import require_exo
    require_exo(ctx)
    days = max(1, int(v.get("days") or 60))
    remove = (v.get("mode") or "").startswith("Remove")
    if targets is None:
        r = ctx.run(ctx.exo, (tag("mobile_users", v) + "Get-CASMailbox -ResultSize Unlimited -Filter \"HasActiveSyncDevicePartnership -eq `$true\" | ForEach-Object { \"$($_.PrimarySmtpAddress)\" }",
                              "Get-CASMailbox -ResultSize Unlimited -Filter \"HasActiveSyncDevicePartnership -eq $true\""), json_out=True)
        targets = [x for x in (r.data if isinstance(r.data, list) else [r.data]) if isinstance(x, str) and x]
        ctx.log(f"{len(targets)} mailboxes have mobile devices.")
    found = removed = 0
    for i, m in enumerate(targets):
        ctx.check()
        ctx.progress(i, len(targets), f"Mobile devices: {m}")
        res = ctx.run(ctx.exo, (tag("mobile_stats", v) + T(r"""$__cut = (Get-Date).AddDays(-__DAYS__)
@(Get-MobileDeviceStatistics -Mailbox __M__ -ErrorAction Stop) | ForEach-Object {
  $last = $_.LastSuccessSync; $first = $_.FirstSyncTime
  $stale = $(if ($last) { [datetime]$last -lt $__cut } else { (-not $first) -or ([datetime]$first -lt $__cut) })
  [pscustomobject]@{ Device = "$($_.DeviceFriendlyName)"; Model = "$($_.DeviceModel)"; OS = "$($_.DeviceOS)"
    LastSync = $(if ($last) { ([datetime]$last).ToString('yyyy-MM-dd') } else { 'Never' }); Stale = [bool]$stale; Identity = "$($_.Identity)"; Total = 0 } }""",
                                                            DAYS=days, M=q(m)),
                                f"Get-MobileDeviceStatistics -Mailbox {m}"), json_out=True, quiet=i > 0, kb_op="mobile")
        devs = res.items()
        for d in devs:
            if not d.get("Stale"):
                continue
            found += 1
            row = {"Mailbox": m, "Device": d.get("Device"), "Model": d.get("Model"), "OS": d.get("OS"), "LastSync": d.get("LastSync"),
                   "DevicesOnMailbox": len(devs), "Result": "Would remove" if not remove else "", "Identity": d.get("Identity")}
            if remove:
                rr = ctx.run(ctx.exo, (f"Remove-MobileDevice -Identity {q(d['Identity'])} -Confirm:$false -ErrorAction Stop",
                                       f"Remove-MobileDevice -Identity {d['Identity']}"), strict=True, kb_op="mobile")
                row["Result"] = "Removed" if rr.ok else "Error: " + (rr.errors[0] if rr.errors else "?")
                removed += rr.ok
            emit(row)
    ctx.log(f"{found} device(s) haven't synced in {days} days" + (f"; {removed} removed." if remove else ". Choose Remove old devices to remove them."),
            "ok" if found else "info")


def _junk_set(t, v):
    act = "Add" if (v.get("action") or "Add") == "Add" else "Remove"
    safe = [x for x in (v.get("safe") or "").replace(",", "\n").split() if x.strip()]
    blocked = [x for x in (v.get("blocked") or "").replace(",", "\n").split() if x.strip()]
    parts = []
    if safe:
        parts.append(f"-TrustedSendersAndDomains @{{{act}=" + ",".join(q(x) for x in safe) + "}")
    if blocked:
        parts.append(f"-BlockedSendersAndDomains @{{{act}=" + ",".join(q(x) for x in blocked) + "}")
    if not parts:
        return tag("junk_set", v) + "throw 'Enter at least one safe or blocked sender.'", "(nothing to change)"
    cmd = f"Set-MailboxJunkEmailConfiguration -Identity {q(t)} " + " ".join(parts) + " -ErrorAction Stop"
    return tag("junk_set", v) + cmd, cmd.replace(" -ErrorAction Stop", "")


def _room_set(t, v):
    parts = []
    bk = v.get("booking") or "No change"
    if bk != "No change":
        parts.append("-AutomateProcessing " + {"Accept automatically": "AutoAccept", "Delegate approves": "AutoUpdate", "Off": "None"}[bk])
    c = v.get("conflicts") or "No change"
    if c != "No change":
        parts.append(f"-AllowConflicts {B(c == 'Allow')}")
    if str(v.get("window") or "").strip():
        parts.append(f"-BookingWindowInDays {int(v['window'])}")
    if str(v.get("maxmin") or "").strip():
        parts.append(f"-MaximumDurationInMinutes {int(v['maxmin'])}")
    who = v.get("who") or "No change"
    people = [x for x in (v.get("people") or "").replace(",", "\n").split() if x.strip()]
    if who == "Everyone":
        parts.append("-AllBookInPolicy $true -BookInPolicy $null")
    elif who == "Only these people" and people:
        parts.append("-AllBookInPolicy $false -BookInPolicy " + ",".join(q(x) for x in people))
    lines = [tag("room_set", v)]
    if parts:
        lines.append(f"Set-CalendarProcessing -Identity {q(t)} " + " ".join(parts) + " -ErrorAction Stop")
    if str(v.get("capacity") or "").strip():
        lines.append(f"Set-Mailbox -Identity {q(t)} -ResourceCapacity {int(v['capacity'])} -ErrorAction Stop")
    if len(lines) == 1:
        lines.append("throw 'Nothing to change.'")
    return "\n".join(lines), f"Set-CalendarProcessing -Identity {t} " + " ".join(parts)


def _primary_addr(t, v):
    new = (v.get("new") or "").strip()
    return (tag("primary_addr", v) + f"Set-Mailbox -Identity {q(t)} -WindowsEmailAddress {q(new)} -ErrorAction Stop\n"
            f"[pscustomobject]@{{ Primary = \"$((Get-Mailbox -Identity {q(new)}).PrimarySmtpAddress)\" }}",
            f"Set-Mailbox -Identity {t} -WindowsEmailAddress {new}   # the old address stays as an alias")


def _sent_copy(t, v):
    on = (v.get("action") or "On") == "On"
    return (tag("sent_copy", v) + f"Set-Mailbox -Identity {q(t)} -MessageCopyForSentAsEnabled {B(on)} -MessageCopyForSendOnBehalfEnabled {B(on)} -ErrorAction Stop",
            f"Set-Mailbox -Identity {t} -MessageCopyForSentAsEnabled ${str(on).lower()} -MessageCopyForSendOnBehalfEnabled ${str(on).lower()}")


def _automap(t, v):
    who = (v.get("user") or "").strip()
    on = (v.get("action") or "").startswith("Show")
    return (tag("automap", v) + f"Remove-MailboxPermission -Identity {q(t)} -User {q(who)} -AccessRights FullAccess -InheritanceType All -Confirm:$false -ErrorAction Stop\n"
            f"Add-MailboxPermission -Identity {q(t)} -User {q(who)} -AccessRights FullAccess -InheritanceType All -AutoMapping {B(on)} -Confirm:$false -ErrorAction Stop | Out-Null",
            f"Remove-MailboxPermission -Identity {t} -User {who} -AccessRights FullAccess ; Add-MailboxPermission -Identity {t} -User {who} -AccessRights FullAccess -AutoMapping ${str(on).lower()}")


def _msg_limits(t, v):
    parts = []
    for k, p in (("send", "MaxSendSize"), ("receive", "MaxReceiveSize")):
        if str(v.get(k) or "").strip():
            parts.append(f"-{p} {max(1, min(150, int(v[k])))}MB")
    if str(v.get("recipients") or "").strip():
        parts.append(f"-RecipientLimits {max(1, min(1000, int(v['recipients'])))}")
    if not parts:
        return tag("msg_limits", v) + "throw 'Nothing to change.'", "(nothing to change)"
    cmd = f"Set-Mailbox -Identity {q(t)} " + " ".join(parts) + " -ErrorAction Stop"
    return tag("msg_limits", v) + cmd + f"\nGet-Mailbox -Identity {q(t)} | ForEach-Object {{ [pscustomobject]@{{ MaxSend = \"$($_.MaxSendSize)\".Split('(')[0].Trim(); MaxReceive = \"$($_.MaxReceiveSize)\".Split('(')[0].Trim(); Recipients = \"$($_.RecipientLimits)\" }} }}", \
        cmd.replace(q(t), t).replace(" -ErrorAction Stop", "")


# ===========================================================================
# ADVANCED FIXES
# ===========================================================================

def _search_purge(ctx, v, targets, emit):
    """Find an email in mailboxes with a compliance search and (optionally) delete it."""
    from .workflows import require_ipps
    require_ipps(ctx)
    mode = v.get("mode") or "Preview: count matches"
    subj, sender = (v.get("subject") or "").strip(), (v.get("sender") or "").strip()
    days = max(1, min(365, int(v.get("days") or 7)))
    if not subj and not sender:
        raise PSError("Enter the subject, the sender, or both, so the search can't match everyone's mail.")
    since = (datetime.now() - timedelta(days=days)).strftime("%Y-%m-%d")
    terms = []
    if subj:
        terms.append(f'subject:"{subj}"')
    if sender:
        terms.append(f"from:{sender}")
    terms.append(f"received>={since}")
    kql = " AND ".join(f"({t})" for t in terms)
    name = "EAW-" + datetime.now().strftime("%Y%m%d-%H%M%S")
    loc = "All" if targets is None else qlist(targets)
    r = ctx.run(ctx.ipps, (tag("search_purge", v) + f"New-ComplianceSearch -Name {q(name)} -ExchangeLocation {loc} -ContentMatchQuery {q(kql)} -ErrorAction Stop | Out-Null\n"
                           f"Start-ComplianceSearch -Identity {q(name)} -ErrorAction Stop",
                           f"New-ComplianceSearch -Name {name} -ExchangeLocation {'All' if targets is None else ', '.join(targets[:3])} -ContentMatchQuery '{kql}' ; Start-ComplianceSearch {name}"),
                strict=True, kb_op="search_purge")
    if not r.ok:
        raise PSError("Couldn't start the search: " + (r.errors[0] if r.errors else "?"))
    # Microsoft runs the search (and later the purge) on its own: track it on the Tasks page in case the app closes.
    tasks = getattr(ctx.engine, "tasks", None)
    acct = (ctx.profile or {}).get("id")
    what = f"\u201c{subj}\u201d" if subj else f"from {sender}"
    cid = tasks.add_cloud("compliance_search", f"Search for {what}", acct,
                          f"Get-ComplianceSearch -Identity {q(name)} | ForEach-Object {{ [pscustomobject]@{{ Status = \"$($_.Status)\"; "
                          f"Detail = \"$($_.Items) item(s) found\" }} }}", detail=f"Compliance search {name}",
                          origin="tool:search_purge") if tasks else None
    status = {}
    for _ in range(180):
        ctx.sleep(1 if ctx.engine.demo else 10, "Searching mailboxes")
        st = ctx.run(ctx.ipps, (f"Get-ComplianceSearch -Identity {q(name)} | ForEach-Object {{ [pscustomobject]@{{ Status = \"$($_.Status)\"; Items = $_.Items; Size = $_.Size; Results = \"$($_.SuccessResults)\" }} }}",
                                f"Get-ComplianceSearch -Identity {name}"), json_out=True, quiet=True)
        status = st.first() or {}
        if status.get("Status") == "Completed":
            if cid:
                tasks.update_cloud(cid, "Completed", f"{status.get('Items') or 0} item(s) found", finished=True)
            break
    else:
        raise PSError(f"The search is still running after 30 minutes. Check it later with Get-ComplianceSearch {name}.")
    hits = []
    for line in (status.get("Results") or "").replace("}", "").replace("{", "").split("\n"):
        line = line.strip().rstrip(",")
        if "Item count:" in line:
            try:
                where = line.split("Location:")[1].split(",")[0].strip()
                n = int(line.split("Item count:")[1].split(",")[0].strip())
            except (IndexError, ValueError):
                continue
            if n:
                hits.append((where, n))
    total = int(status.get("Items") or sum(n for _, n in hits))
    for where, n in sorted(hits, key=lambda x: -x[1]):
        emit({"Mailbox": where, "Matches": n, "Result": "Found" if mode.startswith("Preview") else ""})
    ctx.log(f"Search {name}: {total} matching item(s) in {len(hits)} mailbox(es). Query: {kql}", "ok" if total else "info")
    if mode.startswith("Preview") or not total:
        if not mode.startswith("Preview"):
            ctx.log("Nothing to delete.", "ok")
        return
    if total > 500 and not ctx.ask("Delete this many items?", f"The search matched {total} items in {len(hits)} mailboxes. "
                                                              "That's a lot for one phishing email; check the subject and sender "
                                                              "before deleting.", "Delete them"):
        ctx.log("Canceled before deleting.", "warn")
        return
    ptype = "HardDelete" if "permanently" in mode else "SoftDelete"
    a = ctx.run(ctx.ipps, (f"New-ComplianceSearchAction -SearchName {q(name)} -Purge -PurgeType {ptype} -Confirm:$false -ErrorAction Stop | Out-Null",
                           f"New-ComplianceSearchAction -SearchName {name} -Purge -PurgeType {ptype}"), strict=True, kb_op="search_purge")
    if not a.ok:
        raise PSError("Couldn't start the deletion: " + (a.errors[0] if a.errors else "?"))
    pid = tasks.add_cloud("compliance_purge", f"Delete {what} ({ptype})", acct,
                          f"Get-ComplianceSearchAction -Identity {q(name + '_Purge')} | ForEach-Object {{ [pscustomobject]@{{ "
                          f"Status = \"$($_.Status)\"; Detail = \"$($_.Results)\" }} }}", detail=f"{total} item(s) in {len(hits)} mailbox(es)",
                          origin="tool:search_purge") if tasks else None
    for _ in range(180):
        ctx.sleep(1 if ctx.engine.demo else 10, "Deleting the matching items")
        st = ctx.run(ctx.ipps, (f"Get-ComplianceSearchAction -Identity {q(name + '_Purge')} | ForEach-Object {{ \"$($_.Status)\" }}",
                                f"Get-ComplianceSearchAction -Identity {name}_Purge"), json_out=True, quiet=True)
        if "Completed" in str(st.data):
            if pid:
                tasks.update_cloud(pid, "Completed", f"{total} item(s) in {len(hits)} mailbox(es) deleted", finished=True)
            break
    ctx.log(f"Deleted ({ptype}). A purge removes at most 10 items per mailbox each run; run it again if a mailbox had "
            "more. Users can recover soft-deleted items from Recoverable Items for 14 days." if ptype == "SoftDelete" else
            "Permanently deleted (HardDelete). A purge removes at most 10 items per mailbox each run.", "ok")


def _cancel_meetings(t, v):
    days = max(1, min(1825, int(v.get("days") or 365)))
    prev = (v.get("mode") or "").startswith("Preview")
    s = tag("cancel_meetings", v) + (f"Remove-CalendarEvents -Identity {q(t)} -CancelOrganizedMeetings -QueryWindowInDays {days}"
                                     + (" -PreviewOnly -Confirm:$false -ErrorAction Stop -Verbose 4>&1 | ForEach-Object { [pscustomobject]@{ Meeting = \"$_\" } }" if prev
                                        else " -Confirm:$false -ErrorAction Stop"))
    return s, f"Remove-CalendarEvents -Identity {t} -CancelOrganizedMeetings -QueryWindowInDays {days}" + (" -PreviewOnly" if prev else "")


def _restore_into(ctx, v, targets, emit):
    from .workflows import require_exo
    require_exo(ctx)
    if (v.get("mode") or "").startswith("Check"):
        r = ctx.run(ctx.exo, (tag("restore_status", v) + r"""@(Get-MailboxRestoreRequest -ErrorAction Stop) | ForEach-Object { $s = Get-MailboxRestoreRequestStatistics -Identity $_.RequestGuid
  [pscustomobject]@{ Request = "$($_.Name)"; Target = "$($_.TargetMailbox)"; Status = "$($s.Status)"; Percent = $s.PercentComplete
    Items = $s.ItemsTransferred; Copied = "$($s.BytesTransferred)".Split('(')[0].Trim(); Failure = "$($s.FailureType) $($s.Message)".Trim() } }""",
                              "Get-MailboxRestoreRequest | Get-MailboxRestoreRequestStatistics"), json_out=True, kb_op="restore_into")
        for row in r.items():
            emit(row)
        if not r.items():
            ctx.log("No restore requests.", "ok")
        return
    src, dst = (v.get("source") or "").strip(), (v.get("target") or "").strip()
    folder = (v.get("folder") or "").strip() or f"Restored - {src}"
    r = ctx.run(ctx.exo, (tag("restore_into", v) + T(r"""$__s = @(Get-Mailbox -InactiveMailboxOnly -Identity __SRC__ -ErrorAction SilentlyContinue) + @(Get-Mailbox -SoftDeletedMailbox -Identity __SRC__ -ErrorAction SilentlyContinue) | Where-Object { $_ } | Select-Object -First 1
if (-not $__s) { throw "No deleted or inactive mailbox called __SRCTXT__. Checks > Unused & inactive mailboxes lists inactive ones." }
New-MailboxRestoreRequest -SourceMailbox "$($__s.DistinguishedName)" -TargetMailbox __DST__ -TargetRootFolder __FOLDER__ -AllowLegacyDNMismatch -ErrorAction Stop | Out-Null
[pscustomobject]@{ Source = "$($__s.PrimarySmtpAddress)"; Kind = $(if ($__s.IsInactiveMailbox) { 'Inactive' } else { 'Soft-deleted' }) }""",
                                                      SRC=q(src), SRCTXT=src.replace('"', ''), DST=q(dst), FOLDER=q(folder)),
                          f"New-MailboxRestoreRequest -SourceMailbox <{src}> -TargetMailbox {dst} -TargetRootFolder \"{folder}\" -AllowLegacyDNMismatch"),
                json_out=True, strict=True, kb_op="restore_into")
    d = r.first() or {}
    emit({"Source": d.get("Source") or src, "Kind": d.get("Kind", ""), "Target": dst, "Folder": folder,
          "Result": "Started" if r.ok else "Error: " + (r.errors[0] if r.errors else "?")})
    if r.ok:
        ctx.log("The copy runs in the background (minutes to hours). Run this tool again with Check status to follow it.", "ok")


def _remove_all_rules(t, v):
    s = tag("remove_all_rules", v) + T(r"""$__r = @(Get-InboxRule -Mailbox __M__ -IncludeHidden -ErrorAction Stop | Where-Object { $_.Name -ne 'Junk E-mail Rule' })
foreach ($x in $__r) { Remove-InboxRule -Mailbox __M__ -Identity $x.RuleIdentity -Confirm:$false -ErrorAction Stop }
[pscustomobject]@{ RulesRemoved = $__r.Count; Names = ($__r.Name -join ', ') }""", M=q(t))
    return s, f"Get-InboxRule -Mailbox {t} -IncludeHidden | Where-Object Name -ne 'Junk E-mail Rule' | Remove-InboxRule -Confirm:$false"


def _remove_access_everywhere(ctx, v, targets, emit):
    rows = []
    _access_by_user(ctx, v, targets, rows.append)
    if (v.get("mode") or "").startswith("Preview"):
        for r in rows:
            emit(dict(r, Result="Would remove"))
        ctx.log(f"{len(rows)} permission(s) found. Choose Remove everything to remove them.", "ok")
        return
    for r in rows:
        ctx.check()
        built = _ra_access(r)
        if not built or isinstance(built, str):
            emit(dict(r, Result="Skipped: " + (built or "nothing to remove here")))
            continue
        res = ctx.run(ctx.exo, built, strict=True, kb_op="access")
        emit(dict(r, Result="Removed" if res.ok else "Error: " + (res.errors[0] if res.errors else "?")))


def _softdeleted(v, targets):
    s = tag("softdeleted", v) + r"""Get-Mailbox -SoftDeletedMailbox -ResultSize Unlimited | ForEach-Object {
  [pscustomobject]@{ Mailbox = "$($_.PrimarySmtpAddress)"; Name = "$($_.DisplayName)"; Type = "$($_.RecipientTypeDetails)"
    Deleted = $(try { ([datetime]$_.WhenSoftDeleted).ToString('yyyy-MM-dd') } catch { '' }); Inactive = [bool]$_.IsInactiveMailbox
    LitigationHold = [bool]$_.LitigationHoldEnabled; Guid = "$($_.ExchangeGuid)" } }"""
    return s, "Get-Mailbox -SoftDeletedMailbox -ResultSize Unlimited"


def _ra_perm_delete(r):
    if r.get("Inactive") or r.get("LitigationHold"):
        return None
    return r.get("Guid") and (f"Remove-Mailbox -Identity {q(r['Guid'])} -PermanentlyDelete -Confirm:$false -ErrorAction Stop",
                              f"Remove-Mailbox -Identity {r['Guid']} -PermanentlyDelete   # {r.get('Mailbox')}")


def _archive_set(t, v):
    on = (v.get("action") or "Enable") == "Enable"
    if on:
        return (tag("archive_set", v) + f"Enable-Mailbox -Identity {q(t)} -Archive -ErrorAction Stop | Out-Null",
                f"Enable-Mailbox -Identity {t} -Archive")
    return (tag("archive_set", v) + f"Disable-Mailbox -Identity {q(t)} -Archive -Confirm:$false -ErrorAction Stop | Out-Null",
            f"Disable-Mailbox -Identity {t} -Archive")


# ===========================================================================
# TENANT-WIDE
# ===========================================================================

def _show(v):
    return (v.get("action") or "").startswith("Show")


def _rf(v):
    return "read" if _show(v) else "tenant"


def _block_org(v, targets):
    entries = [x for x in (v.get("entries") or "").replace(",", "\n").split() if x.strip()]
    days = str(v.get("days") or "").strip()
    exp = f"-ExpirationDate (Get-Date).AddDays({int(days)})" if days else "-NoExpiration"
    lst = qlist(entries)
    return (tag("block_org", v) + f"New-TenantAllowBlockListItems -ListType Sender -Block -Entries {lst} {exp} -Notes 'Blocked with Exchange Admin Workbench' -ErrorAction Stop | Out-Null",
            f"New-TenantAllowBlockListItems -ListType Sender -Block -Entries {', '.join(entries)} " + (f"-ExpirationDate <today + {days} days>" if days else "-NoExpiration"))


def _allow_org(v, targets):
    entries = [x for x in (v.get("entries") or "").replace(",", "\n").split() if x.strip()]
    return (tag("allow_org", v) + f"New-TenantAllowBlockListItems -ListType Sender -Allow -Entries {qlist(entries)} -RemoveAfter 45 -Notes 'Allowed with Exchange Admin Workbench' -ErrorAction Stop | Out-Null",
            f"New-TenantAllowBlockListItems -ListType Sender -Allow -Entries {', '.join(entries)} -RemoveAfter 45")


def _ext_tag(v, targets):
    if _show(v):
        return tag("ext_tag", v) + "Get-ExternalInOutlook | ForEach-Object { [pscustomobject]@{ Enabled = [bool]$_.Enabled; Exceptions = (@($_.AllowList) -join ', ') } }", "Get-ExternalInOutlook"
    on = v.get("action") == "Turn on"
    return tag("ext_tag", v) + f"Set-ExternalInOutlook -Enabled {B(on)} -ErrorAction Stop", f"Set-ExternalInOutlook -Enabled ${str(on).lower()}"


def _smtp_auth_org(v, targets):
    if _show(v):
        return tag("smtp_auth_org", v) + "[pscustomobject]@{ SmtpAuthTurnedOff = [bool](Get-TransportConfig).SmtpClientAuthenticationDisabled }", "Get-TransportConfig | SmtpClientAuthenticationDisabled"
    off = v.get("action") == "Turn off"
    return tag("smtp_auth_org", v) + f"Set-TransportConfig -SmtpClientAuthenticationDisabled {B(off)} -ErrorAction Stop", f"Set-TransportConfig -SmtpClientAuthenticationDisabled ${str(off).lower()}"


def _popimap_default(v, targets):
    if _show(v):
        return (tag("popimap_default", v) + "Get-CASMailboxPlan | ForEach-Object { [pscustomobject]@{ Plan = \"$($_.DisplayName)\"; POP = [bool]$_.PopEnabled; IMAP = [bool]$_.ImapEnabled } }",
                "Get-CASMailboxPlan")
    on = v.get("action") == "Turn on for new mailboxes"
    exist = v.get("existing")
    s = tag("popimap_default", v) + f"Get-CASMailboxPlan | Set-CASMailboxPlan -PopEnabled {B(on)} -ImapEnabled {B(on)} -ErrorAction Stop"
    if exist:
        s += f"\nGet-CASMailbox -ResultSize Unlimited | Set-CASMailbox -PopEnabled {B(on)} -ImapEnabled {B(on)} -ErrorAction Stop"
    return s, f"Get-CASMailboxPlan | Set-CASMailboxPlan -PopEnabled ${str(on).lower()} -ImapEnabled ${str(on).lower()}" + (" ; Get-CASMailbox -ResultSize Unlimited | Set-CASMailbox ..." if exist else "")


def _focused(v, targets):
    if _show(v):
        return tag("focused", v) + "[pscustomobject]@{ FocusedInbox = [bool](Get-OrganizationConfig).FocusedInboxOn }", "(Get-OrganizationConfig).FocusedInboxOn"
    on = v.get("action") == "Turn on"
    return tag("focused", v) + f"Set-OrganizationConfig -FocusedInboxOn {B(on)} -ErrorAction Stop", f"Set-OrganizationConfig -FocusedInboxOn ${str(on).lower()}"


def _dkim(v, targets):
    if _show(v):
        return (tag("dkim", v) + "Get-DkimSigningConfig | ForEach-Object { [pscustomobject]@{ Domain = \"$($_.Domain)\"; Enabled = [bool]$_.Enabled; Status = \"$($_.Status)\"; Selector1 = \"$($_.Selector1CNAME)\"; Selector2 = \"$($_.Selector2CNAME)\" } }",
                "Get-DkimSigningConfig")
    d = (v.get("domain") or "").strip()
    return (tag("dkim", v) + T(r"""if (-not (Get-DkimSigningConfig -Identity __D__ -ErrorAction SilentlyContinue)) { New-DkimSigningConfig -DomainName __D__ -Enabled $false -ErrorAction Stop | Out-Null }
$__c = Get-DkimSigningConfig -Identity __D__
[pscustomobject]@{ Domain = __D__; AddThisCNAME1 = "selector1._domainkey -> $($__c.Selector1CNAME)"; AddThisCNAME2 = "selector2._domainkey -> $($__c.Selector2CNAME)" }
Set-DkimSigningConfig -Identity __D__ -Enabled $true -ErrorAction Stop""", D=q(d)),
            f"Set-DkimSigningConfig -Identity {d} -Enabled $true   # creates the keys first if needed")


def _outbound(v, targets):
    if _show(v):
        return (tag("outbound", v) + "Get-HostedOutboundSpamFilterPolicy -Identity Default | ForEach-Object { [pscustomobject]@{ ExternalPerHour = $_.RecipientLimitExternalPerHour; InternalPerHour = $_.RecipientLimitInternalPerHour; PerDay = $_.RecipientLimitPerDay; WhenReached = \"$($_.ActionWhenThresholdReached)\"; AutoForwarding = \"$($_.AutoForwardingMode)\" } }",
                "Get-HostedOutboundSpamFilterPolicy -Identity Default")
    parts = []
    for k, p in (("ext", "RecipientLimitExternalPerHour"), ("int", "RecipientLimitInternalPerHour"), ("day", "RecipientLimitPerDay")):
        if str(v.get(k) or "").strip():
            parts.append(f"-{p} {max(0, min(10000, int(v[k])))}")
    act = {"Block the user from sending": "BlockUser", "Block until tomorrow": "BlockUserForToday", "Only alert": "Alert"}.get(v.get("when") or "")
    if act:
        parts.append(f"-ActionWhenThresholdReached {act}")
    if not parts:
        return tag("outbound", v) + "throw 'Nothing to change.'", "(nothing to change)"
    return tag("outbound", v) + "Set-HostedOutboundSpamFilterPolicy -Identity Default " + " ".join(parts) + " -ErrorAction Stop", \
        "Set-HostedOutboundSpamFilterPolicy -Identity Default " + " ".join(parts)


def _cal_sharing(v, targets):
    if _show(v):
        return (tag("cal_sharing", v) + "Get-SharingPolicy | ForEach-Object { [pscustomobject]@{ Policy = \"$($_.Name)\"; Default = [bool]$_.Default; Enabled = [bool]$_.Enabled; Domains = (@($_.Domains) -join '; ') } }",
                "Get-SharingPolicy")
    on = v.get("action") == "Turn on"
    return (tag("cal_sharing", v) + f"Get-SharingPolicy | Where-Object {{ $_.Default }} | Set-SharingPolicy -Enabled {B(on)} -ErrorAction Stop",
            f"Get-SharingPolicy | Where-Object Default | Set-SharingPolicy -Enabled ${str(on).lower()}")


def _ip_allow(v, targets):
    if _show(v):
        return (tag("ip_allow", v) + "Get-HostedConnectionFilterPolicy -Identity Default | ForEach-Object { [pscustomobject]@{ AllowedIPs = (@($_.IPAllowList) -join ', '); BlockedIPs = (@($_.IPBlockList) -join ', '); SafeList = [bool]$_.EnableSafeList } }",
                "Get-HostedConnectionFilterPolicy -Identity Default")
    ips = [x for x in (v.get("ips") or "").replace(",", "\n").split() if x.strip()]
    act = "Add" if v.get("action") == "Add addresses" else "Remove"
    return (tag("ip_allow", v) + f"Set-HostedConnectionFilterPolicy -Identity Default -IPAllowList @{{{act}=" + ",".join(q(x) for x in ips) + "} -ErrorAction Stop",
            f"Set-HostedConnectionFilterPolicy -Identity Default -IPAllowList @{{{act}={','.join(ips)}}}")


# ===========================================================================
# Catalog
# ===========================================================================

SHOW = "Show current setting"

TOOLS = [
    # ---------------- Checks
    {"id": "restricted", "cat": "checks", "after": "quarantine", "title": "Restricted entities (blocked senders)", "risk": "read",
     "summary": "Users Microsoft blocked from sending because they sent too much spam (usually a hacked account). Secure "
                "the account first (Entra ID Admin Center › Compromised account response), then select it and Unblock.",
     "fields": [], "batch": _restricted,
     "row_actions": [{"label": "Unblock selected…", "risk": "caution", "build": _ra_unblock, "remove": True,
                      "undo": "Hard to undo: Microsoft blocks the account again if it keeps sending spam, and there's a "
                              "limit on how often an account can be unblocked. Reset the password and check for "
                              "forwarding rules first. It can take up to 24 hours to send again."}]},
    {"id": "allowblock", "cat": "checks", "after": "restricted", "title": "Tenant allow/block list", "risk": "read",
     "summary": "Senders, domains, links and files your tenant always allows or blocks. Select entries to remove them.",
     "fields": [F("ltype", "List", "choice", options=LIST_TYPES)], "batch": _allowblock, "hide_cols": ["Id", "ListType"],
     "row_actions": [{"label": "Remove selected entries", "risk": "safe", "build": _ra_tabl_remove, "remove": True,
                      "undo": "Add them again: Tenant-wide › Block senders (whole tenant) or Allow a sender (whole tenant) (the values are in this report; export first)."}]},
    {"id": "protocols", "cat": "checks", "title": "Mailbox protocols (POP, IMAP, SMTP AUTH...)", "risk": "read",
     "summary": "Which ways each mailbox can be reached: Outlook, web, phones, EWS, POP, IMAP and SMTP AUTH. Old protocols "
                "are a common way in for attackers. Select mailboxes to turn POP and IMAP off.",
     "fields": [dict(U, all_label="All mailboxes")], "batch": _protocols,
     "row_actions": [{"label": "Turn off POP and IMAP", "risk": "safe", "build": _ra_popimap_off, "update": {"POP": False, "IMAP": False},
                      "undo": "Everyday Changes › Mailbox protocols › POP and IMAP On."}]},
    {"id": "recent", "cat": "checks", "title": "Recently created", "risk": "read",
     "summary": "Mailboxes, groups and contacts created in the last few days. Handy for checking new starters and "
                "spotting anything unexpected.",
     "fields": [F("days", "Created in the last (days)", "number", default=30)], "batch": _recent},
    {"id": "audit", "cat": "checks", "title": "Audit log search", "risk": "read",
     "summary": "Who deleted an email, changed an inbox rule, signed in, changed permissions or sent as someone. Searches "
                "the unified audit log (results can take up to an hour to appear).",
     "fields": [F("user", "Person who did it (optional)"),
                F("activity", "Activity", "choice", options=list(AUDIT_OPS)),
                F("days", "Days back (1–180)", "number", default=7), F("max", "Maximum results", "number", default=1000)],
     "batch": _audit},
    {"id": "transport_rules", "cat": "checks", "title": "Mail flow rules", "risk": "read",
     "summary": "Every mail flow (transport) rule with its state and what it does. Select rules to disable, enable or delete.",
     "fields": [], "batch": _transport_rules, "hide_cols": ["Identity"], "highlight": ("State", "Disabled"),
     "row_actions": [{"label": "Disable", "risk": "safe", "build": _ra_trule("Disable"), "update": {"State": "Disabled"}, "undo": "Enable."},
                     {"label": "Enable", "risk": "safe", "build": _ra_trule("Enable"), "update": {"State": "Enabled"}, "undo": "Disable."},
                     {"label": "Delete…", "risk": "danger", "build": _ra_trule("Delete"), "remove": True, "typed": "DELETE",
                      "undo": "Can't be undone: the rule has to be built again. Disable it instead if you're not sure."}]},
    {"id": "rooms", "cat": "checks", "title": "Rooms & equipment", "risk": "read",
     "summary": "Room and equipment mailboxes with capacity and booking rules (auto-accept, conflicts, who can book).",
     "fields": [], "batch": _rooms},
    {"id": "folder_sizes", "cat": "checks", "title": "Mailbox folder sizes", "risk": "read",
     "summary": "How full a mailbox is (for example 90 GB of 100 GB, 90%) and its biggest folders, to see why. "
                "The first rows are the whole mailbox, Recoverable Items and the archive. Each has its own quota: the "
                "archive is separate from the mailbox and, with auto-expanding archiving on, grows up to 1.5 TB. Each "
                "folder shows its size and share of the mailbox (or of the archive).",
     "fields": [U, F("top", "Show the biggest", "number", default=50), F("ri", "Include Recoverable Items and system folders", "bool", default=False),
                F("archfolders", "Also list the archive's biggest folders", "bool", default=False)],
     "batch": _folder_sizes},
    {"id": "junk_config", "cat": "checks", "title": "Safe & blocked senders (per user)", "risk": "read",
     "summary": "A user's own safe senders and blocked senders lists, and whether their junk filter is on.",
     "fields": [U], "batch": _junk_config},
    {"id": "access_by_user", "cat": "checks", "title": "What can this person access?", "risk": "read",
     "summary": "Every mailbox a person can open (Full Access) or send as (Send As, Send on Behalf), with its type, so "
                "shared mailboxes stand out. Also finds access they get through a security group, and optionally "
                "calendar delegate and folder permissions, groups they own and mailboxes forwarding mail to them. "
                "Select rows to remove the access. It checks every mailbox, so it takes a few minutes.",
     "fields": [F("targets", "Person", "users", single=True),
                F("groups", "Include access through security groups they're in", "bool", default=True),
                F("other", "Also list groups they own and mailboxes forwarding mail to them", "bool", default=True),
                F("folders", "Also check calendar delegate, Inbox and folder permissions (slower)", "bool", default=False)],
     "custom": _access_by_user,
     "row_actions": [{"label": "Remove selected access", "risk": "safe", "build": _ra_access, "remove": True,
                      "undo": "Everyday Changes › Give Full Access / Send As / Send on Behalf / Calendar sharing; "
                              "Distribution list settings (owners); Mail forwarding."}]},
    {"id": "group_settings", "cat": "checks", "title": "Group settings & owners", "risk": "read",
     "summary": "Distribution lists or Microsoft 365 groups with their owners, whether outside senders can email them, "
                "and whether they're hidden. Answers “why does my email to the group bounce?”.",
     "fields": [F("gtype", "Groups", "choice", options=["Distribution lists & mail-enabled security", "Microsoft 365 groups"])],
     "batch": _group_settings},

    # ---------------- Everyday Changes
    {"id": "shared_create", "cat": "changes", "title": "Create a shared mailbox", "risk": "safe",
     "summary": "A new shared mailbox (info@, accounts@ ...) with the people who should use it. No license needed under 50 GB.",
     "fields": [F("name", "Display name", required=True), F("address", "Email address", required=True),
                F("members", "People who use it (one per line)", "multiline"), F("sendas", "Also give them Send As", "bool", default=True),
                F("automap", "Add it to their Outlook automatically", "bool", default=True)],
     "custom": _shared_create, "undo": "Remove it in the Exchange admin center (it can be restored for 30 days)."},
    {"id": "contact_create", "cat": "changes", "title": "Create a mail contact", "risk": "safe",
     "summary": "An outside address in the address book (suppliers, accountants), so people can find it and add it to groups.",
     "fields": [F("name", "Display name", required=True), F("address", "Their email address", required=True),
                F("hide", "Hide from the address list", "bool", default=False)],
     "batch": _contact_create, "undo": "Remove-MailContact in the Console, or delete it in the Exchange admin center."},
    {"id": "dl_create", "cat": "changes", "title": "Create a distribution list", "risk": "safe",
     "summary": "A new distribution list (or mail-enabled security group) with members and owners.",
     "fields": [F("name", "Name", required=True), F("address", "Email address", required=True),
                F("type", "Type", "choice", options=["Distribution list", "Mail-enabled security group"]),
                F("members", "Members (one per line)", "multiline"), F("owners", "Owners (one per line, optional)", "multiline"),
                F("outside", "Allow email from outside the company", "bool", default=False)],
     "batch": _dl_create, "undo": "Remove-DistributionGroup in the Console, or delete it in the Exchange admin center."},
    {"id": "dl_settings", "cat": "changes", "title": "Distribution list settings", "risk": "safe",
     "summary": "Let outside senders email a list (or stop them), hide it, change who can join, or add owners.",
     "fields": [F("targets", "Lists (email addresses, one per line)", "users", noun="list"),
                F("outside", "Email from outside the company", "choice", options=["No change", "Allow", "Block"]),
                F("hide", "Address list", "choice", options=["No change", "Hide", "Show"]),
                F("join", "Who can join", "choice", options=["No change", "Open", "Closed", "ApprovalRequired"]),
                F("owners", "Add owners (one per line)", "multiline")],
     "each": _dl_settings, "undo": "Run it again with the previous settings (Checks › Group settings & owners shows them)."},
    {"id": "protocols_set", "cat": "changes", "title": "Mailbox protocols", "risk": "safe",
     "summary": "Turn POP, IMAP, ActiveSync (phones), Outlook on the web, EWS, Outlook (MAPI) or SMTP AUTH on or off for "
                "mailboxes. SMTP AUTH is what printers and scanners use to send mail.",
     "fields": [U, F("pop", "POP", "choice", options=ONOFF), F("imap", "IMAP", "choice", options=ONOFF),
                F("eas", "Phones (ActiveSync)", "choice", options=ONOFF), F("owa", "Outlook on the web", "choice", options=ONOFF),
                F("ews", "EWS (Mac Mail, some apps)", "choice", options=ONOFF), F("mapi", "Outlook desktop (MAPI)", "choice", options=ONOFF),
                F("smtp", "SMTP AUTH (printers, scanners)", "choice", options=["No change", "On", "Off", "Use tenant setting"])],
     "each": _protocols_set, "undo": "Run it again with the other setting (Checks › Mailbox protocols shows the current ones)."},
    {"id": "mobile_cleanup", "cat": "changes", "title": "Clean up old mobile devices", "risk": "safe",
     "summary": "Remove phone and tablet partnerships that haven't synced in a while, without wiping anything. Fixes "
                "“too many devices”. Preview first to see what would go.",
     "fields": [dict(U, all_label="All mailboxes with devices"), F("days", "Not synced in (days)", "number", default=60),
                F("mode", "Mode", "choice", options=["Preview (list only)", "Remove old devices"])],
     "custom": _mobile_cleanup, "risk_for": lambda v: "read" if (v.get("mode") or "").startswith("Preview") else "safe",
     "hide_cols": ["Identity"],
     "undo": "Nothing is wiped. A device that's still in use re-creates its partnership the next time it syncs (the user "
             "may be asked for their password)."},
    {"id": "junk_set", "cat": "changes", "title": "Safe & blocked senders", "risk": "safe",
     "summary": "Add senders or domains to a user's safe senders or blocked senders (what they'd do in Outlook), or remove them.",
     "fields": [U, F("safe", "Safe senders or domains (one per line)", "multiline"),
                F("blocked", "Blocked senders or domains (one per line)", "multiline"),
                F("action", "Action", "choice", options=["Add", "Remove"])],
     "each": _junk_set, "undo": "Run it again with the other action."},
    {"id": "room_set", "cat": "changes", "title": "Room booking settings", "risk": "safe",
     "summary": "How a room or equipment mailbox handles bookings: auto-accept, conflicts, how far ahead, maximum length, "
                "capacity and who can book. Blank fields are left alone.",
     "fields": [F("targets", "Rooms (email addresses, one per line)", "users", noun="room"),
                F("booking", "Booking requests", "choice", options=["No change", "Accept automatically", "Delegate approves", "Off"]),
                F("conflicts", "Overlapping meetings", "choice", options=["No change", "Decline", "Allow"]),
                F("window", "Book up to (days ahead)", "number"), F("maxmin", "Longest meeting (minutes)", "number"),
                F("capacity", "Capacity (people)", "number"),
                F("who", "Who can book", "choice", options=["No change", "Everyone", "Only these people"]),
                F("people", "People who can book (one per line)", "multiline")],
     "each": _room_set, "undo": "Run it again with the previous settings (Checks › Rooms & equipment shows them)."},
    {"id": "primary_addr", "cat": "changes", "title": "Primary email address", "risk": "safe",
     "summary": "Change the address a mailbox sends from (for example after a name change). The old address keeps "
                "working as an alias.",
     "fields": [ONE, F("new", "New primary address", required=True)], "each": _primary_addr,
     "undo": "Run it again with the old address.",
     "note": "For users synced from on-premises Active Directory, change the address there instead."},
    {"id": "sent_copy", "cat": "changes", "title": "Shared mailbox sent items", "risk": "safe",
     "summary": "Keep a copy of mail sent as (or on behalf of) a shared mailbox in the shared mailbox's own Sent Items, "
                "so everyone sees what was sent.",
     "fields": [U, F("action", "Save a copy in the shared mailbox", "choice", options=["On", "Off"])], "each": _sent_copy,
     "undo": "Run it again with Off."},
    {"id": "automap", "cat": "changes", "title": "Stop a mailbox appearing in Outlook", "risk": "safe",
     "summary": "Keep someone's Full Access but stop the mailbox being added to their Outlook automatically (or turn it "
                "back on). Fixes slow Outlook with many shared mailboxes.",
     "fields": [dict(U, label="Mailboxes they can open (one per line)"), F("user", "Person", required=True),
                F("action", "Action", "choice", options=["Hide from their Outlook", "Show in their Outlook"])],
     "each": _automap, "undo": "Run it again with the other action. Outlook can take an hour to update."},
    {"id": "msg_limits", "cat": "changes", "title": "Message size & recipient limits", "risk": "safe",
     "summary": "The largest email a mailbox can send or receive (up to 150 MB) and how many recipients one message can "
                "have. Blank fields are left alone.",
     "fields": [U, F("send", "Max send size (MB)", "number"), F("receive", "Max receive size (MB)", "number"),
                F("recipients", "Max recipients per message", "number")],
     "each": _msg_limits, "undo": "Run it again with the previous values (shown in the results). Defaults: 35 MB, 36 MB, 500."},

    # ---------------- Advanced Fixes
    {"id": "search_purge", "cat": "advanced", "title": "Remove an email from mailboxes", "risk": "danger",
     "summary": "Find a phishing or wrong-recipient email in every mailbox (or some) by subject and sender, see how many "
                "copies there are, then delete them. Uses a Purview content search, so connect Purview first.",
     "session": "ipps",
     "validate": lambda v: None if ((v.get("subject") or "").strip() or (v.get("sender") or "").strip()) else
                 "Enter the subject, the sender, or both, so the search can't match everyone's mail.",
     "fields": [F("mode", "Mode", "choice", options=["Preview: count matches", "Delete matches (recoverable for 14 days)",
                                                      "Delete matches permanently"]),
                F("subject", "Subject (exact phrase)"), F("sender", "Sender address"),
                F("days", "Received in the last (days)", "number", default=7),
                dict(U, label="Only these mailboxes (blank + tick = all)", all_label="All mailboxes")],
     "custom": _search_purge,
     "risk_for": lambda v: "read" if (v.get("mode") or "").startswith("Preview") else ("danger" if "permanently" in (v.get("mode") or "") else "caution"),
     "typed": "DELETE",
     "undo": "Recoverable deletion: users can restore the items from Recoverable Items for 14 days. Permanent deletion "
             "can't be undone. Always run Preview first.",
     "note": "Needs the Search And Purge role (Organization Management has it). A purge removes up to 10 copies per mailbox per run."},
    {"id": "cancel_meetings", "cat": "advanced", "title": "Cancel a leaver's meetings", "risk": "danger",
     "summary": "Cancel every future meeting a person organized, so attendees aren't left with orphaned meetings they "
                "can't change. Preview first.",
     "fields": [U, F("days", "Look ahead (days)", "number", default=365),
                F("mode", "Mode", "choice", options=["Preview (list only)", "Cancel the meetings"])],
     "each": _cancel_meetings, "risk_for": lambda v: "read" if (v.get("mode") or "").startswith("Preview") else "danger",
     "typed": "CANCEL", "undo": "Can't be undone: attendees get cancellations and the meetings must be sent again by someone else."},
    {"id": "restore_into", "cat": "advanced", "title": "Copy a deleted mailbox into another", "risk": "caution",
     "summary": "Copy everything from a deleted (soft-deleted) or inactive mailbox into a folder of another mailbox, for "
                "example a manager's. Run again with Check status to follow it.",
     "fields": [F("mode", "Mode", "choice", options=["Start copy", "Check status"]),
                F("source", "Deleted or inactive mailbox (address)"), F("target", "Copy into (mailbox)"),
                F("folder", "Folder name (blank = “Restored - <address>”)")],
     "custom": _restore_into, "risk_for": lambda v: "read" if (v.get("mode") or "").startswith("Check") else "caution",
     "undo": "Hard to undo: the copied items land in the folder you named; delete the folder to undo. The source isn't changed."},
    {"id": "softdeleted", "cat": "advanced", "title": "Deleted mailboxes", "risk": "read",
     "summary": "Mailboxes of users deleted in the last 30 days. A leftover one can block reusing the address; permanently "
                "delete it (only when you're sure nothing is needed).",
     "fields": [], "batch": _softdeleted, "hide_cols": ["Guid"],
     "row_actions": [{"label": "Delete permanently…", "risk": "danger", "build": _ra_perm_delete, "remove": True, "typed": "DELETE",
                      "undo": "Can't be undone. Mailboxes on hold or inactive are skipped. Restore the user in Entra ID "
                              "› Deleted users instead if you might need the mail."}]},
    {"id": "remove_all_rules", "cat": "advanced", "title": "Remove all inbox rules", "risk": "danger",
     "summary": "Delete every inbox rule in a mailbox, hidden ones included (the built-in junk rule is kept). For an "
                "account an attacker had; the results list what was removed.",
     "fields": [U], "each": _remove_all_rules, "typed": "DELETE",
     "undo": "Can't be undone: the user has to recreate their own rules. Use Checks › All mailbox rules to remove "
             "only the bad ones instead."},
    {"id": "remove_access", "cat": "advanced", "title": "Remove a person's access everywhere", "risk": "caution",
     "summary": "Find every mailbox a person can open or send as, and remove it all (for a leaver or someone changing "
                "roles). Preview first.",
     "fields": [F("targets", "Person", "users", single=True), F("mode", "Mode", "choice", options=["Preview (list only)", "Remove everything"])],
     "custom": _remove_access_everywhere, "risk_for": lambda v: "read" if (v.get("mode") or "").startswith("Preview") else "caution",
     "undo": "Hard to undo: the results list every permission removed; export them, then add back what's needed with "
             "Give Full Access / Send As / Send on Behalf."},
    {"id": "archive_set", "cat": "advanced", "title": "Turn the archive on or off", "risk": "safe",
     "summary": "Give a mailbox an online archive, or turn it off. Turning it off disconnects the archive and it's "
                "deleted after 30 days.",
     "fields": [U, F("action", "Action", "choice", options=["Enable", "Disable"])], "each": _archive_set,
     "risk_for": lambda v: "danger" if v.get("action") == "Disable" else "safe", "typed": "DISABLE",
     "undo": "Enabling can be undone. Disabling: re-enable within 30 days to reconnect the same archive; after that its "
             "content is gone."},

    # ---------------- Tenant-wide
    {"id": "block_org", "cat": "tenant", "title": "Block senders (whole tenant)", "risk": "tenant",
     "summary": "Block email from addresses or whole domains for everyone (Tenant allow/block list). Blocked mail goes to "
                "quarantine as high-confidence phishing.",
     "fields": [F("entries", "Addresses or domains (one per line)", "multiline", required=True),
                F("days", "Block for (days, blank = never expires)", "number")],
     "batch": _block_org, "undo": "Checks › Tenant allow/block list › Remove selected entries."},
    {"id": "allow_org", "cat": "tenant", "title": "Allow a sender (whole tenant)", "risk": "tenant",
     "summary": "Stop mail from a sender or domain being marked as spam (not phishing or malware). The entry is removed 45 "
                "days after it was last needed.",
     "fields": [F("entries", "Addresses or domains (one per line)", "multiline", required=True)],
     "batch": _allow_org, "undo": "Checks › Tenant allow/block list › Remove selected entries.",
     "note": "Microsoft doesn't allow this for malware or high-confidence phishing; release those from Email quarantine "
             "and report them as safe instead."},
    {"id": "ext_tag", "cat": "tenant", "title": "External sender tag in Outlook", "risk": "tenant",
     "summary": "Show an “External” tag on mail from outside the company in Outlook, a simple phishing warning.",
     "fields": [F("action", "Action", "choice", options=[SHOW, "Turn on", "Turn off"])], "batch": _ext_tag, "risk_for": _rf,
     "undo": "Run it again with the other action (takes up to 48 hours to show in Outlook)."},
    {"id": "smtp_auth_org", "cat": "tenant", "title": "SMTP AUTH (whole tenant)", "risk": "tenant",
     "summary": "Turn SMTP AUTH (basic sending used by printers, scanners and old apps) off or on for the tenant. "
                "Mailboxes can override it (Everyday Changes › Mailbox protocols).",
     "fields": [F("action", "Action", "choice", options=[SHOW, "Turn off", "Turn on"])], "batch": _smtp_auth_org, "risk_for": _rf,
     "undo": "Run it again with the other action. Turning it off stops scanners and apps that send with a password."},
    {"id": "popimap_default", "cat": "tenant", "title": "POP & IMAP for new mailboxes", "risk": "tenant",
     "summary": "Turn POP and IMAP off (or on) for new mailboxes, and optionally for every existing mailbox too.",
     "fields": [F("action", "Action", "choice", options=[SHOW, "Turn off for new mailboxes", "Turn on for new mailboxes"]),
                F("existing", "Also change every existing mailbox", "bool", default=False, change_only=True)],
     "batch": _popimap_default, "risk_for": _rf, "undo": "Run it again with the other action."},
    {"id": "focused", "cat": "tenant", "title": "Focused Inbox", "risk": "tenant",
     "summary": "Turn Focused Inbox on or off for everyone (users can still change it for themselves).",
     "fields": [F("action", "Action", "choice", options=[SHOW, "Turn on", "Turn off"])], "batch": _focused, "risk_for": _rf,
     "undo": "Run it again with the other action."},
    {"id": "dkim", "cat": "tenant", "title": "DKIM signing", "risk": "tenant",
     "summary": "Check DKIM for your domains, or turn it on for one. Turning it on shows the two DNS records to add "
                "first (at your DNS host).",
     "fields": [F("action", "Action", "choice", options=[SHOW, "Turn on for a domain"]), F("domain", "Domain", change_only=True)],
     "batch": _dkim, "risk_for": _rf, "undo": "Set-DkimSigningConfig -Identity <domain> -Enabled $false in the Console."},
    {"id": "outbound", "cat": "tenant", "title": "Outbound sending limits", "risk": "tenant",
     "summary": "How many recipients a user can send to per hour and per day before they're blocked (Restricted "
                "entities), and what happens then.",
     "fields": [F("action", "Action", "choice", options=[SHOW, "Change"]), F("ext", "External recipients per hour (0 = default)", "number", change_only=True),
                F("int", "Internal recipients per hour (0 = default)", "number", change_only=True),
                F("day", "Recipients per day (0 = default)", "number", change_only=True),
                F("when", "When a limit is reached", "choice", options=["No change", "Block the user from sending", "Block until tomorrow", "Only alert"], change_only=True)],
     "batch": _outbound, "risk_for": _rf, "undo": "Run it again with the previous values (Show current setting first)."},
    {"id": "cal_sharing", "cat": "tenant", "title": "External calendar sharing", "risk": "tenant",
     "summary": "Whether people can share their calendar with outside people (the default sharing policy).",
     "fields": [F("action", "Action", "choice", options=[SHOW, "Turn on", "Turn off"])], "batch": _cal_sharing, "risk_for": _rf,
     "undo": "Run it again with the other action. Turning it off stops existing outside calendar shares."},
    {"id": "ip_allow", "cat": "tenant", "title": "Trusted sending IP addresses", "risk": "tenant",
     "summary": "IP addresses whose mail skips spam filtering (a copier, an app server, a partner). Use sparingly.",
     "fields": [F("action", "Action", "choice", options=[SHOW, "Add addresses", "Remove addresses"]),
                F("ips", "IP addresses or ranges (one per line)", "multiline", required=True, change_only=True)],
     "batch": _ip_allow, "risk_for": _rf, "undo": "Run it again with Remove addresses."},
]
