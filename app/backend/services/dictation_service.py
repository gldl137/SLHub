"""听写业务服务：单元管理、词语增删改、听写编排、设置读写。

持久化：词语/单元/统计全部在 SQLite（database.sqlite）里；data/dictation 目录
只用来存放音频文件（文件名含词 id，静态 URL 为 /audio-static/...）。
历史版本遗留的单元 JSON 会在启动时自动迁移进数据库（见 migrate_json_units_to_db）。
所有路径与参数均来自 config，避免业务代码硬编码。
"""
from __future__ import annotations

import json
import os
import random
import asyncio
import tempfile
import shutil
from pathlib import Path
from urllib.parse import quote

from pypinyin import pinyin as _pypinyin

import config
import database
import modules.tts as tts
import modules.translate as translator
from logutil import logger


# per-unit 异步锁：保证「读库 -> 修改 -> 写库」这一整段不会被其他协程
# （请求线程或后台补全任务）穿插。asyncio.Lock 在同一事件循环内串行化，
# 正好覆盖 add_words 与 _complete_words 等后台任务交错写回导致丢词的问题。
_UNIT_ASYNC_LOCKS: dict[str, asyncio.Lock] = {}

# 后台任务强引用集合：asyncio.create_task 的返回值若无人持有，
# 可能被 GC 中途回收，导致音频生成/元数据补全静默中断
_BG_TASKS: set = set()


