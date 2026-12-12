# WAL 段实验室 · walseg

## 所属领域

- **领域**：系统与存储
- **子方向**：畸形字节流对抗编解码
- **场景**：数据库 WAL 段文件（512 字节定长页、TLV 变长记录、页脚 CRC）

## 一键起栈

```bash
docker compose up -d --build
```

浏览器访问 `http://127.0.0.1:15424/`（容器内 uvicorn 监听 15411，compose 映射宿主 15424）。

环境变量：`WALSEG_DB` 默认 `data/walseg.sqlite`（容器内为 `/data/walseg.sqlite`）；
`WALSEG_FIXTURES` 默认 `fixtures`。

## 开发自检

```bash
python -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt
export PYTHONPATH=backend
export WALSEG_DB=data/walseg.sqlite
export WALSEG_FIXTURES=fixtures
uvicorn walseg.app:app --port 15411
pytest -q
python scripts/count_loc.py
```

## 登录

- 账号：`walseg01`
- 密码：`walseg01`

现场五页：**值班登录 → 段卷 → 投喂 → 解码 → 日志**（前端导航为 段卷 / 投喂 / 日志 / 解码，登录为入口页）。

## 主链路

段卷列表 → 字节投喂 → TLV 解码预览 → 回放日志册。页级畸形由编解码层拒收或隔离，正式段与隔离廊分册记账。

---

## walseg-14 · 超额畸形 TLV 流顶红禁假绿（已升格）

编号 `walseg-14`，切口 14（页型 `0xae`，slug `quota_green`）。
故障形态：`WS-QTG-14` 样本为大量「合法页头 + 正确页脚 CRC、但 TLV 长度域穿出 512 页界」的畸形填充页
（解码必判 `LEN_PAST_PAGE`，样本见 `fixtures/samples/ws_qtg_14.bin`，生成器 `scripts/make_ws_qtg_14.py`）。
旧实现的配额只是路由层一次性、基于「好页计数」的软预检，存在三处假绿：
配额计不随畸形流占用、健康条未接线、并发两路可双双超发并拿到正式净增。

### 落账方式二选一的裁定：采用甲路径（hard_break），全程不与乙路径混用

本实验台选定 **甲路径：入口即刻硬熔断**，存储引擎策略固定为 `hard_break`
（所有看板/接口返回 `budget.policy="hard_break"`），不实现、不混用乙路径的溢流隔离缓冲队列：

1. **原子闸门**：`walseg.store.budget.BudgetGate.admit()` 在单个 `BEGIN IMMEDIATE` 事务内完成
   「读配额 → 判定 → 占用/锁存」，并发洪峰由 SQLite 写锁串行化，不可能双双超发。
   预算以 512 字节页为单位（字节预算 = `quota_pages × 512`），`segment_volumes.used_pages`
   是闸门权威的入口页帧占用计数。
2. **顶红瞬间**：当批若跨过红线，只准入红线内前缀页进入解码/记账，超限后缀在闸门处直接丢弃；
   卷状态置 `tripped`、健康条三态派生为 `red`，并写 `budget_events(trip)` 与 `journal_entries(budget_tripped)`。
   若整包恰好占满红线，同样在该事务内锁存。
3. **熔断之后**：所有来页在入口整包硬拒，HTTP 200 + `{"ok": false, "error_code": "QUOTA_BREAKER_OPEN"}`，
   不建作业、不写页行、不写隔离廊、不建任何缓冲草稿；每请求只落一条 `budget_events(reject)`
   与一条 `journal_entries(budget_reject)` 审计。
4. **三处显示同账**：`GET /api/volumes/{key}/board` 的 `budget` 块是唯一健康真相
   （`health: green|amber|red`、`state: ok|warn|full|tripped`、`breaker_open`、`used_pages/quota_pages`、
   `budget_bytes`、`formal_pages`、累计丢弃/硬拒计数）。前端 `WalsegBudgetBar` 组件同时挂在
   段卷页与投喂页，顶栏另有全局健康徽标，2 秒轮询保证外部 API 洪峰后面板自动转红。
