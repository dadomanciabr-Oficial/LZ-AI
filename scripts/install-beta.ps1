param(
    [string]$InstallDir = (Join-Path $env:LOCALAPPDATA "Programs\LZ-AI")
)

$ErrorActionPreference = "Stop"

Write-Host "Instalador da LZ-AI Beta" -ForegroundColor Cyan
Write-Host "Este instalador nao baixa modelos de IA nem altera configuracoes do Ollama."

$python = Get-Command python -ErrorAction SilentlyContinue
if (-not $python) {
    throw "Python 3.11 ou superior nao foi encontrado. Instale pelo site python.org e marque Add Python to PATH."
}

$versionText = & $python.Source -c "import sys; print(f'{sys.version_info.major}.{sys.version_info.minor}')"
$versionParts = $versionText.Trim().Split(".")
if ([int]$versionParts[0] -lt 3 -or ([int]$versionParts[0] -eq 3 -and [int]$versionParts[1] -lt 11)) {
    throw "Versao encontrada: Python $versionText. A LZ-AI Beta exige Python 3.11 ou superior."
}

$wheel = Get-ChildItem -Path $PSScriptRoot -Filter "lz_ai-*.whl" | Select-Object -First 1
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
"%~dp0.venv\Scripts\lz-ai.exe" %*'

$cli = Join-Path $venv "Scripts\lz-ai.exe"
& $cli --version
if ($LASTEXITCODE -ne 0) { throw "A verificacao de versao falhou." }
& $cli --help | Out-Host
if ($LASTEXITCODE -ne 0) { throw "A verificacao de ajuda falhou." }

Write-Host ""
Write-Host "Instalacao concluida!" -ForegroundColor Green
Write-Host "Atalho de terminal: $launcher"
Write-Host 'Exemplo: & "$env:LOCALAPPDATA\Programs\LZ-AI\LZ-AI.cmd" --doctor'
Write-Host "Para conversar, configure um modelo local com Ollama ou um provedor compativel."
