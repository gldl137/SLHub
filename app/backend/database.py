"""SQLite 数据库模块（database.sqlite）。

所有业务数据都保存在这里（词语已从单元 JSON 文件迁入 words 表）：

- words：词语本身（词语、拼音/音标、释义、音频文件名），按单元 + 顺序存储
- units：卡片（单元）登记表与显示名（单元是否存在以这张表为准）
- grades：年级显示名
- dictation_stats：每个单元的听写次数、已听词、掌握情况等统计
- favorites：收藏的词语（含音频 URL 快照），在收藏页逐条展示与播放
- 系统设置：不再是数据库表，改为 JSON 文件 data/settings.json（与 database.sqlite 同级）
  （首次启动会自动把旧库 settings 表里的内容迁移过来，之后只读写 JSON）

data/dictation 目录现在只存放音频文件（文件名含词 id，静态 URL 为 /audio-static/...）。

使用 Python 标准库 sqlite3（无需额外依赖）。数据量小，直接在请求内同步读写。
"""
from __future__ import annotations

import base64
import hashlib
import json
import os
import shutil
import sqlite3
import threading
from pathlib import Path

import config

# --------------------------------------------------------------------------- #
# 敏感字段加密（API Key 等）
# --------------------------------------------------------------------------- #
# 采用 Fernet 对称加密（AES-128-CBC + HMAC-SHA256），避免 API Key 明文落库。
# 密钥解析顺序：
#   1) 环境变量 SLHUB_SECRET_KEY（推荐：部署时注入随机 32 字节 base64 串）
#   2) 回退到基于本机信息的「设备级密钥」（非高安全，仅避免明文存储）
# 任意密钥变更后，旧密文将无法解密 —— 此时读取返回 None，前端会提示重新填写。
try:
    from cryptography.fernet import Fernet

    _HAS_FERNET = True
except ImportError:  # 极少数环境未安装，降级为明文 + 警告
    _HAS_FERNET = False

_SESSION_KEY: bytes | None = None  # 运行时解析出的 Fernet key（bytes）


def _derive_fernet_key() -> bytes:
    """返回可用的 Fernet key（缓存到 _SESSION_KEY）。

    优先用环境变量 SLHUB_SECRET_KEY；缺失则基于主机名+安装路径派生一个
    稳定的设备级密钥（仅用于「避免明文」，不应对抗离线攻击）。
    """
    global _SESSION_KEY
    if _SESSION_KEY is not None:
        return _SESSION_KEY

    env = os.environ.get("SLHUB_SECRET_KEY", "").strip()
    if env:
        # 支持两种形式：直接是 32 字节 base64（Fernet 标准），或任意字符串（派生）
        try:
            # 校验是否为合法 Fernet key
            Fernet(env.encode() if isinstance(env, str) else env)
            _SESSION_KEY = env.encode() if isinstance(env, str) else env
            return _SESSION_KEY
        except Exception:
            # 任意字符串：用 SHA256 派生 32 字节并 base64
            digest = hashlib.sha256(env.encode("utf-8")).digest()
            _SESSION_KEY = base64.urlsafe_b64encode(digest)
            return _SESSION_KEY

    # 回退：设备级密钥（不稳定环境/容灾用，非高安全）
    seed = f"{os.getenv('COMPUTERNAME', '')}{os.getenv('HOSTNAME', '')}{config.DATA_DIR}".encode("utf-8")
    digest = hashlib.sha256(seed).digest()
    _SESSION_KEY = base64.urlsafe_b64encode(digest)
    return _SESSION_KEY


def _encrypt_secret(plain: str) -> str:
    """加密敏感文本，返回可安全存储的 base64 字符串（带前缀标识算法）。

    降级模式（无 cryptography 库）直接返回原文并打日志告警。
    """
    if not _HAS_FERNET:
        import logutil
        logutil.logger.warning("[Secret] 未安装 cryptography，敏感字段将以明文存储，请尽快安装")
        return plain
    token = Fernet(_derive_fernet_key()).encrypt(plain.encode("utf-8"))
    return "fernet:" + token.decode("utf-8")


def _decrypt_secret(cipher: str) -> str:
    """解密 _encrypt_secret 生成的密文；失败（密钥变更/损坏）返回空字符串。"""
    if not cipher:
        return ""
    if not cipher.startswith("fernet:"):
        # 旧数据或降级明文：原样返回（兼容迁移）
        return cipher
    if not _HAS_FERNET:
        import logutil
        logutil.logger.warning("[Secret] 未安装 cryptography，无法解密敏感字段")
        return ""
    try:
        token = cipher[len("fernet:"):].encode("utf-8")
        return Fernet(_derive_fernet_key()).decrypt(token).decode("utf-8")
    except Exception as exc:
        import logutil
        logutil.logger.warning("[Secret] 解密敏感字段失败（可能密钥已变更），返回空: %s", exc)
        return ""


def db_path() -> Path:
    """数据库文件路径（data/database.sqlite）。"""
    return config.DATA_DIR / "database.sqlite"


_SCHEMA = """
CREATE TABLE IF NOT EXISTS grades (
    subject   TEXT NOT NULL,
    grade_id  TEXT NOT NULL,
    name      TEXT NOT NULL DEFAULT '',
    sort_order INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (subject, grade_id)
);

CREATE TABLE IF NOT EXISTS units (
    subject   TEXT NOT NULL,
    grade_id  TEXT NOT NULL,
    unit_id   TEXT NOT NULL,
    name      TEXT NOT NULL DEFAULT '',
    sort_order INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (subject, grade_id, unit_id)
);

CREATE TABLE IF NOT EXISTS settings (
    key   TEXT PRIMARY KEY,
    value TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS words (
    subject     TEXT NOT NULL,
    grade_id    TEXT NOT NULL,
    unit_id     TEXT NOT NULL,
    word_id     INTEGER NOT NULL,
    seq         INTEGER NOT NULL DEFAULT 0,
    word        TEXT NOT NULL,
    pinyin      TEXT NOT NULL DEFAULT '',
    phonetic    TEXT NOT NULL DEFAULT '',
    translation TEXT NOT NULL DEFAULT '',
    audio_file  TEXT NOT NULL DEFAULT '',
    PRIMARY KEY (subject, grade_id, unit_id, word_id)
);

CREATE INDEX IF NOT EXISTS idx_words_unit ON words(subject, grade_id, unit_id, seq);

CREATE TABLE IF NOT EXISTS dictation_stats (
    subject      TEXT NOT NULL,
    grade_id     TEXT NOT NULL,
    unit_id      TEXT NOT NULL,
    times        INTEGER NOT NULL DEFAULT 0,
    study_times  INTEGER NOT NULL DEFAULT 0,
    last_time    TEXT,
    words        TEXT,
    check_status TEXT NOT NULL DEFAULT '',
    mastered     TEXT NOT NULL DEFAULT '',
    heard        TEXT NOT NULL DEFAULT '',
    heard_ids    TEXT NOT NULL DEFAULT '',
    word_results TEXT NOT NULL DEFAULT '',
    study_fail   TEXT NOT NULL DEFAULT '',
    image_file   TEXT NOT NULL DEFAULT '',
    PRIMARY KEY (subject, grade_id, unit_id)
);

-- 每日学习事件：按天记录每次听写/学习完成的词语数，供 MQTT 每日汇总播报使用。
-- 与 dictation_stats 的「单元累计次数」不同，这里保留按日期、按科目的流水，
-- 才能在当天没有任何学习记录时播报「今天没有学习词语」。
CREATE TABLE IF NOT EXISTS daily_study_events (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    event_date TEXT NOT NULL,
    subject    TEXT NOT NULL,
    word_count INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS idx_daily_study_events_date ON daily_study_events(event_date);

-- 收藏词语：按 科目/年级/单元/词 id 唯一，重复收藏不产生新行。
-- word/pinyin/phonetic/translation/audio 是收藏瞬间的快照，单元改名/删词后仍可展示与播放。
CREATE TABLE IF NOT EXISTS favorites (
    subject     TEXT NOT NULL,
    grade_id    TEXT NOT NULL,
    unit_id     TEXT NOT NULL,
    word_id     INTEGER NOT NULL,
    word        TEXT NOT NULL DEFAULT '',
    pinyin      TEXT NOT NULL DEFAULT '',
    phonetic    TEXT NOT NULL DEFAULT '',
    translation TEXT NOT NULL DEFAULT '',
    audio       TEXT NOT NULL DEFAULT '',
    created_at  TEXT NOT NULL DEFAULT '',
    PRIMARY KEY (subject, grade_id, unit_id, word_id)
);

CREATE INDEX IF NOT EXISTS idx_favorites_created ON favorites(created_at DESC);

-- 单词本：用户自建的词语集合（类似歌单，但装的是词语/听写音频）
CREATE TABLE IF NOT EXISTS wordbooks (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    name       TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT ''
);

CREATE TABLE IF NOT EXISTS wordbook_items (
    book_id     INTEGER NOT NULL,
    subject     TEXT NOT NULL,
    grade_id    TEXT NOT NULL,
    unit_id     TEXT NOT NULL,
    word_id     INTEGER NOT NULL,
    word        TEXT NOT NULL DEFAULT '',
    pinyin      TEXT NOT NULL DEFAULT '',
    phonetic    TEXT NOT NULL DEFAULT '',
    translation TEXT NOT NULL DEFAULT '',
    audio       TEXT NOT NULL DEFAULT '',
    added_at    TEXT NOT NULL DEFAULT '',
    PRIMARY KEY (book_id, subject, grade_id, unit_id, word_id),
    FOREIGN KEY (book_id) REFERENCES wordbooks(id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_wordbook_items_book ON wordbook_items(book_id);
"""


