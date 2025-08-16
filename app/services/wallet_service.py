import httpx
from typing import Dict, Any
from dotenv import load_dotenv
import os

load_dotenv()  # Load environment variables from .env file

class WalletService:
    def __init__(self, wallet_name: str):
        self.von_network_url = os.getenv("VON_NETWORK_URL")
    
    async def create_wallet(self, wallet_name: str, wallet_key: str) -> Dict[str, Any]:
        async with httpx.AsyncClient() as client:
            payload = {
                "wallet_name": wallet_name,
                "wallet_key": wallet_key
            }
            response = await client.post(
                f"{self.von_network_url}/wallet/create",
                json=payload,
                headers={"Content-Type": "application/json"}
            )
            response.raise_for_status()
            return response.json()
