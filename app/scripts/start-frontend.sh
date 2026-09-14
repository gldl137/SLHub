#!/usr/bin/env bash
# =============================================================================
# 启动前端开发服务器 (Vite, 端口 5173, 代理 /api /audio-static -> 1985)
# 用法:
#   bash scripts/start-frontend.sh         # 前台运行, Ctrl+C 退出
#   bash scripts/start-frontend.sh -d      # 后台守护运行
# 环境变量:
#   FRONTEND_PORT (默认 5173)
#   BACKEND_HOST  (默认 python-cs): 两容器同自定义网络时填后端容器名，
#     开发服务器代理到 http://<容器名>:1985 (Docker DNS 解析，已验证通)。
#   VITE_API_BASE (可选完整覆盖): 优先级高于 BACKEND_HOST。
# =============================================================================
set -euo pipefail
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "$SCRIPT_DIR/common.sh"

DAEMON=0
[ "${1:-}" = "-d" ] && DAEMON=1

if ! have_cmd node; then
  err "未找到 node，无法启动前端。"
  exit 1
fi

# 自动创建前端依赖目录
mkdir -p "$FRONTEND_DIR/node_modules"

# 安装前端依赖; 若 rollup 原生模块缺失 (npm optional deps bug) 则清锁重装一次
install_frontend() {
  (cd "$FRONTEND_DIR" && npm install)
  # npm 已知 bug: 可选依赖 @rollup/rollup-linux-x64-gnu 偶发未安装, 导致 vite 启动崩溃
  if [ ! -d "$FRONTEND_DIR/node_modules/@rollup/rollup-linux-x64-gnu" ]; then
    warn "检测到 rollup 原生模块缺失 (npm optional deps bug)，清理 package-lock.json + node_modules 后重试 ..."
    rm -rf "$FRONTEND_DIR/node_modules" "$FRONTEND_DIR/package-lock.json"
    (cd "$FRONTEND_DIR" && npm install)
  fi
}

if [ ! -d "$FRONTEND_DIR/node_modules" ] || [ -z "$(ls -A "$FRONTEND_DIR/node_modules" 2>/dev/null)" ]; then
  warn "前端未安装依赖，正在 npm install ..."
  install_frontend
else
  # 已安装也做一次 rollup 缺失校验, 缺失则自愈
  if [ ! -d "$FRONTEND_DIR/node_modules/@rollup/rollup-linux-x64-gnu" ]; then
    warn "前端依赖存在但 rollup 原生模块缺失，正在修复 ..."
    install_frontend
  fi
fi

if [ "$DAEMON" -eq 1 ]; then
  mkdir -p "$APP_DIR/.run"
  cd "$FRONTEND_DIR"
  export BACKEND_HOST="${BACKEND_HOST:-python-cs}"
  export VITE_API_BASE="${VITE_API_BASE:-http://$BACKEND_HOST:1985}"
  npm run dev -- --port "$FRONTEND_PORT" --host 0.0.0.0 >>"$APP_DIR/.run/frontend.log" 2>&1 &
  echo $! >"$APP_DIR/.run/frontend.pid"
  log "前端已在后台启动 (PID $(cat "$APP_DIR/.run/frontend.pid")) -> http://localhost:$FRONTEND_PORT"
  log "日志: $APP_DIR/.run/frontend.log | 停止: kill \$(cat $APP_DIR/.run/frontend.pid)"
else
  cd "$FRONTEND_DIR"
  export BACKEND_HOST="${BACKEND_HOST:-python-cs}"
  export VITE_API_BASE="${VITE_API_BASE:-http://$BACKEND_HOST:1985}"
  log "启动前端 -> http://localhost:$FRONTEND_PORT (Ctrl+C 退出)  [proxy -> ${VITE_API_BASE}]"
  exec npm run dev -- --port "$FRONTEND_PORT" --host 0.0.0.0
fi
