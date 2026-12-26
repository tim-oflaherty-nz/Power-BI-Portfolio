<#
Downloads the Electricity Authority (EMI) files used by the Electricity Power BI project.

  Prices      final energy prices by node and trading period
  Generation  generation by plant and trading period
  Reference   latest network supply points table (node locations)

Safe to run again: files already downloaded at the right size are skipped,
so a later run only fetches what is new or changed.

Source: Electricity Authority, https://www.emi.ea.govt.nz, CC BY 4.0.
The access key below is the public one the Authority prints on its
"How to access our downloadable datasets" page. It is not a secret.
#>
param(
    [int]$FromYear = 2020,
    [string]$OutDir = (Join-Path $PSScriptRoot 'Data'),
    [string]$Container = 'https://emidatasets.blob.core.windows.net/publicdata'
)
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
[Net.ServicePointManager]::SecurityProtocol = [Net.ServicePointManager]::SecurityProtocol -bor [Net.SecurityProtocolType]::Tls12
$Sas = 'sv=2021-10-04&si=publicdata&sr=c&sig=f034UWz1xmMbk89jd76zY0M%2BwycFDhhumejUrjqlfIw%3D'
$Root = 'Datasets/Wholesale/'

function Get-BlobList([string]$Prefix) {
    $marker = ''
    do {
        $url = "$Container`?restype=container&comp=list&prefix=$([uri]::EscapeDataString($Prefix))&$Sas"
        if ($marker) { $url += "&marker=$([uri]::EscapeDataString($marker))" }
        $wc = New-Object Net.WebClient
        $wc.Encoding = [Text.Encoding]::UTF8
        $text = $wc.DownloadString($url)
        [xml]$x = $text.Substring($text.IndexOf('<'))
        foreach ($b in $x.SelectNodes('//Blob')) {
            $n = $b.SelectSingleNode('Name').InnerText
            [pscustomobject]@{
                Path = $n
                Name = $n.Split('/')[-1]
                Size = [long]$b.SelectSingleNode('Properties/Content-Length').InnerText
            }
        }
        $m = $x.SelectSingleNode('//NextMarker')
        $marker = if ($m) { $m.InnerText } else { '' }
    } while ($marker)
}

function Save-Blobs($Blobs, [string]$Folder) {
    New-Item -ItemType Directory -Force -Path $Folder | Out-Null
    $all = @($Blobs); $i = 0; $new = 0
    foreach ($b in $all) {
        $i++
        $dest = Join-Path $Folder $b.Name
        if ((Test-Path -LiteralPath $dest) -and (Get-Item -LiteralPath $dest).Length -eq $b.Size) { continue }
        Write-Host ("  {0} of {1}  {2}" -f $i, $all.Count, $b.Name)
        $part = "$dest.part"
        $safe = ($b.Path.Split('/') | ForEach-Object { [uri]::EscapeDataString($_) }) -join '/'
        for ($try = 1; ; $try++) {
            try {
                (New-Object Net.WebClient).DownloadFile("$Container/$safe`?$Sas", $part)
                if ((Get-Item -LiteralPath $part).Length -ne $b.Size) { throw 'size does not match' }
                break
            } catch {
                if ($try -ge 3) { throw "Could not download $($b.Name): $_" }
                Start-Sleep -Seconds (2 * $try)
            }
        }
        Move-Item -LiteralPath $part -Destination $dest -Force
        $new++
    }
    Write-Host ("  {0} files in place, {1} downloaded this run" -f $all.Count, $new)
}

# ---- Prices: a complete monthly file where there is one, otherwise the daily files ----
Write-Host 'Prices'
$list = @(Get-BlobList ($Root + 'DispatchAndPricing/FinalEnergyPrices/'))
$monthly = @($list | Where-Object { $_.Name -match '^(\d{4})\d{2}_FinalEnergyPrices\.csv$' -and [int]$Matches[1] -ge $FromYear })
$have = @($monthly | ForEach-Object { $_.Name.Substring(0, 6) })
$daily = @($list | Where-Object {
    $_.Name -match '^(\d{4})\d{4}_FinalEnergyPrices\.csv$' -and [int]$Matches[1] -ge $FromYear -and
    $have -notcontains $_.Name.Substring(0, 6) } | Sort-Object Name -Unique)
