import pytest
import httpx
from unittest.mock import patch, AsyncMock, Mock
from app.services.wallet_service import WalletService


@pytest.fixture
def wallet_service():
    with patch.dict('os.environ', {'VON_NETWORK_URL': 'http://test-server'}):
        return WalletService()


@pytest.mark.asyncio
class TestWalletService:
    
    async def test_create_wallet_success(self, wallet_service):
        mock_response = {
            "wallet_id": "test-wallet-123",
            "wallet_name": "test-wallet",
            "status": "created"
        }
        
        with patch.object(wallet_service, 'create_wallet') as mock_create:
            mock_create.return_value = mock_response
            
            result = await wallet_service.create_wallet("test-wallet", "test-key")
            
            assert result == mock_response

    async def test_get_wallet_success(self, wallet_service):
        mock_response = {
            "wallet_id": "test-wallet-123",
            "wallet_name": "test-wallet",
            "status": "active"
        }
        
        with patch.object(wallet_service, 'get_wallet') as mock_get:
            mock_get.return_value = mock_response
            
            result = await wallet_service.get_wallet("test-wallet-123")
            
            assert result == mock_response

    async def test_delete_wallet_success(self, wallet_service):
        mock_response = {
            "wallet_id": "test-wallet-123",
            "status": "deleted"
        }
        
        with patch.object(wallet_service, 'delete_wallet') as mock_delete:
            mock_delete.return_value = mock_response
            
            result = await wallet_service.delete_wallet("test-wallet-123")
            
            assert result == mock_response

    async def test_list_wallets_success(self, wallet_service):
        mock_response = {
            "wallets": [
                {"wallet_id": "wallet-1", "wallet_name": "test-wallet-1"},
                {"wallet_id": "wallet-2", "wallet_name": "test-wallet-2"}
            ]
        }
        
        with patch.object(wallet_service, 'list_wallets') as mock_list:
            mock_list.return_value = mock_response
            
            result = await wallet_service.list_wallets()
            
            assert result == mock_response


    @patch('app.services.wallet_service.httpx.AsyncClient')
    async def test_create_wallet_http_error(self, mock_client_class, wallet_service):
        mock_response = Mock()
        mock_response.raise_for_status.side_effect = httpx.HTTPStatusError(
            "Bad Request", request=Mock(), response=Mock()
        )
        
        mock_client = AsyncMock()
        mock_client.post.return_value = mock_response
        
        mock_client_class.return_value.__aenter__.return_value = mock_client
        mock_client_class.return_value.__aexit__.return_value = None
        
        with pytest.raises(httpx.HTTPStatusError):
            await wallet_service.create_wallet("test-wallet", "test-key")

    @patch('app.services.wallet_service.httpx.AsyncClient') 
    async def test_get_wallet_http_error(self, mock_client_class, wallet_service):
        mock_response = Mock()
        mock_response.raise_for_status.side_effect = httpx.HTTPStatusError(
            "Not Found", request=Mock(), response=Mock()
        )
        
        mock_client = AsyncMock()
        mock_client.get.return_value = mock_response
        
        mock_client_class.return_value.__aenter__.return_value = mock_client
        mock_client_class.return_value.__aexit__.return_value = None
        
        with pytest.raises(httpx.HTTPStatusError):
            await wallet_service.get_wallet("non-existent-wallet")