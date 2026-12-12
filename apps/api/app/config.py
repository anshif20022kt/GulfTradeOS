from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

# apps/api/app/config.py -> repository root is three levels up.
ROOT_ENV = Path(__file__).resolve().parents[3] / ".env"


class Settings(BaseSettings):
    # Always read the repository root .env, even when commands are run from apps/api.
    model_config = SettingsConfigDict(env_file=ROOT_ENV, extra="ignore")

    environment: str = "local"
    log_level: str = "INFO"
    database_url: str = "postgresql+psycopg://gulftrade:local-app-db-change-me@localhost:5433/gulftradeos"
    jwt_secret: str = "local-jwt-secret-change-me-32ch"
    jwt_expires_minutes: int = 480
    cors_origins: str = "http://localhost:8080,http://localhost:5173"
    admin_email: str = "admin@gulftradeos.local"
    admin_password: str = "local-admin-change-me"
    odoo_url: str = "http://localhost:8069"
    odoo_db: str = "gulftrade"
    odoo_username: str = "admin"
    odoo_password: str = "local-odoo-admin-change-me"
    upload_dir: str = "./data/uploads"
    max_upload_mb: int = 10
    n8n_webhook_url: str = ""
    n8n_inbound_secret: str = ""
    openai_api_key: str = ""
    openai_model: str = "gpt-4o-mini"
    openai_base_url: str = "https://api.openai.com/v1"

    def cors_origin_list(self) -> list[str]:
        return [item.strip() for item in self.cors_origins.split(",") if item.strip()]

    def assert_production_secrets(self) -> None:
        if self.environment.lower() != "production":
            return
        problems = []
        if len(self.jwt_secret) < 24 or "change-me" in self.jwt_secret:
            problems.append("JWT_SECRET")
        if "change-me" in self.admin_password or len(self.admin_password) < 10:
            problems.append("ADMIN_PASSWORD")
        if "change-me" in self.odoo_password:
            problems.append("ODOO_PASSWORD")
        if "change-me" in self.database_url:
            problems.append("DATABASE_URL")
        if not self.n8n_inbound_secret or "change-me" in self.n8n_inbound_secret:
            problems.append("N8N_INBOUND_SECRET")
        if problems:
            joined = ", ".join(problems)
            raise RuntimeError(f"Refusing to start in production with placeholder secrets: {joined}")


def get_settings() -> Settings:
    return Settings()
