#!/usr/bin/env bash
# =============================================================================
# SLHub 公共函数库 (被 start-backend.sh / start-frontend.sh / build-frontend.sh 引用)
# =============================================================================
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
APP_DIR="$(cd "$SCRIPT_DIR/.." && pwd)"
BACKEND_DIR="$APP_DIR/backend"
FRONTEND_DIR="$APP_DIR/frontend"
DATA_DIR="${DATA_DIR:-$APP_DIR/data}"

# 后端 Python 依赖安装目录 (应用专属, 不碰系统 site-packages)
#   - 容器内 (项目在 /app): /app/pip-packages  (可 -v 映射到宿主机做持久化)
#   - 本地测试 (项目不在 /app): backend/pip-packages (可见目录, 不污染本机 Python)
# 可用环境变量 PIP_TARGET_DIR 覆盖; 设为 "" 则退回 pip 默认系统路径
if [ -n "${PIP_TARGET_DIR:-}" ]; then
  PIP_TARGET_DIR="$PIP_TARGET_DIR"
elif [ "$APP_DIR" = "/app" ]; then
  PIP_TARGET_DIR="/app/pip-packages"
else
  PIP_TARGET_DIR="$BACKEND_DIR/pip-packages"
fi

BACKEND_PORT="${BACKEND_PORT:-1985}"
FRONTEND_PORT="${FRONTEND_PORT:-5173}"

# pip 镜像源 (国内环境直连官方 pypi 易超时, 默认用清华源; 可用环境变量覆盖)
PIP_INDEX_URL="${PIP_INDEX_URL:-https://pypi.tuna.tsinghua.edu.cn/simple}"

have_cmd() { command -v "$1" >/dev/null 2>&1; }
log()  { echo "[SLHub] $*"; }
warn() { echo "[WARN] $*" >&2; }
err()  { echo "[ERROR] $*" >&2; }

# 探测 Python 解释器: 优先 python3, 否则 python (兼容 unraid 仅装 python 的情况)
PYTHON_BIN=""
if have_cmd python3; then
  PYTHON_BIN="python3"
elif have_cmd python; then
  PYTHON_BIN="python"
fi
pyrun() { "$PYTHON_BIN" "$@"; }

# 判断关键依赖 (fastapi) 是否已安装 (在 PIP_TARGET_DIR 或系统路径中均可)
py_deps_ready() {
  local py_path=""
  if [ -n "$PIP_TARGET_DIR" ]; then
    py_path="$PIP_TARGET_DIR"
  fi
  if [ -n "$py_path" ]; then
    PYTHONPATH="$py_path" pyrun -c "import fastapi" 2>/dev/null
  else
    pyrun -c "import fastapi" 2>/dev/null
  fi
}

# 确保 ffmpeg 可用: 缺失时自动下载官方静态二进制到 DEPENDENCIES_DIR (默认 /dependencies)，
# 与 pip-packages 同级持久理念一致; 装不上则提示手动方式，不阻断启动。
# 注: Python 官方镜像基于 Debian，默认 apt 源无 ffmpeg 候选包，故不走 apt，改用静态二进制。
# 环境变量:
#   AUTO_INSTALL_FFMPEG=0        关闭自动安装
#   DEPENDENCIES_DIR=/dependencies 静态 ffmpeg 存放目录 (需映射到宿主机持久卷)
#   FFMPEG_PATH=...              显式指定 ffmpeg 路径 (优先于默认 /dependencies/ffmpeg)
ensure_ffmpeg() {
  [ "${AUTO_INSTALL_FFMPEG:-1}" = "0" ] && return 0
  DEPENDENCIES_DIR="${DEPENDENCIES_DIR:-/dependencies}"
  local ff_bin="${FFMPEG_PATH:-$DEPENDENCIES_DIR/ffmpeg}"

  # 已可用则跳过
  if have_cmd ffmpeg; then
    log "ffmpeg: 已存在 ($(command -v ffmpeg))"
    return 0
  fi
  if [ -x "$ff_bin" ]; then
    log "ffmpeg: 已存在 ($ff_bin，由 FFMPEG_PATH/DEPENDENCIES_DIR 指定)"
    return 0
  fi

  warn "ffmpeg 未检测到，尝试下载官方静态二进制到 $DEPENDENCIES_DIR/ffmpeg ..."
  mkdir -p "$DEPENDENCIES_DIR"
  local url="https://johnvansickle.com/ffmpeg/old-releases/ffmpeg-4.4.1-amd64-static.tar.xz"
  local ok=0 tmp
  tmp="$(mktemp -d)"
  if have_cmd curl; then
    curl -fL -o "$tmp/ffmpeg.tar.xz" "$url" && tar -xf "$tmp/ffmpeg.tar.xz" -C "$tmp" && cp "$tmp"/*/ffmpeg "$DEPENDENCIES_DIR/ffmpeg" && chmod +x "$DEPENDENCIES_DIR/ffmpeg" && ok=1
  elif have_cmd wget; then
    wget -qO "$tmp/ffmpeg.tar.xz" "$url" && tar -xf "$tmp/ffmpeg.tar.xz" -C "$tmp" && cp "$tmp"/*/ffmpeg "$DEPENDENCIES_DIR/ffmpeg" && chmod +x "$DEPENDENCIES_DIR/ffmpeg" && ok=1
  fi
  rm -rf "$tmp"

  if [ "$ok" = "1" ] && [ -x "$DEPENDENCIES_DIR/ffmpeg" ]; then
    log "ffmpeg 自动安装成功 ✅ ($DEPENDENCIES_DIR/ffmpeg)"
  else
    warn "ffmpeg 自动下载失败 (检查容器外网)。可手动下载静态二进制放到 $DEPENDENCIES_DIR/ffmpeg 并设 FFMPEG_PATH 环境变量:"
    warn "  curl -L -o ffmpeg.tar.xz https://johnvansickle.com/ffmpeg/old-releases/ffmpeg-4.4.1-amd64-static.tar.xz"
    warn "  tar xf ffmpeg.tar.xz && cp ffmpeg-4.4.1-amd64-static/ffmpeg $DEPENDENCIES_DIR/ffmpeg && chmod +x $DEPENDENCIES_DIR/ffmpeg"
    warn "（未装 ffmpeg 时音频将直接输出 MP3，不影响其余功能）"
  fi
}
