"""HTTP 路由：栏目列表、节目列表（含访客缓存与登录用户进度）。"""
from __future__ import annotations

import json
import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from sqlalchemy.orm import Session

from app.cache import PodcastCache
from app.config import Settings, get_settings
from app.cursor import EpisodeCursor, InvalidCursor
from app.db import get_session
from app.iam import Caller, resolve_caller
from app import services
from app.schemas import (
    ColumnList,
    EpisodePage,
    ViewerEpisodeItem,
    ViewerEpisodePage,
)

router = APIRouter(prefix="/api/mini/podcast", tags=["mini-podcast"])


def get_cache(request: Request) -> PodcastCache | None:
    """从 app.state 取缓存；未配置 REDIS_URL 时返回 None，接口退化为直连数据库。"""
    return getattr(request.app.state, "podcast_cache", None)


def get_caller(request: Request, settings: Settings = Depends(get_settings)) -> Caller:
    return resolve_caller(request, settings)


def _site_id(request: Request, settings: Settings, caller: Caller) -> uuid.UUID:
    """数据范围：优先用令牌里的 site_id（S2-IAM 下发），否则取配置的默认站点。"""
    candidate = caller.site_id
    if candidate is None:
        candidate = uuid.UUID(settings.default_site_id)
    return candidate


@router.get(
    "/columns",
    response_model=None,
    summary="小程序 · 播客栏目列表",
    description="返回启用中的栏目，按 sort_order 升序；published_episode_count 为该栏目已发布且未下架的期数。",
)
def list_columns(
    request: Request,
    settings: Settings = Depends(get_settings),
    caller: Caller = Depends(get_caller),
    db: Session = Depends(get_session),
    cache: PodcastCache | None = Depends(get_cache),
) -> ColumnList | Response:
    site_id = _site_id(request, settings, caller)
    key = cache.columns_key(str(site_id)) if cache else None
    if cache is not None and key is not None:
        cached = cache.get_json(key)
        if cached is not None:
            return Response(content=cached, media_type="application/json")
    items = services.list_columns(db, site_id)
    payload = ColumnList(items=items).model_dump_json()
    if cache is not None and key is not None:
        cache.set_json(key, payload)
    return Response(content=payload, media_type="application/json")


@router.get(
    "/episodes",
    response_model=None,
    responses={
        200: {
            "description": "访客返回 EpisodePage（不含 my_progress）；登录用户返回 ViewerEpisodePage（每项含 my_progress）。",
            "content": {
                "application/json": {
                    "schema": {"anyOf": [EpisodePage.model_json_schema(), ViewerEpisodePage.model_json_schema()]}
                }
            },
        }
    },
    summary="小程序 · 播客节目列表（游标分页）",
    description=(
        "只返回 status=published 且未软删除的节目，published_at 倒序。"
        "游标基于 (published_at, id) 复合键，传入上一页的 next_cursor 即可续翻，不使用 OFFSET。"
        "limit 默认 10、最大 30，超过 30 按 30 处理。"
        "登录用户额外返回 my_progress；访客响应中不含该键。"
    ),
)
def list_episodes(
    request: Request,
    column: str | None = Query(default=None, max_length=64, description="栏目编码；不传表示全部启用栏目"),
    cursor: str | None = Query(default=None, max_length=512, description="上一页返回的 next_cursor"),
    limit: int | None = Query(default=None, ge=1, description="页大小，默认 10，最大 30"),
    settings: Settings = Depends(get_settings),
    caller: Caller = Depends(get_caller),
    db: Session = Depends(get_session),
    cache: PodcastCache | None = Depends(get_cache),
) -> EpisodePage | ViewerEpisodePage | Response:
    try:
        page_size = services.clamp_limit(limit)
        parsed = EpisodeCursor.decode(cursor) if cursor else None
    except InvalidCursor as exc:
        raise HTTPException(status_code=422, detail={"code": "invalid_cursor", "message": str(exc)}) from exc
    except services.LimitOutOfRange as exc:
        raise HTTPException(status_code=422, detail={"code": "invalid_limit", "message": str(exc)}) from exc

    site_id = _site_id(request, settings, caller)

    # 访客走缓存；登录用户的响应包含个人进度，不缓存，避免串号。
    cache_key = None
    if cache is not None and not caller.is_authenticated:
        cache_key = cache.episodes_key(str(site_id), column or "", cursor or "", page_size)
        cached = cache.get_json(cache_key)
        if cached is not None:
            return Response(content=cached, media_type="application/json")

    items, has_more = services.query_episode_page(db, site_id, column, parsed, page_size)
    next_cursor = services.next_cursor_of(items, has_more)

    if not caller.is_authenticated:
        payload = EpisodePage(items=items, next_cursor=next_cursor, has_more=has_more).model_dump_json()
        if cache is not None and cache_key is not None:
            cache.set_json(cache_key, payload)
        return Response(content=payload, media_type="application/json")

    progress = services.fetch_progress(db, caller.user_id, [item.id for item in items])  # type: ignore[arg-type]
    viewer_items = [
        ViewerEpisodeItem(**item.model_dump(), my_progress=progress.get(item.id))
        for item in items
    ]
    return Response(
        content=ViewerEpisodePage(items=viewer_items, next_cursor=next_cursor, has_more=has_more).model_dump_json(),
        media_type="application/json",
    )


# --------------------------------------------------------------------------- #
# 内部写接口：演示「发布 / 下架后清除对应缓存」，供联调与验收脚本调用。
# --------------------------------------------------------------------------- #
admin_router = APIRouter(prefix="/api/internal/podcast", tags=["internal-podcast"])


@admin_router.post("/episodes/{episode_id}/status")
def change_episode_status(
    episode_id: uuid.UUID,
    status: str = Query(description="published / offline / deleted（软删除）"),
    request: Request = None,  # type: ignore[assignment]
    db: Session = Depends(get_session),
    cache: PodcastCache | None = Depends(get_cache),
) -> dict[str, object]:
    """运营侧发布 / 下架节目；成功后立即让该站点的栏目与分页缓存失效。"""
    if status not in {"published", "offline", "deleted"}:
        raise HTTPException(
            status_code=422,
            detail={"code": "invalid_status", "message": "status 仅支持 published / offline / deleted"},
        )
    episode = db.get(services.PodcastEpisode, episode_id)
    if episode is None:
        raise HTTPException(status_code=404, detail={"code": "episode_not_found", "message": "节目不存在"})
    if status == "deleted":
        from datetime import datetime, timezone

        episode.deleted_at = datetime.now(tz=timezone.utc)
        episode.status = "offline"
    else:
        episode.deleted_at = None
        episode.status = status
    db.commit()
    invalidated = False
    if cache is not None:
        cache.invalidate_site(str(episode.site_id))
        invalidated = True
    return {
        "id": str(episode.id),
        "status": episode.status,
        "soft_deleted": episode.deleted_at is not None,
        "cache_invalidated": invalidated,
    }