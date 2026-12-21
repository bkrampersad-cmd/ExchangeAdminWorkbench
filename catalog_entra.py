"""Entra ID section: users, passwords, licenses, groups, MFA (Microsoft Graph).

Every script runs in the Entra session (Engine.graph), which has the helper
functions from m365.GRAPH_PRELUDE loaded (Invoke-XdGraph, Get-XdGraphAll,
Get-XdUser, Get-XdSkuId, ...). Displays show the real REST call.

Passwords are generated here in Python, sent with secret=True (so they are never
written to the console, the log file or the session export), and shown only in the
results table.
"""

import secrets

from .exo import q, qlist
from .psworker import PSError
from .tools_catalog import T, B, F, tag

GRAPH = "graph"

# Friendly names for common license part numbers (subscribedSkus.skuPartNumber).
SKU_NAMES = {
    "SPB": "Microsoft 365 Business Premium", "O365_BUSINESS_PREMIUM": "Microsoft 365 Business Standard",
    "O365_BUSINESS_ESSENTIALS": "Microsoft 365 Business Basic", "O365_BUSINESS": "Microsoft 365 Apps for business",
    "SMB_BUSINESS_PREMIUM": "Microsoft 365 Business Standard", "SMB_BUSINESS_ESSENTIALS": "Microsoft 365 Business Basic",
    "ENTERPRISEPACK": "Office 365 E3", "ENTERPRISEPREMIUM": "Office 365 E5", "STANDARDPACK": "Office 365 E1",
    "SPE_E3": "Microsoft 365 E3", "SPE_E5": "Microsoft 365 E5", "SPE_F1": "Microsoft 365 F3", "DESKLESSPACK": "Office 365 F3",
    "EXCHANGESTANDARD": "Exchange Online (Plan 1)", "EXCHANGEENTERPRISE": "Exchange Online (Plan 2)",
    "EXCHANGEDESKLESS": "Exchange Online Kiosk", "EXCHANGEARCHIVE_ADDON": "Exchange Online Archiving",
    "EXCHANGEESSENTIALS": "Exchange Online Essentials", "OFFICESUBSCRIPTION": "Microsoft 365 Apps for enterprise",
    "AAD_PREMIUM": "Entra ID P1", "AAD_PREMIUM_P2": "Entra ID P2", "EMS": "Enterprise Mobility + Security E3",
    "ATP_ENTERPRISE": "Defender for Office 365 (Plan 1)", "THREAT_INTELLIGENCE": "Defender for Office 365 (Plan 2)",
    "POWER_BI_PRO": "Power BI Pro", "POWER_BI_STANDARD": "Power BI (free)", "FLOW_FREE": "Power Automate (free)",
    "VISIOCLIENT": "Visio Plan 2", "PROJECTPROFESSIONAL": "Project Plan 3", "TEAMS_EXPLORATORY": "Teams Exploratory",
    "Microsoft_Teams_Exploratory_Dept": "Teams Exploratory", "MCOEV": "Teams Phone Standard",
    "Microsoft_365_Copilot": "Microsoft 365 Copilot", "INTUNE_A": "Intune Plan 1", "WIN_DEF_ATP": "Defender for Endpoint P2",
}


def sku_label(part, free=None):
    name = SKU_NAMES.get(part, part)
    s = name if name == part else f"{name} ({part})"
    return s + (f" — {free} free" if free is not None else "")


def random_password(n=16):
    """16 characters with upper, lower, digit and symbol (avoiding look-alikes)."""
    lo, up, dg, sy = "abcdefghijkmnpqrstuvwxyz", "ABCDEFGHJKLMNPQRSTUVWXYZ", "23456789", "!@#$%*?-_+="
    pool = lo + up + dg + sy
    while True:
        pw = "".join(secrets.choice(pool) for _ in range(n))
        if all(any(c in grp for c in pw) for grp in (lo, up, dg, sy)):
            return pw


def ps_secret(s):
    """Quote a password for PowerShell without it appearing anywhere else."""
    return "'" + s.replace("'", "''") + "'"


# ---------------------------------------------------------------------------
# Shared helpers (also used by Convert mailbox type and Offboard a leaver)
# ---------------------------------------------------------------------------

def list_skus(ctx):
    """[{part, id, total, used, free, mailbox}] for the tenant's licenses."""
    res = ctx.run(ctx.graph, (tag("e_skus") + r"""Get-XdSkus | ForEach-Object {
  $plans = @($_.servicePlans | ForEach-Object { "$($_.servicePlanName)" })
  [pscustomobject]@{ Part = "$($_.skuPartNumber)"; Id = "$($_.skuId)"; Total = [int]$_.prepaidUnits.enabled; Used = [int]$_.consumedUnits
    Status = "$($_.capabilityStatus)"; Mailbox = [bool]@($plans | Where-Object { $_ -like 'EXCHANGE_S_*' -and $_ -ne 'EXCHANGE_S_FOUNDATION' }).Count } }""",
                            "Invoke-MgGraphRequest GET v1.0/subscribedSkus"), json_out=True, kb_op="licenses")
    out = []
    for r in res.items():
        tot, used = int(r.get("Total") or 0), int(r.get("Used") or 0)
        out.append({"part": r.get("Part"), "id": r.get("Id"), "total": tot, "used": used, "free": max(0, tot - used),
                    "mailbox": bool(r.get("Mailbox")), "status": r.get("Status")})
    return out


def user_licenses(ctx, upn):
    """(user id, [part numbers], usage location) or (None, [], None) if not found."""
    res = ctx.run(ctx.graph, (tag("e_userlic") + f"""$__u = Get-XdUser {q(upn)}
[pscustomobject]@{{ Id = "$($__u.id)"; Loc = "$($__u.usageLocation)"; Licenses = @($__u.assignedLicenses | ForEach-Object {{ Get-XdSkuName "$($_.skuId)" }}); SkuIds = @($__u.assignedLicenses | ForEach-Object {{ "$($_.skuId)" }}) }}""",
                              f"Invoke-MgGraphRequest GET v1.0/users/{upn}?$select=assignedLicenses,usageLocation"),
                  json_out=True, kb_op="licenses")
    d = res.first() or {}
    if not d.get("Id"):
        return None, [], None, []
    lic = d.get("Licenses") or []
    ids = d.get("SkuIds") or []
    return d["Id"], (lic if isinstance(lic, list) else [lic]), d.get("Loc"), (ids if isinstance(ids, list) else [ids])


def remove_all_licenses(ctx, upn):
    uid, parts, _loc, ids = user_licenses(ctx, upn)
    if not uid:
        return False, "user not found in Entra ID"
    if not ids:
        return True, "had no license"
    res = ctx.run(ctx.graph, (tag("e_unlic") + f"Invoke-XdGraph POST 'v1.0/users/{uid}/assignLicense' @{{ addLicenses = @(); removeLicenses = @({qlist(ids)}) }} | Out-Null",
                              f"Invoke-MgGraphRequest POST v1.0/users/{upn}/assignLicense  # removeLicenses: {', '.join(parts)}"),
                  strict=True, kb_op="licenses")
    return res.ok, (", ".join(parts) if res.ok else (res.errors[0] if res.errors else "error"))


