"""AC4：未登录请求的响应里不含 my_progress 字段（断言键不存在，而不是值为 null）。"""
from __future__ import annotations

import uuid

from sqlalchemy import select

from app.models import PodcastColumn, PodcastEpisode, PodcastListenProgress


def test_ac4_guest_items_have_no_my_progress_key(client):
    """访客请求：顶层 items 的每一项都不含 my_progress 键。"""
    body = client.get("/api/mini/podcast/episodes", params={"limit": 10}).json()
    assert len(body["items"]) == 10
    for item in body["items"]:
        assert "my_progress" not in item, "访客响应不应包含 my_progress 键"


def test_ac4_guest_response_text_has_no_my_progress(client):
    """原始响应文本层面复核：连字符串 my_progress 都不出现，避免序列化成 null 的情况。"""
    raw = client.get("/api/mini/podcast/episodes", params={"limit": 30}).text
    assert "my_progress" not in raw
    assert "position_sec" not in raw


def test_ac4_guest_with_cursor_still_no_progress(client):
    """翻页请求（带 cursor）同样不含进度字段。"""
    first = client.get("/api/mini/podcast/episodes", params={"limit": 5}).json()
    cursor = first["next_cursor"]
    body = client.get("/api/mini/podcast/episodes", params={"limit": 5, "cursor": cursor}).json()
    for item in body["items"]:
        assert "my_progress" not in item


def test_ac4_guest_cache_does_not_leak_progress(client, db, auth_headers, cache):
    """缓存串号防护：登录用户的响应不写缓存，随后访客请求不会拿到进度。"""
    site_id = db.execute(select(PodcastColumn.site_id).limit(1)).scalar_one()
    episodes = client.get("/api/mini/podcast/episodes", params={"limit": 3}).json()["items"]
    for item in episodes[:1]:
        db.add(
            PodcastListenProgress(
                id=uuid.uuid4(),
                org_id=db.execute(select(PodcastColumn.org_id).limit(1)).scalar_one(),
                site_id=site_id,
                user_id=uuid.UUID("bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb"),
                episode_id=uuid.UUID(item["id"]),
                position_sec=300,
                completed=False,
            )
        )
    db.commit()
    authed = client.get("/api/mini/podcast/episodes", params={"limit": 3}, headers=auth_headers).json()
    assert authed["items"][0]["my_progress"] is not None
    guest = client.get("/api/mini/podcast/episodes", params={"limit": 3}).json()
    for item in guest["items"]:
        assert "my_progress" not in item
    assert cache.get_json(cache.episodes_key(str(site_id), "", "", 3)) is not None


def test_ac4_authenticated_returns_progress_key_on_every_item(client, db, auth_headers):
    """登录用户：每一项都有 my_progress 键；无记录时为 null，有记录时为真实值。"""
    site_id = db.execute(select(PodcastColumn.site_id).limit(1)).scalar_one()
    org_id = db.execute(select(PodcastColumn.org_id).limit(1)).scalar_one()
    items = client.get("/api/mini/podcast/episodes", params={"limit": 10}).json()["items"]
    listed = client.get("/api/mini/podcast/episodes", params={"limit": 10}, headers=auth_headers).json()
    assert [i["id"] for i in listed["items"]] == [i["id"] for i in items]
    for item in listed["items"]:
        assert "my_progress" in item
        assert item["my_progress"] is None

    target_id = listed["items"][4]["id"]
    db.add(
        PodcastListenProgress(
            id=uuid.uuid4(),
            org_id=org_id,
            site_id=site_id,
            user_id=uuid.UUID("bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb"),
            episode_id=uuid.UUID(target_id),
            position_sec=412,
            completed=True,
        )
    )
    db.commit()
    refreshed = client.get("/api/mini/podcast/episodes", params={"limit": 10}, headers=auth_headers).json()
    row = next(i for i in refreshed["items"] if i["id"] == target_id)
    assert row["my_progress"] == {"position_sec": 412, "completed": True}
    others = [i for i in refreshed["items"] if i["id"] != target_id]
    assert all(i["my_progress"] is None for i in others)


def test_ac4_progress_is_batched_not_n_plus_one(client, db, auth_headers, engine, request):
    """整页进度用一条 IN 查询取回：整页 SQL 条数不随节目数增长。"""
    from tests.conftest import StatementRecorder

    site_id = db.execute(select(PodcastColumn.site_id).limit(1)).scalar_one()
    org_id = db.execute(select(PodcastColumn.org_id).limit(1)).scalar_one()
    episodes = client.get("/api/mini/podcast/episodes", params={"limit": 30}).json()["items"]
    for item in episodes:
        db.add(
            PodcastListenProgress(
                id=uuid.uuid4(),
                org_id=org_id,
                site_id=site_id,
                user_id=uuid.UUID("bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb"),
                episode_id=uuid.UUID(item["id"]),
                position_sec=60,
                completed=False,
            )
        )
    db.commit()

    small = StatementRecorder(engine)
    with small:
        client.get("/api/mini/podcast/episodes", params={"limit": 3}, headers=auth_headers)
    large = StatementRecorder(engine)
    with large:
        client.get("/api/mini/podcast/episodes", params={"limit": 30}, headers=auth_headers)

    progress_sql = [s for s in large.statements if "podcast_listen_progress" in s]
    guest_sql = [s for s in large.statements if "podcast_episode_guest" in s]
    assert len(progress_sql) == 1, "进度查询应为 1 条批量 SQL，实际 " + str(len(progress_sql))
    assert len(guest_sql) == 1, "嘉宾查询应为 1 条批量 SQL，实际 " + str(len(guest_sql))
    assert len(large.statements) == len(small.statements), (
        "整页 SQL 条数应与会话无关：limit=3 时 " + str(len(small.statements))
        + " 条，limit=30 时 " + str(len(large.statements)) + " 条"
    )


def test_ac4_unauthorized_token_rejected(client):
    """非法令牌不影响访客读，但带坏令牌应明确拒绝而不是静默降级为访客。"""
    response = client.get("/api/mini/podcast/episodes", headers={"Authorization": "Bearer not-a-jwt"})
    assert response.status_code == 401
    assert response.json()["detail"] == "身份令牌校验失败"