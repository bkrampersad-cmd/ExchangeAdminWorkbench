"""Exchange Online / Purview command builders, result parsing and verdicts.

Scripts are built here as plain strings and run through a PSSession. Each
builder returns (script, display): display is the short, readable command the
console shows (the real cmdlets, without helper plumbing), unless the user
turns on "Show full scripts" in Settings.
"""

import re

GB = 1024 ** 3


def q(s):
    """PowerShell single-quoted literal."""
    return "'" + str(s if s is not None else "").replace("'", "''") + "'"


def qlist(items):
    return "@(" + ",".join(q(i) for i in items) + ")"


def fmt_gb(b, digits=1):
    if b is None:
        return "–"
    try:
        b = float(b)
    except Exception:
        return "–"
    if b < 0:
        return "Unlimited"
    if b < GB:
        return f"{b / 1024 ** 2:.0f} MB"
    return f"{b / GB:.{digits}f} GB"


def as_list(v):
    """Normalize a JSON value from PowerShell into a list (handles null, scalars and the 5.1 {value, Count} wrapper)."""
    if v is None:
        return []
    if isinstance(v, dict) and "value" in v and "Count" in v:
        v = v["value"]
    if isinstance(v, list):
        return v
    return [v]


def parse_user_list(text):
    """Split pasted text (lines, commas, semicolons, spaces) into unique addresses."""
    parts = re.split(r"[\s,;]+", text or "")
    seen, out = set(), []
    for p in parts:
        p = p.strip().strip("<>\"'")
        if p and p.lower() not in seen:
            seen.add(p.lower())
            out.append(p)
    return out


# ---------------------------------------------------------------------------
# Session prelude: helper functions loaded once into the Exchange session.
# ---------------------------------------------------------------------------

PRELUDE = r"""
function ConvertTo-XdBytes($v) {
    if ($null -eq $v) { return [int64]0 }
    $s = "$v"
    if ($s -match 'Unlimited') { return [int64]-1 }
    if ($s -match '\(([\d,\.\s]+) bytes\)') { return [int64](($matches[1]) -replace '[^\d]', '') }
    return [int64]0
}
function Get-XdMailboxHealth {
    param([string]$Identity, [switch]$Light)
    try { $m = Get-Mailbox -Identity $Identity -ErrorAction Stop }
    catch {
        # Known issue: an address can match several objects. Fall back to an exact address/UPN match.
        if ("$_" -notmatch 'multiple|ambiguous|unique value') { throw }
        $m = @(Get-Mailbox -Filter "PrimarySmtpAddress -eq '$Identity' -or UserPrincipalName -eq '$Identity'" -ErrorAction Stop) | Select-Object -First 1
        if (-not $m) { throw }
        Write-Warning "Workbench: '$Identity' matched several objects; used the exact address match."
    }
    $guid = "$($m.ExchangeGuid)"
    $fs = @(Get-MailboxFolderStatistics -Identity $guid -FolderScope RecoverableItems -ErrorAction Stop)
    $folders = @($fs | ForEach-Object {
        [pscustomobject]@{ Name = "$($_.Name)"; FolderType = "$($_.FolderType)";
            Bytes = (ConvertTo-XdBytes $_.FolderAndSubfolderSize); Items = [int64]$_.ItemsInFolderAndSubfolders } })
    $root = $folders | Where-Object { $_.FolderType -eq 'RecoverableItemsRoot' } | Select-Object -First 1
    if (-not $root) { $root = $folders | Select-Object -First 1 }
    $dh = $folders | Where-Object { $_.Name -eq 'DiscoveryHolds' } | Select-Object -First 1
    $arch = $null
    if ("$($m.ArchiveStatus)" -eq 'Active' -and -not $Light) {
        $a = Get-MailboxStatistics -Identity $guid -Archive -ErrorAction SilentlyContinue
        if ($a) { $arch = [pscustomobject]@{ TotalBytes = (ConvertTo-XdBytes $a.TotalItemSize);
            DeletedBytes = (ConvertTo-XdBytes $a.TotalDeletedItemSize); Items = [int64]$a.ItemCount } }
    }
    [pscustomobject]@{
        Identity = $Identity; DisplayName = "$($m.DisplayName)"; PrimarySmtpAddress = "$($m.PrimarySmtpAddress)"
        Alias = "$($m.Alias)"; ExchangeGuid = $guid; RecipientTypeDetails = "$($m.RecipientTypeDetails)"
        QuotaBytes = (ConvertTo-XdBytes $m.RecoverableItemsQuota)
        RiBytes = [int64]$root.Bytes; RiItems = [int64]$root.Items
        DhBytes = $(if ($dh) { [int64]$dh.Bytes } else { [int64]0 })
        Folders = $(if ($Light) { @() } else { $folders })
        LitigationHoldEnabled = [bool]$m.LitigationHoldEnabled
        InPlaceHolds = @($m.InPlaceHolds | ForEach-Object { "$_" })
        ComplianceTagHoldApplied = [bool]$m.ComplianceTagHoldApplied
        DelayHoldApplied = [bool]$m.DelayHoldApplied
        DelayReleaseHoldApplied = [bool]$m.DelayReleaseHoldApplied
        ArchiveStatus = "$($m.ArchiveStatus)"
        AutoExpandingArchiveEnabled = [bool]$m.AutoExpandingArchiveEnabled
        RetentionPolicy = "$($m.RetentionPolicy)"
        SingleItemRecoveryEnabled = [bool]$m.SingleItemRecoveryEnabled
        RetainDeletedItemsFor = "$($m.RetainDeletedItemsFor)"
        CalendarVersionStoreDisabled = [bool]$m.CalendarVersionStoreDisabled
        ProhibitSendQuota = "$($m.ProhibitSendQuota)"
        Archive = $arch
    }
}
"""


