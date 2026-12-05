# 2635 · 小程序创始人播客栏目读接口

会员空间平台小程序端「创始人播客栏目」的两个公开读接口：栏目列表与节目游标分页。
FastAPI + SQLAlchemy 2 + Alembic + PostgreSQL 16 + Redis。

- 仓库：https://github.com/liaoyuqing/clawhunt-2635-podcast-feed
- 分支：`main`
- 交付提交：`main` 分支 HEAD，代码、文档与 `docs/checks/` 证据在同一棵树内，共 50 个文件；代码基线提交 `099a80d65503063ea51bfc19e14e354b5c774a83`
- 说明：本文件每修订一次 HEAD 就会变，因此交付时的 HEAD 完整 sha 记录在交付说明正文里，不在此硬编码
- 匿名可读校验：`https://raw.githubusercontent.com/liaoyuqing/clawhunt-2635-podcast-feed/main/README.md` 与 `https://codeload.github.com/liaoyuqing/clawhunt-2635-podcast-feed/tar.gz/refs/heads/main` 均返回 200

## 1. 依赖

Python 3.11+；运行依赖见 `requirements.txt`：fastapi 0.115.6 / uvicorn 0.34.0 / SQLAlchemy 2.0.36 / psycopg 3.2.3（二进制轮子）/ alembic 1.14.0 / redis 8.1.0 / pydantic 2.10.4 / PyJWT 2.10.1；测试依赖 httpx 0.27.2 / pytest 8.4.2 / pytest-timeout 2.3.1 / fakeredis 2.41.0。

```bash
python -m pip install -r requirements.txt
```

所有连接串与密钥只从环境变量读取，仓库里没有任何真实口令。

| 变量 | 必填 | 说明 |
| --- | --- | --- |
| `DATABASE_URL` | 是 | 形如 `postgresql+psycopg://user:<password>@host:port/dbname` |
| `REDIS_URL` | 否 | 留空时接口不缓存，直接读库（便于对比基线） |
| `PODCAST_CACHE_TTL_SECONDS` | 否 | 默认 60 |
| `PODCAST_CACHE_PREFIX` | 否 | 默认 `podcast:mini:v1` |
| `PODCAST_DEFAULT_SITE_ID` | 否 | 令牌未带 `site_id` 时使用的站点 |
| `MINI_IAM_MODE` | 否 | 默认 `stub`（S2-IAM 接口桩），见第 6 节 |
| `MINI_IAM_STUB_SECRET` | stub 模式必填 | 接口桩校验令牌用的共享密钥 |
| `THREAD_POOL_SIZE` | 否 | 同步端点的 anyio 线程池上限，默认 120 |

## 2. 安装与运行

```bash
# 1) 建表（只从 DATABASE_URL 读连接串）
python -m alembic upgrade head

# 2) 灌 500 期虚构节目 + 6 个启用栏目（另有 15 条非发布态样本用于反向验证）
python -m scripts.seed_demo --episodes 500

# 3) 起服务（压测与证据采集用的都是 8 worker）
python -m uvicorn app.main:app --host 127.0.0.1 --port 9000 --workers 8
```

接口：

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | `/api/mini/podcast/columns` | 启用中的栏目 + 已发布期数 |
| GET | `/api/mini/podcast/episodes?column=&cursor=&limit=` | 节目游标分页 |
| POST | `/api/internal/podcast/episodes/{id}/status?status=published\|offline\|deleted` | 运营侧发布/下架，触发缓存失效（演示用） |
| GET | `/openapi.json` | OpenAPI 3.1 文档 |
| GET | `/healthz` | 存活探针 |

## 3. 测试

```bash
# 离线：SQLite + fakeredis（无需任何外部服务）
python -m pytest -q

# 真实中间件：PostgreSQL 16 + Redis 7
$env:TEST_DATABASE_URL='postgresql+psycopg://user:<password>@host:port/dbname'
$env:TEST_REDIS_URL='redis://:<password>@host:6379/5'
python -m pytest -q
```

