from typing import Optional
from pydantic import BaseSettings, Field
from dotenv import load_dotenv

load_dotenv()


class Settings(BaseSettings):
    app_name: str = "ChainVerify"
    app_env: str = Field(default="development", env="APP_ENV")
    debug: bool = Field(default=True, env="DEBUG")
    port: int = Field(default=8001, env="PORT")
    secret_key: str = Field(env="SECRET_KEY")
    
    # CouchDB Configuration
    couchdb_url: str = Field(default="http://localhost:5984", env="COUCHDB_URL")
    couchdb_user: Optional[str] = Field(default=None, env="COUCHDB_USER")
    couchdb_password: Optional[str] = Field(default=None, env="COUCHDB_PASSWORD")
    couchdb_database: str = Field(default="chainverify", env="COUCHDB_DATABASE")
    
    # Von Network Configuration
    von_network_url: str = Field(default="http://localhost:9000", env="VON_NETWORK_URL")
    
    class Config:
        env_file = ".env"
        case_sensitive = False


settings = Settings()