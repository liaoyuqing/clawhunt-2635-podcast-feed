"""AC2：下架一期节目后再次请求列表，该期不再出现（缓存失效）。"""
from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy import select

from app.models import PodcastColumn, PodcastEpisode


def _pages(client, limit: int = 10) -> list[dict]:
    """一次性翻完全部页面，返回节目对象序列。"""
    items: list[dict] = []
    cursor = None
    for _ in range(80):
        params: dict[str, object] = {"limit": limit}
        if cursor:
            params["cursor"] = cursor
        body = client.get("/api/mini/podcast/episodes", params=params).json()
        items.extend(body["items"])
        if not body["has_more"]:
            break
        cursor = body["next_cursor"]
    return items


def _newest_episode(db) -> PodcastEpisode:
    stmt = (
        select(PodcastEpisode)
        .where(PodcastEpisode.status == "published", PodcastEpisode.deleted_at.is_(None))
        .order_by(PodcastEpisode.published_at.desc(), PodcastEpisode.id.desc())
        .limit(1)
    )
    return db.execute(stmt).scalar_one()


def _column_code(db, column_id) -> str:
    return db.execute(select(PodcastColumn.code).where(PodcastColumn.id == column_id)).scalar_one()


def test_ac2_offline_episode_disappears_after_cache_warm(client, db, cache):
    """先让访客请求把第一页写进缓存，再由运营侧下架；同一请求里该期必须消失。"""
    target = _newest_episode(db)
    target_id = str(target.id)
    site_id = str(target.site_id)

    first = client.get("/api/mini/podcast/episodes", params={"limit": 10}).json()
    assert target_id in [item["id"] for item in first["items"]], "最新一期应在第一页"
    assert cache.version(site_id) == 0
    key = cache.episodes_key(site_id, "", "", 10)
    cached = cache.get_json(key)
    assert cached is not None, "访客第一次请求应写入缓存"
    assert target_id in cached, "缓存内容应包含该期"
    assert cache.client.ttl(key) > 0, "缓存必须带 TTL"

    response = client.post(
        "/api/internal/podcast/episodes/" + target_id + "/status",
        params={"status": "offline"},
    )
    assert response.status_code == 200, response.text
    assert response.json()["cache_invalidated"] is True
    assert response.json()["status"] == "offline"
    assert cache.version(site_id) == 1, "下架后缓存版本号应 +1"
    assert cache.get_json(key) is not None, "旧版本 key 仍在但已不再被读取（在 TTL 内自然过期）"

    second = client.get("/api/mini/podcast/episodes", params={"limit": 10}).json()
    assert target_id not in [item["id"] for item in second["items"]], "下架后仍返回该期，说明缓存未失效"
    assert len(second["items"]) == 10


def test_ac2_offline_removed_from_every_page(client, db):
    """下架后整段翻页都不再出现该期，总数由 500 变 499。"""
    before = _pages(client)
    assert len(before) == 500
    target_id = before[7]["id"]
    response = client.post(
        "/api/internal/podcast/episodes/" + target_id + "/status",
        params={"status": "offline"},
    )
    assert response.status_code == 200
    after = _pages(client)
    assert target_id not in [item["id"] for item in after]
    assert len(after) == 499
    assert len({item["id"] for item in after}) == 499


def test_ac2_soft_delete_also_hides_episode(client, db):
    """软删除与 status 下架共用同一可见性判定。"""
    target = _newest_episode(db)
    client.get("/api/mini/podcast/episodes", params={"limit": 10})
    response = client.post(
        "/api/internal/podcast/episodes/" + str(target.id) + "/status",
        params={"status": "deleted"},
    )
    assert response.status_code == 200
    assert response.json()["soft_deleted"] is True
    body = client.get("/api/mini/podcast/episodes", params={"limit": 10}).json()
    assert str(target.id) not in [item["id"] for item in body["items"]]


def test_ac2_publish_new_episode_shows_up_immediately(client, db, cache):
    """发布新节目同样触发失效：新一期立刻出现在第一页。"""
    site_id = db.execute(select(PodcastColumn.site_id).limit(1)).scalar_one()
    org_id = db.execute(select(PodcastColumn.org_id).limit(1)).scalar_one()
    column_id = db.execute(select(PodcastColumn.id).limit(1)).scalar_one()
    client.get("/api/mini/podcast/episodes", params={"limit": 10})
    assert cache.version(str(site_id)) == 0

    episode = PodcastEpisode(
        id=uuid.uuid4(),
        org_id=org_id,
        site_id=site_id,
        column_id=column_id,
        slug="fresh-release-0001",
        title="刚发布的一期",
        duration_sec=900,
        status="published",
        published_at=datetime.now(tz=timezone.utc) + timedelta(minutes=1),
        hosting_mode="hosted",
    )
    db.add(episode)
    db.commit()
    client.post(
        "/api/internal/podcast/episodes/" + str(episode.id) + "/status",
        params={"status": "published"},
    )
    assert cache.version(str(site_id)) == 1
    body = client.get("/api/mini/podcast/episodes", params={"limit": 10}).json()
    assert str(episode.id) in [item["id"] for item in body["items"]]


def test_ac2_columns_count_drops_after_offline(client, db):
    """栏目的已发布期数同步减少（栏目列表也随之失效）。"""
    before = {
        item["code"]: item["published_episode_count"]
        for item in client.get("/api/mini/podcast/columns").json()["items"]
    }
    episode = _newest_episode(db)
    code = _column_code(db, episode.column_id)
    client.post(
        "/api/internal/podcast/episodes/" + str(episode.id) + "/status",
        params={"status": "offline"},
    )
    after = {
        item["code"]: item["published_episode_count"]
        for item in client.get("/api/mini/podcast/columns").json()["items"]
    }
    assert after[code] == before[code] - 1


def test_ac2_no_column_cache_poisoning_between_columns(client, db):
    """不同 (column, cursor) 组合的缓存互不串页。"""
    all_first = client.get("/api/mini/podcast/episodes", params={"limit": 10}).json()
    column_first = client.get("/api/mini/podcast/episodes", params={"limit": 10, "column": "founder-dialogue"}).json()
    assert all_first["items"] != column_first["items"]
    for item in column_first["items"]:
        assert item["column"]["code"] == "founder-dialogue"