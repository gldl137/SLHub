# SLHub · 智能学习平台

面向家庭 / 班级的语文、英语听写工具：词库听写、语音朗读、拍照批改、企业微信通知一体化。

## 功能

- 语文 / 英语词库听写，逐词播放（Edge-TTS 语音，自动转 Opus 减小体积）
- 听写记录拍照留存，教师 / 家长在线批改（✔ / ✗），并跨设备同步学习进度
- 企业微信推送听写任务与记录，支持在微信内直接查看 / 批改
- 单元管理、词语管理、AI 释义 / 音标补全，OCR 识别听写照片自动提取词语

## 技术栈

| 层 | 技术 |
|----|------|
| 后端 | Python 3.12 + FastAPI + SQLite |
| 前端 | Vue 3 + Vite + Element Plus（构建产物由后端同源托管） |
| 音频 | edge-tts + ffmpeg（转 Opus） |
| OCR | 外部 VisionHub 服务（HTTP `/ocr`，见 `调用 VisionHub.md`） |

## 目录结构

```
SLHub/
├── app/
│   ├── backend/          # FastAPI 后端（main.py 入口，端口 1985）
│   │   ├── api/          # 路由（听写 / 系统设置）
│   │   ├── modules/      # 业务模块（听写、批改、翻译、TTS）
│   │   ├── services/     # 服务（OCR、企业微信、听写服务、照片存储）
│   │   ├── utils/        # 音频转码等
│   │   ├── static/       # 前端构建产物（build-frontend.sh 生成，不入库）
│   │   └── requirements.txt
│   ├── frontend/         # Vue 3 前端源码
│   ├── scripts/          # 运行 / 构建脚本（unraid / Linux）
│   ├── data/             # 运行时数据（词库、听写记录、数据库，不入库）
│   └── Dockerfile
├── docker-compose.yml
└── README-DOCKER.md      # Docker 部署详细说明
```

## 快速开始（Docker）

```bash
docker compose up -d          # 拉取已发布镜像运行
# 浏览器访问 http://<宿主机IP>:1985
```

本地构建镜像请先构建前端产物，再指定 `build` 方式，详见 [README-DOCKER.md](./README-DOCKER.md)。

## 本地开发

```bash
cd app

# 生产模式（单端口 1985，前端产物由后端托管）
bash scripts/build-frontend.sh
bash scripts/start-backend.sh

# 开发模式（前端 Vite 热更新 5173，代理 /api 到后端 1985）
bash scripts/start-backend.sh -d
bash scripts/start-frontend.sh
```

依赖：后端首次启动自动安装到应用专属目录；前端自动 `npm install`；ffmpeg 缺失时自动下载静态二进制。

## 数据目录说明（重要）

`app/data/` 为**运行时数据目录**，包含数据库、API 密钥、听写照片与日志，已加入 `.gitignore`，**不会提交到仓库**：

| 路径 | 内容 |
|------|------|
| `app/data/config/` | 词库 JSON 与语音（按科目 / 年级 / 单元存放） |
| `app/data/Temp/` | 听写记录照片 |
| `app/data/database.sqlite` | 设置（含加密后的 API Key）与听写统计 |
| `app/data/logs/` | 运行日志 |

克隆仓库后首次启动会自动创建该目录及数据库表结构；词库与听写记录由使用者自行导入 / 生成。

## 环境变量

| 变量 | 默认值 | 说明 |
|------|--------|------|
| `PORT` | 1985 | 后端服务端口 |
| `DATA_DIR` | `app/data` | 数据目录 |
| `SLHUB_SECRET_KEY` | 自动派生 | 加密敏感设置（如 AI API Key）的 Fernet 密钥 |
| `BACKEND_PORT` / `FRONTEND_PORT` | 1985 / 5173 | 运行脚本端口 |
| `VITE_API_BASE` / `BACKEND_HOST` | `http://localhost:1985` | 前端开发服务器代理目标 |