def assign_license(ctx, upn, sku_id, usage_location=None):
    loc = (usage_location or "").strip().upper()
    res = ctx.run(ctx.graph, (tag("e_lic") + f"""$__u = Get-XdUser {q(upn)}
if (-not $__u.usageLocation) {{
  if ({q(loc)}) {{ Invoke-XdGraph PATCH "v1.0/users/$($__u.id)" @{{ usageLocation = {q(loc)} }} | Out-Null }}
  else {{ throw 'This user has no usage location. Fill in Usage location (for example US) and run it again.' }} }}
Invoke-XdGraph POST "v1.0/users/$($__u.id)/assignLicense" @{{ addLicenses = @(@{{ skuId = {q(sku_id)}; disabledPlans = @() }}); removeLicenses = @() }} | Out-Null""",
                              f"Invoke-MgGraphRequest POST v1.0/users/{upn}/assignLicense  # addLicenses: {sku_id}"),
                  strict=True, kb_op="licenses")
    return res.ok, ("" if res.ok else (res.errors[0] if res.errors else "error"))


def pick_license(ctx, title, text, mailbox_only=False, allow_none=False):
    """Ask the user which license to use. Returns the sku dict, {} for 'no license', or None if canceled/none free."""
    skus = [s for s in list_skus(ctx) if s["free"] > 0 and s["status"] in ("Enabled", "Warning", None, "")]
    if mailbox_only:
        skus = [s for s in skus if s["mailbox"]]
    opts = [sku_label(s["part"], s["free"]) for s in skus]
    if allow_none:
        opts.append("No license for now")
    if not skus and not allow_none:
        return None
    choice = ctx.choose(title, text, opts, "Use this license")
    if choice is None:
        return None
    if choice == "No license for now":
        return {}
    return skus[opts.index(choice)]


# ---------------------------------------------------------------------------
# Reports
# ---------------------------------------------------------------------------

USER_FILTERS = ["All users", "Members only", "Guests only", "Sign-in blocked", "Unlicensed", "Licensed", "Synced from AD"]


def _users(v, targets):
    signin = bool(v.get("signin"))
    sel = ("id,displayName,userPrincipalName,mail,accountEnabled,userType,assignedLicenses,createdDateTime,"
           "onPremisesSyncEnabled,jobTitle,department,usageLocation" + (",signInActivity" if signin else ""))
    s = tag("e_users", v) + T(r"""
$__f = __FILTER__; $__q = __SEARCH__
Get-XdSkus | Out-Null
foreach ($u in @(Get-XdGraphAll ("v1.0/users?`$select=__SEL__&`$top=__TOP__"))) {
  if ($__q -and ("$($u.displayName) $($u.userPrincipalName) $($u.mail)" -notlike "*$__q*")) { continue }
  $lic = @($u.assignedLicenses | ForEach-Object { Get-XdSkuName "$($_.skuId)" })
  switch ($__f) {
    'Members only' { if ($u.userType -ne 'Member') { continue } }
    'Guests only' { if ($u.userType -ne 'Guest') { continue } }
    'Sign-in blocked' { if ($u.accountEnabled) { continue } }
    'Unlicensed' { if ($lic.Count) { continue } }
    'Licensed' { if (-not $lic.Count) { continue } }
    'Synced from AD' { if (-not $u.onPremisesSyncEnabled) { continue } }
  }
  $last = ''
  if ($u.signInActivity) { $t = @($u.signInActivity.lastSignInDateTime, $u.signInActivity.lastNonInteractiveSignInDateTime) | Where-Object { $_ } | ForEach-Object { [datetime]$_ } | Sort-Object -Descending | Select-Object -First 1; if ($t) { $last = $t.ToString('yyyy-MM-dd') } }
  [pscustomobject]@{ User = "$($u.userPrincipalName)"; Name = "$($u.displayName)"; Enabled = [bool]$u.accountEnabled
    Type = "$($u.userType)"; Licenses = ($lic -join ', '); LastSignIn = $last
    Created = $(try { ([datetime]$u.createdDateTime).ToString('yyyy-MM-dd') } catch { '' }); Synced = [bool]$u.onPremisesSyncEnabled
    Department = "$($u.department)"; JobTitle = "$($u.jobTitle)"; Location = "$($u.usageLocation)"; Id = "$($u.id)" }
}""", FILTER=q(v.get("filter") or "All users"), SEARCH=q((v.get("search") or "").strip()), SEL=sel, TOP=500 if signin else 999)
    return s, f"Invoke-MgGraphRequest GET 'v1.0/users?$select={sel}'   # all pages"


def _licenses(v, targets):
    s = tag("e_licenses", v) + r"""Get-XdSkus | ForEach-Object {
  $t = [int]$_.prepaidUnits.enabled; $u = [int]$_.consumedUnits
  [pscustomobject]@{ License = "$($_.skuPartNumber)"; Total = $t; Assigned = $u; Available = [math]::Max(0, $t - $u)
    Suspended = [int]$_.prepaidUnits.suspended; Warning = [int]$_.prepaidUnits.warning; Status = "$($_.capabilityStatus)"; SkuId = "$($_.skuId)" } }"""
    return s, "Invoke-MgGraphRequest GET v1.0/subscribedSkus"


def _user_groups(v, targets):
    s = tag("e_usergroups", v) + T(r"""foreach ($__x in __TARGETS__) { try {
  $u = Get-XdUser $__x
  foreach ($g in @(Get-XdGraphAll "v1.0/users/$($u.id)/memberOf?`$select=id,displayName,mail,groupTypes,securityEnabled,mailEnabled")) {
    if ("$($g.'@odata.type')" -ne '#microsoft.graph.group') { $kind = 'Admin role' } elseif (@($g.groupTypes) -contains 'Unified') { $kind = 'Microsoft 365 group' }
    elseif ($g.mailEnabled -and $g.securityEnabled) { $kind = 'Mail-enabled security' } elseif ($g.mailEnabled) { $kind = 'Distribution list' } else { $kind = 'Security group' }
    [pscustomobject]@{ User = $__x; Group = "$($g.displayName)"; Email = "$($g.mail)"; Kind = $kind; GroupId = "$($g.id)"; UserId = "$($u.id)" } }
} catch { [pscustomobject]@{ User = $__x; Group = 'Error'; Email = $_.Exception.Message } } }""", TARGETS=qlist(targets or []))
    return s, "Invoke-MgGraphRequest GET v1.0/users/<user>/memberOf   # " + ", ".join((targets or [])[:3])


def _admin_roles(v, targets):
    s = tag("e_roles", v) + r"""foreach ($r in @(Get-XdGraphAll 'v1.0/directoryRoles?$expand=members')) {
  foreach ($m in @($r.members)) {
    [pscustomobject]@{ Role = "$($r.displayName)"; Member = "$($m.displayName)"; SignIn = "$($m.userPrincipalName)"
      Kind = ("$($m.'@odata.type')" -replace '#microsoft.graph.', ''); Enabled = $m.accountEnabled } } }"""
    return s, "Invoke-MgGraphRequest GET 'v1.0/directoryRoles?$expand=members'"


METHOD_PATHS = {"phoneAuthenticationMethod": "phoneMethods", "microsoftAuthenticatorAuthenticationMethod": "microsoftAuthenticatorMethods",
                "fido2AuthenticationMethod": "fido2Methods", "emailAuthenticationMethod": "emailMethods",
                "softwareOathAuthenticationMethod": "softwareOathMethods",
                "temporaryAccessPassAuthenticationMethod": "temporaryAccessPassMethods",
                "windowsHelloForBusinessAuthenticationMethod": "windowsHelloForBusinessMethods",
                "passwordlessMicrosoftAuthenticatorAuthenticationMethod": "passwordlessMicrosoftAuthenticatorMethods",
                "platformCredentialAuthenticationMethod": "platformCredentialMethods"}


