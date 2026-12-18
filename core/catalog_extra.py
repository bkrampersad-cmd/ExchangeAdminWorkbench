"""1.4.0 additions from a last look at the most common Microsoft 365 help-desk tickets:

  * "User can't sign in"         -> Entra ID Admin Center › Why can't this person sign in?   (one-click diagnosis)
  * "User not receiving email"   -> Checks › Why isn't this person getting email? (one-click diagnosis)
  * Microsoft 365 groups          -> create one, delete one, see and restore deleted ones
  * "Password that never expires" -> Entra ID Admin Center › Password expiration

The two diagnoses don't change anything. Each prints one row per check with Status OK / Problem / Info / Couldn't
check and, for problems, which Workbench tool fixes it.
"""

from .exo import q, qlist
from .tools_catalog import B, F, T, tag

GRAPH = "graph"
US = F("targets", "Users (sign-in names, one per line)", "users", noun="user")
MBX1 = F("targets", "Mailbox", "users", single=True)

ROW = r"""function __Row($User, $Check, $Status, $Details, $Fix) { [pscustomobject]@{ User = $User; Check = $Check; Status = $Status; Details = $Details; Fix = $Fix } }
"""


# --------------------------------------------------------------------------- can't sign in
def _why_signin(v, targets):
    s = tag("e_whysignin", v) + ROW + T(r"""Get-XdSkus | Out-Null
foreach ($__x in __TARGETS__) {
  try { $u = Get-XdUser $__x 'id,displayName,userPrincipalName,accountEnabled,userType,assignedLicenses,lastPasswordChangeDateTime,passwordPolicies,onPremisesSyncEnabled,createdDateTime' }
  catch { __Row $__x 'Account exists' 'Problem' "No user with that sign-in name ($($_.Exception.Message))" 'Check the spelling, or Entra ID Admin Center › Deleted users (deleted in the last 30 days)'; continue }
  __Row $__x 'Account exists' 'OK' "$($u.displayName) ($($u.userType))" ''
  if ($u.accountEnabled) { __Row $__x 'Sign-in allowed' 'OK' 'Sign-in is not blocked' '' }
  else { __Row $__x 'Sign-in allowed' 'Problem' 'Sign-in is BLOCKED for this account' 'Entra ID Admin Center › Block or allow sign-in › Allow sign-in' }
  $lic = @($u.assignedLicenses | ForEach-Object { Get-XdSkuName "$($_.skuId)" })
  if ($lic.Count) { __Row $__x 'License' 'OK' ($lic -join ', ') '' }
  else { __Row $__x 'License' 'Problem' 'No license: they can sign in but get no Outlook, Teams or Office apps' 'Entra ID Admin Center › Assign or remove licenses' }
  $pw = $null; try { $pw = [datetime]$u.lastPasswordChangeDateTime } catch { }
  $never = "$($u.passwordPolicies)" -match 'DisablePasswordExpiration'
  $age = $(if ($pw) { [int]((Get-Date) - $pw).TotalDays } else { $null })
  $pwText = $(if ($pw) { "Changed $($pw.ToString('yyyy-MM-dd')) ($age days ago)" } else { 'Last change unknown' }) + $(if ($never) { '; set to never expire' } else { '' })
  if ($u.onPremisesSyncEnabled) { __Row $__x 'Password' 'Info' "$pwText. Synced from on-premises Active Directory: change or unlock it there" 'Active Directory (on-premises)' }
  else { __Row $__x 'Password' 'Info' $pwText 'Entra ID Admin Center › Reset password (if they forgot it)' }
  try {
    $m = @(Get-XdGraphAll "v1.0/users/$($u.id)/authentication/methods") | Where-Object { "$($_.'@odata.type')" -notmatch 'passwordAuthenticationMethod' }
    if ($m.Count) { __Row $__x 'MFA methods' 'OK' ((@($m | ForEach-Object { ("$($_.'@odata.type')" -replace '#microsoft.graph.', '' -replace 'AuthenticationMethod', '') }) | Select-Object -Unique) -join ', ') '' }
    else { __Row $__x 'MFA methods' 'Info' 'None registered: they will be asked to set one up when they sign in' 'Entra ID Admin Center › Temporary Access Pass (to get them set up)' }
  } catch { __Row $__x 'MFA methods' "Couldn't check" "$($_.Exception.Message)" '' }
  try {
    $since = (Get-Date).ToUniversalTime().AddDays(-3).ToString('yyyy-MM-ddTHH:mm:ssZ')
    $flt = [uri]::EscapeDataString("userPrincipalName eq '$($u.userPrincipalName)' and createdDateTime ge $since")
    $si = @(Invoke-XdGraph GET "v1.0/auditLogs/signIns?`$filter=$flt&`$top=50").value
    $bad = @($si | Where-Object { [int]$_.status.errorCode -ne 0 })
    if (-not $si.Count) { __Row $__x 'Recent sign-ins (3 days)' 'Info' 'No sign-in attempts in the last 3 days' '' }
    elseif ($bad.Count) {
      $last = $bad[0]
      $why = "$($last.status.errorCode): $($last.status.failureReason)"
      $locked = ($bad | Where-Object { [int]$_.status.errorCode -in 50053, 50126 }).Count
      __Row $__x 'Recent sign-ins (3 days)' 'Problem' ("$($bad.Count) of $($si.Count) failed. Last failure $(([datetime]$last.createdDateTime).ToLocalTime().ToString('yyyy-MM-dd HH:mm')) from $($last.ipAddress), $($last.appDisplayName): $why" + $(if ($locked) { '. Wrong password or locked out (smart lockout clears by itself after a few minutes).' } else { '' })) 'Entra ID Admin Center › Sign-in log (paste the error code into Home to look it up)'
    } else { __Row $__x 'Recent sign-ins (3 days)' 'OK' "$($si.Count) sign-in(s), all succeeded" '' }
  } catch { __Row $__x 'Recent sign-ins (3 days)' "Couldn't check" 'Needs Entra ID P1 (sign-in logs) and AuditLog.Read.All' '' }
}""", TARGETS=_qlist(targets))
    return s, "Invoke-MgGraphRequest GET v1.0/users/<user> ; .../authentication/methods ; v1.0/auditLogs/signIns   # sign-in diagnosis"


