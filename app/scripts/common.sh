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

# 脚本日志格式与后端 Python 日志完全一致（级别左对齐 9 列 + 应用标签 + 毫秒时间 + 来源）：
#   INFO:    [SLHub] 2026-11-01 18:24:47,416 [-] start-backend.sh - Python: Python 3.12.16
_log() {
  local level="$1"
  shift
  printf '%-9s[SLHub] %s [-] %s - %s\n' \
    "${level}:" "$(date '+%Y-%m-%d %H:%M:%S,%3N')" "${0##*/}" "$*"
}
log()  { _log INFO "$@"; }
warn() { _log WARNING "$@" >&2; }
err()  { _log ERROR "$@" >&2; }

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

# 确保 ffmpeg 可用: 缺失时自动下载官方静态二进制, 装不上则提示手动方式，不阻断启动。
#
# 存放位置固定为项目依赖目录 $APP_DIR/dependencies/ffmpeg，好处是「下载一次、打包直接带走」:
#   - 测试/源码运行 (unraid 宿主机): <项目>/app/dependencies/ffmpeg
#     构建镜像时 Dockerfile 直接 COPY dependencies/ffmpeg /app/dependencies/ffmpeg，
#     镜像内即内置 ffmpeg，启动不再联网下载。
#   - 容器内运行: /app/dependencies/ffmpeg (= $APP_DIR/dependencies，与镜像内置路径一致)
# 查找优先级: PATH > FFMPEG_PATH > $DEPENDENCIES_DIR/ffmpeg > /app/dependencies/ffmpeg
#             > /dependencies/ffmpeg (旧版下载位置, 兼容已下载过的环境)
# 注: Python 官方镜像基于 Debian，默认 apt 源无 ffmpeg 候选包，故不走 apt，改用静态二进制。
# 环境变量:
#   AUTO_INSTALL_FFMPEG=0     关闭自动安装
#   DEPENDENCIES_DIR=...      覆盖存放目录 (默认 $APP_DIR/dependencies)
#   FFMPEG_PATH=...           显式指定 ffmpeg 路径 (最优先, 不下载)
ensure_ffmpeg() {
  [ "${AUTO_INSTALL_FFMPEG:-1}" = "0" ] && return 0
  DEPENDENCIES_DIR="${DEPENDENCIES_DIR:-$APP_DIR/dependencies}"
  local ff_target="$DEPENDENCIES_DIR/ffmpeg"
  local ff_bin="${FFMPEG_PATH:-$ff_target}"

  # 已可用则跳过
  if have_cmd ffmpeg; then
    log "ffmpeg: 已存在 ($(command -v ffmpeg))"
    return 0
  fi
  if [ -x "$ff_bin" ]; then
    log "ffmpeg: 已存在 ($ff_bin)"
    return 0
  fi
  # 镜像内置路径（Dockerfile 会把静态二进制放到 /app/dependencies/ffmpeg）
  if [ -z "${FFMPEG_PATH:-}" ] && [ -x /app/dependencies/ffmpeg ]; then
    export FFMPEG_PATH=/app/dependencies/ffmpeg
    log "ffmpeg: 已存在 (/app/dependencies/ffmpeg，镜像内置)"
    return 0
  fi
  # 旧版本下载位置 (/dependencies)，兼容已下载过的环境，不必重下
  if [ -z "${FFMPEG_PATH:-}" ] && [ -x /dependencies/ffmpeg ]; then
    export FFMPEG_PATH=/dependencies/ffmpeg
    log "ffmpeg: 已存在 (/dependencies/ffmpeg，旧版下载位置)"
    return 0
  fi

  # 失败标记放在数据目录（持久化挂载），避免每次重启容器都重新下载一遍：
  # 海外源在国内经常下不完，每次启动都卡几十秒到几分钟，体验很差。
  local fail_flag="$DATA_DIR/.ffmpeg-download-failed"
  if [ -f "$fail_flag" ]; then
    warn "ffmpeg: 上次自动下载失败，跳过重试。恢复方法：删除 $fail_flag 后重启，或手动下载静态二进制放到 $ff_target"
    return 0
  fi

  log "ffmpeg: 未检测到，下载静态二进制 -> $ff_target（打包镜像时会直接 COPY 进镜像；最多等 120 秒）"
  # 依赖目录不可写（例如项目目录被只读挂载）时退回数据目录，避免直接启动失败
  if ! mkdir -p "$DEPENDENCIES_DIR" 2>/dev/null; then
    DEPENDENCIES_DIR="$DATA_DIR/dependencies"
    ff_target="$DEPENDENCIES_DIR/ffmpeg"
    warn "ffmpeg: $APP_DIR/dependencies 不可写，改存 $ff_target"
    mkdir -p "$DEPENDENCIES_DIR"
  fi

  local url="https://johnvansickle.com/ffmpeg/old-releases/ffmpeg-4.4.1-amd64-static.tar.xz"
  local ok=0 tmp
  tmp="$(mktemp -d)"
  if have_cmd curl; then
    curl -fL --connect-timeout 8 --max-time 120 --speed-time 30 --speed-limit 2048 \
      -o "$tmp/ffmpeg.tar.xz" "$url" \
      && tar -xf "$tmp/ffmpeg.tar.xz" -C "$tmp" \
      && cp "$tmp"/*/ffmpeg "$ff_target" \
      && chmod +x "$ff_target" && ok=1
  elif have_cmd wget; then
    wget -q --timeout=8 --tries=1 -O "$tmp/ffmpeg.tar.xz" "$url" \
      && tar -xf "$tmp/ffmpeg.tar.xz" -C "$tmp" \
      && cp "$tmp"/*/ffmpeg "$ff_target" \
      && chmod +x "$ff_target" && ok=1
  fi
  rm -rf "$tmp"

  if [ "$ok" = "1" ] && [ -x "$ff_target" ]; then
    export FFMPEG_PATH="$ff_target"
    log "ffmpeg: 自动安装成功 ($ff_target) —— 下次构建镜像会直接打包进镜像"
    rm -f "$fail_flag"
  else
    mkdir -p "$DATA_DIR" && : >"$fail_flag"
    warn "ffmpeg: 自动下载失败（源在国外，容器网络多半不通）。已记录标记，后续启动不再重试。"
    warn "  手动处理：把 ffmpeg 静态二进制放到 $ff_target（或设 FFMPEG_PATH 指向它）"
    warn "  （未装 ffmpeg 时音频将直接输出 MP3，不影响其余功能）"
  fi
}
