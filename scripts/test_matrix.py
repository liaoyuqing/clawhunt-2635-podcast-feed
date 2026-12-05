
"""从 pytest JUnit XML 生成「用例 -> AC」对照矩阵，输出 docs/checks/test-matrix.md。"""
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

AC_MAP = {
    "test_ac1_": "AC1 翻页无重复无遗漏",
    "test_ac2_": "AC2 下架后缓存失效",
    "test_ac4_": "AC4 访客无 my_progress",
    "test_contract_": "契约：字段白名单 / limit 边界 / 游标校验",
}

def classify(name: str) -> str:
    for prefix, label in AC_MAP.items():
        if name.startswith(prefix):
            return label
    return "其他"

def main() -> int:
    out_dir = Path("docs/checks")
    rows = []
    for path in sorted(out_dir.glob("pytest-*.xml")):
        tree = ET.parse(path)
        suite = tree.getroot().find("testsuite")
        env = "PostgreSQL 16" if "postgres" in path.name else "SQLite"
        for case in suite.findall("testcase"):
            status = "passed"
            if case.find("failure") is not None or case.find("error") is not None:
                status = "FAILED"
            elif case.find("skipped") is not None:
                status = "skipped"
            rows.append((env, case.get("classname", "").split(".")[-1], case.get("name", ""), status, case.get("time", "")))
    lines = [
        "# 测试矩阵（用例 -> 验收标准）",
        "",
        "由 docs/checks/pytest-sqlite.xml 与 docs/checks/pytest-postgres.xml 自动汇总。",
        "",
        "| 环境 | 文件 | 用例 | 覆盖 | 结果 | 耗时(s) |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for env, cls, name, status, elapsed in rows:
        lines.append("| " + env + " | " + cls + ".py | " + name + " | " + classify(name) + " | " + status + " | " + elapsed + " |")
    failed = [r for r in rows if r[3] != "passed"]
    lines += ["", "合计 " + str(len(rows)) + " 条，失败 " + str(len(failed)) + " 条。"]
    (out_dir / "test-matrix.md").write_text(chr(10).join(lines) + chr(10), encoding="utf-8")
    print("rows=" + str(len(rows)) + " failed=" + str(len(failed)))
    print("written docs/checks/test-matrix.md")
    return 0 if not failed else 1

if __name__ == "__main__":
    sys.exit(main())
