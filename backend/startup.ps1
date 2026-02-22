# Northstar Access Platform Backend Startup Script (PowerShell)
# ==============================================================

Write-Host "Starting Northstar Access Platform Backend..." -ForegroundColor Green

# Check if py launcher is available (Windows Python)
$pyCmd = Get-Command py -ErrorAction SilentlyContinue

if (-not $pyCmd) {
    # Fallback to python command
    $pyCmd = Get-Command python -ErrorAction SilentlyContinue
    
    if (-not $pyCmd) {
        Write-Host "Error: Python is required but not installed. Please install Python 3.10+ from python.org" -ForegroundColor Red
        exit 1
    }
}

$python = $pyCmd.Source
Write-Host "Using Python: $python" -ForegroundColor Cyan

# Create virtual environment if it doesn't exist
if (-not (Test-Path "venv")) {
    Write-Host "Creating virtual environment..." -ForegroundColor Cyan
    & $python -m venv venv
}

# Activate virtual environment
Write-Host "Activating virtual environment..." -ForegroundColor Cyan
$venvScripts = Join-Path $PSScriptRoot "venv\Scripts"
$activateScript = Join-Path $venvScripts "Activate.ps1"

if (Test-Path $activateScript) {
    & $activateScript
} else {
    Write-Host "Warning: Could not find activation script. Using Python directly..." -ForegroundColor Yellow
}

# Install dependencies
Write-Host "Installing dependencies..." -ForegroundColor Cyan
& $python -m pip install -q -r requirements.txt

# Check environment variables
if (-not $env:DATABASE_URL) {
    Write-Host "Warning: DATABASE_URL not set. Using default: postgresql://postgres:password@localhost:5432/foodaccess" -ForegroundColor Yellow
    $env:DATABASE_URL = "postgresql://postgres:password@localhost:5432/foodaccess"
}

if (-not $env:JWT_SECRET) {
    Write-Host "Warning: JWT_SECRET not set. Using default (change in production!)" -ForegroundColor Yellow
    $env:JWT_SECRET = "northstar-demo-secret-key-change-in-production"
}

# Start the server
$port = if ($env:BACKEND_PORT) { $env:BACKEND_PORT } else { 8000 }
Write-Host ""
Write-Host "Starting FastAPI server on port $port..." -ForegroundColor Green
Write-Host "API Documentation: http://localhost:$port/docs" -ForegroundColor Cyan
Write-Host ""

& $python main.py
