"""OCR 客户端：调用 VisionHub 的 /ocr 接口识别图片中的文字。

调用方式严格参照项目根目录的 `10-client-guide.md`：
  - 服务地址：config.OCR_SERVICE_URL（默认 http://<host>:1010）
  - 接口：POST /ocr，Content-Type: multipart/form-data，字段名固定为 file
  - 支持 jpg/jpeg/png/webp；响应含 success(bool) / text[] / items[{text,score,box}]
  - 调用方需同时判断 HTTP 状态码与 success 字段

本模块负责：探活、超时、失败重试（指数退避，最多 2 次）、success 校验，
并把识别结果解析为「词语列表」（按文本行 + 行内分隔符切分）。
"""

from __future__ import annotations

import asyncio
import logging
import time

import requests

import config
import database

logger = logging.getLogger("ocr_client")

# 单次 OCR 超时（秒）；重试总次数（含首次）
OCR_TIMEOUT = 30.0
OCR_MAX_RETRIES = 2

# 行内分隔符：顿号、中/英文逗号、空格、制表、全角空格
_LINE_SPLIT = "、，, \t　"


def _split_line(line: str) -> list[str]:
    """把单行识别文本按常见分隔符切分为多个词语。"""
    parts = []
    buf = ""
    for ch in line:
        if ch in _LINE_SPLIT:
            if buf:
                parts.append(buf)
                buf = ""
        else:
            buf += ch
    if buf:
        parts.append(buf)
    return [p.strip() for p in parts if p.strip()]


def _parse_items(items: list[dict]) -> list[str]:
    """从 OCR items 解析出词语列表：按行、按行内分隔符切分并去重保序。"""
    seen: set[str] = set()
    result: list[str] = []
    for it in items or []:
        text = (it.get("text") or "").strip()
        if not text:
            continue
        for word in _split_line(text):
            if word not in seen:
                seen.add(word)
                result.append(word)
    return result


def _resolve_url() -> str:
    """解析 OCR 服务地址：优先读取数据库设置（用户在设置页填写的 ocr_url），
    其次回退到 config.OCR_SERVICE_URL（可由 app.json 的 ocr.url 覆盖）。
    """
    try:
        db_url = database.get_setting("ocr_url")
        if db_url and str(db_url).strip():
            return str(db_url).strip().rstrip("/")
    except Exception as exc:  # noqa: BLE001
        logger.warning("读取 OCR 地址设置失败，回退默认：%s", exc)
    return str(config.OCR_SERVICE_URL).rstrip("/")


async def ocr_image_bytes(data: bytes, filename: str = "image.png") -> list[str]:
    """从图片字节识别文字，返回解析后的词语列表。

    失败（服务不可达 / 识别失败 / success=false）时抛出 RuntimeError，
    由调用方决定如何提示用户（通常降级为手动输入）。
    """
    base = _resolve_url()
    url = base + "/ocr"
    last_exc: Exception | None = None

    # requests 同步调用包进线程池，避免阻塞 asyncio 事件循环
    def _post() -> list[dict]:
        nonlocal last_exc
        for attempt in range(OCR_MAX_RETRIES + 1):
            try:
                resp = requests.post(
                    url,
                    files={"file": (filename, data, "image/png")},
                    timeout=OCR_TIMEOUT,
                )
                resp.raise_for_status()
                payload = resp.json()
                if not payload.get("success"):
                    raise RuntimeError(f"OCR 识别失败：{payload}")
                return payload.get("items", [])
            except Exception as exc:  # noqa: BLE001
                last_exc = exc
                if attempt < OCR_MAX_RETRIES:
                    # 指数退避：0.5s、1s
                    time.sleep(0.5 * (2 ** attempt))
                    continue
                raise RuntimeError(f"OCR 服务调用失败：{exc}") from exc

    items = await asyncio.to_thread(_post)
    words = _parse_items(items)
    logger.info("OCR 识别完成，解析出 %d 个词语", len(words))
    return words


async def ocr_health() -> bool:
    """探活：GET /health 返回 {"status":"ok"} 即视为可用。"""
    try:
        def _get():
            resp = requests.get(_resolve_url() + "/health", timeout=5.0)
            return resp.status_code == 200 and resp.json().get("status") == "ok"
        return await asyncio.to_thread(_get)
    except Exception as exc:  # noqa: BLE001
        logger.warning("OCR 探活失败：%s", exc)
    return False
