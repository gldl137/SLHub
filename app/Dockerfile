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
RUN pip install --target=/app/pip-packages -r /app/requirements.txt \
    && rm -rf /root/.cache/pip

# 复制宿主机预解压的 ffmpeg 静态二进制 (构建时不再联网下载, slim 镜像无 xz 故在宿主机解压)
# 二进制由宿主机解压到 ./dependencies/ffmpeg-master-latest-linux64-lgpl/bin/ffmpeg
# 放在 COPY backend 之前：改后端代码不会让此层失效。
COPY dependencies/ffmpeg-master-latest-linux64-lgpl/bin/ffmpeg /app/dependencies/ffmpeg
RUN chmod +x /app/dependencies/ffmpeg

# 复制后端应用代码（含已预构建的前端静态文件 backend/static）
COPY backend /app/backend

# 镜像内启动脚本 (仅运行必需)
#   - 将构建时安装的依赖目录加入 PYTHONPATH
#   - 将 ffmpeg 目录加入 PATH
#   - 启动 uvicorn (端口/数据目录等由环境变量控制)
RUN printf '%s\n' \
    '#!/bin/bash' \
    'set -e' \
    'export PYTHONPATH=/app/pip-packages:${PYTHONPATH:-}' \
    'export PATH=/app/dependencies:${PATH:-}' \
    'export FFMPEG_PATH=/app/dependencies/ffmpeg' \
    'cd /app/backend' \
    'exec python3 -m uvicorn main:app --host 0.0.0.0 --port "${PORT:-1985}"' \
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
