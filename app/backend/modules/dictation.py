"""听写流程模块（第一阶段：仅提供骨架）。

预留 build_list / run 接口，后续阶段实现词语排列与播放调度。
"""
from __future__ import annotations

from typing import Any


def build_word_list(data: dict, units: list[str], mode: str, count: int) -> list[dict]:
    """根据单元、模式、数量构建听写列表。"""
    return []


def check_answers(results: list[dict], answers: list[str]) -> dict[str, Any]:
    """批改答案，返回结果与统计。"""
    return {"total": 0, "correct": 0, "wrong": 0, "details": []}
