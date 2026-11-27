param(
    [string]$Target = "",
    [switch]$Start
)
$ErrorActionPreference = "Stop"
$project = Split-Path $PSScriptRoot -Parent
$repoRoot = (git -C $project rev-parse --show-toplevel).Trim()
$folder = Split-Path $project -Leaf
if (-not $Target) { $Target = Join-Path (Split-Path $repoRoot -Parent) "AI-Agent-UI" }
$url = (git -C $repoRoot remote get-url origin).Trim()

if (Test-Path (Join-Path $Target ".git")) {
    Write-Host "Salinan server sudah ada di $Target" -ForegroundColor Yellow
} else {
    git clone --quiet --branch main $url $Target
    if ($LASTEXITCODE -ne 0) { throw "git clone gagal" }
    Write-Host "Salinan server dibuat di $Target" -ForegroundColor Green
}

$serverProject = Join-Path $Target $folder
$state = Join-Path $project "outputs\shadow"
$serverState = Join-Path $serverProject "outputs\shadow"
if ((Test-Path $state) -and -not (Test-Path $serverState)) {
    New-Item -ItemType Directory -Force (Split-Path $serverState -Parent) | Out-Null
    Copy-Item -Recurse $state $serverState
    Write-Host "State mesin shadow disalin ke salinan server." -ForegroundColor Green
}

Write-Host "`nJalankan UI bersama dari salinan server:" -ForegroundColor Cyan
Write-Host "  & `"$serverProject\scripts\ui_lan.ps1`""
Write-Host "Bekerja dan commit tetap di salinan development: $project`n"

if ($Start) { & (Join-Path $serverProject "scripts\ui_lan.ps1") }
