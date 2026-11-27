"""音频转码模块：将 edge-tts 生成的 MP3 转换为体积更小的 Opus。

设计原则（遵循需求）：
- 独立模块，不污染 TTS 主流程；
- 转码失败不影响主流程（仅返回 False 并记录日志）；
- 不自动下载 ffmpeg，仅在缺失时给出明确提示。

Opus 目标参数（适用于语音听写场景，兼顾体积与清晰度）：
    -c:a libopus   Opus 编码器
    -b:a 24k       码率 24kbps
    -ac 1          单声道
    -ar 24000      采样率 24kHz
"""
from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

from logutil import logger

# ffmpeg 可执行文件路径：
# 1) 优先使用环境变量 FFMPEG_PATH 指定的绝对路径
# 2) 项目依赖目录 <项目>/dependencies/ffmpeg（scripts/common.sh 自动下载到这里，Dockerfile 也打包这里）
# 3) 容器内镜像内置路径 /app/dependencies/ffmpeg
# 4) 旧版下载位置 /dependencies/ffmpeg
# 5) 最后回退到 PATH 中的 ffmpeg
_FFMPEG_PATH_ENV = os.environ.get("FFMPEG_PATH", "")
_APP_DEPENDENCIES_FFMPEG = str(Path(__file__).resolve().parents[2] / "dependencies" / "ffmpeg")
_IMAGE_FFMPEG_PATH = "/app/dependencies/ffmpeg"
_DEFAULT_FFMPEG_PATH = "/dependencies/ffmpeg"


def get_ffmpeg_bin() -> str | None:
    """返回可用的 ffmpeg 可执行文件路径，找不到则返回 None。

    查找顺序：
        1. 环境变量 FFMPEG_PATH 指向的文件（存在即可用）
        2. 项目依赖目录 <项目>/dependencies/ffmpeg
        3. 镜像内置路径 /app/dependencies/ffmpeg
        4. 旧版下载位置 /dependencies/ffmpeg
        5. PATH 中的 ffmpeg（shutil.which）
    """
    candidates = [
        p for p in (_FFMPEG_PATH_ENV, _APP_DEPENDENCIES_FFMPEG,
                    _IMAGE_FFMPEG_PATH, _DEFAULT_FFMPEG_PATH) if p
    ]
    for cand in candidates:
        cand_path = Path(cand)
        # 可能是直接的可执行文件
        if cand_path.exists() and not cand_path.is_dir():
            if os.access(str(cand_path), os.X_OK):
                return str(cand_path)
            logger.warning(
                "[Convert] 找到 ffmpeg 但无执行权限: %s，请执行 chmod +x %s",
                cand_path, cand_path,
            )
            continue
        # 也可能是含 ffmpeg 的目录：在目录内（有限深度）递归搜索可执行文件
        if cand_path.is_dir():
            found = _find_ffmpeg_in_dir(cand_path)
            if found:
                if os.access(str(found), os.X_OK):
                    return str(found)
                logger.warning(
                    "[Convert] 找到 ffmpeg 但无执行权限: %s，请执行 chmod +x %s",
                    found, found,
                )
    # PATH 兜底
    return shutil.which("ffmpeg")


def _find_ffmpeg_in_dir(directory: Path, max_depth: int = 3) -> Path | None:
    """在 directory 内递归查找名为 ffmpeg / ffmpeg.exe 的可执行文件。"""
    names = ("ffmpeg", "ffmpeg.exe")
    for depth in range(max_depth + 1):
        glob = "*/" * depth + "*" if depth else "*"
        for entry in directory.glob(glob):
            if entry.is_file() and entry.name in names:
                return entry
    return None


def ffmpeg_available() -> bool:
    """检测运行环境是否存在 ffmpeg 可执行文件。"""
    return get_ffmpeg_bin() is not None


def ensure_ffmpeg() -> bool:
    """启动时一次性检测 ffmpeg。

    不存在时打印明确提示（不自动下载），返回 False。
    """
    bin_path = get_ffmpeg_bin()
    if bin_path:
        logger.info("[Convert] 检测到 ffmpeg (%s)，TTS 音频将自动转码为 Opus", bin_path)
        return True
    logger.warning(
        "未检测到 ffmpeg，请安装 ffmpeg 或设置环境变量 FFMPEG_PATH 后重新启动；"
        "当前将直接输出 MP3，不影响功能。"
    )
    return False


def convert_mp3_to_opus(input_file, output_file, *, remove_source: bool = True) -> bool:
    """将 MP3 文件转换为 Opus 格式。

    参数：
        input_file:  源 MP3 路径（Path 或 str）
        output_file: 目标 Opus 路径（Path 或 str）
        remove_source: 转码成功后是否删除源 MP3（默认 True）

    返回：
        True  转换成功
        False 转换失败（或 ffmpeg 缺失），主流程应忽略此结果继续使用 MP3

    错误处理：任何异常都被捕获并记录，绝不向上抛出，避免中断主流程。
    """
    src = Path(input_file)
    dst = Path(output_file)

    if not src.exists() or src.stat().st_size == 0:
        logger.error("[Convert] 源文件不存在或为空，跳过转码: %s", src)
        return False
    ffmpeg_bin = get_ffmpeg_bin()
    if not ffmpeg_bin:
        logger.warning("[Convert] 未检测到 ffmpeg，跳过 Opus 转换: %s", src)
        return False

    dst.parent.mkdir(parents=True, exist_ok=True)
    # 目标已存在且非空则直接视为成功（幂等）
    if dst.exists() and dst.stat().st_size > 0:
        if remove_source:
            src.unlink(missing_ok=True)
        return True

    cmd = [
        ffmpeg_bin, "-y",
        "-i", str(src),
        "-c:a", "libopus",
        "-b:a", "24k",
        "-ac", "1",
        "-ar", "24000",
        str(dst),
    ]
    try:
        proc = subprocess.run(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            check=False,
        )
        if proc.returncode != 0 or not dst.exists() or dst.stat().st_size == 0:
            err = proc.stderr.decode("utf-8", errors="ignore").strip()
            logger.error("[Convert] Opus 转换失败 [%s]: %s", src, err[-500:])
            # 清理可能生成的残缺目标文件
            dst.unlink(missing_ok=True)
            return False
        logger.debug("[Convert] Opus 转换成功: %s -> %s", src, dst)
        if remove_source:
            src.unlink(missing_ok=True)
        return True
    except Exception as exc:  # ffmpeg 崩溃等意外
        logger.error("[Convert] Opus 转换异常 [%s]: %s", src, exc)
        dst.unlink(missing_ok=True)
        return False