# ---------------------------------------------------------------------------
# Connection
# ---------------------------------------------------------------------------

def module_status_script():
    s = ("$m = Get-Module -ListAvailable ExchangeOnlineManagement | Sort-Object Version -Descending | Select-Object -First 1\n"
         "[pscustomobject]@{ Installed = [bool]$m; Version = \"$($m.Version)\"; "
         "PSVersion = \"$($PSVersionTable.PSVersion)\"; Edition = \"$($PSVersionTable.PSEdition)\" }")
    return s, "Get-Module -ListAvailable ExchangeOnlineManagement"


def module_install_script():
    s = ("[Net.ServicePointManager]::SecurityProtocol = [Net.ServicePointManager]::SecurityProtocol -bor [Net.SecurityProtocolType]::Tls12\n"
         "if (-not (Get-PackageProvider -ListAvailable -Name NuGet -ErrorAction SilentlyContinue)) { "
         "Install-PackageProvider -Name NuGet -MinimumVersion 2.8.5.201 -Scope CurrentUser -Force | Out-Null }\n"
         "Install-Module ExchangeOnlineManagement -Scope CurrentUser -Force -AllowClobber -ErrorAction Stop\n"
         "(Get-Module -ListAvailable ExchangeOnlineManagement | Sort-Object Version -Descending | Select-Object -First 1).Version.ToString()")
    return s, "Install-Module ExchangeOnlineManagement -Scope CurrentUser -Force -AllowClobber"


def _auth_params(profile, ipps=False):
    """Return (setup_lines, splat_lines, display_args)."""
    auth = profile.get("auth", "interactive")
    setup, splat, disp = [], [], []
    if auth == "certificate":
        splat += [f"AppId = {q(profile.get('app_id'))}",
                  f"CertificateThumbprint = {q(profile.get('cert_thumbprint'))}",
                  f"Organization = {q(profile.get('organization'))}"]
        disp += [f"-AppId {profile.get('app_id')}", f"-CertificateThumbprint {profile.get('cert_thumbprint')}",
                 f"-Organization {profile.get('organization')}"]
    elif auth == "password":
        setup.append(f"$__sec = ConvertTo-SecureString {q(profile.get('password_blob'))}")
        setup.append(f"$__cred = New-Object System.Management.Automation.PSCredential({q(profile.get('admin_upn'))}, $__sec)")
        splat.append("Credential = $__cred")
        disp.append(f"-Credential (saved credential for {profile.get('admin_upn')})")
    else:
        splat.append(f"UserPrincipalName = {q(profile.get('admin_upn'))}")
        disp.append(f"-UserPrincipalName {profile.get('admin_upn')}")
    return setup, splat, disp