# --------------------------------------------------------------------------- not getting email
def _why_mail(v, targets):
    days = max(1, min(10, int(v.get("days") or 2)))
    s = tag("mail_why", v) + ROW + T(r"""$__days = __DAYS__; $__sender = __SENDER__
foreach ($__x in __TARGETS__) {
  try { $mb = Get-EXOMailbox -Identity $__x -Properties ProhibitSendReceiveQuota,ProhibitSendQuota,ForwardingSmtpAddress,ForwardingAddress,DeliverToMailboxAndForward,AcceptMessagesOnlyFrom,AcceptMessagesOnlyFromDLMembers,RequireSenderAuthenticationEnabled,HiddenFromAddressListsEnabled -ErrorAction Stop }
  catch { __Row $__x 'Mailbox exists' 'Problem' "No mailbox found ($($_.Exception.Message))" 'Check the address (Checks › Who uses this email address?) and that they have a license with Exchange'; continue }
  __Row $__x 'Mailbox exists' 'OK' "$($mb.DisplayName) ($($mb.RecipientTypeDetails))" ''
  try {
    $st = Get-EXOMailboxStatistics -Identity $mb.ExchangeGuid -ErrorAction Stop
    $b = ConvertTo-XdBytes $st.TotalItemSize.Value; $rq = ConvertTo-XdBytes $mb.ProhibitSendReceiveQuota
    if ($rq -gt 0 -and $b -ge $rq) { __Row $__x 'Mailbox space' 'Problem' ('FULL: {0:N1} GB of {1:N0} GB. It can''t receive email until space is freed' -f ($b / 1GB), ($rq / 1GB)) 'Checks › Mailbox folder sizes; Advanced Fixes › Archive Fix' }
    elseif ($rq -gt 0 -and $b -ge 0.9 * $rq) { __Row $__x 'Mailbox space' 'Problem' ('Almost full: {0:N1} GB of {1:N0} GB ({2:N0}%)' -f ($b / 1GB), ($rq / 1GB), (100 * $b / $rq)) 'Checks › Mailbox folder sizes' }
    else { __Row $__x 'Mailbox space' 'OK' $(if ($rq -gt 0) { '{0:N1} GB of {1:N0} GB ({2:N0}%)' -f ($b / 1GB), ($rq / 1GB), (100 * $b / $rq) } else { '{0:N1} GB' -f ($b / 1GB) }) '' }
  } catch { __Row $__x 'Mailbox space' "Couldn't check" "$($_.Exception.Message)" '' }
  $fwd = ("$($mb.ForwardingSmtpAddress) $($mb.ForwardingAddress)".Trim() -replace '^smtp:', '')
  if ($fwd -and -not $mb.DeliverToMailboxAndForward) { __Row $__x 'Forwarding' 'Problem' "All mail is forwarded to $fwd and NOT kept in this mailbox" 'Everyday Changes › Mail forwarding' }
  elseif ($fwd) { __Row $__x 'Forwarding' 'Info' "A copy is forwarded to $fwd (and kept here)" 'Everyday Changes › Mail forwarding' }
  else { __Row $__x 'Forwarding' 'OK' 'No forwarding' '' }
  if (@($mb.AcceptMessagesOnlyFrom).Count -or @($mb.AcceptMessagesOnlyFromDLMembers).Count) { __Row $__x 'Who may send to it' 'Problem' 'Only accepts mail from certain senders; everyone else is rejected' 'Exchange admin center › the mailbox › Mail flow settings' }
  elseif ($mb.RequireSenderAuthenticationEnabled) { __Row $__x 'Who may send to it' 'Info' 'Only accepts mail from inside the organization (outside senders are rejected)' 'Exchange admin center › the mailbox › Mail flow settings' }
  else { __Row $__x 'Who may send to it' 'OK' 'Accepts mail from anyone' '' }
  try {
    $rules = @(Get-InboxRule -Mailbox $__x -ErrorAction Stop | Where-Object { $_.Enabled -and ($_.DeleteMessage -or $_.MoveToFolder -or $_.ForwardTo -or $_.RedirectTo -or $_.ForwardAsAttachmentTo) })
    if ($rules.Count) {
      $txt = ($rules | Select-Object -First 5 | ForEach-Object { $a = @(); if ($_.DeleteMessage) { $a += 'deletes' }; if ($_.MoveToFolder) { $a += "moves to $($_.MoveToFolder)" }; if ($_.ForwardTo -or $_.RedirectTo -or $_.ForwardAsAttachmentTo) { $a += 'forwards/redirects' }; "'$($_.Name)' ($($a -join ', '))" }) -join '; '
      __Row $__x 'Inbox rules' 'Problem' "$($rules.Count) rule(s) move, delete or forward mail: $txt" 'Checks › Forwarding & inbox rules (or Advanced Fixes › Remove all inbox rules)'
    } else { __Row $__x 'Inbox rules' 'OK' 'No rules that move, delete or forward mail' '' }
  } catch { __Row $__x 'Inbox rules' "Couldn't check" "$($_.Exception.Message)" '' }
  try {
    $j = Get-MailboxJunkEmailConfiguration -Identity $__x -ErrorAction Stop
    $blocked = @($j.BlockedSendersAndDomains)
    if ($__sender -and ($blocked -contains $__sender -or $blocked -contains ($__sender -split '@')[-1])) { __Row $__x 'Their blocked senders' 'Problem' "$__sender is on their own blocked senders list" 'Everyday Changes › Safe & blocked senders' }
    else { __Row $__x 'Their blocked senders' 'OK' ("$($blocked.Count) blocked sender(s)" + $(if ($__sender) { "; $__sender isn't one of them" } else { '' })) '' }
  } catch { __Row $__x 'Their blocked senders' "Couldn't check" "$($_.Exception.Message)" '' }
  try {
    $qp = @{ RecipientAddress = "$($mb.PrimarySmtpAddress)"; StartReceivedDate = (Get-Date).AddDays(-$__days); PageSize = 100 }
    if ($__sender) { $qp.SenderAddress = $__sender }
    $qm = @(Get-QuarantineMessage @qp -ErrorAction Stop)
    if ($qm.Count) { __Row $__x 'Quarantine' 'Problem' "$($qm.Count) message(s) quarantined in the last $__days day(s), e.g. '$($qm[0].Subject)' from $($qm[0].SenderAddress)" 'Checks › Email quarantine (release, and allow the sender)' }
    else { __Row $__x 'Quarantine' 'OK' "Nothing quarantined in the last $__days day(s)" '' }
  } catch { __Row $__x 'Quarantine' "Couldn't check" "$($_.Exception.Message)" '' }
  try {
    $tp = @{ RecipientAddress = "$($mb.PrimarySmtpAddress)"; StartDate = (Get-Date).AddDays(-$__days); EndDate = (Get-Date) }
    if ($__sender) { $tp.SenderAddress = $__sender }
    $cmd = if (Get-Command Get-MessageTraceV2 -ErrorAction SilentlyContinue) { 'Get-MessageTraceV2' } else { 'Get-MessageTrace' }
    $tr = @(& $cmd @tp -ErrorAction Stop | Select-Object -First 1000)
    if (-not $tr.Count) { __Row $__x 'Message trace' $(if ($__sender) { 'Problem' } else { 'Info' }) ("No messages to this mailbox in the last $__days day(s)" + $(if ($__sender) { " from $__sender. It never reached Microsoft 365: the sender should check their bounce message" } else { '' })) 'Checks › Message trace' }
    else {
      $g = ($tr | Group-Object Status | Sort-Object Count -Descending | ForEach-Object { "$($_.Count) $($_.Name)" }) -join ', '
      $badt = @($tr | Where-Object { "$($_.Status)" -match 'Failed|FilteredAsSpam|Quarantined' })
      __Row $__x 'Message trace' $(if ($badt.Count) { 'Problem' } else { 'OK' }) "$($tr.Count) message(s) in the last $__days day(s): $g" $(if ($badt.Count) { 'Checks › Message trace (open the failed ones for the reason)' } else { '' })
    }
  } catch { __Row $__x 'Message trace' "Couldn't check" "$($_.Exception.Message)" '' }
}""", DAYS=days, SENDER=q((v.get("sender") or "").strip()), TARGETS=_qlist(targets))
    return s, "Get-EXOMailbox / Get-EXOMailboxStatistics / Get-InboxRule / Get-MailboxJunkEmailConfiguration / Get-QuarantineMessage / Get-MessageTraceV2   # delivery diagnosis"