def _conn() -> sqlite3.Connection:
    cn = sqlite3.connect(str(db_path()))
    cn.row_factory = sqlite3.Row
    # WAL + 较长 busy_timeout：并发请求下写冲突时自动重试，避免 "database is locked"
    cn.execute("PRAGMA journal_mode=WAL")
    cn.execute("PRAGMA busy_timeout=5000")
    return cn


def init_db() -> None:
    """创建数据目录与所有表（幂等）。在应用启动时调用一次。"""
    config.DATA_DIR.mkdir(parents=True, exist_ok=True)
    cn = _conn()
    try:
        cn.executescript(_SCHEMA)
        # 旧库可能没有 last_time 列，兼容补充（ALTER 失败则忽略）
        try:
            cn.execute("ALTER TABLE dictation_stats ADD COLUMN last_time TEXT")
        except sqlite3.OperationalError:
            pass
        try:
            cn.execute("ALTER TABLE dictation_stats ADD COLUMN words TEXT")
        except sqlite3.OperationalError:
            pass
        # 单元学习进度状态（跨设备同步，存数据库而非浏览器 localStorage）
        for col in ("check_status", "mastered", "heard", "heard_ids", "word_results", "study_fail", "image_file"):
            try:
                cn.execute(f"ALTER TABLE dictation_stats ADD COLUMN {col} TEXT NOT NULL DEFAULT ''")
            except sqlite3.OperationalError:
                pass
        # 学习次数（旧库补充；学习模式播过词才算一次，跨设备一致）
        try:
            cn.execute("ALTER TABLE dictation_stats ADD COLUMN study_times INTEGER NOT NULL DEFAULT 0")
        except sqlite3.OperationalError:
            pass
        # 拖拽排序（编辑模式下调整年级 / 单元顺序，旧库补充列）
        for table in ("grades", "units"):
            try:
                cn.execute(
                    f"ALTER TABLE {table} ADD COLUMN sort_order INTEGER NOT NULL DEFAULT 0"
                )
            except sqlite3.OperationalError:
                pass
        cn.commit()
    finally:
        cn.close()
    # 启动即生成设置文件（含全部默认键的占位），并把旧库设置迁移进来
    ensure_settings_file()


def clear_all_cards() -> None:
    """清空所有卡片数据（保留系统设置）。

    1. 清空 words / grades / units / dictation_stats / favorites 所有行——即所有年级、
       单元、词语、听写记录与收藏；
    2. 删除音频数据目录（data/dictation/chinese、english）——各单元的 .opus 音频与单元文件
       都在这里，一并清掉避免残留孤儿文件；
    3. 保留 data/settings.json 与 settings 表：系统设置（音色、间隔、词典接口、
       访问密码、企业微信等）以 JSON 文件存储，清理卡片不应影响它们。
    """
    cn = _conn()
    try:
        cn.executescript(
            "DELETE FROM dictation_stats;"
            "DELETE FROM words;"
            "DELETE FROM units;"
            "DELETE FROM grades;"
            "DELETE FROM favorites;"
            "DELETE FROM wordbook_items;"
            "DELETE FROM wordbooks;"
        )
        cn.commit()
    finally:
        cn.close()

    # 词语 / 音频都存放在各科目的数据目录里，一并清掉（含旧的单文件 chinese.json）
    for data_dir in config.SUBJECT_DATA_DIR.values():
        shutil.rmtree(data_dir, ignore_errors=True)
    try:
        config.CHINESE_JSON.unlink()
    except OSError:
        pass
    # 重建表结构确保 schema 完整（幂等）
    init_db()


# --------------------------------------------------------------------------- #
# 年级 / 单元 显示名
# --------------------------------------------------------------------------- #
def get_grade_name(subject: str, grade_id: str) -> str:
    cn = _conn()
    try:
        row = cn.execute(
            "SELECT name FROM grades WHERE subject=? AND grade_id=?",
            (subject, grade_id),
        ).fetchone()
        return row["name"] if row and row["name"] else grade_id
    finally:
        cn.close()


def get_unit_name(subject: str, grade_id: str, unit_id: str) -> str:
    cn = _conn()
    try:
        row = cn.execute(
            "SELECT name FROM units WHERE subject=? AND grade_id=? AND unit_id=?",
            (subject, grade_id, unit_id),
        ).fetchone()
        return row["name"] if row and row["name"] else unit_id
    finally:
        cn.close()


def set_grade_name(subject: str, grade_id: str, name: str) -> None:
    cn = _conn()
    try:
        cn.execute(
            # 新年级排在最后（拖拽排序的 sort_order 取当前最大值 +1）
            "INSERT INTO grades(subject, grade_id, name, sort_order) VALUES(?,?,?, "
            "  (SELECT COALESCE(MAX(sort_order), -1) + 1 FROM grades WHERE subject=?)) "
            "ON CONFLICT(subject, grade_id) DO UPDATE SET name=excluded.name",
            (subject, grade_id, name or grade_id, subject),
        )
        cn.commit()
    finally:
        cn.close()


def delete_grade_name(subject: str, grade_id: str) -> None:
    cn = _conn()
    try:
        cn.execute(
            "DELETE FROM grades WHERE subject=? AND grade_id=?",
            (subject, grade_id),
        )
        cn.commit()
    finally:
        cn.close()


def ensure_unit_row(subject: str, grade_id: str, unit_id: str, name: str = "") -> None:
    """确保 units 表里有这条单元（已存在则不动，不会覆盖原显示名）。"""
    cn = _conn()
    try:
        cn.execute(
            # 新单元排在最后（拖拽排序）
            "INSERT INTO units(subject, grade_id, unit_id, name, sort_order) VALUES(?,?,?,?, "
            "  (SELECT COALESCE(MAX(sort_order), -1) + 1 FROM units WHERE subject=? AND grade_id=?)) "
            "ON CONFLICT(subject, grade_id, unit_id) DO NOTHING",
            (subject, grade_id, unit_id, name or "", subject, grade_id),
        )
        cn.commit()
    finally:
        cn.close()


def unit_exists(subject: str, grade_id: str, unit_id: str) -> bool:
    cn = _conn()
    try:
        row = cn.execute(
            "SELECT 1 FROM units WHERE subject=? AND grade_id=? AND unit_id=?",
            (subject, grade_id, unit_id),
        ).fetchone()
        return row is not None
    finally:
        cn.close()


def set_unit_name(subject: str, grade_id: str, unit_id: str, name: str) -> None:
    cn = _conn()
    try:
        cn.execute(
            "INSERT INTO units(subject, grade_id, unit_id, name, sort_order) VALUES(?,?,?,?, "
            "  (SELECT COALESCE(MAX(sort_order), -1) + 1 FROM units WHERE subject=? AND grade_id=?)) "
            "ON CONFLICT(subject, grade_id, unit_id) DO UPDATE SET name=excluded.name",
            (subject, grade_id, unit_id, name or unit_id, subject, grade_id),
        )
        cn.commit()
    finally:
        cn.close()


def delete_grade_meta(subject: str, grade_id: str) -> None:
    cn = _conn()
    try:
        cn.execute("DELETE FROM grades WHERE subject=? AND grade_id=?", (subject, grade_id))
        cn.execute("DELETE FROM units WHERE subject=? AND grade_id=?", (subject, grade_id))
        cn.execute("DELETE FROM words WHERE subject=? AND grade_id=?", (subject, grade_id))
        cn.execute(
            "DELETE FROM dictation_stats WHERE subject=? AND grade_id=?",
            (subject, grade_id),
        )
        cn.commit()
    finally:
        cn.close()


def delete_unit_meta(subject: str, grade_id: str, unit_id: str) -> None:
    cn = _conn()
    try:
        cn.execute(
            "DELETE FROM units WHERE subject=? AND grade_id=? AND unit_id=?",
            (subject, grade_id, unit_id),
        )
        cn.execute(
            "DELETE FROM words WHERE subject=? AND grade_id=? AND unit_id=?",
            (subject, grade_id, unit_id),
        )
        cn.execute(
            "DELETE FROM dictation_stats WHERE subject=? AND grade_id=? AND unit_id=?",
            (subject, grade_id, unit_id),
        )
        cn.commit()
    finally:
        cn.close()


