param(
    [string[]]$Scenario = @(),
    [string]$Start = "2026-12-02",
    [string]$Until = "2027-06-30",
    [int]$Parallel = 3,
    [switch]$NoPull,
    [switch]$NoPush
)
$ErrorActionPreference = "Stop"
Set-Location (Split-Path $PSScriptRoot -Parent)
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

if (-not $Scenario.Count) {
    $all = (Get-Content "config\simulation.json" -Raw | ConvertFrom-Json).scenarios.PSObject.Properties
    $i = 0
    $Scenario = @($all | ForEach-Object { [pscustomobject]@{ Name = $_.Name; Weight = [double]$_.Value.adoption_factor; Index = $i++ } } |
        Sort-Object @{ Expression = "Weight"; Descending = $true }, @{ Expression = "Index"; Descending = $false } |
        ForEach-Object { $_.Name })
}
$logs = "outputs\ops\sim_world_$(Get-Date -Format yyyyMMdd_HHmm)"
New-Item -ItemType Directory -Force $logs | Out-Null
$common = @("run", "--no-sync", "hp", "sim-world-replay", "--source", "pg", "--assume-app-consent",
            "--start", $Start, "--end", $Until, "--project-until", $Until, "--every-days", "7")

Write-Host "Menyiapkan data dari PostgreSQL..." -ForegroundColor Cyan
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

if ($ok.Count -and -not $NoPush) {
    $push = @("run", "--no-sync", "hp", "sim-world-push")
    foreach ($n in $ok) { $push += @("--scenario", $n) }
    & uv @push
    if ($LASTEXITCODE -ne 0) { throw "Kirim hasil ke PostgreSQL gagal" }
    Write-Host "Hasil dikirim ke PostgreSQL: $($ok -join ', ')" -ForegroundColor Green
}
if ($failed.Count) { Write-Host "Skenario gagal: $($failed -join ', ')" -ForegroundColor Red; exit 1 }