def module_install_alt_script():
    s = ("if (Get-Command Install-PSResource -ErrorAction SilentlyContinue) {\n"
         "  Install-PSResource -Name ExchangeOnlineManagement -Scope CurrentUser -TrustRepository -Reinstall -ErrorAction Stop\n"
         "} else {\n"
         "  Install-PackageProvider -Name NuGet -MinimumVersion 2.8.5.201 -Scope CurrentUser -Force | Out-Null\n"
         "  Set-PSRepository -Name PSGallery -InstallationPolicy Trusted\n"
         "  Install-Module ExchangeOnlineManagement -Scope CurrentUser -Force -AllowClobber -ErrorAction Stop\n"
         "}\n"
         "(Get-Module -ListAvailable ExchangeOnlineManagement | Sort-Object Version -Descending | Select-Object -First 1).Version.ToString()")
    return s, "Install-PSResource ExchangeOnlineManagement -Scope CurrentUser -TrustRepository   # or NuGet + trusted PSGallery"


def connect_exo_script(profile):
    setup, splat, disp = _auth_params(profile)
    browser = profile.get("auth", "interactive") == "interactive" and profile.get("sign_in", "browser") == "browser"
    lines = ["Import-Module ExchangeOnlineManagement -ErrorAction Stop"] + setup
    lines.append("$__p = @{ " + "; ".join(splat + ["ShowBanner = $false", "ErrorAction = 'Stop'"]) + " }")
    if browser:
        lines.append("if ((Get-Command Connect-ExchangeOnline).Parameters.ContainsKey('DisableWAM')) { $__p.DisableWAM = $true }")
        disp.append("-DisableWAM")
    lines.append("Connect-ExchangeOnline @__p")
    lines.append("$__ci = Get-ConnectionInformation | Where-Object { $_.State -eq 'Connected' -and -not $_.IsEopSession } | Select-Object -Last 1")
    lines.append("$__org = Get-OrganizationConfig")
    lines.append("[pscustomobject]@{ UserPrincipalName = \"$($__ci.UserPrincipalName)\"; TenantID = \"$($__ci.TenantID)\"; "
                 "Organization = \"$($__org.DisplayName)\"; OrgName = \"$($__org.Name)\"; "
                 "ModuleVersion = \"$((Get-Module ExchangeOnlineManagement).Version)\" }")
    return "\n".join(lines), "Connect-ExchangeOnline " + " ".join(disp + ["-ShowBanner:$false"])


def connect_ipps_script(profile, search_only=True):
    setup, splat, disp = _auth_params(profile, ipps=True)
    browser = profile.get("auth", "interactive") == "interactive" and profile.get("sign_in", "browser") == "browser"
    lines = ["Import-Module ExchangeOnlineManagement -ErrorAction Stop"] + setup
    lines.append("$__p = @{ " + "; ".join(splat + ["ErrorAction = 'Stop'"]) + " }")
    if search_only:
        lines.append("$__p.EnableSearchOnlySession = $true")
        disp.append("-EnableSearchOnlySession")
    if browser:
        lines.append("if ((Get-Command Connect-IPPSSession).Parameters.ContainsKey('DisableWAM')) { $__p.DisableWAM = $true }")
        disp.append("-DisableWAM")
    lines.append("Connect-IPPSSession @__p")
    lines.append("[pscustomobject]@{ Connected = $true; Module = \"$((Get-Module ExchangeOnlineManagement).Version)\" }")
    return "\n".join(lines), "Connect-IPPSSession " + " ".join(disp)


def disconnect_script():
    return "Disconnect-ExchangeOnline -Confirm:$false -ErrorAction SilentlyContinue", "Disconnect-ExchangeOnline -Confirm:$false"


# ---------------------------------------------------------------------------
# Diagnose
# ---------------------------------------------------------------------------

def health_script(user):
    return (f"Get-XdMailboxHealth -Identity {q(user)}",
            f"Get-Mailbox {user} | fl RecoverableItemsQuota, holds, archive, retention\n"
            f"Get-MailboxFolderStatistics {user} -FolderScope RecoverableItems\n"
            f"Get-MailboxStatistics {user} -Archive")


def org_holds_script():
    return ("[pscustomobject]@{ Holds = @((Get-OrganizationConfig).InPlaceHolds | ForEach-Object { \"$_\" }) }",
            "Get-OrganizationConfig | fl InPlaceHolds")


