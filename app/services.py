"""播客读服务：栏目列表、节目 keyset 分页、收听进度批量查询。"""
from __future__ import annotations

import logging
import uuid
from datetime import datetime

from sqlalchemy import Select, and_, case, func, or_, select
from sqlalchemy.orm import Session, aliased

from app.cache import PodcastCache
from app.cursor import EpisodeCursor, InvalidCursor, ensure_utc
from app.models import (
    PodcastColumn,
    PodcastEpisode,
    PodcastEpisodeGuest,
    PodcastListenProgress,
)
from app.schemas import (
    ColumnItem,
    ColumnRef,
    EpisodeItem,
    GuestRef,
    ProgressRef,
    ViewerEpisodeItem,
)

logger = logging.getLogger(__name__)

DEFAULT_LIMIT = 10
MAX_LIMIT = 30
MAX_GUESTS = 2


class LimitOutOfRange(ValueError):
    """limit 超出允许区间。"""


def clamp_limit(raw: int | None) -> int:
    """limit 默认 10；超过 30 直接夹到 30（不做 422，调用方拿到的页大小仍可预期）。"""
    if raw is None:
        return DEFAULT_LIMIT
    if raw < 1:
        raise LimitOutOfRange("limit 必须不小于 1")
    return min(int(raw), MAX_LIMIT)


def _published_filter() -> list:
    """只返回已发布且未软删除的节目。"""
    return [
        PodcastEpisode.status == "published",
        PodcastEpisode.deleted_at.is_(None),
        PodcastEpisode.published_at.is_not(None),
    ]


def list_columns(db: Session, site_id: uuid.UUID) -> list[ColumnItem]:
    """启用中的栏目 + 已发布期数（一次聚合查询，不做 N+1）。"""
    published_count = (
        select(
            PodcastEpisode.column_id.label("column_id"),
            func.count(PodcastEpisode.id).label("published_count"),
        )
        .where(
            PodcastEpisode.site_id == site_id,
            *_published_filter(),
        )
        .group_by(PodcastEpisode.column_id)
        .subquery()
    )

    stmt = (
        select(
            PodcastColumn.code,
            PodcastColumn.name,
            PodcastColumn.cover_url,
            func.coalesce(published_count.c.published_count, 0).label("published_count"),
        )
        .outerjoin(published_count, published_count.c.column_id == PodcastColumn.id)
        .where(
            PodcastColumn.site_id == site_id,
            PodcastColumn.is_enabled.is_(True),
            PodcastColumn.deleted_at.is_(None),
        )
        .order_by(PodcastColumn.sort_order.asc(), PodcastColumn.code.asc())
    )

    return [
        ColumnItem(
            code=row.code,
            name=row.name,
            cover_url=row.cover_url,
            published_episode_count=int(row.published_count or 0),
        )
        for row in db.execute(stmt)
    ]


def build_page_statement(
    site_id: uuid.UUID,
    column_code: str | None,
    cursor: EpisodeCursor | None,
    limit: int,
) -> Select:
    """构造 keyset 分页查询。

    排序键：published_at DESC, id DESC（同一时刻发布的节目用 id 兜底，保证全序）。
    游标条件：published_at < c.p OR (published_at = c.p AND id < c.i)。
    使用 (published_at, id) 复合条件而不是 OFFSET，页面之间不会因中间插入/下架而重复或漏项。
    """
    stmt = (
        select(PodcastEpisode, PodcastColumn.code, PodcastColumn.name)
        .join(PodcastColumn, PodcastColumn.id == PodcastEpisode.column_id)
        .where(
            PodcastEpisode.site_id == site_id,
            PodcastColumn.is_enabled.is_(True),
            PodcastColumn.deleted_at.is_(None),
            *_published_filter(),
        )
        .order_by(PodcastEpisode.published_at.desc(), PodcastEpisode.id.desc())
    )
    if column_code:
        stmt = stmt.where(PodcastColumn.code == column_code)
    if cursor is not None:
        stmt = stmt.where(
            or_(
                PodcastEpisode.published_at < cursor.published_at,
                and_(
                    PodcastEpisode.published_at == cursor.published_at,
                    PodcastEpisode.id < cursor.id,
                ),
            )
        )
    return stmt.limit(limit + 1)  # 多取一条判断 has_more，不需要额外 count 查询


