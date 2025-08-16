from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
import logging
import time
from .config import settings
from .routes.wallet_routes import router as wallet_router
from .routes.did_routes import router as did_router
from .routes.ledger_routes import router as ledger_router
from .middleware.error_middleware import ErrorHandlingMiddleware

# Configure logging
logging.basicConfig(
    level=logging.INFO if not settings.debug else logging.DEBUG,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s"
)

logger = logging.getLogger(__name__)

app = FastAPI(
    title="ChainVerify API",
    version="1.0.0",
    description="Decentralized Identity Verification and Wallet Management API",
    debug=settings.debug
)

# Add error handling middleware first
app.add_middleware(ErrorHandlingMiddleware, include_debug_info=settings.debug)

# Add CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"] if settings.debug else [],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# Request logging middleware (simplified since error middleware handles exceptions)
@app.middleware("http")
async def log_requests(request: Request, call_next):
    start_time = time.time()
    
    # Log request
    logger.info(f"Request: {request.method} {request.url}")
    
    response = await call_next(request)
    process_time = time.time() - start_time
    
    # Log response
    logger.info(
        f"Response: {response.status_code} - {process_time:.4f}s"
    )
    
    response.headers["X-Process-Time"] = str(process_time)
    return response


# Include routers
app.include_router(wallet_router, prefix="/api/v1")
app.include_router(did_router, prefix="/api/v1")
app.include_router(ledger_router, prefix="/api/v1")


@app.get("/")
async def root():
    """Root endpoint with API information"""
    return {
        "message": "ChainVerify API is running",
        "version": "1.0.0",
        "environment": settings.app_env,
        "docs": "/docs",
        "redoc": "/redoc",
        "health": "/health"
    }


@app.get("/health")
async def health_check():
    """Health check endpoint"""
    return {
        "status": "healthy",
        "service": "chainverify-api",
        "version": "1.0.0",
        "environment": settings.app_env,
        "debug": settings.debug
    }


@app.on_event("startup")
async def startup_event():
    """Application startup event"""
    logger.info(f"Starting ChainVerify API v1.0.0 in {settings.app_env} mode")
    logger.info(f"Debug mode: {settings.debug}")
    logger.info(f"Server will run on port: {settings.port}")


@app.on_event("shutdown")
async def shutdown_event():
    """Application shutdown event"""
    logger.info("Shutting down ChainVerify API")

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        "app.main:app",
        host="0.0.0.0",
        port=settings.port,
        reload=settings.debug,
        log_level="debug" if settings.debug else "info"
    )