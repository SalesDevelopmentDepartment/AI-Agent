param(
    [ValidateSet("proyeksi", "suite", "semua")]
    [string]$Mode = "proyeksi",
    [string[]]$Scenario = @(),
    [string]$Start = "",
    [string]$Until = "",
    [int]$Parallel = 3,
    [switch]$NoPull,
    [switch]$NoPush
)
$ErrorActionPreference = "Stop"
Set-Location (Split-Path $PSScriptRoot -Parent)
if ($Mode -eq "semua") {
    $code = 0
    foreach ($m in "suite", "proyeksi") {
        $args2 = @{ Mode = $m; Parallel = $Parallel; NoPull = ($NoPull -or $m -eq "proyeksi"); NoPush = $NoPush }
        if ($Scenario.Count) { $args2.Scenario = $Scenario }
        Write-Host "=== Mode $m ===" -ForegroundColor Cyan
        & $PSCommandPath @args2
        if ($LASTEXITCODE -ne 0) { $code = 1; Write-Host "Mode $m selesai dengan skenario gagal" -ForegroundColor Red }
    }
    exit $code
}
if (-not (Get-Command uv -ErrorAction SilentlyContinue)) { throw "uv belum terpasang. Jalankan: winget install astral-sh.uv" }
foreach ($name in "HP_PG_HOST", "HP_PG_DB", "HP_PG_USER", "HP_PG_PASS") {
    if ([string]::IsNullOrEmpty([Environment]::GetEnvironmentVariable($name))) { throw "Environment variable $name belum di-set." }
}

if (-not $NoPull) {
    $branch = (git rev-parse --abbrev-ref HEAD).Trim()
    $dirty = git status --porcelain --untracked-files=no
    if ($branch -ne "main" -or $dirty) { throw "Repo harus di branch main tanpa perubahan lokal (branch $branch)." }
    git pull --ff-only --quiet
    if ($LASTEXITCODE -ne 0) { throw "git pull gagal" }
}
uv sync --quiet
if ($LASTEXITCODE -ne 0) { throw "uv sync gagal" }

Remove-Item Env:HP_HMAC_SECRET -ErrorAction SilentlyContinue
$env:UV_LINK_MODE = "copy"

$Scenario = @($Scenario | ForEach-Object { $_ -split "," } | ForEach-Object { $_.Trim() } | Where-Object { $_ })
$cfg = Get-Content "config\simulation.json" -Raw | ConvertFrom-Json
if ($Mode -eq "suite") {
    $suite = $cfg.suite
    if (-not $Start) { $Start = $suite.start }
    if (-not $Until) { $Until = $suite.end }
    $names = @($suite.scenarios)
    $folders = @("--state-root", $suite.state_root, "--out", $suite.out)
    $common = @("run", "--no-sync", "hp", "sim-world-replay", "--source", "pg", "--assume-app-consent",
                "--start", $Start, "--end", $Until, "--every-days", "$($suite.every_days)",
                "--data-cache", $suite.data_cache) + $folders
    $doPush = $false
} else {
    if (-not $Start) { $Start = "2026-12-02" }
    if (-not $Until) { $Until = "2027-06-30" }
    $names = if ($cfg.projection_scenarios) { @($cfg.projection_scenarios) } else { @($cfg.scenarios.PSObject.Properties.Name) }
    $common = @("run", "--no-sync", "hp", "sim-world-replay", "--source", "pg", "--assume-app-consent",
                "--start", $Start, "--end", $Until, "--project-until", $Until, "--every-days", "7")
    $doPush = -not $NoPush
}
if (-not $Scenario.Count) {
    $i = 0
    $Scenario = @($names | ForEach-Object { [pscustomobject]@{ Name = $_; Weight = [double]$cfg.scenarios.$_.adoption_factor; Index = $i++ } } |
        Sort-Object @{ Expression = "Weight"; Descending = $true }, @{ Expression = "Index"; Descending = $false } |
        ForEach-Object { $_.Name })
}
$logs = "outputs\ops\sim_world_$($Mode)_$(Get-Date -Format yyyyMMdd_HHmm)"
New-Item -ItemType Directory -Force $logs | Out-Null

Write-Host "Mode $Mode, $($Scenario.Count) skenario, $Start s.d. $Until. Menyiapkan data dari PostgreSQL..." -ForegroundColor Cyan
& uv @common --prepare-only *> "$logs\00_data.log"
if ($LASTEXITCODE -ne 0) { throw "Persiapan data gagal, lihat $logs\00_data.log" }

$ok = @()
$failed = @()
$waiting = New-Object System.Collections.Queue
foreach ($n in $Scenario) { $waiting.Enqueue($n) }
$running = @{}
while ($waiting.Count -or $running.Count) {
    while ($waiting.Count -and $running.Count -lt $Parallel) {
        $n = $waiting.Dequeue()
        Write-Host "Mulai skenario $n $(Get-Date -Format HH:mm)" -ForegroundColor Cyan
        $running[$n] = Start-Process uv -ArgumentList ($common + @("--scenario", $n, "--reuse-data")) -NoNewWindow -PassThru `
            -RedirectStandardOutput "$logs\$n.log" -RedirectStandardError "$logs\$n.err.log"
        $null = $running[$n].Handle
    }
    Start-Sleep -Seconds 15
    foreach ($n in @($running.Keys)) {
        $p = $running[$n]
        if (-not $p.HasExited) { continue }
        $p.WaitForExit()
        if ($p.ExitCode -eq 0) { $ok += $n; Write-Host "Selesai $n $(Get-Date -Format HH:mm)" -ForegroundColor Green }
        else { $failed += $n; Write-Host "Gagal $n (exit $($p.ExitCode)), lihat $logs\$n.err.log" -ForegroundColor Red }
        $running.Remove($n)
    }
}

if ($Mode -eq "suite") {
    $report = @("run", "--no-sync", "hp", "sim-suite-report", "--start", $Start, "--end", $Until,
                "--every-days", "$($suite.every_days)", "--suite-out", $suite.report) + $folders
    foreach ($n in $Scenario) { $report += @("--scenario", $n) }
    foreach ($n in $failed) { $report += @("--failed", $n) }
    & uv @report *> "$logs\99_laporan.log"
    if ($LASTEXITCODE -ne 0) { Write-Host "Laporan verifikasi gagal disusun, lihat $logs\99_laporan.log" -ForegroundColor Red }
    else { Write-Host "Laporan verifikasi: $($suite.report)\management__sim_suite.md" -ForegroundColor Green }
}
if ($ok.Count -and $doPush) {
    $push = @("run", "--no-sync", "hp", "sim-world-push")
    foreach ($n in $ok) { $push += @("--scenario", $n) }
    & uv @push
    if ($LASTEXITCODE -ne 0) { throw "Kirim hasil ke PostgreSQL gagal" }
    Write-Host "Hasil dikirim ke PostgreSQL: $($ok -join ', ')" -ForegroundColor Green
}
if ($failed.Count) { Write-Host "Skenario gagal: $($failed -join ', ')" -ForegroundColor Red; exit 1 }
