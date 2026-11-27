"""英文 → 中文 翻译 / 音标模块。

翻译优先调用有道词典公开接口（无需密钥）；音标调用 dictionaryapi.dev 公开接口
（无需密钥）。任一接口网络不可用或解析失败时返回空字符串，由调用方决定展示。
"""
from __future__ import annotations

import json
import re
import time
import urllib.error
import urllib.parse
import urllib.request

import database
from logutil import logger


class _BoundedCache(dict):
    """带容量上限的 FIFO 字典缓存：超出 maxsize 时按插入顺序淘汰最旧项。

    避免长驻进程（单端口托管 + 后台补全任务）中翻译/音标/释义缓存无限增长，
    导致内存只增不减。
    """

    def __init__(self, maxsize: int = 2000):
        super().__init__()
        self._maxsize = maxsize

    def __setitem__(self, key, value):
        if key not in self and len(self) >= self._maxsize:
            # 淘汰最早插入的一项（dict 保留插入顺序，Python 3.7+）
            oldest = next(iter(self))
            del self[oldest]
        super().__setitem__(key, value)


_CACHE: _BoundedCache = _BoundedCache(maxsize=2000)
_PHONETIC_CACHE: _BoundedCache = _BoundedCache(maxsize=2000)

_DEFAULT_YOUDAO_URL = "https://dict.youdao.com/suggest?q={word}&num=1&doctype=json"
_DEFAULT_DICTIONARY_API_URL = "https://api.dictionaryapi.dev/api/v2/entries/en/{word}"


def translate_url() -> str:
    """英文→中文 翻译接口地址（可在设置中配置，默认有道词典公开接口）。"""
    return database.get_setting("translate_url") or _DEFAULT_YOUDAO_URL


def phonetic_url() -> str:
    """英文音标接口地址（可在设置中配置，默认 dictionaryapi.dev 公开接口）。"""
    return database.get_setting("phonetic_url") or _DEFAULT_DICTIONARY_API_URL


def _simplify(text: str) -> str:
    """返回有道接口的原始释义（不做精简，完整显示，由前端负责换行）。"""
    return (text or "").strip()


# 词性缩写：n. / v. / adj. / adv. / prep. / pron. / conj. / num. / int. / art. / aux. / abbr. ...
_POS_RE = re.compile(
    r"(^|[；;，,、\s])(n|v|vt|vi|adj|adv|prep|pron|conj|num|int|art|aux|abbr|phr)\.",
    re.IGNORECASE,
)


def has_pos(text: str) -> bool:
    """判断释义是否带词性缩写前缀（如 "n.苹果"、"adj.美丽的；漂亮的"）。"""
    return bool(_POS_RE.search(text or ""))


# 记录最近一次 _http_get_json 失败的类型，供调用方打印精确日志。
# 结构：{"kind": "network"|"notfound"|"httperr", "code": int|None, "url": str}
_last_http_fail: dict | None = None


