from .wallet_routes import router as wallet_router
from .did_routes import router as did_router

__all__ = ["wallet_router", "did_router"]