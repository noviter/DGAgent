# 架构说明

## 1. 设计目标

系统把自然语言业务问题转换为有证据的数据服务设计，不把模型当事实数据库。所有系统、资源、表、字段和关系必须来自真实解析产物或明确标注的 fixture；当前 fixture 为 0。

## 2. 总体架构

```mermaid
flowchart LR
    U["业务用户"] --> W["Vue 3 Agent 工作台"]
    W -->|"POST 问题"| A["FastAPI"]
    A --> R[("PostgreSQL / SQLite 降级")]
    A --> M["一个主 Agent"]
    M --> T["六个确定性工具"]
    T --> K["知识仓库与事实白名单"]
    K --> F["Fuseki / RDFLib"]
    K --> D["标准 CSV、证据 JSONL"]
    A -->|"SSE 步骤"| W
    M --> V["Pydantic + 事实强校验"]
    V --> R
    V --> W
    S["Excel、PDF、DOCX、ZIP"] --> P["数据导入管道"]
    P --> D
    P --> O["OWL + SHACL"]
    O --> F
```

## 3. 数据层

`data_pipeline/process_all.py` 执行以下阶段：

1. 仅发现 XLS/XLSX/DOC/DOCX/PDF/ZIP 源资料，排除 `app.db`、日志和生成目录。
2. 解析“两清一图”事项和数字化状态。
3. 解析 6 套资源目录，继承资源级共享、开放、安全属性到字段行。
4. 从 PDF/DOCX 提取证据片段；旧 DOC 只登记并标注需人工转换。
5. 建立字段—概念映射和关联锚点，区分 `XMBM` 与 `XMID/PROJID/PROJECTID`。
6. 生成图谱节点边、检索索引、RDF，并执行 SHACL。
7. 写入真实统计和解析限制。

生成的关键文件：

- `data/standard/business_matter_standard.csv`
- `data/standard/data_resource_standard.csv`
- `data/standard/semantic_mapping_standard.csv`
- `data/standard/join_anchor_standard.csv`
- `data/standard/evidence_chunk.jsonl`
- `data/graph/highway-knowledge.ttl`
- `data/graph/shacl-report.txt`
- `data/processed/data_processing_summary.json`

## 4. Agent 执行链

系统只有一个 `ServiceDiscoveryOrchestrator`，按固定顺序调用：

1. `parse_business_question`
2. `match_ontology_concepts`
3. `find_business_matters`
4. `find_evidence_paths`
5. `find_join_anchors`
6. `build_data_service_card`
7. `validate_agent_result`

问题提交后 API 先创建 `running` 记录，再由后台任务执行。每个步骤单独提交 `agent_step`，SSE 查询新增序号并推送；运行结束后发送 `done`。前端完成事件消费后获取最终服务卡。

## 5. 事实与不确定性

- A 级：源材料明确描述或人工确认；图中实线。
- B 级：字段名、说明和业务语义构成强候选，未用真实数据验证；图中虚线。
- C 级：仅依据名称或上下文推断，必须人工审核；图中虚线。
- `XMBM/xmbm` 可以成为跨系统项目编码候选。
- `XMID/PROJECTID/PROJID` 是系统内部 ID，禁止直接作为跨系统键。
- 同名表按来源系统隔离，默认不合并。
- 项目—资产缺少稳定键时只能返回“不足以确认”。

`validate_agent_result` 校验系统、资源、表、字段白名单，要求每条边有证据 ID，要求事实节点可追溯，并阻止未审核候选关系被表述为已确认。

## 6. 持久化

SQLAlchemy 模型包括：

- `agent_run`
- `agent_step`
- `generated_service_card`
- `mapping_review`
- `import_job`

本地开发默认 SQLite；Compose 使用 PostgreSQL 16。Alembic 首迁移既可创建新库，也可接管早期由 `create_all()` 创建但尚未记录版本的同构数据库。

## 7. 知识图谱

OWL 和 SHACL 位于 `ontology/`。本地单元/集成测试通过 RDFLib 执行 SPARQL；Compose 中 `scripts/load_fuseki.py` 把 Turtle 以默认图加载到 `/highway` 数据集。业务 API 不接受用户原始 SPARQL，从入口上避免 SPARQL 注入。

## 8. 前端

- Agent 工作台：问题、用户、示例、SSE 时间线、服务卡、资源、锚点、证据和边界。
- 证据链图谱：Cytoscape 节点展开、详情、路径高亮、置信等级过滤。
- 语义映射审核：确认/驳回 B/C 候选；内部 ID 边界始终保留。
- 数据导入管理：真实统计、SHACL、fixture 与缺失压缩包状态。
- ECharts：来源系统资源分布。

## 9. 部署

Compose 启动顺序为 PostgreSQL/Fuseki 健康 → Alembic → Fuseki 图谱加载 → FastAPI 健康 → Nginx/Vue。Nginx 代理 `/api/` 并为 Vue history 路由回退到 `index.html`。

## 10. 安全边界

- 映射审核要求 `X-User-Role: reviewer|admin`。
- 导入要求 `X-User-Role: admin`。
- 上传扩展名和大小受限；ZIP 检查路径穿越和解压总量。
- 导出强制包含共享、开放和安全约束。
- `.env`、运行数据库、日志、Playwright 产物不进入版本控制。

MVP 角色头只证明接口授权边界可运行，不等同于生产身份认证；生产部署应由网关/SSO 将签名身份声明映射为角色。
