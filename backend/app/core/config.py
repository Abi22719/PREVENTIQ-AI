from pathlib import Path
from typing import List
from pydantic_settings import BaseSettings, SettingsConfigDict


BASE_DIR = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    """Application settings loaded from environment variables or .env."""

    APP_NAME: str = "PREVENTIQ AI"
    APP_VERSION: str = "1.0.0"
    ENVIRONMENT: str = "development"
    DEBUG: bool = True

    DATABASE_URL: str = f"sqlite:///{(BASE_DIR / 'preventiq_ai.db').as_posix()}"

    SECRET_KEY: str = "preventiq-ai-dev-secret-key-change-in-production-32bytes"
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60
    REFRESH_TOKEN_EXPIRE_DAYS: int = 7
    PASSWORD_RESET_TOKEN_EXPIRE_MINUTES: int = 30

    UPLOAD_DIR: str = str(BASE_DIR / "storage" / "uploads")
    PROCESSED_DIR: str = str(BASE_DIR / "storage" / "processed")
    MODEL_REGISTRY_DIR: str = str(BASE_DIR / "storage" / "models")
    MAX_UPLOAD_SIZE_MB: int = 25

    CORS_ORIGINS: List[str] = [
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:5174",
        "http://127.0.0.1:5174",
        "http://localhost:3000",
    ]

    SEED_DEFAULT_USERS: bool = True

    # Centralized Google Gemini Engine (Backend Only)
    GEMINI_API_KEY: str = ""
    GEMINI_MODEL: str = "gemini-3.5-flash-lite"
    GEMINI_ENABLED: bool = True
    GEMINI_TIMEOUT_SECONDS: int = 25
    GEMINI_MAX_RETRIES: int = 2

    model_config = SettingsConfigDict(
        env_file=str(BASE_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )


settings = Settings()
