"""批改模块：比较标准答案与用户输入。

提供基础归一化（忽略大小写、首尾及中间多余空白、常见中英文标点），
以支持更宽容的听写批改；后续可扩展为编辑距离/模糊匹配。
"""
from __future__ import annotations

import re
import unicodedata

# 常见中英文标点（含全角与半角），批改时忽略
_PUNCT_RE = re.compile(
    r"[\s"
    r"!\"#$%&'()*+,\-./:;<=>?@\[\\\]^_`{|}~"
    r"！＃＄％＆＊（）——＋，。：；＜＝＞？＠［］｛｝、～·《》「」『』\"'"
    r"]+"
)


def normalize(text: str) -> str:
    """对输入做归一化：Unicode NFC 标准化、转小写、去除标点与空白。

    归一化后用于比较，可忽略大小写、标点、多余空格导致的误判。
    """
    if not text:
        return ""
    text = unicodedata.normalize("NFC", text)
    text = text.lower()
    text = _PUNCT_RE.sub("", text)
    return text


def compare(expected: str, actual: str) -> bool:
    """比较标准答案与用户输入（忽略大小写、标点、空白）。"""
    return normalize(expected) == normalize(actual)
