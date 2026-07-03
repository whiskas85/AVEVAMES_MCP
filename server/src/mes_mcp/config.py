import os
from dataclasses import dataclass

from dotenv import load_dotenv

load_dotenv()


@dataclass(frozen=True)
class Config:
    base_url: str
    aim_server: str
    client_id: str
    client_secret: str
    verify_ssl: bool
    default_tz_id: str | None

    @property
    def token_url(self) -> str:
        return f"https://{self.aim_server}/identitymanager/connect/token"


def _require(name: str) -> str:
    value = os.environ.get(name, "").strip()
    if not value:
        raise RuntimeError(
            f"Missing required environment variable {name}. "
            "Copy server/.env.example to server/.env and fill it in."
        )
    return value


def load_config() -> Config:
    return Config(
        base_url=_require("MES_BASE_URL").rstrip("/"),
        aim_server=_require("MES_AIM_SERVER"),
        client_id=_require("MES_CLIENT_ID"),
        client_secret=_require("MES_CLIENT_SECRET"),
        verify_ssl=os.environ.get("MES_VERIFY_SSL", "true").strip().lower() != "false",
        default_tz_id=os.environ.get("MES_DEFAULT_TZ_ID", "").strip() or None,
    )
