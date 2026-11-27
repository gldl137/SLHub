"""数据备份 / 恢复：数据库快照 + 全部 TTS 音频 → 单个 zip。

设计要点：
- 数据库用 sqlite3 的 backup API 取快照（不是直接复制 .sqlite 文件）：
  库是 WAL 模式，最新写入可能还只在 -wal 里，直接复制会漏数据。
- 音频按 data/dictation/{subject}/{grade}/{unit}/ 原样打包，恢复时整体还原，
  保证 words.audio_file 里记的文件名与实际文件一致。
- 备份统一落在 data/backup；恢复只覆盖现有数据，不会额外生成新的备份包。
"""
from __future__ import annotations

import json
import os
import shutil
import sqlite3
import tempfile
import zipfile
from datetime import datetime
from pathlib import Path

import config
import database
import logutil

logger = logutil.logger

BACKUP_DIR_NAME = "backup"
MANIFEST_NAME = "manifest.json"
DB_NAME = "database.sqlite"
SETTINGS_NAME = "settings.json"
# zip 内音频根目录（对应 data/dictation）
AUDIO_ROOT_NAME = "dictation"


def backup_dir() -> Path:
    """备份存放目录：data/backup（首次使用时创建）。"""
    path = config.DATA_DIR / BACKUP_DIR_NAME
    path.mkdir(parents=True, exist_ok=True)
    return path


def _timestamp() -> str:
    return datetime.now().strftime("%Y%m%d-%H%M%S")


def _unique_path(tag: str) -> Path:
    """生成不重名的备份文件路径（同一秒内多次备份时追加序号）。"""
    base = backup_dir() / f"{tag}-{_timestamp()}.zip"
    if not base.exists():
        return base
    index = 2
    while True:
        candidate = base.with_name(f"{base.stem}-{index}.zip")
        if not candidate.exists():
            return candidate
        index += 1


def safe_backup_name(name: str) -> str:
    """校验备份文件名，拒绝任何路径片段（防目录穿越）。"""
    pure = Path(str(name or "")).name
    if not pure or pure != str(name or "").strip() or not pure.lower().endswith(".zip"):
        raise ValueError("备份文件名不合法")
    return pure


def resolve_backup_file(name: str) -> Path:
    """把备份名解析成 data/backup 下的真实路径（不存在则抛 FileNotFoundError）。"""
    pure = safe_backup_name(name)
    path = backup_dir() / pure
    if not path.is_file():
        raise FileNotFoundError(f"备份文件不存在：{pure}")
    return path


def _snapshot_database(target: Path) -> None:
    """把当前数据库快照写入 target（sqlite backup API，事务一致）。"""
    src = sqlite3.connect(str(database.db_path()))
    dst = sqlite3.connect(str(target))
    try:
        src.backup(dst)
    finally:
        dst.close()
        src.close()


def _audio_files() -> list[tuple[str, Path]]:
    """列出所有待打包的音频：(zip 内相对路径, 磁盘绝对路径)。"""
    items: list[tuple[str, Path]] = []
    for subject, root in config.SUBJECT_DATA_DIR.items():
        if not root.exists() or not root.is_dir():
            continue
        for file in sorted(root.rglob("*")):
            if not file.is_file():
                continue
            rel = file.relative_to(root).as_posix()
            items.append((f"{AUDIO_ROOT_NAME}/{subject}/{rel}", file))
    return items


def create_backup(tag: str = "slhub-backup") -> dict:
    """打包数据库 + 全部音频，返回备份信息（同步阻塞，调用方放线程池）。"""
    target = _unique_path(tag)
    audio = _audio_files()
    counts = database.database_info().get("counts", {})
    temp_db: Path | None = None

    try:
        fd, temp_name = tempfile.mkstemp(suffix=".sqlite", prefix="slhub-backup-")
        temp_db = Path(temp_name)
        # mkstemp 已创建空文件，sqlite3 可以直接打开
        os.close(fd)
        _snapshot_database(temp_db)

        settings_file = database.settings_path()
        with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
            zf.write(temp_db, DB_NAME)
            if settings_file.exists():
                zf.write(settings_file, SETTINGS_NAME)
            for arc_name, file in audio:
                try:
                    zf.write(file, arc_name)
                except OSError as exc:
                    logger.warning("备份音频失败，已跳过 %s: %s", file, exc)

        manifest = {
            "app": "SLHub",
            "version": getattr(config, "APP_VERSION", ""),
            "created_at": datetime.now().isoformat(timespec="seconds"),
            "counts": counts,
            "audio_count": len(audio),
            "includes_settings": settings_file.exists(),
        }
        # manifest 最后写：即使前面中断也不会留下看似完整的包
        with zipfile.ZipFile(target, "a", zipfile.ZIP_DEFLATED) as zf:
            zf.writestr(MANIFEST_NAME, json.dumps(manifest, ensure_ascii=False, indent=2))

        return {
            "file": target.name,
            "size": target.stat().st_size,
            "audio_count": len(audio),
            "counts": counts,
            "created_at": manifest["created_at"],
        }
    except Exception:
        # 失败时删除半成品，避免列表里出现坏包
        try:
            if target.exists():
                target.unlink()
        except OSError:
            pass
        raise
    finally:
        if temp_db is not None:
            try:
                temp_db.unlink()
            except OSError:
                pass


