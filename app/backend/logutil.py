"""统一日志配置。

后端所有模块通过 `from logutil import logger` 获取 logger，
输出到 stdout（容器/进程直接采集），格式与 MoviePilot 一致：

    INFO:    [SLHub] 2026-11-01 17:49:48,348 [-] dictation_service.py - 添加词语 ...
    DEBUG:   [SLHub] 2026-11-01 17:49:48,337 [-] main.py - API GET /api/dictation/list 200 (12.3ms)

级别由环境变量 SLHUB_LOG_LEVEL 控制（默认 INFO）：
  - INFO  ：只保留启动配置、用户增删改、后台任务开始/结束、警告与错误；
  - DEBUG ：额外输出逐词 / 逐文件 / 逐请求的细节（翻译结果、TTS 每个词、
            音频转码、每个 API 请求及其耗时等），排障时用。
"""
from __future__ import annotations

import logging
import os
import sys

# 应用名（日志第二段），统一前缀便于在 docker logs 里过滤
APP_TAG = "SLHub"

# 级别段左对齐宽度：与 MoviePilot 一致（"INFO:" + 4 空格 / "DEBUG:" + 3 空格）
_LEVEL_WIDTH = 9


class _SLHubFormatter(logging.Formatter):
    """把级别名加冒号后左对齐，得到 `INFO:    [SLHub] ...` 这种整齐前缀。"""

    def format(self, record: logging.LogRecord) -> str:
        record.level_prefix = f"{record.levelname}:".ljust(_LEVEL_WIDTH)
        return super().format(record)


# 默认 datefmt 就是 "2026-11-01 17:49:48,337"（带毫秒），不要覆盖
_LOG_FORMAT = "%(level_prefix)s[" + APP_TAG + "] %(asctime)s [-] %(filename)s - %(message)s"


def _resolve_level() -> int:
    """从环境变量解析日志级别，非法值回退 INFO。"""
    raw = (os.getenv("SLHUB_LOG_LEVEL") or "").strip().upper()
    if not raw:
        return logging.INFO
    return getattr(logging, raw, logging.INFO)


_logger = logging.getLogger("SLHub")

if not _logger.handlers:
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(_SLHubFormatter(_LOG_FORMAT))
    _logger.addHandler(handler)
    _logger.setLevel(_resolve_level())
    # 避免重复传播到 root logger（否则可能重复打印）
    _logger.propagate = False
else:
    handler = _logger.handlers[0]

logger = _logger


def setup_uvicorn_logging() -> None:
    """让 uvicorn 自身日志套用同一格式。

    - uvicorn / uvicorn.error：启动、关闭、异常等，换成统一 formatter；
    - uvicorn.access：每请求一行的访问日志格式不同且重复（我们自己有中间件日志），
      这里整体停用，请求记录统一由 main.log_requests 以 DEBUG 输出。
    """
    for name in ("uvicorn", "uvicorn.error"):
        lg = logging.getLogger(name)
        lg.handlers = [handler]
        lg.propagate = False

    # 显式设 UVICORN_ACCESS_LOG=1 时保留 uvicorn 原生的访问日志（带客户端地址），
    # 否则停用，避免和我们中间件的请求日志重复刷屏。
    if (os.getenv("UVICORN_ACCESS_LOG") or "0") != "1":
        access = logging.getLogger("uvicorn.access")
        access.handlers = []
        access.propagate = False
