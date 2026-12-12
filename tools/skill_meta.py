# -*- coding: utf-8 -*-
"""SKILL.md frontmatter 解析的共享实现。

gen_router 与 check_contracts 原先各有一份相同的正则 + yaml.safe_load；
这里只抽纯解析，两侧保留各自的错误呈现（SystemExit vs 受控 issues）。
"""

import re
from pathlib import Path

import yaml

FRONTMATTER = re.compile(r"(?s)^---\n(.*?)\n---\n")


def parse_frontmatter_text(text):
    """返回 (frontmatter dict | None, 错误信息 | None)。"""
    match = FRONTMATTER.match(text)
    if not match:
        return None, "无 frontmatter"
    try:
        data = yaml.safe_load(match.group(1)) or {}
    except yaml.YAMLError as exc:
        return None, "frontmatter 解析失败: %s" % str(exc)[:120]
    if not isinstance(data, dict):
        return None, "frontmatter 不是映射"
    return data, None


def read_frontmatter(path):
    """读取文件并解析 frontmatter；失败抛 ValueError。"""
    text = Path(path).read_text(encoding="utf-8")
    data, error = parse_frontmatter_text(text)
    if error:
        raise ValueError(error)
    return data
