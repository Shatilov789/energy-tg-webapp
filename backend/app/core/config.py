"""Application configuration loaded from environment variables."""

from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    # Fails safe: the dev auth bypass stays off unless development is requested explicitly.
    app_env: str = "production"
    app_secret_key: str = "change-me-in-production"
    app_host: str = "0.0.0.0"
    app_port: int = 8000

    database_url: str = "postgresql+asyncpg://postgres:postgres@db:5432/energy_crm"
    database_url_sync: str = "postgresql://postgres:postgres@db:5432/energy_crm"

    redis_url: str = "redis://redis:6379/0"

    telegram_bot_token: str = ""
    admin_telegram_id: int = 0
    # How long a Telegram Web App launch stays valid, measured from its auth_date.
    telegram_auth_max_age_seconds: int = 86400
    webapp_url: str = ""  # Telegram Web App URL for the button in push notifications

    # Comma-separated origins allowed to call the API from another site.
    # Stays empty when the web app and the API share one origin.
    cors_origins: str = ""

    # Deadlines: "today" is the date in this time zone; the warning comes this many days ahead.
    app_timezone: str = "Europe/Kyiv"
    deadline_warning_days: int = 7
    # How often the background check looks for deadlines to remind about.
    reminder_check_hours: int = 12

    # Stage photos. The limits are a first guess and may change (#1).
    # Files live here, deleted ones under <upload_dir>/archive; back this folder up with the database.
    upload_dir: str = "/app/data/uploads"
    max_photos_per_message: int = 10
    max_photo_mb: int = 10
    # The app shrinks a phone photo before sending (~1600 px); the server caps whatever arrives.
    photo_max_side: int = 2560
    photo_thumb_side: int = 400

    # extra="ignore": the shared .env also carries variables meant for other containers (POSTGRES_*).
    model_config = {"env_file": ".env", "env_file_encoding": "utf-8", "extra": "ignore"}

    def check_api_runtime(self) -> None:
        """Raise if the API server cannot run safely with this configuration.

        Called at API startup rather than on load, so alembic and scripts work without a bot token.
        """
        # Without the token the bot is silent and Web App logins cannot be verified,
        # yet the stack would still report healthy. Fail the start instead.
        if self.app_env == "production" and not self.telegram_bot_token:
            raise RuntimeError("TELEGRAM_BOT_TOKEN is required when APP_ENV=production")

    @property
    def is_development(self) -> bool:
        return self.app_env == "development"

    @property
    def cors_origin_list(self) -> list[str]:
        if self.is_development:
            return ["*"]
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]


settings = Settings()
