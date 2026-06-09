# DevTools — installeur Windows (PowerShell)
# Usage : irm https://raw.githubusercontent.com/WhytcardSwissAI/DevTools/main/install.ps1 | iex
# Clone (ou met à jour) le repo et expose les moteurs CLI. Aucun chemin en dur.

$ErrorActionPreference = 'Stop'

$Repo    = if ($env:DEVTOOLS_REPO) { $env:DEVTOOLS_REPO } else { 'https://github.com/WhytcardSwissAI/DevTools.git' }
$Target  = if ($env:DEVTOOLS_HOME) { $env:DEVTOOLS_HOME } else { Join-Path $HOME '.devtools' }

Write-Host "[DevTools] cible : $Target"

if (-not (Get-Command git -ErrorAction SilentlyContinue)) {
    throw "git est requis et introuvable dans le PATH."
}
if (-not (Get-Command python -ErrorAction SilentlyContinue) -and -not (Get-Command python3 -ErrorAction SilentlyContinue)) {
    Write-Warning "python introuvable : les moteurs Python ne tourneront pas tant qu'il n'est pas installé."
}

if (Test-Path (Join-Path $Target '.git')) {
    Write-Host "[DevTools] mise à jour..."
    git -C $Target pull --ff-only
} else {
    Write-Host "[DevTools] clonage..."
    git clone --depth 1 $Repo $Target
}

# Catalogue
$registry = Join-Path $Target 'registry.json'
if (Test-Path $registry) {
    $reg = Get-Content $registry -Raw | ConvertFrom-Json
    Write-Host "`n[DevTools] outils disponibles :"
    foreach ($t in $reg.tools) {
        Write-Host ("  - {0,-14} {1}" -f $t.name, $t.description)
    }
}

Write-Host "`n[DevTools] prêt. Exemple :"
Write-Host "  python `"$Target\plugins\pcscan\bin\pcscan.py`" scan --roots `$HOME\Desktop --out .\out"
Write-Host "`nDans Claude Code : /plugin marketplace add WhytcardSwissAI/DevTools"