def _entry_info(path: Path) -> dict:
    stat = path.stat()
    return {
        "name": path.name,
        "size": stat.st_size,
        "mtime": datetime.fromtimestamp(stat.st_mtime).isoformat(timespec="seconds"),
    }


def list_backups() -> dict:
    """列出 data/backup 下的所有备份（按时间倒序）。"""
    items = [_entry_info(p) for p in backup_dir().glob("*.zip") if p.is_file()]
    items.sort(key=lambda item: item["mtime"], reverse=True)
    return {"dir": str(backup_dir()), "items": items}


def delete_backup(name: str) -> dict:
    path = resolve_backup_file(name)
    path.unlink()
    return {"file": path.name}


def _validate_db_file(path: Path) -> None:
    """确认解出来的数据库可读且含业务表，防止拿错 zip 覆盖现有数据。"""
    cn = sqlite3.connect(str(path))
    try:
        tables = {row[0] for row in cn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    finally:
        cn.close()
    if "words" not in tables or "units" not in tables:
        raise ValueError("备份包里的数据库缺少 words / units 表，不像是 SLHub 的备份")


def _replace_database(source: Path) -> None:
    """用备份库整体覆盖当前库（sqlite backup API 会替换目标内容）。"""
    src = sqlite3.connect(str(source))
    dst = sqlite3.connect(str(database.db_path()))
    try:
        dst.execute("PRAGMA busy_timeout=15000")
        src.backup(dst)
    finally:
        dst.close()
        src.close()


def _clear_audio_dirs() -> None:
    """清空 data/dictation/{subject} 下的文件与子目录（保留目录本身）。"""
    for root in config.SUBJECT_DATA_DIR.values():
        if not root.exists():
            continue
        for child in list(root.iterdir()):
            try:
                if child.is_dir():
                    shutil.rmtree(child, ignore_errors=True)
                else:
                    child.unlink()
            except OSError as exc:
                logger.warning("恢复备份时清理音频失败 %s: %s", child, exc)


def _extract_audio(zf: zipfile.ZipFile, names: list[str]) -> int:
    """把 zip 里的 dictation/{chinese,english}/... 还原到 data/dictation。"""
    base = config.DATA_DIR.resolve()
    restored = 0
    for name in names:
        if name.endswith("/") or not name.startswith(f"{AUDIO_ROOT_NAME}/"):
            continue
        rel = name.split("/", 1)[1]
        if not (rel.startswith("chinese/") or rel.startswith("english/")):
            continue
        target = config.DATA_DIR / AUDIO_ROOT_NAME / rel
        try:
            resolved = target.resolve()
        except OSError:
            continue
        # 防目录穿越：解压目标必须仍在 data 目录内
        if base not in resolved.parents and resolved != base:
            logger.warning("跳过可疑的备份条目：%s", name)
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        with zf.open(name) as src, open(target, "wb") as dst:
            shutil.copyfileobj(src, dst, 1024 * 256)
        restored += 1
    return restored


def restore_from_path(path: Path) -> dict:
    """用指定 zip 覆盖当前数据（数据库 + 设置 + 音频）。

    注意：恢复本身不会再额外生成备份（否则每恢复一次列表里就多一份新包）；
    需要保留当前数据请先手动点「立即备份」。
    """
    if not zipfile.is_zipfile(path):
        raise ValueError("文件不是有效的 zip 压缩包")

    with tempfile.TemporaryDirectory(prefix="slhub-restore-") as tmp:
        tmp_dir = Path(tmp)
        with zipfile.ZipFile(path) as zf:
            names = zf.namelist()
            if DB_NAME not in names:
                raise ValueError("备份包里没有 database.sqlite，无法恢复")
            zf.extract(DB_NAME, tmp_dir)
            db_file = tmp_dir / DB_NAME
            _validate_db_file(db_file)

            _replace_database(db_file)

            # 设置单独存在 settings.json：有就整体覆盖（会同步刷新进程内缓存）
            if SETTINGS_NAME in names:
                try:
                    raw = zf.read(SETTINGS_NAME).decode("utf-8")
                    data = json.loads(raw)
                    if isinstance(data, dict):
                        database.replace_all_settings(data)
                except Exception as exc:
                    logger.warning("恢复设置失败（数据库已恢复）: %s", exc)

            _clear_audio_dirs()
            audio_count = _extract_audio(zf, names)

            manifest = {}
            if MANIFEST_NAME in names:
                try:
                    manifest = json.loads(zf.read(MANIFEST_NAME).decode("utf-8"))
                except Exception:
                    manifest = {}

    counts = database.database_info().get("counts", {})
    return {
        "file": path.name,
        "audio_count": audio_count,
        "counts": counts,
        "manifest": manifest,
    }


def restore_from_file(path: Path) -> dict:
    """恢复上传的本地文件（调用方负责清理临时文件）。"""
    return restore_from_path(path)
