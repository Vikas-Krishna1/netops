
import os

from dotenv import load_dotenv

load_dotenv()


class Settings:
    APP_ENV: str = os.getenv("APP_ENV", "development")
    DATABASE_URL: str = os.getenv("DATABASE_URL", "")
    DEBUG: bool = APP_ENV == "development"
    MIGRATION_DATABASE_URL: str = os.getenv(
    "MIGRATION_DATABASE_URL", ""
    )
    JWT_SECRET_KEY: str = os.getenv("JWT_SECRET_KEY", "")
    JWT_ALGORITHM: str = os.getenv("JWT_ALGORITHM", "HS256")
    ACCESS_TOKEN_EXPIRE_MINUTES: int = int(
    os.getenv("ACCESS_TOKEN_EXPIRE_MINUTES", "30")
)



settings = Settings()

if not settings.DATABASE_URL:
    raise RuntimeError("DATABASE_URL is not configured.")
if not settings.MIGRATION_DATABASE_URL:
    raise RuntimeError("MIGRATION_DATABASE_URL is not configured.")
if len(settings.JWT_SECRET_KEY) < 32:
    raise RuntimeError("JWT_SECRET_KEY must contain at least 32 characters.")

if settings.JWT_ALGORITHM != "HS256":
    raise RuntimeError("Unsupported JWT algorithm.")

if settings.ACCESS_TOKEN_EXPIRE_MINUTES <= 0:
    raise RuntimeError("Token expiration must be positive.")
