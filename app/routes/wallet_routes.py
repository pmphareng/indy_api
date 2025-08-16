from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from app.services.wallet_service import WalletService

router = APIRouter(prefix="/wallet", tags=["wallet"])
wallet_service = WalletService()


class CreateWalletRequest(BaseModel):
    wallet_name: str
    wallet_key: str


@router.post("/create")
async def create_wallet(request: CreateWalletRequest):
    try:
        result = await wallet_service.create_wallet(request.wallet_name, request.wallet_key)
        return result
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/{wallet_id}")
async def get_wallet(wallet_id: str):
    try:
        result = await wallet_service.get_wallet(wallet_id)
        return result
    except Exception as e:
        raise HTTPException(status_code=404, detail=str(e))


@router.delete("/{wallet_id}")
async def delete_wallet(wallet_id: str):
    try:
        result = await wallet_service.delete_wallet(wallet_id)
        return result
    except Exception as e:
        raise HTTPException(status_code=404, detail=str(e))


@router.get("s")
async def list_wallets():
    try:
        result = await wallet_service.list_wallets()
        return result
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))