def _qlist(targets):
    from .exo import qlist
    return qlist(targets or [])


# --------------------------------------------------------------------------- Microsoft 365 groups
def _m365_create(ctx, v, targets, emit):
    from .workflows import require_exo
    require_exo(ctx)
    name = (v.get("name") or "").strip()
    addr = (v.get("address") or "").strip()
    alias = "".join(c for c in (addr.split("@")[0] if addr else name) if c.isalnum() or c in "._-")
    priv = "Public" if (v.get("privacy") or "").startswith("Public") else "Private"
    owners = [m for m in (v.get("owners") or "").replace(",", "\n").split() if "@" in m]
    members = [m for m in (v.get("members") or "").replace(",", "\n").split() if "@" in m]
    parts = [f"-DisplayName {q(name)}", f"-Alias {q(alias)}", f"-AccessType {priv}"]
    if addr:
        parts.append(f"-PrimarySmtpAddress {q(addr)}")
    if owners:
        parts.append("-Owner " + q(owners[0]))
    if v.get("description"):
        parts.append(f"-Notes {q(v['description'])}")
    r = ctx.run(ctx.exo, (tag("m365_create", v) + "New-UnifiedGroup " + " ".join(parts) + " -ErrorAction Stop | "
                          "ForEach-Object { [pscustomobject]@{ Group = \"$($_.DisplayName)\"; Email = \"$($_.PrimarySmtpAddress)\" } }",
                          "New-UnifiedGroup " + " ".join(parts)), json_out=True, strict=True, kb_op="m365_create")
    row = r.first() if r.ok else None
    email = (row or {}).get("Email") or addr or alias
    emit({"Step": "Create Microsoft 365 group", "Who": email, "Result": "Done" if r.ok else "Error: " + (r.errors[0] if r.errors else "?")})
    if not r.ok:
        return
    links = [("Owners", o) for o in owners[1:]] + [("Members", m) for m in members + owners]
    for kind, who in links:
        rr = ctx.run(ctx.exo, (f"Add-UnifiedGroupLinks -Identity {q(email)} -LinkType {kind} -Links {q(who)} -Confirm:$false -ErrorAction Stop",
                               f"Add-UnifiedGroupLinks -Identity {email} -LinkType {kind} -Links {who}"), strict=True)
        emit({"Step": f"Add to {kind.lower()}", "Who": who, "Result": "Done" if rr.ok else "Error: " + (rr.errors[0] if rr.errors else "?")})
    if v.get("hide_outlook"):
        rr = ctx.run(ctx.exo, (f"Set-UnifiedGroup -Identity {q(email)} -HiddenFromExchangeClientsEnabled:$true -ErrorAction Stop",
                               f"Set-UnifiedGroup -Identity {email} -HiddenFromExchangeClientsEnabled"), strict=True)
        emit({"Step": "Hide from Outlook", "Who": email, "Result": "Done" if rr.ok else "Error: " + (rr.errors[0] if rr.errors else "?")})


