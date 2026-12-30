param(
  [string]$OutputDirectory = (Join-Path $PSScriptRoot 'backups'),
  [int]$KeepDays = 14
)

$ErrorActionPreference = 'Stop'
$envPath = Join-Path $PSScriptRoot '.env'
if (-not (Test-Path -LiteralPath $envPath)) { throw "Missing $envPath" }

$config = @{}
foreach ($line in Get-Content -LiteralPath $envPath) {
  if ($line -match '^\s*([A-Z0-9_]+)=(.*)$') {
    $value = $Matches[2].Trim()
    if (($value.StartsWith('"') -and $value.EndsWith('"')) -or ($value.StartsWith("'") -and $value.EndsWith("'"))) {
      $value = $value.Substring(1, $value.Length - 2)
    }
    $config[$Matches[1]] = $value
  }
}
foreach ($key in @('DB_HOST','DB_PORT','DB_NAME','DB_USER','DB_PASSWORD')) {
  if (-not $config[$key]) { throw "Missing $key in server/.env" }
}

New-Item -ItemType Directory -Force -Path $OutputDirectory | Out-Null
$stamp = Get-Date -Format 'yyyyMMdd-HHmmss'
$dbHost = $config['DB_HOST']
$dbPort = $config['DB_PORT']
$dbName = $config['DB_NAME']
$dbUser = $config['DB_USER']
$outputFile = Join-Path $OutputDirectory ("{0}-{1}.sql" -f $dbName, $stamp)
$env:MYSQL_PWD = $config['DB_PASSWORD']
try {
  & mysqldump "--host=$dbHost" "--port=$dbPort" "--user=$dbUser" --single-transaction --routines --triggers --hex-blob --default-character-set=utf8mb4 $dbName "--result-file=$outputFile"
  if ($LASTEXITCODE -ne 0) { throw "mysqldump failed with exit code $LASTEXITCODE" }
}
finally {
  Remove-Item Env:\MYSQL_PWD -ErrorAction SilentlyContinue
}

Get-ChildItem -LiteralPath $OutputDirectory -Filter "$dbName-*.sql" -File |
  Where-Object { $_.LastWriteTime -lt (Get-Date).AddDays(-$KeepDays) } |
  Remove-Item -Force

Write-Output "Database backup created: $outputFile"
