import secrets

from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    # Flask
    HOST: str = "0.0.0.0"
    PORT: int = 6009
    DEBUG: bool = False
    SECRET_KEY: str = ""
    CORS_ORIGINS: str = ""
    COOKIE_SECURE: bool = True
    COOKIE_SAMESITE: str = "Lax"

    # Supabase
    SUPABASE_URL: str = ""
    SUPABASE_SERVICE_KEY: str = ""
    SUPABASE_ANON_KEY: str = ""

    # Scheduler
    SCHEDULER_TIMEZONE: str = "Asia/Jakarta"
    SCHEDULER_LAPORAN_DAY: int = 1
    SCHEDULER_LAPORAN_HOUR: int = 5
    GDRIVE_UPLOAD_MAX_RETRIES: int = 5
    # Keep-alive: query ringan berkala supaya Supabase free-tier tidak auto-pause (pause setelah ~7 hari idle)
    SCHEDULER_KEEPALIVE_DAYS: int = 2
    SCHEDULER_KEEPALIVE_TABLE: str = "Users"

    # Upload
    MAX_CONTENT_LENGTH: int = 2 * 1024 * 1024  # 2 MB
    ALLOWED_PHOTO_MIME_TYPES: str = "image/jpeg,image/png,image/webp"
    DEFAULT_PHOTO_EXTENSION: str = "jpg"
    PEMBELIAN_PHOTO_FILENAME_PREFIX: str = "pembelian"

    # OTP
    OTP_EXPIRY_MINUTES: int = 15
    OTP_REQUEST_COOLDOWN_MINUTES: int = 2
    OTP_DAILY_REQUEST_LIMIT: int = 5
    OTP_MAX_FAILED_ATTEMPTS: int = 5

    # Export
    EXPORT_DIR: str = ""

    # Default Pengurus (fallback when no auth context)
    DEFAULT_PENGURUS_ID: str = ""
    SCOPE_UPLOAD: str = ""
    SERVICE_ACCOUNT_FILE: str = ""
    GDRIVE_TOKEN_FILE: str = "credential/token.json"
    GDRIVE_ALLOW_LOCAL_OAUTH_FLOW: bool = False
    GDRIVE_FOLDER_ID: str = ""
    
    GDRIVE_FOTO_FOLDER_ID: str = ""

    # Email
    EMAIL_HOST: str = ""
    EMAIL_PORT: int = 587
    EMAIL_SENDER: str = ""
    EMAIL_PASSWORD: str = ""
    RESEND_API_KEY: str = ""
    RESEND_FROM_EMAIL: str = "Koperasi Susu Nusantara <noreply@example.com>"

    # Sentry
    SENTRY_DSN: str = ""

    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"
        extra = "ignore"


settings = Settings()

if not settings.SECRET_KEY:
    import sys
    print(
        "WARNING: SECRET_KEY is not set. "
        "Generating a random key for this session. "
        "Set SECRET_KEY in .env for production!",
        file=sys.stderr,
    )
    settings.SECRET_KEY = secrets.token_urlsafe(64)

if not settings.CORS_ORIGINS:
    import sys
    print(
        "WARNING: CORS_ORIGINS is not set. "
        "No origins will be allowed. Set CORS_ORIGINS in .env!",
        file=sys.stderr,
    )
