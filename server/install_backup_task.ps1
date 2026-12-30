param(
  [string]$TaskName = 'FruitGameMySqlBackup',
  [string]$DailyAt = '02:00'
)

$ErrorActionPreference = 'Stop'
$backupScript = Join-Path $PSScriptRoot 'backup_mysql.ps1'
if (-not (Test-Path -LiteralPath $backupScript)) { throw "Missing $backupScript" }
$powerShell = Join-Path $PSHOME 'powershell.exe'
$action = New-ScheduledTaskAction -Execute $powerShell -Argument "-NoProfile -ExecutionPolicy Bypass -File `"$backupScript`""
$trigger = New-ScheduledTaskTrigger -Daily -At ([DateTime]::Parse($DailyAt))
$principal = New-ScheduledTaskPrincipal -UserId ([System.Security.Principal.WindowsIdentity]::GetCurrent().Name) -LogonType Interactive -RunLevel Limited
$settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries
Register-ScheduledTask -TaskName $TaskName -Action $action -Trigger $trigger -Principal $principal -Settings $settings -Description 'Daily MySQL backup for Fruit Game' -Force | Out-Null
Write-Output "Scheduled daily backup task '$TaskName' at $DailyAt for the current Windows user."