def _spawn_bg(coro) -> None:
    """创建后台任务并持有强引用，结束时自动移除；异常记录到日志。"""
    task = asyncio.create_task(coro)

    def _done(t: asyncio.Task) -> None:
        _BG_TASKS.discard(t)
        if not t.cancelled() and t.exception() is not None:
            logger.error("后台任务异常: %s", t.exception())

    task.add_done_callback(_done)
    _BG_TASKS.add(task)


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

    单元 id 现在由数据库 units 表维护（Y0001 / E0001），这里取该年级下
    已有单元 id 的最大序号 +1。
    """
    prefix = _UNIT_PREFIX.get(subject, "U")
    max_seq = 0
    try:
        for unit_id in database.list_unit_ids(subject, grade):
            stem = str(unit_id)
            if len(stem) > 1 and stem[0] == prefix and stem[1:].isdigit():
                max_seq = max(max_seq, int(stem[1:]))
    except Exception as exc:
        logger.warning("读取单元序号失败 %s/%s: %s", subject, grade, exc)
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
    """返回某单元「历史 JSON 文件」路径（词语已改存数据库）。

    现在只用它定位单元目录（音频存放位置）以及历史数据迁移；
    返回值所在目录即该单元的音频目录（见 _audio_dir）。
    """
    return _resolve_unit_path(subject, grade, unit)


def ensure_dirs() -> None:
    """确保数据目录存在，并把历史单元 JSON 目录化后导入数据库。

    词语现在存在 SQLite（words 表），data/dictation 下的目录只用来放音频；
    这里做两件事：旧平铺 JSON -> 单元目录；单元 JSON -> 数据库（成功后改名留档）。
    """
    for d in config.SUBJECT_DATA_DIR.values():
        d.mkdir(parents=True, exist_ok=True)
    config.PREVIEW_DIR.mkdir(parents=True, exist_ok=True)
    _migrate_json_to_dirs()
    migrate_json_units_to_db()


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
                        _write_json_file(new_path, {"name": name, "words": data})
                    elif isinstance(data, dict):
                        data.setdefault("name", name)
                        _write_json_file(new_path, data)
                    if new_path.exists() and old_path.resolve() != new_path.resolve():
                        old_path.unlink(missing_ok=True)
                    try:
                        database.set_unit_name(subject, grade, unit_key, name)
                    except Exception:
                        pass
                    logger.debug("目录化单元 %s/%s/%s -> %s/", subject, grade, stem, unit_key)
                except Exception as exc:
                    logger.error("目录化单元失败 %s/%s/%s: %s", subject, grade, stem, exc)


def migrate_json_units_to_db() -> None:
    """把磁盘上遗留的单元 JSON 一次性导入数据库（词语主体存储已改为 SQLite）。

    扫描 {subject}/{grade}/{unit}/{unit}.json（以及旧平铺 {subject}/{grade}/{unit}.json）：
      - units 表登记单元与显示名；
      - words 表写入词语（保留原 id 与顺序，音频文件名沿用 id 前缀，故无需改名）；
      - 成功后把 JSON 改名为 {unit}.json.migrated 留档，避免重复导入；
      - 音频文件原地不动（静态 URL /audio-static/... 保持不变）。
    整个过程幂等：已迁移过的单元不会二次写入。
    """
    for subject, base in config.SUBJECT_DATA_DIR.items():
        if not base.exists():
            continue
        try:
            grades = sorted(p.name for p in base.iterdir() if p.is_dir())
        except OSError as exc:
            logger.error("扫描数据目录失败 %s: %s", subject, exc)
            continue
        for grade in grades:
            grade_dir = base / grade
            try:
                children = sorted(grade_dir.iterdir())
            except OSError as exc:
                logger.error("扫描年级目录失败 %s/%s: %s", subject, grade, exc)
                continue
            for child in children:
                if child.is_dir():
                    json_path = child / f"{child.name}.json"
                    unit_key = child.name
                elif child.suffix == ".json":
                    json_path = child
                    unit_key = child.stem
                else:
                    continue
                if not json_path.exists():
                    continue
                try:
                    data = _load(json_path)
                except Exception as exc:
                    logger.error("读取单元 JSON 失败 %s: %s", json_path, exc)
                    continue
                if isinstance(data, list):
                    words, name = data, unit_key
                elif isinstance(data, dict):
                    words, name = data.get("words") or [], (data.get("name") or unit_key)
                else:
                    words, name = [], unit_key

                words = [w for w in words if isinstance(w, dict) and str(w.get("word") or "").strip()]
                try:
                    database.ensure_unit_row(subject, grade, unit_key)
                    if name and name != unit_key:
                        database.set_unit_name(subject, grade, unit_key, name)
                    if words and not database.count_unit_words(subject, grade, unit_key):
                        database.replace_unit_words(subject, grade, unit_key, words)
                    if isinstance(data, dict) and data.get("check_status"):
                        database.set_unit_progress(
                            subject, grade, unit_key, check_status=str(data.get("check_status"))
                        )
                    # 留档：改名为 .json.migrated，之后不再被扫描
                    migrated = json_path.with_name(json_path.name + ".migrated")
                    if not migrated.exists():
                        json_path.replace(migrated)
                    logger.debug(
                        "单元已导入数据库 %s/%s/%s: %d 个词语", subject, grade, unit_key, len(words)
                    )
                except Exception as exc:
                    logger.error("导入单元到数据库失败 %s/%s/%s: %s", subject, grade, unit_key, exc)


# 注：早期版本曾把音频放在 data/temp/audio 下，现已统一与单元 JSON 同目录存放，
# 旧音频迁移逻辑（_migrate_audio_into_unit_dirs）已完成历史使命，移除。


# --------------------------------------------------------------------------- #
# 单元管理
# --------------------------------------------------------------------------- #
def _load_unit_name(subject: str, grade: str, unit: str) -> str:
    """读取单元显示名（数据库 units.name 是唯一真源，缺失时回退到 unit key）。"""
    try:
        name = database.get_unit_name(subject, grade, unit)
        if name:
            return name
    except Exception as exc:
        logger.warning("读取单元名失败 %s/%s/%s: %s", subject, grade, unit, exc)
    return unit


def _parse_words_json(raw) -> list:
    """把数据库里存的「最近听写词 id」JSON 文本还原成列表（容错）。"""
    if not raw:
        return []
    if isinstance(raw, list):
        return raw
    try:
        data = json.loads(raw)
        return data if isinstance(data, list) else []
    except (TypeError, ValueError):
        return []


def _audio_count_map(subject: str) -> dict:
    """一次算出某科目每个单元「实际存在音频文件」的词数，key=(grade, unit)。

    不能直接看 words.audio_file 列：听写开始时后台批量生成的音频只落文件、
    不写该列，历史迁移数据也可能为空，导致卡片一直显示「音频 0 / N」。
    判定与播放/URL 生成用的 _audio_file_path 完全一致。
    取数一次查全科目词语（而非逐单元查库），只有文件 stat 是逐词的。
    """
    counts: dict = {}
    try:
        rows = database.list_words_brief(subject)
    except Exception as exc:
        logger.warning("统计音频数量失败 %s: %s", subject, exc)
        return counts
    for row in rows:
        key = (str(row.get("grade_id") or ""), str(row.get("unit_id") or ""))
        probe = {
            "id": row.get("word_id"),
            "word": row.get("word") or "",
            "audio": row.get("audio_file") or "",
        }
        try:
            if _audio_file_path(subject, key[0], key[1], probe).exists():
                counts[key] = counts.get(key, 0) + 1
        except Exception:
            continue
    return counts


def list_units() -> dict:
    """返回所有科目的年级与单元结构（全部来自数据库，一次查询取词数与听写统计）。"""
    result: dict = {}
    for subject in config.SUBJECT_DATA_DIR:
        try:
            unit_rows = database.list_units_with_stats(subject)
        except Exception as exc:
            logger.error("读取单元列表失败 %s: %s", subject, exc)
            unit_rows = []

        # 每个单元的音频数量一次性算好（避免逐单元查库 + 逐词 stat 的 N+1）
        audio_map = _audio_count_map(subject)

        grouped: dict[str, list] = {}
        for row in unit_rows:
            grouped.setdefault(str(row.get("grade_id") or ""), []).append(row)

        grades = []
        try:
            grade_ids = database.list_grade_ids(subject)
        except Exception as exc:
            logger.error("读取年级列表失败 %s: %s", subject, exc)
            grade_ids = sorted(grouped.keys())

        for grade in grade_ids:
            units = []
            grade_count = 0
            for row in grouped.get(grade, []):
                cnt = int(row.get("word_count") or 0)
                grade_count += cnt
                unit_id = str(row.get("unit_id") or "")
                units.append({
                    "id": row.get("unit_id"),
                    "name": row.get("name") or row.get("unit_id"),
                    "count": cnt,
                    # 音频数以磁盘实际文件为准（后台生成/听写时生成的音频不写 audio_file 列）
                    "audioCount": audio_map.get((grade, unit_id), 0),
                    "listenCount": int(row.get("times") or 0),
                    "studyCount": int(row.get("study_times") or 0),
                    "lastDictationTime": row.get("last_time"),
                    "lastDictationWords": _parse_words_json(row.get("words")),
                    # 听写判定状态：'' 未判定 / 'pass' 合格 / 'fail' 重听
                    # 前端据此把「合格」的卡片排到列表后面
                    "checkStatus": row.get("check_status") or "",
                })
            if not units:
                continue
            grades.append({
                "id": grade,
                "name": database.get_grade_name(subject, grade),
                "units": units,
                "count": grade_count,
            })
        result[subject] = grades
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
    """返回某单元音频的存放目录（{subject}/{grade}/{unit}/）。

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
    """返回某个词语音频的可访问 URL（/audio-static/{subject}/{rel}）。

    目录落盘规则：grade 用原始值、unit 用 _safe_name（见 _resolve_unit_path）；
    URL 段必须与磁盘目录一一对应，故按同样规则拼接并逐段 quote
    （此前 grade 侧做了 _safe_name 而目录用原始值，含空格/特殊字符的年级会 404）。
    """
    fname = _audio_filename(word)
    rel = f"{quote(str(grade), safe='')}/{quote(_safe_name(unit), safe='')}/{quote(fname, safe='')}"
    return f"{config.AUDIO_URL_PREFIX}/{subject}/{rel}"


