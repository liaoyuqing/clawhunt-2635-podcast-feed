"""基于 (published_at, id) 的不透明游标。"""
from __future__ import annotations

import base64
import binascii
import json
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone


class InvalidCursor(ValueError):
    """游标缺失、被篡改或格式不符。"""


def _b64encode(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")


def _b64decode(text: str) -> bytes:
    padding = "=" * (-len(text) % 4)
    try:
        return base64.urlsafe_b64decode(text + padding)
    except (binascii.Error, ValueError) as exc:
        raise InvalidCursor("游标不是合法的 base64url") from exc


@dataclass(frozen=True, slots=True)
class EpisodeCursor:
    published_at: datetime
    id: uuid.UUID

    def encode(self) -> str:
        payload = {
            "p": self.published_at.astimezone(timezone.utc).isoformat(timespec="microseconds"),
            "i": str(self.id),
        }
        return _b64encode(json.dumps(payload, separators=(",", ":")).encode("utf-8"))

    @classmethod
    def decode(cls, raw: str) -> "EpisodeCursor":
        text = (raw or "").strip()
        if not text:
            raise InvalidCursor("游标为空")
        if len(text) > 512:
            raise InvalidCursor("游标过长")
        try:
            payload = json.loads(_b64decode(text).decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise InvalidCursor("游标内容不是合法 JSON") from exc
        if not isinstance(payload, dict) or set(payload) != {"p", "i"}:
            raise InvalidCursor("游标字段不符合 (published_at, id) 复合键约定")
        try:
            published_at = datetime.fromisoformat(str(payload["p"]))
            episode_id = uuid.UUID(str(payload["i"]))
        except (TypeError, ValueError) as exc:
            raise InvalidCursor("游标中的时间或 id 无法解析") from exc
        if published_at.tzinfo is None:
            published_at = published_at.replace(tzinfo=timezone.utc)
        return cls(published_at=published_at.astimezone(timezone.utc), id=episode_id)


def ensure_utc(value: datetime) -> datetime:
    """统一时间口径：SQLite 返回 naive，PostgreSQL 返回 tz-aware，对外一律按 UTC 输出。"""
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)