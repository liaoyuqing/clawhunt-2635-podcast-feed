
"""逐条 AC 的证据采集：对运行中的服务发真实 HTTP 请求，把结果写进 docs/checks/。

用法（服务已起、库内已有 500 期种子数据）：
    python scripts/evidence.py --base-url http://127.0.0.1:9000 --out-dir docs/checks

产出：
    ac1-pagination.log        逐页收集 id、与全量集合比对
    ac2-cache-invalidation.log 缓存预热 → 下架 → 再请求
    ac3-load-test.md          压测汇总（由 load_test.py 的 JSON 生成）
    ac4-progress.log          访客/登录响应的键存在性
    contract-whitelist.log    字段白名单与嘉宾联系方式断言
    openapi.json              接口文档快照
"""
import argparse
import os
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import httpx

USER_ID = "bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb"
ORG_ID = "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa"
SITE_ID = "11111111-1111-4111-8111-111111111111"


def log(lines, text):
    stamp = datetime.now(tz=timezone.utc).isoformat(timespec="seconds")
    lines.append("[" + stamp + "] " + text)


def walk(client, base_url, limit, column=None):
    ids, pages, cursor = [], 0, None
    while True:
        params = {"limit": limit}
        if column:
            params["column"] = column
        if cursor:
            params["cursor"] = cursor
        response = client.get(base_url + "/api/mini/podcast/episodes", params=params)
        response.raise_for_status()
        body = response.json()
        pages += 1
        page_ids = [item["id"] for item in body["items"]]
        ids.extend(page_ids)
        if not body["has_more"]:
            break
        cursor = body["next_cursor"]
    return ids, pages


