"""SLHub 后端入口。

前后端同端口运行：FastAPI 同时提供 API（/api）与 Vue 构建产物（dist）。
浏览器统一访问 http://服务器IP:1985
"""
from fastapi import FastAPI
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

import config
import database
import time
import services.dictation_service as dictation_service
from utils import audio_converter

from fastapi import Request
from logutil import logger
from api import dictation, system

# 前端构建产物目录：/app/backend/static（由 vite build 输出，FastAPI 同源托管）
DIST_DIR = config.BASE_DIR / "static"
INDEX_HTML = DIST_DIR / "index.html"
ASSETS_DIR = DIST_DIR / "assets"
PUBLIC_DIR = config.BASE_DIR.parent / "frontend" / "public"

app = FastAPI(
    title="SLHub 智能学习平台",
    description="Smart Learning Hub Backend",
    version=config.APP_VERSION,
)

# 前后端同源同端口，无需跨域配置（CORS 已移除）

# 各科目数据目录（音频与 JSON 同目录存放于此）
config.DATA_DIR.mkdir(parents=True, exist_ok=True)
for _d in config.SUBJECT_DATA_DIR.values():
    _d.mkdir(parents=True, exist_ok=True)
database.init_db()

# 启动检测 ffmpeg：缺失时给出明确提示（不自动下载），TTS 将回退输出 MP3
audio_converter.ensure_ffmpeg()

# 启动时同步 TTS 音色设置：音色由 config（或 data/config/app.json）集中管理，
# 始终以代码当前值为准，确保修改 config 后即时生效（不被历史旧值覆盖）。
# 其余听写参数为用户可调设置，仅在缺失时初始化，不覆盖用户修改。
def _database_seed_settings() -> None:
    seeds = {
        "dictation_count": str(config.DEFAULT_DICTATION_COUNT),
        "chinese_interval": str(config.DEFAULT_PLAY_INTERVAL),
        "english_interval": str(config.DEFAULT_PLAY_INTERVAL),
        "dictation_random": str(config.DEFAULT_DICTATION_SETTINGS["random"]).lower(),
        "chinese_random": str(config.DEFAULT_CHINESE_RANDOM).lower(),
        "english_random": str(config.DEFAULT_ENGLISH_RANDOM).lower(),
        "chinese_reveal": str(config.DEFAULT_CHINESE_REVEAL).lower(),
        "english_reveal": str(config.DEFAULT_ENGLISH_REVEAL).lower(),
        "dictation_repeat": str(config.DEFAULT_READ_TIMES),
    }
    # TTS 音色：始终同步为 config 当前值
    database.set_setting("chinese_voice", config.CHINESE_VOICE)
    database.set_setting("english_voice", config.ENGLISH_VOICE)
    for key, val in seeds.items():
        if database.get_setting(key) is None:
            database.set_setting(key, val)

_database_seed_settings()


# 语音文件与 JSON 同目录存放：按学科分别挂载到各自数据根。
# URL 形如 /audio-static/{subject}/{grade}/{unit}/{hash}.mp3
for _subject, _root in config.SUBJECT_DATA_DIR.items():
    _root.mkdir(parents=True, exist_ok=True)
    app.mount(f"{config.AUDIO_URL_PREFIX}/{_subject}", StaticFiles(directory=_root), name=f"audio-{_subject}")

# 试听音频目录（data/config/preview）
config.PREVIEW_DIR.mkdir(parents=True, exist_ok=True)
app.mount(f"{config.AUDIO_URL_PREFIX}/preview", StaticFiles(directory=config.PREVIEW_DIR), name="audio-preview")

# 挂载 Vue 构建产物（npm run build 后生成的 static/assets）
if ASSETS_DIR.exists():
    app.mount("/assets", StaticFiles(directory=ASSETS_DIR), name="assets")

# 注册 API 路由（统一 /api 前缀，与前端同源）
app.include_router(dictation.router, prefix=config.API_PREFIX)
app.include_router(system.router, prefix=config.API_PREFIX)


@app.middleware("http")
async def log_requests(request: Request, call_next):
    """记录每个 API 请求的耗时与状态码（健康检查与静态资源忽略路径前缀）。"""
    start = time.time()
    response = await call_next(request)
    if request.url.path.startswith("/api"):
        cost = (time.time() - start) * 1000
        logger.info(
            "API %s %s -> %d (%.1fms)",
            request.method,
            request.url.path,
            response.status_code,
            cost,
        )
    return response


@app.get("/")
async def index():
    """根路径返回 Vue 页面。"""
    if INDEX_HTML.exists():
        return FileResponse(str(INDEX_HTML))
    return JSONResponse(
        status_code=200,
        content={"name": "SLHub", "message": "前端未构建，请先执行 npm run build"},
    )


@app.get("/health")
async def health():
    return {"status": "ok"}


@app.on_event("startup")
async def _startup():
    logger.info("SLHub 后端已启动，API 前缀=%s，数据目录=%s", config.API_PREFIX, config.DATA_DIR)
    # 启动即确保数据目录存在，并自动把旧格式单元文件迁移为 Y/E + 序号新格式
    try:
        dictation_service.ensure_dirs()
    except Exception as exc:
        logger.error("启动时单元迁移失败: %s", exc)


# PWA 静态资源路由：优先从构建产物 dist 读取（npm run build 后 public 会被
# 复制到 dist 根目录），不存在时回退到 frontend/public（开发期未构建场景）。
def _pwa_file(rel_path: str):
    dist_file = DIST_DIR / rel_path
    if dist_file.exists():
        return dist_file
    pub_file = PUBLIC_DIR / rel_path
    if pub_file.exists():
        return pub_file
    return None


@app.get("/manifest.webmanifest")
async def pwa_manifest():
    f = _pwa_file("manifest.webmanifest")
    if not f:
        return JSONResponse(status_code=404, content={"detail": "Not Found"})
    return FileResponse(str(f), media_type="application/manifest+json")


@app.get("/sw.js")
async def pwa_sw():
    f = _pwa_file("sw.js")
    if not f:
        return JSONResponse(status_code=404, content={"detail": "Not Found"})
    return FileResponse(str(f), media_type="application/javascript")


@app.get("/icons/{file_path:path}")
async def pwa_icons(file_path: str):
    f = _pwa_file(f"icons/{file_path}")
    if not f:
        return JSONResponse(status_code=404, content={"detail": "Not Found"})
    return FileResponse(str(f))


@app.get("/{full_path:path}")
async def spa_fallback(full_path: str):
    """SPA 前端路由回退：非 API / 非文档 / 非静态资源时返回 index.html。"""
    if full_path.startswith("api") or full_path in ("docs", "openapi.json", "redoc"):
        return JSONResponse(status_code=404, content={"detail": "Not Found"})
    if INDEX_HTML.exists():
        return FileResponse(str(INDEX_HTML))
    return JSONResponse(status_code=404, content={"detail": "Not Found"})