def get_words(subject: str, grade: str, unit: str, with_audio: bool = False) -> list:
    """读取某单元的词语列表（来自数据库 words 表，按显示顺序）。

    audio 字段：有音频时为文件名（如 1_绿毯.opus），没有则不返回该字段。
    with_audio=True 时，再额外附加 has_audio 与可直接播放的 audio URL。
    """
    rows = database.get_unit_words(subject, grade, unit)
    words: list = []
    for row in rows:
        item = {"id": row.get("id"), "word": row.get("word") or ""}
        if subject == "chinese":
            item["pinyin"] = row.get("pinyin") or ""
        else:
            item["phonetic"] = row.get("phonetic") or ""
        item["translation"] = row.get("translation") or ""
        audio_file = (row.get("audio_file") or "").strip()
        if audio_file:
            item["audio"] = audio_file
        words.append(item)

    if with_audio:
        for w in words:
            if not isinstance(w, dict):
                continue
            # 直接用受隔离校验的完整路径判定，确保与写入位置完全一致
            p = _audio_file_path(subject, grade, unit, w)
            exists = p.exists()
            w["has_audio"] = exists
            # 统一走 _audio_url：URL 段必须与磁盘目录规则一致（grade 用原始值、逐段 quote）。
            # 此前这里单独拼成 _safe_name(grade)，年级名含空格/特殊字符时会 404。
            w["audio"] = _audio_url(subject, grade, unit, w) if exists else ""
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
    except Exception as exc:
        logger.warning("读取检查状态失败 %s/%s/%s: %s", subject, grade, unit, exc)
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
    except Exception as exc:
        logger.warning("读取学习进度失败 %s/%s/%s: %s", subject, grade, unit, exc)
        return {"check_status": "", "mastered": [], "heard": [], "study_fail": "", "study_times": 0}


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
        return {
            "check_status": check_status or "",
            "mastered": mastered or [],
            "heard": heard or [],
            "study_fail": study_fail or "",
            "study_times": 0,
        }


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
            logger.debug("刷新元数据跳过：单元为空 %s/%s/%s", subject, grade, unit)
            return words
        logger.debug("开始刷新元数据：%s/%s/%s，共 %d 个词语", subject, grade, unit, len(words))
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
        logger.debug("刷新元数据完成：%s/%s/%s", subject, grade, unit)
        return words


def _load(path: Path) -> list | dict:
    """读取单元 JSON 文件，返回原始结构（dict 或 list）。

    仅用于历史数据迁移（迁移进数据库后文件会改名为 .json.migrated）。
    兼容两种结构：新结构 {"name":..., "words":[...]} 与旧结构纯 list。
    """
    import json as _json
    text = Path(path).read_text(encoding="utf-8")
    return _json.loads(text)


def _unit_coords_from_path(path: Path) -> tuple[str, str, str]:
    """从单元 JSON 路径反解 (subject, grade, unit)。

    兼容两种历史布局：
      {subject}/{grade}/{unit}/{unit}.json（单元目录结构）
      {subject}/{grade}/{unit}.json（旧平铺结构）
    """
    p = Path(path).resolve()
    for subject, base in config.SUBJECT_DATA_DIR.items():
        try:
            rel = p.relative_to(Path(base).resolve())
        except ValueError:
            continue
        parts = rel.parts
        if len(parts) >= 3:
            return subject, parts[-3], parts[-2]
        if len(parts) == 2:
            return subject, parts[0], Path(parts[1]).stem
    raise ValueError(f"无法识别的单元路径：{path}")


def _save(path: Path, words: list, name: str | None = None, check_status: str | None = None) -> None:
    """把整份词语列表写回该单元（数据库 words 表，单事务）。

    path 仍是历史签名里的「单元 JSON 路径」，这里反解出 subject/grade/unit 后落库，
    因此所有老调用点无需改动。name 不为 None 时同时更新单元显示名；
    check_status 已废弃（状态存在 dictation_stats 表），保留参数只为兼容。
    """
    subject, grade, unit = _unit_coords_from_path(path)
    database.replace_unit_words(subject, grade, unit, words)
    if name is not None:
        database.set_unit_name(subject, grade, unit, name)
    else:
        # 首次写入时确保 units 表里有这条单元，列表才看得到
        database.ensure_unit_row(subject, grade, unit)


def _write_json_file(path: Path, payload: dict) -> None:
    """原子写一个 JSON 文件（仅历史数据迁移时使用）。"""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=str(path.parent), suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(json.dumps(payload, ensure_ascii=False, indent=2))
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


