# 台翼 · 社区话筒导播推子手势监督

石埠社区广播冬场有两位导播、三位台务和一位验收员。台务以前用 `石埠节目队列.csv` 管插口和顺序，凭手势临时设置推子，再记一张换声源回执。相同时段双占会打乱节目，视觉手势不能稳定表达时延，未证实实际消音的接线会被误签。台翼的台账记录实物插口、预约、手势拟合和现场有序联测。样本和节目为合成演示。

## 启动

```bash
cp .env.example .env
docker compose up -d --build --wait
docker compose exec -T backend python -m scripts.seed_demo
curl -fsS http://localhost:18628/health
```

网关 18628、API 19628、数据库 18128。OpenAPI 在 `/openapi.json`。Compose 起五个服务 Nginx、FastAPI、Python worker、PostgreSQL、Redis。业务代码位于 `backend/domain/`，约束位于 `backend/migrations/`。本地安装后端 requirements，配置 `DATABASE_URL`、`REDIS_URL`、`PROJECT_ID` 及 `JWT_SECRET`，分别运行 `uvicorn main:app` 和 `python -m core.queue_worker`。MIT License。

通过 `/auth/login` 取 JWT Bearer。主管 `admin / admin-wangxu-demo` 登台和签测试，导播 `operator / operator-wangxu-demo` 安排声源、录联测，观察员 `viewer / viewer-wangxu-demo` 查回执。seed 装两个独立配额的实物插口和 48 条专家手势。

## 彩排剧本

1. 08:00 读取 `QUAY-LIVE` 的 `CH-01`，确认 +6 dB / 350 ms 上限。
2. 08:15 分配第一位表演者到 10:00–10:10，再分配换麦后节目到 10:10–10:20。
3. 08:20 拒绝 10:09 的同通道插入安排。
4. 08:35 用合成推子手势计算入场节目的建议增益和延迟，检查另一枚插口的配额区别。
5. 09:00 录出场声源的实际消音；接新声源期间仍然保持静音。
6. 09:10 恢复后量读实际增益与延迟，越插口限值或与适中建议差距过大则退回。
7. 09:20 主管核对三片段及独立记录人并签交割。

回归输入为推子行程、手势毫秒、停顿次数和接近方向系数，标准化后用多输出 Ridge 拟合两个目标。结果留摘要、两个 RMSE 和两组系数。占用采用半开时段。实测阶段 `mute`、`patch`、`restore` 见 `steps.py` 与联测迁移，前两步要求实测低于等于 -50 dB，复声须同时满足插口限值及拟合偏差限值。

## 月度换麦对账

每月把**已签回执**（`ready_handovers`）里的换麦建议与现场 `restore` 复声按实物插口（`mixer_inputs.code`，如 `CH-01`/`CH-02`）对账，逻辑在 `domain/reconciliation.py`、路由在 `domain/reconciliation_routes.py`，台账迁移为 `migrations/050_monthly_reconciliation.sql`。

- 建议取换麦当时绑定的 `gesture_fits` 冻结值；复声取签收回执 `tested_steps` 中 `restore` 步的读数（`handover_observations` 仅作兜底）。偏差统一按 `实测 − 建议` 带符号计算，因此 CH-02 那种“复声总比建议高”会表现为正的插口增益偏置（`gain_bias_db`），同一手势在 CH-01 则落在限内。
- 当月新签换麦的验收线：增益偏差 `|Δgain| ≤ 0.5 dB`、时延差 `|Δdelay| ≤ 10 ms`（含边界，可在请求或命令行覆盖）。插口内任一笔越线即标 `breach`（超差）；全部满足标 `compliant`（达标）。
- 插口当月样本少于 5 条时标 `pending_supplement`（**待补**），插口级增益/时延聚合数一律返回 `null`，只回读逐笔事实，不硬给不可靠数；阈值与最小样本数可用 `min_samples`、`gain_tolerance_db`、`delay_tolerance_ms` 调整。
- 已签回执与台账明细保留原建议和读数；之后晚到的专家读数只进入新的手势拟合，不改历史账。账按 `YYYY-MM` 账期入台账，`reconciliation_items` 以 `(run_period, handover_code)` 唯一，同一场账重跑只复用台账、累加 `rerun_count`，绝不重复计这笔换麦。
- 120 笔换麦的对账与回读为单条集合查询加一次批量写入，本地 120 笔实测回读约 30 ms 量级，满足 2.5 秒内回读。

