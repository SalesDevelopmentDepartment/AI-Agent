param([string]$AsOf = "", [switch]$AssumeAppConsent, [string]$Simulate = "")
$ErrorActionPreference = "Stop"
Set-Location (Split-Path $PSScriptRoot -Parent)
if (-not (Get-Command uv -ErrorAction SilentlyContinue)) { throw "uv belum terpasang. Jalankan: winget install astral-sh.uv" }
foreach ($name in "HP_PG_HOST", "HP_PG_DB", "HP_PG_USER", "HP_PG_PASS", "HP_HMAC_SECRET") {
    if ([string]::IsNullOrEmpty([Environment]::GetEnvironmentVariable($name))) { throw "Environment variable $name belum di-set sebagai variabel sistem." }
}
$cmd = @("run", "hp", "daily", "--digest")
if ($AsOf) { $cmd += @("--as-of", $AsOf) }
if ($AssumeAppConsent) { $cmd += "--assume-app-consent" }
if ($Simulate) { $cmd += @("--simulate", $Simulate) }
New-Item -ItemType Directory -Force "outputs\ops" | Out-Null
& uv @cmd *>> "outputs\ops\daily_$(Get-Date -Format yyyy-MM-dd).log"
exit $LASTEXITCODE
