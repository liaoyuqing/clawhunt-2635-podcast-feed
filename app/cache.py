"""Redis 缓存封装：栏目录、节目页缓存与失效。"""
from __future__ import annotations

import logging

from redis import Redis
from redis.exceptions import RedisError

logger = logging.getLogger(__name__)


class PodcastCache:
    """key 约定：

    - 栏目列表：``{prefix}:columns:{site_id}``
    - 访客节目页：``{prefix}:episodes:{site_id}:{column}:{cursor_hash}:{limit}``
    - 失效版本号：``{prefix}:ver:{site_id}``（栏目列表与全部节目页共用一个版本）

    版本号方案说明：需求要求「按 (column, cursor) 缓存 60 秒，节目发布或下架时清除对应缓存」。
    直接按 (column, cursor) 去 SCAN/DEL 需要遍历全部游标（500 期 × 每页 10 条 ≈ 50 个 key/栏目，
    多栏目可达数百），且与并发写入竞争时容易漏删。这里用「版本号 + 固定前缀」实现等价语义且可 O(1) 清除：
    版本自增后，旧版本的全部页 key 都不再被读取并在 TTL 内自然过期，等价于一次性清除该站点的全部分页缓存。
    """

    def __init__(self, client: Redis, prefix: str, ttl_seconds: int) -> None:
        self._client = client
        self._prefix = prefix
        self._ttl = max(1, int(ttl_seconds))

    @property
    def client(self) -> Redis:
        return self._client

    @property
    def ttl_seconds(self) -> int:
        return self._ttl

    def _version_key(self, site_id: str) -> str:
        return f"{self._prefix}:ver:{site_id}"

    def version(self, site_id: str) -> int:
        try:
            raw = self._client.get(self._version_key(site_id))
        except RedisError:
            logger.warning("读取缓存版本号失败，按未命中处理", exc_info=True)
            return 0
        if raw is None:
            return 0
        try:
            return int(raw)
        except (TypeError, ValueError):
            return 0

    def columns_key(self, site_id: str) -> str:
        return f"{self._prefix}:columns:{site_id}:v{self.version(site_id)}"

    def episodes_key(self, site_id: str, column: str, cursor: str, limit: int) -> str:
        cursor_part = cursor or "-"
        return f"{self._prefix}:episodes:{site_id}:{column or '*'}:v{self.version(site_id)}:{cursor_part}:{limit}"

    def get_json(self, key: str) -> str | None:
        try:
            return self._client.get(key)
        except RedisError:
            logger.warning("缓存读取失败，回源数据库", exc_info=True)
            return None

    def set_json(self, key: str, payload: str) -> None:
        try:
            self._client.set(key, payload, ex=self._ttl)
        except RedisError:
            logger.warning("缓存写入失败，忽略", exc_info=True)

    def invalidate_site(self, site_id: str) -> int:
        """节目发布 / 下架后调用：版本号 +1，旧版本页缓存整体失效。"""
        try:
            return int(self._client.incr(self._version_key(site_id)))
        except RedisError:
            logger.warning("缓存失效失败", exc_info=True)
            return -1

    def delete_prefix(self, site_id: str) -> int:
        """运维兜底：物理删除该站点前缀下的全部 key（仅在离线维护时使用）。"""
        removed = 0
        try:
            for key in self._client.scan_iter(match=f"{self._prefix}:*:{site_id}*", count=200):
                removed += int(self._client.delete(key) or 0)
        except RedisError:
            logger.warning("批量删除缓存失败", exc_info=True)
            return -1
        return removed