def _http_get_json(url: str, timeout: int = 5, retries: int = 2) -> dict | list | None:
    """带超时与重试的 GET JSON 请求。对超时/网络错误、以及 5xx 服务器错误重试；
    404（查不到）及 4xx 客户端错误直接返回 None 不重试。

    返回解析后的 JSON（dict/list），失败返回 None。失败时通过 _last_http_fail 记录
    失败类型：network=连接不上/超时，notfound=404 查不到，httperr=其他 HTTP 错误，
    server=5xx 服务器错误（重试后仍失败）。
    """
    global _last_http_fail
    _last_http_fail = None
    for attempt in range(retries + 1):
        req = urllib.request.Request(
            url,
            headers={
                "User-Agent": (
                    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                    "AppleWebKit/537.36 (KHTML, like Gecko) "
                    "Chrome/120.0 Safari/537.36"
                )
            },
        )
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            if e.code == 404:
                # 404 属“查询不到”，不视为接口故障，直接返回
                _last_http_fail = {"kind": "notfound", "code": e.code, "url": url}
                logger.debug("查询不到(404) %s %s: %s", e.code, url[:60], e.reason)
                return None
            if 500 <= e.code < 600 and attempt < retries:
                # 5xx 服务器临时错误，重试（如 502 Bad Gateway 偶发）
                _last_http_fail = {"kind": "server", "code": e.code, "url": url}
                logger.warning("HTTP 服务器错误(第%d次)，重试: %s %s [%s]", attempt + 1, e.code, e.reason, url[:60])
                time.sleep(1)
                continue
            # 其他 HTTP 错误（4xx 等）或 5xx 重试耗尽：直接返回
            _last_http_fail = {"kind": "httperr", "code": e.code, "url": url}
            logger.warning("HTTP 接口错误 %s %s: %s", e.code, url[:60], e.reason)
            return None
        except Exception as e:
            if attempt < retries:
                _last_http_fail = {"kind": "network", "code": None, "url": url}
                logger.warning("HTTP 连接失败(第%d次)，重试: %s [%s]", attempt + 1, e, url[:60])
                time.sleep(1)
            else:
                _last_http_fail = {"kind": "network", "code": None, "url": url}
                logger.error("HTTP 连接最终失败(网络错误): %s [%s]", e, url[:60])
    return None


def en_to_zh(word: str, force: bool = False) -> str:
    """将英文单词翻译为中文意思，失败/无网络时返回空字符串。

    force=True 时忽略本地缓存，强制重新请求并刷新缓存（用于「刷新注释」、
    后台补全元数据等需要拿到词库最新真实结果的场景，避免缓存脏数据）。
    """
    if not word:
        return ""
    key = word.strip().lower()
    if not force and key in _CACHE:
        return _CACHE[key]

    result = ""
    url = translate_url().format(word=urllib.parse.quote(word.strip()))
    data = _http_get_json(url, timeout=5, retries=2)
    if isinstance(data, dict):
        entries = (data.get("data") or {}).get("entries") or []
        if entries:
            entry = entries[0] or {}
            explain = entry.get("explain") or entry.get("translate") or ""
            logger.debug("原始接口 explain 字段 [%s] -> %r", word, explain)
            result = _simplify(explain)
            # 释义统一带词性缩写（n. / v. / adj. ...）：接口返回没有词性时，
            # 用 AI 生成一版带词性的释义（AI 不可用则保留接口原文，不影响主流程）
            if result and not has_pos(result):
                ai_result = en_translate_ai(word)
                if ai_result and has_pos(ai_result):
                    logger.debug("接口释义缺少词性，改用 AI 带词性释义 [%s] -> %s", word, ai_result)
                    result = ai_result
    elif data is None and _last_http_fail:
        # 翻译接口失败，记录原因（连接不上/查询不到/接口错误），不阻断流程
        if _last_http_fail["kind"] == "network":
            logger.warning("翻译接口连接不上，翻译为空 [%s]", word)
        elif _last_http_fail["kind"] == "notfound":
            logger.debug("翻译接口查询不到(404) [%s]", word)
        else:
            logger.warning("翻译接口错误 %s [%s]", _last_http_fail["code"], word)

    if not result:
        # 接口查不到（或异常）：降级用 AI 生成中文释义，区分失败原因
        if _last_http_fail and _last_http_fail["kind"] == "network":
            logger.warning("翻译接口连接不上，降级调用 AI 生成中文意思 [%s]", word)
        elif _last_http_fail and _last_http_fail["kind"] == "notfound":
            logger.debug("翻译接口查询不到(404)，降级调用 AI 生成中文意思 [%s]", word)
        elif _last_http_fail and _last_http_fail["kind"] == "server":
            logger.warning("翻译接口服务器错误(%s)，降级调用 AI 生成中文意思 [%s]", _last_http_fail["code"], word)
        else:
            logger.debug("翻译接口无结果，降级调用 AI 生成中文意思 [%s]", word)
        result = en_translate_ai(word)

    _CACHE[key] = result
    return result


