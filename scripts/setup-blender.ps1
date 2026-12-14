# AMINA IA - installation de Blender, le moteur 3D, pour le développement.
# Même code que le bouton « Installer » de l'application : versions, empreintes et vérifications sont dans backend\app\components.
# Environ 406 Mo à télécharger et 1 Go une fois installé. Tout reste dans engine\blender.
# Usage : powershell -ExecutionPolicy Bypass -File .\scripts\setup-blender.ps1
#Requires -Version 5.1
$ErrorActionPreference = "Stop"
$backend = Join-Path (Split-Path -Parent $PSScriptRoot) "backend"
$python = Join-Path $backend ".venv\Scripts\python.exe"
if (-not (Test-Path $python)) { throw "Lancez d'abord scripts\setup.ps1." }
Push-Location $backend
try {
    & $python -m app.components blender
    if ($LASTEXITCODE -ne 0) { throw "L'installation n'est pas terminée. Relancez ce script : il reprendra les téléchargements." }
}
finally {
    Pop-Location
}
