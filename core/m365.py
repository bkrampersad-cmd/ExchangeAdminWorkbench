"""Microsoft 365 beyond Exchange: Entra ID (Microsoft Graph) and SharePoint / OneDrive.

Each service runs in its own hidden PowerShell process (Engine.graph, Engine.spo),
so module versions never clash: Microsoft.Graph and ExchangeOnlineManagement ship
different copies of the MSAL library, and loading both in one process is a known
cause of "Could not load file or assembly" errors.

Entra uses only the small Microsoft.Graph.Authentication module and calls the Graph
REST API with Invoke-MgGraphRequest, so the console shows the exact call
(method + URL + body) and nothing depends on the 40-module Graph SDK.

SharePoint uses the SharePoint Online Management Shell
(Microsoft.Online.SharePoint.PowerShell), which only loads in Windows PowerShell
5.1, so that session always starts powershell.exe.
"""

import re

from .exo import q

GRAPH_MODULE = "Microsoft.Graph.Authentication"
SPO_MODULE = "Microsoft.Online.SharePoint.PowerShell"

# Delegated permissions the Entra tools use. The first sign-in asks to consent to them
# (a Global Administrator may need to approve the "Microsoft Graph Command Line Tools" app once).
GRAPH_SCOPES = ["User.ReadWrite.All", "Group.ReadWrite.All", "Directory.ReadWrite.All",
                "UserAuthenticationMethod.ReadWrite.All", "AuditLog.Read.All", "Organization.Read.All",
                "RoleManagement.Read.Directory", "Reports.Read.All", "ServiceHealth.Read.All",
                # 1.6.0: Teams Admin Center (teams, members, channels, archive, create) and M365 Admin Center (domains)
                "Team.ReadBasic.All", "TeamMember.ReadWrite.All", "Channel.ReadBasic.All", "TeamSettings.ReadWrite.All",
                "Team.Create", "Domain.Read.All"]


def module_check_script(name):
    return (f"$m = Get-Module -ListAvailable {name} | Sort-Object Version -Descending | Select-Object -First 1\n"
            "[pscustomobject]@{ Installed = [bool]$m; Version = $(if ($m) { \"$($m.Version)\" } else { '' }) }",
            f"Get-Module -ListAvailable {name}")


def module_install_script(name):
    s = ("[Net.ServicePointManager]::SecurityProtocol = [Net.ServicePointManager]::SecurityProtocol -bor [Net.SecurityProtocolType]::Tls12\n"
         "if (Get-Command Install-PSResource -ErrorAction SilentlyContinue) {\n"
         f"  Install-PSResource -Name {name} -Scope CurrentUser -TrustRepository -ErrorAction Stop\n"
         "} else {\n"
         "  if (-not (Get-PackageProvider -ListAvailable NuGet -ErrorAction SilentlyContinue)) { Install-PackageProvider -Name NuGet -MinimumVersion 2.8.5.201 -Scope CurrentUser -Force | Out-Null }\n"
         f"  Install-Module {name} -Scope CurrentUser -Force -AllowClobber -Repository PSGallery -ErrorAction Stop\n"
         "}\n"
         f"(Get-Module -ListAvailable {name} | Sort-Object Version -Descending | Select-Object -First 1).Version.ToString()")
    return s, f"Install-Module {name} -Scope CurrentUser"


# ---------------------------------------------------------------------------
# Entra ID (Microsoft Graph)
# ---------------------------------------------------------------------------

