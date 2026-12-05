"""运行配置：全部从环境变量读取，仓库内不保存任何连接串与密钥。"""
from __future__ import annotations

import os
from dataclasses import dataclass


def _env(name: str, default: str | None = None) -> str | None:
    value = os.environ.get(name)
    if value is None or value.strip() == "":
        return default
    return value.strip()


@dataclass(frozen=True, slots=True)
class Settings:
    database_url: str
    redis_url: str | None
    cache_ttl_seconds: int
    cache_key_prefix: str
    default_site_id: str
    iam_mode: str
    iam_stub_secret: str
    iam_stub_issuer: str
    sql_echo: bool
    thread_pool_size: int

    @classmethod
    def load(cls, **overrides: object) -> "Settings":
        raw = {
            "database_url": _env("DATABASE_URL", "sqlite+pysqlite:///./podcast_dev.db"),
            "redis_url": _env("REDIS_URL"),
            "cache_ttl_seconds": int(_env("PODCAST_CACHE_TTL_SECONDS", "60") or 60),
            "cache_key_prefix": _env("PODCAST_CACHE_PREFIX", "podcast:mini:v1") or "podcast:mini:v1",
            "default_site_id": _env("PODCAST_DEFAULT_SITE_ID", "11111111-1111-4111-8111-111111111111") or "",
            "iam_mode": (_env("MINI_IAM_MODE", "stub") or "stub").lower(),
            "iam_stub_secret": _env("MINI_IAM_STUB_SECRET", "") or "",
            "iam_stub_issuer": _env("MINI_IAM_STUB_ISSUER", "s2-iam") or "s2-iam",
            "sql_echo": (_env("SQL_ECHO", "0") or "0") == "1",
            "thread_pool_size": int(_env("THREAD_POOL_SIZE", "120") or 120),
        }
        raw.update(overrides)
        return cls(**raw)  # type: ignore[arg-type]

    @property
    def cache_enabled(self) -> bool:
        return self.redis_url is not None


def get_settings() -> Settings:
    """进程内缓存一份配置，便于测试用 dependency_overrides 替换。"""
    global _CACHED
    try:
        return _CACHED
    except NameError:
        _CACHED = Settings.load()
        return _CACHED


def reset_settings_cache() -> None:
    global _CACHED
    _CACHED = None  # type: ignore[assignment]