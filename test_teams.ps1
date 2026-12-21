# Timing test for Teams Admin Center > All teams (1.6.x).
# Run it in the Workbench: Console, pick the Entra session, sign in to Entra ID first, then type:
#   . 'C:\Projects\Exchange Admin Workbench\tools\test_teams.ps1'
# Each step prints as soon as it finishes, so if one hangs, the last line shows where.
# Read-only: it only reads groups, members, owners and team settings.

function Say([string]$t) { [Console]::Out.WriteLine("[test] $t"); [Console]::Out.Flush() }
$sw = [Diagnostics.Stopwatch]::StartNew()
function Lap { $s = '{0:n1}s' -f $sw.Elapsed.TotalSeconds; $sw.Restart(); $s }

Say "PowerShell $($PSVersionTable.PSVersion), Microsoft.Graph.Authentication $((Get-Module Microsoft.Graph.Authentication).Version)"

Say "1. Finding teams..."
$r = Invoke-MgGraphRequest GET "v1.0/groups?`$filter=resourceProvisioningOptions/Any(x:x eq 'Team')&`$select=id,displayName,mail,visibility,createdDateTime,description&`$top=999" -OutputType PSObject
$teams = @($r.value)
Say "1. Found $($teams.Count) teams in $(Lap) (more pages: $([bool]$r.'@odata.nextLink'))"

$req = foreach ($g in $teams) {
  @{ id = "m$($g.id)"; method = 'GET'; url = "/groups/$($g.id)/members?`$select=id,userType&`$top=999" }
  @{ id = "o$($g.id)"; method = 'GET'; url = "/groups/$($g.id)/owners?`$select=id&`$top=999" }
  @{ id = "t$($g.id)"; method = 'GET'; url = "/teams/$($g.id)?`$select=isArchived" } }
$req = @($req)
Say "2. Reading owners, members and archive state: $($req.Count) requests in batches of 20"
$out = @{}
for ($i = 0; $i -lt $req.Count; $i += 20) {
  $chunk = @($req[$i..([Math]::Min($i + 19, $req.Count - 1))])
  $body = @{ requests = $chunk } | ConvertTo-Json -Depth 8 -Compress
  $b = Invoke-MgGraphRequest POST 'v1.0/$batch' -Body $body -ContentType 'application/json' -OutputType PSObject
  $codes = @($b.responses | ForEach-Object { $_.status }) | Group-Object | ForEach-Object { "$($_.Name) x$($_.Count)" }
  foreach ($x in @($b.responses)) { $out["$($x.id)"] = $x }
  Say ("2. Batch {0}-{1}: {2}  (status {3})" -f ($i + 1), ($i + $chunk.Count), (Lap), ($codes -join ', '))
}

Say "3. Putting the list together..."
$rows = foreach ($g in $teams) {
  $m = $out["m$($g.id)"]; $o = $out["o$($g.id)"]
  [pscustomobject]@{ Team = "$($g.displayName)"; Owners = @($o.body.value).Count; Members = @($m.body.value).Count
    Guests = @($m.body.value | Where-Object { "$($_.userType)" -eq 'Guest' }).Count
    Archived = [bool]$out["t$($g.id)"].body.isArchived } }
$rows = @($rows)
Say "3. Built $($rows.Count) rows in $(Lap)"

Say "4. Converting to JSON (what the Workbench sends back)..."
$json = ConvertTo-Json -InputObject @{ data = $rows } -Depth 8 -Compress
Say "4. JSON is $($json.Length) characters, took $(Lap)"

Say "5. Making the text view..."
$txt = ($rows | Format-List | Out-String -Width 200)
Say "5. Text is $($txt.Length) characters, took $(Lap)"

$big = $rows | Sort-Object Members -Descending | Select-Object -First 3
Say ("Largest teams: " + (($big | ForEach-Object { "$($_.Team) ($($_.Members))" }) -join '; '))
Say "Done. Copy everything from [test] PowerShell... to here and send it to Claude."