def mailbox_list_script(include_shared=True):
    types = "@('UserMailbox','SharedMailbox')" if include_shared else "@('UserMailbox')"
    s = (f"Get-Mailbox -ResultSize Unlimited -RecipientTypeDetails {types} | ForEach-Object {{ "
         "[pscustomobject]@{ Smtp = \"$($_.PrimarySmtpAddress)\"; Name = \"$($_.DisplayName)\"; "
         "Guid = \"$($_.ExchangeGuid)\"; Type = \"$($_.RecipientTypeDetails)\" } }")
    return s, f"Get-Mailbox -ResultSize Unlimited -RecipientTypeDetails {types.replace('@(', '').replace(')', '')}"


def scan_batch_script(ids):
    s = (f"foreach ($__id in {qlist(ids)}) {{ try {{ Get-XdMailboxHealth -Identity $__id -Light }} "
         "catch { [pscustomobject]@{ Identity = $__id; Error = $_.Exception.Message } } }")
    return s, f"Get-MailboxFolderStatistics <{len(ids)} mailboxes> -FolderScope RecoverableItems"


# ---------------------------------------------------------------------------
# Archive fix
# ---------------------------------------------------------------------------

def archive_state_script(user):
    return (f"Get-Mailbox -Identity {q(user)} -ErrorAction Stop | ForEach-Object {{ [pscustomobject]@{{ "
            "ArchiveStatus = \"$($_.ArchiveStatus)\"; AutoExpandingArchiveEnabled = [bool]$_.AutoExpandingArchiveEnabled; "
            "ExchangeGuid = \"$($_.ExchangeGuid)\" } }",
            f"Get-Mailbox {user} | fl ArchiveStatus, AutoExpandingArchiveEnabled")


def mailbox_location_script(user):
    return (f"Get-MailboxLocation -User {q(user)} -ErrorAction Stop | Where-Object {{ \"$($_.MailboxLocationType)\" -eq 'Primary' }} | "
            "Select-Object -First 1 | ForEach-Object { [pscustomobject]@{ MailboxGuid = \"$($_.MailboxGuid)\" } }",
            f"Get-MailboxLocation -User {user} | fl MailboxGuid, MailboxLocationType")


def remove_disabled_archive_script(user):
    return (f"Set-Mailbox -Identity {q(user)} -RemoveDisabledArchive -ErrorAction Stop",
            f"Set-Mailbox {user} -RemoveDisabledArchive")


def org_autoexpand_script():
    return ("Set-OrganizationConfig -AutoExpandingArchive -ErrorAction Stop",
            "Set-OrganizationConfig -AutoExpandingArchive")


def enable_archive_script(user):
    return (f"Enable-Mailbox -Identity {q(user)} -Archive -ErrorAction Stop | Out-Null",
            f"Enable-Mailbox {user} -Archive")


def enable_autoexpand_script(user):
    return (f"Enable-Mailbox -Identity {q(user)} -AutoExpandingArchive -ErrorAction Stop | Out-Null",
            f"Enable-Mailbox {user} -AutoExpandingArchive")


def mfa_script(identity, label=None):
    return (f"Start-ManagedFolderAssistant -Identity {q(identity)} -ErrorAction Stop",
            f"Start-ManagedFolderAssistant -Identity {label or identity}")


# ---------------------------------------------------------------------------
# Purge / policy (Purview session)
# ---------------------------------------------------------------------------

def policies_script():
    return ("Get-RetentionCompliancePolicy | ForEach-Object { [pscustomobject]@{ Name = \"$($_.Name)\"; "
            "Guid = \"$($_.Guid)\"; Enabled = [bool]$_.Enabled; Mode = \"$($_.Mode)\" } }",
            "Get-RetentionCompliancePolicy | ft Name, Guid, Enabled, Mode")