async def add_word(subject: str, grade: str, unit: str, payload: dict) -> tuple[list, str]:
    """向单元追加一个词语，立即返回；元数据补全与音频生成在后台异步完成。

    返回 (整个单元的词表, 合并到的单元 key)。第二个元素非空表示这次是并入已有同名单元。
    """
    logger.info("添加词语 %s/%s/%s: %s", subject, grade, unit, payload.get("word"))
    # 单元 key 解析：新格式(Y/E+序号)直接复用；手填名称则先找同名单元（同名合并），
    # 找不到才新建并把该名称作为显示名
    unit_key, display_name, merged = _resolve_unit_key_for_write(subject, grade, unit)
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
    _spawn_bg(_complete_word(subject, grade, unit_key, word))
    return words, (unit_key if merged else "")


async def add_words(subject: str, grade: str, unit: str, items: list) -> tuple[list, str]:
    """向单元批量追加多个词语（去空、去重），立即返回；元数据与音频后台补全。

    单元文件名采用新格式：语文 Y + 序号、英语 E + 序号（如 Y0001 / E0001），
    按加入时间排序。传入的 unit 若已是新格式则复用；若是手填名称，则本年级已有
    同名单元时直接并入（不再重复建卡片），没有才新建。

    返回 (整个单元的词表, 合并到的单元 key)；第二个元素非空表示本次是并入同名单元。
    """
    logger.info("批量添加词语 %s/%s/%s: 输入 %d 个", subject, grade, unit, len(items))
    # 解析单元 key 与显示名（同名合并在这里完成）
    unit_key, display_name, merged = _resolve_unit_key_for_write(subject, grade, unit)
    path = unit_path(subject, grade, unit_key)
    path.parent.mkdir(parents=True, exist_ok=True)
    async with _unit_lock(subject, grade, unit_key):
        words = get_words(subject, grade, unit_key)

        def _norm(x):
            return (x or "").strip()

        seen = {w.get("word") for w in words}
        added = []
        for raw in items:
            # 支持 "词语" 字符串 或 {"word","pinyin","phonetic","translation"} 对象
            # （前端「添加」与「导入」统一为「词语：拼音/音标：释义」三列）
            if isinstance(raw, dict):
                w = _norm(raw.get("word"))
                trans = (raw.get("translation") or "").strip()
                pinyin = (raw.get("pinyin") or "").strip()
                phonetic = (raw.get("phonetic") or "").strip()
            else:
                w = _norm(raw)
                trans = ""
                pinyin = ""
                phonetic = ""
            if not w or w in seen:
                continue
            seen.add(w)
            word = {"id": _next_id(words), "word": w}
            if subject == "chinese":
                # 用户填了拼音就用用户的，否则自动生成
                word["pinyin"] = pinyin or auto_pinyin(w)
                word["translation"] = trans
            else:
                # 英语：用户传入的注释（translation）与音标直接保留；
                # 缺失的音标/翻译由后台联网补全（不覆盖用户填写内容）
                word["translation"] = trans
                word["phonetic"] = phonetic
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
        _spawn_bg(_complete_words(subject, grade, unit_key, added))
    return words, (unit_key if merged else "")


async def _complete_word(subject: str, grade: str, unit: str, word: dict) -> None:
    """后台补全单条词语的元数据（英语翻译/音标）并生成音频。"""
    _progress_start(subject, grade, unit, 1)
    try:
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
    finally:
        # 必须无条件收尾：中途抛异常（DB 锁/磁盘错误）时若跳过 _progress_finish，
        # 进度会永远挂在「进行中」，前端无限轮询且卡片进度条卡住（内存里残留僵尸任务）
        _progress_finish(subject, grade, unit)


async def _complete_words(subject: str, grade: str, unit: str, added: list) -> None:
    """后台批量补全新词的元数据并生成音频（整单元一次写回，避免并发写冲突）。"""
    _progress_start(subject, grade, unit, len(added))
    try:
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
    finally:
        # 同样必须无条件收尾，避免异常时进度永远停在「进行中」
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
    """删除整个单元：数据库里的词语与元数据、磁盘上的音频目录一并清除。

    若该年级下再无其它单元，自动清理空年级目录与年级名记录。
    使用与 add_words/rename_unit 相同的单元锁，避免并发读写竞态。
    """
    logger.info("删除单元 %s/%s/%s", subject, grade, unit)
    unit_key = _safe_name(unit)
    async with _unit_lock(subject, grade, unit_key):
        unit_dir = config.SUBJECT_DATA_DIR[subject] / grade / unit_key
        existed = database.unit_exists(subject, grade, unit_key) or unit_dir.is_dir()
        if not existed:
            return False
        database.delete_unit_meta(subject, grade, unit_key)
        if unit_dir.exists() and unit_dir.is_dir():
            shutil.rmtree(unit_dir, ignore_errors=True)
        else:
            # 兼容旧平铺结构：残留的 .json 一并清掉
            path = _resolve_unit_path(subject, grade, unit)
            if path.exists():
                path.unlink(missing_ok=True)

        # 该年级下已无任何单元：删除空目录与年级名
        try:
            remaining = database.list_unit_ids(subject, grade)
        except Exception:
            remaining = ["?"]
        grade_dir = config.SUBJECT_DATA_DIR[subject] / grade
        if not remaining:
            try:
                if grade_dir.exists():
                    shutil.rmtree(grade_dir, ignore_errors=True)
                try:
                    database.delete_grade_name(subject, grade)
                except Exception:
                    pass
                logger.debug("已自动删除空年级目录: %s/%s", subject, grade)
            except Exception as exc:
                logger.warning("删除空年级目录失败 %s/%s: %s", subject, grade, exc)
        return True


