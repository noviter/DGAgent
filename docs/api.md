# API 说明

基础地址：`http://127.0.0.1:8000/api/v1`。完整交互式 Schema 见 `/docs`。

## 登录认证

除 `/health` 和 `/auth/login` 外，`/api/v1` 主线接口都需要 `Authorization: Bearer <token>`。默认演示账号来自 `.env.example`：

```json
{
  "username": "demo",
  "password": "DGAgent@2026"
}
```

`POST /auth/login` 返回 `access_token`，同时写入 HttpOnly cookie。浏览器工作台会自动保存 token；普通 API 请求使用 `Authorization` 头，SSE 和导出链接使用登录 cookie。

## 健康检查

`GET /health`

返回数据库、RDF 文件、系统/资源/字段数和 fixture 数。Compose 还分别对 PostgreSQL 和 Fuseki 执行容器健康检查。

## 提交问题

`POST /questions/analyze`

请求头：`Authorization: Bearer <token>`。

```json
{
  "question": "农村公路资金拨付如何结合计划和月报进度形成服务？",
  "target_user": "农村公路处",
  "mode": "service_discovery"
}
```

返回 `running` 任务：

```json
{
  "run_id": "run_...",
  "status": "running",
  "stream_url": "/api/v1/runs/run_.../events",
  "result_url": "/api/v1/runs/run_..."
}
```

## 查询运行与 SSE

- `GET /runs/{run_id}`：状态、问题、场景和最终结果。
- `GET /runs/{run_id}/events`：`text/event-stream`。

SSE 事件：

```text
event: agent_step
data: {"sequence":1,"step":"parse_business_question",...}

event: done
data: {"run_id":"run_...","status":"completed"}
```

流最长等待 120 秒；超时发送 `event: error`。失败任务在运行记录中返回 `error_message`。

## 资源详情

`GET /resources/{resource_id}`

返回来源系统、资源、物理表、字段、共享/开放属性和最多 30 条相关证据。不存在或不在白名单的 ID 返回 404。

## 证据路径

`POST /graph/paths`

```json
{
  "run_id": "run_...",
  "from_type": "BusinessMatter",
  "from_id": "",
  "to_type": "DataField",
  "to_id": "",
  "max_depth": 8,
  "confidence_levels": ["A", "B"]
}
```

MVP 要求 `run_id`，只返回已经过该次事实校验的图。接口不接受任意 SPARQL。

## 映射审核

`POST /mappings/{mapping_id}/review`

请求头：`Authorization: Bearer <token>`，以及 `X-User-Role: reviewer` 或 `admin`。

```json
{
  "decision": "approved",
  "target_concept": "ProjectCode",
  "comment": "业务人员确认",
  "reviewer": "审核人员"
}
```

确认候选不会自动把 `XMID/PROJID/PROJECTID` 升级为跨系统键。无角色头或普通 viewer 返回 403。

## 导入

`POST /imports?execute=false`

请求头：`Authorization: Bearer <token>`，以及 `X-User-Role: admin`。可使用 multipart 的 `file` 上传 XLS/XLSX/DOC/DOCX/PDF/ZIP。`execute=false` 只暂存并登记当前快照；`execute=true` 后台重建真实资料产物。

`GET /imports/{job_id}` 返回 pending/running/completed/failed、摘要和错误。

安全限制：

- 默认上传上限 100 MiB，可由 `MAX_UPLOAD_BYTES` 调整。
- 7z/RAR 当前不接受，避免“已接收但不能解析”的假象。
- ZIP 拒绝绝对路径和 `..`，并限制解压文件总量。
- 不支持的 ZIP 成员被忽略；没有可导入资料时返回 400。

## 服务卡

- `GET /service-cards/{id}`：结构化服务卡。
- `GET /service-cards/{id}/export?format=markdown|json`：下载 Markdown 或 JSON。

服务卡包含服务名称/类型、用户、目标、对象、事项、输入、输出、系统、资源、表字段、锚点、关系等级、流程证据、更新周期、共享/开放/安全约束、待确认事项、能力限制和证据 ID。

## 常见状态码

| 状态码 | 含义 |
|---:|---|
| 200 | 成功 |
| 400 | ZIP 内容或输入不安全/不可用 |
| 401 | 未登录、token 无效或账号密码错误 |
| 403 | 角色无权修改审核或导入状态 |
| 404 | 运行、资源、映射、导入或服务卡不存在 |
| 413 | 上传或解压内容超限 |
| 415 | 上传扩展名不支持 |
| 422 | Pydantic 参数校验失败 |
| 500 | 后台任务错误会记录为 failed；同步内部错误使用 500 |
