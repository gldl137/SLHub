# ============================== SLHub 运行镜像 ==============================
# 说明：
#   - 前端编译产物已预构建到 backend/static（构建前先跑 build-frontend.sh），镜像内不再编译前端。
#   - data 为运行时宿主机挂载目录，禁止 COPY 进镜像。
#   - 后端 Python 依赖在构建时打包进镜像 /app/pip-packages (PIP_TARGET_DIR)，不污染系统 site-packages。
#   - ffmpeg 采用官方静态二进制下载进镜像（Debian 默认 apt 源无 ffmpeg 候选包，故不走 apt）。
# =============================================================================
FROM python:3.12-slim-bookworm

# 使用国内 apt 镜像源
RUN sed -i 's/deb.debian.org/mirrors.aliyun.com/g' /etc/apt/sources.list.d/debian.sources && \
    sed -i 's/security.debian.org/mirrors.aliyun.com/g' /etc/apt/sources.list.d/debian.sources

# 安装系统依赖 (curl 用于下载 ffmpeg 静态包)
RUN apt-get update && apt-get install -y --no-install-recommends \
    curl \
    && rm -rf /var/lib/apt/lists/*

# 使用国内 pip 镜像源
RUN pip config set global.index-url https://mirrors.aliyun.com/pypi/simple/

WORKDIR /app

# 创建依赖目录 (构建时装依赖进去, 运行时由 appuser 读取)
RUN mkdir -p /app/pip-packages /app/dependencies

# 复制依赖清单并【在构建时安装依赖进镜像】
COPY backend/requirements.txt /app/requirements.txt
# 末尾同时记录 requirements 指纹：运行时启动脚本比对它决定要不要重装
#（一致则秒起，不再每次重启都跑一遍 pip）
RUN pip install --target=/app/pip-packages -r /app/requirements.txt \
    && rm -rf /root/.cache/pip \
    && sha256sum /app/requirements.txt | cut -d' ' -f1 > /app/pip-packages/.requirements.hash

# 复制宿主机已下载的 ffmpeg 静态二进制 (构建时不再联网下载)
# 统一入口: app/dependencies/ffmpeg —— 与 scripts/common.sh 的自动下载路径完全一致,
# 即「本地测一次自动下载 -> 打包直接带走」, 无需手工解压。文件不存在时构建会直接报错。
# 放在 COPY backend 之前：改后端代码不会让此层失效。
COPY dependencies/ffmpeg /app/dependencies/ffmpeg
RUN chmod +x /app/dependencies/ffmpeg

# 复制后端应用代码（含已预构建的前端静态文件 backend/static）
COPY backend /app/backend

# 镜像内启动脚本 (仅运行必需)
#   - 将构建时安装的依赖目录加入 PYTHONPATH
#   - 将 ffmpeg 目录加入 PATH
#   - 每次启动按 requirements.txt 同步依赖（安装缺失 / 升级不满足版本下界的包，
#     例如 edge-tts 需要 >=7.3.0 才能避开微软 403），改动依赖后重启容器即生效，无需重建镜像
#   - 启动 uvicorn (端口/数据目录等由环境变量控制)
# 环境变量:
#   SKIP_PIP_SYNC=1   跳过启动时的依赖同步（离线环境可设，加快启动）
RUN printf '%s\n' \
    '#!/bin/bash' \
    'set -e' \
    '# 与后端 Python 日志同款格式：级别左对齐 9 列 + [SLHub] + 毫秒时间 + 来源脚本' \
    'logline() { printf "%-9s[SLHub] %s [-] start.sh - %s\n" "$1:" "$(date "+%Y-%m-%d %H:%M:%S,%3N")" "$2"; }' \
    'export PYTHONPATH=/app/pip-packages:${PYTHONPATH:-}' \
    'export PATH=/app/dependencies:${PATH:-}' \
    'export FFMPEG_PATH=/app/dependencies/ffmpeg' \
    'export PIP_ROOT_USER_ACTION=ignore' \
    'REQ=/app/backend/requirements.txt' \
    'STAMP=/app/pip-packages/.requirements.hash' \
    'CUR=""' \
    'if [ -f "$REQ" ] && command -v sha256sum >/dev/null 2>&1; then' \
    '  CUR="$(sha256sum "$REQ" | cut -d" " -f1)"' \
    'fi' \
    'if [ "${SKIP_PIP_SYNC:-0}" != "1" ] && { [ -z "$CUR" ] || [ "$(cat "$STAMP" 2>/dev/null)" != "$CUR" ]; }; then' \
    '  logline INFO "依赖与 requirements.txt 不一致，同步中 ..."' \
    '  if pip install --target /app/pip-packages -r "$REQ" \' \
    '      --upgrade --upgrade-strategy only-if-needed --disable-pip-version-check \' \
    '      --timeout 20 --retries 1 -q; then' \
    '    if [ -n "$CUR" ]; then echo "$CUR" > "$STAMP"; fi' \
    '    logline INFO "依赖同步完成"' \
    '  else' \
    '    logline WARNING "依赖同步失败（无外网或源不可用），继续使用已安装依赖启动"' \
    '  fi' \
    'fi' \
    'if [ "${FORCE_UPGRADE_EDGE_TTS:-0}" = "1" ]; then' \
    '  logline INFO "强制把 edge-tts 升级到最新版 ..."' \
    '  pip install --target /app/pip-packages --upgrade edge-tts \' \
    '      --disable-pip-version-check --timeout 20 --retries 1 -q \' \
    '    || logline WARNING "edge-tts 升级失败（无外网或源不可用）"' \
    'fi' \
    'cd /app/backend' \
    'ACC=""' \
    '# 每个请求一行 access log 会把日志刷屏，默认关闭；排障时设 UVICORN_ACCESS_LOG=1' \
    'if [ "${UVICORN_ACCESS_LOG:-0}" != "1" ]; then ACC="--no-access-log"; fi' \
    'exec python3 -m uvicorn main:app --host 0.0.0.0 --port "${PORT:-1985}" $ACC' \
    > /app/start.sh && chmod +x /app/start.sh

# 创建数据目录（运行时挂载点，不随镜像打包；容器以 root 运行，无需 chown）
RUN mkdir -p /app/data

# 环境变量
ENV DATA_DIR=/app/data
ENV PORT=1985

# 暴露端口
EXPOSE 1985

# 健康检查
HEALTHCHECK --interval=30s --timeout=10s --start-period=60s --retries=3 \
    CMD curl -f http://localhost:1985/health || exit 1

# 启动：依赖已在镜像内 (/app/pip-packages)，直接设置 PYTHONPATH 跑 uvicorn
CMD ["bash", "/app/start.sh"]
