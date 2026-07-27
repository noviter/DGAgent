#!/usr/bin/env bash
set -Eeuo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_DIR="$(cd -- "${SCRIPT_DIR}/.." && pwd)"
COMPOSE_FILES=(-f docker-compose.yml -f docker-compose.demo.yml)
ENV_FILE="${PROJECT_DIR}/.env"

fail() {
    echo "错误：$*" >&2
    exit 1
}

env_value() {
    local key="$1"
    sed -n "s/^${key}=//p" "${ENV_FILE}" | tail -n 1
}

command -v docker >/dev/null 2>&1 || fail "未找到 Docker，请先安装 Docker Engine 和 Compose 插件"
command -v curl >/dev/null 2>&1 || fail "未找到 curl"
command -v python3 >/dev/null 2>&1 || fail "未找到 python3"
docker compose version >/dev/null 2>&1 || fail "Docker Compose 插件不可用"
docker info >/dev/null 2>&1 || fail "Docker 守护进程未运行，或当前用户无权访问 Docker"
[[ -f "${ENV_FILE}" ]] || fail "缺少 .env；请先执行 cp .env.example .env 并填写演示凭据"

web_password="$(env_value WEB_PASSWORD)"
token_secret="$(env_value WEB_TOKEN_SECRET)"
ngrok_token="$(env_value NGROK_AUTHTOKEN)"
ngrok_start_timeout="$(env_value NGROK_START_TIMEOUT_SECONDS)"
ngrok_start_timeout="${ngrok_start_timeout:-300}"

[[ -n "${web_password}" && "${web_password}" != "DGAgent@2026" ]] || fail "请在 .env 中设置新的 WEB_PASSWORD"
[[ -n "${token_secret}" && "${token_secret}" != "change-this-before-public-deploy" ]] || fail "请在 .env 中设置随机 WEB_TOKEN_SECRET"
[[ ${#token_secret} -ge 32 ]] || fail "WEB_TOKEN_SECRET 至少需要 32 个字符"
[[ -n "${ngrok_token}" ]] || fail "请在 .env 中填写 NGROK_AUTHTOKEN"
[[ "${ngrok_start_timeout}" =~ ^[1-9][0-9]*$ ]] || fail "NGROK_START_TIMEOUT_SECONDS 必须是正整数"

cd "${PROJECT_DIR}"
echo "正在构建并启动 DGAgent 与 ngrok 隧道……"
if ! docker compose "${COMPOSE_FILES[@]}" up --build -d; then
    echo >&2
    echo "Docker Compose 启动失败。如果日志包含 Docker Hub/auth.docker.io 超时或 EOF，" >&2
    echo "请改用不依赖容器镜像的原生方式：" >&2
    echo "  ./scripts/demo_native_setup.sh" >&2
    echo "  ./scripts/demo_native_up.sh" >&2
    exit 1
fi

echo "正在等待应用健康检查……"
app_ready=false
for _ in $(seq 1 90); do
    if curl --noproxy '*' --fail --silent --show-error --max-time 3 \
        http://127.0.0.1:5173/api/v1/health >/dev/null 2>&1; then
        app_ready=true
        break
    fi
    sleep 2
done

if [[ "${app_ready}" != "true" ]]; then
    docker compose "${COMPOSE_FILES[@]}" ps
    docker compose "${COMPOSE_FILES[@]}" logs --tail 100 backend frontend
    fail "应用未能在 180 秒内通过健康检查"
fi

echo "正在获取 ngrok 公网地址……"
tunnel_url=""
for _ in $(seq 1 "${ngrok_start_timeout}"); do
    tunnel_json="$(curl --noproxy '*' --fail --silent --show-error --max-time 3 http://127.0.0.1:4040/api/tunnels 2>/dev/null || true)"
    if [[ -n "${tunnel_json}" ]]; then
        tunnel_url="$(printf '%s' "${tunnel_json}" | python3 -c '
import json
import sys

try:
    tunnels = json.load(sys.stdin).get("tunnels", [])
    print(next((item["public_url"] for item in tunnels if item.get("public_url", "").startswith("https://")), ""))
except (KeyError, TypeError, ValueError):
    print("")
')"
    fi
    [[ -n "${tunnel_url}" ]] && break
    sleep 1
done

if [[ -z "${tunnel_url}" ]]; then
    docker compose "${COMPOSE_FILES[@]}" logs --tail 100 ngrok
    fail "ngrok 未返回公网地址；请检查 token、网络和上方日志"
fi

echo
echo "DGAgent 已可公网访问：${tunnel_url}"
echo "本机入口：http://127.0.0.1:5173"
echo "演示结束后运行：./scripts/demo_down.sh"
echo "提示：ngrok 免费版首次访问会显示确认页，访客点击 Visit Site 即可。"
