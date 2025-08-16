#!/bin/bash

# Load environment variables from .env if present
if [ -f .env ]; then
    export $(grep -v '^#' .env | xargs)
fi

MODE=${1:-run}  # Default to 'run' if no argument is provided

if [ ! -d "$(pwd)/von-network" ]; then
    echo "von-network folder not found. Cloning from GitHub..."
    git clone https://github.com/bcgov/von-network.git
fi

cd $(pwd)/von-network

# Check if von-network containers are already running
if ! curl --output /dev/null --silent --head --fail "$VON_NETWORK_URL/genesis" 2>/dev/null; then
    echo "Starting von-network..."
    ./manage start
else
    echo "von-network is already running, skipping container creation"
fi

# Wait for von-network to be online
echo "Waiting for von-network to initiate..."
until curl --output /dev/null --silent --head --fail "$VON_NETWORK_URL/genesis"; do
    printf '.'
    sleep 2
done

curl "$VON_NETWORK_URL/genesis" -o ../genesis.txn

cd ..

if [ "$MODE" = "run" ]; then
    python3 -m uvicorn app.main:app --host 0.0.0.0 --port "${PORT:-8001}" --reload
elif [ "$MODE" = "test" ]; then
    PYTHONPATH=. pytest app/tests/
else
    echo "Unknown mode: $MODE"
    echo "Usage: $0 [run|test]"
    exit 1
fi