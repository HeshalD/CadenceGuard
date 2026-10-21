from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_name: str = "CadenceGuard"
    influx_url: str = ""
    influx_token: str = ""
    influx_org: str = ""
    influx_bucket: str = ""
    mqtt_host: str = "localhost"
    mqtt_port: int = 1883
    database_url: str = "sqlite:///./cadenceguard.db"
    jwt_secret: str = ""


@lru_cache
def get_settings() -> Settings:
    return Settings()
