<#
Downloads the three World Bank WITS concordance tables that match HS codes to
broad economic categories (BEC), and combines them into BEC_Concordance.csv.
The trade report needs that file for its Import use page.

  HS 2012  used for imports in 2015 and 2016
  HS 2017  used for imports from 2017 to 2021
  HS 2022  used for imports from 2022

Source: World Bank, World Integrated Trade Solution (WITS),
https://wits.worldbank.org/product_concordance.html
The tables are not in this repository because WITS gives no licence for them.
Check the World Bank's terms before you share the file this script makes.
#>
param(
    [string]$OutFile = (Join-Path $PSScriptRoot 'Imports\SampleData\BEC_Concordance.csv'),
    [string]$Site = 'https://wits.worldbank.org/data/public/concordance'
)
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
[Net.ServicePointManager]::SecurityProtocol = [Net.ServicePointManager]::SecurityProtocol -bor [Net.SecurityProtocolType]::Tls12

$temp = Join-Path ([IO.Path]::GetTempPath()) ('wits_' + [guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path $temp | Out-Null
try {
    $lines = New-Object Collections.Generic.List[string]
    $lines.Add('HSVersion,HS6,BEC,BECDescription')
    foreach ($t in @(@('HS2012', 'H4'), @('HS2017', 'H5'), @('HS2022', 'H6'))) {
        $zip = Join-Path $temp "$($t[1]).zip"
        $dir = Join-Path $temp $t[1]
        Invoke-WebRequest -Uri "$Site/Concordance_$($t[1])_to_BE.zip" -OutFile $zip -UseBasicParsing
        Expand-Archive -LiteralPath $zip -DestinationPath $dir
        $csv = @(Get-ChildItem -LiteralPath $dir -Recurse -File | Where-Object { $_.Extension -eq '.csv' })
        if ($csv.Count -ne 1) { throw "Expected one CSV file in the $($t[0]) download and found $($csv.Count)." }
        # Columns: HS code, HS description, BEC code, BEC description
        $n = 0
        foreach ($row in Import-Csv -LiteralPath $csv[0].FullName) {
            $v = @($row.PSObject.Properties | ForEach-Object { "$($_.Value)".Trim() })
            if ($v.Count -lt 4 -or $v[0] -notmatch '^\d{5,6}$' -or $v[2] -notmatch '^\d{1,3}$') {
                throw "The $($t[0]) table is not in the expected layout. WITS may have changed it."
            }
            $text = $v[3]
            if ($text -match '[",]') { $text = '"' + $text.Replace('"', '""') + '"' }
            $lines.Add(('{0},{1},{2},{3}' -f $t[0], $v[0].PadLeft(6, '0'), $v[2], $text))
            $n++
        }
        if ($n -lt 5000) { throw "The $($t[0]) table has only $n rows. It should have more than 5,000." }
        Write-Host ("  {0}: {1:N0} codes" -f $t[0], $n)
    }
    [IO.File]::WriteAllLines($OutFile, $lines, (New-Object Text.UTF8Encoding $false))
    Write-Host ("Done. {0:N0} codes saved to {1}" -f ($lines.Count - 1), $OutFile)
}
finally { Remove-Item -LiteralPath $temp -Recurse -Force }
