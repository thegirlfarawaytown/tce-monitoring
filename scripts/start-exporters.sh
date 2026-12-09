#!/usr/bin/env bash
# 在本地同时启动 CVM 与 DB 两个 exporter（Ctrl+C 一并停止）。
set -euo pipefail

cd "$(dirname "$0")/.."

CVM_PORT="${TCE_CVM_EXPORTER_PORT:-8000}"
DB_PORT="${TCE_DB_EXPORTER_PORT:-8001}"

cleanup() {
  echo ""
  echo "停止 exporters ..."
  [[ -n "${CVM_PID:-}" ]] && kill "$CVM_PID" 2>/dev/null || true
  [[ -n "${DB_PID:-}" ]] && kill "$DB_PID" 2>/dev/null || true
}
trap cleanup EXIT INT TERM

if ! python -c "import cvm_exporter" 2>/dev/null; then
  echo "未找到 cvm_exporter，请先在仓库根目录执行: pip install -e ." >&2
  exit 1
fi

echo "启动 CVM exporter (端口 ${CVM_PORT}) ..."
python -m cvm_exporter.main server --port "${CVM_PORT}" &
CVM_PID=$!

echo "启动 DB exporter (端口 ${DB_PORT}) ..."
python -m db_exporter.main server --port "${DB_PORT}" &
DB_PID=$!

echo "两个 exporter 已启动 (PID ${CVM_PID} / ${DB_PID})。按 Ctrl+C 停止。"
wait