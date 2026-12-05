"""一条命令跑完全部检查：建表 -> 灌种 -> pytest -> 生成矩阵 -> 起服务取证 -> 压测。"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
from pathlib import Path
from urllib.error import URLError
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parent.parent
CHECKS = ROOT / "docs" / "checks"


def run(args: list[str], env: dict[str, str] | None = None) -> None:
    printable = " ".join(args)
    print("[run] " + printable, flush=True)
    merged = dict(os.environ)
    if env:
        merged.update(env)
    completed = subprocess.run(args, cwd=str(ROOT), env=merged)
    if completed.returncode != 0:
        raise SystemExit("[fail] " + printable + " 退出码 " + str(completed.returncode))


def wait_health(base_url: str, timeout: float = 60.0) -> None:
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            with urlopen(base_url + "/healthz", timeout=2) as response:
                if response.status == 200:
                    print("[ok] 服务就绪 " + base_url, flush=True)
                    return
        except (URLError, OSError):
            time.sleep(0.5)
    raise SystemExit("[fail] 服务在 " + str(timeout) + "s 内未就绪")


def main() -> int:
    parser = argparse.ArgumentParser(description="2635 全套检查")
    parser.add_argument("--port", type=int, default=9000)
    parser.add_argument("--workers", type=int, default=8)
    parser.add_argument("--requests", type=int, default=3000, help="每轮压测请求数")
    parser.add_argument("--rounds", type=int, default=5, help="压测轮数")
    parser.add_argument("--skip-load", action="store_true")
    args = parser.parse_args()

    if not os.environ.get("DATABASE_URL"):
        raise SystemExit("请先设置 DATABASE_URL")
    CHECKS.mkdir(parents=True, exist_ok=True)
    base_url = "http://127.0.0.1:" + str(args.port)

    run([sys.executable, "-m", "alembic", "upgrade", "head"])
    run([sys.executable, "-m", "scripts.seed_demo", "--episodes", "500"])
    run([sys.executable, "-m", "pytest", "-q", "--junitxml=docs/checks/pytest-postgres.xml"])
    run([sys.executable, "scripts/test_matrix.py"])

    server = subprocess.Popen(
        [
            sys.executable, "-m", "uvicorn", "app.main:app",
            "--host", "127.0.0.1", "--port", str(args.port),
            "--workers", str(args.workers), "--log-level", "warning",
        ],
        cwd=str(ROOT),
    )
    try:
        wait_health(base_url)
        run([
            sys.executable, "scripts/evidence.py",
            "--base-url", base_url,
            "--out-dir", "docs/checks",
            "--token", os.environ.get("MINI_IAM_STUB_TOKEN", ""),
        ])
        if not args.skip_load:
            for index in range(1, args.rounds + 1):
                run([
                    sys.executable, "scripts/load_test.py",
                    "--base-url", base_url,
                    "--requests", str(args.requests),
                    "--procs", "8", "--conc-per-proc", "5",
                    "--seed", str(20261205 + index),
                    "--out-dir", "docs/checks",
                    "--name", "load-test-run" + str(index),
                    "--label", "访客列表 cache-hit run" + str(index),
                ])
            run([sys.executable, "scripts/evidence.py", "--base-url", base_url,
                 "--out-dir", "docs/checks", "--token", os.environ.get("MINI_IAM_STUB_TOKEN", ""),
                 "--report-only"])
    finally:
        server.terminate()
        try:
            server.wait(timeout=20)
        except subprocess.TimeoutExpired:
            server.kill()

    print("[done] 证据与压测结果在 docs/checks/", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
