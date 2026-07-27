#!/usr/bin/env bash
set -Eeuo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_DIR="$(cd -- "${SCRIPT_DIR}/.." && pwd)"

cd "${PROJECT_DIR}"
docker compose -f docker-compose.yml -f docker-compose.demo.yml down

echo "DGAgent 和公网隧道已停止；PostgreSQL 与 Fuseki 命名卷已保留。"
