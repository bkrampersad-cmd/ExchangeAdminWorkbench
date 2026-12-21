"""Dashboard: tenant counts at a glance (read-only).

collect() runs a few quick, read-only queries one after another and hands each
section to the page as soon as it's ready, so tiles fill in as it goes. A section
that fails (missing role, throttling) shows an error on its own tiles and the rest
carry on. Slow per-mailbox numbers (suspicious rules, unused mailboxes) aren't
gathered here: the dashboard shows the result of the last full run of those reports
(see ui/pages/tool.py: report cache).
"""

from .engine import Canceled
from .storage import now_iso
from .tools_catalog import tag

MAILBOXES = tag("dash_mailboxes") + r"""
$__dom = @(Get-AcceptedDomain | ForEach-Object { "$($_.DomainName)".ToLower() })
$c = [ordered]@{ Total = 0; User = 0; Shared = 0; Room = 0; Equipment = 0; Forwarding = 0; ForwardingExternal = 0
  LitHold = 0; DelayHold = 0; ArchiveOn = 0; NoArchiveUsers = 0; AutoExpanding = 0; Hidden = 0 }
foreach ($m in @(Get-Mailbox -ResultSize Unlimited)) {
  $c.Total++
  switch ("$($m.RecipientTypeDetails)") { 'UserMailbox' { $c.User++ } 'SharedMailbox' { $c.Shared++ } 'RoomMailbox' { $c.Room++ } 'EquipmentMailbox' { $c.Equipment++ } }
  $f = if ($m.ForwardingSmtpAddress) { "$($m.ForwardingSmtpAddress)" -replace '^smtp:', '' } elseif ($m.ForwardingAddress) { "$($m.ForwardingAddress)" } else { '' }
  if ($f) { $c.Forwarding++; if ($f -match '@' -and -not ($__dom -contains $f.Split('@')[1].ToLower())) { $c.ForwardingExternal++ } }
  if ($m.LitigationHoldEnabled) { $c.LitHold++ }
  if ($m.DelayHoldApplied -or $m.DelayReleaseHoldApplied) { $c.DelayHold++ }
  if ("$($m.ArchiveStatus)" -eq 'Active') { $c.ArchiveOn++ } elseif ("$($m.RecipientTypeDetails)" -eq 'UserMailbox') { $c.NoArchiveUsers++ }
  if ($m.AutoExpandingArchiveEnabled) { $c.AutoExpanding++ }
  if ($m.HiddenFromAddressListsEnabled) { $c.Hidden++ }
}
[pscustomobject]$c
"""

INACTIVE = tag("dash_inactive") + r"""
[pscustomobject]@{ Inactive = @(Get-Mailbox -InactiveMailboxOnly -ResultSize Unlimited -ErrorAction Stop).Count }
"""

QUARANTINE = tag("dash_quarantine") + r"""
$c = [ordered]@{ Total = 0; Phish = 0; Malware = 0; Spam = 0; Other = 0; More = $false }
$start = (Get-Date).AddDays(-7)
for ($p = 1; $p -le 10; $p++) {
  $page = @(Get-QuarantineMessage -StartReceivedDate $start -PageSize 1000 -Page $p -ErrorAction Stop)
  foreach ($m in $page) {
    $c.Total++
    switch -Wildcard ("$($m.QuarantineTypes)") { '*Phish*' { $c.Phish++; break } '*Malware*' { $c.Malware++; break } '*Spam*' { $c.Spam++; break } '*Bulk*' { $c.Spam++; break } default { $c.Other++ } }
  }
  if ($page.Count -lt 1000) { break }
  if ($p -eq 10) { $c.More = $true }
}
[pscustomobject]$c
"""

RESTRICTED = tag("dash_restricted") + r"""
[pscustomobject]@{ Blocked = @(Get-BlockedSenderAddress -ErrorAction Stop).Count }
"""

TENANT = tag("dash_tenant") + r"""
$o = Get-OrganizationConfig
$fw = try { "$((Get-HostedOutboundSpamFilterPolicy -Identity Default -ErrorAction Stop).AutoForwardingMode)" } catch { 'Unknown' }
[pscustomobject]@{ Auditing = (-not $o.AuditDisabled); AutoExpanding = [bool]$o.AutoExpandingArchiveEnabled
  AutoArchive = [bool]$o.AutoEnableArchiveMailbox; ExternalForwarding = $fw; Name = "$($o.DisplayName)" }
"""

SECTIONS = [
    ("mailboxes", "Mailboxes, forwarding, holds", MAILBOXES, "Get-Mailbox -ResultSize Unlimited  # counts by type, forwarding, holds, archive"),
    ("inactive", "Inactive mailboxes", INACTIVE, "Get-Mailbox -InactiveMailboxOnly -ResultSize Unlimited  # count"),
    ("restricted", "Restricted entities", RESTRICTED, "Get-BlockedSenderAddress  # count"),
    ("quarantine", "Quarantine (7 days)", QUARANTINE, "Get-QuarantineMessage -StartReceivedDate (Get-Date).AddDays(-7)  # counts by type"),
    ("tenant", "Tenant settings", TENANT, "Get-OrganizationConfig ; Get-HostedOutboundSpamFilterPolicy Default"),
]


def collect(ctx, emit):
    """emit(section_key, data_or_None, error_or_None). Returns the full snapshot."""
    from .workflows import require_exo
    require_exo(ctx)
    snap = {"when": now_iso()}
    for i, (key, label, script, display) in enumerate(SECTIONS):
        ctx.check()
        ctx.progress(i, len(SECTIONS), f"Dashboard: {label}")
        try:
            res = ctx.run(ctx.exo, (script, display), json_out=True, timeout=1800, kb_op="dashboard")
            if res.ok or res.items():
                data = res.first() or {}
                snap[key] = data
                ctx.ui(emit, key, data, None)
            else:
                err = (res.errors or ["No answer."])[0]
                snap[key + "_error"] = err
                ctx.ui(emit, key, None, err)
        except Canceled:
            raise
        except Exception as e:  # one section failing shouldn't stop the rest
            snap[key + "_error"] = str(e)
            ctx.ui(emit, key, None, str(e))
    ctx.log("Dashboard refreshed.", "ok")
    return snap