async def rename_unit(subject: str, grade: str, unit: str, new_name: str) -> None:
    """修改单元显示名（数据库 units.name 单一真源）。

    注意：仅改「显示名」，不改变单元 id（如 Y0001），
    避免改动导致前端缓存的路径失效或音频文件错位。
    """
    name = (new_name or "").strip()
    if not name:
        raise ValueError("名称不能为空")
    try:
        database.set_unit_name(subject, grade, unit, name)
    except Exception as exc:
        logger.error("单元名写入数据库失败 %s/%s/%s: %s", subject, grade, unit, exc)
        raise
    logger.info("重命名单元 %s/%s/%s -> %s", subject, grade, unit, name)


def delete_grade(subject: str, grade: str) -> bool:
    """删除整个年级：数据库里的单元/词语/统计与磁盘上的音频目录一并清除。"""
    logger.info("删除年级 %s/%s", subject, grade)
    grade_dir = config.SUBJECT_DATA_DIR[subject] / grade
    existed = grade_dir.is_dir()
    try:
        if database.list_unit_ids(subject, grade):
            existed = True
    except Exception:
        pass
    database.delete_grade_meta(subject, grade)
    if grade_dir.exists() and grade_dir.is_dir():
        shutil.rmtree(grade_dir, ignore_errors=True)
        if grade_dir.exists() and not any(grade_dir.iterdir()):
            try:
                grade_dir.rmdir()
            except OSError:
                pass
    return existed


def clear_study(subject: str, grade: str, unit: str) -> dict:
    """把单元的学习次数清零（仅计数，不动掌握词语）。

    对应卡片上的「清除学习次数」；掌握词语的清除是另一个入口（词语管理 → 清除掌握词语）。
    """
    database.clear_study_state(subject, grade, unit)
    return {"status": "ok"}


def reorder_grades(subject: str, order: list) -> dict:
    """按前端拖拽后的顺序保存年级排序（编辑模式）。"""
    ids = [str(x) for x in (order or []) if str(x or "").strip()]
    database.set_grade_order(subject, ids)
    return {"order": ids}


def reorder_units(subject: str, grade: str, order: list) -> dict:
    """按前端拖拽后的顺序保存某年级下的单元排序（编辑模式）。"""
    ids = [str(x) for x in (order or []) if str(x or "").strip()]
    database.set_unit_order(subject, grade, ids)
    return {"order": ids}


def merge_grade(subject: str, from_grade: str, to_grade: str) -> dict:
    """把 from 年级合并进 to 年级（两个年级同名时使用）。

    合并规则：
      - from 年级下的单元整体迁到 to 年级，词语 id、音频文件、听写统计全部保留；
      - 单元 id 在 to 年级下已被占用时（如两边都有 Y0001），自动分配新的空闲 id
        （Y0002...），并把该单元的音频目录一起改名，不会覆盖已有单元；
      - 迁移完成后删除 from 年级（数据库记录 + 磁盘空目录）。
    """
    if not from_grade or not to_grade:
        raise ValueError("年级不能为空")
    if from_grade == to_grade:
        raise ValueError("源年级与目标年级相同，无需合并")
    base = config.SUBJECT_DATA_DIR[subject]
    from_units = database.list_unit_ids(subject, from_grade)
    taken = set(database.list_unit_ids(subject, to_grade))
    moved = 0
    prefix = _UNIT_PREFIX.get(subject, "U")

    def _occupied(unit_key: str) -> bool:
        """目标年级下该 unit id 是否已被占用（units 行或残留词语都算）。"""
        if unit_key in taken:
            return True
        try:
            return database.count_unit_words(subject, to_grade, unit_key) > 0
        except Exception:
            return True

    for unit_id in from_units:
        target = unit_id
        # 目标年级下已有同 unit id：分配新的空闲 id，避免覆盖已有单元的词与音频
        if _occupied(target):
            seq = 0
            for key in taken:
                if len(key) > 1 and key[0] == prefix and key[1:].isdigit():
                    seq = max(seq, int(key[1:]))
            seq += 1
            while _occupied(f"{prefix}{seq:04d}"):
                seq += 1
            target = f"{prefix}{seq:04d}"
        # 先落库（词语不丢），再搬磁盘音频目录
        display = database.move_unit_to_grade(subject, from_grade, unit_id, to_grade, target)
        taken.add(target)
        src_dir = base / from_grade / _safe_name(unit_id)
        dst_dir = base / to_grade / _safe_name(target)
        if src_dir.is_dir():
            try:
                dst_dir.parent.mkdir(parents=True, exist_ok=True)
                if dst_dir.exists():
                    # 极端情况（目标目录已存在）：逐个文件并入
                    for child in list(src_dir.iterdir()):
                        shutil.move(str(child), str(dst_dir / child.name))
                    shutil.rmtree(src_dir, ignore_errors=True)
                else:
                    shutil.move(str(src_dir), str(dst_dir))
            except Exception as exc:
                logger.warning(
                    "合并年级时移动音频目录失败 %s/%s/%s -> %s/%s: %s",
                    subject, from_grade, unit_id, to_grade, target, exc,
                )
        else:
            # 兼容旧平铺 JSON 结构：{grade}/{unit}.json
            flat = base / from_grade / f"{_safe_name(unit_id)}.json"
            if flat.exists():
                try:
                    flat.unlink()
                except OSError:
                    pass
        moved += 1
        logger.debug(
            "合并年级：单元 %s/%s/%s -> %s/%s（%s）",
            subject, from_grade, unit_id, to_grade, target, display,
        )
    # 清理源年级残留：数据库年级名/空单元记录 + 已被搬空的目录
    database.delete_grade_meta(subject, from_grade)
    grade_dir = base / from_grade
    if grade_dir.exists():
        try:
            if any(grade_dir.iterdir()):
                # 仍有未迁移内容（如数据库无记录的孤儿音频目录）：保留，避免误删数据
                logger.warning("合并年级：源年级目录仍有内容，已保留 %s", grade_dir)
            else:
                grade_dir.rmdir()
        except OSError as exc:
            logger.warning("合并年级：清理源年级空目录失败 %s: %s", grade_dir, exc)
    logger.info("合并年级完成 %s: %s -> %s，共迁移 %s 个单元", subject, from_grade, to_grade, moved)
    return {"from": from_grade, "to": to_grade, "moved": moved}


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
# 词库导出 / 导入（JSON，供「语文听写」顶部按钮使用）
# --------------------------------------------------------------------------- #
def _export_word(w: dict) -> dict:
    """导出单个词语：「词语 + 拼音/音标 + 释义」，拼音/音标与释义都允许为空。

    中文导出 pinyin、英语导出 phonetic（都为空就不写该字段）；id、audio 等
    运行时字段一律不导出。
    """
    out: dict = {"word": str(w.get("word") or "").strip()}
    pinyin = str(w.get("pinyin") or "").strip()
    phonetic = str(w.get("phonetic") or "").strip()
    if pinyin:
        out["pinyin"] = pinyin
    if phonetic:
        out["phonetic"] = phonetic
    translation = str(w.get("translation") or "").strip()
    if translation:
        out["translation"] = translation
    return out


