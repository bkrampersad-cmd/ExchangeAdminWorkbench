"""1.6.0: what the user and group detail windows run (Microsoft Graph, plus Exchange for distribution lists).

The windows themselves are ui/directory.py. Every script starts with a tag line so demo mode can answer it.
"""

from .exo import q
from .tools_catalog import tag

USER_SELECT = ("id,displayName,userPrincipalName,mail,userType,accountEnabled,createdDateTime,jobTitle,department,"
               "officeLocation,mobilePhone,businessPhones,companyName,usageLocation,employeeId,onPremisesSyncEnabled,"
               "lastPasswordChangeDateTime,assignedLicenses,proxyAddresses")


def user_detail(ident):
    s = tag("dir_user", {"user": ident}) + f"""$__id = {q(ident)}
$__si = $null
try {{ $__u = Invoke-XdGraph GET ("v1.0/users/{{0}}?`$select={USER_SELECT},signInActivity" -f [uri]::EscapeDataString($__id)); $__si = $__u.signInActivity }}
catch {{ $__u = Invoke-XdGraph GET ("v1.0/users/{{0}}?`$select={USER_SELECT}" -f [uri]::EscapeDataString($__id)) }}
$__mgr = ''; try {{ $__mgr = (Invoke-XdGraph GET "v1.0/users/$($__u.id)/manager?`$select=displayName,userPrincipalName").displayName }} catch {{ }}
$__of = @(try {{ Get-XdGraphAll "v1.0/users/$($__u.id)/memberOf?`$select=id,displayName" }} catch {{ }})
$__groups = @($__of | Where-Object {{ "$($_.'@odata.type')" -eq '#microsoft.graph.group' }})
$__roles = @($__of | Where-Object {{ "$($_.'@odata.type')" -eq '#microsoft.graph.directoryRole' }} | ForEach-Object {{ "$($_.displayName)" }})
$__methods = @(try {{ Get-XdGraphAll "v1.0/users/$($__u.id)/authentication/methods" }} catch {{ }}) | ForEach-Object {{
  switch -Wildcard ("$($_.'@odata.type')") {{ '*password*' {{ 'Password' }} '*microsoftAuthenticator*' {{ 'Authenticator app' }} '*phone*' {{ 'Phone' }}
    '*fido2*' {{ 'Security key' }} '*windowsHelloForBusiness*' {{ 'Windows Hello' }} '*softwareOath*' {{ 'Authenticator code' }}
    '*temporaryAccessPass*' {{ 'Temporary Access Pass' }} '*email*' {{ 'Email' }} default {{ "$($_.'@odata.type')" -replace '#microsoft.graph.', '' }} }} }}
$__lic = @($__u.assignedLicenses | ForEach-Object {{ Get-XdSkuName "$($_.skuId)" }})
[pscustomobject]@{{ Id = "$($__u.id)"; Name = "$($__u.displayName)"; Upn = "$($__u.userPrincipalName)"; Mail = "$($__u.mail)"
  Type = "$($__u.userType)"; Enabled = [bool]$__u.accountEnabled; Synced = [bool]$__u.onPremisesSyncEnabled
  Created = "$($__u.createdDateTime)"; Title = "$($__u.jobTitle)"; Department = "$($__u.department)"; Office = "$($__u.officeLocation)"
  Mobile = "$($__u.mobilePhone)"; Phone = (@($__u.businessPhones) -join ', '); Company = "$($__u.companyName)"; Location = "$($__u.usageLocation)"
  EmployeeId = "$($__u.employeeId)"; Manager = "$__mgr"; PasswordChanged = "$($__u.lastPasswordChangeDateTime)"
  LastSignIn = "$($__si.lastSignInDateTime)"; LastNonInteractive = "$($__si.lastNonInteractiveSignInDateTime)"; SignInKnown = [bool]$__si
  Licenses = $__lic; Groups = @($__groups | ForEach-Object {{ "$($_.displayName)" }}); Roles = $__roles; Methods = @($__methods | Sort-Object -Unique)
  Aliases = @($__u.proxyAddresses | Where-Object {{ $_ -clike 'smtp:*' }} | ForEach-Object {{ $_.Substring(5) }}) }}"""
    return s, f"Invoke-MgGraphRequest GET v1.0/users/{ident}  # + manager, memberOf, authentication/methods"