def fetch_guests(db: Session, episode_ids: list[uuid.UUID]) -> dict[uuid.UUID, list[GuestRef]]:
    """一次查回本页全部嘉宾（避免按节目逐条查询）。"""
    if not episode_ids:
        return {}
    stmt = (
        select(
            PodcastEpisodeGuest.episode_id,
            PodcastEpisodeGuest.display_name,
            PodcastEpisodeGuest.company_short_name,
        )
        .where(
            PodcastEpisodeGuest.episode_id.in_(episode_ids),
            PodcastEpisodeGuest.deleted_at.is_(None),
        )
        .order_by(PodcastEpisodeGuest.episode_id, PodcastEpisodeGuest.sort_order, PodcastEpisodeGuest.id)
    )
    grouped: dict[uuid.UUID, list[GuestRef]] = {}
    for row in db.execute(stmt):
        bucket = grouped.setdefault(row.episode_id, [])
        if len(bucket) >= MAX_GUESTS:
            continue
        bucket.append(
            GuestRef(display_name=row.display_name, company_short_name=row.company_short_name)
        )
    return grouped


def fetch_progress(
    db: Session,
    user_id: uuid.UUID,
    episode_ids: list[uuid.UUID],
) -> dict[uuid.UUID, ProgressRef]:
    """一次查回本页全部收听进度（批量 IN 查询，1 条 SQL）。"""
    if not episode_ids:
        return {}
    stmt = select(
        PodcastListenProgress.episode_id,
        PodcastListenProgress.position_sec,
        PodcastListenProgress.completed,
    ).where(
        PodcastListenProgress.user_id == user_id,
        PodcastListenProgress.episode_id.in_(episode_ids),
        PodcastListenProgress.deleted_at.is_(None),
    )
    return {
        row.episode_id: ProgressRef(position_sec=int(row.position_sec), completed=bool(row.completed))
        for row in db.execute(stmt)
    }


def serialize_episode(
    episode: PodcastEpisode,
    column_code: str,
    column_name: str,
    guests: list[GuestRef],
) -> EpisodeItem:
    """白名单序列化：只按 EPISODE_PUBLIC_FIELDS 逐项取值。

    这里刻意不调用 ORM 的 dict 展开，也不返回 model_dump 之外的任何属性；
    PodcastEpisode 上的 summary 以及 PodcastEpisodeGuest 上的 contact_phone / contact_email
    从来没有进入 EpisodeItem 的构造参数，因此不可能出现在响应里。
    """
    disclosure = None
    if episode.is_sponsored:
        disclosure = episode.sponsor_disclosure or "本节目为商业合作内容"
    return EpisodeItem(
        id=episode.id,
        slug=episode.slug,
        title=episode.title,
        subtitle=episode.subtitle,
        cover_url=episode.cover_url,
        column=ColumnRef(code=column_code, name=column_name),
        duration_sec=int(episode.duration_sec),
        published_at=ensure_utc(episode.published_at),
        guests=guests,
        is_sponsored=bool(episode.is_sponsored),
        sponsor_disclosure=disclosure,
        hosting_mode=episode.hosting_mode,
    )


def query_episode_page(
    db: Session,
    site_id: uuid.UUID,
    column_code: str | None,
    cursor: EpisodeCursor | None,
    limit: int,
) -> tuple[list[EpisodeItem], bool]:
    """返回本页节目与 has_more。整页固定 3 条 SQL：节目页、嘉宾批量、栏目录入。"""
    stmt = build_page_statement(site_id, column_code, cursor, limit)
    rows = db.execute(stmt).all()
    has_more = len(rows) > limit
    rows = rows[:limit]
    episodes = [row[0] for row in rows]
    if not episodes:
        return [], False
    guest_map = fetch_guests(db, [e.id for e in episodes])
    items = [
        serialize_episode(episode, code, name, guest_map.get(episode.id, []))
        for episode, code, name in rows
    ]
    return items, has_more


def next_cursor_of(items: list[EpisodeItem], has_more: bool) -> str | None:
    if not has_more or not items:
        return None
    last = items[-1]
    return EpisodeCursor(published_at=ensure_utc(last.published_at), id=last.id).encode()