def move_unit_to_grade(
    subject: str,
    from_grade: str,
    unit_id: str,
    to_grade: str,
    new_unit_id: str,
) -> str:
    """把单元整体迁移到另一个年级（年级合并用），保留词语 id、音频与听写统计。

    调用方必须保证 to_grade/new_unit_id 未被占用（否则会覆盖目标单元数据）。
    返回该单元的显示名（迁移后原显示名保持不变；缺失时回退到 unit_id）。
    """
    cn = _conn()
    try:
        row = cn.execute(
            "SELECT name FROM units WHERE subject=? AND grade_id=? AND unit_id=?",
            (subject, from_grade, unit_id),
        ).fetchone()
        name = (row["name"] if row and row["name"] else unit_id) or unit_id
        cn.execute(
            "INSERT INTO units(subject, grade_id, unit_id, name, sort_order) VALUES(?,?,?,?, "
            "  (SELECT COALESCE(MAX(sort_order), -1) + 1 FROM units WHERE subject=? AND grade_id=?)) "
            "ON CONFLICT(subject, grade_id, unit_id) DO UPDATE SET name=excluded.name",
            (subject, to_grade, new_unit_id, name, subject, to_grade),
        )
        cn.execute(
            "UPDATE words SET grade_id=?, unit_id=? WHERE subject=? AND grade_id=? AND unit_id=?",
            (to_grade, new_unit_id, subject, from_grade, unit_id),
        )
        cn.execute(
            "UPDATE dictation_stats SET grade_id=?, unit_id=? "
            "WHERE subject=? AND grade_id=? AND unit_id=?",
            (to_grade, new_unit_id, subject, from_grade, unit_id),
        )
        cn.execute(
            "DELETE FROM units WHERE subject=? AND grade_id=? AND unit_id=?",
            (subject, from_grade, unit_id),
        )
        cn.commit()
        return name
    finally:
        cn.close()


# --------------------------------------------------------------------------- #
# 词语（words 表：替代原来的 data/dictation/.../{unit}.json）
# --------------------------------------------------------------------------- #
_WORD_FIELDS = ("word", "pinyin", "phonetic", "translation", "audio_file")


def _audio_name(w: dict) -> str:
    """取出音频文件名：兼容旧字段名 audio（可能是文件名或 /audio-static/... URL）。"""
    raw = str(w.get("audio_file") or w.get("audio") or "").strip()
    if "/" in raw:
        raw = raw.rsplit("/", 1)[-1]
    return raw


def _row_to_word(row) -> dict:
    """数据库行 -> 词语 dict（字段名与前端/接口保持一致）。"""
    return {
        "id": row["word_id"],
        "word": row["word"],
        "pinyin": row["pinyin"] or "",
        "phonetic": row["phonetic"] or "",
        "translation": row["translation"] or "",
        "audio_file": row["audio_file"] or "",
    }


def get_unit_words(subject: str, grade_id: str, unit_id: str) -> list[dict]:
    """按显示顺序读取某单元的全部词语。"""
    cn = _conn()
    try:
        rows = cn.execute(
            "SELECT * FROM words WHERE subject=? AND grade_id=? AND unit_id=? "
            "ORDER BY seq, word_id",
            (subject, grade_id, unit_id),
        ).fetchall()
        return [_row_to_word(r) for r in rows]
    finally:
        cn.close()


def count_unit_words(subject: str, grade_id: str, unit_id: str) -> int:
    cn = _conn()
    try:
        row = cn.execute(
            "SELECT COUNT(*) AS c FROM words WHERE subject=? AND grade_id=? AND unit_id=?",
            (subject, grade_id, unit_id),
        ).fetchone()
        return int(row["c"]) if row else 0
    finally:
        cn.close()


def replace_unit_words(subject: str, grade_id: str, unit_id: str, words: list[dict]) -> None:
    """整体覆盖某单元的词语（保留传入的 id 与顺序），单事务保证原子性。"""
    cn = _conn()
    try:
        cn.execute(
            "DELETE FROM words WHERE subject=? AND grade_id=? AND unit_id=?",
            (subject, grade_id, unit_id),
        )
        rows = []
        for idx, w in enumerate(words or []):
            if not isinstance(w, dict):
                continue
            text = str(w.get("word") or "").strip()
            if not text:
                continue
            rows.append((
                subject,
                grade_id,
                unit_id,
                int(w.get("id") or (idx + 1)),
                idx,
                text,
                str(w.get("pinyin") or ""),
                str(w.get("phonetic") or ""),
                str(w.get("translation") or ""),
                _audio_name(w),
            ))
        if rows:
            cn.executemany(
                "INSERT INTO words(subject, grade_id, unit_id, word_id, seq, word, "
                "pinyin, phonetic, translation, audio_file) "
                "VALUES(?,?,?,?,?,?,?,?,?,?)",
                rows,
            )
        cn.commit()
    finally:
        cn.close()


def append_unit_words(subject: str, grade_id: str, unit_id: str, words: list[dict]) -> int:
    """在单元末尾追加词语（id 缺失时自动接续），返回写入条数。"""
    cn = _conn()
    try:
        row = cn.execute(
            "SELECT COALESCE(MAX(word_id),0) AS max_id, COALESCE(MAX(seq),-1) AS max_seq "
            "FROM words WHERE subject=? AND grade_id=? AND unit_id=?",
            (subject, grade_id, unit_id),
        ).fetchone()
        next_id = int(row["max_id"]) + 1
        next_seq = int(row["max_seq"]) + 1
        rows = []
        for w in words or []:
            if not isinstance(w, dict):
                continue
            text = str(w.get("word") or "").strip()
            if not text:
                continue
            wid = int(w.get("id") or next_id)
            next_id = max(next_id, wid + 1)
            rows.append((
                subject, grade_id, unit_id, wid, next_seq, text,
                str(w.get("pinyin") or ""), str(w.get("phonetic") or ""),
                str(w.get("translation") or ""), _audio_name(w),
            ))
            next_seq += 1
        if rows:
            cn.executemany(
                "INSERT INTO words(subject, grade_id, unit_id, word_id, seq, word, "
                "pinyin, phonetic, translation, audio_file) "
                "VALUES(?,?,?,?,?,?,?,?,?,?)",
                rows,
            )
        cn.commit()
        return len(rows)
    finally:
        cn.close()


def update_unit_word(subject: str, grade_id: str, unit_id: str, word_id: int, **fields) -> None:
    """更新单个词语的指定字段（word / pinyin / phonetic / translation / audio_file）。"""
    sets = []
    values = []
    for key in _WORD_FIELDS:
        if key in fields and fields[key] is not None:
            sets.append(f"{key}=?")
            values.append(str(fields[key]))
    if not sets:
        return
    values.extend([subject, grade_id, unit_id, word_id])
    cn = _conn()
    try:
        cn.execute(
            f"UPDATE words SET {', '.join(sets)} WHERE subject=? AND grade_id=? AND unit_id=? AND word_id=?",
            values,
        )
        cn.commit()
    finally:
        cn.close()


def delete_unit_word(subject: str, grade_id: str, unit_id: str, word_id: int) -> None:
    cn = _conn()
    try:
        cn.execute(
            "DELETE FROM words WHERE subject=? AND grade_id=? AND unit_id=? AND word_id=?",
            (subject, grade_id, unit_id, word_id),
        )
        cn.commit()
    finally:
        cn.close()


def clear_audio_file_column(subject: str | None = None) -> None:
    """清空音频文件名标记（清理音频缓存后调用，避免列表里 audioCount 虚高）。"""
    cn = _conn()
    try:
        if subject:
            cn.execute("UPDATE words SET audio_file='' WHERE subject=?", (subject,))
        else:
            cn.execute("UPDATE words SET audio_file=''")
        cn.commit()
    finally:
        cn.close()


# --------------------------------------------------------------------------- #
# 收藏词语（favorites 表）
# --------------------------------------------------------------------------- #
def add_favorite(
    subject: str,
    grade_id: str,
    unit_id: str,
    word_id,
    word: str = "",
    pinyin: str = "",
    phonetic: str = "",
    translation: str = "",
    audio: str = "",
) -> bool:
    """收藏一个词语。已收藏（同 科目/年级/单元/词 id）时不重复插入，返回是否新增。"""
    if not (subject and grade_id and unit_id) or word_id is None:
        return False
    from datetime import datetime

    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    cn = _conn()
    try:
        cur = cn.execute(
            "INSERT OR IGNORE INTO favorites(subject, grade_id, unit_id, word_id, "
            "word, pinyin, phonetic, translation, audio, created_at) "
            "VALUES(?,?,?,?,?,?,?,?,?,?)",
            (
                str(subject), str(grade_id), str(unit_id), int(word_id),
                str(word or ""), str(pinyin or ""), str(phonetic or ""),
                str(translation or ""), str(audio or ""), now,
            ),
        )
        cn.commit()
        return (cur.rowcount or 0) > 0
    finally:
        cn.close()


