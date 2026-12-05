"""应用工厂。"""
from __future__ import annotations

from contextlib import asynccontextmanager

import anyio.to_thread
from fastapi import FastAPI
from redis import Redis

from app.api import admin_router, router
from app.cache import PodcastCache
from app.config import Settings, get_settings
from app.db import init_engine


def build_cache(settings: Settings) -> PodcastCache | None:
    """按 REDIS_URL 建立缓存；未配置时返回 None（接口仍可用，只是不走缓存）。"""
    if not settings.cache_enabled:
        return None
    client = Redis.from_url(settings.redis_url, decode_responses=True, socket_connect_timeout=2)
    return PodcastCache(client, settings.cache_key_prefix, settings.cache_ttl_seconds)


def tune_thread_pool(limit: int) -> None:
    """把 anyio 默认线程池上限调到 limit；没有事件循环时静默跳过（导入期、纯同步测试）。"""
    try:
        limiter = anyio.to_thread.current_default_thread_limiter()
    except anyio.NoEventLoopError:
        return
    limiter.total_tokens = limit


def create_app(settings: Settings | None = None, cache: PodcastCache | None = None) -> FastAPI:
    resolved = settings or get_settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        # 同步端点跑在 anyio 的默认线程池里，默认上限 40 个线程，并发一高就排队。
        # 提到 THREAD_POOL_SIZE 后 Redis / 数据库的阻塞调用不再互相排队；生产可按 CPU 与连接池调大。
        tune_thread_pool(resolved.thread_pool_size)
        yield

    app = FastAPI(
        title="会员空间平台 · 小程序播客读接口",
        version="1.0.0",
        description=(
            "创始人播客栏目的小程序端只读接口：栏目列表、节目游标分页。"
            "全部响应用字段白名单序列化；访客响应不含收听进度；访客请求按 (column, cursor) 缓存 60 秒。"
        ),
        lifespan=lifespan,
    )

    init_engine(resolved.database_url, echo=resolved.sql_echo)
    app.state.podcast_cache = cache if cache is not None else build_cache(resolved)

    app.dependency_overrides[get_settings] = lambda: resolved
    app.include_router(router)
    app.include_router(admin_router)

    @app.get("/healthz", include_in_schema=False)
    def healthz() -> dict[str, str]:
        return {"status": "ok"}

    return app


app = create_app()