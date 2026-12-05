"""契约与安全：字段白名单、嘉宾联系方式不外泄、limit/游标边界。"""
from __future__ import annotations

import json

from app.schemas import EPISODE_PUBLIC_FIELDS, GUEST_PUBLIC_FIELDS


def test_contract_episode_field_set_is_exactly_the_whitelist(client):
    """每一项的键集合与白名单完全相等（多一个键都算失败）。"""
    body = client.get("/api/mini/podcast/episodes", params={"limit": 10}).json()
    for item in body["items"]:
        assert set(item) == set(EPISODE_PUBLIC_FIELDS), (
            "响应字段与白名单不一致，多出：" + str(set(item) - set(EPISODE_PUBLIC_FIELDS))
            + "，缺少：" + str(set(EPISODE_PUBLIC_FIELDS) - set(item))
        )


def test_contract_guest_keys_and_no_contact_info(client):
    """嘉宾只暴露显示名与企业简称；电话/邮箱在整段响应文本里都不出现。"""
    raw = client.get("/api/mini/podcast/episodes", params={"limit": 30}).text
    assert "contact_phone" not in raw
    assert "contact_email" not in raw
    assert "demo-mail.test" not in raw, "测试数据里的虚构邮箱域名不应出现"
    assert "1380000" not in raw, "测试数据里的虚构手机号不应出现"
    body = json.loads(raw)
    guest_seen = 0
    for item in body["items"]:
        for guest in item["guests"]:
            guest_seen += 1
            assert set(guest) == set(GUEST_PUBLIC_FIELDS)
    assert guest_seen > 0


def test_contract_summary_and_internal_fields_not_exposed(client):
    """节目摘要、内部状态、org 与站点标识都不在响应里。"""
    raw = client.get("/api/mini/podcast/episodes", params={"limit": 30}).text
    for forbidden in ("summary", "org_id", "site_id", "created_by", "deleted_at", "is_enabled"):
        assert forbidden not in raw, "响应不应包含内部字段 " + forbidden


def test_contract_guests_capped_at_two(client, db):
    """数据里存在 3 位嘉宾的节目，响应必须只给前 2 位且顺序稳定。"""
    from sqlalchemy import func, select

    from app.models import PodcastEpisodeGuest

    counts = db.execute(
        select(PodcastEpisodeGuest.episode_id, func.count(PodcastEpisodeGuest.id))
        .group_by(PodcastEpisodeGuest.episode_id)
        .having(func.count(PodcastEpisodeGuest.id) == 3)
    ).all()
    assert counts, "数据集应包含 3 位嘉宾的节目"
    target = str(counts[0][0])
    found = False
    cursor = None
    for _ in range(80):
        params = {"limit": 30}
        if cursor:
            params["cursor"] = cursor
        body = client.get("/api/mini/podcast/episodes", params=params).json()
        for item in body["items"]:
            assert len(item["guests"]) <= 2
            if item["id"] == target:
                assert len(item["guests"]) == 2
                found = True
        if not body["has_more"]:
            break
        cursor = body["next_cursor"]
        if found:
            break
    assert found


def test_contract_sponsored_episode_carries_disclosure(client):
    """赞助节目必须带披露文案；非赞助节目为 null。"""
    body = client.get("/api/mini/podcast/episodes", params={"limit": 30}).json()
    sponsored = 0
    for item in body["items"]:
        if item["is_sponsored"]:
            sponsored += 1
            assert item["sponsor_disclosure"], "赞助节目必须给出披露标签"
        else:
            assert item["sponsor_disclosure"] is None
    assert sponsored > 0


def test_contract_limit_default_and_cap(client):
    """limit 默认 10；传 100 时按 30 处理并在响应里体现。"""
    assert len(client.get("/api/mini/podcast/episodes").json()["items"]) == 10
    assert len(client.get("/api/mini/podcast/episodes", params={"limit": 30}).json()["items"]) == 30
    assert len(client.get("/api/mini/podcast/episodes", params={"limit": 100}).json()["items"]) == 30


def test_contract_invalid_cursor_returns_422(client):
    """伪造游标返回 422 与机器可读错误码，而不是静默返回第一页。"""
    response = client.get("/api/mini/podcast/episodes", params={"cursor": "not-a-cursor"})
    assert response.status_code == 422
    assert response.json()["detail"]["code"] == "invalid_cursor"


def test_contract_tampered_cursor_rejected(client):
    """把游标改成只含单个字段的对象也要拒绝（复合键契约）。"""
    import base64

    payload = base64.urlsafe_b64encode(b'{"p":"2026-01-01T00:00:00Z"}').decode().rstrip("=")
    response = client.get("/api/mini/podcast/episodes", params={"cursor": payload})
    assert response.status_code == 422


def test_contract_columns_only_enabled(client):
    """栏目列表只含启用栏目，并带已发布期数。"""
    body = client.get("/api/mini/podcast/columns").json()
    codes = [item["code"] for item in body["items"]]
    assert len(codes) == 6
    assert "archive-legacy" not in codes
    assert sum(item["published_episode_count"] for item in body["items"]) == 500


def test_contract_openapi_documents_both_endpoints(client):
    """OpenAPI 文档里两个接口都在，且参数有说明。"""
    schema = client.get("/openapi.json").json()
    assert "/api/mini/podcast/columns" in schema["paths"]
    assert "/api/mini/podcast/episodes" in schema["paths"]
    params = schema["paths"]["/api/mini/podcast/episodes"]["get"]["parameters"]
    names = {p["name"] for p in params}
    assert {"column", "cursor", "limit"} <= names