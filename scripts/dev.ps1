# AMINA IA - lance le moteur local (FastAPI) et l'interface (Next.js) dans deux fenetres PowerShell.
# Usage : powershell -ExecutionPolicy Bypass -File .\scripts\dev.ps1
#Requires -Version 5.1
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$backend = Join-Path $root "backend"
$frontend = Join-Path $root "frontend"

if (-not (Test-Path (Join-Path $backend ".venv\Scripts\python.exe"))) {
    Write-Host "Environnement non installé : lancez d'abord .\scripts\setup.ps1" -ForegroundColor Yellow
    exit 1
}
if (-not (Test-Path (Join-Path $frontend "node_modules"))) {
    Write-Host "Dépendances npm absentes : lancez d'abord .\scripts\setup.ps1" -ForegroundColor Yellow
    exit 1
}

Start-Process powershell -WorkingDirectory $backend -ArgumentList @(
    "-NoExit", "-Command", "`$Host.UI.RawUI.WindowTitle = 'AMINA IA - moteur local'; & '.\.venv\Scripts\python.exe' -m app"
)
Start-Process powershell -WorkingDirectory $frontend -ArgumentList @(
    "-NoExit", "-Command", "`$Host.UI.RawUI.WindowTitle = 'AMINA IA - interface'; npm run dev"
)

Write-Host "AMINA IA démarre :" -ForegroundColor Cyan
Write-Host "  Interface  : http://localhost:3100"
Write-Host "  API locale : http://127.0.0.1:8100/docs"
Write-Host "Fermez les deux fenêtres PowerShell pour arrêter."
