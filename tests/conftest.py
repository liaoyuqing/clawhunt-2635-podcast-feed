"""测试夹具：一套用例同时支持 SQLite（离线）与 PostgreSQL 16（TEST_DATABASE_URL）。"""
from __future__ import annotations

import os
import sys
import uuid
from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient
from redis import Redis
from sqlalchemy import create_engine, event, text
from sqlalchemy.orm import Session, sessionmaker

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.cache import PodcastCache  # noqa: E402
from app.config import Settings  # noqa: E402
from app.db import get_session, init_engine  # noqa: E402
from app.iam import issue_stub_token  # noqa: E402
from app.main import create_app  # noqa: E402
from app.models import Base  # noqa: E402
from scripts.seed_demo import SITE_ID, seed  # noqa: E402

TEST_DATABASE_URL = os.environ.get("TEST_DATABASE_URL")
REDIS_URL = os.environ.get("TEST_REDIS_URL")

USER_ID = uuid.UUID("bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb")
OTHER_USER_ID = uuid.UUID("cccccccc-cccc-4ccc-8ccc-cccccccccccc")


def _database_url() -> str:
    if TEST_DATABASE_URL:
        return TEST_DATABASE_URL
    return "sqlite+pysqlite:///" + os.path.join(os.path.dirname(__file__), "test_podcast.db")


@pytest.fixture(scope="session")
def engine():
    url = _database_url()
    if url.startswith("sqlite"):
        path = url.split("///", 1)[1]
        if os.path.exists(path):
            os.remove(path)
    eng = create_engine(url, future=True)
    if url.startswith("postgresql"):
        with eng.begin() as conn:
            conn.execute(text("DROP SCHEMA public CASCADE"))
            conn.execute(text("CREATE SCHEMA public"))
    Base.metadata.create_all(eng)
    yield eng
    eng.dispose()


@pytest.fixture(scope="session")
def seeded(engine) -> dict[str, int]:
    factory = sessionmaker(bind=engine, expire_on_commit=False, future=True)
    with factory() as db:
        stats = seed(db, episodes=500)
    return stats


@pytest.fixture()
def db(engine, seeded) -> Iterator[Session]:
    factory = sessionmaker(bind=engine, expire_on_commit=False, future=True)
    session = factory()
    try:
        yield session
    finally:
        session.rollback()
        session.close()


@pytest.fixture()
def cache() -> Iterator[PodcastCache]:
    """优先用真 Redis（TEST_REDIS_URL），否则用 fakeredis 的内存实现。"""
    if REDIS_URL:
        client = Redis.from_url(REDIS_URL, decode_responses=True)
        prefix = "test:2635:"
        for key in client.scan_iter(match=prefix + "*"):
            client.delete(key)
        cache = PodcastCache(client, prefix, 60)
        yield cache
        for key in client.scan_iter(match=prefix + "*"):
            client.delete(key)
    else:
        import fakeredis

        client = fakeredis.FakeStrictRedis(decode_responses=True)
        yield PodcastCache(client, "test:2635:", 60)


@pytest.fixture()
def settings(engine) -> Settings:
    return Settings.load(
        database_url=str(engine.url),
        redis_url=None,
        cache_ttl_seconds=60,
        cache_key_prefix="test:2635:",
        iam_mode="stub",
        iam_stub_secret="test-secret-not-a-real-key",
    )


def _restore_fixture_state(db: Session) -> None:
    """把用例改过的可见性与进度恢复成种子状态，保证用例之间互不影响。"""
    from app.models import PodcastEpisode, PodcastListenProgress

    db.rollback()
    db.execute(
        PodcastEpisode.__table__.delete().where(
            PodcastEpisode.slug.in_(["fresh-release-0001", "fresh-release-0002"])
        )
    )
    db.execute(
        PodcastEpisode.__table__.update()
        .where(PodcastEpisode.slug.like("ep-%"))
        .values(status="published", deleted_at=None)
    )
    db.execute(PodcastListenProgress.__table__.delete())
    db.commit()


@pytest.fixture()
def client(engine, db, cache, settings) -> Iterator[TestClient]:
    init_engine(str(engine.url))
    app = create_app(settings=settings, cache=cache)

    def _override_session() -> Iterator[Session]:
        yield db

    app.dependency_overrides[get_session] = _override_session
    with TestClient(app) as test_client:
        yield test_client
    _restore_fixture_state(db)


@pytest.fixture()
def auth_headers(settings) -> dict[str, str]:
    token = issue_stub_token(settings, USER_ID, org_id=uuid.UUID("aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa"), site_id=SITE_ID)
    return {"Authorization": "Bearer " + token}


@pytest.fixture()
def other_auth_headers(settings) -> dict[str, str]:
    token = issue_stub_token(settings, OTHER_USER_ID, site_id=SITE_ID)
    return {"Authorization": "Bearer " + token}


class StatementRecorder:
    """挂在 engine 上的 SQL 计数器，用于断言「一次查回整页」而非 N+1。"""

    def __init__(self, engine) -> None:
        self._engine = engine
        self.statements: list[str] = []

    def _before(self, conn, cursor, statement, parameters, context, executemany):
        self.statements.append(statement)

    def __enter__(self) -> "StatementRecorder":
        event.listen(self._engine, "before_cursor_execute", self._before)
        return self

    def __exit__(self, *exc) -> None:
        event.remove(self._engine, "before_cursor_execute", self._before)

    def reset(self) -> None:
        self.statements.clear()