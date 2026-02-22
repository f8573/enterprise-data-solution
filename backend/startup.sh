#!/bin/bash
# Northstar Access Platform Backend Startup Script
# =================================================

set -e

echo "Starting Northstar Access Platform Backend..."

# Try different Python commands (py for Windows, python3 for Linux/Mac, python as fallback)
PYTHON_CMD=""

if command -v py &> /dev/null; then
    PYTHON_CMD="py"
elif command -v python3 &> /dev/null; then
    PYTHON_CMD="python3"
elif command -v python &> /dev/null; then
    PYTHON_CMD="python"
else
    echo "Error: Python is required but not installed."
    echo "Please install Python 3.10+ from https://python.org"
    exit 1
fi

echo "Using Python: $PYTHON_CMD"

# Create virtual environment if it doesn't exist
if [ ! -d "venv" ]; then
    echo "Creating virtual environment..."
    $PYTHON_CMD -m venv venv
fi

# Activate virtual environment
echo "Activating virtual environment..."
if [[ "$OSTYPE" == "msys" || "$OSTYPE" == "cygwin" || "$OSTYPE" == "win32" ]]; then
    # Windows
    source venv/Scripts/activate
else
    # macOS/Linux
    source venv/bin/activate
fi

# Install dependencies
echo "Installing dependencies..."
pip install -q -r requirements.txt

# Check environment variables
if [ -z "$DATABASE_URL" ]; then
    echo "Warning: DATABASE_URL not set. Using default: postgresql://postgres:password@localhost:5432/foodaccess"
    export DATABASE_URL="postgresql://postgres:password@localhost:5432/foodaccess"
fi

if [ -z "$JWT_SECRET" ]; then
    echo "Warning: JWT_SECRET not set. Using default (change in production!)"
    export JWT_SECRET="northstar-demo-secret-key-change-in-production"
fi

# Start the server
echo ""
echo "Starting FastAPI server on port ${BACKEND_PORT:-8000}..."
echo ""
echo "API Documentation: http://localhost:${BACKEND_PORT:-8000}/docs"
echo ""

$PYTHON_CMD main.py
