# Linux 本机临时公网演示

本方案在 Linux 本机运行完整 Docker Compose，通过 ngrok 把前端安全地转发到一个临时公网 HTTPS 地址。路由器不需要端口映射，后端、Fuseki 和 PostgreSQL 不直接暴露到公网。

## 前提

- Linux 已安装 Docker Engine、Docker Compose 插件、`curl` 和 `python3`。
- 本机可访问 Docker Hub、ngrok 和项目配置的可选模型 API。
- 已注册免费 ngrok 账号，并从 ngrok 控制台取得 Agent Authtoken。
- 演示期间电脑保持开机、联网且不进入睡眠。

免费 ngrok 开发域名适合小范围演示。免费额度和访问确认页以 ngrok 当前规则为准；不要将其作为生产 SLA 使用。

## 首次配置

### 1. 获取 ngrok token

1. 打开 <https://dashboard.ngrok.com/signup> 注册或登录 ngrok。
2. 进入控制台的 `Getting Started` → `Your Authtoken`，也可以直接打开 <https://dashboard.ngrok.com/get-started/your-authtoken>。
3. 复制页面显示的 Authtoken。它相当于账号密码，不要发到群聊、截图或提交到 Git。

本项目不要求执行 `ngrok config add-authtoken`；Compose 和启动脚本直接从 Git 已忽略的 `.env` 读取 token。

### 2. 创建并编辑 `.env`

在仓库根目录创建本地环境文件：

```bash
cp .env.example .env
```

使用任意文本编辑器打开文件，例如：

```bash
nano .env
```

在 nano 中使用方向键移动，编辑完成后按 `Ctrl+O`、回车保存，再按 `Ctrl+X` 退出。也可以使用 `vim .env` 或 VS Code。至少替换以下三项，不要保留尖括号或示例文字：

```dotenv
WEB_PASSWORD=<使用独立且足够长的演示密码>
WEB_TOKEN_SECRET=<至少32字符的随机字符串>
NGROK_AUTHTOKEN=<从ngrok控制台复制的token>
```

可以用下面的命令生成 Token Secret：

```bash
openssl rand -hex 32
```

将命令输出粘贴到 `WEB_TOKEN_SECRET=` 后面。一般不需要给值加引号；如果密码包含 `#`、空格或 `$`，为避免 dotenv/Compose 转义差异，建议换成只包含字母、数字、`-`、`_`、`@` 的密码。

不要把 `.env`、ngrok token 或演示密码提交到 Git。若 token 曾出现在聊天、终端录屏或其他非私密位置，应在 ngrok 控制台撤销/轮换，并把新值重新写入 `.env`。

## 启动演示

### 方式 A：Docker Compose

```bash
./scripts/demo_up.sh
```

脚本会构建并启动 PostgreSQL、Fuseki、FastAPI、前端和 ngrok，等待健康检查通过，然后打印类似下面的地址：

```text
https://example-name.ngrok-free.app
```

把这个 HTTPS 地址和 `.env` 中的 `WEB_USERNAME`、`WEB_PASSWORD` 单独发给受信任的演示人员。ngrok 免费版首次打开页面时会显示安全确认页，点击 `Visit Site` 后进入应用。

### 方式 B：Docker Hub 无法访问时使用 Linux 原生方式

如果 Compose 日志出现 `auth.docker.io` 超时、`EOF` 或无法拉取 `postgres:16-alpine`，不必继续重试镜像。仓库支持 SQLite/RDFLib 本地降级路径，Agent、登录、SSE 和服务卡功能保持可用。

首次安装本机依赖：

```bash
./scripts/demo_native_setup.sh
```

安装完成后启动：

```bash
./scripts/demo_native_up.sh
```

脚本会在后台启动 FastAPI、Vite 和 ngrok，并打印公网 HTTPS 地址。日志位于 `.runtime/`。停止原生服务：

```bash
./scripts/demo_native_down.sh
```

查看运行状态和日志：

```bash
curl --noproxy '*' --fail http://127.0.0.1:5173/api/v1/health
tail -f .runtime/backend.log .runtime/frontend.log .runtime/ngrok.log
```

如果日志出现 `lookup connect.ngrok-agent.com: i/o timeout`，说明服务器 DNS/出口网络暂时无法连接 ngrok，并非 token 错误。脚本默认等待 300 秒并自动清理失败进程；网络恢复后重新执行即可。需要时也可以临时覆盖等待时间：

```bash
NGROK_START_TIMEOUT_SECONDS=300 ./scripts/demo_native_up.sh
```

本机仍可通过 `http://127.0.0.1:5173` 访问。`8000`、`3030` 和 `4040` 只绑定回环地址，其他设备不能直接访问这些端口。

## 演示验收

1. 用手机蜂窝网络打开脚本输出的 ngrok 地址。
2. 登录并提交 README 中的第一个演示问题。
3. 确认步骤时间线持续更新，最终出现数据服务卡和证据图。
4. 验证服务卡 Markdown/JSON 导出正常。

如果页面可打开但 Agent 运行失败，先检查：

```bash
curl --noproxy '*' --fail http://127.0.0.1:5173/api/v1/health
docker compose -f docker-compose.yml -f docker-compose.demo.yml logs --tail 100 backend ngrok
```

## 关闭演示

```bash
./scripts/demo_down.sh
```

该命令会停止容器和公网入口，但不会删除 PostgreSQL/Fuseki 命名卷。不要添加 `--volumes`，除非明确希望删除演示运行记录和图数据库。

如果使用原生方式，则执行：

```bash
./scripts/demo_native_down.sh
```

## 安全边界

- 只向受信任人员分享链接和登录信息；演示完成立即关闭。
- 不上传生产材料、个人信息或其他敏感文件。
- 公网演示默认不配置 `OPENAI_API_KEY`，系统使用确定性降级模式；需要模型时只在本机 `.env` 中设置密钥。
- 当前角色头是 MVP 演示边界，不是生产级 RBAC；该方式不适合公开发布或长期无人值守运行。
