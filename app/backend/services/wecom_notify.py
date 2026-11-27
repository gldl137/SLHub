"""企业微信应用消息通知服务。

发送「按钮交互型」模板卡片（template_card / button_interaction），用于听写上传图片后
推送通知：标题为卡片名、副标题为科目+年级，并提供跳转当前听写记录页与查看听写照片的按钮。

配置（存于 data/settings.json，由设置页维护）：
    wecom_corp_id      企业 ID（corpid）
    wecom_agent_id     应用 agentid
    wecom_secret       应用 Secret（敏感，走 set_secret/get_secret）
    public_url         本服务对外可访问基础地址（如 https://slhub.example.com），
                      用于构造微信卡片中可点击的图片/页面链接

对外访问地址拼接规则：
    图片直链  = public_url + /api/dictation/record-image/content?subject=&grade=&unit=
    记录页跳转 = public_url + /?subject=&grade=&unit=   （前端根据 query 打开对应听写记录弹窗）
"""
from __future__ import annotations

import logging
import socket
import urllib.parse
from typing import Optional

import config
import database

logger = logging.getLogger("SLHub.wecom")

# 企业微信获取 access_token / 发送消息的接口地址
_WECOM_TOKEN_URL = "https://qyapi.weixin.qq.com/cgi-bin/gettoken"
_WECOM_SEND_URL = "https://qyapi.weixin.qq.com/cgi-bin/message/send?access_token="


def _get(key: str, default: str = "") -> str:
    v = database.get_setting(key)
    return v if v is not None and v != "" else default


def _masked(v: str) -> str:
    if not v:
        return ""
    if len(v) <= 8:
        return "****"
    return v[:4] + "****" + v[-4:]


def _redact_payload(payload: dict) -> dict:
    """返回用于日志打印的 payload 副本（当前不含 token/secret，原样返回）。"""
    return payload


def is_configured() -> bool:
    """是否已配置企业微信（三项必填：corp_id / agent_id / secret）。"""
    return bool(_get("wecom_corp_id") and _get("wecom_agent_id") and database.get_secret("wecom_secret"))


def _get_lan_url() -> str:
    """返回本机局域网地址（http://<LAN IP>:<PORT>），供企业微信在同网段内访问。"""
    port = getattr(config, "PORT", 1985)
    ip = "127.0.0.1"
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        # 连接到公网 DNS 仅用于获取出口网卡 IP，不发送真实数据
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
    except OSError:
        try:
            ip = socket.gethostbyname(socket.gethostname())
        except OSError:
            ip = "127.0.0.1"
    finally:
        s.close()
    return f"http://{ip}:{port}"


def get_public_url() -> str:
    """返回对外基础地址（去尾斜杠）。

    未配置时回退到本机局域网地址（http://<LAN IP>:<PORT>），
    使同网段内的企业微信也能访问图片/跳转链接。
    """
    base = _get("public_url").strip().rstrip("/")
    if base:
        return base
    return _get_lan_url()


def _build_q(params: dict) -> str:
    """构造 query 串（已做 URL 编码）。"""
    return "&".join(f"{k}={urllib.parse.quote(str(v))}" for k, v in params.items() if v != "")


def _build_image_url(subject: str, grade: str, unit: str) -> str:
    base = get_public_url()
    if not base:
        return ""
    return f"{base}/api/dictation/record-image/content?{_build_q({'subject': subject, 'grade': grade, 'unit': unit})}"


def _build_record_page_url(subject: str, grade: str, unit: str, mode: str = "") -> str:
    base = get_public_url()
    if not base:
        return ""
    # 企业微信内置浏览器会清洗 query 参数，故将参数编码进 path 段（企业微信不会改动 path）
    import base64
    raw = f"{subject}|{grade}|{unit}|{mode}"
    payload = base64.urlsafe_b64encode(raw.encode("utf-8")).decode("ascii").rstrip("=")
    return f"{base}/r/{payload}"


