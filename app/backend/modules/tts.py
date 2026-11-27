"""TTS 语音模块：基于 edge-tts 生成语音，带本地文件缓存。

设计（遵循需求「不直接覆盖原 MP3 生成逻辑，而是增加转换层」）：
- generate_audio_to()：保持原 edge-tts -> MP3 生成逻辑不变；
- generate_audio_opus()：在 generate_audio_to 之上增加「MP3 临时文件 -> Opus」
  转换层，最终只保留 .opus；转码失败不影响主流程，回退为保留 .mp3。
- 兼容入口 generate_audio() 维持原调用方式不变。

若运行环境无 ffmpeg，则自动回退为直接输出 .mp3，功能不中断。
"""
from __future__ import annotations

import asyncio
import hashlib
import random
import re
from pathlib import Path

import config
from logutil import logger

# 转换层依赖（独立模块，转码失败不影响主流程）
from utils import audio_converter

# 目标音频后缀：有 ffmpeg 时为 .opus，否则回退 .mp3
#
# 注意：AUDIO_EXT 在「模块导入时」依据当时系统的 ffmpeg 可用性确定，之后为常量。
# 因此若运行期间安装/移除 ffmpeg，需要「重启后端进程」才能切换 .opus/.mp3 决策，
# 不会热生效。这是有意为之的取舍：避免每次生成都重复探测 ffmpeg，且音频文件名
# 一旦生成即固定，热切换会导致已缓存文件与新后缀不一致。
AUDIO_EXT = ".opus" if audio_converter.ffmpeg_available() else ".mp3"

# 同一音频文件的生成串行化。
# 不加锁时并发请求同一个词会出现：A 刚创建空/半截 mp3 → B 判定「文件已存在」直接返回成功 →
# A 因 403 失败后执行清理把文件删掉 → B 转码时源文件已不存在（日志表现为
# 「[TTS] 生成成功」紧跟「[Convert] 源文件不存在或为空」）。
_FILE_LOCKS: dict[str, asyncio.Lock] = {}

# 失败重试的退避间隔（秒）：403 多为微软侧限流/风控，原地立刻重试基本还是 403，
# 拉长间隔并加随机抖动成功率更高。索引 = 已失败次数。
_RETRY_DELAYS = (1.0, 3.0, 7.0)

# Edge TTS 走的是逆向的网页接口，并发就是风控的头号触发条件：
# 所有真实合成请求全局串行（同一时刻只允许一个 WebSocket 会话）。
# 代价是整册词表批量生成会慢一些（每词约 1-2 秒），但这是保住成功率的前提。
_TTS_SEMAPHORE = asyncio.Semaphore(1)


def _file_lock(path: Path) -> asyncio.Lock:
    """取某个音频文件对应的进程内锁（同名文件共享一把锁）。"""
    key = str(path)
    lock = _FILE_LOCKS.get(key)
    if lock is None:
        lock = asyncio.Lock()
        _FILE_LOCKS[key] = lock
    return lock


def safe_filename(text: str) -> str:
    """将文本清洗为安全的文件名（保留中文、字母、数字、下划线）。

    替换 Windows 非法字符 \\ / : * ? " < > | 以及空白，并去除控制字符，
    避免生成空名或异常文件名。
    """
    illegal = set('\\/:*?"<>|')
    out = []
    for ch in text.strip():
        if ch in illegal or ch == " ":
            out.append("_")
        else:
            out.append(ch)
    name = "".join(out)
    name = re.sub(r"[\x00-\x1f]", "", name)  # 去除控制字符
    name = re.sub(r"\.+", ".", name)
    name = name.strip("._ ")
    return name or "audio"


def _audio_path(text: str, voice: str, subpath: str = "") -> str:
    """返回某条文本音频的存储相对路径（含文件名，不含学科根目录）。

    文件名直接使用清洗后的文本（中文词语），便于维护与排查：
        {subpath}/{文本}{AUDIO_EXT}
    不同单元目录天然隔离，同名词语互不干扰；voice 仅影响内容不影响文件名。
    """
    name = f"{safe_filename(text)}{AUDIO_EXT}"
    if subpath:
        return f"{subpath.strip('/')}/{name}"
    return name


async def generate_audio_to(text: str, voice: str, out_path) -> bool:
    """将 text 的语音生成到指定的绝对路径 out_path（Path 或 str）。

    【原始 MP3 生成逻辑，保持不变】
    返回是否成功；失败时清理可能残留的空/半截文件。供调用方自行决定
    音频的物理存放位置（例如与单元 JSON 同目录存放）。
    同名文件的并发生成会被串行化（见 _file_lock）。
    """
    if not text:
        return False
    out_path = Path(out_path)
    async with _file_lock(out_path):
        return await _generate_audio_unlocked(text, voice, out_path)