def en_phonetic_ai(word: str) -> str:
    """用 AI 生成英文单词的音标（IPA），作为接口缺失时的兜底，失败返回空。"""
    system = (
        "You are an English pronunciation assistant. "
        "Return ONLY the IPA phonetic transcription of the given word, "
        "with slashes like /wɜːd/. No extra text, no explanation, no pronunciation guide."
    )
    content = _call_ai_chat(system, word, json_mode=False, timeout=8, max_tokens=20)
    # 提取被斜杠包裹的音标，兼容模型偶尔带说明文字的情况
    m = re.search(r"/([^/]+)/", content)
    if m:
        return "/" + m.group(1).strip() + "/"
    return (content or "").strip()


def en_phonetic(word: str, force: bool = False) -> str:
    """获取英文单词音标（IPA）。接口优先，查不到时降级用 AI 兜底，仍失败返回空。

    force=True 时忽略本地缓存，强制重新请求并刷新缓存。
    """
    if not word:
        return ""
    key = word.strip().lower()
    if not force and key in _PHONETIC_CACHE:
        return _PHONETIC_CACHE[key]

    result = ""
    url = phonetic_url().format(word=urllib.parse.quote(word.strip()))
    data = _http_get_json(url, timeout=5, retries=2)
    if data is not None:
        # 接口返回列表，取第一个义项里的音标
        entries = data if isinstance(data, list) else []
        if entries:
            entry = entries[0] or {}
            ph = entry.get("phonetic") or ""
            if not ph:
                # 退而求其次：取 phonetics 列表中第一个带 text 的
                for p in entry.get("phonetics") or []:
                    if p.get("text"):
                        ph = p["text"]
                        break
            result = (ph or "").strip()

    if not result:
        # 接口查不到（或异常）：降级用 AI 生成音标，区分失败原因
        if _last_http_fail and _last_http_fail["kind"] == "network":
            logger.warning("音标接口连接不上，降级调用 AI 生成音标 [%s]", word)
        elif _last_http_fail and _last_http_fail["kind"] == "notfound":
            logger.debug("音标接口查询不到(404)，降级调用 AI 生成音标 [%s]", word)
        elif _last_http_fail and _last_http_fail["kind"] == "server":
            logger.warning("音标接口服务器错误(%s)，降级调用 AI 生成音标 [%s]", _last_http_fail["code"], word)
        else:
            logger.debug("音标接口无结果，降级调用 AI 生成音标 [%s]", word)
        result = en_phonetic_ai(word)

    _PHONETIC_CACHE[key] = result
    logger.debug("音标结果 [%s] -> %s", word, result or "(空)")
    return result


def translate_batch(words: list[str]) -> list[str]:
    """批量翻译，返回与输入等长的列表（失败项为空字符串）。"""
    return [en_to_zh(w) for w in words]


# 中文词语 → 释义：调用 AI（OpenAI 兼容接口）生成。
_DEFAULT_AI_BASE_URL = "https://api.openai.com/v1"
_DEFAULT_AI_MODEL = "gpt-4o-mini"


def ai_base_url() -> str:
    """AI 服务地址（OpenAI 兼容，结尾自动补 /chat/completions）。"""
    return (database.get_setting("ai_base_url") or _DEFAULT_AI_BASE_URL).rstrip("/")


def ai_api_key() -> str:
    # 敏感字段：以加密形式存储，读取时自动解密
    return database.get_secret("ai_api_key") or ""


def ai_model() -> str:
    return database.get_setting("ai_model") or _DEFAULT_AI_MODEL


