#!/usr/bin/env bash
# =============================================================================
# 启动后端 (FastAPI/Uvicorn, 端口 1985, 托管 backend/static 前端)
# 依赖缺失时由 pip 自动安装到应用专属目录 (PIP_TARGET_DIR, 默认 /app/pip-packages)。
# 用法:
#   bash scripts/start-backend.sh          # 前台运行, Ctrl+C 退出
#   bash scripts/start-backend.sh -d       # 后台守护运行
# 环境变量: BACKEND_PORT (默认 1985), DATA_DIR (默认 app/data)
# =============================================================================
set -euo pipefail
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "$SCRIPT_DIR/common.sh"

DAEMON=0
[ "${1:-}" = "-d" ] && DAEMON=1

if [ -z "$PYTHON_BIN" ]; then
  err "未找到 python3 或 python，请先安装 Python 3.x。"
  exit 1
fi

# 自动创建目录: 依赖目录 / 数据目录 (确保后续步骤不因子目录不存在而失败)
mkdir -p "$PIP_TARGET_DIR"
mkdir -p "$DATA_DIR"

# ---- 诊断信息 (便于排查启动失败) ----
log "Python: $($PYTHON_BIN --version 2>&1)"
if [ -d "$BACKEND_DIR/static" ] && [ -f "$BACKEND_DIR/static/index.html" ]; then
  log "前端静态目录: 存在 ($BACKEND_DIR/static)"
else
  warn "前端静态目录缺失 ($BACKEND_DIR/static/index.html 不存在)，请先运行 bash scripts/build-frontend.sh"
fi
if [ ! -f "$BACKEND_DIR/main.py" ]; then
  err "未找到 $BACKEND_DIR/main.py，后端入口不存在。"
  exit 1
fi

# 依赖缺失时自动安装到应用专属目录 (PIP_TARGET_DIR, 默认 /app/pip-packages)
# 不污染系统 site-packages, 可 -v 映射做持久化
if ! py_deps_ready; then
  pip install --target "$PIP_TARGET_DIR" -r "$BACKEND_DIR/requirements.txt" --upgrade -i "$PIP_INDEX_URL" \
    || pyrun -m pip install --target "$PIP_TARGET_DIR" -r "$BACKEND_DIR/requirements.txt" --upgrade -i "$PIP_INDEX_URL" \
    || { err "依赖安装失败，请检查网络或 PIP_INDEX_URL"; exit 1; }
fi

# 确保 ffmpeg 可用 (缺失时尝试自动安装, 失败不阻断启动)
ensure_ffmpeg

# 运行时 PYTHONPATH: 指向 PIP_TARGET_DIR (确保 uvicorn 能找到依赖)
RUN_PYTHONPATH="$PIP_TARGET_DIR"

CMD=(python3 -m uvicorn main:app --host 0.0.0.0 --port "$BACKEND_PORT")

if [ "$DAEMON" -eq 1 ]; then
  mkdir -p "$APP_DIR/.run"
  cd "$BACKEND_DIR"
  if [ -n "$RUN_PYTHONPATH" ]; then
    PYTHONPATH="$RUN_PYTHONPATH" DATA_DIR="$DATA_DIR" "${CMD[@]}" >>"$APP_DIR/.run/backend.log" 2>&1 &
  else
    DATA_DIR="$DATA_DIR" "${CMD[@]}" >>"$APP_DIR/.run/backend.log" 2>&1 &
  fi
  echo $! >"$APP_DIR/.run/backend.pid"
  log "后端已在后台启动 (PID $(cat "$APP_DIR/.run/backend.pid")) -> http://localhost:$BACKEND_PORT"
  log "日志: $APP_DIR/.run/backend.log | 停止: kill \$(cat $APP_DIR/.run/backend.pid)"
else
  cd "$BACKEND_DIR"
  [ -n "$RUN_PYTHONPATH" ] && export PYTHONPATH="$RUN_PYTHONPATH"
  export DATA_DIR="$DATA_DIR"
  log "启动后端 -> http://localhost:$BACKEND_PORT (Ctrl+C 退出)"
  exec "${CMD[@]}"
fi
