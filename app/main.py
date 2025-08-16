from fastapi import FastAPI
from dotenv import load_dotenv
import os
# Load environment variables from .env file
load_dotenv()

app = FastAPI()

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=int(os.getenv("PORT", 8000)))