def _m365_delete(t, v):
    return (tag("m365_delete", v) + f"Remove-UnifiedGroup -Identity {q(t)} -Confirm:$false -ErrorAction Stop",
            f"Remove-UnifiedGroup -Identity {t} -Confirm:$false")


def _m365_deleted(v, targets):
    s = tag("e_deletedgroups", v) + r"""foreach ($g in @(Get-XdGraphAll 'v1.0/directory/deletedItems/microsoft.graph.group?$select=id,displayName,mail,deletedDateTime,groupTypes,description&$top=999')) {
  $d = $null; try { $d = [datetime]$g.deletedDateTime } catch { }
  [pscustomobject]@{ Group = "$($g.displayName)"; Email = "$($g.mail)"
    Kind = $(if (@($g.groupTypes) -contains 'Unified') { 'Microsoft 365 group' } else { 'Security group' })
    Deleted = $(if ($d) { $d.ToString('yyyy-MM-dd') } else { '' }); DaysLeft = $(if ($d) { [math]::Max(0, 30 - [int]((Get-Date) - $d).TotalDays) } else { $null })
    Id = "$($g.id)" } }"""
    return s, "Invoke-MgGraphRequest GET v1.0/directory/deletedItems/microsoft.graph.group"


def _ra_restore_group(r):
    gid = r.get("Id")
    return gid and (f"Invoke-XdGraph POST 'v1.0/directory/deletedItems/{gid}/restore' | Out-Null",
                    f"Invoke-MgGraphRequest POST v1.0/directory/deletedItems/{gid}/restore  # {r.get('Group')}")


