#!/usr/bin/env bash
set -Eeuo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_DIR="$(cd -- "${SCRIPT_DIR}/.." && pwd)"
ENV_FILE="${PROJECT_DIR}/.env"
RUNTIME_DIR="${PROJECT_DIR}/.runtime"
success=false

fail() {
    echo "错误：$*" >&2
    exit 1
}

env_value() {
    local key="$1"
    sed -n "s/^${key}=//p" "${ENV_FILE}" | tail -n 1
}

cleanup_on_failure() {
    if [[ "${success}" != "true" ]]; then
        "${SCRIPT_DIR}/demo_native_down.sh" >/dev/null 2>&1 || true
    fi
}
trap cleanup_on_failure EXIT

command -v curl >/dev/null 2>&1 || fail "未找到 curl"
command -v npm >/dev/null 2>&1 || fail "未找到 npm"
command -v ngrok >/dev/null 2>&1 || fail "未找到 ngrok；请先运行 ./scripts/demo_native_setup.sh"
command -v setsid >/dev/null 2>&1 || fail "未找到 setsid（通常由 util-linux 提供）"
[[ -x "${PROJECT_DIR}/.venv/bin/python" ]] || fail "缺少 .venv；请先运行 ./scripts/demo_native_setup.sh"
[[ -f "${ENV_FILE}" ]] || fail "缺少 .env；请先执行 cp .env.example .env 并填写配置"

web_password="$(env_value WEB_PASSWORD)"
token_secret="$(env_value WEB_TOKEN_SECRET)"
ngrok_token="$(env_value NGROK_AUTHTOKEN)"
[[ -n "${web_password}" && "${web_password}" != "DGAgent@2026" ]] || fail "请在 .env 中设置新的 WEB_PASSWORD"
[[ -n "${token_secret}" && "${token_secret}" != "change-this-before-public-deploy" ]] || fail "请在 .env 中设置随机 WEB_TOKEN_SECRET"
[[ ${#token_secret} -ge 32 ]] || fail "WEB_TOKEN_SECRET 至少需要 32 个字符"
[[ -n "${ngrok_token}" ]] || fail "请在 .env 中填写 NGROK_AUTHTOKEN"

mkdir -p "${RUNTIME_DIR}"
for pid_file in backend.pid frontend.pid ngrok.pid; do
    if [[ -s "${RUNTIME_DIR}/${pid_file}" ]]; then
        old_pid="$(<"${RUNTIME_DIR}/${pid_file}")"
        if [[ "${old_pid}" =~ ^[0-9]+$ ]] && kill -0 "${old_pid}" 2>/dev/null; then
            fail "检测到仍在运行的演示进程；请先执行 ./scripts/demo_native_down.sh"
        fi
    fi
done

cd "${PROJECT_DIR}"
set -a
source "${ENV_FILE}"
set +a

echo "正在执行数据库迁移……"
.venv/bin/python -m alembic upgrade head

echo "正在启动 FastAPI……"
setsid .venv/bin/python -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000 \
    >"${RUNTIME_DIR}/backend.log" 2>&1 &
echo "$!" >"${RUNTIME_DIR}/backend.pid"

echo "正在启动 Vue/Vite……"
(
    cd frontend
    exec setsid env -u VITE_API_BASE npm run dev
) >"${RUNTIME_DIR}/frontend.log" 2>&1 &
echo "$!" >"${RUNTIME_DIR}/frontend.pid"

echo "正在等待本地应用……"
app_ready=false
for _ in $(seq 1 90); do
    if curl --noproxy '*' --fail --silent --show-error --max-time 3 \
        http://127.0.0.1:5173/api/v1/health >/dev/null 2>&1; then
        app_ready=true
        break
    fi
    sleep 1
done
if [[ "${app_ready}" != "true" ]]; then
    tail -n 100 "${RUNTIME_DIR}/backend.log" "${RUNTIME_DIR}/frontend.log" >&2 || true
    fail "本地应用未能在 90 秒内通过健康检查"
fi

echo "正在启动 ngrok……"
setsid env \
    -u http_proxy -u https_proxy -u HTTP_PROXY -u HTTPS_PROXY -u ALL_PROXY \
    ngrok http 5173 --log stdout --log-format json \
    >"${RUNTIME_DIR}/ngrok.log" 2>&1 &
echo "$!" >"${RUNTIME_DIR}/ngrok.pid"

tunnel_url=""
ngrok_start_timeout="${NGROK_START_TIMEOUT_SECONDS:-300}"
[[ "${ngrok_start_timeout}" =~ ^[1-9][0-9]*$ ]] || fail "NGROK_START_TIMEOUT_SECONDS 必须是正整数"
for _ in $(seq 1 "${ngrok_start_timeout}"); do
    tunnel_json="$(curl --noproxy '*' --fail --silent --show-error --max-time 3 http://127.0.0.1:4040/api/tunnels 2>/dev/null || true)"
    if [[ -n "${tunnel_json}" ]]; then
        tunnel_url="$(printf '%s' "${tunnel_json}" | .venv/bin/python -c '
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
    if ! kill -0 "$(<"${RUNTIME_DIR}/ngrok.pid")" 2>/dev/null; then
        break
    fi
    sleep 1
done

if [[ -z "${tunnel_url}" ]]; then
    tail -n 30 "${RUNTIME_DIR}/ngrok.log" >&2 || true
    if grep -q 'lookup connect\.ngrok-agent\.com: i/o timeout' "${RUNTIME_DIR}/ngrok.log" 2>/dev/null; then
        fail "ngrok 域名解析超时；这是 DNS/网络故障，不是 token 错误。网络恢复后重新执行本脚本即可"
    fi
    fail "ngrok 未能建立公网隧道；请检查网络、token 和上方日志"
fi

success=true
trap - EXIT
echo
echo "DGAgent 已启动："
echo "  公网入口：${tunnel_url}"
echo "  本机入口：http://127.0.0.1:5173"
echo "  运行日志：${RUNTIME_DIR}/*.log"
echo "  停止命令：./scripts/demo_native_down.sh"
