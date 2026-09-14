"""听写业务服务：单元管理、词语增删改、听写编排、设置读写。

数据持久化使用 JSON 文件（backend/data 下），预留切换到 SQLite 的接口。
所有路径与参数均来自 config，避免业务代码硬编码。
"""
from __future__ import annotations

import json
import os
import random
import asyncio
import tempfile
import threading
import shutil
from pathlib import Path

from pypinyin import pinyin as _pypinyin

import config
import database
import modules.tts as tts
import modules.translate as translator
from logutil import logger

# 全局写入锁：避免后台异步任务（元数据补全、音频生成回写）与请求线程
# 同时写同一个单元 JSON 文件造成内容互相覆盖或写出半截文件。
_JSON_WRITE_LOCK = {}  # 按文件路径加锁，避免全局串行影响不同单元


# per-unit 异步锁：保证「读取 JSON -> 修改 -> 写回」这一整段不会被其他协程
# （请求线程或后台补全任务）穿插。asyncio.Lock 在同一事件循环内串行化，
# 正好覆盖 add_words 与 _complete_words 等后台任务交错写回导致丢词的问题。
_UNIT_ASYNC_LOCKS: dict[str, asyncio.Lock] = {}


def _unit_lock(subject: str, grade: str, unit: str) -> asyncio.Lock:
    """返回某单元对应的 asyncio.Lock（按 unit_path 唯一标识，惰性创建）。"""
    key = str(unit_path(subject, grade, unit))
    lock = _UNIT_ASYNC_LOCKS.get(key)
    if lock is None:
        lock = asyncio.Lock()
        _UNIT_ASYNC_LOCKS[key] = lock
    return lock


# 后台生成任务进度（进程内，仅用于前端进度条展示）：
#   key = f"{subject}/{grade}/{unit}"
#   value = {"total": int, "done": int, "phase": str}
GEN_PROGRESS: dict[str, dict] = {}


def _progress_key(subject: str, grade: str, unit: str) -> str:
    return f"{subject}/{grade}/{unit}"


def _progress_start(subject: str, grade: str, unit: str, total: int) -> None:
    GEN_PROGRESS[_progress_key(subject, grade, unit)] = {
        "total": max(1, total),
        "done": 0,
        "phase": "meta",
    }


def _progress_tick(subject: str, grade: str, unit: str, phase: str | None = None) -> None:
    key = _progress_key(subject, grade, unit)
    if key not in GEN_PROGRESS:
        return
    if phase:
        GEN_PROGRESS[key]["phase"] = phase
    GEN_PROGRESS[key]["done"] = min(GEN_PROGRESS[key]["total"], GEN_PROGRESS[key]["done"] + 1)


def _progress_finish(subject: str, grade: str, unit: str) -> None:
    GEN_PROGRESS.pop(_progress_key(subject, grade, unit), None)


def get_generate_progress() -> list:
    """返回当前进行中的后台生成任务进度列表。"""
    return [
        {"subject": s, "grade": g, "unit": u, **rest}
        for key, rest in GEN_PROGRESS.items()
        for (s, g, u) in [key.split("/", 2)]
    ]


def auto_pinyin(text: str) -> str:
    """为中文词语自动生成拼音（空格分隔，声调在数字后按 pypinyin 默认风格）。"""
    if not text:
        return ""
    try:
        return " ".join(item[0] for item in _pypinyin(text, errors="ignore"))
    except Exception:
        return ""


# --------------------------------------------------------------------------- #
# 路径工具
# --------------------------------------------------------------------------- #
def _safe_name(value: str) -> str:
    """将任意文字转为安全的文件名/单元 key（保留中文，替换文件系统非法字符）。"""
    if not value:
        return value
    # Windows/Linux 文件系统非法字符
    illegal = r'<>:"/\\|?*'
    out = ''.join('_' if ch in illegal else ch for ch in str(value)).strip()
    # 避免以点或空格开头/结尾导致的问题
    out = out.strip('. ').replace(' ', '_')
    return out or 'unit'


# 单元文件名前缀：语文 Y、英语 E，后接 4 位递增序号（如 Y0001 / E0001），
# 保证目录扫描按加入时间顺序排序。
_UNIT_PREFIX = {"chinese": "Y", "english": "E"}


def _is_new_style_unit(unit: str) -> bool:
    """判断单元 key 是否为新的字母+数字格式（Y0001 / E0001）。"""
    if not unit:
        return False
    return (len(unit) > 1 and unit[0] in ("Y", "E") and unit[1:].isdigit())


def _next_unit_key(subject: str, grade: str) -> str:
    """为某 subject/grade 生成下一个单元 key（Y/E + 递增序号）。

    每个单元是一个子目录（如 Y0001/），目录名即单元 id，
    单元 JSON 位于 Y0001/Y0001.json，因此需要遍历 base 下的子目录名。
    """
    prefix = _UNIT_PREFIX.get(subject, "U")
    base = config.SUBJECT_DATA_DIR[subject] / grade
    max_seq = 0
    if base.exists():
        for fn in os.listdir(base):
            # 只取子目录名作为单元 id（兼容旧平铺 .json 写法）
            full = base / fn
            if full.is_dir():
                stem = fn
            elif fn.endswith(".json"):
                stem = fn[:-5]
            else:
                continue
            if len(stem) > 1 and stem[0] == prefix and stem[1:].isdigit():
                max_seq = max(max_seq, int(stem[1:]))
    return f"{prefix}{max_seq + 1:04d}"


def _resolve_unit_path(subject: str, grade: str, unit: str) -> Path:
    """按 unit key 解析单元 JSON 路径。

    新结构：每个单元一个目录，JSON 名为 {unit}/{unit}.json。
    兼容旧结构（{grade}/{unit}.json 平铺）与含中文的旧文件名。
    """
    base = config.SUBJECT_DATA_DIR[subject] / grade
    unit_dir = base / _safe_name(unit)
    # 1) 新结构：单元目录下的同名 json
    cand_new = unit_dir / f"{_safe_name(unit)}.json"
    if cand_new.exists():
        return cand_new
    # 2) 旧平铺结构：{grade}/{unit}.json
    cand_flat = base / f"{_safe_name(unit)}.json"
    if cand_flat.exists():
        return cand_flat
    # 3) 旧格式：unit 原本就是文件名（无 .json 后缀），尝试直接存在
    if (base / f"{unit}.json").exists():
        return base / f"{unit}.json"
    # 4) 回退到标准命名（用于新建/写入）：新结构目录
    return cand_new


