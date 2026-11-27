# SLHub

智能学习平台：语文/英语听写、自动批改、企业微信通知一体化。

## 功能
- 语文/英语词库听写，逐词播放（Edge-TTS 语音）
- 听写记录拍照留存，教师/家长在线批改（✔/✗）
- 企业微信推送听写任务与记录，支持微信内直接查看/批改
- 音频自动转 Opus，体积小、加载快

## 快速开始

```bash
docker run -d \
  --name python-cs \
  -p 1985:1985 \
  -v /your/path/data:/app/data \
  gldl137/slhub:1.2
```

浏览器访问 `http://<宿主机IP>:1985`。

或使用 docker-compose：

```bash
docker compose up -d
```

## 说明
- 前端已构建进镜像，与后端同源托管于 `1985`，无需额外前端容器
- `/app/data` 必须挂载，保存词库与听写记录
- ffmpeg 已内置镜像（`/app/dependencies/ffmpeg`），音频自动转码为 Opus
- 企业微信通知的 `public_url` 填 `https://<你的域名>:1985`

## 自己构建镜像时 ffmpeg 怎么来
缺 ffmpeg 时启动脚本会自动下载到 **`app/dependencies/ffmpeg`**（源码/测试运行模式下就是宿主机上这个文件）：

```bash
cd app
bash scripts/start-backend.sh    # 首次启动自动下载到 app/dependencies/ffmpeg
```

之后构建镜像时 `Dockerfile` 直接 `COPY dependencies/ffmpeg /app/dependencies/ffmpeg`，
镜像自带 ffmpeg，启动不再联网下载。若该文件不存在，`docker build` 会直接报错提醒。
（`dependencies/` 已被 `.gitignore` 忽略，换机器构建时记得先跑一次上面的启动脚本，或手动放入二进制。）

## 数据持久化
| 挂载路径 | 说明 |
|----------|------|
| `/app/data` | 词库、听写记录、系统配置（必挂） |
