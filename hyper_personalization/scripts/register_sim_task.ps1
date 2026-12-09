param(
    [string]$At = "19:00",
    [ValidateSet("proyeksi", "suite", "semua")]
    [string]$Mode = "suite",
    [string]$TaskName = "PEPITO-HP-Simulasi",
    [switch]$Daily,
    [int]$MaxHours = 16
)
$ErrorActionPreference = "Stop"
$root = Split-Path $PSScriptRoot -Parent
$script = Join-Path $PSScriptRoot "sim_world_server.ps1"
$wita = [TimeZoneInfo]::FindSystemTimeZoneById("Singapore Standard Time")
$nowWita = [TimeZoneInfo]::ConvertTime([DateTime]::Now, $wita)
$runWita = [DateTime]::ParseExact("$($nowWita.ToString('yyyy-MM-dd')) $At", "yyyy-MM-dd HH:mm", $null)
if ($runWita -le $nowWita) { $runWita = $runWita.AddDays(1) }
$runLocal = [TimeZoneInfo]::ConvertTime([DateTime]::SpecifyKind($runWita, [DateTimeKind]::Unspecified), $wita, [TimeZoneInfo]::Local)
New-Item -ItemType Directory -Force (Join-Path $root "outputs\ops") | Out-Null
$command = "& '$script' -Mode $Mode *> ('outputs\ops\sim_task_' + (Get-Date -Format yyyyMMdd_HHmm) + '.log')"
$action = New-ScheduledTaskAction -Execute "powershell.exe" -Argument "-NoProfile -ExecutionPolicy Bypass -Command `"$command`"" -WorkingDirectory $root
$trigger = if ($Daily) { New-ScheduledTaskTrigger -Daily -At $runLocal } else { New-ScheduledTaskTrigger -Once -At $runLocal }
$settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -ExecutionTimeLimit (New-TimeSpan -Hours $MaxHours) -MultipleInstances IgnoreNew
Register-ScheduledTask -TaskName $TaskName -Action $action -Trigger $trigger -Settings $settings -Description "Simulasi mesin hyper-personalization PEPITO, mode $Mode" -Force | Out-Null
Get-ScheduledTask -TaskName $TaskName | Select-Object TaskName, State
$when = if ($Daily) { "setiap hari" } else { "sekali" }
Write-Host "Terdaftar: $TaskName ($when) mode $Mode pukul $At WITA = $($runLocal.ToString('yyyy-MM-dd HH:mm')) waktu komputer ini." -ForegroundColor Green
Write-Host "Log: outputs\ops\sim_task_<waktu>.log. Batalkan: Unregister-ScheduledTask -TaskName $TaskName -Confirm:`$false"
Write-Host "Biarkan akun ini tetap login (layar boleh terkunci) agar tugas berjalan dengan environment variable HP_PG_*." -ForegroundColor Yellow