def remove_favorite(subject: str, grade_id: str, unit_id: str, word_id) -> bool:
    """取消收藏，返回是否删除了一条。"""
    cn = _conn()
    try:
        cur = cn.execute(
            "DELETE FROM favorites WHERE subject=? AND grade_id=? AND unit_id=? AND word_id=?",
            (str(subject), str(grade_id), str(unit_id), int(word_id)),
        )
        cn.commit()
        return (cur.rowcount or 0) > 0
    finally:
        cn.close()


def is_favorite(subject: str, grade_id: str, unit_id: str, word_id) -> bool:
    """判断某个词是否已收藏。"""
    cn = _conn()
    try:
        row = cn.execute(
            "SELECT 1 FROM favorites WHERE subject=? AND grade_id=? AND unit_id=? AND word_id=?",
            (str(subject), str(grade_id), str(unit_id), int(word_id)),
        ).fetchone()
        return row is not None
    finally:
        cn.close()


def get_favorite_ids(subject: str, grade_id: str, unit_id: str) -> list:
    """返回某单元已收藏的词 id 列表（播放器进入时一次性取回，避免逐词查询）。"""
    cn = _conn()
    try:
        rows = cn.execute(
            "SELECT word_id FROM favorites WHERE subject=? AND grade_id=? AND unit_id=?",
            (str(subject), str(grade_id), str(unit_id)),
        ).fetchall()
        return [r["word_id"] for r in rows]
    finally:
        cn.close()


def list_favorites() -> list[dict]:
    """返回全部收藏项（最新收藏排在最前）。"""
    cn = _conn()
    try:
        rows = cn.execute(
            "SELECT * FROM favorites ORDER BY created_at DESC, rowid DESC"
        ).fetchall()
        return [
            {
                "id": r["word_id"],
                "word": r["word"] or "",
                "pinyin": r["pinyin"] or "",
                "phonetic": r["phonetic"] or "",
                "translation": r["translation"] or "",
                "audio": r["audio"] or "",
                "subject": r["subject"],
                "grade": r["grade_id"],
                "unit": r["unit_id"],
                "created_at": r["created_at"] or "",
            }
            for r in rows
        ]
    finally:
        cn.close()


# --------------------------------------------------------------------------- #
# 单词本（wordbooks / wordbook_items 表）
# --------------------------------------------------------------------------- #
def _wordbook_item_dict(row) -> dict:
    return {
        "id": row["word_id"],
        "word": row["word"] or "",
        "pinyin": row["pinyin"] or "",
        "phonetic": row["phonetic"] or "",
        "translation": row["translation"] or "",
        "audio": row["audio"] or "",
        "subject": row["subject"],
        "grade": row["grade_id"],
        "unit": row["unit_id"],
        "created_at": row["added_at"] or "",
    }


def create_wordbook(name: str) -> int | None:
    """新建单词本，返回新 id。"""
    name = str(name or "").strip()
    if not name:
        return None
    from datetime import datetime

    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    cn = _conn()
    try:
        cur = cn.execute(
            "INSERT INTO wordbooks(name, created_at) VALUES(?, ?)", (name[:100], now)
        )
        cn.commit()
        return cur.lastrowid
    finally:
        cn.close()


def rename_wordbook(book_id: int, name: str) -> bool:
    name = str(name or "").strip()
    if not name:
        return False
    cn = _conn()
    try:
        cur = cn.execute("UPDATE wordbooks SET name=? WHERE id=?", (name[:100], int(book_id)))
        cn.commit()
        return (cur.rowcount or 0) > 0
    finally:
        cn.close()


def delete_wordbook(book_id: int) -> bool:
    cn = _conn()
    try:
        cur = cn.execute("DELETE FROM wordbooks WHERE id=?", (int(book_id),))
        cn.execute("DELETE FROM wordbook_items WHERE book_id=?", (int(book_id),))
        cn.commit()
        return (cur.rowcount or 0) > 0
    finally:
        cn.close()


def list_wordbooks() -> list[dict]:
    """返回全部单词本（含词语数量）。"""
    cn = _conn()
    try:
        rows = cn.execute(
            "SELECT b.*, (SELECT COUNT(*) FROM wordbook_items i WHERE i.book_id=b.id) AS item_count "
            "FROM wordbooks b ORDER BY b.id DESC"
        ).fetchall()
        return [
            {
                "id": r["id"],
                "name": r["name"],
                "created_at": r["created_at"] or "",
                "item_count": r["item_count"],
            }
            for r in rows
        ]
    finally:
        cn.close()


def list_wordbook_items(book_id: int) -> list[dict]:
    cn = _conn()
    try:
        rows = cn.execute(
            "SELECT * FROM wordbook_items WHERE book_id=? ORDER BY added_at DESC, rowid DESC",
            (int(book_id),),
        ).fetchall()
        return [_wordbook_item_dict(r) for r in rows]
    finally:
        cn.close()


def add_wordbook_item(
    book_id: int,
    subject: str,
    grade_id: str,
    unit_id: str,
    word_id,
    word: str = "",
    pinyin: str = "",
    phonetic: str = "",
    translation: str = "",
    audio: str = "",
) -> bool:
    """把词语加入单词本，重复加入幂等。"""
    if word_id is None or not (subject and grade_id and unit_id):
        return False
    from datetime import datetime

    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    cn = _conn()
    try:
        cur = cn.execute(
            "INSERT OR IGNORE INTO wordbook_items(book_id, subject, grade_id, unit_id, word_id, "
            "word, pinyin, phonetic, translation, audio, added_at) "
            "VALUES(?,?,?,?,?,?,?,?,?,?,?)",
            (
                int(book_id), str(subject), str(grade_id), str(unit_id), int(word_id),
                str(word or ""), str(pinyin or ""), str(phonetic or ""),
                str(translation or ""), str(audio or ""), now,
            ),
        )
        cn.commit()
        return (cur.rowcount or 0) > 0
    finally:
        cn.close()


def remove_wordbook_item(
    book_id: int, subject: str, grade_id: str, unit_id: str, word_id
) -> bool:
    cn = _conn()
    try:
        cur = cn.execute(
            "DELETE FROM wordbook_items WHERE book_id=? AND subject=? AND grade_id=? "
            "AND unit_id=? AND word_id=?",
            (int(book_id), str(subject), str(grade_id), str(unit_id), int(word_id)),
        )
        cn.commit()
        return (cur.rowcount or 0) > 0
    finally:
        cn.close()


def wordbook_ids_for_word(subject: str, grade_id: str, unit_id: str, word_id) -> list[int]:
    """某词已加入哪些单词本（打开单词本按钮时同步勾选状态）。"""
    cn = _conn()
    try:
        rows = cn.execute(
            "SELECT book_id FROM wordbook_items WHERE subject=? AND grade_id=? "
            "AND unit_id=? AND word_id=?",
            (str(subject), str(grade_id), str(unit_id), int(word_id)),
        ).fetchall()
        return [r["book_id"] for r in rows]
    finally:
        cn.close()


def wordbook_word_ids_for_unit(subject: str, grade_id: str, unit_id: str) -> list[int]:
    """某单元中已加入任意单词本的词 id（前端一次性同步按钮状态）。"""
    cn = _conn()
    try:
        rows = cn.execute(
            "SELECT DISTINCT word_id FROM wordbook_items WHERE subject=? AND grade_id=? "
            "AND unit_id=?",
            (str(subject), str(grade_id), str(unit_id)),
        ).fetchall()
        return [r["word_id"] for r in rows]
    finally:
        cn.close()


def database_info() -> dict:
    """返回数据库文件大小与各表行数（设置页「数据库清理」卡片展示用）。

    size 统计主库 + -wal + -shm（WAL 尚未 checkpoint 时数据还在 -wal 里，
    只算主库会显得"清理后没变小"）。
    """
    path = db_path()
    size = 0
    for p in (path, Path(str(path) + "-wal"), Path(str(path) + "-shm")):
        try:
            if p.exists():
                size += p.stat().st_size
        except OSError:
            pass
    counts = {"grades": 0, "units": 0, "words": 0, "dictation_stats": 0}
    cn = _conn()
    try:
        for table in counts:
            try:
                counts[table] = cn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
            except sqlite3.OperationalError:
                counts[table] = 0
    finally:
        cn.close()
    return {"size": size, "counts": counts}