def policy_status_script(guid):
    s = (f"$p = Get-RetentionCompliancePolicy -Identity {q(guid)} -DistributionDetail -ErrorAction Stop\n"
         "$r = Get-RetentionComplianceRule -Policy $p.Guid -ErrorAction SilentlyContinue | Select-Object -First 1\n"
         "[pscustomobject]@{ Name = \"$($p.Name)\"; Guid = \"$($p.Guid)\"; Enabled = [bool]$p.Enabled; Mode = \"$($p.Mode)\"\n"
         "  DistributionStatus = \"$($p.DistributionStatus)\"\n"
         "  ExchangeLocation = @($p.ExchangeLocation | ForEach-Object { \"$_\" })\n"
         "  Exceptions = @($p.ExchangeLocationException | ForEach-Object { @(\"$_\", \"$($_.Name)\", \"$($_.DisplayName)\", \"$($_.ImmutableIdentity)\") -join '|' })\n"
         "  DistributionResults = @($p.DistributionResults | ForEach-Object { \"$_\" })\n"
         "  RetentionDuration = \"$($r.RetentionDuration)\"; RetentionAction = \"$($r.RetentionComplianceAction)\" }")
    return s, (f"Get-RetentionCompliancePolicy {guid} -DistributionDetail | fl Name, Enabled, Mode, "
               "ExchangeLocation, ExchangeLocationException, DistributionStatus")


def add_exception_script(guid, users):
    return (f"Set-RetentionCompliancePolicy -Identity {q(guid)} -AddExchangeLocationException {qlist(users)} -ErrorAction Stop",
            f"Set-RetentionCompliancePolicy {guid} -AddExchangeLocationException {', '.join(users)}")


def remove_exception_script(guid, users):
    return (f"Set-RetentionCompliancePolicy -Identity {q(guid)} -RemoveExchangeLocationException {qlist(users)} -ErrorAction Stop",
            f"Set-RetentionCompliancePolicy {guid} -RemoveExchangeLocationException {', '.join(users)}")


def retry_distribution_script(guid):
    return (f"Set-RetentionCompliancePolicy -Identity {q(guid)} -RetryDistribution -ErrorAction Stop",
            f"Set-RetentionCompliancePolicy {guid} -RetryDistribution")


def remove_delay_hold_script(user, release=False):
    flag = "-RemoveDelayReleaseHoldApplied" if release else "-RemoveDelayHoldApplied"
    return (f"Set-Mailbox -Identity {q(user)} {flag} -ErrorAction Stop", f"Set-Mailbox {user} {flag}")


def restore_setting_script(user, key, value):
    if key == "SingleItemRecoveryEnabled":
        v = "$true" if value else "$false"
        return f"Set-Mailbox -Identity {q(user)} -SingleItemRecoveryEnabled {v} -ErrorAction Stop", f"Set-Mailbox {user} -SingleItemRecoveryEnabled {v}"
    if key == "CalendarVersionStoreDisabled":
        v = "$true" if value else "$false"
        return f"Set-Mailbox -Identity {q(user)} -CalendarVersionStoreDisabled {v} -ErrorAction Stop", f"Set-Mailbox {user} -CalendarVersionStoreDisabled {v}"
    if key == "RetainDeletedItemsFor":
        return f"Set-Mailbox -Identity {q(user)} -RetainDeletedItemsFor {q(value)} -ErrorAction Stop", f"Set-Mailbox {user} -RetainDeletedItemsFor {value}"
    if key == "RetentionPolicy":
        return f"Set-Mailbox -Identity {q(user)} -RetentionPolicy {q(value)} -ErrorAction Stop", f"Set-Mailbox {user} -RetentionPolicy \"{value}\""
    return None, None


ORIGINAL_KEYS = ["SingleItemRecoveryEnabled", "RetainDeletedItemsFor", "CalendarVersionStoreDisabled", "RetentionPolicy"]


# ---------------------------------------------------------------------------
# Parsing and verdicts
# ---------------------------------------------------------------------------

def norm_guid(s):
    return re.sub(r"[^0-9a-f]", "", (s or "").lower())


def parse_hold(h):
    """'-mbxcd6c...:3' -> (excluded, prefix, guidhex, action)"""
    s = (h or "").strip()
    excluded = s.startswith("-")
    s = s.lstrip("-")
    prefix = ""
    for p in ("mbx", "grp", "skp", "cld", "spo", "UniH"):
        if s.startswith(p):
            prefix = p
            break
    body = s[len(prefix):]
    action = ""
    if ":" in body:
        body, action = body.split(":", 1)
    return excluded, prefix, norm_guid(body), action


def policy_name(guid_hex, known):
    for p in known or []:
        if norm_guid(p.get("guid")) == guid_hex and guid_hex:
            return p.get("name") or guid_hex[:8]
    return f"Retention policy {guid_hex[:8]}" if guid_hex else "Unknown hold"