def _mfa_methods(v, targets):
    s = tag("e_methods", v) + T(r"""foreach ($__x in __TARGETS__) { try {
  $u = Get-XdUser $__x
  foreach ($m in @(Get-XdGraphAll "v1.0/users/$($u.id)/authentication/methods")) {
    $t = "$($m.'@odata.type')" -replace '#microsoft.graph.', ''
    $detail = @($m.phoneNumber, $m.displayName, $m.emailAddress, $m.model, $m.deviceTag) | Where-Object { $_ } | Select-Object -First 2
    [pscustomobject]@{ User = $__x; Method = $t; Detail = ($detail -join ' '); Added = $(try { ([datetime]$m.createdDateTime).ToString('yyyy-MM-dd') } catch { '' })
      MethodId = "$($m.id)"; UserId = "$($u.id)" } }
} catch { [pscustomobject]@{ User = $__x; Method = 'Error'; Detail = $_.Exception.Message } } }""", TARGETS=qlist(targets or []))
    return s, "Invoke-MgGraphRequest GET v1.0/users/<user>/authentication/methods   # " + ", ".join((targets or [])[:3])


def _mfa_report(v, targets):
    s = tag("e_mfareport", v) + T(r"""foreach ($r in @(Get-XdGraphAll 'beta/reports/authenticationMethods/userRegistrationDetails')) {
  if (__ONLY__ -and $r.isMfaRegistered) { continue }
  [pscustomobject]@{ User = "$($r.userPrincipalName)"; Name = "$($r.userDisplayName)"; MfaRegistered = [bool]$r.isMfaRegistered
    MfaCapable = [bool]$r.isMfaCapable; Admin = [bool]$r.isAdmin; Methods = (@($r.methodsRegistered) -join ', ')
    Default = "$($r.userPreferredMethodForSecondaryAuthentication)"; Type = "$($r.userType)" } }""", ONLY=B(v.get("only")))
    return s, "Invoke-MgGraphRequest GET beta/reports/authenticationMethods/userRegistrationDetails"


def _signins(v, targets):
    days = max(1, min(30, int(v.get("days") or 7)))
    s = tag("e_signins", v) + T(r"""$__since = (Get-Date).ToUniversalTime().AddDays(-__DAYS__).ToString('yyyy-MM-ddTHH:mm:ssZ')
foreach ($__x in __TARGETS__) {
  $__flt = [uri]::EscapeDataString("userPrincipalName eq '$__x' and createdDateTime ge $__since")
  $n = 0
  foreach ($e in @(Get-XdGraphAll "v1.0/auditLogs/signIns?`$filter=$__flt&`$top=200")) {
    $ok = ([int]$e.status.errorCode -eq 0)
    if (__FAIL__ -and $ok) { continue }
    [pscustomobject]@{ User = $__x; Time = $(try { ([datetime]$e.createdDateTime).ToLocalTime().ToString('yyyy-MM-dd HH:mm') } catch { '' })
      Result = $(if ($ok) { 'Success' } else { 'Failed' }); Reason = "$($e.status.failureReason)"; App = "$($e.appDisplayName)"
      IP = "$($e.ipAddress)"; Location = (@($e.location.city, $e.location.state, $e.location.countryOrRegion) | Where-Object { $_ }) -join ', '
      Client = "$($e.clientAppUsed)"; Device = "$($e.deviceDetail.operatingSystem) $($e.deviceDetail.browser)".Trim()
      MFA = "$($e.authenticationRequirement)" }
    if (++$n -ge 500) { break } } }""", DAYS=days, TARGETS=qlist(targets or []), FAIL=B(v.get("failed")))
    return s, f"Invoke-MgGraphRequest GET \"v1.0/auditLogs/signIns?$filter=userPrincipalName eq '<user>' and createdDateTime ge <{days} days ago>\""


def _guests(v, targets):
    s = tag("e_guests", v) + r"""foreach ($u in @(Get-XdGraphAll ("v1.0/users?`$filter=userType eq 'Guest'&`$select=id,displayName,mail,userPrincipalName,createdDateTime,externalUserState,accountEnabled&`$top=999"))) {
  [pscustomobject]@{ User = "$($u.userPrincipalName)"; Name = "$($u.displayName)"; Email = "$($u.mail)"; Invitation = "$($u.externalUserState)"
    Enabled = [bool]$u.accountEnabled; Created = $(try { ([datetime]$u.createdDateTime).ToString('yyyy-MM-dd') } catch { '' }); Id = "$($u.id)" } }"""
    return s, "Invoke-MgGraphRequest GET \"v1.0/users?$filter=userType eq 'Guest'\""


def _deleted_users(v, targets):
    s = tag("e_deleted", v) + r"""foreach ($u in @(Get-XdGraphAll 'v1.0/directory/deletedItems/microsoft.graph.user?$select=id,displayName,userPrincipalName,mail,deletedDateTime')) {
  $d = try { [datetime]$u.deletedDateTime } catch { $null }
  [pscustomobject]@{ User = "$($u.userPrincipalName)"; Name = "$($u.displayName)"; Email = "$($u.mail)"
    Deleted = $(if ($d) { $d.ToString('yyyy-MM-dd') } else { '' }); DaysLeft = $(if ($d) { [math]::Max(0, 30 - [int]((Get-Date) - $d).TotalDays) } else { $null }); Id = "$($u.id)" } }"""
    return s, "Invoke-MgGraphRequest GET v1.0/directory/deletedItems/microsoft.graph.user"


# ---------------------------------------------------------------------------
# Changes
# ---------------------------------------------------------------------------

def _sign_in(t, v):
    block = v.get("action", "Block sign-in") == "Block sign-in"
    revoke = block and v.get("revoke", True)
    s = tag("e_signin", v) + (f"$__u = Get-XdUser {q(t)}\n"
                              f"Invoke-XdGraph PATCH \"v1.0/users/$($__u.id)\" @{{ accountEnabled = {B(not block)} }} | Out-Null\n"
                              + ("Invoke-XdGraph POST \"v1.0/users/$($__u.id)/revokeSignInSessions\" | Out-Null\n" if revoke else "")
                              + "[pscustomobject]@{ SignIn = $(if ((Get-XdUser $__u.id).accountEnabled) { 'Allowed' } else { 'Blocked' }) }")
    return s, (f"Invoke-MgGraphRequest PATCH v1.0/users/{t}  {{accountEnabled: {str(not block).lower()}}}"
               + (f" ; POST v1.0/users/{t}/revokeSignInSessions" if revoke else ""))


def _revoke(t, v):
    return (tag("e_revoke", v) + f"$__u = Get-XdUser {q(t)}\nInvoke-XdGraph POST \"v1.0/users/$($__u.id)/revokeSignInSessions\" | Out-Null",
            f"Invoke-MgGraphRequest POST v1.0/users/{t}/revokeSignInSessions")


EDIT_FIELDS = [("display", "displayName"), ("given", "givenName"), ("surname", "surname"), ("title", "jobTitle"),
               ("department", "department"), ("office", "officeLocation"), ("mobile", "mobilePhone"),
               ("company", "companyName"), ("location", "usageLocation")]


def _user_edit(t, v):
    body = {gk: (v.get(k) or "").strip() for k, gk in EDIT_FIELDS if (v.get(k) or "").strip()}
    if v.get("location"):
        body["usageLocation"] = body["usageLocation"].upper()[:2]
    lines = [tag("e_edit", v) + f"$__u = Get-XdUser {q(t)}"]
    if body:
        lines.append("Invoke-XdGraph PATCH \"v1.0/users/$($__u.id)\" @{ " + "; ".join(f"{k} = {q(val)}" for k, val in body.items()) + " } | Out-Null")
    mgr = (v.get("manager") or "").strip()
    if mgr:
        lines.append(f"$__m = Get-XdUser {q(mgr)}\n"
                     "Invoke-XdGraph PUT \"v1.0/users/$($__u.id)/manager/`$ref\" @{ '@odata.id' = \"https://graph.microsoft.com/v1.0/users/$($__m.id)\" } | Out-Null")
    if not body and not mgr:
        lines.append("throw 'Nothing to change: fill in at least one field.'")
    disp = f"Invoke-MgGraphRequest PATCH v1.0/users/{t}  {body}" + (f" ; PUT manager = {mgr}" if mgr else "")
    return "\n".join(lines), disp