一条命令跑完全部检查（建表 → 灌 500 期 → pytest → 测试矩阵 → 起 8 worker 服务 → 逐条 AC 取证 → 5 轮压测 → 汇总报告）：

```bash
$env:MINI_IAM_STUB_SECRET='local-dev-stub-secret'
python scripts/reproduce.py --port 9000 --workers 8 --rounds 5
```

两套环境跑的是同一批用例：`tests/` 下 30 条，覆盖 AC1~AC4 与契约/安全项。

离线模式（`python -m pytest -q`）会在 `tests/test_podcast.db` 现场生成一个 SQLite 夹具库：仓库里这份是最近一次运行的产物（全部虚构数据，843KB，可随时删除，pytest 会重建）。
`TEST_DATABASE_URL` 指向 PostgreSQL 时，夹具会先 `DROP SCHEMA public CASCADE` 重建 schema，再按 Alembic 同一份表结构建表；**不要指向任何在用的库**。

## 4. 压测

```bash
python scripts/load_test.py --base-url http://127.0.0.1:9000 --requests 3000 --procs 8 --conc-per-proc 5 --out-dir docs/checks --name load-test-run1
```

脚本用多进程客户端（每进程独立事件循环与连接池）打访客列表接口，混合栏目筛选、不同 limit 与带游标的翻页请求，输出 P50/P95/P99 到 `docs/checks/load-test-run*.json`。

本机实测（i9-13900HX / 32 逻辑核 / 32GB，uvicorn 8 worker，PostgreSQL 16 走 SSH 隧道，Redis 端点为本机回环 fakeredis）：5 轮 × 3000 请求 × 40 并发，P95 = 261.4 / 102.4 / 89.6 / 58.3 / 79.3 ms，全部 < 300ms，0 错误。原始数据见 `docs/checks/load-test-run1.json` ~ `load-test-run5.json`。

## 5. 目录结构

```
app/
  api.py        两个读接口 + 演示用的状态变更接口
  cache.py      Redis 缓存封装（版本号 + 固定前缀实现 O(1) 失效）
  config.py     环境变量配置
  cursor.py     (published_at, id) 复合游标的编解码与校验
  db.py         引擎与会话
  iam.py        S2-IAM 接入点（当前为接口桩）
  main.py       应用工厂
  models.py     栏目 / 节目 / 嘉宾 / 收听进度 四张表
  schemas.py    Pydantic 响应模型与字段白名单
  services.py   栏目聚合、keyset 分页、嘉宾与进度批量查询、白名单序列化
alembic/        迁移脚本（0001_podcast）
scripts/
  seed_demo.py        虚构数据集（6 栏目 + 500 期 + 反向样本 + 2 条演示收听进度）
  load_test.py        多进程压测
  local_redis_stub.py 本机回环 Redis 端点（fakeredis TcpFakeServer）
  evidence.py         逐条 AC 证据采集，输出 docs/checks/*.log
  test_matrix.py      由 JUnit XML 生成「用例 -> AC」矩阵
  reproduce.py        一条命令跑完建表/灌种/测试/取证/压测
tests/          pytest 用例（AC1 分页、AC2 缓存失效、AC4 进度、契约与白名单）
docs/checks/    测试与压测的原始输出
```

## 6. 与相邻工单的对接点

### 6.1 S2-IAM（身份、角色与数据范围）

本单不依赖 IAM 的任何写接口，只消费一个「当前调用者」：

```python
@dataclass(frozen=True, slots=True)
class Caller:
    user_id: uuid.UUID | None = None   # None 表示未登录访客
    org_id: uuid.UUID | None = None
    site_id: uuid.UUID | None = None
```

当前实现是 `app/iam.py::verify_iam_token` 的**接口桩**：按 HS256 校验 `Authorization: Bearer`，从 `sub` / `org_id` / `site_id` 取身份。正式接入时把该函数替换为 S2-IAM 的内省调用即可，返回值类型不变，路由与业务层不需要改动。

替换点清单：

