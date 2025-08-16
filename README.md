# DID & Verifiable Credentials API

FastAPI application for DIDs and verifiable credentials using von-network and CouchDB.

## Architecture

- **Services**: Modular wallet, issuer, verifier, and ledger services
- **Database**: CouchDB for credential and schema storage
- **Ledger**: Hyperledger Indy via von-network

## API Endpoints

### DID Operations
- `POST /did/create` - Create a new DID
- `GET /did/{did}` - Get DID information

### Credential Operations  
- `POST /credentials/schema/create` - Create credential schema
- `POST /credentials/issue` - Issue credential to DID
- `POST /credentials/request-proof` - Request proof of credentials
- `POST /credentials/verify-proof` - Verify submitted proof

