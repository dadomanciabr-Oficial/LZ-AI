param(
    [string]$InstallDir = (Join-Path $env:LOCALAPPDATA "Programs\LZ-AI")
)

$ErrorActionPreference = "Stop"

Write-Host "Instalador da LZ-AI Beta" -ForegroundColor Cyan
Write-Host "A interface grafica usa Tkinter. Ollama e modelos sao configurados separadamente."

$python = Get-Command python -ErrorAction SilentlyContinue
if (-not $python) {
    throw "Python 3.11 ou superior nao foi encontrado. Instale pelo site python.org e marque Add Python to PATH."
}

$versionText = & $python.Source -c "import sys; print(f'{sys.version_info.major}.{sys.version_info.minor}')"
$versionParts = $versionText.Trim().Split(".")
if ([int]$versionParts[0] -lt 3 -or ([int]$versionParts[0] -eq 3 -and [int]$versionParts[1] -lt 11)) {
    throw "Versao encontrada: Python $versionText. A LZ-AI Beta exige Python 3.11 ou superior."
}

& $python.Source -c "import tkinter"`nif ($LASTEXITCODE -ne 0) { throw "O Python instalado nao inclui Tkinter, necessario para a interface grafica." }`n`n$wheel = Get-ChildItem -Path $PSScriptRoot -Filter "lz_ai-*.whl" | Select-Object -First 1
if (-not $wheel) {
    throw "Nao encontrei o arquivo lz_ai-*.whl. Extraia o ZIP completo antes de executar o instalador."
}

New-Item -ItemType Directory -Force -Path $InstallDir | Out-Null
$venv = Join-Path $InstallDir ".venv"
Write-Host "Criando ambiente isolado em: $InstallDir"
& $python.Source -m venv $venv
if ($LASTEXITCODE -ne 0) { throw "Nao foi possivel criar o ambiente Python." }

$venvPython = Join-Path $venv "Scripts\python.exe"
& $venvPython -m pip install --upgrade pip
if ($LASTEXITCODE -ne 0) { throw "Falha ao preparar o instalador de pacotes." }
& $venvPython -m pip install --no-deps $wheel.FullName
if ($LASTEXITCODE -ne 0) { throw "Falha ao instalar o pacote LZ-AI." }

$launcher = Join-Path $InstallDir "LZ-AI.cmd"
Set-Content -Path $launcher -Encoding ASCII -Value '@echo off
"%~dp0.venv\Scripts\lz-ai.exe" --gui %*'
$cliLauncher = Join-Path $InstallDir "LZ-AI-CLI.cmd"
Set-Content -Path $cliLauncher -Encoding ASCII -Value '@echo off
"%~dp0.venv\Scripts\lz-ai.exe" %*'

$cli = Join-Path $venv "Scripts\lz-ai.exe"
& $cli --version
if ($LASTEXITCODE -ne 0) { throw "A verificacao de versao falhou." }
& $cli --help | Out-Host
if ($LASTEXITCODE -ne 0) { throw "A verificacao de ajuda falhou." }

Write-Host ""
Write-Host "Instalacao concluida!" -ForegroundColor Green
Write-Host "Aplicativo grafico: $launcher"
Write-Host "Ferramentas de terminal: $cliLauncher"
Write-Host "Na primeira abertura, configure um modelo local em Configuracoes."