def clean_database() -> dict:
    """安全清理数据库：删除「单元已不存在」的孤儿词语/听写统计，并 VACUUM 压缩文件。

    与 clear_all_cards() 不同，这里不会删除任何仍属于现有单元的词语或统计，
    只回收残留数据与空闲页，可放心执行。返回清理数量与前后大小。
    """
    before = database_info()["size"]
    cn = _conn()
    deleted_words = 0
    deleted_stats = 0
    skipped_reason = ""
    try:
        try:
            unit_count = cn.execute("SELECT COUNT(*) FROM units").fetchone()[0]
            word_count = cn.execute("SELECT COUNT(*) FROM words").fetchone()[0]
        except sqlite3.OperationalError as exc:
            # 旧库尚未建表（正常启动会 init_db 建表），这里只压缩不清理
            unit_count = word_count = 0
            skipped_reason = f"数据表不完整，仅执行压缩：{exc}"
        # 安全检查：units 表为空但 words 有数据（异常状态）时不做孤儿清理，
        # 避免把全部词语误判为孤儿删掉。
        if not skipped_reason and unit_count == 0 and word_count > 0:
            skipped_reason = "单元表为空但存在词语数据，为避免误删已跳过孤儿清理"
        elif not skipped_reason:
            try:
                cur = cn.execute(
                    "DELETE FROM words WHERE NOT EXISTS ("
                    "  SELECT 1 FROM units u WHERE u.subject = words.subject"
                    "    AND u.grade_id = words.grade_id AND u.unit_id = words.unit_id)"
                )
                deleted_words = max(cur.rowcount or 0, 0)
                cur = cn.execute(
                    "DELETE FROM dictation_stats WHERE NOT EXISTS ("
                    "  SELECT 1 FROM units u WHERE u.subject = dictation_stats.subject"
                    "    AND u.grade_id = dictation_stats.grade_id"
                    "    AND u.unit_id = dictation_stats.unit_id)"
                )
                deleted_stats = max(cur.rowcount or 0, 0)
            except sqlite3.OperationalError as exc:
                cn.rollback()
                deleted_words = deleted_stats = 0
                skipped_reason = f"清理失败（已回滚）：{exc}"
        cn.commit()
        # VACUUM 必须在事务外执行：先 checkpoint 把 WAL 落盘，再压缩回收空闲页
        try:
            cn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
            cn.execute("VACUUM")
        except sqlite3.OperationalError:
            pass
    finally:
        cn.close()
    after = database_info()
    return {
        "deleted_words": deleted_words,
        "deleted_stats": deleted_stats,
        "skipped_reason": skipped_reason,
        "size_before": before,
        "size_after": after["size"],
        "counts": after["counts"],
    }


def existing_unit_word_texts(subject: str, grade_id: str, unit_id: str) -> set[str]:
    """返回单元里已有的词语文本集合（导入去重用）。"""
    cn = _conn()
    try:
        rows = cn.execute(
            "SELECT word FROM words WHERE subject=? AND grade_id=? AND unit_id=?",
            (subject, grade_id, unit_id),
        ).fetchall()
        return {str(r["word"]) for r in rows}
    finally:
        cn.close()


def list_words_brief(subject: str) -> list[dict]:
    """返回某科目全部词语的最简字段（音频统计一次性取数，避免逐单元查询）。"""
    cn = _conn()
    try:
        rows = cn.execute(
            "SELECT grade_id, unit_id, word_id, word, audio_file FROM words WHERE subject=?",
            (subject,),
        ).fetchall()
        return [dict(r) for r in rows]
    finally:
        cn.close()


def list_units_with_stats(subject: str) -> list[dict]:
    """一次查询返回某科目全部单元：显示名、词语数、有音频数、听写统计。"""
    cn = _conn()
    try:
        rows = cn.execute(
            "SELECT u.grade_id, u.unit_id, u.name, "
            "       COALESCE(w.cnt, 0) AS word_count, "
            "       COALESCE(w.audio_cnt, 0) AS audio_count, "
            "       COALESCE(s.times, 0) AS times, "
            "       COALESCE(s.study_times, 0) AS study_times, "
            "       s.last_time AS last_time, "
            "       s.words AS words, "
            "       COALESCE(s.check_status, '') AS check_status "
            "FROM units u "
            "LEFT JOIN ("
            "    SELECT grade_id, unit_id, COUNT(*) AS cnt, "
            "           SUM(CASE WHEN audio_file <> '' THEN 1 ELSE 0 END) AS audio_cnt "
            "    FROM words WHERE subject=? GROUP BY grade_id, unit_id"
            ") w ON w.grade_id = u.grade_id AND w.unit_id = u.unit_id "
            "LEFT JOIN dictation_stats s "
            "    ON s.subject = u.subject AND s.grade_id = u.grade_id AND s.unit_id = u.unit_id "
            "WHERE u.subject=? "
            # sort_order 为拖拽排序（编辑模式），未排序过时全为 0 → 退回按 unit_id
            "ORDER BY u.sort_order, u.unit_id",
            (subject, subject),
        ).fetchall()
        return [dict(r) for r in rows]
    finally:
        cn.close()


def list_grade_ids(subject: str) -> list[str]:
    """返回某科目下所有年级 id（单元表里出现过的 + 单独登记过的年级名）。

    顺序只认 grades.sort_order（编辑模式拖拽排序），未排序过的为 0 → 退回按 id 排序。
    注意：units.sort_order 是「单元在年级内的顺序」，与年级顺序无关，绝不能并进来算
    （曾经的写法把两张表的 sort_order 一起 MAX，年级顺序实际变成按单元数量排，
    拖拽箭头怎么点都没效果）；只在 grades 里没有记录的年级用大值兜底排最后。
    """
    cn = _conn()
    try:
        rows = cn.execute(
            "SELECT grade_id, MIN(so) AS sort_key FROM ("
            "    SELECT grade_id, sort_order AS so FROM grades WHERE subject=? "
            "    UNION ALL "
            "    SELECT grade_id, 2147483647 AS so FROM units WHERE subject=? "
            ") GROUP BY grade_id ORDER BY sort_key, grade_id",
            (subject, subject),
        ).fetchall()
        return [str(r["grade_id"]) for r in rows]
    finally:
        cn.close()


def set_grade_order(subject: str, order: list[str]) -> None:
    """按给定顺序写入年级 sort_order（编辑模式拖拽排序）。"""
    cn = _conn()
    try:
        for idx, grade_id in enumerate(order):
            if not grade_id:
                continue
            cn.execute(
                "INSERT INTO grades(subject, grade_id, name, sort_order) VALUES(?,?,?,?) "
                "ON CONFLICT(subject, grade_id) DO UPDATE SET sort_order=excluded.sort_order",
                (subject, str(grade_id), "", idx),
            )
        cn.commit()
    finally:
        cn.close()


def set_unit_order(subject: str, grade_id: str, order: list[str]) -> None:
    """按给定顺序写入单元 sort_order（编辑模式拖拽排序）。"""
    cn = _conn()
    try:
        for idx, unit_id in enumerate(order):
            if not unit_id:
                continue
            cn.execute(
                "UPDATE units SET sort_order=? "
                "WHERE subject=? AND grade_id=? AND unit_id=?",
                (idx, subject, grade_id, str(unit_id)),
            )
        cn.commit()
    finally:
        cn.close()


def list_unit_ids(subject: str, grade_id: str) -> list[str]:
    cn = _conn()
    try:
        rows = cn.execute(
            "SELECT unit_id FROM units WHERE subject=? AND grade_id=? ORDER BY unit_id",
            (subject, grade_id),
        ).fetchall()
        return [str(r["unit_id"]) for r in rows]
    finally:
        cn.close()


# --------------------------------------------------------------------------- #
# 系统设置（JSON 文件：app/data/settings.json，与 database.sqlite 同级）
# --------------------------------------------------------------------------- #
# 所有设置项（含密钥字段）统一存一个平铺的 JSON 对象，形如：
#   {"chinese_voice": "zh-CN-YunxiNeural", "ai_api_key": "fernet:...", ...}
# 密钥字段仍然先加密再写入（_encrypt_secret），文件可备份/迁移，但直接看到的不是明文。
_SETTINGS_LOCK = threading.RLock()
_SETTINGS_CACHE: dict[str, str] | None = None


def settings_path() -> Path:
    """系统设置 JSON 文件路径（app/data/settings.json，与 database.sqlite 同级）。"""
    return config.DATA_DIR / "settings.json"


def _migrate_settings_location() -> None:
    """兼容旧位置 data/dictation/settings.json：新位置没有文件时把旧文件搬过来。"""
    new_path = settings_path()
    old_path = config.DICTATION_DIR / "settings.json"
    if new_path.exists() or not old_path.exists():
        return
    try:
        new_path.parent.mkdir(parents=True, exist_ok=True)
        old_path.replace(new_path)
        import logutil
        logutil.logger.info("[Settings] 设置文件已从 %s 迁移到 %s", old_path, new_path)
    except OSError as exc:
        import logutil
        logutil.logger.warning("[Settings] 迁移旧设置文件失败: %s", exc)