def _upn(t, v):
    new = (v.get("new_upn") or "").strip()
    return (tag("e_upn", v) + f"$__u = Get-XdUser {q(t)}\nInvoke-XdGraph PATCH \"v1.0/users/$($__u.id)\" @{{ userPrincipalName = {q(new)} }} | Out-Null\n"
            f"[pscustomobject]@{{ NewSignIn = (Get-XdUser $__u.id).userPrincipalName }}",
            f"Invoke-MgGraphRequest PATCH v1.0/users/{t}  {{userPrincipalName: {new}}}")


REREG = r"""$__u = Get-XdUser __U__
$__all = @(Get-XdGraphAll "v1.0/users/$($__u.id)/authentication/methods")
$__path = @{ 'microsoftAuthenticatorAuthenticationMethod' = 'microsoftAuthenticatorMethods'; 'softwareOathAuthenticationMethod' = 'softwareOathMethods'; 'phoneAuthenticationMethod' = 'phoneMethods' }
$__name = @{ 'microsoftAuthenticatorAuthenticationMethod' = 'Authenticator app'; 'softwareOathAuthenticationMethod' = 'Code app (OATH)'; 'phoneAuthenticationMethod' = 'Phone' }
$__done = @(); $__fail = @()
foreach ($__t in @('microsoftAuthenticatorAuthenticationMethod', 'softwareOathAuthenticationMethod', 'phoneAuthenticationMethod')) {
  # Remove the main mobile number last: Entra refuses to delete it while other phone numbers depend on it.
  $__ms = @($__all | Where-Object { ("$($_.'@odata.type')" -replace '#microsoft.graph.', '') -eq $__t } | Sort-Object { if ("$($_.phoneType)" -eq 'mobile') { 1 } else { 0 } })
  foreach ($__m in $__ms) {
    $__label = ("$($__name[$__t]) $($__m.phoneNumber)$($__m.displayName)").Trim()
    try { Invoke-XdGraph DELETE "v1.0/users/$($__u.id)/authentication/$($__path[$__t])/$($__m.id)" | Out-Null; $__done += $__label }
    catch { $__fail += "${__label}: $($_.Exception.Message)" } } }
if (__REVOKE__) { Invoke-XdGraph POST "v1.0/users/$($__u.id)/revokeSignInSessions" | Out-Null }
$__left = @(Get-XdGraphAll "v1.0/users/$($__u.id)/authentication/methods" | ForEach-Object { "$($_.'@odata.type')" -replace '#microsoft.graph.', '' } | Where-Object { $_ -ne 'passwordAuthenticationMethod' })
[pscustomobject]@{ Removed = ($(if ($__done.Count) { $__done -join '; ' } else { 'Nothing to remove' })); StillRegistered = ($__left -join ', ')
  SignedOut = __REVOKE__; Problems = ($__fail -join '; ') }
if ($__fail.Count) { Write-Error ("Some methods couldn't be removed: " + ($__fail -join '; ')) }"""


def _reregister(t, v):
    rev = v.get("revoke", True)
    return (tag("e_reregister", v) + T(REREG, U=q(t), REVOKE=B(rev)),
            f"Invoke-MgGraphRequest GET v1.0/users/{t}/authentication/methods ; DELETE each Authenticator, code-app (OATH) "
            "and phone method" + (" ; POST revokeSignInSessions" if rev else ""))


def _ra_reregister(r):
    u = r.get("User")
    if not u or "#EXT#" in u:
        return None
    return _reregister(u, {"revoke": True})


def _user_delete(t, v):
    return (tag("e_delete", v) + f"$__u = Get-XdUser {q(t)}\nInvoke-XdGraph DELETE \"v1.0/users/$($__u.id)\" | Out-Null",
            f"Invoke-MgGraphRequest DELETE v1.0/users/{t}")


def _password(ctx, v, targets, emit):
    mode = v.get("mode") or PW_MODES[0]
    must = bool(v.get("must_change", True))
    for u in targets:
        ctx.check()
        if mode.startswith("Only"):
            body, pw = "@{ passwordProfile = @{ forceChangePasswordNextSignIn = $true } }", ""
        else:
            pw = random_password() if mode.startswith("Random") else (v.get("password") or "")
            if not pw:
                emit({"User": u, "Result": "Error: type the new password, or choose Random."})
                continue
            body = f"@{{ passwordProfile = @{{ password = {ps_secret(pw)}; forceChangePasswordNextSignIn = {B(must)} }} }}"
        script = tag("e_password", {"mode": mode}) + (f"$__u = Get-XdUser {q(u)}\n"
                                                       f"Invoke-XdGraph PATCH \"v1.0/users/$($__u.id)\" {body} | Out-Null\n"
                                                       + ("Invoke-XdGraph POST \"v1.0/users/$($__u.id)/revokeSignInSessions\" | Out-Null\n"
                                                          if v.get("revoke", True) else ""))
        disp = (f"Invoke-MgGraphRequest PATCH v1.0/users/{u}  {{passwordProfile: {{password: '********', "
                f"forceChangePasswordNextSignIn: {str(must or mode.startswith('Only')).lower()}}}}}"
                + (f" ; POST revokeSignInSessions" if v.get("revoke", True) else ""))
        res = ctx.run(ctx.graph, (script, disp), strict=True, secret=True, kb_op="password")
        emit({"User": u, "NewPassword": pw if (res.ok and pw) else "",
              "MustChange": must or mode.startswith("Only"), "SignedOut": bool(v.get("revoke", True)) and res.ok,
              "Result": "Done" if res.ok else "Error: " + (res.errors[0] if res.errors else "?")})
    if mode.startswith(("Random", "Set")):
        ctx.log("New passwords are shown only in the results table (never in the console or log). Copy them now.", "warn")


PW_MODES = ["Random password (shown once)", "Set a password", "Only require a change at next sign-in"]


def _tap(ctx, v, targets, emit):
    mins = max(10, min(480, int(v.get("minutes") or 60)))
    once = bool(v.get("once"))
    for u in targets:
        disp = f"Invoke-MgGraphRequest POST v1.0/users/{u}/authentication/temporaryAccessPassMethods  {{lifetimeInMinutes: {mins}, isUsableOnce: {str(once).lower()}}}"
        ctx.engine.log("cmd", "Entra", disp)
        res = ctx.run(ctx.graph, (tag("e_tap", v) + f"""$__u = Get-XdUser {q(u)}
$__r = Invoke-XdGraph POST "v1.0/users/$($__u.id)/authentication/temporaryAccessPassMethods" @{{ lifetimeInMinutes = {mins}; isUsableOnce = {B(once)} }}
[pscustomobject]@{{ Pass = "$($__r.temporaryAccessPass)"; Starts = "$($__r.startDateTime)" }}""", disp),
                      json_out=True, strict=True, quiet=True, secret=True, kb_op="tap")
        d = res.first() or {}
        if res.ok:
            ctx.engine.log("ok", "Entra", f"Temporary Access Pass created for {u} (shown in the results table only).")
        else:
            ctx.engine.log("err", "Entra", res.errors[0] if res.errors else "error")
        emit({"User": u, "TemporaryAccessPass": d.get("Pass", ""), "ValidMinutes": mins, "OneTime": once,
              "Result": "Done" if res.ok else "Error: " + (res.errors[0] if res.errors else "?")})


