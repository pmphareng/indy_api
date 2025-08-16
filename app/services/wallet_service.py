import httpx
from typing import Dict, Any
from dotenv import load_dotenv
import os

load_dotenv()  # Load environment variables from .env file

class WalletService:
    def __init__(self):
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

    async def get_wallet(self, wallet_id: str) -> Dict[str, Any]:
        async with httpx.AsyncClient() as client:
            response = await client.get(
                f"{self.von_network_url}/wallet/{wallet_id}",
                headers={"Content-Type": "application/json"}
            )
            response.raise_for_status()
            return response.json()

    async def delete_wallet(self, wallet_id: str) -> Dict[str, Any]:
        async with httpx.AsyncClient() as client:
            response = await client.delete(
                f"{self.von_network_url}/wallet/{wallet_id}",
                headers={"Content-Type": "application/json"}
            )
            response.raise_for_status()
            return response.json()

    async def list_wallets(self) -> Dict[str, Any]:
        async with httpx.AsyncClient() as client:
            response = await client.get(
                f"{self.von_network_url}/wallets",
                headers={"Content-Type": "application/json"}
            )
            response.raise_for_status()
            return response.json()