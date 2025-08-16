"""
Test suite for IndyIssuerService
Tests issuer setup, KYC schema creation, and credential issuance
"""
import pytest
import asyncio
import json
from datetime import datetime, timezone
from unittest.mock import AsyncMock, MagicMock, patch

from app.services.indy_issuer_service import IndyIssuerService
from app.utils.exceptions import ValidationError, CryptographicError


class TestIndyIssuerService:
    
    @pytest.fixture
    def mock_indy_did_service(self):
        """Mock IndyDIDService"""
        mock_service = AsyncMock()
        mock_service.initialize_pool = AsyncMock()
        mock_service.create_did = AsyncMock(return_value={
            "did": "did:indy:issuer123",
            "verkey": "verkey123",
            "created_at": "2024-01-01T00:00:00Z"
        })
        mock_service.create_schema = AsyncMock(return_value={
            "schema_id": "did:indy:issuer123:2:KYC_Payment_Auth:1.0",
            "schema_json": {"name": "KYC_Payment_Auth", "version": "1.0"},
            "ledger_response": {"op": "REPLY"}
        })
        mock_service.create_credential_definition = AsyncMock(return_value={
            "cred_def_id": "did:indy:issuer123:3:CL:123:kyc_payment",
            "cred_def_json": {"cred_def": "data"},
            "ledger_response": {"op": "REPLY"}
        })
        return mock_service
    
    @pytest.fixture
    def mock_indy_wallet_service(self):
        """Mock IndyWalletService"""
        mock_service = AsyncMock()
        mock_service.create_wallet = AsyncMock(return_value={
            "wallet_id": "wallet_issuer123",
            "wallet_handle": 123,
            "wallet_key": "issuer_key",
            "created_at": "2024-01-01T00:00:00Z"
        })
        return mock_service
    
    @pytest.fixture
    def mock_ledger_service(self):
        """Mock LedgerService"""
        mock_service = AsyncMock()
        mock_service.record_credential_issuance = AsyncMock(return_value="tx_123")
        mock_service.record_transaction = AsyncMock(return_value="tx_456")
        mock_service.get_transactions_by_actor = AsyncMock(return_value=[
            {
                "type": "credential_issued",
                "target_resource": "cred_123",
                "data": {"subject_did": "did:indy:holder123"},
                "timestamp": "2024-01-01T00:00:00Z",
                "transaction_id": "tx_123"
            }
        ])
        return mock_service
    
    @pytest.fixture
    def mock_indy_anoncreds(self):
        """Mock Indy anoncreds operations"""
        with patch('app.services.indy_issuer_service.anoncreds') as mock_anoncreds:
            mock_anoncreds.issuer_create_credential_offer = AsyncMock(
                return_value='{"cred_offer": "test_offer"}'
            )
            mock_anoncreds.issuer_create_credential = AsyncMock(
                return_value=('{"credential": "test_credential_data"}', None, None)
            )
            yield mock_anoncreds
    
    @pytest.fixture
    def mock_couchdb_service(self):
        """Mock CouchDB service"""
        mock_db = AsyncMock()
        mock_db.dbs = {"credentials": "test_credentials"}
        mock_db.create_database = AsyncMock(return_value=True)
        mock_db.store_document = AsyncMock(return_value=True)
        return mock_db
    
    @pytest.fixture
    def issuer_service(
        self, 
        mock_indy_did_service,
        mock_indy_wallet_service, 
        mock_ledger_service,
        mock_couchdb_service
    ):
        """Create IndyIssuerService with mocked dependencies"""
        service = IndyIssuerService()
        service.indy_service = mock_indy_did_service
        service.wallet_service = mock_indy_wallet_service
        service.ledger_service = mock_ledger_service
        # Patch the CouchDB service that would be created in wallet_service
        service.wallet_service.db = mock_couchdb_service
        return service
    
    @pytest.mark.asyncio
    async def test_setup_issuer_success(
        self, 
        issuer_service,
        mock_indy_did_service,
        mock_indy_wallet_service
    ):
        """Test successful issuer setup"""
        result = await issuer_service.setup_issuer("TrustBank_KYC", "issuer_key")
        
        # Verify pool initialization
        mock_indy_did_service.initialize_pool.assert_called_once()
        
        # Verify wallet creation
        mock_indy_wallet_service.create_wallet.assert_called_once_with("TrustBank_KYC", "issuer_key")
        
        # Verify DID creation
        mock_indy_did_service.create_did.assert_called_once_with(123)
        
        # Verify result structure
        assert result["issuer_name"] == "TrustBank_KYC"
        assert result["issuer_did"] == "did:indy:issuer123"
        assert result["wallet_id"] == "wallet_issuer123"
        assert result["wallet_key"] == "issuer_key"
        assert result["verkey"] == "verkey123"
        assert result["status"] == "active"
        assert "created_at" in result
    
    @pytest.mark.asyncio
    async def test_create_kyc_schema_success(
        self,
        issuer_service,
        mock_indy_did_service
    ):
        """Test successful KYC schema creation"""
        result = await issuer_service.create_kyc_schema(123, "did:indy:issuer123")
        
        # Verify schema creation
        mock_indy_did_service.create_schema.assert_called_once()
        schema_call = mock_indy_did_service.create_schema.call_args
        
        # Check schema parameters
        assert schema_call[0][1] == "did:indy:issuer123"  # issuer_did
        assert schema_call[0][2] == "KYC_Payment_Auth"   # schema_name
        assert schema_call[0][3] == "1.0"                # schema_version
        
        # Check KYC attributes
        attributes = schema_call[0][4]
        expected_attrs = [
            "full_name", "date_of_birth", "nationality", "kyc_level",
            "verification_date", "risk_score", "jurisdiction", "max_transaction_limit"
        ]
        for attr in expected_attrs:
            assert attr in attributes
        
        # Verify credential definition creation
        mock_indy_did_service.create_credential_definition.assert_called_once()
        
        # Verify result structure
        assert "schema" in result
        assert "credential_definition" in result
        assert "attributes" in result
        assert result["attributes"] == attributes
    
    @pytest.mark.asyncio
    async def test_issue_kyc_credential_success(
        self,
        issuer_service,
        mock_indy_anoncreds,
        mock_ledger_service
    ):
        """Test successful KYC credential issuance"""
        kyc_data = {
            "full_name": "Alice Johnson",
            "kyc_level": "enhanced",
            "verification_date": "2024-01-01",
            "risk_score": "low",
            "jurisdiction": "US",
            "max_transaction_limit": "10000"
        }
        
        result = await issuer_service.issue_kyc_credential(
            123,  # issuer_wallet_handle
            "did:indy:issuer123",
            "cred_def_123",
            "did:indy:holder123",
            kyc_data
        )
        
        # Verify credential offer creation
        mock_indy_anoncreds.issuer_create_credential_offer.assert_called_once_with(
            123, "cred_def_123"
        )
        
        # Verify credential issuance
        mock_indy_anoncreds.issuer_create_credential.assert_called_once()
        
        # Verify ledger recording
        mock_ledger_service.record_credential_issuance.assert_called_once()
        
        # Verify result structure
        assert "credential_id" in result
        assert "credential" in result
        assert "cred_offer" in result
        assert "holder_did" in result
        assert "issuer_did" in result
        assert "kyc_level" in result
        assert "max_transaction_limit" in result
        assert "issued_at" in result
        
        assert result["holder_did"] == "did:indy:holder123"
        assert result["issuer_did"] == "did:indy:issuer123"
        assert result["kyc_level"] == "enhanced"
        assert result["max_transaction_limit"] == "10000"
    
    @pytest.mark.asyncio
    async def test_issue_kyc_credential_missing_fields(self, issuer_service):
        """Test KYC credential issuance with missing required fields"""
        incomplete_kyc_data = {
            "full_name": "Alice Johnson",
            # Missing required fields
        }
        
        with pytest.raises(ValidationError) as exc_info:
            await issuer_service.issue_kyc_credential(
                123, "issuer", "cred_def", "holder", incomplete_kyc_data
            )
        
        assert "Missing required KYC field" in str(exc_info.value)
    
    @pytest.mark.asyncio
    async def test_issue_kyc_credential_indy_error(self, issuer_service, mock_indy_anoncreds):
        """Test KYC credential issuance with Indy error"""
        from indy.error import IndyError
        
        mock_indy_anoncreds.issuer_create_credential_offer.side_effect = IndyError(error_code=999)
        
        kyc_data = {
            "full_name": "Alice Johnson",
            "kyc_level": "basic",
            "verification_date": "2024-01-01",
            "risk_score": "low",
            "jurisdiction": "US",
            "max_transaction_limit": "1000"
        }
        
        with pytest.raises(CryptographicError) as exc_info:
            await issuer_service.issue_kyc_credential(123, "issuer", "cred_def", "holder", kyc_data)
        
        assert "Failed to issue KYC credential" in str(exc_info.value)
        assert exc_info.value.details["indy_error_code"] == 999
    
    @pytest.mark.asyncio
    async def test_revoke_credential_success(self, issuer_service, mock_ledger_service):
        """Test successful credential revocation"""
        result = await issuer_service.revoke_credential(
            123,  # issuer_wallet_handle
            "did:indy:issuer123",
            "cred_123",
            "fraud_detected"
        )
        
        # Verify ledger recording
        mock_ledger_service.record_transaction.assert_called_once()
        
        assert result is True
    
    @pytest.mark.asyncio
    async def test_get_issued_credentials_success(self, issuer_service, mock_ledger_service):
        """Test successful retrieval of issued credentials"""
        result = await issuer_service.get_issued_credentials("did:indy:issuer123", 10)
        
        # Verify ledger query
        mock_ledger_service.get_transactions_by_actor.assert_called_once_with(
            "did:indy:issuer123",
            "demo_signature",
            "demo_message", 
            10
        )
        
        # Verify result structure
        assert len(result) == 1
        assert result[0]["credential_id"] == "cred_123"
        assert result[0]["holder_did"] == "did:indy:holder123"
        assert "issued_at" in result[0]
        assert "transaction_id" in result[0]
    
    @pytest.mark.asyncio
    async def test_create_demo_kyc_data_basic(self, issuer_service):
        """Test demo KYC data creation for basic level"""
        kyc_data = await issuer_service.create_demo_kyc_data("Alice Johnson", "basic")
        
        assert kyc_data["full_name"] == "Alice Johnson"
        assert kyc_data["kyc_level"] == "basic"
        assert kyc_data["max_transaction_limit"] == "1000"
        assert kyc_data["nationality"] == "US"
        assert kyc_data["risk_score"] == "low"
        assert kyc_data["jurisdiction"] == "US"
        assert "verification_date" in kyc_data
    
    @pytest.mark.asyncio
    async def test_create_demo_kyc_data_enhanced(self, issuer_service):
        """Test demo KYC data creation for enhanced level"""
        kyc_data = await issuer_service.create_demo_kyc_data("Bob Smith", "enhanced")
        
        assert kyc_data["full_name"] == "Bob Smith"
        assert kyc_data["kyc_level"] == "enhanced"
        assert kyc_data["max_transaction_limit"] == "10000"
    
    @pytest.mark.asyncio
    async def test_create_demo_kyc_data_premium(self, issuer_service):
        """Test demo KYC data creation for premium level"""
        kyc_data = await issuer_service.create_demo_kyc_data("Carol White", "premium")
        
        assert kyc_data["full_name"] == "Carol White"
        assert kyc_data["kyc_level"] == "premium"
        assert kyc_data["max_transaction_limit"] == "100000"
    
    @pytest.mark.asyncio
    async def test_complete_issuer_workflow(
        self,
        issuer_service,
        mock_indy_did_service,
        mock_indy_wallet_service,
        mock_indy_anoncreds,
        mock_ledger_service
    ):
        """Test complete issuer workflow from setup to credential issuance"""
        
        # Step 1: Setup issuer
        issuer_info = await issuer_service.setup_issuer("CompleteTest_Bank")
        assert issuer_info["issuer_name"] == "CompleteTest_Bank"
        
        # Step 2: Create KYC schema
        schema_result = await issuer_service.create_kyc_schema(
            issuer_info["wallet_handle"],
            issuer_info["issuer_did"]
        )
        assert "schema" in schema_result
        assert "credential_definition" in schema_result
        
        # Step 3: Create demo KYC data
        kyc_data = await issuer_service.create_demo_kyc_data("Test User", "enhanced")
        
        # Step 4: Issue credential
        credential_result = await issuer_service.issue_kyc_credential(
            issuer_info["wallet_handle"],
            issuer_info["issuer_did"],
            schema_result["credential_definition"]["cred_def_id"],
            "did:indy:testuser123",
            kyc_data
        )
        
        assert credential_result["kyc_level"] == "enhanced"
        assert credential_result["max_transaction_limit"] == "10000"
        
        # Step 5: Get issued credentials
        issued_creds = await issuer_service.get_issued_credentials(issuer_info["issuer_did"])
        assert len(issued_creds) == 1
        
        # Step 6: Revoke credential (if needed)
        revoke_result = await issuer_service.revoke_credential(
            issuer_info["wallet_handle"],
            issuer_info["issuer_did"],
            credential_result["credential_id"],
            "test_revocation"
        )
        assert revoke_result is True


if __name__ == "__main__":
    pytest.main([__file__])