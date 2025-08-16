from typing import Optional
from pydantic import Field, ConfigDict
from pydantic_settings import BaseSettings
from dotenv import load_dotenv

load_dotenv()


class Settings(BaseSettings):
    model_config = ConfigDict(
        env_file=".env",
        case_sensitive=False,
        extra="ignore"  # Ignore extra fields in .env
    )
    
    app_name: str = "ChainVerify"
    app_env: str = Field(default="development", alias="APP_ENV")
    debug: bool = Field(default=True, alias="DEBUG")
    port: int = Field(default=8001, alias="PORT")
    secret_key: str = Field(alias="SECRET_KEY")
    
    # CouchDB Configuration
    couchdb_url: str = Field(default="http://localhost:5984", alias="COUCHDB_URL")
    couchdb_user: Optional[str] = Field(default=None, alias="COUCHDB_USER")
    couchdb_password: Optional[str] = Field(default=None, alias="COUCHDB_PASSWORD")
    couchdb_database: str = Field(default="chainverify", alias="COUCHDB_DATABASE")
    
    # Von Network Configuration
    von_network_url: str = Field(default="http://localhost:9000", alias="VON_NETWORK_URL")


settings = Settings()