# --------------------------------------------------------------------------- password expiration
def _pwd_expire(t, v):
    never = (v.get("action") or "").startswith("Never")
    pol = "DisablePasswordExpiration" if never else "None"
    s = tag("e_pwdexpire", v) + (f"$__u = Get-XdUser {q(t)} 'id,passwordPolicies,onPremisesSyncEnabled'\n"
                                 "if ($__u.onPremisesSyncEnabled) { throw 'This user is synced from on-premises Active Directory: set password expiration there.' }\n"
                                 f"Invoke-XdGraph PATCH \"v1.0/users/$($__u.id)\" @{{ passwordPolicies = '{pol}' }} | Out-Null\n"
                                 "[pscustomobject]@{ PasswordExpires = $(if (\"$((Get-XdUser $__u.id 'id,passwordPolicies').passwordPolicies)\" -match 'DisablePasswordExpiration') { 'Never' } else { 'Yes (tenant policy)' }) }")
    return s, f"Invoke-MgGraphRequest PATCH v1.0/users/{t}  {{passwordPolicies: '{pol}'}}"


# --------------------------------------------------------------------------- who uses this address? (replaces the 1.3 one-address check)
_RTYPES = r"""$__types = @{ UserMailbox='User mailbox'; SharedMailbox='Shared mailbox'; RoomMailbox='Room mailbox';
  EquipmentMailbox='Equipment mailbox'; SchedulingMailbox='Scheduling mailbox'; GroupMailbox='Microsoft 365 group';
  TeamMailbox='Site mailbox'; MailUniversalDistributionGroup='Distribution group'; MailNonUniversalGroup='Distribution group';
  MailUniversalSecurityGroup='Mail-enabled security group'; DynamicDistributionGroup='Dynamic distribution group';
  RoomList='Room list'; MailContact='Contact'; MailUser='Mail user'; GuestMailUser='Guest'; PublicFolder='Public folder';
  DiscoveryMailbox='Discovery mailbox'; LinkedMailbox='Linked mailbox'; RemoteUserMailbox='Remote (on-premises) mailbox';
  RemoteSharedMailbox='Remote (on-premises) shared mailbox' }
function __Kind($r) { $t = "$($r.RecipientTypeDetails)"; if ($__types[$t]) { $__types[$t] } else { $t } }
function __Hit($Searched, $r, $Status, $Note) {
  $addrs = @($r.EmailAddresses | ForEach-Object { "$_" } | Where-Object { $_ -match '^smtp:' })
  $match = @($addrs | Where-Object { $__m = ($_ -replace '^smtp:', ''); if ($Searched -match '@') { $__m -eq $Searched } elseif ($__contains) { $__m -like "*$Searched*" } else { $__m -like "$Searched@*" } })
  $isPrimary = [bool]($match | Where-Object { $_ -cmatch '^SMTP:' })
  [pscustomobject]@{ Searched = $Searched; 'In use' = 'Yes'; Name = "$($r.DisplayName)"; Type = (__Kind $r);
    'Matching address' = (($match | ForEach-Object { $_ -replace '^smtp:', '' }) -join ', ');
    'Used as' = $(if ($isPrimary) { 'Primary address' } else { 'Alias' }); 'Primary address' = "$($r.PrimarySmtpAddress)";
    Status = $Status; Notes = $Note }
}
"""