def _get_access_token(corp_id: str, secret: str) -> Optional[str]:
    import requests

    try:
        resp = requests.get(
            _WECOM_TOKEN_URL,
            params={"corpid": corp_id, "corpsecret": secret},
            timeout=8,
        )
        data = resp.json()
        if data.get("errcode") != 0:
            logger.warning("企业微信获取 access_token 失败: %s", data)
            return None
        return data.get("access_token")
    except Exception as e:  # noqa: BLE001
        logger.warning("企业微信获取 access_token 异常: %s", e)
        return None


def notify_dictation_image(
    subject: str,
    grade: str,
    unit: str,
    card_name: str = "",
    subject_label: str = "",
    grade_label: str = "",
    dictation_time: str = "",
) -> bool:
    """听写上传图片成功后推送企业微信通知。

    参数：
        subject/grade/unit  单元坐标
        card_name           卡片（单元）显示名，作为卡片 title
        subject_label       科目中文名（如「语文」「英语」）
        grade_label         年级中文名（如「六年级上学期」）
        dictation_time      听写时间（字符串），作为卡片副标题

    返回是否发送成功（未配置/失败返回 False，但不抛异常）。
    """
    if not is_configured():
        logger.debug("[企业微信通知] 未配置，跳过听写图片通知 subject=%s grade=%s unit=%s", subject, grade, unit)
        return False

    image_url = _build_image_url(subject, grade, unit)

    # 标题：卡片名（无则回退 单元ID）
    title = card_name or unit
    # 时间：放入标题辅助信息（main_title.desc），无听写时间则回退当前时间
    import time as _time
    _week_cn = ["星期一", "星期二", "星期三", "星期四", "星期五", "星期六", "星期日"][_time.localtime().tm_wday]
    _now_str = "🕐 " + _time.strftime("%Y-%m-%d %H:%M", _time.localtime()) + " " + _week_cn
    time_desc = dictation_time if dictation_time else _now_str
    # 来源区：科目 + 年级（前缀 emoji 图标）
    source_desc = "📝 " + ((subject_label or subject) + ((" · " + grade_label) if grade_label else (" · " + grade if grade else "")))
    # 跳转链接语义：
    #   查看听写 / 批改听写 → 听写批改界面（WordOrderDialog，无 mode）
    #   词语管理             → 词语管理弹窗（WordTableDialog，mode=words）
    edit_url = _build_record_page_url(subject, grade, unit)            # 听写批改界面

    card = {
        "card_type": "text_notice",
        "source": {
            "icon_url": "",
            "desc": source_desc,
            "desc_color": 1,
        },
        "main_title": {
            "title": "📚 " + title + " 📚",
            "desc": time_desc,
        },
        "horizontal_content_list": [
            {
                "type": 1,  # 1=URL，点击跳转
                "keyname": "✏️ 听写批改",
                "value": "点击访问",
                "url": edit_url or "",
            },
        ],
        "card_action": {
            "type": 1,  # text_notice 必填；1=跳转url。url 指向批改页，与下方链接一致，点击卡片不跳走别处
            "url": edit_url or "",
        },
    }

    payload = {
        "msgtype": "template_card",
        "agentid": int(_get("wecom_agent_id") or 0),
        "template_card": card,
    }
    # 接收成员固定为所有人 @all（不再作为设置项）
    payload["touser"] = "@all"
    # 去重：同一用户 1800s 内相同内容不重复推送
    payload["enable_duplicate_check"] = 1
    payload["duplicate_check_interval"] = 1800

    logger.debug("[企业微信通知] 准备发送 payload: %s", _redact_payload(payload))

    token = _get_access_token(_get("wecom_corp_id"), database.get_secret("wecom_secret") or "")
    if not token:
        return False

    import requests

    try:
        resp = requests.post(
            _WECOM_SEND_URL + token,
            json=payload,
            timeout=10,
        )
        data = resp.json()
        if data.get("errcode") != 0:
            logger.warning("[企业微信通知] 发送消息失败: %s", data)
            return False
        logger.info("[企业微信通知] 听写图片通知发送成功 subject=%s grade=%s unit=%s touser=@all", subject, grade, unit)
        return True
    except Exception as e:  # noqa: BLE001
        logger.warning("企业微信发送消息异常: %s", e)
        return False


