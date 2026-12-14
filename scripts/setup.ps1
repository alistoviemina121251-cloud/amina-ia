# AMINA IA - installation des dependances locales du projet (aucun modele IA, ni PyTorch, ni ComfyUI).
# Usage : powershell -ExecutionPolicy Bypass -File .\scripts\setup.ps1
#Requires -Version 5.1
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot

Write-Host "== AMINA IA : installation des dépendances locales ==" -ForegroundColor Cyan

foreach ($tool in @("python", "node", "npm")) {
    if (-not (Get-Command $tool -ErrorAction SilentlyContinue)) {
        throw "$tool est introuvable. Installez-le puis relancez ce script."
    }
}
Write-Host ("Python : " + (& python --version))
Write-Host ("Node.js : " + (& node --version))

$drive = (Split-Path -Qualifier $root).TrimEnd(":")
$freeGb = (Get-PSDrive $drive).Free / 1GB
Write-Host ("Espace libre sur {0}: : {1:N1} Go" -f $drive, $freeGb)
if ($freeGb -lt 2) {
    throw "Moins de 2 Go libres : libérez de l'espace disque avant de continuer."
}

# --- Backend Python -------------------------------------------------------------
$backend = Join-Path $root "backend"
$venvPython = Join-Path $backend ".venv\Scripts\python.exe"
if (-not (Test-Path $venvPython)) {
    Write-Host "Création de l'environnement virtuel backend\.venv ..."
    & python -m venv (Join-Path $backend ".venv")
    if ($LASTEXITCODE -ne 0) { throw "La création de l'environnement virtuel a échoué." }
}
Write-Host "Installation des dépendances Python ..."
& $venvPython -m pip install --disable-pip-version-check -q -r (Join-Path $backend "requirements-dev.txt")
if ($LASTEXITCODE -ne 0) { throw "pip install a échoué." }

# --- Frontend Next.js -----------------------------------------------------------
Write-Host "Installation des dépendances npm ..."
Push-Location (Join-Path $root "frontend")
try {
    & npm install --no-fund --no-audit
    if ($LASTEXITCODE -ne 0) { throw "npm install a échoué." }
}
finally {
    Pop-Location
}

Write-Host "Installation terminée. Lancement : powershell -ExecutionPolicy Bypass -File .\scripts\dev.ps1" -ForegroundColor Green
