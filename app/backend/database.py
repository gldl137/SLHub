"""SQLite 数据库模块（database.sqlite）。

除"词语本身"（仍按 JSON 文件存储在 data/ 下，见 config.SUBJECT_DATA_DIR）以外的
所有持久化数据均保存在此处：

- grades / units：年级、单元的显示名等元数据（词语内容仍走 JSON 文件）
- settings：系统设置（听写默认参数、TTS 音色等），替代原 app.json 硬编码
- dictation_stats：每个单元的听写次数统计

使用 Python 标准库 sqlite3（无需额外依赖）。数据量小，直接在请求内同步读写。
"""
from __future__ import annotations

import base64
import hashlib
import os
import sqlite3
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
    PRIMARY KEY (subject, grade_id)
);

CREATE TABLE IF NOT EXISTS units (
    subject   TEXT NOT NULL,
    grade_id  TEXT NOT NULL,
    unit_id   TEXT NOT NULL,
    name      TEXT NOT NULL DEFAULT '',
    PRIMARY KEY (subject, grade_id, unit_id)
);

CREATE TABLE IF NOT EXISTS settings (
    key   TEXT PRIMARY KEY,
    value TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS dictation_stats (
    subject      TEXT NOT NULL,
    grade_id     TEXT NOT NULL,
    unit_id      TEXT NOT NULL,
    times        INTEGER NOT NULL DEFAULT 0,
    last_time    TEXT,
    words        TEXT,
    check_status TEXT NOT NULL DEFAULT '',
    mastered     TEXT NOT NULL DEFAULT '',
    heard        TEXT NOT NULL DEFAULT '',
    word_results TEXT NOT NULL DEFAULT '',
    study_fail   TEXT NOT NULL DEFAULT '',
    image_file   TEXT NOT NULL DEFAULT '',
    PRIMARY KEY (subject, grade_id, unit_id)
);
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
        for col in ("check_status", "mastered", "heard", "word_results", "study_fail", "image_file"):
            try:
                cn.execute(f"ALTER TABLE dictation_stats ADD COLUMN {col} TEXT NOT NULL DEFAULT ''")
            except sqlite3.OperationalError:
                pass
        cn.commit()
    finally:
        cn.close()


def reset_database() -> None:
    """彻底重置数据库：删除所有表数据，然后重建表结构。

    清空 grades、units、settings、dictation_stats 四张表的所有行，
    恢复到首次启动时的初始状态。
    """
    cn = _conn()
    try:
        cn.executescript(
            "DELETE FROM dictation_stats;"
            "DELETE FROM units;"
            "DELETE FROM grades;"
            "DELETE FROM settings;"
        )
        cn.commit()
    finally:
        cn.close()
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
            "INSERT INTO grades(subject, grade_id, name) VALUES(?,?,?) "
            "ON CONFLICT(subject, grade_id) DO UPDATE SET name=excluded.name",
            (subject, grade_id, name or grade_id),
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


def set_unit_name(subject: str, grade_id: str, unit_id: str, name: str) -> None:
    cn = _conn()
    try:
        cn.execute(
            "INSERT INTO units(subject, grade_id, unit_id, name) VALUES(?,?,?,?) "
            "ON CONFLICT(subject, grade_id, unit_id) DO UPDATE SET name=excluded.name",
            (subject, grade_id, unit_id, name or unit_id),
        )
        cn.commit()
    finally:
        cn.close()


def delete_grade_meta(subject: str, grade_id: str) -> None:
    cn = _conn()
    try:
        cn.execute("DELETE FROM grades WHERE subject=? AND grade_id=?", (subject, grade_id))
        cn.execute("DELETE FROM units WHERE subject=? AND grade_id=?", (subject, grade_id))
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
            "DELETE FROM dictation_stats WHERE subject=? AND grade_id=? AND unit_id=?",
            (subject, grade_id, unit_id),
        )
        cn.commit()
    finally:
        cn.close()


# --------------------------------------------------------------------------- #
# 系统设置
# --------------------------------------------------------------------------- #
def get_setting(key: str, default: str | None = None) -> str | None:
    cn = _conn()
    try:
        row = cn.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
        return row["value"] if row else default
    finally:
        cn.close()


def set_setting(key: str, value: str) -> None:
    cn = _conn()
    try:
        cn.execute(
            "INSERT INTO settings(key, value) VALUES(?,?) "
            "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
            (key, value),
        )
        cn.commit()
    finally:
        cn.close()


def get_secret(key: str, default: str | None = None) -> str | None:
    """读取敏感字段：自动解密后返回明文；密文不可解密时返回未设置的 default。"""
    cipher = get_setting(key)
    if cipher is None:
        return default
    return _decrypt_secret(cipher)


def set_secret(key: str, plain: str) -> None:
    """加密并保存敏感字段（明文不落库）。"""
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
    """该单元听写完成一次，次数 +1、记录当前时间，并覆盖存储本次听写的词 id 列表，返回最新次数。"""
    from datetime import datetime
    import json

    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    words_json = json.dumps(words, ensure_ascii=False) if words is not None else None
    cn = _conn()
    try:
        cn.execute(
            "INSERT INTO dictation_stats(subject, grade_id, unit_id, times, last_time, words) VALUES(?,?,?,1,?,?) "
            "ON CONFLICT(subject, grade_id, unit_id) DO UPDATE SET times=times+1, last_time=excluded.last_time, words=excluded.words",
            (subject, grade_id, unit_id, now, words_json),
        )
        cn.commit()
        return get_dictation_times(subject, grade_id, unit_id)
    finally:
        cn.close()


def reset_dictation_stats(subject: str, grade_id: str, unit_id: str) -> None:
    """清除该单元的听写统计：次数归零，并清空最近听写时间、最近听写词列表、逐词结果、听写照片记录。"""
    cn = _conn()
    try:
        cn.execute(
            "UPDATE dictation_stats SET times=0, last_time=NULL, words=NULL, "
            "word_results='', check_status='', image_file='' "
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
    """
    import json

    words_json = json.dumps(words, ensure_ascii=False) if words is not None else None
    cn = _conn()
    try:
        cn.execute(
            "INSERT INTO dictation_stats(subject, grade_id, unit_id, words) VALUES(?,?,?,?) "
            "ON CONFLICT(subject, grade_id, unit_id) DO UPDATE SET words=excluded.words",
            (subject, grade_id, unit_id, words_json),
        )
        cn.commit()
    finally:
        cn.close()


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
            "SELECT check_status, mastered, heard, study_fail FROM dictation_stats "
            "WHERE subject=? AND grade_id=? AND unit_id=?",
            (subject, grade_id, unit_id),
        ).fetchone()
        if not row:
            return {"check_status": "", "mastered": [], "heard": [], "study_fail": ""}
        mastered = _parse_json_list(row["mastered"])
        heard = _parse_json_list(row["heard"])
        return {
            "check_status": row["check_status"] or "",
            "mastered": mastered,
            "heard": heard,
            "study_fail": row["study_fail"] or "",
        }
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
    """
    import json

    _ensure_stats_row(subject, grade_id, unit_id)
    cur = get_unit_progress(subject, grade_id, unit_id)
    if check_status is not None:
        cur["check_status"] = check_status if check_status in ("", "pending", "pass", "fail") else ""
    if mastered is not None:
        cur["mastered"] = list(mastered)
    if heard is not None:
        cur["heard"] = list(heard)
    if study_fail is not None:
        cur["study_fail"] = study_fail if study_fail in ("", "pass", "fail") else ""
    cn = _conn()
    try:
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
        cn.commit()
    finally:
        cn.close()
    return cur