LEVELS = {"over": "Over quota", "critical": "Critical", "warning": "Warning", "ok": "OK", "error": "Error"}


def parse_health(d, org_holds=None, known_policies=None, warn_pct=75, critical_pct=90):
    """Turn a Get-XdMailboxHealth object into the dict the UI uses."""
    if d.get("Error"):
        return {"user": d.get("Identity", ""), "level": "error", "verdict": "Error: " + str(d.get("Error")),
                "error": d.get("Error")}
    quota = int(d.get("QuotaBytes") or 0)
    ri = int(d.get("RiBytes") or 0)
    dh = int(d.get("DhBytes") or 0)
    pct = (ri / quota * 100.0) if quota > 0 else 0.0
    mbx_holds = [str(x) for x in as_list(d.get("InPlaceHolds")) if x]
    held_by, excluded = [], []
    excluded_guids = {parse_hold(h)[2] for h in mbx_holds if parse_hold(h)[0]}
    for h in org_holds or []:
        ex, prefix, g, action = parse_hold(h)
        if ex or prefix not in ("mbx", ""):
            continue
        name = policy_name(g, known_policies) + " (org-wide)"
        (excluded if g in excluded_guids else held_by).append(name)
    for h in mbx_holds:
        ex, prefix, g, action = parse_hold(h)
        if ex:
            continue
        if prefix == "UniH":
            held_by.append("eDiscovery hold")
        else:
            held_by.append(policy_name(g, known_policies))
    if d.get("LitigationHoldEnabled"):
        held_by.append("Litigation hold")
    if d.get("ComplianceTagHoldApplied"):
        held_by.append("Retention label")
    if d.get("DelayHoldApplied"):
        held_by.append("Delay hold")
    if d.get("DelayReleaseHoldApplied"):
        held_by.append("Delay release hold")

    if pct >= 100:
        level = "over"
    elif pct >= critical_pct:
        level = "critical"
    elif pct >= warn_pct:
        level = "warning"
    else:
        level = "ok"
    verdict = LEVELS[level]
    if level != "ok" and held_by:
        verdict += " – held by " + ", ".join(h.replace(" (org-wide)", "") for h in held_by[:2])

    arch = d.get("Archive") or None
    archive = None
    if isinstance(arch, dict):
        archive = {"total_bytes": arch.get("TotalBytes"), "deleted_bytes": arch.get("DeletedBytes"), "items": arch.get("Items")}

    archive_status = d.get("ArchiveStatus") or "None"
    recs = []
    if level in ("over", "critical", "warning"):
        if archive_status != "Active":
            recs.append("archive")
        if dh > 0.5 * ri and held_by:
            recs.append("purge")
    if d.get("DelayHoldApplied") and excluded:
        recs.append("delay")
    if not recs:
        recs.append("monitor")

    return {
        "user": d.get("PrimarySmtpAddress") or d.get("Identity"),
        "display_name": d.get("DisplayName", ""),
        "alias": d.get("Alias", ""),
        "guid": d.get("ExchangeGuid", ""),
        "type": (d.get("RecipientTypeDetails") or "").replace("Mailbox", ""),
        "quota_bytes": quota, "ri_bytes": ri, "ri_items": int(d.get("RiItems") or 0),
        "dh_bytes": dh, "pct": round(pct, 1), "level": level, "verdict": verdict,
        "folders": [{"name": f.get("Name"), "type": f.get("FolderType"), "bytes": f.get("Bytes"), "items": f.get("Items")}
                    for f in as_list(d.get("Folders")) if isinstance(f, dict)],
        "held_by": held_by, "excluded_policies": excluded, "mailbox_holds": mbx_holds,
        "litigation": bool(d.get("LitigationHoldEnabled")),
        "delay_hold": bool(d.get("DelayHoldApplied")),
        "delay_release_hold": bool(d.get("DelayReleaseHoldApplied")),
        "archive_status": archive_status,
        "auto_expanding": bool(d.get("AutoExpandingArchiveEnabled")),
        "retention_policy": d.get("RetentionPolicy", ""),
        "originals": {k: d.get(k) for k in ORIGINAL_KEYS},
        "prohibit_send_quota": d.get("ProhibitSendQuota", ""),
        "archive": archive,
        "recommend": recs,
        "light": not d.get("Folders") and d.get("Archive") is None,
    }


