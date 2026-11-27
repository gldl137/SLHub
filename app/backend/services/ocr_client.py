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
import re
import time

import requests

import config
import database

# 挂在 SLHub 命名空间下，才能复用 logutil 的 handler 与 SLHUB_LOG_LEVEL 级别控制
logger = logging.getLogger("SLHub.ocr")

# 单次 OCR 超时（秒）；重试总次数（含首次）
OCR_TIMEOUT = 30.0
OCR_MAX_RETRIES = 2

# 行内分隔符（切多个词语用）：顿号、中/英文逗号、制表、全角空格
_LINE_SPLIT = "、，,\t　"
# 英文单词之间允许用空格分隔（中文词语内部可能含空格，故中文不切空格）
_LINE_SPLIT_EN = _LINE_SPLIT + " "

# 与词库导入格式保持一致：列之间用中文/英文冒号分隔，「词语：拼音：释义」
_COLON_RE = re.compile(r"[：:]")
_SEMI_RE = re.compile(r"[;；\t]")
_CJK_RE = re.compile(r"[\u3400-\u9fff]")
# 单元头（年级；X / 名称；Y）在「添加」场景没有意义，识别到直接忽略
_HEADER_RE = re.compile(r"^(年级|名称|单元|卡片)\s*[:：;；]\s*(.+)$")


def _split_line(line: str, subject: str = "chinese") -> list[str]:
    """把单行识别文本按常见分隔符切分为多个词语。"""
    seps = _LINE_SPLIT_EN if subject == "english" else _LINE_SPLIT
    parts = []
    buf = ""
    for ch in line:
        if ch in seps:
            if buf:
                parts.append(buf)
                buf = ""
        else:
            buf += ch
    if buf:
        parts.append(buf)
    return [p.strip() for p in parts if p.strip()]


def _split_row(line: str) -> dict:
    """拆分「词语：拼音/音标：释义」一行（后两列可省略）。

    分隔符优先级与前端 wordbank-text.js 一致：
    冒号 > 分号/Tab（旧文件），这样释义里的中文逗号不会被切开。
    """
    colon = _COLON_RE.search(line)
    sep_re = _COLON_RE if colon else (_SEMI_RE if _SEMI_RE.search(line) else None)
    if sep_re is None:
        return {"word": line.strip()}
    i1 = sep_re.search(line).start()
    word = line[:i1].strip()
    rest = line[i1 + 1:]
    m2 = sep_re.search(rest)
    if not m2:
        return {"word": word, "second": rest.strip()}
    return {
        "word": word,
        "second": rest[: m2.start()].strip(),
        "third": rest[m2.end():].strip(),
    }


def _row_from_line(line: str, subject: str = "chinese") -> dict | None:
    """把一行识别文本解析为统一结构（词语：拼音/音标：释义）。"""
    row = _split_row(line)
    word = (row.get("word") or "").strip()
    if not word:
        return None
    second = (row.get("second") or "").strip()
    third = (row.get("third") or "").strip()
    pron_key = "phonetic" if subject == "english" else "pinyin"
    entry: dict = {"word": word}
    if third:
        # 三列：第二列含中文说明第二列其实是释义（被逗号/分号拆开），拼回去
        if _CJK_RE.search(second):
            entry["translation"] = f"{second} {third}".strip()
        else:
            if second:
                entry[pron_key] = second
            entry["translation"] = third
    elif second:
        if _CJK_RE.search(second):
            entry["translation"] = second
        else:
            entry[pron_key] = second
    return entry


def _parse_items(items: list[dict], subject: str = "chinese") -> list[dict]:
    """从 OCR items 解析出统一结构的词语行（去重保序）。

    识别文本若已是「词语：拼音：释义」结构则按列解析；
    否则按行内分隔符切成多个词语（中文不含空格，英文可用空格分隔）。
    """
    seen: set[str] = set()
    result: list[dict] = []

    def _push(entry: dict | None) -> None:
        if not entry:
            return
        word = entry["word"]
        if not word or word in seen:
            return
        seen.add(word)
        result.append(entry)

    for it in items or []:
        text = (it.get("text") or "").strip()
        if not text:
            continue
        if _HEADER_RE.match(text):
            continue
        if _COLON_RE.search(text) or _SEMI_RE.search(text):
            _push(_row_from_line(text, subject))
            continue
        for word in _split_line(text, subject):
            _push({"word": word})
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


async def ocr_image_bytes(data: bytes, filename: str = "image.png", subject: str = "chinese") -> dict:
    """从图片字节识别文字，返回统一结构的词语行。

    返回 {"words": [纯词语...], "lines": [{"word","pinyin|phonetic","translation"}...]}：
      - words 供旧调用方/旧前端使用（纯词数组）；
      - lines 为与词库导入一致的「词语：拼音/音标：释义」结构化行，
        前端据此回填输入框，保证「图片识别」与「导入/添加」格式统一。
    subject 决定第二列语义：chinese=拼音，english=音标。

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
    lines = _parse_items(items, subject)
    words = [row["word"] for row in lines]
    logger.debug("OCR 识别完成，解析出 %d 个词语", len(words))
    return {"words": words, "lines": lines}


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
