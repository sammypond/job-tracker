#!/bin/bash
# Job Scraper Setup Script
# Run this once after cloning: bash setup.sh

set -e

echo "🔧 Setting up Job Scraper..."

# Check Python version
python3 --version || { echo "❌ Python 3.9+ required"; exit 1; }

# Create and activate venv
python3 -m venv venv
source venv/bin/activate

echo "📦 Installing Python dependencies..."
pip install -r requirements.txt

echo "🎭 Installing Playwright browsers..."
playwright install chromium

echo ""
echo "✅ Setup complete!"
echo ""
echo "To start the app:"
echo "  source venv/bin/activate"
echo "  uvicorn backend.main:app --host 0.0.0.0 --port 8000 --reload"
echo ""
echo "Then open: http://localhost:8000"
