# AMINA IA - installation du moteur de génération (PyTorch et ComfyUI), pour le développement.
# Même code que le bouton « Installer » de l'application : versions, empreintes et vérifications sont dans backend\app\components.
# Environ 2,3 Go à télécharger et 4,3 Go une fois installé. Carte NVIDIA obligatoire. Aucun modèle IA n'est téléchargé.
# Usage : powershell -ExecutionPolicy Bypass -File .\scripts\setup-engine.ps1
#Requires -Version 5.1
$ErrorActionPreference = "Stop"
$backend = Join-Path (Split-Path -Parent $PSScriptRoot) "backend"
$python = Join-Path $backend ".venv\Scripts\python.exe"
if (-not (Test-Path $python)) { throw "Lancez d'abord scripts\setup.ps1." }
Push-Location $backend
try {
    & $python -m app.components engine
    if ($LASTEXITCODE -ne 0) { throw "L'installation n'est pas terminée. Relancez ce script : il reprendra les téléchargements." }
}
finally {
    Pop-Location
}
