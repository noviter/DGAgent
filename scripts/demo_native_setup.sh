#!/usr/bin/env bash
set -Eeuo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_DIR="$(cd -- "${SCRIPT_DIR}/.." && pwd)"

fail() {
    echo "错误：$*" >&2
    exit 1
}

command -v python3 >/dev/null 2>&1 || fail "未找到 python3"
command -v npm >/dev/null 2>&1 || fail "未找到 npm；请安装 Node.js 20 或更高版本"

cd "${PROJECT_DIR}"
echo "正在创建 Python 虚拟环境……"
python3 -m venv .venv

echo "正在安装 Python 依赖……"
.venv/bin/python -m pip install --upgrade pip
.venv/bin/python -m pip install -r requirements.txt

echo "正在安装前端依赖……"
(
    cd frontend
    npm ci
)

if ! command -v ngrok >/dev/null 2>&1; then
    echo
    echo "Python 和前端依赖已安装，但尚未找到 ngrok。"
    echo "请按 https://ngrok.com/download/linux 安装，然后执行 ./scripts/demo_native_up.sh"
    exit 1
fi

echo
echo "原生演示环境安装完成。现在执行：./scripts/demo_native_up.sh"
