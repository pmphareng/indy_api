"""
Test suite for IndyDIDService
Tests DID creation, ledger operations, and Indy integration
"""
import pytest
import asyncio
import json
from datetime import datetime, timezone
from unittest.mock import AsyncMock, MagicMock, patch

# Mock Indy SDK for testing when not installed
try:
    import indy
    INDY_AVAILABLE = True
except ImportError:
    INDY_AVAILABLE = False

# Skip all tests if Indy SDK not available
pytestmark = pytest.mark.skipif(
    not INDY_AVAILABLE, 
    reason="Indy SDK not installed. Run: pip install python3-indy"
)

from app.utils.exceptions import ValidationError, CryptographicError


class TestIndyDIDService:
    
    @pytest.fixture
    def mock_indy_pool(self):
        """Mock Indy pool operations"""
        with patch('app.services.indy_did_service.pool') as mock_pool:
            mock_pool.create_pool_ledger_config = AsyncMock()
            mock_pool.open_pool_ledger = AsyncMock(return_value=123)  # mock pool handle
            mock_pool.close_pool_ledger = AsyncMock()
            yield mock_pool
    
    @pytest.fixture
    def mock_indy_wallet(self):
        """Mock Indy wallet operations"""
        with patch('app.services.indy_did_service.wallet') as mock_wallet:
            mock_wallet.create_wallet = AsyncMock()
            mock_wallet.open_wallet = AsyncMock(return_value=456)  # mock wallet handle
            mock_wallet.close_wallet = AsyncMock()
            yield mock_wallet
    
    @pytest.fixture
    def mock_indy_did(self):
        """Mock Indy DID operations"""
        with patch('app.services.indy_did_service.did') as mock_did:
            mock_did.create_and_store_my_did = AsyncMock(
                return_value=("did:indy:BzCbsNYhMrjHiqZDTUASHg", "verkey123")
            )
            mock_did.verify_signature = AsyncMock(return_value=True)
            yield mock_did
    
    @pytest.fixture
    def mock_indy_ledger(self):
        """Mock Indy ledger operations"""
        with patch('app.services.indy_did_service.ledger') as mock_ledger:
            mock_ledger.build_nym_request = AsyncMock(return_value="nym_request")
            mock_ledger.sign_and_submit_request = AsyncMock(
                return_value='{"op": "REPLY", "result": {"txn": {"data": {"dest": "did:indy:test"}}}}'
            )
            mock_ledger.build_get_nym_request = AsyncMock(return_value="get_nym_request")
            mock_ledger.submit_request = AsyncMock(
                return_value='{"result": {"data": "{\\"verkey\\": \\"verkey123\\", \\"role\\": \\"TRUSTEE\\"}"}}'
            )
            mock_ledger.build_schema_request = AsyncMock(return_value="schema_request")
            mock_ledger.build_cred_def_request = AsyncMock(return_value="cred_def_request")
            mock_ledger.build_get_schema_request = AsyncMock(return_value="get_schema_request")
            mock_ledger.parse_get_schema_response = AsyncMock(
                return_value=("schema_id", '{"name": "test_schema"}')
            )
            yield mock_ledger
    
    @pytest.fixture
    def mock_indy_anoncreds(self):
        """Mock Indy anoncreds operations"""
        with patch('app.services.indy_did_service.anoncreds') as mock_anoncreds:
            mock_anoncreds.issuer_create_schema = AsyncMock(
                return_value=("schema_id", '{"name": "test_schema"}')
            )
            mock_anoncreds.issuer_create_and_store_credential_def = AsyncMock(
                return_value=("cred_def_id", '{"cred_def": "data"}')
            )
            yield mock_anoncreds
    
    @pytest.fixture
    def mock_couchdb_service(self):
        """Mock CouchDB service"""
        mock_db = AsyncMock()
        mock_db.dbs = {"dids": "test_dids", "credentials": "test_credentials"}
        mock_db.create_database = AsyncMock(return_value=True)
        mock_db.store_document = AsyncMock(return_value=True)
        mock_db.get_document = AsyncMock(return_value=None)
        return mock_db
    
    @pytest.fixture
    def indy_service(self, mock_couchdb_service):
        """Create IndyDIDService with mocked dependencies"""
        with patch('app.services.indy_did_service.INDY_AVAILABLE', True):
            from app.services.indy_did_service import IndyDIDService
            service = IndyDIDService()
            service.db = mock_couchdb_service
            return service
    
    @pytest.mark.asyncio
    async def test_initialize_pool_success(self, indy_service, mock_indy_pool):
        """Test successful pool initialization"""
        await indy_service.initialize_pool()
        
        mock_indy_pool.create_pool_ledger_config.assert_called_once()
        mock_indy_pool.open_pool_ledger.assert_called_once()
        assert indy_service.pool_handle == 123
    
    @pytest.mark.asyncio
    async def test_initialize_pool_already_exists(self, indy_service, mock_indy_pool):
        """Test pool initialization when pool already exists"""
        from indy.error import IndyError
        
        # Mock pool creation failure (pool exists)
        mock_indy_pool.create_pool_ledger_config.side_effect = IndyError(error_code=306)
        
        await indy_service.initialize_pool()
        
        # Should still open the pool
        mock_indy_pool.open_pool_ledger.assert_called_once()
        assert indy_service.pool_handle == 123
    
    @pytest.mark.asyncio
    async def test_close_pool(self, indy_service, mock_indy_pool):
        """Test pool closure"""
        indy_service.pool_handle = 123
        
        await indy_service.close_pool()
        
        mock_indy_pool.close_pool_ledger.assert_called_once_with(123)
        assert indy_service.pool_handle is None
    
    @pytest.mark.asyncio
    async def test_create_wallet_success(self, indy_service, mock_indy_wallet):
        """Test successful wallet creation"""
        wallet_handle, wallet_key = await indy_service.create_wallet("test_wallet", "test_key")
        
        mock_indy_wallet.create_wallet.assert_called_once()
        mock_indy_wallet.open_wallet.assert_called_once()
        assert wallet_handle == 456
        assert wallet_key == "test_key"
    
    @pytest.mark.asyncio
    async def test_create_wallet_already_exists(self, indy_service, mock_indy_wallet):
        """Test wallet creation when wallet already exists"""
        from indy.error import IndyError
        
        # Mock wallet creation failure (wallet exists)
        mock_indy_wallet.create_wallet.side_effect = IndyError(error_code=203)
        
        wallet_handle, wallet_key = await indy_service.create_wallet("test_wallet", "test_key")
        
        # Should still open the wallet
        mock_indy_wallet.open_wallet.assert_called_once()
        assert wallet_handle == 456
    
    @pytest.mark.asyncio
    async def test_create_did_success(
        self, 
        indy_service, 
        mock_indy_did, 
        mock_indy_ledger,
        mock_couchdb_service
    ):
        """Test successful DID creation and ledger write"""
        indy_service.pool_handle = 123
        
        result = await indy_service.create_did(456)  # wallet_handle = 456
        
        # Verify DID creation
        mock_indy_did.create_and_store_my_did.assert_called_once()
        
        # Verify ledger write
        mock_indy_ledger.build_nym_request.assert_called_once()
        mock_indy_ledger.sign_and_submit_request.assert_called_once()
        
        # Verify CouchDB storage
        mock_couchdb_service.store_document.assert_called_once()
        
        # Verify result structure
        assert result["did"] == "did:indy:BzCbsNYhMrjHiqZDTUASHg"
        assert result["verkey"] == "verkey123"
        assert "created_at" in result
        assert "ledger_txn" in result
    
    @pytest.mark.asyncio
    async def test_create_did_with_seed(
        self,
        indy_service,
        mock_indy_did,
        mock_indy_ledger,
        mock_couchdb_service
    ):
        """Test DID creation with seed"""
        indy_service.pool_handle = 123
        
        await indy_service.create_did(456, seed="test_seed_12345678901234567890")
        
        # Verify seed was passed to DID creation
        call_args = mock_indy_did.create_and_store_my_did.call_args
        did_info = json.loads(call_args[0][1])
        assert "seed" in did_info
    
    @pytest.mark.asyncio
    async def test_get_did_from_ledger_success(self, indy_service, mock_indy_ledger):
        """Test successful DID retrieval from ledger"""
        indy_service.pool_handle = 123
        
        result = await indy_service.get_did_from_ledger("did:indy:test123")
        
        mock_indy_ledger.build_get_nym_request.assert_called_once()
        mock_indy_ledger.submit_request.assert_called_once()
        
        assert result["did"] == "did:indy:test123"
        assert result["verkey"] == "verkey123"
        assert result["from_ledger"] is True
    
    @pytest.mark.asyncio
    async def test_get_did_from_ledger_not_found(self, indy_service, mock_indy_ledger):
        """Test DID retrieval when DID not found"""
        indy_service.pool_handle = 123
        
        # Mock empty response
        mock_indy_ledger.submit_request.return_value = '{"result": {"data": null}}'
        
        result = await indy_service.get_did_from_ledger("did:indy:notfound")
        
        assert result is None
    
    @pytest.mark.asyncio
    async def test_verify_signature_success(self, indy_service, mock_indy_did, mock_indy_ledger):
        """Test successful signature verification"""
        indy_service.pool_handle = 123
        
        result = await indy_service.verify_signature(
            "did:indy:test123",
            "signature123",
            "test message"
        )
        
        # Should get DID from ledger first
        mock_indy_ledger.build_get_nym_request.assert_called_once()
        mock_indy_ledger.submit_request.assert_called_once()
        
        # Then verify signature
        mock_indy_did.verify_signature.assert_called_once()
        
        assert result is True
    
    @pytest.mark.asyncio
    async def test_verify_signature_did_not_found(self, indy_service, mock_indy_ledger):
        """Test signature verification when DID not found"""
        indy_service.pool_handle = 123
        
        # Mock DID not found
        mock_indy_ledger.submit_request.return_value = '{"result": {"data": null}}'
        
        result = await indy_service.verify_signature(
            "did:indy:notfound",
            "signature123",
            "test message"
        )
        
        assert result is False
    
    @pytest.mark.asyncio
    async def test_create_schema_success(
        self,
        indy_service,
        mock_indy_anoncreds,
        mock_indy_ledger
    ):
        """Test successful schema creation"""
        indy_service.pool_handle = 123
        
        result = await indy_service.create_schema(
            456,  # wallet_handle
            "did:indy:issuer123",
            "test_schema",
            "1.0",
            ["name", "age"]
        )
        
        mock_indy_anoncreds.issuer_create_schema.assert_called_once()
        mock_indy_ledger.build_schema_request.assert_called_once()
        mock_indy_ledger.sign_and_submit_request.assert_called_once()
        
        assert "schema_id" in result
        assert "schema_json" in result
        assert "ledger_response" in result
    
    @pytest.mark.asyncio
    async def test_create_credential_definition_success(
        self,
        indy_service,
        mock_indy_anoncreds,
        mock_indy_ledger
    ):
        """Test successful credential definition creation"""
        indy_service.pool_handle = 123
        
        result = await indy_service.create_credential_definition(
            456,  # wallet_handle
            "did:indy:issuer123",
            "schema_id_123"
        )
        
        # Should get schema from ledger first
        mock_indy_ledger.build_get_schema_request.assert_called_once()
        mock_indy_ledger.submit_request.assert_called_once()
        mock_indy_ledger.parse_get_schema_response.assert_called_once()
        
        # Then create credential definition
        mock_indy_anoncreds.issuer_create_and_store_credential_def.assert_called_once()
        mock_indy_ledger.build_cred_def_request.assert_called_once()
        mock_indy_ledger.sign_and_submit_request.assert_called()
        
        assert "cred_def_id" in result
        assert "cred_def_json" in result
        assert "ledger_response" in result
    
    @pytest.mark.asyncio
    async def test_context_manager(self, indy_service, mock_indy_pool):
        """Test async context manager functionality"""
        async with indy_service:
            assert indy_service.pool_handle == 123
        
        mock_indy_pool.open_pool_ledger.assert_called_once()
        mock_indy_pool.close_pool_ledger.assert_called_once_with(123)
    
    @pytest.mark.asyncio
    async def test_create_did_indy_error(self, indy_service, mock_indy_did):
        """Test DID creation with Indy error"""
        from indy.error import IndyError
        
        indy_service.pool_handle = 123
        mock_indy_did.create_and_store_my_did.side_effect = IndyError(error_code=999)
        
        with pytest.raises(CryptographicError) as exc_info:
            await indy_service.create_did(456)
        
        assert "Failed to create Indy DID" in str(exc_info.value)
        assert exc_info.value.details["indy_error_code"] == 999
    
    @pytest.mark.asyncio
    async def test_create_wallet_indy_error(self, indy_service, mock_indy_wallet):
        """Test wallet creation with Indy error"""
        from indy.error import IndyError
        
        # Mock unknown error
        mock_indy_wallet.create_wallet.side_effect = IndyError(error_code=999)
        
        with pytest.raises(CryptographicError) as exc_info:
            await indy_service.create_wallet("test_wallet", "test_key")
        
        assert "Failed to create Indy wallet" in str(exc_info.value)
        assert exc_info.value.details["wallet_id"] == "test_wallet"


if __name__ == "__main__":
    pytest.main([__file__])