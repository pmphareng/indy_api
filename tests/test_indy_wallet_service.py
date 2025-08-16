"""
Test suite for IndyWalletService
Tests wallet management, credential storage, and proof creation
"""
import pytest
import asyncio
import json
from datetime import datetime, timezone
from unittest.mock import AsyncMock, MagicMock, patch

from app.services.indy_wallet_service import IndyWalletService
from app.utils.exceptions import ValidationError, CryptographicError


class TestIndyWalletService:
    
    @pytest.fixture
    def mock_indy_wallet(self):
        """Mock Indy wallet operations"""
        with patch('app.services.indy_wallet_service.wallet') as mock_wallet:
            mock_wallet.create_wallet = AsyncMock()
            mock_wallet.open_wallet = AsyncMock(return_value=123)  # mock wallet handle
            mock_wallet.close_wallet = AsyncMock()
            mock_wallet.delete_wallet = AsyncMock()
            yield mock_wallet
    
    @pytest.fixture
    def mock_indy_anoncreds(self):
        """Mock Indy anoncreds operations"""
        with patch('app.services.indy_wallet_service.anoncreds') as mock_anoncreds:
            mock_anoncreds.prover_store_credential = AsyncMock()
            mock_anoncreds.prover_get_credentials = AsyncMock(
                return_value='[{"cred_id": "cred123", "attrs": {"name": "test"}}]'
            )
            mock_anoncreds.prover_get_credentials_for_proof_req = AsyncMock(
                return_value='{"cred123": {"attrs": {"name": "test"}}}'
            )
            mock_anoncreds.prover_create_proof = AsyncMock(
                return_value='{"proof": "test_proof_data"}'
            )
            mock_anoncreds.issuer_create_credential_offer = AsyncMock(
                return_value='{"cred_offer": "test_offer"}'
            )
            mock_anoncreds.issuer_create_credential = AsyncMock(
                return_value=('{"credential": "test_cred"}', None, None)
            )
            yield mock_anoncreds
    
    @pytest.fixture
    def mock_indy_did_service(self):
        """Mock IndyDIDService"""
        mock_service = AsyncMock()
        mock_service.create_wallet = AsyncMock(return_value=(123, "wallet_key"))
        return mock_service
    
    @pytest.fixture
    def mock_couchdb_service(self):
        """Mock CouchDB service"""
        mock_db = AsyncMock()
        mock_db.dbs = {"wallets": "test_wallets", "credentials": "test_credentials"}
        mock_db.create_database = AsyncMock(return_value=True)
        mock_db.store_document = AsyncMock(return_value=True)
        mock_db.get_document = AsyncMock(return_value={"wallet_id": "test_wallet"})
        mock_db.delete_document = AsyncMock(return_value=True)
        return mock_db
    
    @pytest.fixture
    def wallet_service(self, mock_indy_did_service, mock_couchdb_service):
        """Create IndyWalletService with mocked dependencies"""
        service = IndyWalletService()
        service.indy_service = mock_indy_did_service
        service.db = mock_couchdb_service
        return service
    
    @pytest.mark.asyncio
    async def test_create_wallet_success(self, wallet_service, mock_indy_did_service, mock_couchdb_service):
        """Test successful wallet creation"""
        result = await wallet_service.create_wallet("user123", "wallet_key")
        
        # Verify wallet creation via Indy service
        mock_indy_did_service.create_wallet.assert_called_once_with("wallet_user123", "wallet_key")
        
        # Verify metadata storage
        mock_couchdb_service.store_document.assert_called_once()
        
        # Verify result structure
        assert result["wallet_id"] == "wallet_user123"
        assert result["wallet_handle"] == 123
        assert result["wallet_key"] == "wallet_key"
        assert "created_at" in result
        assert "warning" in result
    
    @pytest.mark.asyncio
    async def test_open_wallet_success(self, wallet_service, mock_indy_wallet):
        """Test successful wallet opening"""
        wallet_handle = await wallet_service.open_wallet("test_wallet", "test_key")
        
        mock_indy_wallet.open_wallet.assert_called_once()
        assert wallet_handle == 123
    
    @pytest.mark.asyncio
    async def test_open_wallet_indy_error(self, wallet_service, mock_indy_wallet):
        """Test wallet opening with Indy error"""
        from indy.error import IndyError
        
        mock_indy_wallet.open_wallet.side_effect = IndyError(error_code=212)
        
        with pytest.raises(CryptographicError) as exc_info:
            await wallet_service.open_wallet("test_wallet", "wrong_key")
        
        assert "Failed to open wallet" in str(exc_info.value)
        assert exc_info.value.details["wallet_id"] == "test_wallet"
        assert exc_info.value.details["error_code"] == 212
    
    @pytest.mark.asyncio
    async def test_close_wallet_success(self, wallet_service, mock_indy_wallet):
        """Test successful wallet closing"""
        await wallet_service.close_wallet(123)
        
        mock_indy_wallet.close_wallet.assert_called_once_with(123)
    
    @pytest.mark.asyncio
    async def test_store_credential_success(self, wallet_service, mock_indy_anoncreds):
        """Test successful credential storage"""
        result = await wallet_service.store_credential(
            123,  # wallet_handle
            "cred123",
            '{"credential": "data"}'
        )
        
        mock_indy_anoncreds.prover_store_credential.assert_called_once_with(
            123,
            "cred123",
            None,
            '{"credential": "data"}',
            None,
            None
        )
        assert result is True
    
    @pytest.mark.asyncio
    async def test_store_credential_indy_error(self, wallet_service, mock_indy_anoncreds):
        """Test credential storage with Indy error"""
        from indy.error import IndyError
        
        mock_indy_anoncreds.prover_store_credential.side_effect = IndyError(error_code=999)
        
        result = await wallet_service.store_credential(123, "cred123", '{"credential": "data"}')
        
        assert result is False
    
    @pytest.mark.asyncio
    async def test_get_credentials_success(self, wallet_service, mock_indy_anoncreds):
        """Test successful credential retrieval"""
        credentials = await wallet_service.get_credentials(123)
        
        mock_indy_anoncreds.prover_get_credentials.assert_called_once_with(123, "{}")
        assert len(credentials) == 1
        assert credentials[0]["cred_id"] == "cred123"
    
    @pytest.mark.asyncio
    async def test_get_credentials_indy_error(self, wallet_service, mock_indy_anoncreds):
        """Test credential retrieval with Indy error"""
        from indy.error import IndyError
        
        mock_indy_anoncreds.prover_get_credentials.side_effect = IndyError(error_code=999)
        
        credentials = await wallet_service.get_credentials(123)
        
        assert credentials == []
    
    @pytest.mark.asyncio
    async def test_create_proof_success(self, wallet_service, mock_indy_anoncreds):
        """Test successful proof creation"""
        proof_req = {
            "name": "test_proof",
            "version": "1.0",
            "requested_attributes": {
                "attr1": {"name": "name"}
            }
        }
        requested_creds = {
            "self_attested_attributes": {},
            "requested_attributes": {"attr1": {"cred_id": "cred123"}}
        }
        
        proof_json = await wallet_service.create_proof(123, proof_req, requested_creds)
        
        mock_indy_anoncreds.prover_get_credentials_for_proof_req.assert_called_once()
        mock_indy_anoncreds.prover_create_proof.assert_called_once()
        
        assert '"proof": "test_proof_data"' in proof_json
    
    @pytest.mark.asyncio
    async def test_create_proof_indy_error(self, wallet_service, mock_indy_anoncreds):
        """Test proof creation with Indy error"""
        from indy.error import IndyError
        
        mock_indy_anoncreds.prover_create_proof.side_effect = IndyError(error_code=999)
        
        with pytest.raises(CryptographicError) as exc_info:
            await wallet_service.create_proof(123, {}, {})
        
        assert "Failed to create proof" in str(exc_info.value)
        assert exc_info.value.details["error_code"] == 999
    
    @pytest.mark.asyncio
    async def test_issue_credential_success(
        self, 
        wallet_service, 
        mock_indy_anoncreds,
        mock_couchdb_service
    ):
        """Test successful credential issuance"""
        cred_values = {
            "name": "Alice Johnson",
            "age": "30"
        }
        
        result = await wallet_service.issue_credential(
            123,  # issuer_wallet_handle
            "did:indy:issuer123",
            "cred_def_123",
            cred_values,
            "did:indy:holder123"
        )
        
        # Verify credential offer creation
        mock_indy_anoncreds.issuer_create_credential_offer.assert_called_once()
        
        # Verify credential issuance
        mock_indy_anoncreds.issuer_create_credential.assert_called_once()
        
        # Verify metadata storage
        mock_couchdb_service.store_document.assert_called_once()
        
        # Verify result structure
        assert "credential_id" in result
        assert "credential" in result
        assert "cred_offer" in result
        assert "issued_at" in result
        assert result["credential"] == '{"credential": "test_cred"}'
    
    @pytest.mark.asyncio
    async def test_issue_credential_indy_error(self, wallet_service, mock_indy_anoncreds):
        """Test credential issuance with Indy error"""
        from indy.error import IndyError
        
        mock_indy_anoncreds.issuer_create_credential.side_effect = IndyError(error_code=999)
        
        with pytest.raises(ValidationError) as exc_info:
            await wallet_service.issue_credential(123, "issuer", "cred_def", {}, "holder")
        
        assert "Failed to issue credential" in str(exc_info.value)
        assert exc_info.value.details["error_code"] == 999
    
    @pytest.mark.asyncio
    async def test_get_wallet_metadata_success(self, wallet_service, mock_couchdb_service):
        """Test successful wallet metadata retrieval"""
        metadata = await wallet_service.get_wallet_metadata("test_wallet")
        
        mock_couchdb_service.get_document.assert_called_once_with("test_wallets", "test_wallet")
        assert metadata["wallet_id"] == "test_wallet"
    
    @pytest.mark.asyncio
    async def test_delete_wallet_success(self, wallet_service, mock_indy_wallet, mock_couchdb_service):
        """Test successful wallet deletion"""
        result = await wallet_service.delete_wallet("test_wallet", "test_key")
        
        mock_indy_wallet.delete_wallet.assert_called_once()
        mock_couchdb_service.delete_document.assert_called_once_with("test_wallets", "test_wallet")
        assert result is True
    
    @pytest.mark.asyncio
    async def test_delete_wallet_indy_error(self, wallet_service, mock_indy_wallet):
        """Test wallet deletion with Indy error"""
        from indy.error import IndyError
        
        mock_indy_wallet.delete_wallet.side_effect = IndyError(error_code=999)
        
        result = await wallet_service.delete_wallet("test_wallet", "test_key")
        
        assert result is False
    
    @pytest.mark.asyncio
    async def test_wallet_service_integration(self, wallet_service, mock_indy_anoncreds):
        """Test complete wallet service workflow"""
        # Create wallet
        wallet_result = await wallet_service.create_wallet("integration_user")
        wallet_handle = wallet_result["wallet_handle"]
        
        # Store credential
        store_result = await wallet_service.store_credential(
            wallet_handle,
            "integration_cred",
            '{"credential": "integration_data"}'
        )
        assert store_result is True
        
        # Get credentials
        credentials = await wallet_service.get_credentials(wallet_handle)
        assert len(credentials) > 0
        
        # Create proof
        proof_req = {"name": "integration_proof", "version": "1.0", "requested_attributes": {}}
        requested_creds = {"self_attested_attributes": {}, "requested_attributes": {}}
        
        proof = await wallet_service.create_proof(wallet_handle, proof_req, requested_creds)
        assert "proof" in proof
        
        # Close wallet
        await wallet_service.close_wallet(wallet_handle)


if __name__ == "__main__":
    pytest.main([__file__])