def _who_uses(v, targets):
    terms = [t.strip().replace("SMTP:", "").replace("smtp:", "") for t in (v.get("addresses") or v.get("address") or "").replace(",", "\n").replace(";", "\n").splitlines() if t.strip()]
    contains = (v.get("match") or "").startswith("Contains")
    deleted = bool(v.get("deleted", True))
    s = tag("who_uses", v) + _RTYPES + T(r"""$__terms = __TERMS__
$__contains = __CONTAINS__
$__deleted = __DELETED__
$__out = New-Object System.Collections.Generic.List[object]
if ($__contains) {
  Send-XdProgress 0 1 'Reading every recipient (big tenants take a while)'
  $__all = @(Get-Recipient -ResultSize Unlimited | Select-Object DisplayName, RecipientTypeDetails, PrimarySmtpAddress, EmailAddresses)
  $__del = @(); $__ina = @()
  if ($__deleted) {
    $__del = @(Get-Mailbox -SoftDeletedMailbox -ResultSize Unlimited -ErrorAction SilentlyContinue | Select-Object DisplayName, RecipientTypeDetails, PrimarySmtpAddress, EmailAddresses)
    $__ina = @(Get-Mailbox -InactiveMailboxOnly -ResultSize Unlimited -ErrorAction SilentlyContinue | Select-Object DisplayName, RecipientTypeDetails, PrimarySmtpAddress, EmailAddresses)
  }
  $__i = 0
  foreach ($t in $__terms) {
    $__i++; Send-XdProgress $__i $__terms.Count "Looking for $t"
    $hits = 0
    foreach ($r in $__all) { if (@($r.EmailAddresses | Where-Object { "$_" -match '^smtp:' -and ("$_" -replace '^smtp:', '') -like "*$t*" }).Count) { $__out.Add((__Hit $t $r 'Active' '')); $hits++ } }
    foreach ($r in $__ina) { if (@($r.EmailAddresses | Where-Object { "$_" -match '^smtp:' -and ("$_" -replace '^smtp:', '') -like "*$t*" }).Count) { $__out.Add((__Hit $t $r 'Inactive mailbox' 'Kept by a hold after its user was deleted; it still holds its addresses.')); $hits++ } }
    foreach ($r in $__del) { if (@($r.EmailAddresses | Where-Object { "$_" -match '^smtp:' -and ("$_" -replace '^smtp:', '') -like "*$t*" }).Count) { $__out.Add((__Hit $t $r 'Deleted mailbox' 'Soft-deleted: it still holds its addresses until it is purged (about 30 days) or restored.')); $hits++ } }
    if (-not $hits) { $__out.Add([pscustomobject]@{ Searched = $t; 'In use' = 'No'; Name = ''; Type = ''; 'Matching address' = ''; 'Used as' = ''; 'Primary address' = ''; Status = ''; Notes = 'No address contains this text.' }) }
  }
} else {
  $__i = 0
  foreach ($t in $__terms) {
    $__i++; Send-XdProgress $__i $__terms.Count "Looking for $t"
    $e = $t -replace "'", "''"
    $f = if ($t -match '@') { "EmailAddresses -eq 'smtp:$e'" } else { "EmailAddresses -like 'smtp:$e@*'" }
    $hits = 0
    foreach ($r in @(Get-Recipient -Filter $f -ResultSize Unlimited -ErrorAction Stop)) { $__out.Add((__Hit $t $r 'Active' '')); $hits++ }
    if ($__deleted) {
      foreach ($r in @(Get-Mailbox -InactiveMailboxOnly -Filter $f -ResultSize Unlimited -ErrorAction SilentlyContinue)) {
        $__out.Add((__Hit $t $r 'Inactive mailbox' 'Kept by a hold after its user was deleted; it still holds its addresses.')); $hits++ }
      foreach ($r in @(Get-Mailbox -SoftDeletedMailbox -Filter $f -ResultSize Unlimited -ErrorAction SilentlyContinue)) {
        $__out.Add((__Hit $t $r 'Deleted mailbox' 'Soft-deleted: it still holds its addresses until it is purged (about 30 days) or restored.')); $hits++ }
    }
    if (-not $hits) {
      $note = if ($t -match '@') { 'Not used by anything in Exchange Online.' } else { 'No address starts with this name, on any domain.' }
      $__out.Add([pscustomobject]@{ Searched = $t; 'In use' = 'No'; Name = ''; Type = ''; 'Matching address' = ''; 'Used as' = ''; 'Primary address' = ''; Status = ''; Notes = $note })
    }
  }
}
$__out""", TERMS=qlist(terms) if terms else "@()", CONTAINS=B(contains), DELETED=B(deleted))
    how = "contains" if contains else "exact"
    return s, f"Get-Recipient -Filter \"EmailAddresses -eq 'smtp:…'\" ({how} match) for {len(terms)} address(es)"


