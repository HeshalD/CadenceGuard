from functools import lru_cache

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    # Repo-root .env (documented in the README) and backend/.env; the latter wins.
    # Blank values (e.g. `INFLUX_URL=` copied from .env.example) fall back to the defaults.
    model_config = SettingsConfigDict(
        env_file=("../.env", ".env"), extra="ignore", env_ignore_empty=True
    )

    app_name: str = "CadenceGuard"
    influx_url: str = "http://localhost:8086"
    influx_token: str = ""
    influx_org: str = "cadenceguard"
    influx_bucket: str = "pumps"
    mqtt_host: str = "localhost"
    mqtt_port: int = 1883
    database_url: str = "sqlite:///./cadenceguard.db"
    jwt_secret: str = ""

    # Monitoring dashboard (read-only). SecretStr keeps the token out of reprs and logs.
    influx_read_token: SecretStr = SecretStr("")
    influx_fused_bucket: str = "fused_features"
    influx_timeout_ms: int = 15_000
    monitoring_cache_ttl_s: float = 8.0
    # Comma-separated browser origins allowed by CORS (dev only; prod is same-origin).
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"
    # Optional HTTP Basic Auth for the whole app. Enabled only when both are set.
    dash_user: str = ""
    dash_password: SecretStr = SecretStr("")
    # Built frontend served by FastAPI. Empty = ../frontend/dist. Set SERVE_FRONTEND=false when a
    # reverse proxy (nginx) serves the static files instead, as on the production server.
    frontend_dist: str = ""
    serve_frontend: bool = True
    host: str = "127.0.0.1"
    port: int = 8000

    # Authentication. Access tokens are short-lived JWTs signed with JWT_SECRET; refresh tokens are
    # random, stored hashed in the database and sent only as an httpOnly cookie.
    access_token_ttl_minutes: int = 15
    refresh_token_ttl_days: int = 14
    # Phones stay signed in longer. Each refresh renews this; session_max_days is the hard cap on one session.
    mobile_refresh_token_ttl_days: int = 90
    session_max_days: int = 365
    # Signing in on an 11th phone signs out the least recently used one.
    max_mobile_sessions: int = 10
    # Set COOKIE_SECURE=false only for plain-http local development.
    cookie_secure: bool = True
    # Sign-in throttle: this many failures for one email within the window blocks further attempts.
    login_max_failures: int = 5
    login_window_minutes: int = 15

    # Alert engine and notifications (roadmap R3). Email is off until SMTP_HOST is set.
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: SecretStr = SecretStr("")
    smtp_from: str = ""  # e.g. "CadenceGuard <alerts@example.com>"; defaults to SMTP_USER
    smtp_starttls: bool = True
    # Used for links inside emails and push messages.
    public_url: str = "https://cadenceguard.duckdns.org"
    expo_push_url: str = "https://exp.host/--/api/v2/push/send"
    # Seconds between alert engine cycles.
    alert_cycle_s: int = 60

    @property
    def email_enabled(self) -> bool:
        return bool(self.smtp_host and (self.smtp_from or self.smtp_user))

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def basic_auth_enabled(self) -> bool:
        return bool(self.dash_user and self.dash_password.get_secret_value())


@lru_cache
def get_settings() -> Settings:
    return Settings()
