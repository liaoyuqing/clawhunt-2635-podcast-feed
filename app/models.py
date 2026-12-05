"""ORM 模型：业务表统一含 id(UUID)、org_id、site_id、created_at、created_by、updated_at、deleted_at。"""
from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import (
    Boolean,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    Uuid,
    func,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class Base(DeclarativeBase):
    pass


class TimestampMixin:
    org_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False, index=True)
    site_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    created_by: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class PodcastColumn(TimestampMixin, Base):
    """创始人播客栏目。"""

    __tablename__ = "podcast_column"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    code: Mapped[str] = mapped_column(String(64), nullable=False)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    cover_url: Mapped[str | None] = mapped_column(String(512), nullable=True)
    is_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    __table_args__ = (UniqueConstraint("site_id", "code", name="uq_podcast_column_site_code"),)


class PodcastEpisode(TimestampMixin, Base):
    """播客节目。status: draft / published / offline；下架写 status=offline 或 deleted_at。"""

    __tablename__ = "podcast_episode"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    column_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("podcast_column.id", ondelete="RESTRICT"), nullable=False
    )
    slug: Mapped[str] = mapped_column(String(160), nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    subtitle: Mapped[str | None] = mapped_column(String(300), nullable=True)
    cover_url: Mapped[str | None] = mapped_column(String(512), nullable=True)
    duration_sec: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="draft")
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    is_sponsored: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    sponsor_disclosure: Mapped[str | None] = mapped_column(String(120), nullable=True)
    hosting_mode: Mapped[str] = mapped_column(String(32), nullable=False, default="hosted")
    summary: Mapped[str | None] = mapped_column(Text, nullable=True)

    column: Mapped[PodcastColumn] = relationship(lazy="joined")
    # 嘉宾刻意不配 relationship：服务层用一次 IN 查询批量取回本页嘉宾，
    # 避免 selectin / lazy 关系在分页查询里再发起按页追加的查询。

    __table_args__ = (
        UniqueConstraint("site_id", "slug", name="uq_podcast_episode_site_slug"),
        Index(
            "ix_podcast_episode_feed",
            "site_id",
            "column_id",
            "status",
            "published_at",
            "id",
        ),
    )


class PodcastEpisodeGuest(TimestampMixin, Base):
    """节目嘉宾。contact_phone / contact_email 仅供运营侧内部使用，绝不出现在小程序响应里。"""

    __tablename__ = "podcast_episode_guest"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    episode_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("podcast_episode.id", ondelete="CASCADE"), nullable=False, index=True
    )
    display_name: Mapped[str] = mapped_column(String(80), nullable=False)
    company_short_name: Mapped[str | None] = mapped_column(String(80), nullable=True)
    contact_phone: Mapped[str | None] = mapped_column(String(32), nullable=True)
    contact_email: Mapped[str | None] = mapped_column(String(120), nullable=True)
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0)



class PodcastListenProgress(TimestampMixin, Base):
    """收听进度。小程序端按 user_id + episode_id 批量查询。"""

    __tablename__ = "podcast_listen_progress"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    episode_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("podcast_episode.id", ondelete="CASCADE"), nullable=False
    )
    position_sec: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    completed: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    __table_args__ = (UniqueConstraint("user_id", "episode_id", name="uq_progress_user_episode"),)