def unit_path(subject: str, grade: str, unit: str) -> Path:
    """返回某单元词库 JSON 文件路径。

    兼容新旧文件名：优先按 unit key 精确解析，找不到时按新格式拼装。
    """
    return _resolve_unit_path(subject, grade, unit)


def ensure_dirs() -> None:
    """确保科目数据目录存在，并自动把平铺 JSON 单元目录化。"""
    for d in config.SUBJECT_DATA_DIR.values():
        d.mkdir(parents=True, exist_ok=True)
    config.PREVIEW_DIR.mkdir(parents=True, exist_ok=True)
    _migrate_json_to_dirs()


def _migrate_legacy_units() -> None:
    """启动时自动迁移，使每个单元成为「目录」，音频与 JSON 同处该目录：

    阶段一（旧平铺 .json -> 目录结构）：
        旧：{grade}/{unit}.json（平铺）
        新：{grade}/{unit}/{unit}.json
        仅对已是新命名（Y/E+序号）的平铺文件做目录化；其余非标准文件名
        先按统一命名规则重排（Y/E+序号）再目录化。旧文件名（去 .json）作为
        name 字段写入，保留备注/名称显示。

    阶段二（音频搬入单元目录）：
        旧：data/temp/audio/{grade}/{unit}/*.mp3
        新：{SUBJECT_DATA_DIR[subject]}/{grade}/{unit}/*.opus（有 ffmpeg 时；否则 .mp3）
        按「年级/单元」对应挪动，挪动后删除空的旧音频目录。
    """
    _migrate_json_to_dirs()


def _migrate_json_to_dirs() -> None:
    """把平铺的 {grade}/{unit}.json 迁移为 {grade}/{unit}/{unit}.json 目录结构。

    各科目/年级/单元相互独立，单个单元迁移失败只记录日志、不中断整体迁移。
    迁移仅做 JSON 目录化（不依赖 ffmpeg），音频已统一与单元 JSON 同目录存放。
    """
    for subject, base in config.SUBJECT_DATA_DIR.items():
        if not base.exists():
            continue
        try:
            grades = sorted(os.listdir(base))
        except OSError as exc:
            logger.error("读取科目目录失败 %s: %s", subject, exc)
            continue
        for grade in grades:
            grade_dir = base / grade
            if not grade_dir.is_dir():
                continue
            try:
                files = sorted(os.listdir(grade_dir))
            except OSError as exc:
                logger.error("读取年级目录失败 %s/%s: %s", subject, grade, exc)
                continue
            for fn in files:
                if not fn.endswith(".json"):
                    continue
                stem = fn[:-5]
                # 已是新目录结构（存在同名子目录且内含同名 json）则跳过
                unit_dir = grade_dir / stem
                if unit_dir.is_dir() and (unit_dir / f"{stem}.json").exists():
                    continue
                old_path = grade_dir / fn

                # 解析 name 与最终 unit key
                try:
                    data = _load(old_path)
                except Exception:
                    data = []
                if isinstance(data, dict):
                    name = data.get("name") or stem
                else:
                    name = stem

                # 若文件名非新格式，按加入顺序分配新 key（保持原有显示名）
                unit_key = stem if _is_new_style_unit(stem) else _next_unit_key(subject, grade)

                new_dir = grade_dir / unit_key
                new_path = new_dir / f"{unit_key}.json"
                try:
                    new_dir.mkdir(parents=True, exist_ok=True)
                    if isinstance(data, list):
                        _save(new_path, data, name=name)
                    elif isinstance(data, dict):
                        data.setdefault("name", name)
                        _save(new_path, data)
                    if new_path.exists() and old_path.resolve() != new_path.resolve():
                        old_path.unlink(missing_ok=True)
                    try:
                        database.set_unit_name(subject, grade, unit_key, name)
                    except Exception:
                        pass
                    logger.info("目录化单元 %s/%s/%s -> %s/", subject, grade, stem, unit_key)
                except Exception as exc:
                    logger.error("目录化单元失败 %s/%s/%s: %s", subject, grade, stem, exc)


# 注：早期版本曾把音频放在 data/temp/audio 下，现已统一与单元 JSON 同目录存放，
# 旧音频迁移逻辑（_migrate_audio_into_unit_dirs）已完成历史使命，移除。


# --------------------------------------------------------------------------- #
# 单元管理
# --------------------------------------------------------------------------- #
def _load_unit_name(subject: str, grade: str, unit: str) -> str:
    """读取单元显示名：优先 JSON 内 name 字段，回退数据库，最后回退到 unit key。"""
    path = unit_path(subject, grade, unit)
    if path.exists():
        try:
            data = _load(path)
            if isinstance(data, dict) and data.get("name"):
                return data["name"]
        except Exception:
            pass
    try:
        db_name = database.get_unit_name(subject, grade, unit)
        if db_name and db_name != unit:
            return db_name
    except Exception:
        pass
    return unit