def _read_settings_from_db() -> dict[str, str]:
    """读取旧版 settings 表（仅用于首次迁移；表不存在/读取失败返回空）。"""
    try:
        cn = _conn()
    except Exception:
        return {}
    try:
        rows = cn.execute("SELECT key, value FROM settings").fetchall()
        return {str(r["key"]): "" if r["value"] is None else str(r["value"]) for r in rows}
    except sqlite3.Error:
        return {}
    finally:
        cn.close()


def _write_settings_file(data: dict[str, str]) -> None:
    """原子写入 JSON（先写临时文件再替换，避免写一半损坏）。"""
    path = settings_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(
        json.dumps(data, ensure_ascii=False, indent=2, sort_keys=True),
        encoding="utf-8",
    )
    os.replace(tmp, path)


def _all_settings() -> dict[str, str]:
    """返回全部设置（进程内缓存；文件不存在时自动从旧数据库 / 旧路径迁移）。"""
    global _SETTINGS_CACHE
    with _SETTINGS_LOCK:
        _migrate_settings_location()
        if _SETTINGS_CACHE is not None:
            return _SETTINGS_CACHE

        data: dict[str, str] = {}
        path = settings_path()
        if path.exists():
            try:
                raw = json.loads(path.read_text(encoding="utf-8"))
                if isinstance(raw, dict):
                    data = {str(k): ("" if v is None else str(v)) for k, v in raw.items()}
            except Exception as exc:  # 文件损坏：记日志后按空处理，避免整个设置模块不可用
                import logutil
                logutil.logger.error("[Settings] 读取 %s 失败: %s", path, exc)

        # 老版本把设置存在数据库 settings 表：文件还没建立时迁移过来（只做一次）
        if not data:
            legacy = _read_settings_from_db()
            if legacy:
                data = legacy
                try:
                    _write_settings_file(data)
                    import logutil
                    logutil.logger.info(
                        "[Settings] 已将数据库中的 %s 项设置迁移到 %s", len(data), path
                    )
                except OSError as exc:
                    import logutil
                    logutil.logger.error("[Settings] 写入 %s 失败: %s", path, exc)

        _SETTINGS_CACHE = data
        return data


def get_setting(key: str, default: str | None = None) -> str | None:
    """读取一项设置；未设置过返回 default。"""
    data = _all_settings()
    if key in data:
        return data[key]
    return default


def set_setting(key: str, value: str) -> None:
    """写入一项设置（立即落盘到 settings.json）。"""
    global _SETTINGS_CACHE
    with _SETTINGS_LOCK:
        data = dict(_all_settings())
        data[str(key)] = "" if value is None else str(value)
        _write_settings_file(data)
        _SETTINGS_CACHE = data


def get_all_settings() -> dict[str, str]:
    """返回全部设置的副本（备份/排障用）。"""
    return dict(_all_settings())


def _default_to_str(value) -> str:
    """默认值转成 JSON 里统一使用的字符串（布尔写 true/false）。"""
    if isinstance(value, bool):
        return "true" if value else "false"
    return "" if value is None else str(value)


def ensure_settings_file() -> Path:
    """启动时确保 settings.json 存在，并补齐 config.SETTINGS_DEFAULTS 里缺少的键。

    作用：一是把旧库 settings 表迁移成文件；二是给出一份带全部默认键的「占位」文件，
    方便用户直接照着改（已有值不会被覆盖）。
    """
    global _SETTINGS_CACHE
    with _SETTINGS_LOCK:
        data = dict(_all_settings())  # 内部会处理旧库迁移
        changed = not settings_path().exists()
        for key, val in getattr(config, "SETTINGS_DEFAULTS", {}).items():
            if key not in data:
                data[key] = _default_to_str(val)
                changed = True
        if changed:
            _write_settings_file(data)
            _SETTINGS_CACHE = data
        return settings_path()


def replace_all_settings(data: dict) -> None:
    """用给定字典整体覆盖设置并落盘（导入备份用）。"""
    global _SETTINGS_CACHE
    if not isinstance(data, dict):
        raise ValueError("设置内容必须是 JSON 对象")
    clean = {str(k): ("" if v is None else str(v)) for k, v in data.items()}
    with _SETTINGS_LOCK:
        _write_settings_file(clean)
        _SETTINGS_CACHE = clean


def get_secret(key: str, default: str | None = None) -> str | None:
    """读取敏感字段：自动解密后返回明文；密文不可解密时返回未设置的 default。"""
    cipher = get_setting(key)
    if cipher is None:
        return default
    return _decrypt_secret(cipher)


def set_secret(key: str, plain: str) -> None:
    """加密并保存敏感字段（JSON 里存密文，不落明文）。"""
    set_setting(key, _encrypt_secret(plain))


# --------------------------------------------------------------------------- #
# 听写次数统计
# --------------------------------------------------------------------------- #
def get_dictation_times(subject: str, grade_id: str, unit_id: str) -> int:
    cn = _conn()
    try:
        row = cn.execute(
            "SELECT times FROM dictation_stats WHERE subject=? AND grade_id=? AND unit_id=?",
            (subject, grade_id, unit_id),
        ).fetchone()
        return int(row["times"]) if row else 0
    finally:
        cn.close()


def get_dictation_last_time(subject: str, grade_id: str, unit_id: str) -> str | None:
    """返回该单元最近一次听写时间（ISO 字符串），从未听写则返回 None。"""
    cn = _conn()
    try:
        row = cn.execute(
            "SELECT last_time FROM dictation_stats WHERE subject=? AND grade_id=? AND unit_id=?",
            (subject, grade_id, unit_id),
        ).fetchone()
        return row["last_time"] if row and row["last_time"] else None
    finally:
        cn.close()


def increment_dictation_times(subject: str, grade_id: str, unit_id: str, words: list | None = None) -> int:
    """该单元听写完成一次，次数 +1、记录当前时间，并覆盖存储本次听写的词 id 列表，返回最新次数。

    读（heard_ids 合并）写（upsert）在同一个 BEGIN IMMEDIATE 事务内完成，
    多设备同时完成听写也不会丢失 heard_ids 合并结果。
    """
    from datetime import datetime
    import json

    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    words_json = json.dumps(words, ensure_ascii=False) if words is not None else None
    cn = _conn()
    try:
        cn.execute("BEGIN IMMEDIATE")
        row = cn.execute(
            "SELECT heard_ids FROM dictation_stats WHERE subject=? AND grade_id=? AND unit_id=?",
            (subject, grade_id, unit_id),
        ).fetchone()
        heard_json = json.dumps(
            _merge_ids(_parse_json_list(row["heard_ids"]) if row else [], words or []),
            ensure_ascii=False,
        )
        cn.execute(
            "INSERT INTO dictation_stats(subject, grade_id, unit_id, times, last_time, words, heard_ids) "
            "VALUES(?,?,?,1,?,?,?) "
            "ON CONFLICT(subject, grade_id, unit_id) DO UPDATE SET "
            "times=times+1, last_time=excluded.last_time, "
            "words=COALESCE(excluded.words, dictation_stats.words), "
            "heard_ids=excluded.heard_ids",
            (subject, grade_id, unit_id, now, words_json, heard_json),
        )
        row = cn.execute(
            "SELECT times FROM dictation_stats WHERE subject=? AND grade_id=? AND unit_id=?",
            (subject, grade_id, unit_id),
        ).fetchone()
        cn.commit()
        return int(row["times"]) if row else 1
    finally:
        cn.close()


def record_daily_study(subject: str, word_count: int) -> None:
    """记录一次学习事件（当天 + 科目 + 词语数），供每日汇总播报统计。"""
    if not subject or not word_count or int(word_count) <= 0:
        return
    from datetime import datetime

    now = datetime.now()
    cn = _conn()
    try:
        cn.execute(
            "INSERT INTO daily_study_events(event_date, subject, word_count, created_at) VALUES(?,?,?,?)",
            (
                now.strftime("%Y-%m-%d"),
                subject,
                int(word_count),
                now.strftime("%Y-%m-%d %H:%M:%S"),
            ),
        )
        cn.commit()
    finally:
        cn.close()


def get_today_study_counts() -> dict:
    """返回当天语文 / 英语已学习词语数，用于每日语音播报。"""
    from datetime import datetime

    today = datetime.now().strftime("%Y-%m-%d")
    counts = {"chinese": 0, "english": 0}
    cn = _conn()
    try:
        rows = cn.execute(
            "SELECT subject, SUM(word_count) AS total FROM daily_study_events "
            "WHERE event_date=? GROUP BY subject",
            (today,),
        ).fetchall()
        for row in rows:
            if row["subject"] in counts:
                counts[row["subject"]] = int(row["total"] or 0)
    finally:
        cn.close()
    return counts


