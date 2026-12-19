from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "Sanchay Billing & Inventory API"
    storage_mode: str = "postgres"  # "postgres" (PostgreSQL), "mongo" (MongoDB), or "sqlite" (local disk)
    database_url: str = ""
    postgres_uri: str = "postgresql://postgres:postgres@localhost:5432/sanchay_billing"
    sqlite_db_path: str = "data/sanchay.db"
    mongodb_uri: str = "mongodb://localhost:27017"
    mongodb_db_name: str = "sanchay_billing"
    jwt_secret: str = "change-this-secret-key-in-production-sanchay"
    jwt_expire_hours: int = 24 * 30
    cors_origins: str = "*"
    gemini_api_key: str = ""
    gemini_model: str = "gemini-3.5-flash-lite"
    groq_api_key: str = ""
    groq_model: str = "llama-3.3-70b-versatile"
    llm_api_key: str = ""
    llm_base_url: str = ""
    llm_model: str = ""

    @property
    def effective_postgres_uri(self) -> str:
        return self.database_url.strip() or self.postgres_uri.strip()

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )


settings = Settings()
