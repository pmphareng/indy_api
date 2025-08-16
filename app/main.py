from fastapi import FastAPI
from dotenv import load_dotenv
import os
from app.routes.wallet_routes import router as wallet_router

# Load environment variables from .env file
load_dotenv()

app = FastAPI(title="ChainVerify API", version="1.0.0")

# Include routers
app.include_router(wallet_router)


@app.get("/")
async def root():
    return {"message": "ChainVerify API is running"}

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=int(os.getenv("PORT", 8000)))