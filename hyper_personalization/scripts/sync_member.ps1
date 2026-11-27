param([switch]$Yes)
$ErrorActionPreference = "Stop"
Set-Location (Split-Path $PSScriptRoot -Parent)
if (-not (Get-Command uv -ErrorAction SilentlyContinue)) { throw "uv belum terpasang. Jalankan: winget install astral-sh.uv" }

function Set-IfMissing($name, $default, [switch]$Secret) {
    if ([string]::IsNullOrEmpty([Environment]::GetEnvironmentVariable($name))) {
        if ($Secret) {
            $s = Read-Host "$name" -AsSecureString
            $v = [Runtime.InteropServices.Marshal]::PtrToStringAuto([Runtime.InteropServices.Marshal]::SecureStringToBSTR($s))
        } elseif ($default) { $v = $default } else { $v = Read-Host "$name" }
        [Environment]::SetEnvironmentVariable($name, $v, "Process")
    }
}

Set-IfMissing HP_MSSQL_HOST "192.168.85.55"
Set-IfMissing HP_MSSQL_DB   "DBWH_8555"
Set-IfMissing HP_MSSQL_USER "RO"
Set-IfMissing HP_MSSQL_PASS $null -Secret
Set-IfMissing HP_PG_HOST    "192.168.86.51"
Set-IfMissing HP_PG_DB      "PEPI_AI"
Set-IfMissing HP_PG_USER    "hp_engine"
Set-IfMissing HP_PG_PASS    $null -Secret

Write-Host "`n[1/2] Dry-run (hanya membaca SQL Server)..." -ForegroundColor Cyan
uv run hp sync-member --dry-run
if ($LASTEXITCODE -ne 0) { throw "Dry-run gagal" }

if (-not $Yes) {
    $ok = Read-Host "`nLanjut menulis ke $($env:HP_PG_DB).public.dim_member sebagai $($env:HP_PG_USER)? (y/n)"
    if ($ok -ne "y") { Write-Host "Dibatalkan."; exit 0 }
}

Write-Host "`n[2/2] Sinkronisasi..." -ForegroundColor Cyan
uv run hp sync-member
if ($LASTEXITCODE -ne 0) { throw "Sinkronisasi gagal" }
Write-Host "Selesai." -ForegroundColor Green
