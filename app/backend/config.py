"""SLHub 后端全局配置。

所有路径与可调参数集中在此处管理，方便后期维护与扩展。
"""
from pathlib import Path

# 应用版本号（设置界面展示，单一真源）
APP_VERSION = "1.0.1"

# 项目根目录：backend 目录的上一级（/app）
BASE_DIR = Path(__file__).resolve().parent
ROOT_DIR = BASE_DIR.parent

# 数据目录与文件（放在项目根目录，不放在 backend 内）
DATA_DIR = ROOT_DIR / "data"

# data 下其他子目录
CONFIG_DIR = DATA_DIR / "config"      # 配置 / 数据目录（词库、音频、试听均在此）
TEMP_DIR = DATA_DIR / "Temp"          # 听写记录照片等临时文件（重置/删除听写记录时一并清除）

# 上述目录下的具体文件
APP_CONFIG_FILE = CONFIG_DIR / "app.json"      # 应用配置文件（可选，可覆盖默认值）

# 语文 / 英语 词库（作为配置数据，统一放在 config 目录下）
CHINESE_JSON = CONFIG_DIR / "chinese.json"
SUBJECT_DATA_DIR = {
    "chinese": CONFIG_DIR / "chinese",
    "english": CONFIG_DIR / "english",
}

# 语音试听音频目录（也属于配置目录的一部分，对外经 /audio-static/preview 提供）
PREVIEW_DIR = CONFIG_DIR / "preview"

# OCR 服务（VisionHub）地址，调用其 /ocr 接口识别图片中的文字。
# 可由 data/config/app.json 的 ocr.url 覆盖（跨主机部署时填容器可达地址）。
OCR_SERVICE_URL = "http://localhost:1010"

# 音频与单元 JSON 同目录存放：每个单元一个目录
#   {SUBJECT_DATA_DIR[subject]}/{grade}/{unit}/{unit}.json   （词语数据）
#   {SUBJECT_DATA_DIR[subject]}/{grade}/{unit}/{hash}.mp3    （该单元词语语音）
# 因此音频根目录即各 subject 的数据根目录。
#
# 对外静态访问前缀为 /audio-static，按 subject 分别挂载到对应数据根，
# URL 形如：/audio-static/{subject}/{grade}/{unit}/{hash}.mp3
AUDIO_URL_PREFIX = "/audio-static"

# 服务配置
HOST = "0.0.0.0"
PORT = 1985

# 前端默认请求基础路径（可由环境变量覆盖，预留扩展）
API_PREFIX = "/api"

# 听写默认参数（不写死在业务代码中）；count=0 表示播放全部词语
DEFAULT_DICTATION_COUNT = 0
DEFAULT_PLAY_INTERVAL = 6
DEFAULT_READ_TIMES = 1

# 听写默认设置（设置页读写的基础值）
DEFAULT_DICTATION_SETTINGS = {
    "count": DEFAULT_DICTATION_COUNT,
    "interval": DEFAULT_PLAY_INTERVAL,
    "random": True,
    "repeat": DEFAULT_READ_TIMES,
}
# 语文 / 英语各自的「默认随机播放」开关（设置页可分别配置）
DEFAULT_CHINESE_RANDOM = True
DEFAULT_ENGLISH_RANDOM = True
# 语文 / 英语各自的「默认显示词语」开关（设置页可分别配置，默认隐藏）
DEFAULT_CHINESE_REVEAL = False
DEFAULT_ENGLISH_REVEAL = False

# 默认 TTS 语音（edge-tts voice）
CHINESE_VOICE = "zh-CN-XiaoxiaoNeural"
ENGLISH_VOICE = "en-GB-SoniaNeural"

# 年级 / 单元 显示名映射（集中管理，避免散落到业务代码）
GRADE_NAMES = {
    "grade1": "一年级上册",
    "grade2": "一年级下册",
}
UNIT_NAMES = {
    "unit1": "第一单元",
    "unit2": "第二单元",
    "unit3": "第三单元",
}


# --------------------------------------------------------------------------- #
# 输入配置文件加载：data/config/app.json 可覆盖上述默认值
# --------------------------------------------------------------------------- #
def _load_app_config() -> dict:
    """读取输入配置文件，缺失或格式错误时返回空字典（沿用默认值）。"""
    import json

    if not APP_CONFIG_FILE.exists():
        return {}
    try:
        return json.loads(APP_CONFIG_FILE.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return {}


_app_cfg = _load_app_config()

if _app_cfg:
    _srv = _app_cfg.get("server") or {}
    HOST = _srv.get("host", HOST)
    PORT = int(_srv.get("port", PORT))

    _dic = _app_cfg.get("dictation") or {}
    DEFAULT_DICTATION_COUNT = int(_dic.get("count", DEFAULT_DICTATION_COUNT))
    DEFAULT_PLAY_INTERVAL = int(_dic.get("interval", DEFAULT_PLAY_INTERVAL))
    DEFAULT_READ_TIMES = int(_dic.get("repeat", DEFAULT_READ_TIMES))
    _random = _dic.get("random", None)
    if _random is not None:
        DEFAULT_DICTATION_SETTINGS["random"] = bool(_random)
    _cr = _dic.get("chinese_random", None)
    if _cr is not None:
        DEFAULT_CHINESE_RANDOM = bool(_cr)
    _er = _dic.get("english_random", None)
    if _er is not None:
        DEFAULT_ENGLISH_RANDOM = bool(_er)
    _csh = _dic.get("chinese_reveal", None)
    if _csh is not None:
        DEFAULT_CHINESE_REVEAL = bool(_csh)
    _esh = _dic.get("english_reveal", None)
    if _esh is not None:
        DEFAULT_ENGLISH_REVEAL = bool(_esh)
    DEFAULT_DICTATION_SETTINGS["count"] = DEFAULT_DICTATION_COUNT
    DEFAULT_DICTATION_SETTINGS["interval"] = DEFAULT_PLAY_INTERVAL
    DEFAULT_DICTATION_SETTINGS["repeat"] = DEFAULT_READ_TIMES

    _tts = _app_cfg.get("tts") or {}
    CHINESE_VOICE = _tts.get("chinese_voice", CHINESE_VOICE)
    ENGLISH_VOICE = _tts.get("english_voice", ENGLISH_VOICE)

    API_PREFIX = _app_cfg.get("api_prefix", API_PREFIX)

    _ocr = _app_cfg.get("ocr") or {}
    OCR_SERVICE_URL = _ocr.get("url", OCR_SERVICE_URL)
