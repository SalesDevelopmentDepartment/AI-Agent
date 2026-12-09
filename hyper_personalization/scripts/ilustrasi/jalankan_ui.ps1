# Buka UI dengan data ILUSTRASI. Tidak menarik apa pun dari PostgreSQL dan tidak menyentuh hasil simulasi asli.
#   powershell -ExecutionPolicy Bypass -File scripts\ilustrasi\jalankan_ui.ps1
#   powershell -ExecutionPolicy Bypass -File scripts\ilustrasi\jalankan_ui.ps1 -Bangun   (susun ulang setelah mengubah asumsi.json)
param(
    [int]$Port = 8765,
    [switch]$Bangun
)
Set-Location (Join-Path $PSScriptRoot "..\..")
if ($Bangun -or -not (Test-Path "outputs\sim_world_ilustrasi")) {
    & .venv\Scripts\python.exe scripts\ilustrasi\build.py
}
Write-Host "`nBuka http://127.0.0.1:$Port/#/ringkasan/skenario  (Ctrl+C untuk berhenti)`n" -ForegroundColor Green
& .venv\Scripts\hp.exe ui --source synthetic --sim-world outputs/sim_world_ilustrasi --port $Port --no-git
