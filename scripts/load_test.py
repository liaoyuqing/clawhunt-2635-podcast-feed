
"""AC3 压测脚本：500 期虚构数据下访客请求的 P50/P95/P99。

特点：
- 多进程客户端（每个进程独立事件循环与连接池），避免单进程 GIL 把客户端自己变成瓶颈；
- 覆盖栏目筛选、不同 limit、带游标的翻页请求；
- 只依赖 httpx，不引入任何把数据发往境外的采集 SDK；
- 结果写 JSON 与 Markdown，供交付正文直接引用。

用法：
    python scripts/load_test.py --base-url http://127.0.0.1:9000 --requests 3000 \
        --procs 8 --conc-per-proc 5 --out-dir docs/checks --label "cache-hit-local"
"""
import argparse
import asyncio
import json
import multiprocessing as mp
import random
import statistics
import time
from datetime import datetime, timezone
from pathlib import Path

import httpx

COLUMN_CODES = [
    "founder-dialogue",
    "industry-insight",
    "member-story",
    "capital-view",
    "space-ops",
    "tech-frontier",
]


def percentile(values, pct):
    """最近秩法百分位，与常见 APM 口径一致。"""
    if not values:
        return float("nan")
    ordered = sorted(values)
    k = max(0, min(len(ordered) - 1, int(round((pct / 100.0) * len(ordered) + 0.5)) - 1))
    return ordered[k]


def _sync_warm_up(base_url):
    cursors = []
    with httpx.Client(timeout=60) as client:
        for code in [None, *COLUMN_CODES]:
            params = {"limit": 10}
            if code:
                params["column"] = code
            body = client.get(base_url + "/api/mini/podcast/episodes", params=params).json()
            if body.get("next_cursor"):
                cursors.append(body["next_cursor"])
        client.get(base_url + "/api/mini/podcast/columns")
    return cursors


async def _worker(base_url, cursors, count, conc, seed):
    latencies = []
    errors = []
    sem = asyncio.Semaphore(conc)
    limits = httpx.Limits(max_connections=conc + 4, max_keepalive_connections=conc)
    rng = random.Random(seed)
    async with httpx.AsyncClient(timeout=120, limits=limits) as client:
        async def one():
            async with sem:
                code = rng.choice([None, *COLUMN_CODES])
                params = {"limit": rng.choice([10, 20, 30])}
                if code:
                    params["column"] = code
                if cursors and rng.random() < 0.35:
                    params["cursor"] = rng.choice(cursors)
                started = time.perf_counter()
                response = await client.get(base_url + "/api/mini/podcast/episodes", params=params)
                latencies.append((time.perf_counter() - started) * 1000)
                if response.status_code != 200:
                    errors.append(str(response.status_code))
        await asyncio.gather(*(one() for _ in range(count)))
    return latencies, errors


def _run_process(base_url, cursors, count, conc, seed, queue):
    try:
        latencies, errors = asyncio.run(_worker(base_url, cursors, count, conc, seed))
        queue.put((latencies, errors))
    except Exception as exc:  # noqa: BLE001
        queue.put(([], ["worker-crash: " + type(exc).__name__ + ": " + str(exc)]))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--base-url", default="http://127.0.0.1:9000")
    parser.add_argument("--requests", type=int, default=3000)
    parser.add_argument("--procs", type=int, default=8)
    parser.add_argument("--conc-per-proc", type=int, default=5)
    parser.add_argument("--seed", type=int, default=20261205)
    parser.add_argument("--out-dir", default="docs/checks")
    parser.add_argument("--name", default="load-test-result")
    parser.add_argument("--label", default="guest-episodes")
    args = parser.parse_args()

    cursors = _sync_warm_up(args.base_url)
    per_proc = max(1, args.requests // args.procs)
    queue = mp.Queue()
    processes = [
        mp.Process(
            target=_run_process,
            args=(args.base_url, cursors, per_proc, args.conc_per_proc, args.seed + i, queue),
        )
        for i in range(args.procs)
    ]
    started = time.perf_counter()
    for process in processes:
        process.start()
    latencies = []
    errors = []
    for _ in processes:
        proc_latencies, proc_errors = queue.get()
        latencies.extend(proc_latencies)
        errors.extend(proc_errors)
    for process in processes:
        process.join()
    wall = time.perf_counter() - started

    latencies.sort()
    total = len(latencies)
    summary = {
        "label": args.label,
        "generated_at": datetime.now(tz=timezone.utc).isoformat(timespec="seconds"),
        "base_url": args.base_url,
        "requests_requested": args.requests,
        "requests_completed": total,
        "processes": args.procs,
        "concurrency_per_process": args.conc_per_proc,
        "concurrency_total": args.procs * args.conc_per_proc,
        "errors": len(errors),
        "error_examples": errors[:5],
        "wall_seconds": round(wall, 2),
        "throughput_rps": round(total / wall, 1) if wall else None,
        "min_ms": round(latencies[0], 2) if total else None,
        "mean_ms": round(statistics.fmean(latencies), 2) if total else None,
        "p50_ms": round(percentile(latencies, 50), 2) if total else None,
        "p95_ms": round(percentile(latencies, 95), 2) if total else None,
        "p99_ms": round(percentile(latencies, 99), 2) if total else None,
        "max_ms": round(latencies[-1], 2) if total else None,
        "p95_under_300ms": bool(total and percentile(latencies, 95) < 300),
    }
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / (args.name + ".json")).write_text(
        json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