def _existing_units(subject: str, grade: str) -> dict[str, str]:
    """返回某年级下已存在的单元 {单元id: 显示名}（来自数据库 units 表）。"""
    out: dict[str, str] = {}
    try:
        for unit_id in database.list_unit_ids(subject, grade):
            out[unit_id] = _load_unit_name(subject, grade, unit_id)
    except Exception as exc:
        logger.warning("读取已有单元失败 %s/%s: %s", subject, grade, exc)
    return out


def dumps_wordbank(units: list[dict]) -> str:
    """把词库导出为纯文本（导出格式 = 导入格式，不用任何 JSON 符号）：

        年级；六年级上学期
        名称；第一单元
        蔚蓝：wèi lán：像晴朗天空那样的颜色
        徘徊：在一个地方来回地走

    规则：每个单元前写两行「年级；年级名」「名称；卡片名」（年级和名称各占一行，
    不能写在同一行），空一行分隔单元；一行一个词语，用中文冒号「：」分隔：
      - 有拼音/音标 + 有释义：词语：拼音：释义
      - 没有拼音/音标：词语：释义（省略中间那一列）
      - 只有拼音/音标：词语：拼音
    冒号不会和释义里的中文逗号（如「腿脚不灵便，走路缓慢」）冲突。
    """
    lines: list[str] = []
    for u in units or []:
        lines.append(f"年级；{u.get('grade') or ''}")
        lines.append(f"名称；{u.get('unit') or ''}")
        for w in u.get("words") or []:
            word = str(w.get("word") or "").strip()
            if not word:
                continue
            pron = str(w.get("pinyin") or w.get("phonetic") or "").strip()
            translation = str(w.get("translation") or "").strip()
            if pron and translation:
                lines.append(f"{word}：{pron}：{translation}")
            elif pron:
                lines.append(f"{word}：{pron}")
            elif translation:
                lines.append(f"{word}：{translation}")
            else:
                lines.append(word)
        lines.append("")
    return "\n".join(lines).rstrip() + "\n" if lines else ""


def export_wordbank(subject: str, selections: list[dict]) -> list[dict]:
    """按所选单元导出为统一的「单元数组」（与导入格式完全相同）。

    selections 形如 [{"grade": "二年级下学期", "unit": "Y0001"}, ...]
    返回 [{"grade": 年级名, "unit": 单元名, "words": [{word, pinyin, translation}, ...]}, ...]
    """
    units: list[dict] = []
    for sel in selections or []:
        if not isinstance(sel, dict):
            continue
        grade = str(sel.get("grade") or "").strip()
        unit = str(sel.get("unit") or "").strip()
        if not grade or not unit:
            continue
        words = [
            w for w in (
                _export_word(item)
                for item in get_words(subject, grade, unit)
                if isinstance(item, dict)
            )
            if w["word"]
        ]
        units.append(
            {
                # 年级用目录名（即用户创建时填的名字），导入时直接落回同一目录
                "grade": grade,
                # 单元用显示名：导入时按名称匹配已有卡片，不再依赖内部 Y0001 之类的 id
                "unit": _load_unit_name(subject, grade, unit),
                "words": words,
            }
        )
    return sorted(units, key=lambda u: (str(u["grade"]), str(u["unit"])))


