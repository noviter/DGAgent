# 已知限制

1. 工作区未发现名称包含“公路域相关资料和成果”的压缩包；当前 35 份独立真实资料已解析，汇总保留 `missing_expected_archive=true`。
2. 7 份旧版 `.doc` 只登记来源和需人工处理状态，未自动转换正文。
3. 大型 PDF 默认受 `DG_DOC_PAGE_LIMIT=80` 限制；解析备注逐文件记录总页数和实际页数。
4. 当前没有生产业务明细数据，不能计算真实金额、进度、质量、风险、绩效或地区排名。
5. B/C 关系未做真实数据验证；项目编码体系、计划文号、养护 ID 链和资产关系仍需业务确认。
6. 本地默认 SQLite/RDFLib 是可运行降级路径；已验证的 Compose 部署使用 PostgreSQL + Fuseki。
7. 当前网络直连 Docker Hub 鉴权端点会超时；本次以 AWS 官方 Public ECR 的 Docker Library 镜像预热本地标准标签后完成了实际构建。无缓存冷构建环境需配置可用的 Docker Hub 网络、组织代理或可信镜像仓库。
8. Windows 某些进程策略下直接调用 Playwright 内置 webServer 的回收可能延迟；标准 `npm run test:e2e` 已改用带 120 秒看门狗的 Node 子进程运行器规避该问题。
9. MVP 用 `X-User-Role` 演示 RBAC 边界，生产必须接入 SSO/网关签名身份，不能信任客户端自报角色。
10. Element Plus 全量样式仍约 363 KiB（gzip 约 50 KiB）；若需要极致首屏，可继续拆分组件样式。
11. Compose MVP 中上传文件和后台重建产物当前位于 backend 容器可写层；容器重启不会丢失，但生产环境在重建容器前应接入持久卷或对象存储，并建立图谱版本发布流程。
