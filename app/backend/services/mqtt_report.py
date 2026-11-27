"""MQTT 每日学习汇总播报。

SLHub 在每天指定时刻把当天语文 / 英语的学习词语数发布到 MQTT 主题，
Home Assistant 订阅该主题后用小爱音箱的 TTS 播报 payload 里的 text 字段。

配置存于 data/settings.json（由设置页维护）：
    mqtt_enabled          是否启用
    mqtt_broker           broker 地址
    mqtt_port             端口，默认 1883
    mqtt_user             可选账号
    mqtt_password         可选密码（敏感字段，加密存储）
    mqtt_topic            发布主题，默认 slhub/dictation/daily
    mqtt_report_hour      每日播报小时（本地时间，默认 20）
    mqtt_report_minute    每日播报分钟（默认 0）
    mqtt_last_report_date 当天已播报标记，防止重启或同一分钟内重复发送
"""
from __future__ import annotations

import asyncio
import json
import logging
from datetime import datetime

import database

logger = logging.getLogger("SLHub.mqtt")

_scheduler_task: asyncio.Task | None = None


def _get(key: str, default: str = "") -> str:
    v = database.get_setting(key)
    return v if v is not None and v != "" else default


def is_configured() -> bool:
    """是否已启用并配置 MQTT 播报。"""
    enabled = _get("mqtt_enabled", "false").strip().lower() in ("1", "true", "yes", "on")
    return enabled and bool(_get("mqtt_broker") and _get("mqtt_topic", "slhub/dictation/daily"))


def build_summary() -> dict:
    """根据当天学习流水生成播报内容与结构化字段。"""
    counts = database.get_today_study_counts()
    chinese = int(counts.get("chinese", 0))
    english = int(counts.get("english", 0))
    total = chinese + english

    if total <= 0:
        text = "今天没有学习词语。"
    elif chinese > 0 and english > 0:
        text = f"今天学习了 {total} 个词语，其中语文 {chinese} 个，英语 {english} 个。"
    elif chinese > 0:
        text = f"今天学习了语文 {chinese} 个词语。"
    else:
        text = f"今天学习了英语 {english} 个单词。"

    return {
        "date": datetime.now().strftime("%Y-%m-%d"),
        "type": "daily_summary",
        "chinese": chinese,
        "english": english,
        "total": total,
        "text": text,
    }


def _publish(
    payload: dict,
    *,
    broker: str | None = None,
    port: str | int | None = None,
    user: str | None = None,
    password: str | None = None,
    topic: str | None = None,
) -> dict:
    """向 MQTT broker 发布一条 JSON 消息。配置可临时覆盖（用于设置页测试）。"""
    try:
        import paho.mqtt.client as mqtt
    except ImportError:
        return {"ok": False, "message": "缺少 paho-mqtt 依赖，请安装依赖后重启服务"}

    host = (broker if broker is not None else _get("mqtt_broker")).strip()
    target = (topic if topic is not None else _get("mqtt_topic", "slhub/dictation/daily")).strip()
    if not host or not target:
        return {"ok": False, "message": "请先填写 MQTT 服务器地址和主题"}

    try:
        p = int(port if port not in (None, "") else _get("mqtt_port", "1883"))
    except (TypeError, ValueError):
        p = 1883

    username = user if user is not None else _get("mqtt_user")
    secret = password if password is not None else (database.get_secret("mqtt_password") or "")

    try:
        client_id = f"slhub-{int(datetime.now().timestamp())}"
        try:
            client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=client_id)
        except AttributeError:  # 兼容 paho-mqtt 1.x
            client = mqtt.Client(client_id=client_id)
        if username:
            client.username_pw_set(username, secret)
        client.connect(host, p, 10)
        info = client.publish(target, json.dumps(payload, ensure_ascii=False), qos=0)
        info.wait_for_publish(timeout=5)
        client.disconnect()
        return {"ok": True, "message": f"已发布到 {target}", "payload": payload}
    except Exception as exc:  # noqa: BLE001
        logger.warning("MQTT 发布失败: %s", exc)
        return {"ok": False, "message": str(exc)}


def publish_today_summary() -> dict:
    """立即发布今天的汇总（设置页「立即播报」与定时任务共用）。"""
    return _publish(build_summary())


def test_connection(
    *,
    broker: str | None = None,
    port: str | int | None = None,
    user: str | None = None,
    password: str | None = None,
    topic: str | None = None,
) -> dict:
    """发布一条测试消息，用于验证 broker / 账号 / 主题是否可用。"""
    payload = {
        "date": datetime.now().strftime("%Y-%m-%d"),
        "type": "test",
        "text": "SLHub 语音播报测试成功。",
    }
    return _publish(payload, broker=broker, port=port, user=user, password=password, topic=topic)


async def _scheduler_loop() -> None:
    """每分钟检查一次，到点且当天尚未播报时发布汇总。"""
    while True:
        try:
            now = datetime.now()
            try:
                hour = int(_get("mqtt_report_hour", "20"))
                minute = int(_get("mqtt_report_minute", "0"))
            except ValueError:
                hour, minute = 20, 0
            today = now.strftime("%Y-%m-%d")
            if (
                now.hour == hour
                and now.minute == minute
                and database.get_setting("mqtt_last_report_date") != today
            ):
                if is_configured():
                    result = await asyncio.to_thread(publish_today_summary)
                    logger.info(
                        "MQTT 每日播报: %s；内容: %s",
                        result.get("message"),
                        result.get("payload", {}).get("text", ""),
                    )
                else:
                    logger.debug("MQTT 每日播报跳过：未启用或未配置")
                # 无论成功失败都标记，避免同一分钟内每 30 秒重复发送
                database.set_setting("mqtt_last_report_date", today)
        except Exception as exc:  # noqa: BLE001
            logger.warning("MQTT 定时播报异常: %s", exc)
        await asyncio.sleep(30)


def start_scheduler() -> None:
    """启动定时播报任务（在应用 startup 中调用）。"""
    global _scheduler_task
    if _scheduler_task is not None and not _scheduler_task.done():
        return
    _scheduler_task = asyncio.create_task(_scheduler_loop())
    logger.info("MQTT 每日播报定时任务已启动")


def stop_scheduler() -> None:
    """停止定时播报任务（在应用 shutdown 中调用）。"""
    if _scheduler_task is not None and not _scheduler_task.done():
        _scheduler_task.cancel()
