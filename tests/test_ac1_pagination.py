"""AC1：500 期节目翻页遍历，无重复、无遗漏。"""
from __future__ import annotations

from sqlalchemy import select

from app.models import PodcastColumn, PodcastEpisode


def _expected_ids(db) -> list[str]:
    """数据库侧的权威答案：已发布、未软删、所属栏目启用且未删。"""
    stmt = (
        select(PodcastEpisode.id)
        .join(PodcastColumn, PodcastColumn.id == PodcastEpisode.column_id)
        .where(
            PodcastEpisode.status == "published",
            PodcastEpisode.deleted_at.is_(None),
            PodcastEpisode.published_at.is_not(None),
            PodcastColumn.is_enabled.is_(True),
            PodcastColumn.deleted_at.is_(None),
        )
        .order_by(PodcastEpisode.published_at.desc(), PodcastEpisode.id.desc())
    )
    return [str(row[0]) for row in db.execute(stmt)]


def _walk(client, limit: int, column: str | None = None) -> tuple[list[str], int]:
    """按 next_cursor 逐页翻到底，返回收集到的 id 序列与页数。"""
    ids: list[str] = []
    pages = 0
    cursor: str | None = None
    while True:
        params: dict[str, object] = {"limit": limit}
        if column:
            params["column"] = column
        if cursor:
            params["cursor"] = cursor
        response = client.get("/api/mini/podcast/episodes", params=params)
        assert response.status_code == 200, response.text
        body = response.json()
        pages += 1
        ids.extend(item["id"] for item in body["items"])
        if not body["has_more"]:
            assert body["next_cursor"] is None
            break
        cursor = body["next_cursor"]
        assert cursor, "has_more 为真时必须给出 next_cursor"
        assert pages < 200, "翻页次数异常，疑似游标没有推进"
    return ids, pages


def test_ac1_seed_size(client, db):
    """数据集确实是 500 期已发布节目（外加 8 条非发布态与 4 条软删除样本）。"""
    ids = _expected_ids(db)
    assert len(ids) == 500


def test_ac1_walk_pages_limit10(client, db):
    expected = _expected_ids(db)
    ids, pages = _walk(client, limit=10)
    assert pages == 50
    assert len(ids) == 500
    assert len(set(ids)) == 500, "翻页出现重复项"
    assert ids == expected, "翻页顺序或内容与全量集合不一致"


def test_ac1_walk_pages_page_size_coprime(client, db):
    """页大小 7 与 500 不整除，能在非整页边界处验证游标推进。"""
    expected = _expected_ids(db)
    ids, pages = _walk(client, limit=7)
    assert pages == 72
    assert len(set(ids)) == 500
    assert set(ids) == set(expected)


def test_ac1_walk_pages_limit30(client, db):
    expected = _expected_ids(db)
    ids, pages = _walk(client, limit=30)
    assert pages == 17
    assert set(ids) == set(expected)
    assert len(ids) == 500


def test_ac1_column_filter_walk(client, db):
    """按栏目翻页：每个栏目的结果等于全量集合里的该栏目子集，且互不重叠。"""
    all_expected = _expected_ids(db)
    seen: list[str] = []
    codes = [row[0] for row in db.execute(select(PodcastColumn.code).where(PodcastColumn.is_enabled.is_(True)))]
    assert len(codes) == 6
    for code in codes:
        ids, _ = _walk(client, limit=9, column=code)
        assert len(set(ids)) == len(ids)
        seen.extend(ids)
    assert len(seen) == len(set(seen)) == len(all_expected) == 500


def test_ac1_published_at_desc_strict(client, db):
    """跨页整体有序：相邻两条满足 (published_at, id) 严格降序。"""
    ids, _ = _walk(client, limit=13)
    rows = {
        str(row[0]): (row[1], str(row[2]))
        for row in db.execute(select(PodcastEpisode.id, PodcastEpisode.published_at, PodcastEpisode.id))
    }
    keys = [rows[i] for i in ids]
    for earlier, later in zip(keys, keys[1:]):
        assert (earlier[0], earlier[1]) > (later[0], later[1]), "分页顺序不是 (published_at, id) 严格降序"


def test_ac1_shared_published_at_does_not_break_cursor(client, db):
    """同一 published_at 上有多期节目时，游标仍能逐条推进（复合键兜底）。"""
    from sqlalchemy import func

    duplicated = db.execute(
        select(PodcastEpisode.published_at, func.count(PodcastEpisode.id))
        .where(PodcastEpisode.status == "published", PodcastEpisode.deleted_at.is_(None))
        .group_by(PodcastEpisode.published_at)
        .having(func.count(PodcastEpisode.id) > 1)
    ).all()
    assert duplicated, "数据集应包含同一发布时间的多期节目"
    ids, _ = _walk(client, limit=3)
    assert len(set(ids)) == 500