async def _merge_words_into_unit(
    subject: str,
    grade_id: str,
    unit_key: str,
    unit_name: str,
    items: list,
    created: bool,
    batch_seen: set[str] | None = None,
) -> tuple[int, int]:
    """把一批词语合并进单元 JSON（按词语文本去重），返回 (新增数, 跳过数)。

    去重范围：单元里已有的词语 + 本次导入前面单元已经导入过的词语
    （batch_seen 由 import_units 按「年级」维护，同一年级里同一个词只保留第一次出现）。
    单元已存在时保留原有词语的 id / 音频与显示名；新建时写入 unit_name。
    """
    added = 0
    skipped = 0
    async with _unit_lock(subject, grade_id, unit_key):
        path = unit_path(subject, grade_id, unit_key)
        path.parent.mkdir(parents=True, exist_ok=True)
        words = get_words(subject, grade_id, unit_key)
        existing = {str(w.get("word") or "").strip() for w in words if isinstance(w, dict)}
        next_id = _next_id(words)
        for item in items or []:
            if isinstance(item, str):
                text, meta = item.strip(), {}
            elif isinstance(item, dict):
                text, meta = str(item.get("word") or "").strip(), item
            else:
                skipped += 1
                continue
            if not text or text in existing or (batch_seen is not None and text in batch_seen):
                skipped += 1
                continue
            existing.add(text)
            if batch_seen is not None:
                batch_seen.add(text)
            word: dict = {"id": next_id, "word": text}
            next_id += 1
            if subject == "chinese":
                # 拼音优先用文件里写的（可人工纠正多音字），没写就本地 pypinyin 自动生成
                # （纯本地计算、不联网，所以「拼音」在导入文件里是可选的）
                word["pinyin"] = str(meta.get("pinyin") or "").strip() or auto_pinyin(text)
                word["translation"] = str(meta.get("translation") or "")
            else:
                word["phonetic"] = str(meta.get("phonetic") or "")
                word["translation"] = str(meta.get("translation") or "")
            words.append(word)
            added += 1
        # 合并进已有单元时 name 传 None，保留原显示名
        _save(path, words, name=(unit_name if (created and unit_name) else None))
    if created and unit_name:
        try:
            database.set_unit_name(subject, grade_id, unit_key, unit_name)
        except Exception as exc:
            logger.warning("导入写单元名失败 %s/%s/%s: %s", subject, grade_id, unit_key, exc)
    return added, skipped


def _find_unit_by_name(existing_units: dict[str, str], unit_name: str) -> str:
    """按显示名在已有单元里查找（返回单元 id，找不到返回空串）。"""
    if not unit_name:
        return ""
    for uid, uname in existing_units.items():
        if uname == unit_name:
            return uid
    return ""


def _resolve_unit_key_for_write(subject: str, grade: str, unit: str) -> tuple[str, str | None, bool]:
    """把「新建单元 / 追加词语」传入的 unit 解析成单元 key。

    返回 (unit_key, display_name, merged)：
      - 已是新格式（Y0001 / E0001）：直接复用，display_name=None 表示不改显示名；
      - 否则当作手填的单元名：本年级下已有同名单元就合并进去（同名不重复建卡片），
        此时 merged=True、display_name=None（保留原显示名）；
      - 只有确实不存在时才新建，并把该名称作为显示名（merged=False）。
    """
    if _is_new_style_unit(unit):
        return unit, None, False
    name = str(unit or "").strip()
    if name:
        hit = _find_unit_by_name(_existing_units(subject, grade), name)
        if hit:
            logger.info("单元同名合并 %s/%s: 「%s」并入已有单元 %s", subject, grade, name, hit)
            return hit, None, True
    return _next_unit_key(subject, grade), name, False


async def import_words(
    subject: str,
    grade: str,
    unit: str,
    items: list,
    batch_seen: set[str] | None = None,
) -> dict:
    """【简化导入】把一组词语导入到指定「年级 / 单元」，两个名字都由用户手填。

    规则：
      - 年级下已有同名单元：合并进去（按词语去重，原内容与卡片名不变）；
      - 否则新建单元（自动分配 Y/E 序号），卡片名即手填的单元名；
      - items 支持 ["词语", ...] 或 [{"word","pinyin","translation"}, ...]；
      - 词语重复（单元里已有，或本次导入同一批里前面单元已导入过）直接跳过；
      - 不生成音频、不拉取释义（导入后可在词表里按需刷新）。

    返回 {"unit": "Y0001", "unit_name": "第五单元", "created": true, "added": 12, "skipped": 0}
    """
    grade_id = _safe_name(str(grade or "").strip())
    if not grade_id:
        raise ValueError("年级名称不能为空")
    unit_name = str(unit or "").strip()
    if not unit_name:
        raise ValueError("单元名称不能为空")
    if not isinstance(items, list):
        raise ValueError("词语内容格式不正确：应为数组")

    (config.SUBJECT_DATA_DIR[subject] / grade_id).mkdir(parents=True, exist_ok=True)
    existing_units = _existing_units(subject, grade_id)
    unit_key = _find_unit_by_name(existing_units, unit_name)
    created = not unit_key
    if created:
        unit_key = _next_unit_key(subject, grade_id)
    added, skipped = await _merge_words_into_unit(
        subject, grade_id, unit_key, unit_name, items, created, batch_seen
    )
    logger.debug(
        "导入词语完成 %s/%s/%s(%s): 新增 %s，跳过 %s",
        subject, grade_id, unit_key, unit_name, added, skipped,
    )
    return {
        "grade": grade_id,
        "unit": unit_key,
        "unit_name": unit_name,
        "created": created,
        "added": added,
        "skipped": skipped,
    }


