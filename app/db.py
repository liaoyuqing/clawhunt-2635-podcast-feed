"""数据库引擎与会话。生产为 PostgreSQL 16，测试可用 SQLite 离线跑同一套用例。"""
from __future__ import annotations

from collections.abc import Iterator

from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import Session, sessionmaker

_engine: Engine | None = None
_factory: sessionmaker[Session] | None = None


def init_engine(database_url: str, echo: bool = False) -> Engine:
    global _engine, _factory
    kwargs: dict[str, object] = {"echo": echo, "future": True}
    if database_url.startswith("sqlite"):
        kwargs["connect_args"] = {"check_same_thread": False}
    else:
        kwargs["pool_size"] = 10
        kwargs["max_overflow"] = 20
        kwargs["pool_pre_ping"] = True
        kwargs["pool_recycle"] = 1800
    _engine = create_engine(database_url, **kwargs)
    _factory = sessionmaker(bind=_engine, expire_on_commit=False, future=True)
    return _engine


def get_engine() -> Engine:
    if _engine is None:
        raise RuntimeError("engine 未初始化：请先调用 init_engine() 或使用 app.main.create_app()")
    return _engine


def get_session() -> Iterator[Session]:
    if _factory is None:
        raise RuntimeError("session factory 未初始化")
    session = _factory()
    try:
        yield session
    finally:
        session.close()