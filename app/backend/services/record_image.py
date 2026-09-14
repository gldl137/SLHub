"""听写记录照片（data/Temp）存取工具。

照片与听写单元一一对应，文件名记录在 dictation_stats.image_file 列。
当听写记录被重置、单元/年级被删除或数据库被整体重置时，应同步调用
remove / remove_prefix / remove_all 清理 Temp 目录中的实体文件。
"""
from __future__ import annotations

from pathlib import Path

import config
import database

# 允许的图片扩展名（上传时校验，浏览器可直接预览的常见格式）
ALLOWED_EXTS = {".jpg", ".jpeg", ".png", ".webp", ".gif"}

# 单张图片大小上限：4MB。
# 说明：企业微信内置浏览器对 >4MB 的图片无法以内联(base64)方式显示，
# 走外链又被微信拦截，导致"传了在微信里看不到"。故统一限制 4MB，
# 保证上传的图片在微信里始终可见。
MAX_SIZE = 4 * 1024 * 1024


def temp_dir() -> Path:
    """确保临时目录存在并返回。"""
    config.TEMP_DIR.mkdir(parents=True, exist_ok=True)
    return config.TEMP_DIR


def _stem(subject: str, grade: str, unit: str) -> str:
    # grade/unit 已作为词库目录名使用（经过 _safe_name 校验），拼文件名同样安全
    return f"{subject}_{grade}_{unit}"


def get_filename(subject: str, grade: str, unit: str) -> str:
    """返回数据库记录的听写照片文件名（无则空字符串）。"""
    return database.get_record_image(subject, grade, unit) or ""


def path_of(subject: str, grade: str, unit: str) -> Path | None:
    """返回听写照片实体文件路径（不存在则 None）。"""
    name = get_filename(subject, grade, unit)
    if not name:
        return None
    p = config.TEMP_DIR / name
    return p if p.is_file() else None


def exists(subject: str, grade: str, unit: str) -> bool:
    return path_of(subject, grade, unit) is not None


def save(subject: str, grade: str, unit: str, content: bytes, ext: str) -> str:
    """保存（或覆盖）某单元听写照片，返回文件名。

    - ext 传入原始扩展名，自动归一化；不在白名单则退回 .jpg
    - 覆盖上传时先删除旧实体文件，避免 Temp 中残留
    """
    ext = (ext or "").lower()
    if ext not in ALLOWED_EXTS:
        ext = ".jpg"
    old = get_filename(subject, grade, unit)
    if old:
        _unlink(old)
    temp_dir()
    name = _stem(subject, grade, unit) + ext
    (config.TEMP_DIR / name).write_bytes(content)
    database.set_record_image(subject, grade, unit, name)
    return name


def save_stream(subject: str, grade: str, unit: str, stream, ext: str, max_size: int = MAX_SIZE) -> str:
    """流式保存上传文件（不把整文件读进内存），返回文件名。

    - stream 为可迭代的字节块（如 UploadFile 的迭代器）
    - 超过 max_size 时删除已写部分并抛 ValueError
    - 空文件抛 ValueError
    """
    ext = (ext or "").lower()
    if ext not in ALLOWED_EXTS:
        ext = ".jpg"
    old = get_filename(subject, grade, unit)
    if old:
        _unlink(old)
    temp_dir()
    name = _stem(subject, grade, unit) + ext
    path = config.TEMP_DIR / name
    written = 0
    try:
        with path.open("wb") as f:
            for chunk in stream:
                written += len(chunk)
                if written > max_size:
                    raise ValueError("图片不能超过 4MB")
                f.write(chunk)
        if written == 0:
            raise ValueError("文件为空")
    except ValueError:
        try:
            path.unlink(missing_ok=True)
        except OSError:
            pass
        raise
    database.set_record_image(subject, grade, unit, name)
    return name


def remove(subject: str, grade: str, unit: str) -> None:
    """删除某单元听写照片（数据库记录 + Temp 实体文件）。"""
    name = get_filename(subject, grade, unit)
    database.set_record_image(subject, grade, unit, "")
    if name:
        _unlink(name)


def remove_prefix(subject: str, grade: str) -> None:
    """删除某科目某年级下所有单元的听写照片（数据库记录 + Temp 实体文件）。"""
    database.clear_record_images_by_grade(subject, grade)
    prefix = f"{subject}_{grade}_"
    for p in config.TEMP_DIR.glob(f"{prefix}*"):
        try:
            p.unlink(missing_ok=True)
        except OSError:
            pass


def remove_all() -> None:
    """清空整个 Temp 目录（数据库整体重置时调用）。"""
    import shutil

    shutil.rmtree(config.TEMP_DIR, ignore_errors=True)


def _unlink(name: str) -> None:
    try:
        (config.TEMP_DIR / name).unlink(missing_ok=True)
    except OSError:
        pass
