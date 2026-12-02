import os
from pathlib import Path


class Settings:
    APP_NAME: str = os.environ.get("APP_NAME", "Bulk Action Platform")
    DEBUG: bool = False

    DATABASE_URL: str = os.environ.get(
        "DATABASE_URL",
        "postgresql+asyncpg://postgres:postgres@localhost:5432/bulk_action_platform_db",
    )
    DB_POOL_SIZE: int = int(os.environ.get("DB_POOL_SIZE", 3))
    DB_MAX_OVERFLOW: int = int(os.environ.get("DB_MAX_OVERFLOW", 10))

    DEFAULT_BATCH_SIZE: int = int(os.environ.get("DEFAULT_BATCH_SIZE", 1000))
    DEFAULT_RATE_LIMIT_PER_MIN: int = int(os.environ.get("DEFAULT_RATE_LIMIT_PER_MIN", 10000))
    MAX_CSV_FILE_SIZE_BYTES: int = int(os.environ.get("MAX_CSV_FILE_SIZE_BYTES", 50 * 1024 * 1024))

    S3_BUCKET_NAME: str = os.environ.get("S3_BUCKET_NAME", "bulk-actions")
    AWS_REGION: str = os.environ.get("AWS_REGION", "us-east-1")
    AWS_ACCESS_KEY_ID: str | None = os.environ.get("AWS_ACCESS_KEY_ID")
    AWS_SECRET_ACCESS_KEY: str | None = os.environ.get("AWS_SECRET_ACCESS_KEY")
    S3_ENDPOINT_URL: str | None = os.environ.get("S3_ENDPOINT_URL")
    S3_PUBLIC_URL: str | None = os.environ.get("S3_PUBLIC_URL")


settings = Settings()
