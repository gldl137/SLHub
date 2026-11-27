"""SLHub 后端全局配置。

所有路径与可调参数集中在此处管理，方便后期维护与扩展。
"""
from pathlib import Path

# 应用版本号（设置界面展示，单一真源）
APP_VERSION = "1.2"

# 项目根目录：backend 目录的上一级（/app）
BASE_DIR = Path(__file__).resolve().parent
ROOT_DIR = BASE_DIR.parent

# 数据目录与文件（放在项目根目录，不放在 backend 内）
DATA_DIR = ROOT_DIR / "data"

# data 下其他子目录
# 听写数据目录：现在只放音频（词语/单元/统计都在 database.sqlite），
# 另有试听音频与可选的 app.json 覆盖配置
DICTATION_DIR = DATA_DIR / "dictation"
# 旧目录名 data/config：升级时自动改名，避免词库与音频"消失"
_LEGACY_DATA_DIR = DATA_DIR / "config"
if _LEGACY_DATA_DIR.exists() and not DICTATION_DIR.exists():
    try:
        _LEGACY_DATA_DIR.rename(DICTATION_DIR)
    except OSError:
        pass
# 兼容旧代码里的 config.CONFIG_DIR 写法
CONFIG_DIR = DICTATION_DIR

TEMP_DIR = DATA_DIR / "Temp"          # 听写记录照片等临时文件（重置/删除听写记录时一并清除）

# 上述目录下的具体文件
APP_CONFIG_FILE = DICTATION_DIR / "app.json"      # 应用配置文件（可选，可覆盖默认值）

# 语文 / 英语 数据根（词语已入库，这里只放各单元的音频；CHINESE_JSON 仅用于旧数据迁移）
CHINESE_JSON = DICTATION_DIR / "chinese.json"
SUBJECT_DATA_DIR = {
    "chinese": DICTATION_DIR / "chinese",
    "english": DICTATION_DIR / "english",
}

# 语音试听音频目录（对外经 /audio-static/preview 提供）
PREVIEW_DIR = DICTATION_DIR / "preview"

# OCR 服务（VisionHub）地址，调用其 /ocr 接口识别图片中的文字。
# 可由 data/dictation/app.json 的 ocr.url 覆盖（跨主机部署时填容器可达地址）。
OCR_SERVICE_URL = "http://localhost:1010"

# 音频按单元分目录存放（词语数据在数据库 words 表里）
#   {SUBJECT_DATA_DIR[subject]}/{grade}/{unit}/{id}_{词语}.opus   （该单元词语语音）
# 历史版本的 {unit}/{unit}.json 会在启动时导入数据库并改名 .json.migrated 留档。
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

# TTS 语速微调（edge-tts 的 rate 参数，形如 "-10%" / "+0%"）。
# 听写场景语速略慢更清晰；注意：改这里不会自动重生成已存在的音频（文件名不含 rate），
# 需要「重新生成音频」才会按新语速产出。
TTS_RATE = "-10%"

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
# 输入配置文件加载：data/dictation/app.json 可覆盖上述默认值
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
    TTS_RATE = _tts.get("rate", TTS_RATE)

    API_PREFIX = _app_cfg.get("api_prefix", API_PREFIX)

    _ocr = _app_cfg.get("ocr") or {}
    OCR_SERVICE_URL = _ocr.get("url", OCR_SERVICE_URL)


# --------------------------------------------------------------------------- #
# 系统设置（data/settings.json，与 database.sqlite 同级）
# --------------------------------------------------------------------------- #
# 启动时会按这份定义生成/补齐占位文件：缺哪个键就补哪个默认值，已有值不覆盖。
# 值统一以字符串写入 JSON（布尔写 "true"/"false"，与设置页保存格式一致）。
SETTINGS_DEFAULTS = {
    # 听写参数
    "dictation_count": DEFAULT_DICTATION_COUNT,
    "dictation_repeat": DEFAULT_READ_TIMES,
    "dictation_random": DEFAULT_DICTATION_SETTINGS["random"],
    "chinese_interval": DEFAULT_PLAY_INTERVAL,
    "english_interval": DEFAULT_PLAY_INTERVAL,
    "chinese_random": DEFAULT_CHINESE_RANDOM,
    "english_random": DEFAULT_ENGLISH_RANDOM,
    "chinese_reveal": DEFAULT_CHINESE_REVEAL,
    "english_reveal": DEFAULT_ENGLISH_REVEAL,
    "dictation_seen_last": True,
    # 语音音色
    "chinese_voice": CHINESE_VOICE,
    "english_voice": ENGLISH_VOICE,
    # 词典 / AI / OCR 接口（留空表示用内置默认或未配置）
    "translate_url": "",
    "phonetic_url": "",
    "ai_base_url": "",
    "ai_api_key": "",
    "ai_model": "",
    "ocr_url": "",
    # 企业微信通知
    "public_url": "",
    "wecom_corp_id": "",
    "wecom_agent_id": "",
    "wecom_secret": "",
    # MQTT 每日学习播报（Home Assistant 订阅后由小爱同学朗读）
    "mqtt_enabled": False,
    "mqtt_broker": "",
    "mqtt_port": "1883",
    "mqtt_user": "",
    "mqtt_password": "",
    "mqtt_topic": "slhub/dictation/daily",
    "mqtt_report_hour": 20,
    "mqtt_report_minute": 0,
    "mqtt_last_report_date": "",
}