# The Authority marks a few monthly files as incomplete. Take one only when that month has no complete file.
# The report keeps the daily file for any date that is in both.
$partial = @($list | Where-Object { $_.Name -match '^(\d{4})\d{2}_FinalEnergyPrices_incomplete\.csv$' -and
    [int]$Matches[1] -ge $FromYear -and $have -notcontains $_.Name.Substring(0, 6) })
$prices = @($monthly | Sort-Object Name) + $daily + $partial
if ($prices.Count -eq 0) { throw 'No price files found. The Authority may have moved the folder.' }
Save-Blobs $prices (Join-Path $OutDir 'Prices')
# A month can go from daily files to one monthly file. Set the old daily files aside so rows are not counted twice.
$keep = @($prices | ForEach-Object { $_.Name })
# Keep a daily file until its month has a complete file, because the Authority removes daily files after about a year.
$old = @(Get-ChildItem (Join-Path $OutDir 'Prices') -Filter '*.csv' | Where-Object {
    $keep -notcontains $_.Name -and $have -contains $_.Name.Substring(0, 6) })
if ($old.Count) {
    $aside = Join-Path $OutDir 'Superseded'
    New-Item -ItemType Directory -Force -Path $aside | Out-Null
    $old | Move-Item -Destination $aside -Force
    Write-Host "  $($old.Count) superseded files moved to $aside"
}

# ---- Generation ----
Write-Host 'Generation'
$gen = @(Get-BlobList ($Root + 'Generation/Generation_MD/') |
    Where-Object { $_.Name -match '^(\d{4})\d{2}_Generation_MD\.csv$' -and [int]$Matches[1] -ge $FromYear } | Sort-Object Name)
if ($gen.Count -eq 0) { throw 'No generation files found. The Authority may have moved the folder.' }
Save-Blobs $gen (Join-Path $OutDir 'Generation')

# ---- Reference ----
Write-Host 'Reference'
$nsp = @(Get-BlobList ($Root + 'MappingsAndGeospatial/NetworkSupplyPointsTable/') |
    Where-Object { $_.Name -match '^\d{8}_NetworkSupplyPointsTable\.csv$' } | Sort-Object Name | Select-Object -Last 1)
if ($nsp.Count -eq 0) { throw 'No network supply points table found.' }
Save-Blobs $nsp (Join-Path $OutDir 'Reference')

# ---- Gaps ----
$gaps = @()
$last = ($prices | ForEach-Object { $_.Name.Substring(0, 6) } | Sort-Object | Select-Object -Last 1)
$d = Get-Date -Year $FromYear -Month 1 -Day 1
while ($d.ToString('yyyyMM') -le $last) {
    $ym = $d.ToString('yyyyMM')
    if ($have -notcontains $ym) {
        $days = @(Get-ChildItem (Join-Path $OutDir 'Prices') -Filter "$ym*.csv" |
            Where-Object { $_.Name -match '^\d{8}_FinalEnergyPrices\.csv$' } | ForEach-Object { $_.Name.Substring(0, 8) })
        foreach ($p in @($partial | Where-Object { $_.Name.StartsWith($ym) })) {
            $seen = @{}
            foreach ($line in [IO.File]::ReadLines((Join-Path (Join-Path $OutDir 'Prices') $p.Name))) {
                if ($line -match '^(\d{4})-(\d\d)-(\d\d),') { $seen[$Matches[1] + $Matches[2] + $Matches[3]] = 1 }
            }
            $days += @($seen.Keys)
        }
        $n = @($days | Sort-Object -Unique).Count
        $need = [DateTime]::DaysInMonth($d.Year, $d.Month)
        if ($n -lt $need) { $gaps += "prices $ym has $n of $need days" }
    }
    if (@($gen | Where-Object { $_.Name.StartsWith($ym) }).Count -eq 0) { $gaps += "generation $ym is missing" }
    $d = $d.AddMonths(1)
}
$mb = (Get-ChildItem $OutDir -Recurse -File | Measure-Object Length -Sum).Sum / 1MB
Write-Host ("`nDone. {0:N0} MB in {1}" -f $mb, $OutDir)
if ($gaps.Count) { Write-Host 'Gaps to note (the current month is normally part-complete):'; $gaps | ForEach-Object { Write-Host "  $_" } }
else { Write-Host 'No gaps found.' }
