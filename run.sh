if [ ! -d "../von-network" ]; then
    echo "von-network folder not found. Cloning from GitHub..."
    git clone https://github.com/bcgov/von-network.git ../von-network
fi

cd von-network 
./manage build && ./manage start

# Wait for von-network to be online
echo "Waiting for von-network to initiate..."
until curl --output /dev/null --silent --head --fail http://localhost:9000/genesis; do
    printf '.'
    sleep 2
done

curl localhost:9000/genesis -o ../genesis.txn

cd /Users/p-mac/Documents/Projects/ChainVerify
python3 -m uvicorn app.main:app --host 0.0.0.0 --port 8001 --reload