def _license_set(ctx, v, targets, emit):
    action = v.get("action") or "Assign"
    part = (v.get("license") or "").strip()
    skus = list_skus(ctx)
    if action == "Assign":
        if part:
            sku = next((s for s in skus if s["part"].lower() == part.lower() or SKU_NAMES.get(s["part"], "").lower() == part.lower()), None)
            if not sku:
                raise PSError(f"License '{part}' isn't in this tenant. Leave it blank to pick from a list.")
        else:
            free = [s for s in skus if s["free"] > 0]
            if not free:
                raise PSError("No licenses are free. Remove one from someone who doesn't need it, or buy more.")
            opts = [sku_label(s["part"], s["free"]) for s in free]
            c = ctx.choose("Which license?", f"Assign to {len(targets)} user(s). Licenses with free seats:", opts, "Assign")
            if not c:
                ctx.log("Canceled: no license chosen.", "warn")
                return
            sku = free[opts.index(c)]
        if sku["free"] < len(targets):
            ctx.log(f"Only {sku['free']} {sku_label(sku['part'])} license(s) are free for {len(targets)} user(s); "
                    "the rest will fail.", "warn")
        for u in targets:
            ok, err = assign_license(ctx, u, sku["id"], v.get("location"))
            emit({"User": u, "License": sku_label(sku["part"]), "Action": "Assigned", "Result": "Done" if ok else "Error: " + err})
    else:
        for u in targets:
            uid, parts, _l, ids = user_licenses(ctx, u)
            if not uid:
                emit({"User": u, "Result": "Error: user not found"})
                continue
            if part.lower() in ("", "all"):
                rm = list(zip(ids, parts))
            else:
                rm = [(i, p) for i, p in zip(ids, parts) if p.lower() == part.lower() or SKU_NAMES.get(p, "").lower() == part.lower()]
            if not rm:
                emit({"User": u, "License": part or "(all)", "Action": "Remove", "Result": "Skipped: user doesn't have it"})
                continue
            res = ctx.run(ctx.graph, (tag("e_unlic", v) + f"Invoke-XdGraph POST 'v1.0/users/{uid}/assignLicense' @{{ addLicenses = @(); removeLicenses = @({qlist([i for i, _ in rm])}) }} | Out-Null",
                                      f"Invoke-MgGraphRequest POST v1.0/users/{u}/assignLicense  # removeLicenses: {', '.join(p for _, p in rm)}"),
                          strict=True, kb_op="licenses")
            emit({"User": u, "License": ", ".join(sku_label(p) for _, p in rm), "Action": "Removed",
                  "Result": "Done" if res.ok else "Error: " + (res.errors[0] if res.errors else "?")})


def _group_members(ctx, v, targets, emit):
    action = v.get("action") or "Add"
    group = (v.get("group") or "").strip()
    res = ctx.run(ctx.graph, (tag("e_group", v) + f"$__g = Get-XdGroupId {q(group)}\n[pscustomobject]@{{ Id = \"$($__g.id)\"; Name = \"$($__g.displayName)\"; Unified = [bool](@($__g.groupTypes) -contains 'Unified'); Mail = [bool]$__g.mailEnabled; Sec = [bool]$__g.securityEnabled }}",
                              f"Invoke-MgGraphRequest GET \"v1.0/groups?$filter=displayName eq '{group}' or mail eq '{group}'\""),
                  json_out=True, strict=True, kb_op="group")
    g = res.first() or {}
    if not g.get("Id"):
        raise PSError(res.errors[0] if res.errors else f"Group '{group}' not found.")
    if g.get("Mail") and not g.get("Unified"):
        raise PSError(f"'{g.get('Name')}' is a distribution list or mail-enabled security group. Microsoft only lets "
                         "Exchange change those: use Everyday Changes › Group membership.")
    for u in targets:
        ctx.check()
        if action == "Add":
            sc = (f"$__u = Get-XdUser {q(u)}\nInvoke-XdGraph POST 'v1.0/groups/{g['Id']}/members/$ref' "
                  "@{ '@odata.id' = \"https://graph.microsoft.com/v1.0/directoryObjects/$($__u.id)\" } | Out-Null")
            disp = f"Invoke-MgGraphRequest POST v1.0/groups/{g['Id']}/members/$ref  # {u} → {g.get('Name')}"
        else:
            sc = f"$__u = Get-XdUser {q(u)}\nInvoke-XdGraph DELETE \"v1.0/groups/{g['Id']}/members/$($__u.id)/`$ref\" | Out-Null"
            disp = f"Invoke-MgGraphRequest DELETE v1.0/groups/{g['Id']}/members/<{u}>/$ref  # {g.get('Name')}"
        r = ctx.run(ctx.graph, (tag("e_member", v) + sc, disp), strict=True, kb_op="group")
        err = r.errors[0] if r.errors else ""
        if not r.ok and "already exist" in err.lower():
            emit({"User": u, "Group": g.get("Name"), "Action": action, "Result": "Already a member"})
            continue
        emit({"User": u, "Group": g.get("Name"), "Action": action, "Result": "Done" if r.ok else "Error: " + err})


def _user_create(ctx, v, targets, emit):
    first, last = (v.get("given") or "").strip(), (v.get("surname") or "").strip()
    display = (v.get("display") or f"{first} {last}").strip()
    upn = (v.get("upn") or "").strip()
    if not display or not upn or "@" not in upn:
        raise PSError("Enter at least a sign-in name (user@domain) and a first/last or display name.")
    mode = v.get("pwmode") or "Random password (shown once)"
    pw = random_password() if mode.startswith("Random") else (v.get("password") or "")
    if not pw:
        raise PSError("Type the password, or choose Random.")
    must = bool(v.get("must_change", True))
    nick = "".join(c for c in upn.split("@")[0] if c.isalnum() or c in "._-") or "user"
    body = {"accountEnabled": "$true", "displayName": q(display), "mailNickname": q(nick), "userPrincipalName": q(upn)}
    for k, gk in (("given", "givenName"), ("surname", "surname"), ("title", "jobTitle"), ("department", "department")):
        if (v.get(k) or "").strip():
            body[gk] = q(v[k].strip())
    loc = (v.get("location") or "").strip().upper()[:2]
    if loc:
        body["usageLocation"] = q(loc)
    pairs = "; ".join(f"{k} = {val}" for k, val in body.items())
    script = tag("e_create", {}) + (f"$__r = Invoke-XdGraph POST 'v1.0/users' @{{ {pairs}; passwordProfile = @{{ password = {ps_secret(pw)}; "
                                    f"forceChangePasswordNextSignIn = {B(must)} }} }}\n[pscustomobject]@{{ Id = \"$($__r.id)\" }}")
    disp = f"Invoke-MgGraphRequest POST v1.0/users  {{displayName: '{display}', userPrincipalName: '{upn}', passwordProfile: {{password: '********'}}}}"
    res = ctx.run(ctx.graph, (script, disp), json_out=True, strict=True, secret=True, kb_op="create_user")
    if not res.ok:
        emit({"Step": "Create user", "User": upn, "Result": "Error: " + (res.errors[0] if res.errors else "?")})
        return
    emit({"Step": "Create user", "User": upn, "Result": "Done", "Detail": "Password: " + pw + ("  (must change at first sign-in)" if must else "")})
    lic = (v.get("license") or "").strip()
    if lic.lower() != "none":
        if lic:
            sku = next((s for s in list_skus(ctx) if s["part"].lower() == lic.lower()), None)
        else:
            sku = pick_license(ctx, "License for " + display, "Pick a license with a mailbox so the user gets email. "
                               "Licenses with free seats:", allow_none=True)
        if sku:
            if not loc:
                loc = "US"
                ctx.log("No usage location given; using US so the license can be assigned.", "warn")
            ok, err = assign_license(ctx, upn, sku["id"], loc)
            emit({"Step": "Assign license", "User": upn, "Result": "Done" if ok else "Error: " + err, "Detail": sku_label(sku["part"])})
            if ok:
                ctx.log("The mailbox is created automatically within a few minutes of the license.", "ok")
        elif sku is None:
            emit({"Step": "Assign license", "User": upn, "Result": "Skipped", "Detail": "No license with free seats (or canceled)."})
    for grp in [g.strip() for g in (v.get("groups") or "").splitlines() if g.strip()]:
        try:
            _group_members(ctx, {"group": grp, "action": "Add"}, [upn],
                           lambda row, grp=grp: emit({"Step": "Add to group", "User": upn, "Result": row.get("Result"), "Detail": grp}))
        except Exception as e:
            emit({"Step": "Add to group", "User": upn, "Result": f"Error: {e}", "Detail": grp})


