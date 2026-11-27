"""系统接口：默认配置查询与保存、音频缓存清理。

设置优先从数据库读取，回退 config 内存默认值。
"""
from __future__ import annotations

import asyncio
import os
import tempfile
from pathlib import Path

from fastapi import APIRouter, File, HTTPException, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel

import config
import database
import logutil
import modules.translate as translator
import services.backup_service as backup_service
import services.wecom_notify as wecom_notify
import services.mqtt_report as mqtt_report

logger = logutil.logger

router = APIRouter(tags=["系统"])


@router.get("/system/version")
def get_version():
    """返回应用版本号（设置界面展示用）。

    路径必须带 /system 前缀：本模块路由统一走 /api + 路径，前端请求的是
    GET /api/system/version。曾漏写前缀，导致设置页版本号一直 404、只显示兜底值。
    """
    return {"version": config.APP_VERSION}


def _setting_str(key: str, fallback: str) -> str:
    v = database.get_setting(key)
    return v if v is not None and v != "" else fallback


def _bool(key: str, fallback: bool) -> bool:
    v = database.get_setting(key)
    if v is None or v == "":
        return fallback
    return str(v).strip().lower() in ("1", "true", "yes", "on")


@router.get("/system/settings")
async def get_default_settings():
    """获取系统默认设置（数据库优先，回退 config 默认值）。

    密钥类字段（AI API Key / 企业微信 Secret）按需求明文返回，方便在设置页直接核对/修改。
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
        # 已听写过的词语排到后面（听写顺序，默认开启）
        "seen_last": _bool("dictation_seen_last", True),
        "chinese_voice": _setting_str("chinese_voice", config.CHINESE_VOICE),
        "english_voice": _setting_str("english_voice", config.ENGLISH_VOICE),
        # 词典接口（翻译 / 音标）是必填项：始终回填内置默认地址，不允许留空/被删除
        "translate_url": translator.translate_url(),
        "phonetic_url": translator.phonetic_url(),
        # 以下为「用户可填可不填」的地址/密钥类输入：未配置时一律返回空字符串,
        # 让设置页输入框保持留空（内置默认值只在后端真正调用时兜底，不回报给前端,
        # 避免用户以为已经配置过、也避免把某个实例的地址误当成「默认数据」显示出来）。
        "ai_base_url": _setting_str("ai_base_url", ""),
        "ai_api_key": ai_key,
        "ai_model": _setting_str("ai_model", ""),
        "ocr_url": _setting_str("ocr_url", ""),
        "public_url": _setting_str("public_url", ""),
        "wecom_corp_id": _setting_str("wecom_corp_id", ""),
        "wecom_agent_id": _setting_str("wecom_agent_id", ""),
        "wecom_secret": database.get_secret("wecom_secret") or "",
        # MQTT 每日学习播报
        "mqtt_enabled": _bool("mqtt_enabled", False),
        "mqtt_broker": _setting_str("mqtt_broker", ""),
        "mqtt_port": _setting_str("mqtt_port", "1883"),
        "mqtt_user": _setting_str("mqtt_user", ""),
        "mqtt_password": database.get_secret("mqtt_password") or "",
        "mqtt_topic": _setting_str("mqtt_topic", "slhub/dictation/daily"),
        "mqtt_report_hour": int(_setting_str("mqtt_report_hour", "20") or 20),
        "mqtt_report_minute": int(_setting_str("mqtt_report_minute", "0") or 0),
    }


class TestAiRequest(BaseModel):
    """AI 连接测试：可传入临时配置（未保存也可测试），全部可选。"""
    ai_base_url: str | None = None
    ai_api_key: str | None = None
    ai_model: str | None = None


@router.post("/system/test-ai")
async def test_ai(req: TestAiRequest):
    """测试 AI 服务连接是否可用（不依赖已保存配置，可临时传入）。"""
    result = await asyncio.to_thread(
        translator.test_ai_connection,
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
    return await asyncio.to_thread(
        wecom_notify.test_wecom_connection,
        corp_id=req.wecom_corp_id if req.wecom_corp_id != "" else None,
        agent_id=req.wecom_agent_id if req.wecom_agent_id != "" else None,
        secret=req.wecom_secret if req.wecom_secret != "" else None,
    )


class TestMqttRequest(BaseModel):
    """MQTT 连接测试：可传入临时配置（未保存也可测试），全部可选。"""
    mqtt_broker: str | None = None
    mqtt_port: int | str | None = None
    mqtt_user: str | None = None
    mqtt_password: str | None = None
    mqtt_topic: str | None = None


@router.post("/system/test-mqtt")
async def test_mqtt(req: TestMqttRequest):
    """测试 MQTT 配置：发布一条测试消息（密码传掩码时沿用已保存的值）。"""
    password = req.mqtt_password
    if password is not None and "****" in password:
        password = None
    return await asyncio.to_thread(
        mqtt_report.test_connection,
        broker=req.mqtt_broker if req.mqtt_broker else None,
        port=req.mqtt_port if req.mqtt_port else None,
        user=req.mqtt_user if req.mqtt_user else None,
        password=password,
        topic=req.mqtt_topic if req.mqtt_topic else None,
    )


@router.post("/system/mqtt-report-now")
async def mqtt_report_now():
    """立即发布今天的汇总（不依赖定时时刻，便于验证播报内容）。"""
    return await asyncio.to_thread(mqtt_report.publish_today_summary)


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
    seen_last: bool | None = None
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
    # MQTT 每日学习播报配置
    mqtt_enabled: bool | None = None
    mqtt_broker: str | None = None
    # 前端输入数字、旧配置里是字符串，两种都接受，避免 422
    mqtt_port: int | str | None = None
    mqtt_user: str | None = None
    mqtt_password: str | None = None
    mqtt_topic: str | None = None
    mqtt_report_hour: int | None = None
    mqtt_report_minute: int | None = None


@router.post("/system/settings")
async def save_default_settings(req: SaveSettingsRequest):
    """保存系统默认设置到数据库。"""
    payload = req.model_dump()
    mapping = {
        "dictation_count": "dictation_count",
        "chinese_interval": "chinese_interval",
        "english_interval": "english_interval",
        "dictation_repeat": "dictation_repeat",
        "chinese_random": "chinese_random",
        "english_random": "english_random",
        "chinese_reveal": "chinese_reveal",
        "english_reveal": "english_reveal",
        "seen_last": "dictation_seen_last",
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
        "mqtt_enabled": "mqtt_enabled",
        "mqtt_broker": "mqtt_broker",
        "mqtt_port": "mqtt_port",
        "mqtt_user": "mqtt_user",
        "mqtt_password": "mqtt_password",
        "mqtt_topic": "mqtt_topic",
        "mqtt_report_hour": "mqtt_report_hour",
        "mqtt_report_minute": "mqtt_report_minute",
    }
    for field, key in mapping.items():
        val = payload.get(field)
        if val is None:
            continue
        # 词典接口（翻译 / 音标）为必填：传空时自动回落到内置默认地址，不允许被清空
        if field in ("translate_url", "phonetic_url") and str(val).strip() == "":
            val = (
                translator.translate_url()
                if field == "translate_url"
                else translator.phonetic_url()
            )
        if key in ("ai_api_key", "wecom_secret", "mqtt_password"):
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
    # 试听音频写入 data/dictation/preview 目录（URL 经 /audio-static/preview 提供）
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

    仅删除缓存文件，不影响数据库里的词语；同时清空 words.audio_file 标记，
    避免列表里的 audioCount 虚高。下次听写会自动重新生成。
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
    # 数据库里的音频标记一并清空（否则单元列表的 audioCount 仍是旧值）
    try:
        database.clear_audio_file_column()
    except Exception as exc:
        logger.warning("清理音频缓存时清空 audio_file 标记失败: %s", exc)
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


@router.get("/system/database-info")
async def database_info():
    """返回数据库文件大小与各表行数（设置页「数据库清理」卡片展示用）。"""
    info = database.database_info()
    return {"status": "ok", **info}


@router.post("/system/clean-database")
async def clean_database():
    """安全清理数据库：删除孤儿词语/听写统计并 VACUUM 压缩文件。

    不会删除任何属于现有单元的词语或统计，只回收残留数据与空闲页。
    """
    result = await asyncio.to_thread(database.clean_database)
    return {"status": "ok", **result}


@router.post("/system/clear-cards")
async def clear_all_cards():
    """清理所有卡片：清空 words / units / grades / dictation_stats，
    删除音频目录（data/dictation/chinese、english）与听写照片。

    注意：保留系统设置（data/settings.json）——音色、间隔、词典接口、访问密码、
    企业微信等配置不受影响；此操作不可逆，执行后需重新创建或导入词库。
    """
    # 删库 + 删目录是同步阻塞操作，放线程池执行，避免卡死事件循环
    await asyncio.to_thread(database.clear_all_cards)

    import services.record_image as record_image

    await asyncio.to_thread(record_image.remove_all)
    return {"status": "ok", "message": "所有卡片数据已清空"}


# ===== 数据备份 / 恢复 =====
# 备份包统一存在 data/backup（zip），内含 database.sqlite + settings.json + dictation/ 音频。
# 恢复支持两种来源：服务器上已有的备份、前端上传的本地 zip。


class BackupRestoreRequest(BaseModel):
    name: str


@router.post("/system/backup")
async def create_data_backup():
    """立即备份：数据库快照 + 全部音频，保存到 data/backup。"""
    try:
        result = await asyncio.to_thread(backup_service.create_backup)
    except Exception as exc:
        logger.error("创建备份失败: %s", exc)
        raise HTTPException(status_code=500, detail=f"备份失败：{exc}")
    return {"status": "ok", **result}


@router.get("/system/backups")
async def list_data_backups():
    """列出 data/backup 下的备份文件。"""
    return {"status": "ok", **backup_service.list_backups()}


@router.get("/system/backups/{name}")
async def download_data_backup(name: str):
    """下载指定的备份包（设置页「下载」按钮）。"""
    try:
        path = backup_service.resolve_backup_file(name)
    except (ValueError, FileNotFoundError) as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    return FileResponse(str(path), filename=path.name, media_type="application/zip")


@router.delete("/system/backups/{name}")
async def delete_data_backup(name: str):
    """删除指定的备份包。"""
    try:
        result = await asyncio.to_thread(backup_service.delete_backup, name)
    except (ValueError, FileNotFoundError) as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    return {"status": "ok", **result}


@router.post("/system/restore")
async def restore_data_backup(req: BackupRestoreRequest):
    """从服务器备份目录里的某个 zip 恢复（恢复前会自动备份当前数据）。"""
    try:
        path = backup_service.resolve_backup_file(req.name)
    except (ValueError, FileNotFoundError) as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    try:
        result = await asyncio.to_thread(backup_service.restore_from_path, path)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except Exception as exc:
        logger.error("恢复备份失败: %s", exc)
        raise HTTPException(status_code=500, detail=f"恢复失败：{exc}")
    return {"status": "ok", **result}


@router.post("/system/restore-upload")
async def restore_data_backup_upload(file: UploadFile = File(...)):
    """从本地 zip 备份包恢复（先落到临时文件再解包，恢复前同样自动备份）。"""
    if not (file.filename or "").lower().endswith(".zip"):
        raise HTTPException(status_code=400, detail="只支持 .zip 备份包")

    tmp_path: Path | None = None
    try:
        fd, tmp_name = tempfile.mkstemp(suffix=".zip", prefix="slhub-restore-upload-")
        tmp_path = Path(tmp_name)
        with os.fdopen(fd, "wb") as out:
            while True:
                chunk = await file.read(1024 * 1024)
                if not chunk:
                    break
                out.write(chunk)
        result = await asyncio.to_thread(backup_service.restore_from_file, tmp_path)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except Exception as exc:
        logger.error("上传恢复备份失败: %s", exc)
        raise HTTPException(status_code=500, detail=f"恢复失败：{exc}")
    finally:
        if tmp_path is not None and tmp_path.exists():
            try:
                tmp_path.unlink()
            except OSError:
                pass
    return {"status": "ok", **result}