def list_units() -> dict:
    """返回所有科目的年级与单元结构（显示名、听写次数来自数据库）。"""
    result: dict = {}
    # 待清理的空年级目录：(subject, grade, grade_dir)，遍历结束后再删
    empty_grade_dirs = []
    for subject in config.SUBJECT_DATA_DIR:
        grades = []
        subj_dir = config.SUBJECT_DATA_DIR[subject]
        if subj_dir.exists():
            for grade_dir in sorted(subj_dir.iterdir()):
                if not grade_dir.is_dir():
                    continue
                grade = grade_dir.name
                grade_name = database.get_grade_name(subject, grade)
                units = []
                grade_count = 0
                # 单元既可能是：新结构目录 {unit}/{unit}.json，也可能是旧平铺 .json 文件
                seen_units = set()
                # 1) 新结构：grade 下的单元目录
                for unit_dir in sorted(grade_dir.iterdir()):
                    if not unit_dir.is_dir():
                        continue
                    json_file = unit_dir / f"{unit_dir.name}.json"
                    if not json_file.exists():
                        continue
                    unit = unit_dir.name
                    seen_units.add(unit)
                    unit_name = _load_unit_name(subject, grade, unit)
                    words = get_words(subject, grade, unit, with_audio=True)
                    cnt = len(words)
                    grade_count += cnt
                    units.append({
                        "id": unit,
                        "name": unit_name,
                        "count": cnt,
                        "audioCount": sum(1 for w in words if w.get("audio")),
                        "listenCount": database.get_dictation_times(subject, grade, unit),
                        "lastDictationTime": database.get_dictation_last_time(subject, grade, unit),
                        "lastDictationWords": database.get_dictation_words(subject, grade, unit),
                    })
                # 2) 兼容旧平铺结构：grade 下直接的 .json 文件（非目录）
                for f in sorted(grade_dir.glob("*.json")):
                    unit = f.stem
                    if unit in seen_units:
                        continue
                    unit_name = _load_unit_name(subject, grade, unit)
                    words = get_words(subject, grade, unit, with_audio=True)
                    cnt = len(words)
                    grade_count += cnt
                    units.append({
                        "id": unit,
                        "name": unit_name,
                        "count": cnt,
                        "audioCount": sum(1 for w in words if w.get("audio")),
                        "listenCount": database.get_dictation_times(subject, grade, unit),
                        "lastDictationTime": database.get_dictation_last_time(subject, grade, unit),
                        "lastDictationWords": database.get_dictation_words(subject, grade, unit),
                    })
                # 该年级下没有任何单元（空文件夹）时，记录待清理的空年级目录，
                # 待本年级遍历结束后再统一删除（避免在 iterdir 迭代中修改目录树）
                if not units:
                    empty_grade_dirs.append((subject, grade, grade_dir))
                    continue
                grades.append({
                    "id": grade,
                    "name": grade_name,
                    "units": units,
                    "count": grade_count,
                })
        result[subject] = grades
    # 统一清理空年级目录（遍历结束后再删，规避迭代中删除的跨平台风险）
    for subject, grade, grade_dir in empty_grade_dirs:
        try:
            shutil.rmtree(grade_dir)
            try:
                database.delete_grade_name(subject, grade)
            except Exception:
                pass
            logger.info("已自动删除空年级目录: %s/%s", subject, grade)
        except Exception as exc:
            logger.warning("删除空年级目录失败 %s/%s: %s", subject, grade, exc)
    return result


def _audio_filename(word_obj: dict | str) -> str:
    """返回某个词语音频的文件名（不含目录）。

    命名规则：{id}_{清洗后的词语}{ext}，例如 "1_绿毯.opus"。
    ext 跟随 tts.AUDIO_EXT（有 ffmpeg 时为 .opus，否则回退 .mp3）。

    规则说明（避免生成重复/无前缀文件）：
    - 优先使用词对象记录的 audio 字段，但只取其纯文件名部分
      （get_words 会把 audio 改写成完整 URL，不能把 URL 当文件名）。
    - id 缺失时强制使用 "0_" 前缀，保证命名格式统一为
      "数字_词语"，杜绝早期无前缀 "绿毯.opus" 这类脏文件。
    """
    ext = tts.AUDIO_EXT
    if isinstance(word_obj, dict) and word_obj.get("audio"):
        # audio 可能是纯文件名，也可能是完整 URL（/audio-static/.../x.opus）
        raw = word_obj["audio"]
        if "/" in raw:
            raw = raw.rsplit("/", 1)[-1]
        return raw
    wid = word_obj.get("id") if isinstance(word_obj, dict) else ""
    text = word_obj.get("word", "") if isinstance(word_obj, dict) else str(word_obj)
    safe = tts.safe_filename(text)
    # 无 id 时统一用 "0_" 前缀，避免产出无前缀的重复文件
    prefix = wid if wid else "0"
    return f"{prefix}_{safe}{ext}"


def _audio_dir(subject: str, grade: str, unit: str) -> Path:  # noqa: D401
    """返回某单元音频的存放目录（与 {unit}.json 同级）。

    所有音频都必须落在该单元目录内，绝不允许越界到其他单元/年级，
    否则会出现跨卡片音频重复或误删。
    """
    return unit_path(subject, grade, unit).parent


def _ensure_within_unit(target: Path, subject: str, grade: str, unit: str) -> Path:
    """硬性校验 target 必须位于该单元目录内，返回 resolve 后的绝对路径。

    防止 subpath 清洗异常或调用方传错参数导致音频写错目录（跨卡片重复）。
    """
    base = _audio_dir(subject, grade, unit).resolve()
    resolved = Path(target).resolve()
    if resolved == base or base in resolved.parents:
        return resolved
    raise ValueError(
        f"音频路径越界：{resolved} 不在单元目录 {base} 内，拒绝写入"
    )


def _audio_file_path(subject: str, grade: str, unit: str, word: dict | str) -> Path:
    """返回某个词语音频的绝对文件路径（文件名含 id 前缀，见 _audio_filename）。

    音频必然位于该单元目录内，确保不会与其他卡片目录重复。
    """
    fname = _audio_filename(word)
    target = _audio_dir(subject, grade, unit) / fname
    return _ensure_within_unit(target, subject, grade, unit)


def _audio_url(subject: str, grade: str, unit: str, word: dict | str) -> str:
    """返回某个词语音频的可访问 URL（/audio-static/{subject}/{rel}）。"""
    fname = _audio_filename(word)
    rel = f"{_safe_name(grade)}/{_safe_name(unit)}/{fname}"
    return f"{config.AUDIO_URL_PREFIX}/{subject}/{rel}"