def _compromised(ctx, v, targets, emit):
    """Lock down a compromised account: Entra steps always, Exchange steps when signed in to Exchange."""
    u = targets[0]

    def step(name, built, sess=None, secret=False):
        r = ctx.run(sess or ctx.graph, built, strict=True, secret=secret, kb_op="compromised")
        emit({"Step": name, "Result": "Done" if r.ok else "Error: " + (r.errors[0] if r.errors else "?")})
        return r
    if v.get("block", True):
        step("Block sign-in", _sign_in(u, {"action": "Block sign-in", "revoke": False}))
    step("Sign out of every session", _revoke(u, {}))
    if v.get("reset", True):
        pw = random_password()
        r = step("Reset password (random)", (f"$__u = Get-XdUser {q(u)}\nInvoke-XdGraph PATCH \"v1.0/users/$($__u.id)\" "
                                             f"@{{ passwordProfile = @{{ password = {ps_secret(pw)}; forceChangePasswordNextSignIn = $true }} }} | Out-Null",
                                             f"Invoke-MgGraphRequest PATCH v1.0/users/{u}  {{passwordProfile: {{password: '********'}}}}"),
                 secret=True)
        if r.ok:
            emit({"Step": "New password (give it to the user when it's safe)", "Result": pw})
    if v.get("rereg"):
        r = ctx.run(ctx.graph, _reregister(u, {"revoke": False}), json_out=True, kb_op="compromised")
        d = r.first() or {}
        emit({"Step": "Require MFA re-register: removed " + str(d.get("Removed") or "nothing"),
              "Result": "Done" if r.ok else "Partly: " + (d.get("Problems") or (r.errors[0] if r.errors else "?"))})
    m = ctx.run(ctx.graph, (tag("e_methods", {}) + f"""$__u = Get-XdUser {q(u)}
@(Get-XdGraphAll "v1.0/users/$($__u.id)/authentication/methods") | ForEach-Object {{ [pscustomobject]@{{ Method = ("$($_.'@odata.type')" -replace '#microsoft.graph.', ''); Detail = "$($_.phoneNumber)$($_.displayName)$($_.emailAddress)"; Added = "$($_.createdDateTime)"; Id = "$($_.id)"; UserId = "$($__u.id)" }} }}""",
                            f"Invoke-MgGraphRequest GET v1.0/users/{u}/authentication/methods"), json_out=True)
    for meth in m.items():
        emit({"Step": f"MFA method on the account: {meth.get('Method')} {meth.get('Detail') or ''}".strip(),
              "Result": "Review: an attacker may have added this" if meth.get("Method") != "passwordAuthenticationMethod" else "—"})
    if v.get("exchange", True):
        if not ctx.exo.connected:
            emit({"Step": "Exchange checks (forwarding, inbox rules)", "Result": "Skipped: sign in to Exchange to include them"})
        else:
            step("Turn off mailbox forwarding", (f"Set-Mailbox -Identity {q(u)} -ForwardingSmtpAddress $null -ForwardingAddress $null "
                                                 "-DeliverToMailboxAndForward $false -ErrorAction Stop",
                                                 f"Set-Mailbox -Identity {u} -ForwardingSmtpAddress $null -ForwardingAddress $null"), ctx.exo)
            rr = ctx.run(ctx.exo, (T(r"""@(Get-InboxRule -Mailbox __U__ -IncludeHidden -ErrorAction Stop | Where-Object { $_.Name -ne 'Junk E-mail Rule' }) | ForEach-Object {
  $bad = ($_.ForwardTo -or $_.ForwardAsAttachmentTo -or $_.RedirectTo -or $_.DeleteMessage -or "$($_.MoveToFolder)" -match 'RSS|Archive|Conversation History|Junk' -or $_.Name.Trim().Trim('.').Length -eq 0)
  if ($bad -and $_.Enabled) { Disable-InboxRule -Mailbox __U__ -Identity $_.RuleIdentity -Confirm:$false -ErrorAction Stop; [pscustomobject]@{ Rule = "$($_.Name)"; Disabled = $true } } }""", U=q(u)),
                                   f"Get-InboxRule -Mailbox {u} -IncludeHidden | Disable-InboxRule  # rules that forward, delete or hide mail"),
                         json_out=True, strict=True, kb_op="compromised")
            rules = rr.items()
            emit({"Step": f"Disable risky inbox rules ({len(rules)} found)",
                  "Result": ("Done: " + ", ".join(repr(x.get('Rule')) for x in rules)) if (rr.ok and rules) else
                  ("None found" if rr.ok else "Error: " + (rr.errors[0] if rr.errors else "?"))})
            bl = ctx.run(ctx.exo, (f"Get-BlockedSenderAddress -SenderAddress {q(u)} -ErrorAction SilentlyContinue | Select-Object SenderAddress, Reason",
                                   f"Get-BlockedSenderAddress -SenderAddress {u}"), json_out=True)
            if bl.items():
                emit({"Step": "Account is on Restricted entities (blocked from sending)",
                      "Result": "Unblock it from Checks › Restricted entities once it's secured"})
    ctx.log("Next: check sign-ins (Entra ID Admin Center › Sign-in log), remove any MFA method you don't recognize "
            "(Entra ID Admin Center › MFA methods), then unblock sign-in when the user is ready.", "warn")


# ---------------------------------------------------------------------------
# Row actions
# ---------------------------------------------------------------------------

def _ra_block(enable):
    def b(r):
        uid = r.get("Id") or r.get("UserId")
        if not uid:
            return None
        return (f"Invoke-XdGraph PATCH 'v1.0/users/{uid}' @{{ accountEnabled = {B(enable)} }} | Out-Null",
                f"Invoke-MgGraphRequest PATCH v1.0/users/{r.get('User')}  {{accountEnabled: {str(enable).lower()}}}")
    return b


def _ra_revoke(r):
    uid = r.get("Id")
    return uid and (f"Invoke-XdGraph POST 'v1.0/users/{uid}/revokeSignInSessions' | Out-Null",
                    f"Invoke-MgGraphRequest POST v1.0/users/{r.get('User')}/revokeSignInSessions")


def _ra_delete_user(r):
    uid = r.get("Id")
    return uid and (f"Invoke-XdGraph DELETE 'v1.0/users/{uid}' | Out-Null", f"Invoke-MgGraphRequest DELETE v1.0/users/{r.get('User')}")


def _ra_restore_user(r):
    uid = r.get("Id")
    return uid and (f"Invoke-XdGraph POST 'v1.0/directory/deletedItems/{uid}/restore' | Out-Null",
                    f"Invoke-MgGraphRequest POST v1.0/directory/deletedItems/{uid}/restore  # {r.get('User')}")


