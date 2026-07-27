# 赣交智政：基于“三清两图”的交通政务知识服务智能体

本项目交付“从业务问题到数据服务：Agent 自动发现公路数据要素应用场景”MVP。用户输入公路业务问题后，系统通过一个主 Agent 和六个确定性工具，将问题映射到业务事项、已确认数字化流程、系统、信息资源、表、字段、关联锚点和数据服务卡，并为每个事实保留来源证据。

当前模式只使用元数据、流程和关系，不查询生产业务明细，也不会生成真实金额、进度、风险、绩效或地市排名。没有证据时返回“不足以确认”。

## 已实现能力

- 解析“两清一图”工作簿、6 套系统数据资源目录、PDF、DOCX，并登记未自动转换的旧版 DOC。
- 生成标准 CSV/JSONL、检索索引、RDF/OWL 图谱、SHACL 报告和可供 Fuseki 导入的 Turtle 文件。
- 实现 `parse_business_question`、`match_ontology_concepts`、`find_business_matters`、`find_evidence_paths`、`find_join_anchors`、`build_data_service_card` 六个确定性工具。
- FastAPI 异步运行 Agent，使用 SSE 实时发送步骤，SQLAlchemy/Alembic 保存运行、事件、服务卡、导入和审核记录。
- Vue 3 工作台、证据链图谱、服务卡、映射审核和导入管理页面。
- 表、字段、系统白名单，证据覆盖校验，A/B/C 置信等级，内部 ID 跨系统禁用规则，越界问题拒答。
- ZIP 安全导入、大小限制和路径穿越防护；审核/导入写操作使用 MVP 角色头保护。
- PostgreSQL、Fuseki、FastAPI、Nginx/Vue 的 Docker Compose 部署定义。

## 当前真实解析结果

以下数字来自 `data/processed/data_processing_summary.json`，不是硬编码目标值：

| 指标 | 实际值 |
|---|---:|
| 原始资料文件 | 35 |
| 处室/单位 | 9 |
| 业务事项 | 278 |
| 数字化状态“有” | 35 |
| 权威流程 | 34 |
| 流程节点 | 187 |
| 信息系统 | 6 |
| 信息资源 | 118 |
| 字段 | 3275 |
| 语义映射 | 572 |
| 关联锚点 | 9 |
| 证据片段 | 5438 |
| RDF 三元组 | 25821 |
| SHACL | 通过 |
| fixture 记录 | 0 |

开发计划中的 282/39/3280 是早期分析值；本仓库严格采用当前文件重新解析得到的 278/35/3275。名为“公路域相关资料和成果”的压缩包当前未发现，系统已在汇总中明确记录，未伪称解析。

## 目录

```text
backend/          FastAPI、Agent、确定性工具、持久化和事实校验
data_pipeline/    Excel/文档解析、语义映射、图谱和 RDF 生成
ontology/         OWL 本体和 SHACL shapes
frontend/         Vue 3 + TypeScript + Element Plus + Pinia + Cytoscape + ECharts
alembic/          PostgreSQL/SQLite 兼容迁移
deploy/           Backend、Frontend/Nginx、Fuseki 镜像定义
tests/            数据、图谱、Agent、API、安全和迁移测试
docs/             架构、API、测试报告和演示脚本
```

## 本地启动

要求 Python 3.11+、Node.js 20+。先确认同一个 Python 解释器包含项目依赖：

```powershell
Copy-Item .env.example .env
python -m pip install -r requirements.txt
python data_pipeline/process_all.py
python -m alembic upgrade head
python -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000
```

另开终端：

```powershell
cd frontend
npm ci
npm run dev
```

- 前端：`http://127.0.0.1:5173`
- API：`http://127.0.0.1:8000/api/v1`
- OpenAPI：`http://127.0.0.1:8000/docs`
- 健康检查：`http://127.0.0.1:8000/api/v1/health`

默认演示网页登录账号：`demo`，密码：`DGAgent@2026`。提交公开链接前应在 `.env` 中修改 `WEB_USERNAME`、`WEB_PASSWORD` 和 `WEB_TOKEN_SECRET`。

本地默认使用 `data/app.db` 作为可运行降级数据库；Compose 环境使用 PostgreSQL。图谱查询在本地使用已验证的 RDF/内存索引，Compose 启动时会把 `data/graph/highway-knowledge.ttl` 加载到 Fuseki。

## 数据导入

重建工作区真实资料：

```powershell
python data_pipeline/process_all.py
```

登记当前解析快照：

