from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    APP_NAME: str = "Shipmnts Bulk Action Platform"
    DEBUG: bool = False

    DATABASE_URL: str = "postgresql+asyncpg://postgres:postgres@localhost:5432/shipmnts_bulk"
    DB_POOL_SIZE: int = 5
    DB_MAX_OVERFLOW: int = 5

    DEFAULT_BATCH_SIZE: int = 1000
    DEFAULT_RATE_LIMIT_PER_MIN: int = 10000

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")


settings = Settings()