def _ra_purge_user(r):
    uid = r.get("Id")
    return uid and (f"Invoke-XdGraph DELETE 'v1.0/directory/deletedItems/{uid}' | Out-Null",
                    f"Invoke-MgGraphRequest DELETE v1.0/directory/deletedItems/{uid}  # {r.get('User')}")


def _ra_leave_group(r):
    if r.get("Kind") in ("Distribution list", "Mail-enabled security", "Admin role") or not r.get("GroupId"):
        return None
    return (f"Invoke-XdGraph DELETE 'v1.0/groups/{r['GroupId']}/members/{r['UserId']}/$ref' | Out-Null",
            f"Invoke-MgGraphRequest DELETE v1.0/groups/{r['GroupId']}/members/<{r.get('User')}>/$ref  # {r.get('Group')}")


def _ra_remove_method(r):
    path = METHOD_PATHS.get(r.get("Method"))
    if not path or not r.get("MethodId"):
        return None
    return (f"Invoke-XdGraph DELETE 'v1.0/users/{r['UserId']}/authentication/{path}/{r['MethodId']}' | Out-Null",
            f"Invoke-MgGraphRequest DELETE v1.0/users/{r.get('User')}/authentication/{path}/{r['MethodId']}")


USER_ACTIONS = [
    {"label": "Block sign-in", "risk": "safe", "build": _ra_block(False), "update": {"Enabled": False},
     "undo": "Select them again and click Allow sign-in."},
    {"label": "Allow sign-in", "risk": "safe", "build": _ra_block(True), "update": {"Enabled": True},
     "undo": "Block sign-in."},
    {"label": "Sign out everywhere", "risk": "safe", "build": _ra_revoke,
     "undo": "Nothing to undo: they just sign in again (Outlook and phones may ask for the password)."},
    {"label": "Require MFA re-register…", "risk": "caution", "build": lambda r: _ra_reregister(r),
     "undo": "Hard to undo: the removed phone numbers and Authenticator apps are gone; the user registers again at "
             "their next sign-in (a Temporary Access Pass helps if they can't)."},
    {"label": "Delete user…", "risk": "caution", "build": _ra_delete_user, "remove": True,
     "undo": "Hard to undo after 30 days: deleted users can be restored for 30 days (Entra ID Admin Center › Deleted users), "
             "with their mailbox and OneDrive. After that they're gone."},
]


# ---------------------------------------------------------------------------
# Catalog
# ---------------------------------------------------------------------------

US = F("targets", "Users (sign-in names, one per line)", "users", noun="user")
ONE_U = F("targets", "User (sign-in name)", "users", single=True, noun="user")

