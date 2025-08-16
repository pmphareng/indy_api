#!/bin/bash
# ChainVerify Production Startup Script
set -e

echo "🚀 Starting ChainVerify Production Environment"

# Check von-network status
if ! curl -s http://localhost:9000/status > /dev/null 2>&1; then
    echo "❌ von-network not running. Start it with:"
    echo "   cd von-network && ./manage start"
    exit 1
fi

echo "✅ von-network is running"

# Set environment
export CHAINVERIFY_ENV=production
export PYTHONPATH=$(pwd)

# Start application
echo "🎯 Starting ChainVerify API server..."
uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload