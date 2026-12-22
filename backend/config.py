"""Runtime settings read from environment variables."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

DATA_DIR = Path(os.environ.get("MAIJONG_DATA_DIR", "data"))


# Local development: the page may be opened as localhost, 127.0.0.1 or the machine's LAN
# address (another device on the same Wi-Fi), on any port.
DEV_ORIGIN_REGEX = (r"https?://(localhost|127\.0\.0\.1|10\.\d+\.\d+\.\d+"
                    r"|172\.(1[6-9]|2\d|3[01])\.\d+\.\d+|192\.168\.\d+\.\d+)(:\d+)?")


def _csv(value: str) -> list[str]:
    return [v.strip() for v in value.split(",") if v.strip()]


@dataclass(frozen=True)
class Settings:
    database_url: str = f"sqlite:///{DATA_DIR / 'maijong.db'}"
    secret_key: str = "dev-only-secret-key-change-me-in-production"
    redis_url: str | None = None
    cors_origins: list[str] = field(default_factory=lambda: ["http://localhost:3000"])
    # extra allowed origins as a regex; defaults to local/LAN addresses on a SQLite (dev) setup
    cors_origin_regex: str | None = None
    debug: bool = False
    token_ttl_hours: int = 24 * 7
    guest_token_ttl_hours: int = 24 * 365  # guests have no password to sign in again with
    replay_dir: Path = DATA_DIR / "replays"
    s3_endpoint: str | None = None
    s3_public_endpoint: str | None = None
    s3_bucket: str | None = None
    s3_access_key: str | None = None
    s3_secret_key: str | None = None
    hint_llm_provider: str | None = None
    hint_llm_api_key: str | None = None
    grace_period_sec: float = 30.0
    reconnect_window_sec: float = 300.0
    default_bot_level: int = 3
    # memory cleanup: how long a finished table stays reachable (reloading the result), and
    # how long a waiting one may sit with nobody connected
    finished_room_ttl_sec: float = 600.0
    abandoned_room_ttl_sec: float = 1800.0
    room_sweep_interval_sec: float = 60.0


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    env = os.environ
    defaults = Settings()
    database_url = env.get("DATABASE_URL", defaults.database_url)
    if "CORS_ORIGIN_REGEX" in env:
        origin_regex = env["CORS_ORIGIN_REGEX"] or None
    else:
        origin_regex = DEV_ORIGIN_REGEX if database_url.startswith("sqlite") else None
    return Settings(
        database_url=database_url,
        cors_origin_regex=origin_regex,
        secret_key=env.get("SECRET_KEY", defaults.secret_key),
        redis_url=env.get("REDIS_URL") or None,
        cors_origins=_csv(env["CORS_ORIGINS"]) if "CORS_ORIGINS" in env else defaults.cors_origins,
        debug=env.get("DEBUG", "").lower() in ("1", "true", "yes"),
        token_ttl_hours=int(env.get("TOKEN_TTL_HOURS", defaults.token_ttl_hours)),
        guest_token_ttl_hours=int(
            env.get("GUEST_TOKEN_TTL_HOURS", defaults.guest_token_ttl_hours)
        ),
        replay_dir=Path(env.get("REPLAY_DIR", str(defaults.replay_dir))),
        s3_endpoint=env.get("S3_ENDPOINT") or None,
        s3_public_endpoint=env.get("S3_PUBLIC_ENDPOINT") or None,
        s3_bucket=env.get("S3_BUCKET") or None,
        s3_access_key=env.get("S3_ACCESS_KEY") or None,
        s3_secret_key=env.get("S3_SECRET_KEY") or None,
        hint_llm_provider=env.get("HINT_LLM_PROVIDER") or None,
        hint_llm_api_key=env.get("HINT_LLM_API_KEY") or None,
        grace_period_sec=float(env.get("GRACE_PERIOD_SEC", defaults.grace_period_sec)),
        reconnect_window_sec=float(
            env.get("RECONNECT_WINDOW_SEC", defaults.reconnect_window_sec)
        ),
        default_bot_level=int(env.get("DEFAULT_BOT_LEVEL", defaults.default_bot_level)),
        finished_room_ttl_sec=float(
            env.get("FINISHED_ROOM_TTL_SEC", defaults.finished_room_ttl_sec)
        ),
        abandoned_room_ttl_sec=float(
            env.get("ABANDONED_ROOM_TTL_SEC", defaults.abandoned_room_ttl_sec)
        ),
        room_sweep_interval_sec=float(
            env.get("ROOM_SWEEP_INTERVAL_SEC", defaults.room_sweep_interval_sec)
        ),
    )
