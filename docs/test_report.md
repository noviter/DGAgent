# 测试报告

## 测试概述

- 日期：2026-07-15
- 环境：Windows、Python 3.12、Node/Vite、Playwright Chromium，以及 Docker Desktop 4.56.0 / Engine 29.1.3 / WSL2。
- 数据库与图谱：本地测试覆盖 SQLite/RDFLib 降级路径；容器验收使用全新的 PostgreSQL 16 与 Fuseki 命名卷。
- Docker：已实际完成镜像构建、全新卷首次启动、四服务健康检查、主辅场景和容器前端浏览器验收。

## 自动化结果

| 检查 | 命令 | 结果 |
|---|---|---|
| 全量真实数据重建 | `python -u data_pipeline/process_all.py` | 通过；35 文件、118 资源、3275 字段 |
| RDF/SHACL | 随数据管道执行 | 通过；25821 triples，Conforms=True |
| Python 单元/集成 | `python -m pytest -q` | 20 passed |
| Vue 类型检查 | `npm run typecheck` | 通过 |
| Vue 生产构建 | `npm run build` | 通过 |
| Playwright E2E | `npm run test:e2e` | 3 passed (11.2s)，无残留监听 |
| 容器 Playwright E2E | `$env:PLAYWRIGHT_EXTERNAL_SERVERS='1'; $env:PLAYWRIGHT_BASE_URL='http://127.0.0.1:15173'; npx playwright test --reporter=line --workers=1` | 3 passed (18.5s) |
| Alembic 既有库接管 | `python -m alembic upgrade head` | 通过；20260713_0001 (head) |
| Compose 静态校验 | `docker compose config --quiet` | 通过；仅用户级 Docker config 权限警告 |
| Compose 全新卷首启 | `docker compose --progress plain -p dgagent-cleanverify -f docker-compose.yml -f - up --build -d`（stdin 覆盖测试端口） | 通过；PostgreSQL/Fuseki/backend healthy，Nginx/Vue 200 |
| Fuseki 容器查询 | `SELECT (COUNT(*) AS ?count) WHERE {?s ?p ?o}` | 25821 triples |
| 容器主场景 | 通过 Nginx 提交资金监督问题 | 14/14 必需表、498 证据、163 节点/225 边、事实校验通过 |
| 容器辅助场景 | 通过 Nginx 提交养护生命周期问题 | 13/13 必需表、340 证据、141 节点/200 边、事实校验通过 |
| 容器导入快照 | `POST /api/v1/imports?execute=false`（admin）后查询任务 | completed；35 来源文件、118 资源、fixture 0；viewer 返回 403 |
| 防幻觉容器场景 | 项目形成资产、真实地市排名 | 均通过；无 `projectFormsAsset`，拒绝生成真实排名 |

## Python 测试覆盖

- 当前工作簿真实事项数和“有/无/缺失/待确认”统计。
- 只有“有”的事项生成权威流程。
- 118 类资源、3275 字段及共享/开放属性继承。
- 运行期 SQLite/生成文件不会误入源资料清单。
- `XMBM` 跨系统候选与 `XMID/PROJID/PROJECTID` 内部 ID 边界。
- RDF 生成、SHACL、SPARQL 和非“有”流程违规空集。
- 5 个黄金问题：普通国省道资金、农村资金/计划/月报、养护生命周期、项目资产证据不足、真实排名拒答。
- 虚构表拦截和模型不可用确定性降级。
- 所有要求的 v1 API、SSE、资源、图路径、审核、导入、服务卡和导出。
- viewer 无权审核/导入，reviewer/admin 角色边界。
- ZIP 支持类型过滤和 `..` 路径穿越拒绝。
- Alembic 接管 `create_all()` 既有同构库。

## 浏览器测试覆盖

1. 主场景提交并接收异步 Agent 事件。
2. 展示 `GLCSGL.XM_ZJBF` 和 `GLNCGL.GCGL_NCYB`。
3. 导出 Markdown。
4. 打开 Cytoscape 证据图谱。
5. 审核一个候选映射并持久化 approved。
6. 拒绝真实资金排名。
7. 导入管理展示 3275 字段、fixture 0 和缺失压缩包边界。

标准 E2E 脚本使用明确子进程、健康探测、逐行输出和 120 秒看门狗，测试完成后校验 8000/5173 无残留监听。
`PLAYWRIGHT_BASE_URL` 可将同一套浏览器验收指向已运行的 Compose 前端，本次使用独立端口 15173 验证全新容器项目。

## 前端构建体积

页面采用路由懒加载，Element Plus 与 ECharts 按需注册。最终最大 JS chunk 约 447 KiB，Vite 不再报告大于 500 KiB 的 chunk；仅上游 VueUse PURE 注释位置产生非阻塞提示。

## Docker 实际验证

Docker Desktop 启动后，先在当前项目上复现并定位了两个首次启动缺陷：空 Fuseki 卷缺少 `databases/DB2`，以及脚本路径执行导致 `backend` 包无法导入。修复后，以 `dgagent-cleanverify` 新项目创建独立 PostgreSQL/Fuseki 卷，完整执行构建和依赖健康等待；未使用手工建目录或 `PYTHONPATH` 覆盖，四个服务一次启动成功。

独立验证完成后，默认项目也重新执行 `docker compose --progress plain up --build -d` 并成功恢复为原生四服务状态；当前标准端口 3030/5173/8000 均由默认 Compose 项目提供，不再存在诊断用 backend 容器。

当前网络直连 Docker Hub 鉴权端点会超时，本次先从 AWS 官方 Public ECR 拉取等价 Docker Library 基础镜像并保留标准本地标签，再完成 Compose 构建。该限制不影响已经验证的镜像与运行环境；在其他冷构建环境仍应确保 Docker Hub 可达，或配置组织认可的代理/镜像仓库。

## 结论

真实数据管道、RDF/SHACL、确定性 Agent、API、数据库迁移、Vue 构建、本地 E2E、全新卷 Compose 首启、容器健康检查和容器 E2E 均通过。部署验证不再存在未执行门。
