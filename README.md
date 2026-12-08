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
│   │   ├── tasks.py         为 worker 注册本项目的异步任务
│   │   └── seed.py          准备业务演示数据
│   ├── migrations/          按编号执行的 PostgreSQL 迁移，覆盖调音通道、手势样本、切换步骤和会签
│   │   └── 001_core.sql     创建账号、审计事件和任务队列表
│   └── scripts/             演示环境初始化命令
│       └── seed_demo.py     初始化演示账号并导入业务样例
├── gateway/                 Nginx 网关配置
│   └── default.conf         转发 HTTP 请求到 API，并限制登录频率
├── .env.example             本地启动所需的环境变量示例
└── docker-compose.yml       编排网关、API、worker、PostgreSQL 与 Redis
```