GRAPH_PRELUDE = r"""
function Invoke-XdGraph {
  param([string]$Method = 'GET', [string]$Uri, $Body)
  $p = @{ Method = $Method; Uri = $Uri; OutputType = 'PSObject'; ErrorAction = 'Stop' }
  if ($null -ne $Body) { $p.Body = ($Body | ConvertTo-Json -Depth 8 -Compress); $p.ContentType = 'application/json' }
  Invoke-MgGraphRequest @p
}
function Get-XdGraphAll {
  param([string]$Uri, [hashtable]$Headers)
  $p = @{ Method = 'GET'; Uri = $Uri; OutputType = 'PSObject'; ErrorAction = 'Stop' }
  if ($Headers) { $p.Headers = $Headers }
  $r = Invoke-MgGraphRequest @p
  if ($r.PSObject.Properties.Name -contains 'value') { $r.value } else { $r }
  $n = @($r.value).Count
  while ($r.'@odata.nextLink') {
    if (Get-Command Send-XdProgress -ErrorAction SilentlyContinue) { Send-XdProgress $n 0 "Loaded $n so far" }
    $p.Uri = $r.'@odata.nextLink'; $r = Invoke-MgGraphRequest @p; $r.value; $n += @($r.value).Count }
}
function Get-XdUser {
  param([string]$Id, [string]$Select = 'id,displayName,userPrincipalName,mail,accountEnabled,usageLocation,assignedLicenses,onPremisesSyncEnabled')
  Invoke-XdGraph GET ("v1.0/users/{0}?`$select={1}" -f [uri]::EscapeDataString($Id), $Select)
}
function Get-XdSkus {
  $script:__XdSkus = @(Get-XdGraphAll 'v1.0/subscribedSkus')
  $script:__XdSkus
}
function Get-XdSkuName([string]$SkuId) {
  if (-not $script:__XdSkus) { Get-XdSkus | Out-Null }
  $s = $script:__XdSkus | Where-Object { "$($_.skuId)" -eq $SkuId } | Select-Object -First 1
  if ($s) { "$($s.skuPartNumber)" } else { $SkuId }
}
function Get-XdSkuId([string]$PartNumber) {
  if (-not $script:__XdSkus) { Get-XdSkus | Out-Null }
  $s = $script:__XdSkus | Where-Object { "$($_.skuPartNumber)" -eq $PartNumber -or "$($_.skuId)" -eq $PartNumber } | Select-Object -First 1
  if (-not $s) { throw "License '$PartNumber' isn't in this tenant. Checks > Licenses lists the ones you have." }
  "$($s.skuId)"
}
function Get-XdGroupId([string]$Name) {
  $n = $Name.Replace("'", "''")
  $g = @(Get-XdGraphAll ("v1.0/groups?`$filter=displayName eq '{0}' or mail eq '{0}'&`$select=id,displayName,mail,groupTypes,mailEnabled,securityEnabled" -f $n))
  if ($g.Count -eq 0) { throw "Group '$Name' not found." }
  if ($g.Count -gt 1) { throw "More than one group is called '$Name'. Use its email address." }
  $g[0]
}
function Get-XdTeam([string]$Name) {
  $n = $Name.Trim().Replace("'", "''")
  $g = @(Get-XdGraphAll ("v1.0/groups?`$filter=displayName eq '{0}' or mail eq '{0}'&`$select=id,displayName,mail,resourceProvisioningOptions" -f $n) |
         Where-Object { @($_.resourceProvisioningOptions) -contains 'Team' })
  if ($g.Count -eq 0) { throw "No team called '$Name'. Teams Admin Center > All teams lists them." }
  if ($g.Count -gt 1) { throw "More than one team is called '$Name'. Use its email address." }
  $g[0]
}
function Invoke-XdBatch([object[]]$Requests, [string]$What = 'Counting') {
  # Graph JSON batching: 20 requests per call. Returns @{ request id = response }.
  $out = @{}
  for ($i = 0; $i -lt $Requests.Count; $i += 20) {
    if (Get-Command Send-XdProgress -ErrorAction SilentlyContinue) { Send-XdProgress $i $Requests.Count $What }
    $chunk = @($Requests[$i..([Math]::Min($i + 19, $Requests.Count - 1))])
    $r = Invoke-XdGraph POST 'v1.0/$batch' @{ requests = $chunk }
    foreach ($x in @($r.responses)) { $out["$($x.id)"] = $x }
    if (Get-Command Send-XdProgress -ErrorAction SilentlyContinue) { Send-XdProgress ([Math]::Min($i + 20, $Requests.Count)) $Requests.Count $What }
  }
  $out
}
function Get-XdBatchCount($Response) {
  # members/owners from a batch response: a number, or '999+' when there are more pages
  if (-not $Response -or [int]$Response.status -ge 400) { return '' }
  $n = @($Response.body.value).Count
  if ($Response.body.'@odata.nextLink') { "$n+" } else { $n }
}
"""


