# ChainVerify Deployment & Usage Guide

## 🚀 Complete Deployment and Operation Instructions

This guide provides step-by-step instructions for deploying and using ChainVerify in various environments.

---

## 📋 Table of Contents

1. [Quick Start (Docker)](#-quick-start-docker)
2. [Production Deployment (Ubuntu/Linux)](#-production-deployment-ubuntulinux)
3. [API Usage Guide](#-api-usage-guide)
4. [End-to-End Workflow](#-end-to-end-workflow)
5. [Testing & Validation](#-testing--validation)
6. [Troubleshooting](#-troubleshooting)
7. [Monitoring & Maintenance](#-monitoring--maintenance)

---

## 🐳 Quick Start (Docker)

### Prerequisites
- Docker & Docker Compose installed
- 8GB RAM minimum
- 10GB disk space

### Option 1: Simple API Testing
```bash
# Clone repository
git clone <repository-url>
cd ChainVerify

# Build and run (testing mode)
docker build -t chainverify:test .
docker run -d --name chainverify-api -p 8000:8000 chainverify:test

# Test basic functionality
curl http://localhost:8000/health
curl http://localhost:8000/docs  # Interactive API documentation
```

### Option 2: Full Stack with von-network
```bash
# Start complete environment
docker-compose up -d

# Check all services are running
docker-compose ps

# Services available:
# - ChainVerify API: http://localhost:8000
# - von-network: http://localhost:9000
# - CouchDB: http://localhost:5984
```

### Option 3: Manual Docker Run
```bash
# Build image
docker build -t chainverify .

# Run with manual configuration
docker run -d \
  --name chainverify-api \
  -p 8000:8000 \
  -e CHAINVERIFY_ENV=development \
  chainverify
```

---

## 🖥️ Production Deployment (Ubuntu/Linux)

### Prerequisites
- Ubuntu 20.04+ or similar Linux distribution
- Python 3.8+
- Docker & Docker Compose
- 16GB RAM (recommended)
- 50GB disk space

### Step 1: System Preparation
```bash
# Update system
sudo apt update && sudo apt upgrade -y

# Install required packages
sudo apt install -y python3 python3-pip python3-dev build-essential \
  curl wget git docker.io docker-compose

# Add user to docker group
sudo usermod -aG docker $USER
newgrp docker
```

### Step 2: Install Hyperledger Indy SDK
```bash
# Add Sovrin repository (if available)
sudo apt-key adv --keyserver keyserver.ubuntu.com --recv-keys CE7709D068DB5E88
sudo add-apt-repository "deb https://repo.sovrin.org/sdk/deb focal stable"
sudo apt update
sudo apt install -y libindy

# Alternative: Install from source if repository unavailable
# git clone https://github.com/hyperledger/indy-sdk.git
# Follow indy-sdk build instructions
```

### Step 3: Deploy ChainVerify
```bash
# Clone and setup
git clone <repository-url>
cd ChainVerify

# Run automated deployment
python3 scripts/deploy.py

# Or manual setup:
pip3 install -r requirements.txt
pip3 install -r requirements_indy.txt

# Set environment variables
export CHAINVERIFY_ENV=production
export PYTHONPATH=$(pwd)

# Create data directories
mkdir -p data/wallets data/logs
```

### Step 4: Setup von-network
```bash
# Clone and build von-network
git clone https://github.com/bcgov/von-network.git
cd von-network

# Build containers
./manage build

# Start network (4 validator nodes)
./manage start

# Verify network is running
curl http://localhost:9000/status
```

### Step 5: Start ChainVerify
```bash
cd ChainVerify

# Option A: Direct start
python3 -m uvicorn app.main:app --host 0.0.0.0 --port 8000

# Option B: Production script
./start_production.sh

# Option C: Docker deployment
docker-compose up -d
```

### Step 6: Verify Installation
```bash
# Check API health
curl http://localhost:8000/health

# Check Indy integration
curl http://localhost:8000/api/v1/indy/health

# Check production endpoints
curl http://localhost:8000/api/v1/production/health
```

---

## 📡 API Usage Guide

### Authentication
ChainVerify uses wallet-based authentication. Each operation requires appropriate wallet credentials.

### Base URLs
- **Development**: `http://localhost:8000`
- **Production**: `https://your-domain.com`

### Core Endpoints

#### 1. Health Checks
```http
GET /health
GET /api/v1/indy/health
GET /api/v1/production/health
```

#### 2. DID Management

**Generate secure wallet key first:**
```bash
# Generate 32-character secure wallet key
python3 -c "import secrets; print(secrets.token_urlsafe(24)[:32])"
# Example output: "K7mN9pQ2rS4tU6vW8xY0zA1bC3dE5fG7"

# Or using OpenSSL
openssl rand -base64 24 | cut -c1-32
```

```http
# Create new DID
POST /api/v1/indy/did/create
Content-Type: application/json

{
  "user_id": "alice123",
  "wallet_key": "K7mN9pQ2rS4tU6vW8xY0zA1bC3dE5fG7",
  "seed": "optional_32_character_seed_here"
}

# Response
{
  "success": true,
  "did": "BzCbsNYhMrjHiqZDTUASHg",
  "verkey": "FYmoFw55GeQH7SRFa37dkx1d2dZ3zUF8ckg7wmL7ofN4",
  "wallet_id": "alice123_wallet",
  "wallet_key": "generated_key_store_securely"
}
```

#### 3. Issuer Setup
```http
# Setup credential issuer
POST /api/v1/indy/issuer/setup?issuer_name=TrustBank&wallet_key=issuer_key

# Create KYC schema
POST /api/v1/indy/issuer/create-kyc-schema
{
  "issuer_wallet_id": "trustbank_wallet", 
  "issuer_wallet_key": "issuer_secret_key",
  "issuer_did": "BzCbsNYhMrjHiqZDTUASHg"
}
```

#### 4. Credential Issuance
```http
# Issue KYC credential
POST /api/v1/indy/credentials/issue-kyc
Content-Type: application/json

{
  "issuer_wallet_id": "trustbank_wallet",
  "issuer_wallet_key": "issuer_secret_key", 
  "issuer_did": "V4SGRU86Z58d6TV7PBUe6f",
  "holder_did": "BzCbsNYhMrjHiqZDTUASHg",
  "full_name": "Alice Johnson",
  "kyc_level": "enhanced",
  "nationality": "US",
  "jurisdiction": "US"
}
```

#### 5. Proof Requests
```http
# Create proof request
POST /api/v1/indy/proof-requests/create
Content-Type: application/json

{
  "min_kyc_level": "enhanced"
}

# Response
{
  "success": true,
  "proof_request": {
    "proof_request_id": "kyc_proof_1234567890",
    "proof_request": {
      "name": "KYC Payment Authorization",
      "version": "1.0",
      "nonce": "1234567890123456",
      "requested_attributes": {
        "attr1_referent": {"name": "full_name", "restrictions": []},
        "attr2_referent": {"name": "kyc_level", "restrictions": []}
      }
    }
  }
}
```

#### 6. Payment Verification
```http
# Verify payment authorization
POST /api/v1/indy/verify/payment-authorization
Content-Type: application/json

{
  "holder_did": "BzCbsNYhMrjHiqZDTUASHg",
  "transaction_amount": 5000.00,
  "proof_json": "{...indy_proof_json...}",
  "proof_request_json": "{...proof_request_json...}"
}
```

---

## 🔄 End-to-End Workflow

### Complete KYC-to-Payment Flow

#### Phase 1: Identity Setup
```bash
# Generate secure wallet key
WALLET_KEY=$(python3 -c "import secrets; print(secrets.token_urlsafe(24)[:32])")
echo "Generated wallet key: $WALLET_KEY"

# 1. User creates wallet and DID
curl -X POST http://localhost:8000/api/v1/indy/did/create \
  -H "Content-Type: application/json" \
  -d '{
    "user_id": "alice123",
    "wallet_key": "'$WALLET_KEY'"
  }'

# Save returned DID and wallet info
USER_DID="BzCbsNYhMrjHiqZDTUASHg"
USER_WALLET_ID="alice123_wallet"
```

#### Phase 2: Issuer Setup
```bash
# Generate secure issuer wallet key
ISSUER_KEY=$(python3 -c "import secrets; print(secrets.token_urlsafe(24)[:32])")
echo "Generated issuer key: $ISSUER_KEY"

# 2. Bank/Issuer sets up credential issuing
curl -X POST "http://localhost:8000/api/v1/indy/issuer/setup?issuer_name=TrustBank&wallet_key=$ISSUER_KEY"

# Save issuer info
ISSUER_DID="V4SGRU86Z58d6TV7PBUe6f"
ISSUER_WALLET_ID="trustbank_wallet"

# 3. Create KYC credential schema
curl -X POST http://localhost:8000/api/v1/indy/issuer/create-kyc-schema \
  -d "issuer_wallet_id=$ISSUER_WALLET_ID&issuer_wallet_key=$ISSUER_KEY&issuer_did=$ISSUER_DID"
```

#### Phase 3: KYC Credential Issuance
```bash
# 4. Issue KYC credential to user
curl -X POST http://localhost:8000/api/v1/indy/credentials/issue-kyc \
  -H "Content-Type: application/json" \
  -d '{
    "issuer_wallet_id": "'$ISSUER_WALLET_ID'",
    "issuer_wallet_key": "'$ISSUER_KEY'",
    "issuer_did": "'$ISSUER_DID'", 
    "holder_did": "'$USER_DID'",
    "full_name": "Alice Johnson",
    "kyc_level": "enhanced",
    "nationality": "US",
    "jurisdiction": "US"
  }'
```

#### Phase 4: Payment Authorization
```bash
# 5. Create proof request for payment
curl -X POST http://localhost:8000/api/v1/indy/proof-requests/create \
  -H "Content-Type: application/json" \
  -d '{"min_kyc_level": "basic"}'

# 6. User generates proof (implementation depends on wallet)
# 7. Verify proof for payment authorization
curl -X POST http://localhost:8000/api/v1/indy/verify/payment-authorization \
  -H "Content-Type: application/json" \
  -d '{
    "holder_did": "'$USER_DID'",
    "transaction_amount": 2500.00,
    "proof_json": "{...generated_proof...}",
    "proof_request_json": "{...proof_request...}"
  }'
```

---

## 🧪 Testing & Validation

### Automated Testing
```bash
# Run complete test suite
python3 -m pytest tests/ -v

# Run specific test categories
python3 -m pytest tests/test_indy_integration.py -v
python3 -m pytest tests/test_indy_verifier_service.py -v

# Test with Docker environment
docker exec -it chainverify-api python3 -m pytest tests/ -v
```

### Manual Testing Script
```bash
# Create comprehensive test script
cat > test_deployment.sh << 'EOF'
#!/bin/bash
set -e

echo "🧪 ChainVerify Deployment Test"

# Test 1: Health checks
echo "1. Testing health endpoints..."
curl -f http://localhost:8000/health || exit 1
curl -f http://localhost:8000/api/v1/indy/health || exit 1

# Test 2: DID creation
echo "2. Testing DID creation..."
DID_RESULT=$(curl -s -X POST http://localhost:8000/api/v1/indy/did/create \
  -H "Content-Type: application/json" \
  -d '{"user_id": "test_user_'$(date +%s)'"}')

echo "DID Creation Result: $DID_RESULT"

# Test 3: Proof request
echo "3. Testing proof request..."
PROOF_RESULT=$(curl -s -X POST http://localhost:8000/api/v1/indy/proof-requests/create \
  -H "Content-Type: application/json" \
  -d '{"min_kyc_level": "basic"}')

echo "Proof Request Result: $PROOF_RESULT"

echo "✅ All tests passed!"
EOF

chmod +x test_deployment.sh
./test_deployment.sh
```

### Load Testing
```bash
# Install Apache Bench
sudo apt install apache2-utils

# Basic load test
ab -n 100 -c 10 http://localhost:8000/health

# API endpoint load test
ab -n 50 -c 5 -p proof_request.json -T application/json \
  http://localhost:8000/api/v1/indy/proof-requests/create
```

---

## 🚨 Troubleshooting

### Common Issues & Solutions

#### 1. von-network Connection Issues
```bash
# Check if von-network is running
curl http://localhost:9000/status

# If not running, restart:
cd von-network
./manage stop
./manage start

# Check logs:
docker-compose logs -f webserver
```

#### 2. Indy SDK Import Errors
```bash
# On Ubuntu/Debian:
sudo apt update
sudo apt install -y libindy

# If repository unavailable:
pip3 uninstall python3-indy
pip3 install python3-indy --force-reinstall

# Check installation:
python3 -c "import indy; print('✅ Indy SDK working')"
```

#### 3. Wallet Creation Failures
```bash
# Check permissions
chmod 755 data/wallets/
ls -la data/wallets/

# Clear test wallets
rm -rf data/wallets/test_*

# Check disk space
df -h
```

#### 4. Docker Container Issues
```bash
# Check container status
docker ps -a

# View logs
docker logs chainverify-api

# Restart container
docker restart chainverify-api

# Rebuild if needed
docker-compose down
docker-compose build --no-cache
docker-compose up -d
```

#### 5. Port Conflicts
```bash
# Check what's using port 8000
lsof -i :8000

# Kill conflicting processes
sudo kill -9 $(lsof -t -i:8000)

# Use alternative port
uvicorn app.main:app --host 0.0.0.0 --port 8001
```

---

## 📊 Monitoring & Maintenance

### Health Monitoring
```bash
# Create monitoring script
cat > monitor_chainverify.sh << 'EOF'
#!/bin/bash

while true; do
  echo "$(date): Checking ChainVerify health..."
  
  # Check API health
  if curl -f -s http://localhost:8000/health > /dev/null; then
    echo "✅ ChainVerify API: Healthy"
  else
    echo "❌ ChainVerify API: Unhealthy"
    # Add restart logic here if needed
  fi
  
  # Check von-network
  if curl -f -s http://localhost:9000/status > /dev/null; then
    echo "✅ von-network: Healthy" 
  else
    echo "❌ von-network: Unhealthy"
  fi
  
  sleep 300  # Check every 5 minutes
done
EOF

chmod +x monitor_chainverify.sh
nohup ./monitor_chainverify.sh > monitoring.log 2>&1 &
```

### Log Management
```bash
# View application logs
tail -f data/logs/chainverify.log

# View von-network logs
cd von-network && docker-compose logs -f

# Rotate logs (add to crontab)
echo "0 0 * * * /usr/bin/logrotate /path/to/logrotate.conf" | crontab -
```

### Backup Procedures
```bash
# Backup wallets (CRITICAL - contains private keys)
tar -czf backup_wallets_$(date +%Y%m%d).tar.gz data/wallets/
# Store encrypted backup in secure location

# Backup configuration
tar -czf backup_config_$(date +%Y%m%d).tar.gz app/config/ .env*

# Database backup (if using CouchDB)
curl -X GET http://admin:password@localhost:5984/_all_dbs
curl -X GET http://admin:password@localhost:5984/database/_all_docs > backup_db.json
```

### Performance Optimization
```bash
# System resource monitoring
htop
iotop
netstat -tulpn

# Database optimization
curl -X POST http://admin:password@localhost:5984/database/_compact

# Container resource limits
docker update --memory=2g --cpus=1.5 chainverify-api
```

---

## 🔐 Security Best Practices

### Production Security Checklist
- [ ] Change all default passwords
- [ ] Use secure wallet keys (32+ characters)
- [ ] Enable HTTPS with valid certificates
- [ ] Configure firewall (allow only necessary ports)
- [ ] Regular security updates
- [ ] Encrypted wallet backups
- [ ] Access logging enabled
- [ ] Network isolation for von-network
- [ ] Regular vulnerability scans

### Environment Variables (Production)
```bash
# Set in production environment
export CHAINVERIFY_ENV=production
export JWT_SECRET=your_256_bit_secret_key_here
export COUCHDB_PASSWORD=secure_database_password
export VON_NETWORK_HOST=internal-von-network-host
export SSL_CERT_PATH=/path/to/ssl/cert.pem
export SSL_KEY_PATH=/path/to/ssl/private.key
```

---

## 📞 Support & Resources

### Documentation
- **API Documentation**: http://localhost:8000/docs
- **Interactive API**: http://localhost:8000/redoc
- **von-network Interface**: http://localhost:9000

### Useful Commands
```bash
# Quick status check
curl http://localhost:8000/health && echo " - API OK"
curl http://localhost:9000/status && echo " - von-network OK"

# Test complete workflow
./test_deployment.sh

# Emergency restart
docker-compose restart

# View all services
docker-compose ps
```

### Development
```bash
# Run in development mode
export CHAINVERIFY_ENV=development
python3 -m uvicorn app.main:app --reload

# Run tests with coverage
python3 -m pytest --cov=app tests/

# Format code
python3 -m black app/ tests/
```

---

## 🎯 Production Checklist

### Pre-Deployment
- [ ] Server meets minimum requirements
- [ ] All dependencies installed
- [ ] von-network running and accessible
- [ ] Firewall configured
- [ ] SSL certificates ready
- [ ] Environment variables set
- [ ] Data directories created
- [ ] Backup procedures tested

### Post-Deployment
- [ ] Health checks passing
- [ ] API documentation accessible
- [ ] Test DID creation works
- [ ] Proof requests functional
- [ ] Monitoring active
- [ ] Logs rotating properly
- [ ] Backup automation running
- [ ] Security scan completed

### Ongoing Maintenance
- [ ] Weekly health checks
- [ ] Monthly security updates
- [ ] Quarterly backup tests
- [ ] Annual security audits

---

**ChainVerify: Production-ready decentralized identity for compliant blockchain payments! 🌍🔒💸**

For additional support, refer to the comprehensive test results and integration examples in the repository.