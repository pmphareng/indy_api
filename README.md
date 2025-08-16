# ChainVerify

**Production-ready decentralized identity verification for blockchain payments**

ChainVerify enables KYC-compliant cryptocurrency payments through Hyperledger Indy-based identity verification and zero-knowledge proofs.

## 🚀 Quick Start

### Docker (Recommended)
```bash
# Build and run
docker build -t chainverify .
docker-compose up -d

# Test API
curl http://localhost:8000/health
curl http://localhost:8000/docs  # Interactive API documentation
```

### Manual Setup
```bash
# Install dependencies
pip install -r requirements.txt
pip install -r requirements_indy.txt

# Start von-network (in separate terminal)
git clone https://github.com/bcgov/von-network.git
cd von-network && ./manage start

# Start ChainVerify
./start_production.sh
```

## 📡 Core Features

- **DID Management**: Create and manage decentralized identities
- **KYC Credentials**: Issue and verify compliance credentials
- **Payment Authorization**: Zero-knowledge proof-based payment verification
- **Smart Contract Integration**: Ready for blockchain payment gateways

## 🔧 Architecture

- **Services**: Modular DID, wallet, issuer, and verifier services
- **Database**: CouchDB for metadata storage
- **Ledger**: Hyperledger Indy via von-network
- **API**: FastAPI with comprehensive OpenAPI documentation

## 📖 Documentation

- **API Docs**: http://localhost:8000/docs (when running)
- **Full Deployment Guide**: [DEPLOYMENT_GUIDE.md](DEPLOYMENT_GUIDE.md)
- **Smart Contract**: [contracts/PaymentGateway.sol](contracts/PaymentGateway.sol)

## 🧪 Testing

```bash
# Run test suite
python3 -m pytest tests/ -v

# Docker testing
docker exec -it chainverify-api pytest tests/
```

## 🌍 Production Deployment

See [DEPLOYMENT_GUIDE.md](DEPLOYMENT_GUIDE.md) for complete production deployment instructions including:

- Ubuntu/Linux server setup
- Hyperledger Indy SDK installation
- von-network configuration
- Security best practices
- Monitoring and maintenance

---

**ChainVerify: Compliant decentralized payments through verifiable identity** 🔒💸