def _parse_ai_content(content: str) -> str:
    """从 AI 返回内容中提取中文释义。

    AI 被要求直接返回 JSON（含 definition/zhushi/注释等字段），但个别模型仍可能
    裹在 ```json 代码块中或附带说明文字，这里尽量解析，失败则回退纯文本。
    没有释义时返回空字符串（占位）。
    """
    raw = (content or "").strip()
    if not raw:
        return ""
    # 去除 ```json ... ``` 包裹
    if raw.startswith("```"):
        # 去掉首行 ```json / ```，及结尾 ```
        lines = raw.splitlines()
        if lines and lines[0].strip().startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].strip().startswith("```"):
            lines = lines[:-1]
        raw = "\n".join(lines).strip()
    try:
        obj = json.loads(raw)
        if isinstance(obj, dict):
            for f in ("definition", "zhushi", "注释", "explain", "meaning", "content", "jieshi"):
                v = obj.get(f)
                if isinstance(v, str) and v.strip():
                    return v.strip()
            # 兜底：取第一个非空字符串值
            for v in obj.values():
                if isinstance(v, str) and v.strip():
                    return v.strip()
        if isinstance(obj, str):
            return obj.strip()
    except Exception:
        pass
    # 纯文本兜底
    return raw


def _call_ai_chat(
    system_prompt: str,
    user_content: str,
    json_mode: bool = False,
    base_url: str | None = None,
    api_key: str | None = None,
    model: str | None = None,
    timeout: int = 10,
    max_tokens: int = 200,
) -> str:
    """通用：调用 OpenAI 兼容 Chat Completions，返回助手消息的纯文本内容。

    失败时返回空字符串。json_mode=True 时附加 response_format=json_object。
    base_url/api_key/model 可临时覆盖全局设置（用于连接测试等场景）。
    timeout/max_tokens 可针对短文本（如音标）调小以加快响应、避免长尾。
    """
    import urllib.error

    key = (api_key if api_key is not None else ai_api_key())
    if not key:
        logger.warning("未配置 AI API Key，跳过 AI 调用（使用兜底/占位）[%s]", user_content[:30])
        return ""
    base = (base_url.rstrip("/") if base_url else ai_base_url())
    model_name = model if model else ai_model()
    logger.debug("调用 AI 接口 base=%s model=%s json=%s 输入=%s", base, model_name, json_mode, user_content[:40])
    url = base + "/chat/completions"
    payload = {
        "model": model_name,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_content},
        ],
        "temperature": 0,
        "max_tokens": max_tokens,
    }
    # 仅对支持该参数的模型关闭思考（qwen3 系列），避免对不兼容模型返回 400 导致调用失败
    if "qwen" in model_name.lower():
        payload["enable_thinking"] = False
    if json_mode:
        payload["response_format"] = {"type": "json_object"}

    # 超时与重试：默认单次 10s，最多重试 2 次（含首次共 3 次），降低偶发超时导致的空白
    ai_timeout = timeout
    ai_retries = 2
    last_exc: Exception | None = None
    for attempt in range(ai_retries + 1):
        req = urllib.request.Request(
            url,
            data=json.dumps(payload).encode("utf-8"),
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {key}",
                "User-Agent": (
                    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                    "AppleWebKit/537.36 (KHTML, like Gecko) "
                    "Chrome/120.0 Safari/537.36"
                ),
            },
        )
        try:
            with urllib.request.urlopen(req, timeout=ai_timeout) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            choices = data.get("choices") or []
            if not choices:
                return ""
            msg = (choices[0] or {}).get("message") or {}
            return (msg.get("content") or "").strip()
        except urllib.error.HTTPError as e:
            try:
                body = e.read().decode("utf-8", "ignore")
            except Exception:
                body = ""
            if e.code == 429 and attempt < ai_retries:
                # 429 限流为临时性错误，退避后重试
                logger.warning("AI 调用被限流(429，第%d次)，%d秒后重试", attempt + 1, 2)
                time.sleep(2)
                continue
            logger.error("AI 调用 HTTP 错误 %s: %s", e.code, body[:200])
            return ""
        except Exception as e:
            last_exc = e
            if attempt < ai_retries:
                logger.warning("AI 调用失败(第%d次)，%d秒后重试: %s", attempt + 1, 1, e)
                time.sleep(1)
            else:
                logger.error("AI 调用失败(最终): %s", e)
    return ""