def connect_graph_script(profile):
    auth = profile.get("auth", "interactive")
    lines = [f"Import-Module {GRAPH_MODULE} -ErrorAction Stop"]
    if auth == "certificate":
        lines.append(f"Connect-MgGraph -ClientId {q(profile.get('app_id'))} -TenantId {q(profile.get('tenant_id') or profile.get('organization'))} "
                     f"-CertificateThumbprint {q(profile.get('cert_thumbprint'))} -NoWelcome -ErrorAction Stop")
        disp = (f"Connect-MgGraph -ClientId {profile.get('app_id')} -TenantId {profile.get('tenant_id') or profile.get('organization')} "
                f"-CertificateThumbprint {profile.get('cert_thumbprint')} -NoWelcome")
    else:
        scopes = ",".join(q(s) for s in GRAPH_SCOPES)
        # The PowerShell process is hidden, so the Windows sign-in broker (WAM) has no window to attach to:
        # sign in through the browser instead, as for Exchange.
        if profile.get("sign_in", "browser") == "browser" or auth == "password":
            lines.append("if (Get-Command Set-MgGraphOption -ErrorAction SilentlyContinue) { try { Set-MgGraphOption -DisableLoginByWAM $true } catch {} }")
        tenant = profile.get("tenant_id")
        tpart = f" -TenantId {q(tenant)}" if tenant else ""
        lines.append(f"Connect-MgGraph -Scopes {scopes}{tpart} -NoWelcome -ContextScope Process -ErrorAction Stop")
        disp = f"Connect-MgGraph -Scopes {', '.join(GRAPH_SCOPES)}{(' -TenantId ' + tenant) if tenant else ''} -NoWelcome"
    lines.append(GRAPH_PRELUDE)
    lines.append("$__c = Get-MgContext\n$__o = try { (Invoke-XdGraph GET 'v1.0/organization?$select=id,displayName,verifiedDomains').value | Select-Object -First 1 } catch { $null }\n"
                 "[pscustomobject]@{ Account = \"$($__c.Account)\"; TenantId = \"$($__c.TenantId)\"; Scopes = (@($__c.Scopes) -join ' ')\n"
                 "  Org = \"$($__o.displayName)\"; InitialDomain = \"$(@($__o.verifiedDomains | Where-Object { $_.isInitial })[0].name)\" }")
    return "\n".join(lines), disp


def spo_admin_url(profile, initial_domain=None):
    """https://<tenant>-admin.sharepoint.com from the profile or the tenant's initial domain (contoso.onmicrosoft.com)."""
    url = (profile.get("spo_admin_url") or "").strip()
    if url:
        return url.rstrip("/")
    dom = initial_domain or profile.get("initial_domain") or ""
    m = re.match(r"^([a-z0-9-]+)\.onmicrosoft\.com$", dom.strip().lower())
    return f"https://{m.group(1)}-admin.sharepoint.com" if m else ""


def connect_spo_script(profile, url):
    auth = profile.get("auth", "interactive")
    lines = [f"Import-Module {SPO_MODULE} -DisableNameChecking -ErrorAction Stop"]
    if auth == "certificate":
        lines.append(f"Connect-SPOService -Url {q(url)} -ClientId {q(profile.get('app_id'))} -TenantId {q(profile.get('tenant_id'))} "
                     f"-CertificateThumbprint {q(profile.get('cert_thumbprint'))} -ErrorAction Stop")
        disp = (f"Connect-SPOService -Url {url} -ClientId {profile.get('app_id')} -TenantId {profile.get('tenant_id')} "
                f"-CertificateThumbprint {profile.get('cert_thumbprint')}")
    else:
        # Newer modules sign in through the system browser (MSAL); older ones show their own sign-in window.
        lines.append("$__p = @{ Url = " + q(url) + "; ErrorAction = 'Stop' }\n"
                     "$__c = Get-Command Connect-SPOService\n"
                     "if ($__c.Parameters.ContainsKey('UseSystemBrowser')) { $__p.UseSystemBrowser = $true }\n"
                     "elseif ($__c.Parameters.ContainsKey('ModernAuth')) { $__p.ModernAuth = $true; $__p.AuthenticationUrl = 'https://login.microsoftonline.com/organizations' }\n"
                     "Connect-SPOService @__p")
        disp = f"Connect-SPOService -Url {url} -UseSystemBrowser $true"
    lines.append("[pscustomobject]@{ Connected = $true; Url = " + q(url) +
                 "; Module = \"$((Get-Module " + SPO_MODULE + ").Version)\" }")
    return "\n".join(lines), disp


def initial_domain_script():
    return ("(Get-AcceptedDomain | Where-Object { $_.InitialDomain } | Select-Object -First 1).DomainName",
            "Get-AcceptedDomain | Where-Object InitialDomain")
