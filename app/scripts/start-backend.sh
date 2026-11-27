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

# ---- Python 依赖同步（每次启动自动执行）----
# 改过 requirements.txt（例如把 edge-tts 提到 >=7.3.0 修 403）后，重启容器即自动安装/升级，
# 不需要重建镜像，也不需要手动 exec 进去 pip install。
# 用 requirements.txt 的哈希当指纹：内容没变就跳过，避免每次重启都联网拖慢启动；
# 强制重新同步可设 FORCE_PIP_SYNC=1。
# 采用 --upgrade-strategy only-if-needed：只动「装了的版本不满足 requirements」的包，
# 不会顺手把其它依赖顶到新版本。
sync_python_deps() {
  local stamp="$PIP_TARGET_DIR/.requirements.hash"
  local hash=""

  if have_cmd sha256sum; then
    hash="$(sha256sum "$BACKEND_DIR/requirements.txt" | awk '{print $1}')"
  elif have_cmd md5sum; then
    hash="$(md5sum "$BACKEND_DIR/requirements.txt" | awk '{print $1}')"
  fi

  if [ "${FORCE_PIP_SYNC:-0}" != "1" ] && [ -n "$hash" ] && [ -f "$stamp" ] \
     && [ "$(cat "$stamp" 2>/dev/null)" = "$hash" ]; then
    log "Python 依赖: 与 requirements.txt 一致，跳过安装"
    return 0
  fi

  # 以 root 运行时 pip 会打印一大段 WARNING，用环境变量关掉（老版本 pip 会忽略该变量，不会报错）
  export PIP_ROOT_USER_ACTION=ignore
  local args=(install --target "$PIP_TARGET_DIR" -r "$BACKEND_DIR/requirements.txt"
              --upgrade --upgrade-strategy only-if-needed
              --disable-pip-version-check --timeout 20 --retries 1)
  if [ -n "${PIP_INDEX_URL:-}" ]; then
    args+=(-i "$PIP_INDEX_URL")
  fi

  log "Python 依赖: 按 requirements.txt 安装/升级（源: ${PIP_INDEX_URL:-默认}）..."
  if have_cmd pip && pip "${args[@]}"; then
    :
  elif pyrun -m pip "${args[@]}"; then
    :
  else
    return 1
  fi

  # 只有装成功才写指纹，失败时下次启动会重试
  if [ -n "$hash" ]; then
    echo "$hash" >"$stamp"
  fi
  return 0
}

if ! sync_python_deps; then
  warn "依赖同步失败（可能是无外网或 pip 源不可用），继续使用已安装的依赖启动"
fi

# 兜底校验：关键依赖确实缺失时才中止，避免带着残缺环境启动
if ! py_deps_ready; then
  err "关键依赖缺失（fastapi 无法导入），请检查网络或 PIP_INDEX_URL: ${PIP_INDEX_URL}"
  exit 1
fi

# 确保 ffmpeg 可用 (缺失时尝试自动安装, 失败不阻断启动)
ensure_ffmpeg

# 运行时 PYTHONPATH: 指向 PIP_TARGET_DIR (确保 uvicorn 能找到依赖)
RUN_PYTHONPATH="$PIP_TARGET_DIR"

CMD=(python3 -m uvicorn main:app --host 0.0.0.0 --port "$BACKEND_PORT")

# 每个 HTTP 请求一行 access log 会把日志刷屏（前端轮询/播放上报很频繁）：默认关闭，
# 需要看完整请求日志时设 UVICORN_ACCESS_LOG=1。
if [ "${UVICORN_ACCESS_LOG:-0}" != "1" ]; then
  CMD+=(--no-access-log)
fi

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
