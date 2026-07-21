# 作品介绍

## 产品定位

本作品是基于公路业务本体和知识图谱的数据服务场景发现 Agent。它不是系统说明书检索、普通 RAG 聊天、自然语言 SQL 或真实业务统计平台。

## 核心故事

业务人员提出一个问题后，系统识别业务动作、对象、范围和用户，匹配已确认数字化事项与流程，从真实资源目录发现系统、信息资源、表、字段和跨系统候选锚点，最终生成带证据、共享约束、安全边界和待确认项的数据服务卡。

## 数据基础

- 9 个处室/单位页签。
- 278 项真实解析业务事项。
- 6 套公路域信息系统。
- 118 类信息资源、3275 个字段。
- 5438 个证据片段。
- 9382 个 CSV 图谱节点、12247 条边。
- 25821 个 RDF 三元组，SHACL 通过。

## 技术架构

- 前端：Vue 3、TypeScript、Vite、Element Plus、Pinia、Vue Router、Cytoscape、ECharts、Playwright。
- 后端：Python、FastAPI、Pydantic v2、SQLAlchemy、Alembic、PostgreSQL/SQLite 降级、httpx、openpyxl、RDFLib、pySHACL、pytest。
- 图谱：RDF、OWL、SHACL、SPARQL、Apache Jena Fuseki。
- 部署：Docker Compose、Nginx。

部署已在 Docker Desktop/WSL2 上用全新 PostgreSQL 与 Fuseki 命名卷完成实际首启验证；主辅场景和 Playwright 浏览器验收均通过。

## 创新点

1. 从系统视角转向业务问题视角。
2. 从文档检索转向图谱关系和证据链。
3. 从元数据查询转向结构化数据服务设计。
4. 从模型自由回答转向事实白名单和后端强校验。
5. 在没有生产数据时明确能力边界，仍能交付可审核的服务方案。