# --------------------------------------------------------------------------- email domain health (MX, SPF, DMARC, DKIM)
def _domain_health(v, targets):
    s = tag("domain_health", v) + T(r"""$__only = __ONLY__
$__doms = @(Get-AcceptedDomain | Sort-Object { -not $_.Default }, DomainName)
if ($__only) { $__doms = @($__doms | Where-Object { "$($_.DomainName)" -like "*$__only*" }) }
$__dkim = @{}; foreach ($d in @(Get-DkimSigningConfig -ErrorAction SilentlyContinue)) { $__dkim["$($d.Domain)".ToLower()] = $d }
function __Txt($name) { try { @(Resolve-DnsName -Name $name -Type TXT -DnsOnly -ErrorAction Stop | Where-Object { $_.Strings } | ForEach-Object { $_.Strings -join '' }) } catch { @() } }
$__i = 0
foreach ($d in $__doms) {
  $n = "$($d.DomainName)".ToLower(); $__i++; Send-XdProgress $__i $__doms.Count $n
  $problems = New-Object System.Collections.Generic.List[string]
  if ($n -like '*.onmicrosoft.com') {
    [pscustomobject]@{ Domain = $n; Result = 'OK'; 'To fix' = ''; DKIM = ''; MX = 'Managed by Microsoft'; SPF = 'Managed by Microsoft'; DMARC = ''; Default = [bool]$d.Default }
    continue
  }
  $mx = @(); try { $mx = @(Resolve-DnsName -Name $n -Type MX -DnsOnly -ErrorAction Stop | Where-Object { $_.NameExchange } | Sort-Object Preference | ForEach-Object { "$($_.NameExchange)" }) } catch { }
  if (-not $mx.Count) { $problems.Add('No MX record: mail to this domain has nowhere to go') }
  elseif (-not ($mx | Where-Object { $_ -like '*.mail.protection.outlook.com' -or $_ -like '*.mx.microsoft' })) { $problems.Add('MX does not point to Exchange Online (fine only if mail goes through a filtering service first)') }
  $spf = @(__Txt $n | Where-Object { $_ -like 'v=spf1*' })
  if (-not $spf.Count) { $problems.Add('No SPF record (add: v=spf1 include:spf.protection.outlook.com -all)') }
  elseif ($spf.Count -gt 1) { $problems.Add('More than one SPF record (only one is allowed; merge them)') }
  elseif ($spf[0] -notlike '*include:spf.protection.outlook.com*') { $problems.Add('SPF does not include spf.protection.outlook.com') }
  $dmarc = @(__Txt "_dmarc.$n" | Where-Object { $_ -like 'v=DMARC1*' })
  $pol = ''
  if (-not $dmarc.Count) { $problems.Add('No DMARC record (start with: v=DMARC1; p=none; rua=mailto:you@' + $n + ')') }
  else { if ($dmarc[0] -match 'p=\s*(\w+)') { $pol = $matches[1].ToLower() }; if ($pol -eq 'none') { $problems.Add('DMARC is p=none (monitoring only); move to quarantine or reject when reports look clean') } }
  $k = $__dkim[$n]
  $dk = if (-not $k) { 'Not set up' } elseif ($k.Enabled) { 'On' } else { 'Off' }
  if ($dk -ne 'On') { $problems.Add('DKIM signing is ' + $dk.ToLower() + ' (Tenant-wide > DKIM signing)') }
  [pscustomobject]@{ Domain = $n; Result = $(if ($problems.Count) { 'Problem' } else { 'OK' }); 'To fix' = ($problems -join '; ')
    DKIM = $dk; MX = ($mx -join ', '); SPF = ($spf -join ' | '); DMARC = $(if ($dmarc.Count) { $dmarc[0] } else { '' })
    Default = [bool]$d.Default }
}""", ONLY=q((v.get("domain") or "").strip()))
    return s, "Get-AcceptedDomain; Resolve-DnsName -Type MX/TXT (SPF, _dmarc); Get-DkimSigningConfig"