TOOLS = [
    # ---- reports
    {"id": "e_users", "cat": "entra", "session": GRAPH, "title": "Users", "risk": "read", "pin": 1, "open": "user",
     "summary": "Every user with sign-in status, licenses, department and (with Entra ID P1) last sign-in. Double-click a "
                "user (or select one and click Open) for their details and everything you can do for them. Select users "
                "to block or allow sign-in, sign them out everywhere, or delete them.",
     "fields": [F("filter", "Show", "choice", options=USER_FILTERS), F("search", "Name or email contains (optional)"),
                F("signin", "Include last sign-in (needs Entra ID P1, slower)", "bool", default=False)],
     "batch": _users, "row_actions": USER_ACTIONS, "hide_cols": ["Id"], "highlight": ("Enabled", False)},
    {"id": "e_licenses", "cat": "entra", "session": GRAPH, "title": "Licenses", "risk": "read",
     "summary": "Every license the tenant has: how many you own, how many are assigned and how many are free.",
     "fields": [], "batch": _licenses, "highlight": ("Available", 0), "hide_cols": ["SkuId"]},
    {"id": "e_usergroups", "cat": "entra", "session": GRAPH, "title": "Groups a user is in", "risk": "read",
     "summary": "Every group and admin role a user belongs to. Select Microsoft 365 or security groups to remove them "
                "(distribution lists are changed in Everyday Changes › Group membership).",
     "fields": [US], "batch": _user_groups, "hide_cols": ["GroupId", "UserId"],
     "row_actions": [{"label": "Remove from selected groups", "risk": "safe", "build": _ra_leave_group, "remove": True,
                      "undo": "Entra ID Admin Center › Group members › Add."}]},
    {"id": "e_roles", "cat": "entra", "session": GRAPH, "title": "Admin roles", "risk": "read",
     "summary": "Who holds an admin role (Global Administrator, Exchange Administrator, ...). Review it regularly: every "
                "admin is a target.",
     "fields": [], "batch": _admin_roles, "highlight": ("Role", "Global Administrator")},
    {"id": "e_methods", "cat": "entra", "session": GRAPH, "title": "MFA methods", "risk": "read",
     "summary": "The sign-in methods (phone, Authenticator, security key, ...) registered on an account. Remove a method "
                "when a phone is lost or replaced, or one you don't recognize, so the user registers again.",
     "fields": [US], "batch": _mfa_methods, "hide_cols": ["MethodId", "UserId"],
     "row_actions": [{"label": "Remove selected methods…", "risk": "caution", "build": _ra_remove_method, "remove": True,
                      "undo": "Hard to undo: the user has to register the method again (they're asked at next sign-in). "
                              "Removing the last method can lock them out until you give them a Temporary Access Pass."}]},
    {"id": "e_reregister", "cat": "entra", "session": GRAPH, "title": "Require MFA re-register", "risk": "caution",
     "summary": "The portal's “Require re-register multifactor authentication”: removes the user's phone numbers, "
                "Microsoft Authenticator apps and code (OATH) apps, so they must set up MFA again at their next sign-in. "
                "For a lost or replaced phone, or after an account takeover.",
     "fields": [US, F("revoke", "Also sign them out everywhere (recommended)", "bool", default=True)],
     "each": _reregister,
     "undo": "Hard to undo: the removed methods can't be put back; the user registers again (Microsoft Authenticator or "
             "their phone) the next time they sign in. If they can't sign in to do that, give them a Temporary Access Pass.",
     "note": "Like the portal, it leaves the password, security keys (FIDO2), Windows Hello and email methods alone. "
             "Needs the Authentication Administrator role (Privileged Authentication Administrator for admins)."},
    {"id": "e_mfareport", "cat": "entra", "session": GRAPH, "title": "MFA registration report", "risk": "read",
     "summary": "Who has registered for MFA and with which methods. Users without MFA are the easiest accounts to take "
                "over. Needs Entra ID P1.",
     "fields": [F("only", "Only users without MFA", "bool", default=True)], "batch": _mfa_report,
     "highlight": ("MfaRegistered", False)},
    {"id": "e_signins", "cat": "entra", "session": GRAPH, "title": "Sign-in log", "risk": "read",
     "summary": "Recent sign-ins for a user: app, IP address, location, success or failure and why. The first place to "
                "look for a hacked account. Needs Entra ID P1.",
     "fields": [US, F("days", "Days back (1–30)", "number", default=7), F("failed", "Only failed sign-ins", "bool", default=False)],
     "batch": _signins, "highlight": ("Result", "Failed")},
    {"id": "e_guests", "cat": "entra", "session": GRAPH, "title": "Guest users", "risk": "read",
     "summary": "Outside people invited into the tenant (Teams, SharePoint sharing). Remove guests who no longer need access.",
     "fields": [], "batch": _guests, "hide_cols": ["Id"],
     "row_actions": [{"label": "Delete selected guests…", "risk": "caution", "build": _ra_delete_user, "remove": True,
                      "undo": "Restorable for 30 days from Entra ID Admin Center › Deleted users; after that they must be invited again."}]},
    {"id": "e_deleted", "cat": "entra", "session": GRAPH, "title": "Deleted users", "risk": "read",
     "summary": "Users deleted in the last 30 days. Select them to restore (with their mailbox, OneDrive and licenses "
                "if seats are free) or delete them permanently.",
     "fields": [], "batch": _deleted_users, "hide_cols": ["Id"],
     "row_actions": [{"label": "Restore selected", "risk": "safe", "build": _ra_restore_user, "remove": True,
                      "undo": "Delete them again (Entra ID Admin Center › Users). Licenses must be reassigned if they were given away."},
                     {"label": "Delete permanently…", "risk": "danger", "build": _ra_purge_user, "remove": True, "typed": "DELETE",
                      "undo": "Can't be undone: the account, mailbox and OneDrive are gone for good."}]},
    # ---- changes
    {"id": "e_create", "cat": "entra", "session": GRAPH, "title": "Add a user", "risk": "safe",
     "validate": lambda v: (
         "Enter at least a sign-in name (user@domain) and a first/last or display name."
         if "@" not in (v.get("upn") or "") or not ((v.get("display") or "").strip() or (v.get("given") or "").strip()
                                                     or (v.get("surname") or "").strip()) else
         "Type the password, or choose Random." if not str(v.get("pwmode") or "Random").startswith("Random")
         and not (v.get("password") or "") else None),
     "summary": "Create a Microsoft 365 user with a password, license and groups. The mailbox is created automatically "
                "a few minutes after a license with Exchange is assigned.",
     "fields": [F("given", "First name"), F("surname", "Last name"), F("display", "Display name (blank = first + last)"),
                F("upn", "Sign-in name / email", required=True, placeholder="jane.doe@company.com"),
                F("pwmode", "Password", "choice", options=["Random password (shown once)", "Set a password"]),
                F("password", "Password (if you set one)", "password"),
                F("must_change", "Must change password at first sign-in", "bool", default=True),
                F("location", "Usage location (country code)", default="US"),
                F("license", "License (blank = pick from a list, none = no license)"),
                F("groups", "Add to groups (one per line, optional)", "multiline"),
                F("title", "Job title (optional)"), F("department", "Department (optional)")],
     "custom": _user_create, "secret": True,
     "undo": "Entra ID Admin Center › Users › Delete user (restorable for 30 days)."},
    {"id": "e_password", "cat": "entra", "session": GRAPH, "title": "Reset password", "risk": "caution",
     "summary": "Give users a new random password (shown once in the results), set one you choose, or just make them "
                "change it at next sign-in. Optionally signs them out everywhere.",
     "fields": [US, F("mode", "New password", "choice", options=PW_MODES), F("password", "Password (if you set one)", "password"),
                F("must_change", "Require a change at next sign-in", "bool", default=True),
                F("revoke", "Sign out of every session (phones and Outlook ask again)", "bool", default=True)],
     "custom": _password, "secret": True,
     "undo": "Hard to undo: the old password can't be restored. The user signs in with the new one (or their own, once changed).",
     "note": "Passwords appear only in the results table, never in the console, the log file or the session export. "
             "Users synced from on-premises Active Directory must be reset there (unless password writeback is on)."},
    {"id": "e_signin", "cat": "entra", "session": GRAPH, "title": "Block or allow sign-in", "risk": "safe",
     "summary": "Stop someone signing in (a leaver or a compromised account) or let them back in. Blocking also signs "
                "them out of every session.",
     "fields": [US, F("action", "Action", "choice", options=["Block sign-in", "Allow sign-in"]),
                F("revoke", "Also sign out everywhere (when blocking)", "bool", default=True)],
     "each": _sign_in, "undo": "Run it again with the other action."},
    {"id": "e_license", "cat": "entra", "session": GRAPH, "title": "Assign or remove licenses", "risk": "safe",
     "summary": "Give users a license (pick from the ones with free seats) or take one away.",
     "fields": [US, F("action", "Action", "choice", options=["Assign", "Remove"]),
                F("license", "License (blank = pick from a list; for Remove, blank = all)"),
                F("location", "Usage location if missing (country code)", default="US")],
     "custom": _license_set,
     "undo": "Run it again with the other action. Removing an Exchange license from a user mailbox disconnects the "
             "mailbox after 30 days; convert it to shared first if the mail is needed."},
    {"id": "e_members", "cat": "entra", "session": GRAPH, "title": "Group members (M365 & security)", "risk": "safe",
     "summary": "Add people to, or remove them from, a Microsoft 365 group or security group (Teams, SharePoint, app access).",
     "fields": [US, F("group", "Group (name or email)", required=True), F("action", "Action", "choice", options=["Add", "Remove"])],
     "custom": _group_members, "undo": "Run it again with the other action."},
    {"id": "e_edit", "cat": "entra", "session": GRAPH, "title": "Edit user details", "risk": "safe",
     "summary": "Change a user's name, job title, department, office, phone, company, usage location or manager. Blank "
                "fields are left alone.",
     "fields": [US, F("display", "Display name"), F("given", "First name"), F("surname", "Last name"), F("title", "Job title"),
                F("department", "Department"), F("office", "Office"), F("mobile", "Mobile phone"), F("company", "Company"),
                F("location", "Usage location (country code)"), F("manager", "Manager (sign-in name)")],
     "each": _user_edit, "undo": "Run it again with the previous values (Entra ID Admin Center › Users shows them; export first)."},
    {"id": "e_upn", "cat": "entra", "session": GRAPH, "title": "Change sign-in name", "risk": "caution",
     "summary": "Change a user's sign-in name (UPN), for example after a name change. Their email address doesn't change; "
                "use Everyday Changes › Primary email address for that.",
     "fields": [ONE_U, F("new_upn", "New sign-in name", required=True, placeholder="jane.smith@company.com")],
     "each": _upn, "undo": "Hard to undo cleanly: you can change it back, but the user's OneDrive address, saved sign-ins "
                           "on phones and Outlook profiles follow the new name."},
    {"id": "e_tap", "cat": "entra", "session": GRAPH, "title": "Temporary Access Pass", "risk": "safe",
     "summary": "A time-limited pass the user signs in with to set up MFA again (lost or new phone). The Temporary Access "
                "Pass method must be enabled in Entra ID Admin Center › Authentication methods.",
     "fields": [US, F("minutes", "Valid for (minutes, 10–480)", "number", default=60), F("once", "One-time use", "bool", default=True)],
     "custom": _tap, "secret": True, "undo": "It expires on its own; remove it early from MFA methods."},
    {"id": "e_delete", "cat": "entra", "session": GRAPH, "title": "Delete a user", "risk": "caution",
     "summary": "Delete users (leavers you've already handled). They stay restorable for 30 days with their mailbox and "
                "OneDrive; their licenses are freed straight away.",
     "fields": [US], "each": _user_delete,
     "undo": "Restorable for 30 days from Entra ID Admin Center › Deleted users. Convert the mailbox to shared first if the mail "
             "is needed for longer."},
    {"id": "e_compromised", "cat": "entra", "session": GRAPH, "title": "Compromised account response", "risk": "caution",
     "summary": "Lock down a hacked account in one pass: block sign-in, sign out everywhere, random password, list MFA "
                "methods to review, and (when signed in to Exchange) turn off forwarding and disable inbox rules that "
                "forward, delete or hide mail.",
     "fields": [ONE_U, F("block", "Block sign-in", "bool", default=True), F("reset", "Reset the password (random)", "bool", default=True),
                F("rereg", "Require MFA re-register (removes phones and Authenticator apps an attacker may have added)", "bool", default=False),
                F("exchange", "Exchange: turn off forwarding and risky inbox rules", "bool", default=True)],
     "custom": _compromised, "secret": True,
     "undo": "Allow sign-in again when the user is ready (Block or allow sign-in). Disabled rules are listed and can be "
             "re-enabled from Checks › All mailbox rules."},
]
