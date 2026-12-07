from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "Sanchay Billing & Inventory API"
    storage_mode: str = "mongo"  # "mongo" for MongoDB Atlas / mongod, "sqlite" for local disk persistence
    sqlite_db_path: str = "data/sanchay.db"
    mongodb_uri: str = "mongodb://localhost:27017"
    mongodb_db_name: str = "sanchay_billing"
    jwt_secret: str = "change-this-secret-key-in-production-sanchay"
    jwt_expire_hours: int = 24 * 30
    cors_origins: str = "*"

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )


settings = Settings()