def clear_study_state(subject: str, grade_id: str, unit_id: str) -> None:
    """把单元的学习次数清零（不动掌握词语）。

    「学习次数」的口径是「全部掌握算一次」：每次从"未全掌握"跨到"全掌握"记一次，
    取消掌握后再全部掌握会再记一次。这里只清计数，掌握记录由「清除掌握词语」处理。
    """
    cn = _conn()
    try:
        cn.execute(
            "INSERT INTO dictation_stats(subject, grade_id, unit_id, study_times) VALUES(?,?,?,0) "
            "ON CONFLICT(subject, grade_id, unit_id) DO UPDATE SET study_times=0",
            (subject, grade_id, unit_id),
        )
        cn.commit()
    finally:
        cn.close()


def reset_dictation_stats(subject: str, grade_id: str, unit_id: str) -> None:
    """清除该单元的听写统计：次数归零，并清空最近听写时间、最近听写词列表、逐词结果、听写照片记录。"""
    cn = _conn()
    try:
        cn.execute(
            "UPDATE dictation_stats SET times=0, last_time=NULL, words=NULL, "
            "word_results='', check_status='', image_file='', heard_ids='' "
            "WHERE subject=? AND grade_id=? AND unit_id=?",
            (subject, grade_id, unit_id),
        )
        cn.commit()
    finally:
        cn.close()


def get_dictation_words(subject: str, grade_id: str, unit_id: str) -> list:
    """返回该单元最近一次听写的词 id 列表（按播放顺序），从未听写则返回空列表。"""
    import json

    cn = _conn()
    try:
        row = cn.execute(
            "SELECT words FROM dictation_stats WHERE subject=? AND grade_id=? AND unit_id=?",
            (subject, grade_id, unit_id),
        ).fetchone()
        if not row or not row["words"]:
            return []
        try:
            return json.loads(row["words"])
        except (json.JSONDecodeError, TypeError):
            return []
    finally:
        cn.close()


def update_dictation_order(subject: str, grade_id: str, unit_id: str, words: list) -> None:
    """边播边写：用累积的完整播放顺序（词 id 列表）覆盖 dictation_stats.words 列。

    仅更新 words 列，不动 times / last_time，因此可作为增量保存使用，
    刷新或意外退出也能恢复已播顺序，且不会让听写次数翻倍。
    同时把这些词并入 heard_ids（累计「已听写过」的词 id，设置里可让它们排到后面）。
    """
    import json

    words_json = json.dumps(words, ensure_ascii=False) if words is not None else None
    cn = _conn()
    try:
        row = cn.execute(
            "SELECT heard_ids FROM dictation_stats WHERE subject=? AND grade_id=? AND unit_id=?",
            (subject, grade_id, unit_id),
        ).fetchone()
        heard = _parse_json_list(row["heard_ids"]) if row else []
        merged = _merge_ids(heard, words or [])
        cn.execute(
            "INSERT INTO dictation_stats(subject, grade_id, unit_id, words, heard_ids) "
            "VALUES(?,?,?,?,?) "
            "ON CONFLICT(subject, grade_id, unit_id) DO UPDATE SET "
            "words=excluded.words, heard_ids=excluded.heard_ids",
            (subject, grade_id, unit_id, words_json, json.dumps(merged, ensure_ascii=False)),
        )
        cn.commit()
    finally:
        cn.close()


def get_heard_ids(subject: str, grade_id: str, unit_id: str) -> list:
    """返回该单元「已听写」的词 id 列表（跨多次听写累积，去重保序）。

    判定依据（并集）：
      - heard_ids：累计听写记录；
      - words：最近一次听写的词序（兼容老数据）；
      - word_results 中判定为「写对(true)」的词 —— 合格即视为已听写，下次排到后面；
    并且「写错(false)」的词会被剔除，下次听写优先重报。
    """
    import json

    cn = _conn()
    try:
        row = cn.execute(
            "SELECT heard_ids, words, word_results, check_status FROM dictation_stats "
            "WHERE subject=? AND grade_id=? AND unit_id=?",
            (subject, grade_id, unit_id),
        ).fetchone()
        if not row:
            return []
        merged = _merge_ids(_parse_json_list(row["heard_ids"]), _parse_json_list(row["words"]))
        results = {}
        if row["word_results"]:
            try:
                data = json.loads(row["word_results"])
                if isinstance(data, dict):
                    results = data
            except (ValueError, TypeError):
                results = {}
        # 单元判定为「合格(pass)」= 整单元听写通过，此时整单元的词都算已听写（全部排后面）。
        # 判定基数可能只是本轮播放的几个词（如只标了 1/15），但卡片上显示的是整单元「合格」，
        # 用户据此认为整单元都已完成，所以这里按整单元补全，避免「显示合格、词却没排后」。
        if row["check_status"] == "pass":
            id_rows = cn.execute(
                "SELECT word_id FROM words WHERE subject=? AND grade_id=? AND unit_id=?",
                (subject, grade_id, unit_id),
            ).fetchall()
            merged = _merge_ids(merged, [r["word_id"] for r in id_rows])
        if results:
            correct = [k for k, v in results.items() if v is True]
            wrong = {str(k) for k, v in results.items() if v is False}
            merged = _merge_ids(merged, correct)
            if wrong:
                merged = [x for x in merged if str(x) not in wrong]
        return merged
    finally:
        cn.close()


def _merge_ids(base: list, extra: list) -> list:
    """把 extra 并入 base（保持 base 顺序，新元素追加到末尾，按字符串去重）。"""
    out = []
    seen = set()
    for item in list(base or []) + list(extra or []):
        if item is None or item == "":
            continue
        key = str(item)
        if key in seen:
            continue
        seen.add(key)
        out.append(item)
    return out


def get_dictation_word_results(subject: str, grade_id: str, unit_id: str) -> dict:
    """返回该单元逐词听写结果，形如 {word_id: true/false}（true=写对，false=写错）。

    从未标记则返回空字典。结果持久化在 dictation_stats.word_results 列（JSON）。
    """
    import json

    cn = _conn()
    try:
        row = cn.execute(
            "SELECT word_results FROM dictation_stats WHERE subject=? AND grade_id=? AND unit_id=?",
            (subject, grade_id, unit_id),
        ).fetchone()
        if not row or not row["word_results"]:
            return {}
        try:
            data = json.loads(row["word_results"])
        except (ValueError, TypeError):
            return {}
        return data if isinstance(data, dict) else {}
    finally:
        cn.close()


def save_dictation_word_results(subject: str, grade_id: str, unit_id: str, results: dict, total_words: int | None = None) -> str:
    """保存逐词听写结果（{word_id: true/false}），并据此自动计算单元 check_status：

    - 存在任意一个 false                    -> 'fail'（重听，红色）——只有✖才显示错误
    - 全 true 且标记数>=总词数(total_words) -> 'pass'（全部正确，合格）
    - 全 true 但未标记完 / 一个都还没标记   -> 保持现状（不判正确也不判错误）

    返回计算后的 check_status，供前端同步单元卡片状态。
    """
    import json

    # 清洗：只保留 bool 值
    clean = {}
    if isinstance(results, dict):
        for k, v in results.items():
            clean[str(k)] = bool(v)

    # 依据逐词结果推导 check_status
    #   - 存在任意一个 false       -> 'fail'（错误，需重听）——只有✖才显示错误
    #   - 全 true 且标记数>=总词数 -> 'pass'（全部正确，合格）
    #   - 全 true 但未标记完       -> ''（保持现状，不判正确也不判错误）
    #   - 一个都还没标记           -> ''（保持现状）
    if clean:
        if not all(clean.values()):
            new_status = "fail"
        elif total_words is not None and len(clean) < total_words:
            new_status = ""
        else:
            new_status = "pass"
    else:
        new_status = ""  # 未标记则交由调用方维持原状（下面读取原值）

    results_json = json.dumps(clean, ensure_ascii=False)
    cn = _conn()
    try:
        if new_status == "":
            # 保持原 check_status 不变，仅更新 word_results
            row = cn.execute(
                "SELECT check_status FROM dictation_stats WHERE subject=? AND grade_id=? AND unit_id=?",
                (subject, grade_id, unit_id),
            ).fetchone()
            current = row["check_status"] if row else ""
            cn.execute(
                "INSERT INTO dictation_stats(subject, grade_id, unit_id, word_results) VALUES(?,?,?,?) "
                "ON CONFLICT(subject, grade_id, unit_id) DO UPDATE SET word_results=excluded.word_results",
                (subject, grade_id, unit_id, results_json),
            )
            new_status = current or ""
        else:
            # 听写记录判定有结果时，同步维护"学习侧判定标记"(study_fail)：
            #   存在错误(false) -> 'fail'（学习按钮显示"重学"红）
            #   全部正确(true)  -> 'pass'（学习按钮显示"已学习"绿）
            # 仅"听写记录判定"会更新该标记；重听(reset)不清它，
            # 从而保证"重听不改变学习按钮状态，只有判定(对勾/叉)才能改变"。
            study_fail = 'fail' if new_status == 'fail' else 'pass'
            cn.execute(
                "INSERT INTO dictation_stats(subject, grade_id, unit_id, word_results, check_status, study_fail) "
                "VALUES(?,?,?,?,?,?) "
                "ON CONFLICT(subject, grade_id, unit_id) DO UPDATE SET "
                "word_results=excluded.word_results, check_status=excluded.check_status, "
                "study_fail=excluded.study_fail",
                (subject, grade_id, unit_id, results_json, new_status, study_fail),
            )
        cn.commit()
    finally:
        cn.close()
    return new_status


