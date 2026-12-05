"""虚构演示数据：6 个栏目 + 500 期已发布节目 + 少量非发布态节目。

全部名称、企业简称、联系方式均为虚构，不对应任何真实企业或个人。
"""
from __future__ import annotations

import argparse
import os
import random
import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.db import init_engine
from app.models import (
    PodcastColumn,
    PodcastEpisode,
    PodcastEpisodeGuest,
    PodcastListenProgress,
)

ORG_ID = uuid.UUID("aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa")
SITE_ID = uuid.UUID("11111111-1111-4111-8111-111111111111")

COLUMNS = [
    ("founder-dialogue", "创始人对话", "https://cdn.demo-podcast.test/covers/founder-dialogue.jpg"),
    ("industry-insight", "产业观察", "https://cdn.demo-podcast.test/covers/industry-insight.jpg"),
    ("member-story", "会员故事", "https://cdn.demo-podcast.test/covers/member-story.jpg"),
    ("capital-view", "资本视角", "https://cdn.demo-podcast.test/covers/capital-view.jpg"),
    ("space-ops", "空间运营笔记", "https://cdn.demo-podcast.test/covers/space-ops.jpg"),
    ("tech-frontier", "技术前沿", "https://cdn.demo-podcast.test/covers/tech-frontier.jpg"),
]

SURNAMES = list("赵钱孙李周吴郑王冯陈褚卫蒋沈韩杨朱秦尤许")
GIVEN = ["岩", "澜", "舟", "禾", "石", "川", "野", "澄", "墨", "辛"]
SUFFIX = ["科技", "智造", "实业", "供应链", "新材", "云服", "数科", "文旅", "生物", "能源"]
PREFIX = ["恒", "卓", "启", "筑", "朗", "阔", "远", "知", "同", "和"]

HOSTING_MODES = ["hosted", "remote", "hybrid"]


def _guest_name(rng: random.Random) -> str:
    return rng.choice(SURNAMES) + rng.choice(GIVEN)


def _company(rng: random.Random) -> str:
    return rng.choice(PREFIX) + rng.choice(SUFFIX)


