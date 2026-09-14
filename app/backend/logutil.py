"""统一日志配置。

后端所有模块通过 `from logutil import logger` 获取 logger，
输出带时间、级别、模块名的格式到 stdout（容器/进程直接采集）。
"""
from __future__ import annotations

import logging
import sys

_logger = logging.getLogger("SLHub")
if not _logger.handlers:
    _handler = logging.StreamHandler(sys.stdout)
    _handler.setFormatter(
        logging.Formatter(
            fmt="%(asctime)s [%(levelname)s] %(name)s.%(module)s: %(message)s",
            datefmt="%Y-%m-%d %H:%M:%S",
        )
    )
    _logger.addHandler(_handler)
    _logger.setLevel(logging.INFO)
    # 避免重复传播到 root logger（否则可能重复打印）
    _logger.propagate = False

logger = _logger
