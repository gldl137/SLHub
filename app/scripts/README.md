# SLHub 运行脚本 (scripts/)

用于 unraid / 容器环境（前端 Node + 后端 Python）启动本项目。脚本为 bash，请在 Linux/unraid shell 运行。脚本结构参考 EmbyNotifyHub 项目。

## 四个脚本

| 脚本 | 作用 |
|------|------|
| `common.sh`         | 公共函数库（路径、端口、依赖目录、Python 探测、依赖检查），被其余脚本引用 |
| `build-frontend.sh` | 构建前端，输出到 `backend/static` |
| `start-backend.sh`  | 启动后端 Uvicorn（:1985），自动安装依赖，托管前端 + API |
| `start-frontend.sh` | 启动前端 Vite 开发服务器（:5173），自动 `npm install`，代理 `/api /audio-static` 到 1985 |

## 依赖自动安装

- **前端**：`start-frontend.sh` / `build-frontend.sh` 检测 `frontend/node_modules` 不存在时自动 `npm install`。
- **后端**：`start-backend.sh` 检测 `fastapi` 不可导入时自动安装到**应用专属目录** `PIP_TARGET_DIR`（不污染系统 site-packages）：
  - **本地测试**（项目不在 `/app`，如 `SLHub/app`）：`backend/pip-packages`（可见目录，不污染本机 Python）。
  - **构建镜像后运行**（项目在 `/app`）：`/app/pip-packages`。
  - 可用环境变量 `PIP_TARGET_DIR` 覆盖；设为 `""` 则退回 pip 默认系统路径。
  - 容器内可把 `/app/pip-packages` 映射到宿主机做依赖持久化（重启不重装）。

## 使用

```bash
cd /path/to/SLHub/app

# 生产模式 (单端口 1985) —— 依赖首次会自动安装
bash scripts/build-frontend.sh
bash scripts/start-backend.sh            # 前台; 加 -d 后台运行

# 或开发模式 (前端热更新, 访问 5173)
bash scripts/start-backend.sh -d        # 后端后台 (依赖自动装)
bash scripts/start-frontend.sh          # 前端前台 (依赖自动装), 访问 5173
```

## 环境变量

- `BACKEND_PORT` 默认 1985（后端）
- `FRONTEND_PORT` 默认 5173（前端开发服务器）
- `DATA_DIR` 默认 `app/data`（配置/数据库）
- `PIP_TARGET_DIR` 本地默认 `backend/pip-packages`，容器内默认 `/app/pip-packages`（均可 `-v` 映射持久化）
- `PIP_INDEX_URL` 默认清华源 `https://pypi.tuna.tsinghua.edu.cn/simple`

## 访问地址

- 生产：http://localhost:1985 （前端由后端托管 `backend/static`）
- 开发：http://localhost:5173 （API 经 Vite 代理到 1985）
- API 文档：http://localhost:1985/docs