5. **正式段卷另册**：`formal_pages` 只按解码通过的好页递增；畸形页进既有 `quarantine_rows`（隔离廊），
   熔断后的超限页连隔离廊都不进。终态下配额计顶红、健康条红色、正式页数保持基线，三处必须同时达标。
6. **恢复**：甲路径无溢流回放；值班人员经 `POST /api/volumes/{key}/budget/config`
   提交扩容/减载核准（如把配额扩到已占用之上）后闸门复位绿态；策略本身不变、不摇摆。
   段卷页红色横幅上的「扩容并复位熔断」按钮即调用该接口。

> 乙路径（溢流隔离缓冲 + 核准后按序重译泄洪）按任务要求与甲路径二选一；本仓库不提供溢流队列表或回放接口，
> 验收脚本会断言库中不存在 `overflow/spill` 队列表，以证明策略单一贯彻。

### 复现与验收（动态签字，不能只靠读源码）

```bash
# 1) 生成标准 WS-QTG-14 样本（默认 64 页 / 32 KiB，对 8 页预算超额 8 倍）
python scripts/make_ws_qtg_14.py

# 2) 一键功能 + 性能验收：临时拉起 uvicorn，17 项断言全过才退出 0
python scripts/verify_walseg14.py
#   可选：--port 15432 --slo-ms 500 --report /tmp/walseg14-report.json
#   对接已起的 docker 栈（宿主 15424；脚本会把 VOL-SHARD-02 显式调到 8 页小预算）：
python scripts/verify_walseg14.py --base-url http://127.0.0.1:15424

# 3) 回归测试（含 tests/test_walseg_14.py 的 7 项专项：三显同账/单包跨线/分块顶红/
#    8 路并发争用/爆表旧账即红/扩容复位/正常好页不回归）
pytest -q
```

`fixtures/seed.json` 内置复现卷 `VOL-WS-QTG-14`（`quota_pages=8`，4096 字节）。
对它投喂 `fixtures/samples/ws_qtg_14.bin` 即复现：64 个畸形页中红线内 8 页被解码拒收入隔离廊，
其余 56 页入口丢弃，卷锁红、正式页保持 0；继续投喂一律 `QUOTA_BREAKER_OPEN`。

最近一次本机动态验收结果（Python 3.11 虚拟环境，容器内受限文件系统）：

- `pytest -q`：13 passed（原 6 + walseg-14 专项 7）。
- `scripts/verify_walseg14.py`：**17/17 PASS**；串行熔断单页拒纳 200 次 p99 ≈ 27–33 ms（SLO 500 ms）；
  32 路并发 × 12 包 × 64 页（24576 页尝试）暴雨：0 个 5xx、0 个意外放行、进程存活、日志无 Traceback、
  `PRAGMA integrity_check=ok`，并发请求 p99 ≈ 412 ms。
- jsdom 加载真实 Vue 资源走查五页：**25/25 PASS**（登录、段卷绿→红轮询、投喂红条、解码页切口 14「已接」、
  日志 budget_tripped/budget_reject、隔离廊 8 行 LEN_PAST_PAGE、扩容复位回绿）。

### 主要改动索引

- 后端闸门与台账：`backend/walseg/store/budget.py`（新增）、`store/schema.py`、`store/sqlite_store.py`（迁移/立即事务/busy_timeout）、
  `store/repos.py`、`store/volume_stats.py`、`store/bootstrap.py`
- 投喂链路：`backend/walseg/ingest/pipeline.py`（闸门前置、前缀准入、正式页另册）、`api/routes.py`（线程池、熔断响应、
  `/budget/config`、`/budget/events`）
- 切口接线：`slotbook/faults/quota_green.py`（`wired() -> True`，策略标记 hard_break）
- 前端：`static/assets/views/budget_bar.js`（新增健康条）、`segment_deck.js`、`ingest_lane.js`、`volume_board.js`、
  `walseg.js`（看板/轮询/顶栏徽标/隔离廊/扩容）、`index.html`、`walseg.css`
- 测试与验收：`tests/test_walseg_14.py`（新增）、`tests/test_journal.py`（切口 14 已接新预期）、
  `scripts/verify_walseg14.py`、`scripts/make_ws_qtg_14.py`、`fixtures/samples/ws_qtg_14.bin`