RECOMMEND_TEXT = {
    "archive": "Run Archive Fix: turn on archive + auto-expanding archive so the 14-day tag moves Recoverable Items out.",
    "purge": "DiscoveryHolds is most of the space and a hold keeps it. Use the Purge Wizard to clear it.",
    "delay": "A 30-day delay hold is on after the exclusion. The Purge Wizard removes it.",
    "monitor": "No action needed. Keep monitoring.",
}


def exception_matches(exc_entries, health_or_user):
    """True if the policy exception list includes this mailbox."""
    if isinstance(health_or_user, dict):
        keys = {str(health_or_user.get(k) or "").lower() for k in ("user", "alias", "display_name", "guid")}
    else:
        keys = {str(health_or_user).lower()}
    keys |= {k.split("@")[0] for k in list(keys) if "@" in k}
    keys.discard("")
    for e in exc_entries or []:
        for part in str(e).lower().split("|"):
            if part and (part in keys or (part.split("@")[0] in keys)):
                return True
    return False


# ---------------------------------------------------------------------------
# Mailboxes tab: reports and single-mailbox detail
# ---------------------------------------------------------------------------

def mailbox_report_list_script(types, identity=None):
    t = qlist(types)
    src = f"Get-Mailbox -Identity {q(identity)} -ErrorAction Stop" if identity else f"Get-Mailbox -ResultSize Unlimited -RecipientTypeDetails {t}"
    s = (src + " | ForEach-Object { [pscustomobject]@{\n"
         "  Guid = \"$($_.ExchangeGuid)\"; Name = \"$($_.DisplayName)\"; Smtp = \"$($_.PrimarySmtpAddress)\"\n"
         "  Upn = \"$($_.UserPrincipalName)\"; Alias = \"$($_.Alias)\"; Type = \"$($_.RecipientTypeDetails)\"\n"
         "  Aliases = @($_.EmailAddresses | ForEach-Object { \"$_\" } | Where-Object { $_ -clike 'smtp:*' } | ForEach-Object { $_.Substring(5) })\n"
         "  IssueWarningQuota = (ConvertTo-XdBytes $_.IssueWarningQuota); ProhibitSendQuota = (ConvertTo-XdBytes $_.ProhibitSendQuota)\n"
         "  ProhibitSendReceiveQuota = (ConvertTo-XdBytes $_.ProhibitSendReceiveQuota)\n"
         "  ArchiveStatus = \"$($_.ArchiveStatus)\"; AutoExpanding = [bool]$_.AutoExpandingArchiveEnabled\n"
         "  Litigation = [bool]$_.LitigationHoldEnabled; RetentionPolicy = \"$($_.RetentionPolicy)\"\n"
         "  ForwardingSmtpAddress = \"$($_.ForwardingSmtpAddress)\"; ForwardingAddress = \"$($_.ForwardingAddress)\"\n"
         "  DeliverAndForward = [bool]$_.DeliverToMailboxAndForward; Hidden = [bool]$_.HiddenFromAddressListsEnabled\n"
         "  WhenCreated = $(try { ([datetime]$_.WhenCreated).ToString('s') } catch { \"$($_.WhenCreated)\" }) } }")
    if identity:
        return s, f"Get-Mailbox {identity} | fl quotas, EmailAddresses, forwarding, archive"
    return s, f"Get-Mailbox -ResultSize Unlimited -RecipientTypeDetails {', '.join(types)}"


