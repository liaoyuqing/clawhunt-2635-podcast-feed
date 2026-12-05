# AC3 压测报告（访客列表接口，缓存命中路径）

| 轮次 | 请求数 | 并发 | 吞吐 (rps) | P50 (ms) | P95 (ms) | P99 (ms) | 错误 | P95<300ms |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 访客列表 cache-hit run1 | 3000 | 40 | 365.5 | 36.03 | 261.43 | 1189.17 | 0 | 是 |
| 访客列表 cache-hit run2 | 3000 | 40 | 426.3 | 40.31 | 102.43 | 140.34 | 0 | 是 |
| 访客列表 cache-hit run3 | 3000 | 40 | 426.6 | 31.12 | 89.64 | 130.67 | 0 | 是 |
| 访客列表 cache-hit run4 | 3000 | 40 | 618.8 | 28.05 | 58.26 | 73.66 | 0 | 是 |
| 访客列表 cache-hit run5 | 3000 | 40 | 558.0 | 34.38 | 79.25 | 105.15 | 0 | 是 |

最差一轮 P95 = 261.43 ms，判定线 300 ms。
命令：python scripts/load_test.py --requests 3000 --procs 8 --conc-per-proc 5 --out-dir docs/checks --name load-test-runN
数据来源：load-test-run1.json, load-test-run2.json, load-test-run3.json, load-test-run4.json, load-test-run5.json
结论=PASS