# --------------------------------------------------------------------------- #
# 单元学习进度（合格状态 / 已掌握词 / 已听词）—— 存数据库，跨设备一致
# --------------------------------------------------------------------------- #
def get_unit_progress(subject: str, grade_id: str, unit_id: str) -> dict:
    """读取单元学习进度。返回 {check_status, mastered:[...], heard:[...], study_fail}。

    数据存于 dictation_stats 表（以 subject/grade/unit 为唯一键），
    因此任意设备访问结果一致，不再依赖浏览器 localStorage。
    """
    import json

    cn = _conn()
    try:
        row = cn.execute(
            "SELECT check_status, mastered, heard, study_fail, study_times FROM dictation_stats "
            "WHERE subject=? AND grade_id=? AND unit_id=?",
            (subject, grade_id, unit_id),
        ).fetchone()
        if not row:
            return {"check_status": "", "mastered": [], "heard": [], "study_fail": "", "study_times": 0}
        mastered = _parse_json_list(row["mastered"])
        heard = _parse_json_list(row["heard"])
        return {
            "check_status": row["check_status"] or "",
            "mastered": mastered,
            "heard": heard,
            "study_fail": row["study_fail"] or "",
            "study_times": int(row["study_times"] or 0),
        }
    finally:
        cn.close()


def increment_study_times(subject: str, grade_id: str, unit_id: str) -> int:
    """学习模式实际播放过词语：该单元「已学习次数」+1，返回最新次数。"""
    cn = _conn()
    try:
        cn.execute("BEGIN IMMEDIATE")
        cn.execute(
            "INSERT INTO dictation_stats(subject, grade_id, unit_id, study_times) VALUES(?,?,?,1) "
            "ON CONFLICT(subject, grade_id, unit_id) DO UPDATE SET study_times=study_times+1",
            (subject, grade_id, unit_id),
        )
        row = cn.execute(
            "SELECT study_times FROM dictation_stats WHERE subject=? AND grade_id=? AND unit_id=?",
            (subject, grade_id, unit_id),
        ).fetchone()
        cn.commit()
        return int(row["study_times"]) if row else 1
    finally:
        cn.close()


def _parse_json_list(raw) -> list:
    import json

    if not raw:
        return []
    try:
        val = json.loads(raw)
        return val if isinstance(val, list) else []
    except (json.JSONDecodeError, TypeError):
        return []


def _ensure_stats_row(subject: str, grade_id: str, unit_id: str) -> None:
    """确保 dictation_stats 存在该行（无则插入空行），便于后续 UPDATE。"""
    cn = _conn()
    try:
        cn.execute(
            "INSERT OR IGNORE INTO dictation_stats(subject, grade_id, unit_id) VALUES(?,?,?)",
            (subject, grade_id, unit_id),
        )
        cn.commit()
    finally:
        cn.close()


def get_record_image(subject: str, grade_id: str, unit_id: str) -> str:
    """返回该单元听写照片文件名（data/Temp 下），无则返回空字符串。"""
    cn = _conn()
    try:
        row = cn.execute(
            "SELECT image_file FROM dictation_stats WHERE subject=? AND grade_id=? AND unit_id=?",
            (subject, grade_id, unit_id),
        ).fetchone()
        return (row["image_file"] or "") if row else ""
    finally:
        cn.close()


def set_record_image(subject: str, grade_id: str, unit_id: str, filename: str) -> None:
    """记录（或清空）该单元听写照片文件名。"""
    _ensure_stats_row(subject, grade_id, unit_id)
    cn = _conn()
    try:
        cn.execute(
            "UPDATE dictation_stats SET image_file=? WHERE subject=? AND grade_id=? AND unit_id=?",
            (filename or "", subject, grade_id, unit_id),
        )
        cn.commit()
    finally:
        cn.close()


def clear_record_images_by_grade(subject: str, grade_id: str) -> int:
    """清空某科目某年级下所有单元的听写照片文件名记录，返回受影响行数。"""
    cn = _conn()
    try:
        cur = cn.execute(
            "UPDATE dictation_stats SET image_file='' WHERE subject=? AND grade_id=?",
            (subject, grade_id),
        )
        cn.commit()
        return cur.rowcount
    finally:
        cn.close()


def set_unit_progress(
    subject: str,
    grade_id: str,
    unit_id: str,
    check_status: str | None = None,
    mastered: list | None = None,
    heard: list | None = None,
    study_fail: str | None = None,
) -> dict:
    """更新单元学习进度的一项或多项，返回更新后的完整进度。

    - check_status: "" / "pending" / "pass" / "fail"
    - mastered / heard: 词 id 列表
    - study_fail: "" / "pass" / "fail"（学习侧判定标记；供"重置状态"时清空）
    仅传非 None 的字段会被更新；其余字段保持原值（先读后写）。

    读（合并旧值）写（UPDATE）在同一个 BEGIN IMMEDIATE 事务内完成，
    多设备并发更新（如同时标记掌握 + 记录已听）不会互相覆盖丢数据。
    """
    import json

    cn = _conn()
    try:
        cn.execute("BEGIN IMMEDIATE")
        # 行不存在则先插入空行（同一事务内）
        cn.execute(
            "INSERT OR IGNORE INTO dictation_stats(subject, grade_id, unit_id) VALUES(?,?,?)",
            (subject, grade_id, unit_id),
        )
        row = cn.execute(
            "SELECT check_status, mastered, heard, study_fail, study_times FROM dictation_stats "
            "WHERE subject=? AND grade_id=? AND unit_id=?",
            (subject, grade_id, unit_id),
        ).fetchone()
        old_mastered = _parse_json_list(row["mastered"]) if row else []
        cur = {
            "check_status": (row["check_status"] if row else "") or "",
            "mastered": list(old_mastered),
            "heard": _parse_json_list(row["heard"]) if row else [],
            "study_fail": (row["study_fail"] if row else "") or "",
            # 学习次数：只有「全部掌握」时才 +1（见下方判定）
            "study_times": int(row["study_times"] or 0) if row else 0,
        }
        if check_status is not None:
            cur["check_status"] = check_status if check_status in ("", "pending", "pass", "fail") else ""
        if mastered is not None:
            cur["mastered"] = list(mastered)
        if heard is not None:
            cur["heard"] = list(heard)
        if study_fail is not None:
            cur["study_fail"] = study_fail if study_fail in ("", "pass", "fail") else ""
        cn.execute(
            "UPDATE dictation_stats SET check_status=?, mastered=?, heard=?, study_fail=? "
            "WHERE subject=? AND grade_id=? AND unit_id=?",
            (
                cur["check_status"],
                json.dumps(cur["mastered"], ensure_ascii=False),
                json.dumps(cur["heard"], ensure_ascii=False),
                cur["study_fail"],
                subject,
                grade_id,
                unit_id,
            ),
        )
        # 「已学习次数」统计规则：只有该单元词语「全部掌握」才算一次，
        # 而不是每次进入学习界面 / 每播一个词算一次。
        # 判定「从未全掌握 → 全掌握」这一刻 +1；已处于全掌握时反复标记不重复计数。
        if mastered is not None:
            try:
                total = int(
                    cn.execute(
                        "SELECT COUNT(*) AS c FROM words "
                        "WHERE subject=? AND grade_id=? AND unit_id=?",
                        (subject, grade_id, unit_id),
                    ).fetchone()["c"]
                )
            except Exception:
                total = 0
            new_cnt = len({str(x) for x in cur["mastered"]})
            old_cnt = len({str(x) for x in old_mastered})
            if total > 0 and new_cnt >= total and old_cnt < total:
                # 用 upsert：即使进度行缺失（极少见）也能正确记一次
                cn.execute(
                    "INSERT INTO dictation_stats(subject, grade_id, unit_id, study_times) "
                    "VALUES(?,?,?,1) "
                    "ON CONFLICT(subject, grade_id, unit_id) "
                    "DO UPDATE SET study_times = study_times + 1",
                    (subject, grade_id, unit_id),
                )
                cur["study_times"] += 1
        cn.commit()
    finally:
        cn.close()
    return cur