def test_wecom_connection(
    corp_id: str | None = None,
    agent_id: str | None = None,
    secret: str | None = None,
) -> dict:
    """测试企业微信配置是否可用：用临时或已保存配置获取 access_token 并向 @all 发送一条与正式通知同款的测试卡片。

    参数（均可选，留空则使用已保存配置）：
        corp_id   企业 ID
        agent_id  应用 AgentId
        secret    应用 Secret

    返回 {"ok": bool, "message": str}
    """
    _corp = (corp_id or "").strip() or _get("wecom_corp_id")
    _agent = (agent_id or "").strip() or _get("wecom_agent_id")
    _secret = (secret or "") or (database.get_secret("wecom_secret") or "")

    if not (_corp and _agent and _secret):
        logger.warning("[企业微信测试] 未配置：缺少 corpid / AgentId / Secret")
        return {"ok": False, "message": "企业微信未配置：请先填写 corpid / AgentId / Secret"}

    logger.info("[企业微信测试] 开始测试连接 corp_id=%s agent_id=%s touser=@all", _masked(_corp), _agent)
    token = _get_access_token(_corp, _secret)
    if not token:
        return {"ok": False, "message": "获取 access_token 失败，请检查 corpid / Secret 是否正确"}

    import time

    import requests

    # 测试卡片：与正式通知同结构（来源区=科目+年级 / title=卡片名 / 副标题=听写时间 / 两个按钮）
    _lt = time.localtime()
    _week = ["星期一", "星期二", "星期三", "星期四", "星期五", "星期六", "星期日"][_lt.tm_wday]
    _now = "🕐 " + time.strftime("%Y-%m-%d %H:%M", _lt) + " " + _week
    _test_card = {
        "card_type": "text_notice",
        "source": {
            "icon_url": "",
            "desc": "📝 SLHub 听写 · 测试",
            "desc_color": 1,
        },
        "main_title": {
            "title": "📚 测试通知 📚",
            "desc": "这是一条企业微信通知测试卡片",
        },
        "horizontal_content_list": [
            {
                "type": 1,  # 1=URL，点击跳转
                "keyname": "✏️ 听写批改",
                "value": "点击访问",
                "url": (get_public_url().rstrip("/") + "/?record=1") if get_public_url() else "",
            },
        ],
        "card_action": {
            "type": 1,  # text_notice 必填；1=跳转url。url 与下方链接一致，点击卡片不跳走别处
            "url": (get_public_url().rstrip("/") + "/?record=1") if get_public_url() else "",
        },
    }
    payload = {
        "msgtype": "template_card",
        "agentid": int(_agent or 0),
        "template_card": _test_card,
    }
    # 接收成员固定为所有人 @all（与正式通知一致）
    payload["touser"] = "@all"
    logger.debug("[企业微信测试] 准备发送 payload: %s", payload)
    try:
        resp = requests.post(_WECOM_SEND_URL + token, json=payload, timeout=10)
        data = resp.json()
        if data.get("errcode") != 0:
            logger.warning("[企业微信测试] 发送失败: %s", data)
            return {"ok": False, "message": f"发送失败：{data.get('errmsg', data)}"}
        logger.info("[企业微信测试] 测试卡片发送成功 touser=@all")
        return {"ok": True, "message": "测试卡片已发送，请在企业微信中查收"}
    except Exception as e:  # noqa: BLE001
        logger.warning("企业微信测试消息发送异常: %s", e)
        return {"ok": False, "message": f"发送异常：{e}"}
