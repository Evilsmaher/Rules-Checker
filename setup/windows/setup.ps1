$ErrorActionPreference = "Stop"

Write-Host "=== Rules-Checker setup (Windows) ==="

# Go to project root
Set-Location (Resolve-Path "$PSScriptRoot\..\..")

# Check Python
if (-not (Get-Command python -ErrorAction SilentlyContinue)) {
    Write-Host "Python not found. Install Python first."
    exit 1
}

# Create venv
if (-not (Test-Path ".venv")) {
    Write-Host "Creating virtual environment..."
    python -m venv .venv
}

# Activate venv
Write-Host "Activating venv..."
& ".\.venv\Scripts\Activate.ps1"

# Upgrade pip
python -m pip install --upgrade pip

# Install dependencies
Write-Host "Installing dependencies..."
pip install -r requirements.txt

# Check Ollama
$ollamaPath = "$env:LOCALAPPDATA\Programs\Ollama\ollama.exe"

if (-not (Test-Path $ollamaPath)) {
    Write-Host "Ollama not found."
    Write-Host "Install from: https://ollama.com/download"
    exit 1
}

Write-Host "Pulling llama-guard3..."
& $ollamaPath pull llama-guard3

# Setup .env
if (-not (Test-Path ".env")) {
    Copy-Item ".env.example" ".env"
}

$envContent = Get-Content ".env" -Raw

$token = Read-Host "Enter DISCORD_TOKEN"
$channel = Read-Host "Enter MOD_LOG_CHANNEL_ID"

$envContent = $envContent -replace "DISCORD_TOKEN=.*", "DISCORD_TOKEN=$token"
$envContent = $envContent -replace "MOD_LOG_CHANNEL_ID=.*", "MOD_LOG_CHANNEL_ID=$channel"

Set-Content ".env" $envContent

Write-Host ""
Write-Host "✅ Setup complete"
Write-Host ""
Write-Host "Run:"
Write-Host "1) Ollama: $ollamaPath run llama-guard3"
Write-Host "2) Bot:    .\setup\windows\run.ps1"