def seed(db: Session, episodes: int = 500, seed_value: int = 20261205) -> dict[str, int]:
    """写入确定性的虚构数据集（同一 seed 每次生成同样的数据）。"""
    rng = random.Random(seed_value)
    for model in (PodcastListenProgress, PodcastEpisodeGuest, PodcastEpisode, PodcastColumn):
        db.execute(delete(model))
    db.commit()

    columns: list[PodcastColumn] = []
    for index, (code, name, cover) in enumerate(COLUMNS):
        column = PodcastColumn(
            id=uuid.uuid4(),
            org_id=ORG_ID,
            site_id=SITE_ID,
            code=code,
            name=name,
            cover_url=cover,
            is_enabled=True,
            sort_order=index,
        )
        db.add(column)
        columns.append(column)
    # 一个停用的栏目：不应出现在栏目列表里，其节目也不应出现在节目列表里
    disabled = PodcastColumn(
        id=uuid.uuid4(),
        org_id=ORG_ID,
        site_id=SITE_ID,
        code="archive-legacy",
        name="历史归档（已停用）",
        cover_url=None,
        is_enabled=False,
        sort_order=99,
    )
    db.add(disabled)
    db.commit()

    base = datetime(2026, 1, 1, 9, 0, tzinfo=timezone.utc)
    created = 0
    # 故意让 published_at 落在 2 秒粒度的网格上：大量节目共享同一发布时间，
    # 只有靠 (published_at, id) 复合游标才能保证翻页不重不漏。
    for i in range(episodes):
        column = columns[i % len(columns)]
        published_at = base + timedelta(seconds=7200 * (i // 4))
        is_sponsored = (i % 17 == 0)
        episode = PodcastEpisode(
            id=uuid.uuid4(),
            org_id=ORG_ID,
            site_id=SITE_ID,
            column_id=column.id,
            slug=f"ep-{i + 1:04d}",
            title=f"第 {i + 1} 期 · {column.name}：会员企业成长路径访谈",
            subtitle=None if i % 5 == 0 else f"与{_guest_name(rng)}聊产业协同的第 {i + 1} 个切面",
            cover_url=f"https://cdn.demo-podcast.test/covers/ep-{i + 1:04d}.jpg",
            duration_sec=1200 + (i * 37) % 2400,
            status="published",
            published_at=published_at,
            is_sponsored=is_sponsored,
            sponsor_disclosure=("本期由" + _company(rng) + "赞助播出") if is_sponsored else None,
            hosting_mode=HOSTING_MODES[i % len(HOSTING_MODES)],
            summary="本期摘要仅用于后台，不进入小程序响应。",
        )
        db.add(episode)
        created += 1
        guest_count = i % 4  # 0~3 位，超过 2 位时只应返回前 2 位
        for g in range(guest_count):
            db.add(
                PodcastEpisodeGuest(
                    id=uuid.uuid4(),
                    org_id=ORG_ID,
                    site_id=SITE_ID,
                    episode_id=episode.id,
                    display_name=_guest_name(rng),
                    company_short_name=_company(rng),
                    contact_phone="1380000" + f"{1000 + g:04d}",
                    contact_email=f"guest{g}@demo-mail.test",
                    sort_order=g,
                )
            )
    db.commit()

    extras = {
        "draft": 4,
        "offline": 4,
    }
    extra_rows = 0
    for status, count in extras.items():
        for j in range(count):
            episode = PodcastEpisode(
                id=uuid.uuid4(),
                org_id=ORG_ID,
                site_id=SITE_ID,
                column_id=columns[j % len(columns)].id,
                slug=f"extra-{status}-{j}",
                title=f"未发布样例（{status}）{j}",
                duration_sec=600,
                status=status,
                published_at=base - timedelta(days=1 + j),
                hosting_mode="hosted",
            )
            db.add(episode)
            extra_rows += 1
    for j in range(4):
        episode = PodcastEpisode(
            id=uuid.uuid4(),
            org_id=ORG_ID,
            site_id=SITE_ID,
            column_id=columns[j % len(columns)].id,
            slug=f"extra-deleted-{j}",
            title=f"已软删除样例 {j}",
            duration_sec=600,
            status="published",
            published_at=base - timedelta(days=10 + j),
            hosting_mode="hosted",
            deleted_at=base - timedelta(days=1),
        )
        db.add(episode)
        extra_rows += 1

    # 停用栏目下的节目：同样不应出现在列表里
    for j in range(3):
        episode = PodcastEpisode(
            id=uuid.uuid4(),
            org_id=ORG_ID,
            site_id=SITE_ID,
            column_id=disabled.id,
            slug=f"extra-disabled-col-{j}",
            title=f"停用栏目下的节目 {j}",
            duration_sec=600,
            status="published",
            published_at=base - timedelta(days=20 + j),
            hosting_mode="hosted",
        )
        db.add(episode)
        extra_rows += 1
    # 演示用收听进度：给固定的虚构用户写两条，便于验证登录响应的 my_progress
    demo_user = uuid.UUID("bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb")
    # 挂在列表第 6、7 条上：验收脚本会下架第一条，进度样本因此不会被动到。
    demo_rows = db.execute(
        select(PodcastEpisode.id)
        .where(PodcastEpisode.status == "published", PodcastEpisode.deleted_at.is_(None))
        .order_by(PodcastEpisode.published_at.desc(), PodcastEpisode.id.desc())
        .offset(5)
        .limit(2)
    ).scalars().all()
    for index, episode_id in enumerate(demo_rows):
        db.add(
            PodcastListenProgress(
                id=uuid.uuid4(),
                org_id=ORG_ID,
                site_id=SITE_ID,
                user_id=demo_user,
                episode_id=episode_id,
                position_sec=420 + index * 60,
                completed=index == 1,
            )
        )
    db.commit()

    return {
        "columns": len(columns),
        "episodes": created,
        "non_public": extra_rows,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="写入虚构演示数据")
    parser.add_argument("--episodes", type=int, default=500)
    args = parser.parse_args()
    url = os.environ.get("DATABASE_URL")
    if not url:
        raise SystemExit("请先设置环境变量 DATABASE_URL")
    init_engine(url)
    from app.db import _factory  # noqa: PLC0415

    assert _factory is not None
    with _factory() as db:
        stats = seed(db, episodes=args.episodes)
    print(stats)


if __name__ == "__main__":
    main()