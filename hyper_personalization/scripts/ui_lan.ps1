param(
    [int]$Port = 8765,
    [string[]]$Editor = @(),
    [string]$RemoteAddress = "LocalSubnet",
    [switch]$SetupFirewall,
    [switch]$NoPull
)
$ErrorActionPreference = "Stop"
Set-Location (Split-Path $PSScriptRoot -Parent)
if (-not (Get-Command uv -ErrorAction SilentlyContinue)) { throw "uv belum terpasang. Jalankan: winget install astral-sh.uv" }
$RuleName = "PEPITO Decision Intelligence UI"

if ($SetupFirewall) {
    $admin = ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
    if (-not $admin) { throw "Jalankan PowerShell sebagai Administrator untuk -SetupFirewall" }
    Get-NetFirewallRule -DisplayName $RuleName -ErrorAction SilentlyContinue | Remove-NetFirewallRule
    New-NetFirewallRule -DisplayName $RuleName -Direction Inbound -Action Allow -Protocol TCP -LocalPort $Port `
        -RemoteAddress ($RemoteAddress -split ",") -Profile Any | Out-Null
    Write-Host "Firewall dibuka untuk TCP $Port dari $RemoteAddress." -ForegroundColor Green
    exit 0
}

if (-not (Get-NetFirewallRule -DisplayName $RuleName -ErrorAction SilentlyContinue)) {
    Write-Host "Aturan firewall belum ada; komputer lain belum bisa mengakses." -ForegroundColor Yellow
    Write-Host "Sekali saja, sebagai Administrator: .\scripts\ui_lan.ps1 -SetupFirewall" -ForegroundColor Yellow
}

if (-not $NoPull) {
    $branch = (git rev-parse --abbrev-ref HEAD).Trim()
    $dirty = git status --porcelain --untracked-files=no
    if ($branch -eq "main" -and -not $dirty) {
        git pull --ff-only --quiet
        if ($LASTEXITCODE -ne 0) { Write-Host "git pull gagal, memakai versi lokal." -ForegroundColor Yellow }
    } else {
        Write-Host "Lewati git pull (branch $branch atau ada perubahan lokal)." -ForegroundColor Yellow
    }
}

uv sync --quiet
if ($LASTEXITCODE -ne 0) { throw "uv sync gagal" }

function Set-IfMissing($name, $default, [switch]$Secret) {
    if ([string]::IsNullOrEmpty([Environment]::GetEnvironmentVariable($name))) {
        if ($Secret) {
            $s = Read-Host "$name" -AsSecureString
            $v = [Runtime.InteropServices.Marshal]::PtrToStringAuto([Runtime.InteropServices.Marshal]::SecureStringToBSTR($s))
        } elseif ($default) { $v = $default } else { $v = Read-Host "$name" }
        [Environment]::SetEnvironmentVariable($name, $v, "Process")
    }
}

Set-IfMissing HP_PG_HOST "192.168.86.51"
Set-IfMissing HP_PG_DB   "PEPI_AI"
Set-IfMissing HP_PG_USER "sdd_pepito"
Set-IfMissing HP_PG_PASS $null -Secret

$ips = Get-NetIPAddress -AddressFamily IPv4 | Where-Object { $_.IPAddress -notlike "127.*" -and $_.IPAddress -notlike "169.254.*" } |
    Select-Object -ExpandProperty IPAddress
Write-Host "`nAlamat untuk tim:" -ForegroundColor Cyan
foreach ($ip in $ips) { Write-Host "  http://${ip}:$Port" }
Write-Host "  http://$($env:COMPUTERNAME.ToLower()):$Port`n"

$editorArgs = @()
foreach ($e in $Editor) { $editorArgs += @("--editor", $e) }
uv run hp ui --source pg --assume-app-consent --state outputs/shadow --host 0.0.0.0 --port $Port --auto-pull @editorArgs
