#!/bin/bash
#clearLog=true
#noParity=true
#argumentDescription=请输入要构建推送的版本号
#argumentDefault=1.2

# ====================== 配置部分 ======================
HUB_USER="gldl137"
APP_DIR="/mnt/disk1/Python/SLHub/app"   # 项目根目录(含 Dockerfile)
IMAGE_NAME="slhub"
VERSION="${1:-1.2}"                              # 版本号: 插件参数优先, 缺省用默认

# ====================== 校验 ======================
echo "[$(date +"%Y-%m-%d %H:%M:%S")] === 构建推送开始: 版本 $VERSION ==="
echo "[$(date +"%Y-%m-%d %H:%M:%S")] 项目目录: $APP_DIR"

if [ ! -d "$APP_DIR" ]; then
    echo "[$(date +"%Y-%m-%d %H:%M:%S")] [ERROR] 项目目录不存在: $APP_DIR，退出"
    exit 1
fi
if [ ! -f "$APP_DIR/Dockerfile" ]; then
    echo "[$(date +"%Y-%m-%d %H:%M:%S")] [ERROR] $APP_DIR/Dockerfile 不存在，退出"
    exit 1
fi

# 检查是否已登录 DockerHub
if [ ! -f "/root/.docker/config.json" ]; then
    echo "[$(date +"%Y-%m-%d %H:%M:%S")] [ERROR] 尚未登录 DockerHub，请先运行 docker login，退出"
    exit 1
fi

# 检查前端产物 (构建镜像前需先 build-frontend.sh)：缺失直接失败，
# 避免「无前端页面」的镜像被推上 DockerHub（历史上出现过只推了后端的情况）
if [ ! -f "$APP_DIR/backend/static/index.html" ]; then
    echo "[$(date +"%Y-%m-%d %H:%M:%S")] [ERROR] 前端产物 backend/static/index.html 不存在，退出"
    echo "[$(date +"%Y-%m-%d %H:%M:%S")] [ERROR] 请先在本机执行: bash scripts/build-frontend.sh（或 app/frontend 内 npm run build）"
    exit 1
fi

# 检查 ffmpeg 依赖 (Dockerfile 会 COPY dependencies/ffmpeg 进镜像, 缺了构建必然失败)
if [ ! -f "$APP_DIR/dependencies/ffmpeg" ]; then
    echo "[$(date +"%Y-%m-%d %H:%M:%S")] [ERROR] $APP_DIR/dependencies/ffmpeg 不存在，镜像无法内置 ffmpeg"
    echo "[$(date +"%Y-%m-%d %H:%M:%S")] [ERROR] 先执行 bash scripts/start-backend.sh 让它自动下载，或手动放入该二进制后重试"
    exit 1
fi

# ====================== 执行 ======================
cd "$APP_DIR" || { echo "[ERROR] 无法进入 $APP_DIR"; exit 1; }

echo "[$(date +"%Y-%m-%d %H:%M:%S")] 【1】docker build -> $HUB_USER/$IMAGE_NAME:$VERSION (+latest)"
# 同一镜像同时打版本号与 latest 两个标签
docker build -t "$HUB_USER/$IMAGE_NAME:$VERSION" -t "$HUB_USER/$IMAGE_NAME:latest" . || { echo "[ERROR] 构建失败"; exit 1; }

echo "[$(date +"%Y-%m-%d %H:%M:%S")] 【2】docker push -> $HUB_USER/$IMAGE_NAME:$VERSION"
docker push "$HUB_USER/$IMAGE_NAME:$VERSION" || { echo "[ERROR] 推送失败"; exit 1; }

echo "[$(date +"%Y-%m-%d %H:%M:%S")] 【3】docker push -> $HUB_USER/$IMAGE_NAME:latest"
docker push "$HUB_USER/$IMAGE_NAME:latest" || { echo "[ERROR] 推送 latest 失败"; exit 1; }

echo ""
echo "[$(date +"%Y-%m-%d %H:%M:%S")] ✅ 完成: $HUB_USER/$IMAGE_NAME:$VERSION + $HUB_USER/$IMAGE_NAME:latest"
docker images "$HUB_USER/$IMAGE_NAME"