def group_detail(gid):
    s = tag("dir_group", {"group": gid}) + f"""$__g = Invoke-XdGraph GET "v1.0/groups/{gid}?`$select=id,displayName,mail,groupTypes,mailEnabled,securityEnabled,visibility,createdDateTime,description,resourceProvisioningOptions,onPremisesSyncEnabled,membershipRule"
function __M($x, $role) {{ [pscustomobject]@{{ Name = "$($x.displayName)"; Email = "$(if ($x.mail) {{ $x.mail }} else {{ $x.userPrincipalName }})"
  Role = $role; Type = $(if ("$($x.'@odata.type')" -eq '#microsoft.graph.user') {{ if ("$($x.userType)" -eq 'Guest') {{ 'Guest' }} else {{ 'User' }} }} else {{ "$($x.'@odata.type')" -replace '#microsoft.graph.', '' }})
  Id = "$($x.id)" }} }}
$__own = @(Get-XdGraphAll "v1.0/groups/{gid}/owners?`$select=id,displayName,mail,userPrincipalName,userType&`$top=999")
$__mem = @(Get-XdGraphAll "v1.0/groups/{gid}/members?`$select=id,displayName,mail,userPrincipalName,userType&`$top=999")
if (@($__g.groupTypes) -contains 'Unified') {{ $kind = 'Microsoft 365 group' }} elseif ($__g.mailEnabled -and $__g.securityEnabled) {{ $kind = 'Mail-enabled security' }}
elseif ($__g.mailEnabled) {{ $kind = 'Distribution list' }} else {{ $kind = 'Security group' }}
[pscustomobject]@{{ Id = "$($__g.id)"; Name = "$($__g.displayName)"; Email = "$($__g.mail)"; Kind = $kind
  Team = (@($__g.resourceProvisioningOptions) -contains 'Team'); Dynamic = (@($__g.groupTypes) -contains 'DynamicMembership')
  Rule = "$($__g.membershipRule)"; Synced = [bool]$__g.onPremisesSyncEnabled; Privacy = "$($__g.visibility)"; Created = "$($__g.createdDateTime)"
  Description = "$($__g.description)"; People = @(@($__own | ForEach-Object {{ __M $_ 'Owner' }}) + @($__mem | ForEach-Object {{ __M $_ 'Member' }})) }}"""
    return s, f"Invoke-MgGraphRequest GET v1.0/groups/{gid}  # + owners, members"


def group_change(group, person, role, add, label=None):
    """Add or remove one person as a member or owner. Microsoft 365 and security groups change through Graph;
    distribution lists and mail-enabled security groups through Exchange (Graph can't change them).
    Returns (session, script, display)."""
    g_id, g_mail, kind = group["Id"], group.get("Email") or group["Name"], group.get("Kind")
    exch = kind in ("Distribution list", "Mail-enabled security")
    owner = role == "Owner"
    t = tag("dir_change", {"group": g_id, "person": person, "role": role, "add": add})
    if exch:
        if owner:
            op = "Add" if add else "Remove"
            s = t + f"Set-DistributionGroup -Identity {q(g_mail)} -ManagedBy @{{{op} = {q(person)}}} -BypassSecurityGroupManagerCheck -ErrorAction Stop"
            d = f"Set-DistributionGroup -Identity {g_mail} -ManagedBy @{{{op}='{person}'}} -BypassSecurityGroupManagerCheck"
        else:
            verb = "Add" if add else "Remove"
            extra = "" if add else " -Confirm:$false"
            s = t + f"{verb}-DistributionGroupMember -Identity {q(g_mail)} -Member {q(person)} -BypassSecurityGroupManagerCheck{extra} -ErrorAction Stop"
            d = f"{verb}-DistributionGroupMember -Identity {g_mail} -Member {person}"
        return "exo", s, d
    link = "owners" if owner else "members"
    if add:
        s = t + (f"$__u = Get-XdUser {q(person)}\n"
                 f"Invoke-XdGraph POST 'v1.0/groups/{g_id}/{link}/$ref' @{{ '@odata.id' = \"https://graph.microsoft.com/v1.0/directoryObjects/$($__u.id)\" }} | Out-Null")
        d = f"Invoke-MgGraphRequest POST v1.0/groups/<{g_mail}>/{link}/$ref  {person}"
    else:
        pid = person if not person or "@" not in person else None
        if pid:
            s = t + f"Invoke-XdGraph DELETE 'v1.0/groups/{g_id}/{link}/{pid}/$ref' | Out-Null"
        else:
            s = t + (f"$__u = Get-XdUser {q(person)}\n"
                     f"Invoke-XdGraph DELETE \"v1.0/groups/{g_id}/{link}/$($__u.id)/`$ref\" | Out-Null")
        d = f"Invoke-MgGraphRequest DELETE v1.0/groups/<{g_mail}>/{link}/<{label or person}>/$ref"
    return "graph", s, d