TOOLS = [
    {"id": "domain_health", "cat": "checks", "title": "Email domain health (SPF, DKIM, DMARC)", "risk": "read",
     "summary": "For each of your email domains: where mail is delivered (MX), and whether SPF, DKIM and DMARC are set up "
                "so your mail isn't marked as spam or spoofed. Each problem says what to add or change. Changes nothing.",
     "fields": [F("domain", "Only domains containing (optional)")],
     "batch": _domain_health, "highlight": ("Result", "Problem"),
     "note": "SPF and DMARC are DNS records at your domain registrar or DNS host (GoDaddy, Cloudflare, ...); DKIM is turned "
             "on in Tenant-wide \u203a DKIM signing once its two CNAME records exist."},
    {"id": "who_uses", "cat": "checks", "title": "Who uses this email address?", "risk": "read",
     "summary": "Find which user, shared mailbox, room, group, contact or guest has an email address or alias, before "
                "you add it somewhere else (\u201cthe proxy address is already being used\u201d). Type a full address, just "
                "the part before the @ (finds it on every domain), or choose Contains to search for part of one. Also "
                "finds deleted and inactive mailboxes that still hold an address.",
     "fields": [F("addresses", "Email addresses or names (one per line)", "multiline", required=True,
                  placeholder="sales@contoso.com"),
                F("match", "Match", "choice", options=["Exact address (or name before the @)",
                                                       "Contains this text (slower: reads every recipient)"]),
                F("deleted", "Also check deleted and inactive mailboxes", "bool", default=True)],
     "batch": _who_uses,
     "note": "Searches everything Exchange Online knows about: mailboxes, Microsoft 365 and distribution groups, contacts, "
             "mail users and guests. An address can also be held by an Entra ID user with no mailbox, or a deleted "
             "Microsoft 365 group (Entra ID \u203a Deleted groups)."},
    {"id": "e_whysignin", "cat": "entra", "session": GRAPH, "title": "Why can't this person sign in?", "risk": "read",
     "summary": "The #1 help-desk ticket, checked in one go: does the account exist, is sign-in blocked, do they have a "
                "license, when was the password changed, are MFA methods set up, and what did their last sign-in attempts "
                "fail with. Each problem says which tool fixes it. Changes nothing.",
     "fields": [US], "batch": _why_signin, "highlight": ("Status", "Problem")},
    {"id": "mail_why", "cat": "checks", "title": "Why isn't this person getting email?", "risk": "read",
     "summary": "Checks everything that stops mail arriving, in one go: mailbox full, forwarding, inbox rules that move or "
                "delete mail, who may send to it, their blocked senders, quarantine and the message trace. Add the sender "
                "to check one particular sender. Each problem says which tool fixes it. Changes nothing.",
     "fields": [MBX1, F("sender", "Sender's address (optional)"), F("days", "Days back (1–10)", "number", default=2)],
     "batch": _why_mail, "highlight": ("Status", "Problem")},
    {"id": "m365_create", "cat": "changes", "title": "Create a Microsoft 365 group", "risk": "safe",
     "summary": "A new Microsoft 365 group (shared inbox, calendar, files and Planner; Teams can be added to it) with its "
                "owners and members.",
     "fields": [F("name", "Group name", required=True), F("address", "Email address (optional)"),
                F("privacy", "Privacy", "choice", options=["Private (owners approve who joins)", "Public (anyone in the company can join)"]),
                F("owners", "Owners (one per line)", "multiline"), F("members", "Members (one per line)", "multiline"),
                F("description", "Description (optional)"),
                F("hide_outlook", "Hide it from the Outlook address book", "bool", default=False)],
     "custom": _m365_create, "undo": "Advanced Fixes › Delete a Microsoft 365 group (it can be restored for 30 days)."},
    {"id": "m365_delete", "cat": "advanced", "title": "Delete a Microsoft 365 group", "risk": "caution",
     "summary": "Deletes a Microsoft 365 group with its mailbox, files, Planner and team. It can be restored for 30 days "
                "(Entra ID Admin Center › Deleted groups), then it's gone.",
     "fields": [F("targets", "Group (email address or name)", "users", single=True, noun="group")],
     "each": _m365_delete, "undo": "Entra ID Admin Center › Deleted groups › Restore selected (within 30 days)."},
    {"id": "e_deletedgroups", "cat": "entra", "session": GRAPH, "title": "Deleted groups", "risk": "read",
     "summary": "Microsoft 365 and security groups deleted in the last 30 days, with how many days are left. Select them "
                "to restore (with their mailbox, files and team).",
     "fields": [], "batch": _m365_deleted, "hide_cols": ["Id"],
     "row_actions": [{"label": "Restore selected", "risk": "safe", "build": _ra_restore_group, "remove": True,
                      "undo": "Delete the group again (Advanced Fixes › Delete a Microsoft 365 group)."}]},
    {"id": "e_pwdexpire", "cat": "entra", "session": GRAPH, "title": "Password expiration", "risk": "safe",
     "summary": "Set a user's password to never expire (service accounts, shared devices) or back to following the "
                "tenant's password policy. Users synced from on-premises Active Directory are set there instead.",
     "fields": [US, F("action", "Password", "choice", options=["Never expires", "Expires (follow the tenant policy)"])],
     "each": _pwd_expire, "undo": "Run it again with the other choice."},
]