```powershell
$login = Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8000/api/v1/auth/login -ContentType "application/json" -Body '{"username":"demo","password":"DGAgent@2026"}'
Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8000/api/v1/imports -Headers @{"Authorization"="Bearer $($login.access_token)"; "X-User-Role"="admin"}
```

上传并后台重建（支持 XLS/XLSX/DOC/DOCX/PDF/ZIP）：

```powershell
curl.exe -H "Authorization: Bearer $($login.access_token)" -H "X-User-Role: admin" -F "file=@D:\path\materials.zip" "http://127.0.0.1:8000/api/v1/imports?execute=true"
```

ZIP 只提取支持的资料类型，拒绝绝对路径、`..` 路径和超过 `MAX_UPLOAD_BYTES` 的压缩内容。上传资料保存在 `data/imports/<job_id>/`，会在下一次管道运行中进入真实来源清单。

## 测试

```powershell
python -m pytest -q
cd frontend
npm run typecheck
npm run build
npm run test:e2e
```

若 E2E 使用的 Python 不在 PATH 首位，可显式指定：

```powershell
$env:PYTHON_EXECUTABLE='D:\path\to\python.exe'
npm run test:e2e
```

`npm run test:e2e` 使用非交互 Node 运行器直接管理 Python/Vite 子进程，执行健康探测、单 worker line reporter、120 秒看门狗和最终进程回收，不依赖 Playwright 在 Windows 上的内置 webServer 回收。

本次验证结果见 [docs/test_report.md](docs/test_report.md)。

## Docker Compose

```powershell
Copy-Item .env.example .env
docker compose up --build -d
docker compose ps
docker compose logs --tail 100
```

服务包括 PostgreSQL 16、Apache Jena Fuseki、FastAPI 和 Nginx/Vue。后端容器启动时执行 Alembic、加载 Turtle 到 Fuseki，再启动 Uvicorn；Fuseki 会在全新命名卷中自动创建 TDB2 目录。本机已用独立 Compose 项目和全新 PostgreSQL/Fuseki 卷实际验证首次构建、健康等待、主辅场景和浏览器 E2E。

首次构建需要访问 Docker Library 基础镜像。若网络无法直连 Docker Hub，请先配置组织认可的 Docker Desktop 代理或可信镜像仓库；不要用来源不明的镜像替代。

### Linux 本机临时公网演示

若只需在演示期间让外部人员访问，可以使用仓库提供的 ngrok Compose 配置。该方式不要求公网 IP、域名或路由器端口映射，并保留 Agent 的 SSE 实时步骤。

先在 [ngrok 控制台](https://dashboard.ngrok.com/get-started/your-authtoken)注册免费账号并复制 Agent Authtoken，然后复制并修改环境文件：

```bash
cp .env.example .env
nano .env
# 修改 WEB_PASSWORD、WEB_TOKEN_SECRET 和 NGROK_AUTHTOKEN，保存退出后执行：
./scripts/demo_up.sh
```

脚本会在健康检查通过后打印公网 HTTPS 地址。演示结束后关闭全部服务，数据库命名卷会保留：

```bash
./scripts/demo_down.sh
```

如果 Docker Hub/auth.docker.io 无法连接，可以改用无需容器镜像的 Linux 原生启动：

```bash
./scripts/demo_native_setup.sh
./scripts/demo_native_up.sh
# 演示结束：./scripts/demo_native_down.sh
```

完整步骤、安全边界和故障检查见 [Linux 本机临时公网演示](docs/public_demo.md)。

## 演示问题

1. `我要开展农村公路项目省级补助资金使用监督，请帮我发现所需数据，并设计一个数据服务。`
2. `养护工程从规划项目库到竣工需要哪些数据资源？`
3. `建设项目形成了哪些资产？`
4. `哪个地市今年资金使用最差？`

第 3 个问题必须返回项目—资产关系证据不足；第 4 个问题必须拒绝虚假排名。详细步骤见 [docs/demo_script.md](docs/demo_script.md)。

## 模型接入

MVP 无模型也可完整运行。`backend/app/services/llm_provider.py` 提供 OpenAI-compatible 适配层，配置 `OPENAI_API_KEY`、`OPENAI_BASE_URL` 和 `OPENAI_MODEL` 即可接入供应商。模型只允许参与语言理解、结构化抽取和证据摘要；系统、表、字段、关系和服务输入输出仍由后端图谱白名单提供并校验。

## 文档

- [架构说明](docs/architecture.md)
- [本体与证据规则](docs/ontology.md)
- [API 说明](docs/api.md)
- [测试报告](docs/test_report.md)
- [演示脚本](docs/demo_script.md)
- [Linux 本机临时公网演示](docs/public_demo.md)
- [已知限制](docs/known_issues.md)