def get_words(subject: str, grade: str, unit: str, with_audio: bool = False) -> list:
    """读取某单元的词语列表。

    with_audio=True 时，为每个词语附加 has_audio 字段（是否已有语音缓存）。
    """
    path = unit_path(subject, grade, unit)
    if not path.exists():
        return []
    raw = json.loads(path.read_text(encoding="utf-8"))
    # 兼容两种结构：旧版纯 list，新版 {"name":..., "words":[...]}
    if isinstance(raw, dict):
        words = raw.get("words", [])
    else:
        words = raw
    if with_audio:
        for w in words:
            if not isinstance(w, dict):
                continue
            # 直接用受隔离校验的完整路径判定，确保与写入位置完全一致
            p = _audio_file_path(subject, grade, unit, w)
            exists = p.exists()
            rel = f"{_safe_name(grade)}/{_safe_name(unit)}/{p.name}"
            w["has_audio"] = exists
            w["audio"] = f"{config.AUDIO_URL_PREFIX}/{subject}/{rel}" if exists else ""
    return words


# --------------------------------------------------------------------------- #
# 单元学习进度（合格状态 / 已掌握词 / 已听词）
# 统一存于数据库 dictation_stats 表，跨设备一致，不再依赖浏览器 localStorage。
# --------------------------------------------------------------------------- #
CHECK_STATUS_VALUES = ("", "pending", "pass", "fail")


def get_check_status(subject: str, grade: str, unit: str) -> str:
    """读取单元的检查状态（合格/待检/重听）—— 来自数据库，跨设备一致。"""
    try:
        return database.get_unit_progress(subject, grade, unit).get("check_status", "") or ""
    except Exception:
        return ""


async def set_check_status(subject: str, grade: str, unit: str, status: str) -> str:
    """设置单元的检查状态并持久化到数据库（不影响词语数据）。

    status 取值："" / "pending" / "pass" / "fail"，非法值按空串处理。
    """
    if status not in CHECK_STATUS_VALUES:
        status = ""
    try:
        database.set_unit_progress(subject, grade, unit, check_status=status)
    except Exception as exc:
        logger.warning("set_check_status 失败: %s", exc)
    return status


def get_progress(subject: str, grade: str, unit: str) -> dict:
    """读取单元完整学习进度（check_status / mastered / heard），来自数据库。"""
    try:
        return database.get_unit_progress(subject, grade, unit)
    except Exception:
        return {"check_status": "", "mastered": [], "heard": [], "study_fail": ""}


def set_progress(
    subject: str,
    grade: str,
    unit: str,
    check_status: str | None = None,
    mastered: list | None = None,
    heard: list | None = None,
    study_fail: str | None = None,
) -> dict:
    """更新单元学习进度的一项或多项并持久化到数据库，返回更新后的完整进度。"""
    try:
        return database.set_unit_progress(
            subject, grade, unit,
            check_status=check_status, mastered=mastered, heard=heard, study_fail=study_fail,
        )
    except Exception as exc:
        logger.warning("set_progress 失败: %s", exc)
        return {"check_status": check_status or "", "mastered": mastered or [], "heard": heard or [], "study_fail": study_fail or ""}


# --------------------------------------------------------------------------- #
# 词语增删改
# --------------------------------------------------------------------------- #
def _next_id(words: list) -> int:
    return (max((w.get("id", 0) for w in words), default=0)) + 1


async def refresh_meta(subject: str, grade: str, unit: str) -> list:
    """重新获取并补齐单元内词语的元数据：

    - 英语：重新翻译（完整释义）并获取音标
    - 中文：重新生成拼音并补全注释
    返回更新后的词语列表。
    """
    async with _unit_lock(subject, grade, unit):
        path = unit_path(subject, grade, unit)
        words = get_words(subject, grade, unit)
        if not words:
            logger.info("刷新元数据跳过：单元为空 %s/%s/%s", subject, grade, unit)
            return words
        logger.info("开始刷新元数据：%s/%s/%s，共 %d 个词语", subject, grade, unit, len(words))
        for w in words:
            if subject == "english":
                tr = translator.en_to_zh(w.get("word", ""), force=True)
                if not tr:
                    # 接口查不到时，降级用 AI 翻译兜底
                    tr = translator.en_translate_ai(w.get("word", ""))
                w["translation"] = tr or ""
                w["phonetic"] = translator.en_phonetic(w.get("word", ""), force=True)
            else:
                w["pinyin"] = auto_pinyin(w.get("word", ""))
                # 中文：同时补全注释（无 AI 时占位空字符串）
                w["translation"] = (translator.zh_definition(w.get("word", ""), force=True) or {}).get("definition", "") or ""
        _save(path, words)
        logger.info("刷新元数据完成：%s/%s/%s", subject, grade, unit)
        return words


def _ordered_word(w: dict) -> dict:
    """规整词语字段顺序：id → word → 音标(pinyin/phonetic) → 中文意思(translation)。

    英语：词语, 音标, 中文意思；中文：词语, 拼音, 中文意思。其余字段保持原样追加在后面。
    """
    order = ["id", "word", "pinyin", "phonetic", "translation"]
    out: dict = {}
    # 按固定顺序放入存在的字段（含空字符串/None，确保音标始终排在中文意思之前）
    for key in order:
        if key in w:
            out[key] = w[key]
    # 补齐其余字段
    for k, v in w.items():
        if k not in out:
            out[k] = v
    return out


def _load(path: Path) -> list | dict:
    """读取单元 JSON 文件，返回原始结构（dict 或 list）。

    兼容两种结构：新结构 {"name":..., "words":[...]} 与旧结构纯 list。
    读取失败抛出异常，由调用方决定如何处理（不一致时通常静默回退）。
    """
    import json as _json
    text = Path(path).read_text(encoding="utf-8")
    return _json.loads(text)


