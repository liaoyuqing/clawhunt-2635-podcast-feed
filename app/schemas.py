"""响应模型 + 字段白名单。"""
from __future__ import annotations

from datetime import datetime
from typing import Union
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

#: 节目对象允许出现在小程序响应里的字段集合（白名单，序列化时逐项取值）。
#: 名单之外的 ORM 属性——例如嘉宾的 contact_phone / contact_email、节目摘要、
#: 内部状态字段——一律不会进入响应。
EPISODE_PUBLIC_FIELDS: tuple[str, ...] = (
    "id",
    "slug",
    "title",
    "subtitle",
    "cover_url",
    "column",
    "duration_sec",
    "published_at",
    "guests",
    "is_sponsored",
    "sponsor_disclosure",
    "hosting_mode",
)

#: 仅在登录用户响应里追加的字段。访客响应里该键必须整键缺席，而不是置 null。
EPISODE_VIEWER_FIELDS: tuple[str, ...] = ("my_progress",)

GUEST_PUBLIC_FIELDS: tuple[str, ...] = ("display_name", "company_short_name")
COLUMN_PUBLIC_FIELDS: tuple[str, ...] = ("code", "name", "cover_url", "published_episode_count")

DEFAULT_SPONSOR_DISCLOSURE = "本节目为商业合作内容"


class ColumnRef(BaseModel):
    """节目所属栏目（内嵌对象）。"""

    model_config = ConfigDict(extra="forbid")

    code: str = Field(description="栏目编码，例如 founder-dialogue")
    name: str = Field(description="栏目显示名")


class GuestRef(BaseModel):
    """节目嘉宾。只暴露显示名与企业简称。"""

    model_config = ConfigDict(extra="forbid")

    display_name: str = Field(description="嘉宾显示名（虚构）")
    company_short_name: str | None = Field(default=None, description="嘉宾所在企业简称")


class ProgressRef(BaseModel):
    """当前登录用户在该节目上的收听进度。"""

    model_config = ConfigDict(extra="forbid")

    position_sec: int = Field(ge=0, description="已收听秒数")
    completed: bool = Field(description="是否已听完")


class EpisodeItem(BaseModel):
    """访客可见的节目对象。字段集合等于 EPISODE_PUBLIC_FIELDS。"""

    model_config = ConfigDict(extra="forbid")

    id: UUID
    slug: str
    title: str
    subtitle: str | None = None
    cover_url: str | None = None
    column: ColumnRef
    duration_sec: int = Field(ge=0)
    published_at: datetime
    guests: list[GuestRef] = Field(default_factory=list, max_length=2)
    is_sponsored: bool = False
    sponsor_disclosure: str | None = None
    hosting_mode: str

    @field_validator("guests")
    @classmethod
    def _cap_guests(cls, value: list[GuestRef]) -> list[GuestRef]:
        return value[:2]


class ViewerEpisodeItem(EpisodeItem):
    """登录用户可见的节目对象 = 访客字段 + my_progress。"""

    model_config = ConfigDict(extra="forbid")

    my_progress: ProgressRef | None = Field(
        default=None,
        description="当前用户收听进度；无记录时为 null，但键始终存在",
    )


class EpisodePage(BaseModel):
    """访客分页响应。"""

    model_config = ConfigDict(extra="forbid")

    items: list[EpisodeItem]
    next_cursor: str | None = Field(
        default=None,
        description="下一页游标；没有下一页时为 null",
    )
    has_more: bool = Field(description="是否还有下一页")


class ViewerEpisodePage(BaseModel):
    """登录用户分页响应。"""

    model_config = ConfigDict(extra="forbid")

    items: list[ViewerEpisodeItem]
    next_cursor: str | None = None
    has_more: bool


EpisodePageResponse = Union[EpisodePage, ViewerEpisodePage]


class ColumnItem(BaseModel):
    """启用中的栏目。"""

    model_config = ConfigDict(extra="forbid")

    code: str
    name: str
    cover_url: str | None = None
    published_episode_count: int = Field(ge=0, description="该栏目已发布（未下架、未软删）期数")


class ColumnList(BaseModel):
    """栏目列表响应。"""

    model_config = ConfigDict(extra="forbid")

    items: list[ColumnItem]


class ErrorBody(BaseModel):
    """统一错误体。"""

    code: str = Field(description="机器可读错误码，例如 invalid_cursor")
    message: str = Field(description="面向调用方的中文说明")
