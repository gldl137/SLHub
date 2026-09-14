"""系统接口：默认配置查询与保存、音频缓存清理。

设置优先从数据库读取，回退 config 内存默认值。
"""
from __future__ import annotations

import os
from pathlib import Path

from fastapi import APIRouter
from pydantic import BaseModel

import config
import database
import modules.translate as translator
import services.wecom_notify as wecom_notify

router = APIRouter(tags=["系统"])


@router.get("/version")
def get_version():
    """返回应用版本号（设置界面展示用）。"""
    return {"version": config.APP_VERSION}


def _setting_str(key: str, fallback: str) -> str:
    v = database.get_setting(key)
    return v if v is not None and v != "" else fallback


def _bool(key: str, fallback: bool) -> bool:
    v = database.get_setting(key)
    if v is None or v == "":
        return fallback
    return str(v).strip().lower() in ("1", "true", "yes", "on")


def _mask_secret(value: str) -> str:
    """对敏感字段做掩码，仅保留前 4 与后 4 位，中间以 **** 替代。

    空字符串原样返回；长度 <= 8 时整体替换为 ****。
    """
    if not value:
        return value
    if len(value) <= 8:
        return "****"
    return value[:4] + "****" + value[-4:]


@router.get("/system/settings")
async def get_default_settings():
    """获取系统默认设置（数据库优先，回退 config 默认值）。

    API Key 返回掩码后的结果，避免明文泄露到前端/浏览器。
    """
    ai_key = database.get_secret("ai_api_key") or ""
    return {
        "default_count": int(_setting_str("dictation_count", str(config.DEFAULT_DICTATION_COUNT))),
        "chinese_interval": int(_setting_str("chinese_interval", str(config.DEFAULT_PLAY_INTERVAL))),
        "english_interval": int(_setting_str("english_interval", str(config.DEFAULT_PLAY_INTERVAL))),
        "default_read_times": int(_setting_str("dictation_repeat", str(config.DEFAULT_READ_TIMES))),
        "chinese_random": _bool(
            "chinese_random",
            _bool("dictation_random", config.DEFAULT_CHINESE_RANDOM),
        ),
        "english_random": _bool(
            "english_random",
            _bool("dictation_random", config.DEFAULT_ENGLISH_RANDOM),
        ),
        "chinese_reveal": _bool("chinese_reveal", config.DEFAULT_CHINESE_REVEAL),
        "english_reveal": _bool("english_reveal", config.DEFAULT_ENGLISH_REVEAL),
        "chinese_voice": _setting_str("chinese_voice", config.CHINESE_VOICE),
        "english_voice": _setting_str("english_voice", config.ENGLISH_VOICE),
        "translate_url": _setting_str(
            "translate_url",
            "https://dict.youdao.com/suggest?q={word}&num=1&doctype=json",
        ),
        "phonetic_url": _setting_str(
            "phonetic_url",
            "https://api.dictionaryapi.dev/api/v2/entries/en/{word}",
        ),
        "ai_base_url": _setting_str(
            "ai_base_url",
            "https://api.openai.com/v1",
        ),
        "ai_api_key": _mask_secret(ai_key),
        "ai_model": _setting_str(
            "ai_model",
            "gpt-4o-mini",
        ),
        "ocr_url": _setting_str(
            "ocr_url",
            str(config.OCR_SERVICE_URL),
        ),
        "public_url": _setting_str("public_url", ""),
        "wecom_corp_id": _setting_str("wecom_corp_id", ""),
        "wecom_agent_id": _setting_str("wecom_agent_id", ""),
        "wecom_secret": database.get_secret("wecom_secret") or "",
    }


class TestAiRequest(BaseModel):
    """AI 连接测试：可传入临时配置（未保存也可测试），全部可选。"""
    ai_base_url: str | None = None
    ai_api_key: str | None = None
    ai_model: str | None = None


@router.post("/system/test-ai")
async def test_ai(req: TestAiRequest):
    """测试 AI 服务连接是否可用（不依赖已保存配置，可临时传入）。"""
    result = translator.test_ai_connection(
        base_url=req.ai_base_url if req.ai_base_url != "" else None,
        api_key=req.ai_api_key if req.ai_api_key != "" else None,
        model=req.ai_model if req.ai_model != "" else None,
    )
    return result


class TestWecomRequest(BaseModel):
    """企业微信连接测试：可传入临时配置（未保存也可测试），全部可选。"""
    wecom_corp_id: str | None = None
    wecom_agent_id: str | None = None
    wecom_secret: str | None = None


@router.post("/system/test-wecom")
async def test_wecom(req: TestWecomRequest):
    """测试企业微信配置是否可用：向 @all 发送一条测试文本消息（不依赖已保存配置，可临时传入）。"""
    return wecom_notify.test_wecom_connection(
        corp_id=req.wecom_corp_id if req.wecom_corp_id != "" else None,
        agent_id=req.wecom_agent_id if req.wecom_agent_id != "" else None,
        secret=req.wecom_secret if req.wecom_secret != "" else None,
    )


class SaveSettingsRequest(BaseModel):
    """保存系统设置（仅传需要修改的字段）。"""
    dictation_count: int | None = None
    chinese_interval: int | None = None
    english_interval: int | None = None
    dictation_repeat: int | None = None
    chinese_random: bool | None = None
    english_random: bool | None = None
    chinese_reveal: bool | None = None
    english_reveal: bool | None = None
    chinese_voice: str | None = None
    english_voice: str | None = None
    translate_url: str | None = None
    phonetic_url: str | None = None
    ai_base_url: str | None = None
    ai_api_key: str | None = None
    ai_model: str | None = None
    ocr_url: str | None = None
    # 企业微信应用通知配置
    public_url: str | None = None
    wecom_corp_id: str | None = None
    wecom_agent_id: str | None = None
    wecom_secret: str | None = None