async def import_units(subject: str, units: list[dict]) -> dict:
    """导入词库（与导出的「单元数组」格式完全一致，导入导出同一种文件）。

    文件结构：
        [
          {"grade": "二年级下学期", "unit": "第五单元",
           "words": [{"word": "蔚蓝", "pinyin": "wèi lán", "translation": "..."}, ...]},
          ...
        ]

    规则：
      - grade 落目录（不存在自动建）；unit 按卡片名匹配——同名合并（按词语去重、
        原内容与卡片名不变），否则新建卡片并自动分配 Y/E 序号；
      - 词语去重：单元里已有的、以及同一年级里本批文件前面单元已导入过的，
        一律跳过（同一个词只保留第一次出现的那条）；
      - 文件里不写菜单/科目：从哪个菜单导入就属于哪个科目（由调用方传 subject）；
      - 不生成音频、不拉取释义（导入后可在词表里按需刷新）。

    返回 {"units": n, "created_units": n, "added": n, "skipped": n, "grades": ["..."]}
    """
    if not isinstance(units, list):
        raise ValueError("导入文件格式不正确：应为单元数组 [{grade, unit, words}]")

    stat = {"units": 0, "created_units": 0, "added": 0, "skipped": 0, "grades": []}
    # 本次导入已收录的词语，按年级隔离（不同年级的同一个词各自保留）
    batch_seen: dict[str, set[str]] = {}
    for idx, item in enumerate(units):
        if not isinstance(item, dict):
            raise ValueError(f"第 {idx + 1} 项不是对象，应为 {{grade, unit, words}}")
        grade = str(item.get("grade") or "").strip()
        unit = str(item.get("unit") or item.get("name") or "").strip()
        words = item.get("words")
        if not grade:
            raise ValueError(f"第 {idx + 1} 项缺少 grade（年级名）")
        if not unit:
            raise ValueError(f"第 {idx + 1} 项缺少 unit（卡片 / 单元名）")
        if not isinstance(words, list):
            raise ValueError(f"第 {idx + 1} 项缺少 words 数组")
        seen = batch_seen.setdefault(grade, set())
        res = await import_words(subject, grade, unit, words, seen)
        stat["units"] += 1
        stat["added"] += res["added"]
        stat["skipped"] += res["skipped"]
        if res["created"]:
            stat["created_units"] += 1
        if res["grade"] not in stat["grades"]:
            stat["grades"].append(res["grade"])

    logger.info(
        "导入词库完成 %s: 单元 %s（新建 %s）/ 新增 %s 词，跳过重复 %s",
        subject, stat["units"], stat["created_units"], stat["added"], stat["skipped"],
    )
    return stat


# --------------------------------------------------------------------------- #
# 听写次数统计
# --------------------------------------------------------------------------- #
def record_dictation(subject: str, grade: str, unit: str, words: list | None = None) -> dict:
    """记录一次完整听写（整单元词语全部报完），返回最新听写次数、最近听写时间与本次听写的词 id 列表。"""
    unit = _safe_name(unit)
    times = database.increment_dictation_times(subject, grade, unit, words=words)
    # 当日学习流水：供 MQTT 每日汇总播报按科目统计（失败不影响听写记录）
    try:
        count = len(words) if words else database.count_unit_words(subject, grade, unit)
        database.record_daily_study(subject, count)
    except Exception as exc:  # noqa: BLE001
        logger.warning("记录每日学习事件失败(不影响听写): %s", exc)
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
        # 已听写过的词语排到后面（默认开启）
        "seen_last": _bool("dictation_seen_last", True),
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
                "seen_last": bool(settings.get("seen_last")),
            },
        }

    # 累计已听写过的词 id（跨多次听写累积），用于「已听写过的词语排到后面」
    try:
        heard_ids = {str(x) for x in database.get_heard_ids(subject, grade, unit)}
    except Exception as exc:
        logger.warning("读取已听写词 id 失败 %s/%s/%s: %s", subject, grade, unit, exc)
        heard_ids = set()

    pool = list(words)
    if settings.get("seen_last") and heard_ids:
        # 设置开启：把「累计已听写过」的词排到最后，本轮优先报还没听写过的词
        fresh = [w for w in pool if str(w.get("id")) not in heard_ids]
        seen = [w for w in pool if str(w.get("id")) in heard_ids]
        if random_order:
            random.shuffle(fresh)
            random.shuffle(seen)
        pool = fresh + seen
        if fresh:
            logger.debug(
                "已听写词语置后 %s/%s/%s: 未听写 %s 个，已听写 %s 个",
                subject, grade, unit, len(fresh), len(seen),
            )
    elif random_order:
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
                # 是否已经听写过（前端按设置把这类词排到最后）
                "seen": str(w.get("id")) in heard_ids,
            })

    # 后台异步生成全部音频（不阻塞返回），前端播放到时通常已就绪；
    # 同时前端也会预取后续词语，进一步保证不卡顿。
    # 生成成功后把文件名写回 words.audio_file：否则库里永远记不到音频，
    # 卡片统计、导出等只看该字段的地方会误报「音频 0 / N」。
    async def _gen_all():
        got: dict = {}
        for w in pool:
            try:
                path = _audio_file_path(subject, grade, unit, w)
                await tts.generate_audio_opus(w["word"], voice, path)
                if path.exists() and path.stat().st_size > 0:
                    got[w.get("id")] = path.name
            except Exception as exc:
                logger.error("听写音频后台生成失败 [%s]: %s", w.get("word", ""), exc)
        if not got:
            return
        async with _unit_lock(subject, grade, unit):
            # 生成期间单元可能已被删除：此时不能写回，否则会把已删词表"复活"
            try:
                if unit not in database.list_unit_ids(subject, grade):
                    logger.debug("听写音频写回跳过（单元已删除）%s/%s/%s", subject, grade, unit)
                    return
            except Exception:
                pass
            latest = get_words(subject, grade, unit)
            changed = False
            for item in latest:
                name = got.get(item.get("id"))
                if name and not item.get("audio"):
                    item["audio"] = name
                    changed = True
            if changed:
                _save(unit_path(subject, grade, unit), latest)
    _spawn_bg(_gen_all())

    return {
        "words": ordered,
        "settings": {
            "count": count,
            "interval": interval,
            "random": random_order,
            "reveal": reveal,
            "repeat": repeat,
            "seen_last": bool(settings.get("seen_last")),
        },
    }