```bash
# 主管触发/重跑当月账（幂等）；viewer 等已登录角色可只读
curl -fsS -X POST http://localhost:18628/reconciliations/monthly \
  -H "Authorization: Bearer $TOKEN" -H 'Content-Type: application/json' \
  -d '{"month":"2026-12"}'
curl -fsS http://localhost:18628/reconciliations/monthly/2026-12 \
  -H "Authorization: Bearer $TOKEN"
curl -fsS http://localhost:18628/reconciliations/monthly -H "Authorization: Bearer $TOKEN"
# 单数路径别名 /reconciliation/monthly[/{month}] 同样可用
```

命令行（容器内或本地配置好 `DATABASE_URL` 等环境变量后）：

```bash
python -m scripts.reconcile_monthly 2026-12          # 跑账并打印 JSON，计时在 stderr
python -m scripts.reconcile_monthly 2026-12 --read   # 只读台账
python -m scripts.monthly_reconcile 2026-12          # 同义入口别名
```

`python -m scripts.seed_reconciliation_demo 2026-12` 可生成恰好 120 笔当月已签换麦的演示账：CH-01 60 笔全部收进限内（达标），CH-02 57 笔增益系统性偏高 +0.9~+1.4 dB（超差，复现 CH-02 故障），CH-03 仅 3 笔（待补）；脚本只重置自身 `R<月份>-` 前缀的夹具范围，可重复执行。

## 目录结构

```text
├── backend/                 FastAPI 应用、业务处理和后台任务
│   ├── main.py              应用入口，注册 API 路由并在启动时执行数据库迁移
│   ├── Dockerfile           构建 API 和 worker 共用的 Python 镜像
│   ├── requirements.txt     Python 依赖清单
│   ├── core/                运行配置、权限、数据库、审计与任务队列
│   │   ├── config.py        读取数据库、Redis 和应用运行配置
│   │   ├── auth_routes.py   登录和身份查询接口
│   │   ├── jobs.py          后台任务入队与状态查询
│   │   └── queue_worker.py  从 PostgreSQL 取任务，执行后记录结果并更新 Redis 心跳
│   ├── domain/              导播通道、节目预约、手势拟合和切换联测
│   │   ├── routes.py        业务 API 的路由入口
│   │   ├── allocations.py   登记节目预约并校验通道占用
│   │   ├── ridge_model.py   用岭回归学习手势对应的推子设置
│   │   ├── gesture_fits.py  按节目输入执行手势拟合并记录建议
│   │   ├── signoff.py       核验现场切换步骤并签认交接
│   │   ├── reconciliation.py  月度按插口对账：偏差、阈值、待补与幂等台账
│   │   ├── reconciliation_routes.py  月度对账 API（跑账/回读/账期列表）
│   │   ├── tasks.py         为 worker 注册本项目的异步任务
│   │   └── seed.py          准备业务演示数据
│   ├── migrations/          按编号执行的 PostgreSQL 迁移，覆盖调音通道、手势样本、切换步骤、会签和月度对账台账
│   │   ├── 001_core.sql     创建账号、审计事件和任务队列表
│   │   └── 050_monthly_reconciliation.sql  对账账期与逐笔冻结明细（重跑不重复计）
│   └── scripts/             演示环境初始化与对账命令
│       ├── seed_demo.py     初始化演示账号并导入业务样例
│       ├── reconcile_monthly.py  命令行跑月度对账并回读 JSON
│       └── seed_reconciliation_demo.py  生成 120 笔 CH-01/CH-02/待补插口演示账
├── gateway/                 Nginx 网关配置
│   └── default.conf         转发 HTTP 请求到 API，并限制登录频率
├── .env.example             本地启动所需的环境变量示例
└── docker-compose.yml       编排网关、API、worker、PostgreSQL 与 Redis
```