@router.post("/system/settings")
async def save_default_settings(req: SaveSettingsRequest):
    """保存系统默认设置到数据库。"""
    payload = req.dict()
    mapping = {
        "dictation_count": "dictation_count",
        "chinese_interval": "chinese_interval",
        "english_interval": "english_interval",
        "dictation_repeat": "dictation_repeat",
        "chinese_random": "chinese_random",
        "english_random": "english_random",
        "chinese_reveal": "chinese_reveal",
        "english_reveal": "english_reveal",
        "chinese_voice": "chinese_voice",
        "english_voice": "english_voice",
        "translate_url": "translate_url",
        "phonetic_url": "phonetic_url",
        "ai_base_url": "ai_base_url",
        "ai_api_key": "ai_api_key",
        "ai_model": "ai_model",
        "ocr_url": "ocr_url",
        "public_url": "public_url",
        "wecom_corp_id": "wecom_corp_id",
        "wecom_agent_id": "wecom_agent_id",
        "wecom_secret": "wecom_secret",
    }
    for field, key in mapping.items():
        val = payload.get(field)
        if val is None:
            continue
        if key in ("ai_api_key", "wecom_secret"):
            # 敏感字段：若前端传回的是掩码（未改 key），则保留库中已有值，不覆盖
            if "****" in str(val):
                continue
            if str(val).strip() == "":
                # 清空 key：删除敏感记录
                database.set_setting(key, "")
                continue
            database.set_secret(key, str(val))
        else:
            database.set_setting(
                key, str(val).lower() if isinstance(val, bool) else str(val)
            )
    return {"status": "ok"}


class PreviewVoiceRequest(BaseModel):
    """试听指定音色。"""
    voice: str
    text: str | None = None


@router.post("/system/preview-voice")
async def preview_voice(req: PreviewVoiceRequest):
    """使用指定音色生成一段试听音频，返回可播放 URL。"""
    import modules.tts as tts_module
    from pathlib import Path as _Path

    text = req.text or "你好，这是语音试听示例。"
    if req.voice.startswith("en-"):
        text = req.text or "Hello, this is a voice preview."
    # 试听音频写入 data/config/preview 目录（URL 经 /audio-static/preview 提供）
    config.PREVIEW_DIR.mkdir(parents=True, exist_ok=True)
    # 用稳定哈希（hashlib）而非内置 hash()，避免进程重启导致文件名变化、遗留孤儿文件
    import hashlib
    token = hashlib.md5((req.voice + "|" + text).encode("utf-8")).hexdigest()[:12]
    out_path = config.PREVIEW_DIR / f"preview_{token}{tts_module.AUDIO_EXT}"
    # 使用转换层：有 ffmpeg 时输出 Opus，否则回退 MP3
    ok = await tts_module.generate_audio_opus(text, req.voice, out_path)
    if not ok:
        return {"status": "fail", "url": ""}
    url = f"{config.AUDIO_URL_PREFIX}/preview/{out_path.name}"
    return {"status": "ok", "url": url}


@router.get("/system/audio-cache")
async def audio_cache_info():
    """返回本地音频缓存的数量与总大小（字节）。

    音频现与单元 JSON 同目录存放（各 subject 数据根下），需遍历统计。
    """
    count = 0
    size = 0
    for root in config.SUBJECT_DATA_DIR.values():
        if root.exists() and root.is_dir():
            for pat in ("*.opus", "*.mp3"):
                for f in root.rglob(pat):
                    if f.is_file():
                        try:
                            count += 1
                            size += f.stat().st_size
                        except OSError:
                            pass
    return {"status": "ok", "count": count, "size": size}


@router.post("/system/clean-audio")
async def clean_audio_cache():
    """清理本地已转换的音频缓存文件（递归删除各单元目录下的 .opus / .mp3）。

    仅删除缓存文件，不影响词语数据（JSON）；下次听写会自动重新生成。
    """
    deleted = 0
    for root in config.SUBJECT_DATA_DIR.values():
        if root.exists() and root.is_dir():
            for pat in ("*.opus", "*.mp3"):
                for f in root.rglob(pat):
                    if f.is_file():
                        try:
                            f.unlink()
                            deleted += 1
                        except OSError:
                            pass
    # 清理后统计剩余缓存
    remaining = 0
    remaining_size = 0
    for root in config.SUBJECT_DATA_DIR.values():
        if root.exists() and root.is_dir():
            for pat in ("*.opus", "*.mp3"):
                for f in root.rglob(pat):
                    if f.is_file():
                        try:
                            remaining += 1
                            remaining_size += f.stat().st_size
                        except OSError:
                            pass
    return {
        "status": "ok",
        "deleted": deleted,
        "count": remaining,
        "size": remaining_size,
    }


@router.post("/system/reset-database")
async def reset_database_all():
    """彻底重置数据库到初始状态：清空所有 grades / units / settings / dictation_stats 表数据。

    注意：此操作不可逆，执行后所有年级单元元数据、系统设置、听写统计全部清空。
    词语的 JSON 数据文件不受影响，数据库表结构会立即重建（幂等）。
    """
    database.reset_database()
    import services.record_image as record_image

    record_image.remove_all()
    return {"status": "ok", "message": "数据库已重置为初始状态"}