def mailbox_stats_batch_script(guids, include_archive=False):
    arch = "$true" if include_archive else "$false"
    s = (f"$__arch = {arch}\n"
         f"foreach ($__id in {qlist(guids)}) {{ try {{\n"
         "  $s = Get-MailboxStatistics -Identity $__id -ErrorAction Stop\n"
         "  $ab = $null; $ad = $null\n"
         "  if ($__arch) { $a = Get-MailboxStatistics -Identity $__id -Archive -ErrorAction SilentlyContinue\n"
         "    if ($a) { $ab = (ConvertTo-XdBytes $a.TotalItemSize); $ad = (ConvertTo-XdBytes $a.TotalDeletedItemSize) } }\n"
         "  [pscustomobject]@{ Guid = $__id; TotalBytes = (ConvertTo-XdBytes $s.TotalItemSize)\n"
         "    DeletedBytes = (ConvertTo-XdBytes $s.TotalDeletedItemSize); Items = [int64]$s.ItemCount\n"
         "    LastLogon = $(if ($s.LastLogonTime) { try { ([datetime]$s.LastLogonTime).ToString('s') } catch { \"$($s.LastLogonTime)\" } } else { '' })\n"
         "    ArchiveBytes = $ab; ArchiveDeletedBytes = $ad }\n"
         "} catch { [pscustomobject]@{ Guid = $__id; Error = $_.Exception.Message } } }")
    return s, f"Get-MailboxStatistics <{len(guids)} mailboxes>" + (" (+ -Archive)" if include_archive else "")


def mailbox_permissions_script(user):
    s = (f"$__u = {q(user)}\n"
         "Get-MailboxPermission -Identity $__u | Where-Object { -not $_.IsInherited -and \"$($_.User)\" -notlike 'NT AUTHORITY*' -and \"$($_.User)\" -notlike 'S-1-5*' } | "
         "ForEach-Object { [pscustomobject]@{ Type = 'Full Access'; Who = \"$($_.User)\"; Rights = (@($_.AccessRights) -join ', ') } }\n"
         "Get-RecipientPermission -Identity $__u -ErrorAction SilentlyContinue | Where-Object { \"$($_.Trustee)\" -notlike 'NT AUTHORITY*' } | "
         "ForEach-Object { [pscustomobject]@{ Type = 'Send As'; Who = \"$($_.Trustee)\"; Rights = (@($_.AccessRights) -join ', ') } }\n"
         "foreach ($__d in @((Get-Mailbox -Identity $__u).GrantSendOnBehalfTo)) { [pscustomobject]@{ Type = 'Send on Behalf'; Who = \"$__d\"; Rights = 'SendOnBehalf' } }")
    return s, (f"Get-MailboxPermission {user} | ? {{ -not $_.IsInherited }}\n"
               f"Get-RecipientPermission {user}\n(Get-Mailbox {user}).GrantSendOnBehalfTo")


def auto_reply_script(user):
    return (f"Get-MailboxAutoReplyConfiguration -Identity {q(user)} | ForEach-Object {{ [pscustomobject]@{{ "
            "AutoReplyState = \"$($_.AutoReplyState)\"; StartTime = \"$($_.StartTime)\"; EndTime = \"$($_.EndTime)\" } }",
            f"Get-MailboxAutoReplyConfiguration {user} | fl AutoReplyState, StartTime, EndTime")


def merge_mailbox_row(mbx, stats):
    """Combine a list row and a stats row into the dict the Mailboxes table uses."""
    stats = stats or {}
    total = stats.get("TotalBytes")
    quota = mbx.get("ProhibitSendQuota") or 0
    pct = round(total / quota * 100, 1) if (total and quota and quota > 0) else None
    fwd = mbx.get("ForwardingSmtpAddress") or mbx.get("ForwardingAddress") or ""
    if fwd.lower().startswith("smtp:"):
        fwd = fwd[5:]
    return {
        "guid": mbx.get("Guid"), "name": mbx.get("Name"), "smtp": mbx.get("Smtp"), "upn": mbx.get("Upn"),
        "alias": mbx.get("Alias"), "type": (mbx.get("Type") or "").replace("Mailbox", ""),
        "aliases": [a for a in as_list(mbx.get("Aliases")) if a],
        "total_bytes": total, "deleted_bytes": stats.get("DeletedBytes"), "items": stats.get("Items"),
        "last_logon": stats.get("LastLogon") or "", "archive_bytes": stats.get("ArchiveBytes"),
        "quota_bytes": quota, "warning_bytes": mbx.get("IssueWarningQuota"), "pct": pct,
        "archive_status": mbx.get("ArchiveStatus") or "None", "auto_expanding": mbx.get("AutoExpanding"),
        "litigation": mbx.get("Litigation"), "retention_policy": mbx.get("RetentionPolicy"),
        "forwarding": fwd, "deliver_and_forward": mbx.get("DeliverAndForward"),
        "hidden": mbx.get("Hidden"), "created": (mbx.get("WhenCreated") or "")[:10],
        "error": stats.get("Error"),
    }
