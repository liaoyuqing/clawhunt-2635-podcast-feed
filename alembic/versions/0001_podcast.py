"""播客栏目、节目、嘉宾与收听进度四张表。

Revision ID: 0001_podcast
Revises:
Create Date: 2026-12-05
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0001_podcast"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "podcast_column",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column("org_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("site_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("code", sa.String(64), nullable=False),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("cover_url", sa.String(512), nullable=True),
        sa.Column("is_enabled", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("sort_order", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("created_by", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.UniqueConstraint("site_id", "code", name="uq_podcast_column_site_code"),
    )
    op.create_index("ix_podcast_column_org_id", "podcast_column", ["org_id"])
    op.create_index("ix_podcast_column_site_id", "podcast_column", ["site_id"])

    op.create_table(
        "podcast_episode",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column("org_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("site_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("column_id", sa.Uuid(as_uuid=True), sa.ForeignKey("podcast_column.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("slug", sa.String(160), nullable=False),
        sa.Column("title", sa.String(200), nullable=False),
        sa.Column("subtitle", sa.String(300), nullable=True),
        sa.Column("cover_url", sa.String(512), nullable=True),
        sa.Column("duration_sec", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("status", sa.String(16), nullable=False, server_default="draft"),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("is_sponsored", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("sponsor_disclosure", sa.String(120), nullable=True),
        sa.Column("hosting_mode", sa.String(32), nullable=False, server_default="hosted"),
        sa.Column("summary", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("created_by", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.UniqueConstraint("site_id", "slug", name="uq_podcast_episode_site_slug"),
    )
    op.create_index("ix_podcast_episode_org_id", "podcast_episode", ["org_id"])
    op.create_index("ix_podcast_episode_site_id", "podcast_episode", ["site_id"])
    op.create_index(
        "ix_podcast_episode_feed",
        "podcast_episode",
        ["site_id", "column_id", "status", "published_at", "id"],
    )

    op.create_table(
        "podcast_episode_guest",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column("org_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("site_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("episode_id", sa.Uuid(as_uuid=True), sa.ForeignKey("podcast_episode.id", ondelete="CASCADE"), nullable=False),
        sa.Column("display_name", sa.String(80), nullable=False),
        sa.Column("company_short_name", sa.String(80), nullable=True),
        sa.Column("contact_phone", sa.String(32), nullable=True),
        sa.Column("contact_email", sa.String(120), nullable=True),
        sa.Column("sort_order", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("created_by", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_podcast_episode_guest_org_id", "podcast_episode_guest", ["org_id"])
    op.create_index("ix_podcast_episode_guest_site_id", "podcast_episode_guest", ["site_id"])
    op.create_index("ix_podcast_episode_guest_episode_id", "podcast_episode_guest", ["episode_id"])

    op.create_table(
        "podcast_listen_progress",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column("org_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("site_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("user_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("episode_id", sa.Uuid(as_uuid=True), sa.ForeignKey("podcast_episode.id", ondelete="CASCADE"), nullable=False),
        sa.Column("position_sec", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("completed", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("created_by", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.UniqueConstraint("user_id", "episode_id", name="uq_progress_user_episode"),
    )
    op.create_index("ix_podcast_listen_progress_org_id", "podcast_listen_progress", ["org_id"])
    op.create_index("ix_podcast_listen_progress_site_id", "podcast_listen_progress", ["site_id"])


def downgrade() -> None:
    op.drop_table("podcast_listen_progress")
    op.drop_table("podcast_episode_guest")
    op.drop_table("podcast_episode")
    op.drop_table("podcast_column")