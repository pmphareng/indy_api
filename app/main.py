from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
import logging
import time
from .config import settings
from .routes.indy_routes import router as indy_router
from .routes.indy_production_routes import router as production_router
from .middleware.error_middleware import ErrorHandlingMiddleware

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

app.add_middleware(ErrorHandlingMiddleware, include_debug_info=settings.debug)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"] if settings.debug else [],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.middleware("http")
async def log_requests(request: Request, call_next):
    start_time = time.time()
    logger.info(f"Request: {request.method} {request.url}")
    
    response = await call_next(request)
    process_time = time.time() - start_time
    logger.info(
        f"Response: {response.status_code} - {process_time:.4f}s"
    )
    
    response.headers["X-Process-Time"] = str(process_time)
    return response

app.include_router(indy_router, prefix="/api/v1")
app.include_router(production_router)  # Production routes have their own prefix


@app.get("/")
async def root():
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
    return {
        "status": "healthy",
        "service": "chainverify-api",
        "version": "1.0.0",
        "environment": settings.app_env,
        "debug": settings.debug
    }


@app.on_event("startup")
async def startup_event():
    logger.info(f"Starting ChainVerify API v1.0.0 in {settings.app_env} mode")
    logger.info(f"Debug mode: {settings.debug}")
    logger.info(f"Server will run on port: {settings.port}")


@app.on_event("shutdown")
async def shutdown_event():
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