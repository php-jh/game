$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
$logDirectory = Join-Path $root 'logs'
New-Item -ItemType Directory -Force -Path $logDirectory | Out-Null

function Test-LocalService {
  param([string]$Url)
  try {
    $response = Invoke-WebRequest -Uri $Url -TimeoutSec 2 -UseBasicParsing
    return $response.StatusCode -eq 200
  } catch {
    return $false
  }
}

function Start-LocalService {
  param([string]$WorkingDirectory, [string]$Command, [string]$LogFile)
  $logPath = Join-Path $logDirectory $LogFile
  $shellCommand = "$Command > `"$logPath`" 2>&1"
  Start-Process -FilePath $env:ComSpec -ArgumentList @('/c', $shellCommand) -WorkingDirectory $WorkingDirectory -WindowStyle Hidden | Out-Null
}

if (-not (Test-LocalService 'http://127.0.0.1:8080/health')) {
  Start-LocalService (Join-Path $root 'server') 'conda run -n fruit-game python app.py' 'api.log'
}
if (-not (Test-LocalService 'http://127.0.0.1:5173/')) {
  Start-LocalService $root 'npm run dev -- --host 127.0.0.1' 'game-web.log'
}
if (-not (Test-LocalService 'http://127.0.0.1:5174/')) {
  Start-LocalService (Join-Path $root 'admin') 'npm run dev -- --host 127.0.0.1' 'admin-web.log'
}

$checks = @(
  @{ Name = 'Flask API'; Url = 'http://127.0.0.1:8080/health' },
  @{ Name = 'Game'; Url = 'http://127.0.0.1:5173/' },
  @{ Name = 'Admin'; Url = 'http://127.0.0.1:5174/' }
)
$deadline = (Get-Date).AddSeconds(35)
do {
  $ready = $true
  foreach ($check in $checks) {
    if (-not (Test-LocalService $check.Url)) { $ready = $false }
  }
  if ($ready) { break }
  Start-Sleep -Seconds 1
} while ((Get-Date) -lt $deadline)

foreach ($check in $checks) {
  if (Test-LocalService $check.Url) {
    Write-Host "$($check.Name) ready at $($check.Url)"
  } else {
    Write-Error "$($check.Name) did not start. Check its log in $logDirectory"
  }
}
if (-not $ready) { exit 1 }

Start-Process 'http://localhost:5173/'
Start-Process 'http://localhost:5174/'
