#!/usr/bin/env bash
set -Eeuo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_DIR="$(cd -- "${SCRIPT_DIR}/.." && pwd)"
RUNTIME_DIR="${PROJECT_DIR}/.runtime"

stop_process_group() {
    local name="$1"
    local expected="$2"
    local pid_file="${RUNTIME_DIR}/${name}.pid"
    [[ -s "${pid_file}" ]] || return 0

    local pid
    pid="$(<"${pid_file}")"
    if [[ ! "${pid}" =~ ^[0-9]+$ ]]; then
        echo "忽略无效 PID 文件：${pid_file}" >&2
        rm -f "${pid_file}"
        return 0
    fi

    if kill -0 "${pid}" 2>/dev/null; then
        local command_line
        command_line="$(ps -o args= -p "${pid}" 2>/dev/null || true)"
        if [[ "${command_line}" != *"${expected}"* ]]; then
            echo "拒绝停止 PID ${pid}：命令与 ${name} 不匹配" >&2
            return 1
        fi
        kill -TERM -- "-${pid}" 2>/dev/null || kill -TERM "${pid}" 2>/dev/null || true
        for _ in $(seq 1 20); do
            kill -0 "${pid}" 2>/dev/null || break
            sleep 0.25
        done
        if kill -0 "${pid}" 2>/dev/null; then
            kill -KILL -- "-${pid}" 2>/dev/null || kill -KILL "${pid}" 2>/dev/null || true
        fi
    fi
    rm -f "${pid_file}"
}

stop_process_group ngrok "ngrok http 5173"
stop_process_group frontend "npm run dev"
stop_process_group backend "uvicorn backend.app.main:app"

echo "原生 DGAgent 和公网隧道已停止；SQLite 数据仍保存在 data/app.db。"