def _save(path: Path, words: list, name: str | None = None, check_status: str | None = None) -> None:
    """将单元词语写入 JSON 文件。

    文件结构统一为：{"name": <备注/名称>, "words": [...], "check_status": <合格状态>}。
    name 缺省时尝试从现有文件读取（保留原 name），仍无则留空。
    check_status 缺省时尝试从现有文件读取（保留原检查状态），仍无则空字符串。
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    words = [_ordered_word(w) for w in words]
    if name is None and path.exists():
        try:
            old = _load(path)
            if isinstance(old, dict):
                name = old.get("name")
        except Exception:
            pass
    if check_status is None and path.exists():
        try:
            old = _load(path)
            if isinstance(old, dict):
                check_status = old.get("check_status", "")
        except Exception:
            pass
    payload = {"name": name or "", "words": words, "check_status": check_status or ""}
    data = json.dumps(payload, ensure_ascii=False, indent=2)
    # 同一文件的写入串行化，避免并发覆盖
    lock = _JSON_WRITE_LOCK.setdefault(str(path), threading.Lock())
    with lock:
        # 先写临时文件，再原子替换，杜绝写出半截 JSON
        fd, tmp = tempfile.mkstemp(dir=str(path.parent), suffix=".tmp")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                f.write(data)
                f.flush()
                os.fsync(f.fileno())
            os.replace(tmp, path)
        except BaseException:
            try:
                os.unlink(tmp)
            except OSError:
                pass
            raise


async def add_word(subject: str, grade: str, unit: str, payload: dict) -> list:
    """向单元追加一个词语，立即返回；元数据补全与音频生成在后台异步完成。"""
    logger.info("添加词语 %s/%s/%s: %s", subject, grade, unit, payload.get("word"))
    # 单元 key 解析：已是新格式(Y/E+序号)则复用，否则生成新序号并把传入名当 name
    if _is_new_style_unit(unit):
        unit_key = unit
        # 已有单元：不要覆盖原显示名（避免把文件名 Y0001 写进 name）
        display_name = None
    else:
        unit_key = _next_unit_key(subject, grade)
        display_name = unit  # 新建单元时传入的中文名作为备注/名称
    path = unit_path(subject, grade, unit_key)
    path.parent.mkdir(parents=True, exist_ok=True)
    async with _unit_lock(subject, grade, unit_key):
        words = get_words(subject, grade, unit_key)
        word = {"id": _next_id(words), "word": (payload.get("word") or "").strip()}
        if subject == "chinese":
            # 拼音本地即可生成（不联网），保持即时
            py = (payload.get("pinyin") or "").strip()
            word["pinyin"] = py or auto_pinyin(word["word"])
            word["translation"] = (payload.get("translation") or "").strip()
        else:
            # 英语：翻译/音标需联网，先占位，后台补全（不阻塞添加响应）
            tr = (payload.get("translation") or "").strip()
            ph = (payload.get("phonetic") or "").strip()
            word["translation"] = tr
            word["phonetic"] = ph
        words.append(word)
        # name=None 时 _save 会保留文件原有 name，不覆盖
        _save(path, words, name=display_name)
        # 仅新建单元时记录显示名；已有单元保持原名称不变
        if display_name is not None:
            try:
                database.set_unit_name(subject, grade, unit_key, display_name)
            except Exception:
                pass
    # 后台异步：补全元数据（仅英语需要联网）+ 生成音频，互不阻塞添加
    asyncio.create_task(_complete_word(subject, grade, unit_key, word))
    return words


async def add_words(subject: str, grade: str, unit: str, items: list) -> list:
    """向单元批量追加多个词语（去空、去重），立即返回；元数据与音频后台补全。

    单元文件名采用新格式：语文 Y + 序号、英语 E + 序号（如 Y0001 / E0001），
    按加入时间排序。传入的 unit 若已是新格式则复用，否则视为「备注/名称」，
    生成新序号文件名并把该名写入 JSON 的 name 字段。
    """
    logger.info("批量添加词语 %s/%s/%s: 输入 %d 个", subject, grade, unit, len(items))
    # 解析单元 key 与显示名
    if _is_new_style_unit(unit):
        unit_key = unit
        # 已有单元：不要覆盖原显示名（避免把文件名 Y0001 写进 name）
        display_name = None
    else:
        unit_key = _next_unit_key(subject, grade)
        display_name = unit  # 新建单元时传入的中文名作为备注/名称
    path = unit_path(subject, grade, unit_key)
    path.parent.mkdir(parents=True, exist_ok=True)
    async with _unit_lock(subject, grade, unit_key):
        words = get_words(subject, grade, unit_key)

        def _norm(x):
            return (x or "").strip()

        seen = {w.get("word") for w in words}
        added = []
        for raw in items:
            # 支持 "词语" 字符串 或 {"word": "词语", "translation": "释义"}
            if isinstance(raw, dict):
                w = _norm(raw.get("word"))
                trans = (raw.get("translation") or "").strip()
            else:
                w = _norm(raw)
                trans = ""
            if not w or w in seen:
                continue
            seen.add(w)
            word = {"id": _next_id(words), "word": w}
            if subject == "chinese":
                word["pinyin"] = auto_pinyin(w)
                word["translation"] = trans
            else:
                # 英语：用户传入的注释（translation）直接保留；
                # 音标先占位，后台联网补全。注释不覆盖用户填写内容。
                word["translation"] = trans
                word["phonetic"] = ""
            words.append(word)
            added.append(word)
        # name=None 时 _save 会保留文件原有 name，不覆盖
        _save(path, words, name=display_name)
        # 仅新建单元时记录显示名；已有单元保持原名称不变
        if display_name is not None:
            try:
                database.set_unit_name(subject, grade, unit_key, display_name)
            except Exception:
                pass
    # 后台一次性补全所有新词的元数据并生成音频（不阻塞添加响应）
    if added:
        asyncio.create_task(_complete_words(subject, grade, unit_key, added))
    return words


async def _complete_word(subject: str, grade: str, unit: str, word: dict) -> None:
    """后台补全单条词语的元数据（英语翻译/音标）并生成音频。"""
    _progress_start(subject, grade, unit, 1)
    if subject == "english" and (not word.get("translation") or not word.get("phonetic")):
        try:
            if not word.get("translation"):
                word["translation"] = await asyncio.to_thread(translator.en_to_zh, word["word"], True) or ""
            if not word.get("phonetic"):
                word["phonetic"] = await asyncio.to_thread(translator.en_phonetic, word["word"], True) or ""
        except Exception as exc:
            logger.error("补全元数据失败 %s/%s/%s [%s]: %s", subject, grade, unit, word.get("word", ""), exc)
        # 写回补全后的元数据（加锁，避免与并发请求/后台任务交错写回丢词）
        async with _unit_lock(subject, grade, unit):
            path = unit_path(subject, grade, unit)
            cur = get_words(subject, grade, unit)
            for w in cur:
                if w.get("id") == word.get("id"):
                    w["translation"] = word.get("translation", "")
                    w["phonetic"] = word.get("phonetic", "")
                    break
            _save(path, cur)
    await _ensure_audio(subject, grade, unit, word)
    _progress_tick(subject, grade, unit, phase="audio")
    _progress_finish(subject, grade, unit)


async def _complete_words(subject: str, grade: str, unit: str, added: list) -> None:
    """后台批量补全新词的元数据并生成音频（整单元一次写回，避免并发写冲突）。"""
    _progress_start(subject, grade, unit, len(added))
    path = unit_path(subject, grade, unit)
    if subject == "english":
        try:
            for w in added:
                if not w.get("translation"):
                    w["translation"] = await asyncio.to_thread(translator.en_to_zh, w["word"], True) or ""
                if not w.get("phonetic"):
                    w["phonetic"] = await asyncio.to_thread(translator.en_phonetic, w["word"], True) or ""
        except Exception as exc:
            logger.error("批量补全元数据失败 %s/%s/%s: %s", subject, grade, unit, exc)
        # 一次性写回补全后的元数据（加锁）
        async with _unit_lock(subject, grade, unit):
            cur = get_words(subject, grade, unit)
            by_id = {w.get("id"): w for w in added}
            for w in cur:
                if w.get("id") in by_id:
                    src = by_id[w.get("id")]
                    w["translation"] = src.get("translation", "")
                    w["phonetic"] = src.get("phonetic", "")
            _save(path, cur)
    elif subject == "chinese":
        # 中文：注释由 AI 异步生成，与英语对称写回文件
        try:
            for w in added:
                if not w.get("translation"):
                    w["translation"] = await asyncio.to_thread(translator.zh_definition, w["word"], True)
                    w["translation"] = (w["translation"] or {}).get("definition", "") or ""
        except Exception as exc:
            logger.error("中文补全注释失败 %s/%s/%s: %s", subject, grade, unit, exc)
        async with _unit_lock(subject, grade, unit):
            cur = get_words(subject, grade, unit)
            by_id = {w.get("id"): w for w in added}
            for w in cur:
                if w.get("id") in by_id:
                    w["translation"] = by_id[w.get("id")].get("translation", "")
            _save(path, cur)
    # 逐个生成音频（已存在则跳过），生成后统一写回文件名，避免每词全量读写 JSON
    async with _unit_lock(subject, grade, unit):
        for w in added:
            await _ensure_audio(subject, grade, unit, w, write_back=False)
            _progress_tick(subject, grade, unit, phase="audio")
        # 收尾统一写回：批量更新 audio 字段，仅一次 _save（P3 性能优化）
        cur = get_words(subject, grade, unit)
        changed = False
        for w in added:
            fname = _audio_filename(w)
            target = next((x for x in cur if x.get("id") == w.get("id")), None)
            if target is not None and target.get("audio") != fname:
                target["audio"] = fname
                changed = True
        if changed:
            _save(path, cur)
    logger.info("后台补全完成 %s/%s/%s: %d 个词语", subject, grade, unit, len(added))
    _progress_finish(subject, grade, unit)


async def _ensure_audio(subject: str, grade: str, unit: str, word: dict, write_back: bool = True) -> None:
    """为单个词语生成语音音频（若尚未生成），音频与 JSON 同目录存放。失败时静默忽略。

    生成成功后把音频文件名字段写回单元 JSON，便于维护与排查。

    write_back=False 时仅生成音频、不写回 JSON（由调用方批量统一写回，避免
    每词各做一次全量读写的性能浪费，见 _complete_words）。

    注意：必须把 audio 字段写回到「磁盘上反序列化出来的同一个 word 对象」，
    否则仅修改传入引用的字段会被后续 get_words() 重读覆盖，导致 JSON 的
    audio 始终为空、前端不渲染音频卡片。
    """
    word_text = word.get("word", "")
    fname = _audio_filename(word)
    wid = word.get("id")
    audio_path = _audio_file_path(subject, grade, unit, word)
    try:
        if not (audio_path.exists() and audio_path.stat().st_size > 0):
            await tts.generate_audio_opus(word_text, _voice_for(subject), audio_path)
        if write_back and audio_path.exists() and audio_path.stat().st_size > 0:
            # 写回：定位磁盘上的同一 word 对象并修改，避免引用错位导致改动丢失
            async with _unit_lock(subject, grade, unit):
                cur = get_words(subject, grade, unit)
                target = next((w for w in cur if w.get("id") == wid), None)
                if target is None:
                    target = word  # 兜底：极端情况下退化为改传入引用
                if target.get("audio") != fname:
                    target["audio"] = fname
                    _save(unit_path(subject, grade, unit), cur)
    except Exception as exc:  # 网络异常等：交由前端浏览器 TTS 兜底
        logger.error("音频生成失败 %s/%s/%s [%s]: %s", subject, grade, unit, word_text, exc)


async def update_word(subject: str, grade: str, unit: str, word_id: int, payload: dict) -> list:
    """修改单元中某个词语。

    日志只记录「实际会生效」的字段，并按学科用正确的中文名称：
    中文 -> 拼音、注释；英语 -> 音标、注释。避免英语误显示「拼音」。
    """
    # 仅当字段在本学科允许且值不为 None 时才算作改动
    changed: dict[str, str] = {}
    if payload.get("word") is not None:
        changed["word"] = "词语"
    if subject == "chinese" and payload.get("pinyin") is not None:
        changed["pinyin"] = "拼音"
    if payload.get("translation") is not None:
        changed["translation"] = "注释"
    if subject == "english" and payload.get("phonetic") is not None:
        changed["phonetic"] = "音标"

    async with _unit_lock(subject, grade, unit):
        path = unit_path(subject, grade, unit)
        words = get_words(subject, grade, unit)
        for w in words:
            if w.get("id") == word_id:
                if "word" in changed:
                    w["word"] = payload["word"].strip()
                if subject == "chinese" and "pinyin" in changed:
                    w["pinyin"] = payload["pinyin"].strip()
                if "translation" in changed:
                    w["translation"] = payload["translation"].strip()
                if subject == "english" and "phonetic" in changed:
                    w["phonetic"] = payload["phonetic"].strip()
                break
        _save(path, words)
    logger.info(
        "修改词语 %s/%s/%s id=%s: 更新%s",
        subject, grade, unit, word_id,
        "、".join(changed.values()) or "无字段",
    )
    return words


async def delete_word(subject: str, grade: str, unit: str, word_id: int) -> list:
    """删除单元中某个词语，并同步删除其音频缓存文件。"""
    logger.info("删除词语 %s/%s/%s id=%s", subject, grade, unit, word_id)
    async with _unit_lock(subject, grade, unit):
        path = unit_path(subject, grade, unit)
        all_words = get_words(subject, grade, unit)
        target = next((w for w in all_words if w.get("id") == word_id), None)
        # 删除对应的音频缓存文件（优先用 JSON 记录的 audio 字段，否则按词名推算）
        if target:
            audio_file = _audio_file_path(subject, grade, unit, target)
            if audio_file.exists():
                try:
                    audio_file.unlink()
                except OSError:
                    pass
        words = [w for w in all_words if w.get("id") != word_id]
        _save(path, words)
    return words


def _remove_word_audio(subject: str, word: str, grade: str = "", unit: str = "") -> None:
    """删除某个词语对应的音频缓存文件（与 JSON 同目录）。

    仅按该 subject 实际使用的 voice（与生成音频时一致，见 _voice_for）精确删除，
    不会波及其他卡片的音频。
    """
    if not (grade and unit):
        return
    audio_file = _audio_file_path(subject, grade, unit, word)
    if audio_file.exists():
        try:
            audio_file.unlink()
        except OSError:
            pass


async def delete_unit(subject: str, grade: str, unit: str) -> bool:
    """删除整个单元（删除单元目录：含词语 JSON 与所有音频），并同步删除数据库元数据。
    若该年级下再无其它单元（空目录），自动删除空年级目录并清理名称记录。
    使用与 add_words/rename_unit 相同的单元锁，避免并发读写竞态。"""
    logger.info("删除单元 %s/%s/%s", subject, grade, unit)
    async with _unit_lock(subject, grade, _safe_name(unit)):
        unit_dir = config.SUBJECT_DATA_DIR[subject] / grade / _safe_name(unit)
        database.delete_unit_meta(subject, grade, _safe_name(unit))
        # 新结构：单元是一个目录，整体删除
        if unit_dir.exists() and unit_dir.is_dir():
            shutil.rmtree(unit_dir, ignore_errors=True)
        else:
            # 兼容旧平铺结构：仅一个 .json 文件
            path = _resolve_unit_path(subject, grade, unit)
            if path.exists():
                path.unlink()
            else:
                return False
        # 删除后检查该年级是否还有其他单元，若为空则删除空年级目录
        grade_dir = config.SUBJECT_DATA_DIR[subject] / grade
        try:
            has_remaining = any(
                (grade_dir / child).is_dir() and not (grade_dir / child).name.startswith(".")
                for child in os.listdir(grade_dir)
            ) if grade_dir.exists() else False
        except Exception:
            has_remaining = True
        if grade_dir.exists() and not has_remaining:
            try:
                shutil.rmtree(grade_dir, ignore_errors=True)
                try:
                    database.delete_grade_name(subject, grade)
                except Exception:
                    pass
                logger.info("已自动删除空年级目录: %s/%s", subject, grade)
            except Exception as exc:
                logger.warning("删除空年级目录失败 %s/%s: %s", subject, grade, exc)
        return True


async def rename_unit(subject: str, grade: str, unit: str, new_name: str) -> None:
    """修改单元显示名（JSON 的 name 字段 + 数据库 units.name）。

    注意：仅改「显示名」，不改变单元目录名（即 unit id，如 Y0001），
    避免改动目录导致前端缓存的路径失效或音频文件错位。
    读改写在 per-unit 锁内完成，避免并发写冲突。
    """
    name = (new_name or "").strip()
    if not name:
        raise ValueError("名称不能为空")
    async with _unit_lock(subject, grade, unit):
        path = unit_path(subject, grade, unit)
        words = get_words(subject, grade, unit)  # 读现有词语，保留不变
        _save(path, words, name=name)
        try:
            database.set_unit_name(subject, grade, unit, name)
        except Exception as exc:
            logger.warning("单元名写入数据库失败（已写 JSON）%s/%s/%s: %s", subject, grade, unit, exc)
    logger.info("重命名单元 %s/%s/%s -> %s", subject, grade, unit, name)


def delete_grade(subject: str, grade: str) -> bool:
    """删除整个年级（删除其目录及下所有单元目录与音频，并同步删除数据库元数据）。"""
    logger.info("删除年级 %s/%s", subject, grade)
    grade_dir = config.SUBJECT_DATA_DIR[subject] / grade
    database.delete_grade_meta(subject, grade)
    if grade_dir.exists() and grade_dir.is_dir():
        shutil.rmtree(grade_dir, ignore_errors=True)
        # 若年级目录被清空则尝试移除（非空则不强行）
        if grade_dir.exists() and not any(grade_dir.iterdir()):
            try:
                grade_dir.rmdir()
            except OSError:
                pass
        return True
    return False


async def generate_word_audio(subject: str, grade: str, unit: str, word_id: int) -> bool:
    """为单元中指定词语生成语音（edge-tts），成功返回 True。"""
    async with _unit_lock(subject, grade, unit):
        words = get_words(subject, grade, unit)
        for w in words:
            if w.get("id") == word_id:
                audio_path = _audio_file_path(subject, grade, unit, w)
                ok = await tts.generate_audio_opus(w.get("word", ""), _voice_for(subject), audio_path)
                if ok:
                    w["audio"] = audio_path.name
                    _save(unit_path(subject, grade, unit), words)
                return ok
    return False


async def regenerate_unit_audio(subject: str, grade: str, unit: str) -> dict:
    """批量重新生成整个单元的语音（通常用于更换音色后）。

    - 删除该单元音频目录下所有旧音频文件（不再被新音色复用的旧文件）
    - 按当前设置音色逐个重新生成
    - 返回 {"total": int, "done": int}
    """
    # 清理该单元目录下历史音频文件（单元目录内所有 .opus / .mp3，不影响其他单元）
    unit_dir = config.SUBJECT_DATA_DIR[subject] / grade / _safe_name(unit)
    if unit_dir.exists() and unit_dir.is_dir():
        for pat in ("*.opus", "*.mp3", "*.ogg"):
            for f in unit_dir.glob(pat):
                if f.is_file():
                    try:
                        f.unlink()
                    except OSError:
                        pass
    async with _unit_lock(subject, grade, unit):
        words = get_words(subject, grade, unit)
        if not words:
            return {"total": 0, "done": 0}
        voice = _voice_for(subject)
        _progress_start(subject, grade, unit, len(words))
        done = 0
        for w in words:
            try:
                audio_path = _audio_file_path(subject, grade, unit, w)
                await tts.generate_audio_opus(w.get("word", ""), voice, audio_path)
                w["audio"] = audio_path.name
            except Exception as exc:
                logger.error("重新生成音频失败 %s/%s/%s [%s]: %s", subject, grade, unit, w.get("word", ""), exc)
            done += 1
            _progress_tick(subject, grade, unit, phase="audio")
        _save(unit_path(subject, grade, unit), words)
        _progress_finish(subject, grade, unit)
        return {"total": len(words), "done": done}


# --------------------------------------------------------------------------- #
# 听写次数统计
# --------------------------------------------------------------------------- #
def record_dictation(subject: str, grade: str, unit: str, words: list | None = None) -> dict:
    """记录一次完整听写（整单元词语全部报完），返回最新听写次数、最近听写时间与本次听写的词 id 列表。"""
    unit = _safe_name(unit)
    times = database.increment_dictation_times(subject, grade, unit, words=words)
    last_time = database.get_dictation_last_time(subject, grade, unit)
    dict_words = database.get_dictation_words(subject, grade, unit)
    return {"times": times, "lastDictationTime": last_time, "words": dict_words}


# --------------------------------------------------------------------------- #
# 开始听写
# --------------------------------------------------------------------------- #
def _default_settings() -> dict:
    """从数据库读取听写默认设置，缺失时回退到 config 内存默认值。"""
    def _int(key, fallback):
        v = database.get_setting(key)
        if v is None or v == "":
            return fallback
        try:
            return int(v)
        except ValueError:
            return fallback

    def _bool(key, fallback):
        v = database.get_setting(key)
        if v is None or v == "":
            return fallback
        return v.lower() in ("1", "true", "yes", "on")

    return {
        "count": _int("dictation_count", config.DEFAULT_DICTATION_COUNT),
        "chinese_interval": _int("chinese_interval", config.DEFAULT_PLAY_INTERVAL),
        "english_interval": _int("english_interval", config.DEFAULT_PLAY_INTERVAL),
        "random": _bool("dictation_random", config.DEFAULT_DICTATION_SETTINGS["random"]),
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
        "repeat": _int("dictation_repeat", config.DEFAULT_READ_TIMES),
    }


def _voice_for(subject: str) -> str:
    """从数据库读取 TTS 音色，缺失回退到 config 默认。"""
    if subject == "chinese":
        return database.get_setting("chinese_voice") or config.CHINESE_VOICE
    return database.get_setting("english_voice") or config.ENGLISH_VOICE


async def start_dictation(subject: str, grade: str, unit: str, overrides: dict) -> dict:
    """编排一次听写：应用默认设置（随机/数量/重复），生成语音，返回播放列表。"""
    words = get_words(subject, grade, unit)
    settings = _default_settings()

    count = int(overrides["count"]) if overrides.get("count") is not None else settings["count"]
    default_interval = (
        settings["chinese_interval"]
        if subject == "chinese"
        else settings["english_interval"]
    )
    interval = int(overrides.get("interval") or default_interval)
    default_random = settings["chinese_random"] if subject == "chinese" else settings["english_random"]
    random_order = bool(overrides.get("random") if overrides.get("random") is not None else default_random)
    default_reveal = settings["chinese_reveal"] if subject == "chinese" else settings["english_reveal"]
    reveal = bool(overrides.get("reveal") if overrides.get("reveal") is not None else default_reveal)
    repeat = int(overrides.get("repeat") or settings["repeat"])

    if not words:
        return {
            "words": [],
            "settings": {
                "count": count,
                "interval": interval,
                "random": random_order,
                "reveal": reveal,
                "repeat": repeat,
            },
        }

    pool = list(words)
    if random_order:
        random.shuffle(pool)
    if count and count < len(pool):
        pool = pool[:count]

    voice = _voice_for(subject)

    # 预测每个词的音频 URL（确定性路径），即使尚未生成也先返回，
    # 让前端可以立即开始播放，避免「开始听写」因等待生成而卡住。
    def _predict_url(w: dict) -> str:
        return _audio_url(subject, grade, unit, w)

    def _has_audio(w: dict) -> bool:
        return _audio_file_path(subject, grade, unit, w).exists()

    ordered = []
    for w in pool:
        for r in range(max(1, repeat)):
            ordered.append({
                "id": w.get("id"),
                "word": w["word"],
                "pinyin": w.get("pinyin", ""),
                "translation": w.get("translation", ""),
                "phonetic": w.get("phonetic", ""),
                "audio": _predict_url(w),
                "has_audio": _has_audio(w),
                "round": r + 1,
            })

    # 后台异步生成全部音频（不阻塞返回），前端播放到时通常已就绪；
    # 同时前端也会预取后续词语，进一步保证不卡顿。
    async def _gen_all():
        for w in pool:
            try:
                await tts.generate_audio_opus(w["word"], voice, _audio_file_path(subject, grade, unit, w))
            except Exception as exc:
                logger.error("听写音频后台生成失败 [%s]: %s", w.get("word", ""), exc)
    asyncio.create_task(_gen_all())

    return {
        "words": ordered,
        "settings": {
            "count": count,
            "interval": interval,
            "random": random_order,
            "reveal": reveal,
            "repeat": repeat,
        },
    }