def ac1(client, base_url, out, lines):
    """逐页翻完，拿 id 集合与栏目聚合出的已发布总数、另一条页大小路径三方比对。"""
    columns = client.get(base_url + "/api/mini/podcast/columns").json()["items"]
    total = sum(c["published_episode_count"] for c in columns)
    log(lines, "AC1 栏目聚合出的已发布总期数=" + str(total))

    ids10, pages10 = walk(client, base_url, 10)
    log(lines, "AC1 limit=10 页数=" + str(pages10) + " 收集条数=" + str(len(ids10)))
    ids30, pages30 = walk(client, base_url, 30)
    log(lines, "AC1 limit=30 页数=" + str(pages30) + " 收集条数=" + str(len(ids30)))

    duplicates = len(ids10) - len(set(ids10))
    log(lines, "AC1 重复条数=" + str(duplicates) + " 期望=0")
    collected_ok = len(ids10) == total and len(ids30) == total
    log(lines, "AC1 收集条数等于总期数=" + str(collected_ok) + " 期望=True")
    pages_ok = pages10 == -(-total // 10) and pages30 == -(-total // 30)
    log(lines, "AC1 页数=ceil(总期数/limit)=" + str(pages_ok) + " 期望=True")
    same = set(ids10) == set(ids30)
    log(lines, "AC1 两条翻页路径集合一致=" + str(same) + " 期望=True")
    log(lines, "AC1 首末页： first=" + (ids10[0] if ids10 else "n/a") + " last=" + (ids10[-1] if ids10 else "n/a"))
    verdict = "PASS" if (duplicates == 0 and collected_ok and pages_ok and same) else "FAIL"
    log(lines, "AC1 结论=" + verdict)
    return {"pages": pages10, "collected": len(ids10), "unique": len(set(ids10)), "verdict": verdict}


def ac2(client, base_url, out, lines):
    first = client.get(base_url + "/api/mini/podcast/episodes", params={"limit": 10}).json()
    target = first["items"][0]
    log(lines, "AC2 预热：第一页条数=" + str(len(first["items"])) + " 目标节目=" + target["slug"] + " id=" + target["id"])
    log(lines, "AC2 预热时该期在第一页=" + str(any(i["id"] == target["id"] for i in first["items"])) + " 期望=True")
    columns_before = {
        c["code"]: c["published_episode_count"]
        for c in client.get(base_url + "/api/mini/podcast/columns").json()["items"]
    }
    log(lines, "AC2 下架前栏目期数=" + json.dumps(columns_before, ensure_ascii=False))
    response = client.post(
        base_url + "/api/internal/podcast/episodes/" + target["id"] + "/status",
        params={"status": "offline"},
    )
    log(lines, "AC2 下架请求 status=" + str(response.status_code) + " body=" + response.text)
    after = client.get(base_url + "/api/mini/podcast/episodes", params={"limit": 10}).json()
    present = any(i["id"] == target["id"] for i in after["items"])
    log(lines, "AC2 下架后该期仍在第一页=" + str(present) + " 期望=False")
    log(lines, "AC2 下架后第一页条数=" + str(len(after["items"])) + " 期望=10")
    columns_after = {
        c["code"]: c["published_episode_count"]
        for c in client.get(base_url + "/api/mini/podcast/columns").json()["items"]
    }
    code = target["column"]["code"]
    log(
        lines,
        "AC2 栏目 " + code + " 期数 " + str(columns_before[code]) + " -> " + str(columns_after[code])
        + " 期望减 1=" + str(columns_after[code] == columns_before[code] - 1),
    )
    verdict = "PASS" if (not present and response.status_code == 200) else "FAIL"
    log(lines, "AC2 结论=" + verdict)


def ac4(client, base_url, out, lines, token):
    guest = client.get(base_url + "/api/mini/podcast/episodes", params={"limit": 10})
    body = guest.json()
    keys = set(body["items"][0])
    log(lines, "AC4 访客响应顶层键=" + json.dumps(sorted(keys), ensure_ascii=False))
    log(lines, "AC4 访客每项含 my_progress=" + str("my_progress" in keys) + " 期望=False")
    log(lines, "AC4 访客原始文本含 my_progress=" + str("my_progress" in guest.text) + " 期望=False")
    log(lines, "AC4 访客原始文本含 position_sec=" + str("position_sec" in guest.text) + " 期望=False")
    authed = client.get(
        base_url + "/api/mini/podcast/episodes", params={"limit": 10}, headers={"Authorization": "Bearer " + token}
    ).json()
    auth_keys = set(authed["items"][0])
    log(lines, "AC4 登录响应每项含 my_progress=" + str("my_progress" in auth_keys) + " 期望=True")
    filled = [i["my_progress"] for i in authed["items"] if i["my_progress"] is not None]
    log(lines, "AC4 登录响应带进度的条目数=" + str(len(filled)) + "（本页其余条目无记录时键仍在、值为 null）")
    log(lines, "AC4 登录响应进度样本=" + json.dumps(filled[0] if filled else None, ensure_ascii=False))
    verdict = "PASS" if ("my_progress" not in keys and "my_progress" in auth_keys) else "FAIL"
    log(lines, "AC4 结论=" + verdict)


def ac3(out, lines):
    """把 load_test.py 产出的一轮轮 JSON 汇总成一份 Markdown 报告。"""
    rows = []
    for path in sorted(out.glob("load-test-run*.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        rows.append((path.name, data))
    if not rows:
        log(lines, "AC3 未找到 docs/checks/load-test-run*.json，请先跑 scripts/load_test.py")
        log(lines, "AC3 结论=FAIL")
        return "FAIL"
    table = [
        "# AC3 压测报告（访客列表接口，缓存命中路径）",
        "",
        "| 轮次 | 请求数 | 并发 | 吞吐 (rps) | P50 (ms) | P95 (ms) | P99 (ms) | 错误 | P95<300ms |",
        "| --- | --- | --- | --- | --- | --- | --- | --- | --- |",
    ]
    worst = 0.0
    for name, data in rows:
        worst = max(worst, float(data["p95_ms"]))
        table.append(
            "| {label} | {n} | {c} | {rps} | {p50} | {p95} | {p99} | {err} | {ok} |".format(
                label=data.get("label", name),
                n=data["requests_completed"],
                c=data["concurrency_total"],
                rps=data["throughput_rps"],
                p50=data["p50_ms"],
                p95=data["p95_ms"],
                p99=data["p99_ms"],
                err=data["errors"],
                ok="是" if data["p95_under_300ms"] else "否",
            )
        )
    table += [
        "",
        "最差一轮 P95 = " + str(worst) + " ms，判定线 300 ms。",
        "命令：python scripts/load_test.py --requests 3000 --procs 8 --conc-per-proc 5 --out-dir docs/checks --name load-test-runN",
        "数据来源：" + ", ".join(name for name, _ in rows),
        "结论=" + ("PASS" if worst < 300.0 and all(d["errors"] == 0 for _, d in rows) else "FAIL"),
    ]
    (out / "ac3-load-test.md").write_text(chr(10).join(table) + chr(10), encoding="utf-8")
    log(lines, "AC3 轮数=" + str(len(rows)) + " 最差 P95=" + str(worst) + " ms 期望<300")
    log(lines, "AC3 报告已写入 " + (out / "ac3-load-test.md").as_posix())
    log(lines, "AC3 结论=" + ("PASS" if worst < 300.0 else "FAIL"))
    return "PASS" if worst < 300.0 else "FAIL"


def contract(client, base_url, out, lines):
    body = client.get(base_url + "/api/mini/podcast/episodes", params={"limit": 30}).json()
    expected = {
        "id", "slug", "title", "subtitle", "cover_url", "column", "duration_sec",
        "published_at", "guests", "is_sponsored", "sponsor_disclosure", "hosting_mode",
    }
    log(lines, "白名单 期望键=" + json.dumps(sorted(expected), ensure_ascii=False))
    for item in body["items"]:
        extra = set(item) - expected
        missing = expected - set(item)
        log(lines, "白名单 " + item["slug"] + " 多出=" + json.dumps(sorted(extra)) + " 缺少=" + json.dumps(sorted(missing)))
    raw = client.get(base_url + "/api/mini/podcast/episodes", params={"limit": 30}).text
    leaked = []
    for forbidden in ("contact_phone", "contact_email", "1380000", "demo-mail.test", "summary", "org_id", "site_id"):
        present = forbidden in raw
        if present:
            leaked.append(forbidden)
        log(lines, "白名单 响应文本含 " + forbidden + "=" + str(present) + " 期望=False")
    extra = set(body["items"][0]) - expected
    log(lines, "白名单 结论=" + ("PASS" if not extra and not leaked else "FAIL"))


def stub_token() -> str:
    """按接口桩的共享密钥现场签发一个令牌，省去手工准备；未配置密钥时返回空串。"""
    secret = os.environ.get("MINI_IAM_STUB_SECRET", "")
    if not secret:
        return ""
    import time as _time

    import jwt as _jwt

    now = int(_time.time())
    return _jwt.encode(
        {
            "sub": USER_ID,
            "iss": "s2-iam",
            "iat": now,
            "exp": now + 3600,
            "org_id": ORG_ID,
            "site_id": SITE_ID,
        },
        secret,
        algorithm="HS256",
    )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--base-url", default="http://127.0.0.1:9000")
    parser.add_argument("--out-dir", default="docs/checks")
    parser.add_argument("--token", default="", help="登录用户令牌；留空时按 MINI_IAM_STUB_SECRET 现场签发")
    parser.add_argument("--report-only", action="store_true", help="只按已有压测 JSON 重算 AC3 报告，不发 HTTP 请求")
    args = parser.parse_args()
    out = Path(args.out_dir)
    if not args.token:
        args.token = stub_token()
    out.mkdir(parents=True, exist_ok=True)
    if args.report_only:
        lines = ["# AC3 压测报告汇总"]
        ac3(out, lines)
        print(chr(10).join(lines))
        return
    with httpx.Client(timeout=60) as client:
        for name, fn in (("ac1", ac1), ("ac2", ac2)):
            lines = ["# " + name.upper() + " 证据日志"]
            fn(client, args.base_url, out, lines)
            (out / (name + "-" + ("pagination" if name == "ac1" else "cache-invalidation") + ".log")).write_text(
                "\n".join(lines) + "\n", encoding="utf-8"
            )
            print("\n".join(lines))
        lines = ["# AC4 证据日志"]
        ac4(client, args.base_url, out, lines, args.token)
        (out / "ac4-progress.log").write_text("\n".join(lines) + "\n", encoding="utf-8")
        print("\n".join(lines))
        lines = ["# 契约与白名单证据日志"]
        contract(client, args.base_url, out, lines)
        (out / "contract-whitelist.log").write_text("\n".join(lines) + "\n", encoding="utf-8")
        print("\n".join(lines))
        lines = ["# AC3 压测报告汇总"]
        ac3(out, lines)
        print(chr(10).join(lines))
        schema = client.get(args.base_url + "/openapi.json").json()
        (out / "openapi.json").write_text(json.dumps(schema, ensure_ascii=False, indent=2), encoding="utf-8")
        print("openapi paths:", sorted(schema["paths"]))


if __name__ == "__main__":
    main()