async def _generate_audio_unlocked(text: str, voice: str, out_path: Path) -> bool:
    """真正干活的版本：不加锁，调用方必须已持有 out_path 的锁。"""
    # 只有「存在且非空」才算已完成：并发下可能存在别人刚建好还没写完的空文件
    if out_path.exists() and out_path.stat().st_size > 0:
        return True

    # 延迟导入：edge-tts 仅在容器内安装，缺失时由前端浏览器 TTS 兜底
    try:
        import edge_tts
    except ImportError:
        logger.warning("未安装 edge-tts，使用浏览器 TTS 兜底")
        return False

    try:
        out_path.parent.mkdir(parents=True, exist_ok=True)
        last_exc: Exception | None = None
        # 退避重试：403 是微软侧限流/风控，间隔拉长 + 抖动后才有机会通过
        for attempt in range(len(_RETRY_DELAYS) + 1):
            try:
                # 语速由 config.TTS_RATE 统一配置（听写场景默认 -10%，稍慢更清晰）
                rate = (getattr(config, "TTS_RATE", "") or "").strip()
                async with _TTS_SEMAPHORE:
                    if rate:
                        communicate = edge_tts.Communicate(text, voice, rate=rate)
                    else:
                        communicate = edge_tts.Communicate(text, voice)
                    await communicate.save(str(out_path))
                # 兜底：save 可能创建 0 字节空文件却不抛异常（如 403 部分写入）
                if out_path.exists() and out_path.stat().st_size == 0:
                    out_path.unlink(missing_ok=True)
                    raise RuntimeError("TTS 写出空文件，视为生成失败")
                return True
            except Exception as exc:  # 网络异常等
                last_exc = exc
                # 任何失败都清理可能残留的空/半截文件，避免前端拿到 0 字节 mp3 触发 416
                if out_path.exists():
                    out_path.unlink(missing_ok=True)
                if attempt < len(_RETRY_DELAYS):
                    delay = _RETRY_DELAYS[attempt] + random.uniform(0, 0.6)
                    logger.warning("TTS 生成失败(第%d次) [%s]: %s（%.1fs 后重试）",
                                   attempt + 1, text, exc, delay)
                    # 用 asyncio.sleep 而非 time.sleep：后者会卡住整个事件循环，
                    # 让同一批其它词的请求一起变慢
                    await asyncio.sleep(delay)
                else:
                    logger.warning("TTS 生成失败(第%d次) [%s]: %s", attempt + 1, text, exc)
        logger.error("TTS 生成最终失败 [%s]: %s", text, last_exc)
        return False
    except Exception as exc:  # 目录创建等意外
        logger.error("TTS 生成失败 [%s]: %s", text, exc)
        if out_path.exists():
            out_path.unlink(missing_ok=True)
        return False


async def generate_audio_opus(text: str, voice: str, out_path) -> bool:
    """生成语音并最终输出 Opus（有 ffmpeg 时）。

    流程（转换层，不改动原始 MP3 生成逻辑）：
        edge-tts -> 临时 MP3 -> ffmpeg 转码 -> .opus -> 删除临时 MP3
    若环境无 ffmpeg，则直接由 generate_audio_to 输出 .mp3（回退）。

    out_path 的后缀会被自动规整为当前目标格式（AUDIO_EXT）。
    返回是否成功；转码失败不抛异常，仅回退保留 MP3。
    """
    if not text:
        return False

    out_path = Path(out_path)
    # 规整为当前目标格式后缀（调用方可能传 .mp3 或 .opus）
    if out_path.suffix.lower() != AUDIO_EXT:
        out_path = out_path.with_suffix(AUDIO_EXT)

    # 整个流程（MP3 生成 + 转码 + 回退改名）按最终文件串行，
    # 否则同一词的并发请求会在「转码时源 MP3 已被另一个请求删掉」处踩空。
    async with _file_lock(out_path):
        if out_path.exists() and out_path.stat().st_size > 0:
            return True

        # 无 ffmpeg：直接输出 MP3（AUDIO_EXT 此时即为 .mp3）
        if not audio_converter.ffmpeg_available():
            # 注意：这里必须用不加锁的版本——外层已持有同一把锁，再调加锁版会死锁
            ok = await _generate_audio_unlocked(text, voice, out_path)
            if ok:
                logger.debug("[TTS] 生成成功 [%s]（无 ffmpeg，输出 MP3）", text)
            return ok

        # 有 ffmpeg：先生成临时 MP3，再转 Opus
        tmp_path = out_path.with_suffix(".mp3")
        async with _file_lock(tmp_path):
            ok = await _generate_audio_unlocked(text, voice, tmp_path)
        if not ok:
            logger.error("[TTS] 生成失败 [%s]", text)
            return False
        logger.debug("[TTS] 生成成功 [%s]", text)

        # 转换层：MP3 -> Opus（失败不抛异常，回退保留 MP3）
        converted = audio_converter.convert_mp3_to_opus(tmp_path, out_path)
        if not converted:
            logger.error("[Convert] Opus 转换失败，回退保留 MP3: %s", tmp_path)
            # 回退：若目标是 .opus 但转码失败，改以 MP3 作为最终文件
            if out_path.suffix.lower() == ".opus" and tmp_path.exists():
                try:
                    tmp_path.rename(out_path.with_suffix(".mp3"))
                except OSError:
                    pass
        return True


async def generate_audio(text: str, voice: str | None = None, subpath: str = "") -> str:
    """生成语音文件并返回可访问 URL；失败返回空字符串。

    音频按 subpath 分目录存放在 config.AUDIO_DIR 下，便于按卡片管理。
    （保留兼容：新代码请改用 generate_audio_opus 自行指定路径）
    """
    if not text:
        return ""
    if voice is None:
        voice = config.CHINESE_VOICE

    filename = _audio_path(text, voice, subpath)
    # 兼容入口：未指定具体路径时，落到 config/audio 下（业务代码已改用 generate_audio_opus 自行指定路径）。
    out_path = config.DICTATION_DIR / "audio" / filename
    ok = await generate_audio_opus(text, voice, out_path)
    if ok:
        return f"{config.AUDIO_URL_PREFIX}/{filename}"
    return ""