1. `verify_iam_token(token, settings) -> Caller`：换成 IAM 内省（校验 token 有效性、拉取角色与数据范围）。
2. `site_id` 的数据范围：现在取「令牌里的 site_id，缺省则用 `PODCAST_DEFAULT_SITE_ID`」。IAM 接入后应改为由 IAM 下发的可见站点集合校验，不允许客户端传入任意 site_id。
3. 角色：本单两个接口对访客开放，**不校验角色**；若二期要给栏目加可见性分级，在 `_site_id()` 旁边加一层 `visible_column_codes(caller)` 过滤即可。

### 6.2 收听进度工单

`podcast_listen_progress` 表在本单只读。写入（播放器上报）由播放器侧工单负责，字段约定为 `(user_id, episode_id)` 唯一、`position_sec` 单调不回退、`completed` 由播放器判定。本单按 `user_id + episode_id IN (本页 id)` 一次查询取回整页进度。

### 6.3 运营后台（节目发布/下架）

节目发布或下架后必须让缓存失效。本单提供一个演示用接口 `POST /api/internal/podcast/episodes/{id}/status`，真实系统中该动作由运营后台工单发起的写操作触发，只需要在写事务提交后调用同一句：

```python
cache.invalidate_site(str(site_id))
```

如果你的写路径不在本服务内，用事件/消息通知本服务，或直接把 `PODCAST_CACHE_PREFIX:ver:{site_id}` 这个键 `INCR` 一次即可（失效语义与版本号绑定，见第 7 节）。

### 6.4 小程序端

响应字段即 `app/schemas.py` 里的白名单，前端按此写类型定义；`next_cursor` 是不透明字符串，前端不得解析，只原样回传。

## 7. 设计要点

- **复合游标**：排序键 `(published_at DESC, id DESC)`，游标条件是 `published_at < c.p OR (published_at = c.p AND id < c.i)`，不使用 OFFSET。数据集里刻意让每 4 期共享同一 `published_at`，翻页仍不重不漏。
- **字段白名单**：响应模型 `extra="forbid"`，序列化函数只按 `EPISODE_PUBLIC_FIELDS` 逐项构造；嘉宾只暴露 `display_name` / `company_short_name`，`contact_phone` / `contact_email` 从未进入构造参数。
- **访客无进度键**：访客走 `EpisodePage`，登录走 `ViewerEpisodePage`，两者是两个不同的响应类，所以访客响应里 `my_progress` 是**整键缺席**而不是 `null`。
- **缓存失效**：key 形如 `{prefix}:episodes:{site_id}:{column}:v{version}:{cursor}:{limit}`，`version` 存在 `{prefix}:ver:{site_id}`。发布/下架后 `INCR` 版本号，旧版本的所有页 key 立即不再被读取并在 TTL 内自然过期——等价于一次性清空该站点的全部分页缓存，且不受并发写入竞争影响。
- **批量查询**：整页固定 3 条 SQL（节目页 + 嘉宾 IN + 栏目 JOIN 已合并），登录用户再加 1 条进度 IN 查询；用例 `test_ac4_progress_is_batched_not_n_plus_one` 直接数 SQL 条数断言不随页大小增长。

## 8. 已知限制

- `limit` 超过 30 时**夹到 30**（不报错），这是本单选定的口径；若前端需要显式报错，把 `services.clamp_limit` 的 `min(...)` 换成抛 `LimitOutOfRange` 即可（该异常已实现并映射为 422）。
- 缓存只缓存访客响应；登录用户响应含个人进度，不缓存（避免串号）。这是有意的取舍，代价是登录用户每次回源。
- 压测环境是本机单机 + 8 个 uvicorn worker + 回环 Redis 端点，具体数值与线上容量无线性关系，仅用于验证「P95 < 300ms」这一档要求在本实现下成立。第 1 轮含进程冷启动（P99 1.19s），后 4 轮为温热态。

## 9. 数据与保密

`scripts/seed_demo.py` 生成的全部栏目名、节目名、嘉宾姓名与企业简称均为虚构；联系方式字段填的是明显不可达的虚构值，仅用于验证它们不会出现在响应里。仓库不含任何客户名称、真实企业信息或真实个人联系方式，也不含任何平台密钥。