def _call_ai_definition(word: str) -> dict:
    """调用 AI 以 JSON 形式返回中文词语释义，返回统一结构 {"definition": "..."}。"""
    system = (
        "你是一名语文老师。请为给定的中文词语、成语或古诗文用词给出准确、"
        "简洁的解释。\n"
        "你必须且只能直接输出一个 JSON 对象（不要使用代码块、不要加任何说明文字），"
        '格式如下：\n{"definition": "词语释义"}。\n'
        '释义长度控制在 50 字以内；若没有通用释义，将 definition 设为空字符串 "" 占位，'
        "不要省略该字段。"
    )
    content = _call_ai_chat(system, word, json_mode=True)
    return {"definition": _parse_ai_content(content)}


def en_translate_ai(word: str) -> str:
    """调用 AI 将英文单词翻译成中文释义（必须带词性缩写）。

    返回格式固定为「词性.中文释义」，如「n.苹果」「adj.美丽的；漂亮的」。
    作为翻译接口查询不到、或接口释义不带词性时的兜底。失败或为空时返回空字符串。
    """
    system = (
        "你是一名英语词典编辑。请把给定的英文单词或短语译成中文释义，"
        "输出格式必须是「词性缩写.中文释义」，词性只能用常见缩写："
        "n. / v. / vt. / vi. / adj. / adv. / prep. / pron. / conj. / num. / int. / art. / aux.；"
        "如「n.苹果」「adj.美丽的；漂亮的」「v.跑；奔跑」。"
        "多词性只取最常用的一个词性，最多列 1-2 个义项，义项之间用中文分号「；」分隔。"
        "只输出该格式本身，不要英文单词、引号、序号、括号或任何说明文字，长度控制在 60 字以内。"
    )
    return _call_ai_chat(system, word, json_mode=False)


def test_ai_connection(base_url: str | None = None, api_key: str | None = None, model: str | None = None) -> dict:
    """测试 AI 连接是否可用。

    优先使用传入的 base_url/api_key/model（连接测试时可临时指定未保存的配置），
    否则使用已保存的全局配置。返回 {"ok": bool, "message": str, "sample": str}。
    """
    key = (api_key if api_key is not None else ai_api_key())
    if not key:
        return {"ok": False, "message": "未配置 API Key，无法连接", "sample": ""}
    if not (base_url if base_url is not None else ai_base_url()):
        return {"ok": False, "message": "未配置 AI 服务地址", "sample": ""}

    system = "用一句话确认你能正常响应，只回复：ok"
    try:
        sample = _call_ai_chat(system, "ping", json_mode=False, base_url=base_url, api_key=api_key, model=model)
    except Exception as e:  # noqa: BLE001
        return {"ok": False, "message": f"连接失败：{e}", "sample": ""}
    if not sample:
        logger.warning("AI 连接测试失败：请求已发送但未收到有效响应")
        return {"ok": False, "message": "已发送请求但未收到有效响应（检查模型名或权限）", "sample": ""}
    logger.info("AI 连接测试成功")
    return {"ok": True, "message": "连接成功，AI 服务可用", "sample": sample[:200]}


_DEF_CACHE: _BoundedCache = _BoundedCache(maxsize=1000)


def zh_definition(word: str, force: bool = False) -> dict:
    """根据中文词语返回释义（中文意思），统一为结构化 JSON。

    返回 {"definition": "..."}：definition 为释义文本，无释义时为空字符串占位。
    按需求：中文注释由 AI 生成。

    force=True 时忽略本地缓存，强制重新请求并刷新缓存。
    """
    if not word:
        return {"definition": ""}
    key = word.strip()
    if not force and key in _DEF_CACHE:
        return _DEF_CACHE[key]

    result = _call_ai_definition(key)
    definition = result.get("definition", "")
    if not definition:
        logger.warning("AI 生成中文注释为空，已占位空字符串 [%s]", key)
    result = {"definition": definition}
    _DEF_CACHE[key] = result
    return result
