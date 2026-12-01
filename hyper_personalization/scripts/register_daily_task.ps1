param([string]$At = "06:00", [string]$TaskName = "PEPITO-HP-Daily", [switch]$AssumeAppConsent, [string]$Simulate = "")
$ErrorActionPreference = "Stop"
$script = Join-Path $PSScriptRoot "daily.ps1"
$extra = if ($AssumeAppConsent) { " -AssumeAppConsent" } else { "" }
if ($Simulate) { $extra += " -Simulate $Simulate" }
$action = New-ScheduledTaskAction -Execute "powershell.exe" -Argument "-NoProfile -ExecutionPolicy Bypass -File `"$script`"$extra" -WorkingDirectory (Split-Path $PSScriptRoot -Parent)
$trigger = New-ScheduledTaskTrigger -Daily -At $At
$settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -ExecutionTimeLimit (New-TimeSpan -Hours 3) -MultipleInstances IgnoreNew
Register-ScheduledTask -TaskName $TaskName -Action $action -Trigger $trigger -Settings $settings -Description "Run harian mesin hyper-personalization PEPITO" -Force | Out-Null
Get-ScheduledTask -TaskName $TaskName | Select-Object TaskName, State
Write-Host "Terdaftar: $TaskName setiap hari pukul $At. Uji sekarang: Start-ScheduledTask -TaskName $TaskName"
