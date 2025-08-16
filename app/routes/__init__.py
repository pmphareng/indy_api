# Old W3C routes removed - only Indy routes remain
from .indy_routes import router as indy_router
from .indy_production_routes import router as production_router

__all__ = ["indy_router", "production_router"]